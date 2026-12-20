"""Shared document lifecycle management with MongoDB, disk, and ChromaDB sync."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import BackgroundTasks, HTTPException, Request, UploadFile, status
from pymongo.database import Database
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.core.database import parse_object_id, serialize_mongo_doc
from app.core.dependencies import can_user_access_document, can_user_modify_document
from app.models.constants import (
    ADMIN_VISIBILITIES,
    DOCUMENT_TYPES,
    TEACHER_VISIBILITIES,
    DocumentVisibility,
    ExtractedTextStatus,
    ProcessingStatus,
    UserRole,
    resolve_access_flags,
)
from app.schemas.document import DocumentMetadataUpdate
from app.services.activity_service import log_activity
from app.services.ingestion_pipeline import run_document_ingestion
from app.services.vector_store import vector_store
from app.utils.file_utils import remove_stored_file, validate_and_save_upload


def _validate_visibility_for_role(visibility_raw: str, is_official: bool) -> DocumentVisibility:
    try:
        vis = DocumentVisibility(visibility_raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid visibility value '{visibility_raw}'.",
        ) from exc

    allowed = ADMIN_VISIBILITIES if is_official else TEACHER_VISIBILITIES
    if vis not in allowed:
        allowed_str = ", ".join(v.value for v in allowed)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Visibility '{vis.value}' is not valid for this document. Allowed: {allowed_str}.",
        )
    return vis


def _validate_document_type(doc_type: str) -> str:
    normalized = (doc_type or "other").strip().lower()
    if normalized not in DOCUMENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid document_type '{doc_type}'.",
        )
    return normalized


async def create_and_queue_document(
    db: Database,
    background_tasks: BackgroundTasks,
    user: Dict[str, Any],
    file: UploadFile,
    title: str,
    document_type: str,
    visibility_raw: str,
    subject: Optional[str] = None,
    topic: Optional[str] = None,
    description: Optional[str] = None,
    academic_year: Optional[str] = None,
    semester: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate upload, persist file + metadata, check duplicates, and queue indexing."""
    is_official = user.get("role") == UserRole.ADMIN.value
    vis = _validate_visibility_for_role(visibility_raw, is_official=is_official)
    doc_type = _validate_document_type(document_type)
    accessible_to_students, accessible_to_teachers = resolve_access_flags(vis, is_official=is_official)

    safe_name, ext, stored_path, size_bytes, content_hash = await validate_and_save_upload(file)

    # Prevent duplicate uploads by the same uploader (or duplicate official documents)
    dup_query: Dict[str, Any] = {"content_hash": content_hash}
    if is_official:
        dup_query["is_official"] = True
    else:
        dup_query["uploaded_by"] = str(user["id"])

    if db.documents.find_one(dup_query, {"_id": 1}):
        remove_stored_file(stored_path)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An identical document has already been uploaded.",
        )

    now = datetime.now(timezone.utc)
    clean_title = (title or "").strip() or Path(safe_name).stem

    doc_payload = {
        "title": clean_title,
        "original_filename": safe_name,
        "stored_file_path": stored_path,
        "file_type": ext,
        "file_size_bytes": size_bytes,
        "content_hash": content_hash,
        "uploaded_by": str(user["id"]),
        "uploader_name": user.get("name"),
        "uploader_role": user.get("role"),
        "is_official": is_official,
        "subject": subject.strip() if subject else None,
        "topic": topic.strip() if topic else None,
        "document_type": doc_type,
        "description": description.strip() if description else None,
        "academic_year": academic_year.strip() if academic_year else None,
        "semester": semester.strip() if semester else None,
        "visibility": vis.value,
        "accessible_to_students": accessible_to_students,
        "accessible_to_teachers": accessible_to_teachers,
        "processing_status": ProcessingStatus.UPLOADED.value,
        "extracted_text_status": ExtractedTextStatus.PENDING.value,
        "error_message": None,
        "page_count": 0,
        "chunk_count": 0,
        "uploaded_at": now,
        "updated_at": now,
    }

    inserted = db.documents.insert_one(doc_payload)
    doc_id = str(inserted.inserted_id)

    log_activity(
        db=db,
        user_id=str(user["id"]),
        action="DOCUMENT_UPLOADED",
        resource_id=doc_id,
        details=f"Uploaded '{clean_title}' ({ext.upper()}, visibility={vis.value})",
        user_name=user.get("name"),
        user_role=user.get("role"),
    )

    background_tasks.add_task(run_document_ingestion, doc_id, db)

    saved = db.documents.find_one({"_id": inserted.inserted_id})
    return serialize_mongo_doc(saved)


def get_document_or_404(db: Database, doc_id: str) -> Dict[str, Any]:
    oid = parse_object_id(doc_id)
    if oid is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid document ID.")
    doc = db.documents.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


def get_authorized_document(db: Database, doc_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    doc = get_document_or_404(db, doc_id)
    if not can_user_access_document(user, doc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this document.",
        )
    return doc


async def update_document_record(
    db: Database,
    background_tasks: BackgroundTasks,
    doc_id: str,
    user: Dict[str, Any],
    title: Optional[str] = None,
    subject: Optional[str] = None,
    topic: Optional[str] = None,
    document_type: Optional[str] = None,
    description: Optional[str] = None,
    academic_year: Optional[str] = None,
    semester: Optional[str] = None,
    visibility_raw: Optional[str] = None,
    replacement_file: Optional[UploadFile] = None,
) -> Dict[str, Any]:
    """Update document metadata and/or replace the underlying file with full ChromaDB sync."""
    doc = get_document_or_404(db, doc_id)
    if not can_user_modify_document(user, doc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify this document.",
        )

    is_official = bool(doc.get("is_official", False))
    updates: Dict[str, Any] = {"updated_at": datetime.now(timezone.utc)}

    if title is not None and title.strip():
        updates["title"] = title.strip()
    if subject is not None:
        updates["subject"] = subject.strip() or None
    if topic is not None:
        updates["topic"] = topic.strip() or None
    if document_type is not None:
        updates["document_type"] = _validate_document_type(document_type)
    if description is not None:
        updates["description"] = description.strip() or None
    if academic_year is not None:
        updates["academic_year"] = academic_year.strip() or None
    if semester is not None:
        updates["semester"] = semester.strip() or None

    if visibility_raw is not None:
        vis = _validate_visibility_for_role(visibility_raw, is_official=is_official)
        acc_students, acc_teachers = resolve_access_flags(vis, is_official=is_official)
        updates["visibility"] = vis.value
        updates["accessible_to_students"] = acc_students
        updates["accessible_to_teachers"] = acc_teachers

    old_file_path = doc.get("stored_file_path")
    reingest = False

    if replacement_file is not None and replacement_file.filename:
        safe_name, ext, stored_path, size_bytes, content_hash = await validate_and_save_upload(
            replacement_file
        )
        # Purge stale vectors immediately so old content cannot be retrieved during re-indexing
        vector_store.delete_document_chunks(doc_id)
        db.document_pages.delete_many({"document_id": doc_id})

        updates.update(
            {
                "original_filename": safe_name,
                "stored_file_path": stored_path,
                "file_type": ext,
                "file_size_bytes": size_bytes,
                "content_hash": content_hash,
                "processing_status": ProcessingStatus.UPLOADED.value,
                "extracted_text_status": ExtractedTextStatus.PENDING.value,
                "error_message": None,
                "page_count": 0,
                "chunk_count": 0,
            }
        )
        reingest = True

    db.documents.update_one({"_id": doc["_id"]}, {"$set": updates})

    if reingest:
        remove_stored_file(old_file_path)
        background_tasks.add_task(run_document_ingestion, doc_id, db)
    else:
        # Synchronize metadata fields into existing ChromaDB chunks immediately
        chroma_meta_updates: Dict[str, Any] = {}
        if "title" in updates:
            chroma_meta_updates["document_name"] = updates["title"]
        if "subject" in updates:
            chroma_meta_updates["subject"] = updates["subject"] or ""
        if "document_type" in updates:
            chroma_meta_updates["document_type"] = updates["document_type"]
        if "academic_year" in updates:
            chroma_meta_updates["academic_year"] = updates["academic_year"] or ""
        if "semester" in updates:
            chroma_meta_updates["semester"] = updates["semester"] or ""
        if "visibility" in updates:
            chroma_meta_updates["visibility"] = updates["visibility"]
            chroma_meta_updates["accessible_to_students"] = updates["accessible_to_students"]
            chroma_meta_updates["accessible_to_teachers"] = updates["accessible_to_teachers"]

        if chroma_meta_updates:
            vector_store.update_document_metadata(doc_id, chroma_meta_updates)

    log_activity(
        db=db,
        user_id=str(user["id"]),
        action="DOCUMENT_UPDATED",
        resource_id=doc_id,
        details=f"Updated document '{updates.get('title', doc.get('title'))}' (reingest={reingest})",
        user_name=user.get("name"),
        user_role=user.get("role"),
    )

    updated = db.documents.find_one({"_id": doc["_id"]})
    return serialize_mongo_doc(updated)


def delete_document_record(db: Database, doc_id: str, user: Dict[str, Any]) -> None:
    """Delete document from ChromaDB, disk, document_pages, and MongoDB."""
    doc = get_document_or_404(db, doc_id)
    if not can_user_modify_document(user, doc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this document.",
        )

    vector_store.delete_document_chunks(doc_id)
    db.document_pages.delete_many({"document_id": doc_id})
    remove_stored_file(doc.get("stored_file_path"))
    db.documents.delete_one({"_id": doc["_id"]})

    log_activity(
        db=db,
        user_id=str(user["id"]),
        action="DOCUMENT_DELETED",
        resource_id=doc_id,
        details=f"Deleted document '{doc.get('title')}'",
        user_name=user.get("name"),
        user_role=user.get("role"),
    )


def reprocess_document_record(
    db: Database,
    background_tasks: BackgroundTasks,
    doc_id: str,
    user: Dict[str, Any],
) -> Dict[str, Any]:
    """Clear old chunks and queue a document for fresh extraction and indexing."""
    doc = get_document_or_404(db, doc_id)
    if not can_user_modify_document(user, doc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to reprocess this document.",
        )

    if not Path(doc.get("stored_file_path", "")).is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original uploaded file is missing from storage and cannot be reprocessed.",
        )

    vector_store.delete_document_chunks(doc_id)
    db.document_pages.delete_many({"document_id": doc_id})

    db.documents.update_one(
        {"_id": doc["_id"]},
        {
            "$set": {
                "processing_status": ProcessingStatus.UPLOADED.value,
                "extracted_text_status": ExtractedTextStatus.PENDING.value,
                "error_message": None,
                "chunk_count": 0,
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )

    log_activity(
        db=db,
        user_id=str(user["id"]),
        action="DOCUMENT_REPROCESSED",
        resource_id=doc_id,
        details=f"Reprocessing document '{doc.get('title')}'",
        user_name=user.get("name"),
        user_role=user.get("role"),
    )

    background_tasks.add_task(run_document_ingestion, doc_id, db)

    refreshed = db.documents.find_one({"_id": doc["_id"]})
    return serialize_mongo_doc(refreshed)


async def parse_document_update_request(request: Request) -> Dict[str, Any]:
    """Parse either JSON metadata update or multipart/form-data update with optional file."""
    content_type = (request.headers.get("content-type") or "").lower()
    if "multipart/form-data" in content_type:
        form = await request.form()
        file_field = form.get("file")
        replacement_file = file_field if isinstance(file_field, (UploadFile, StarletteUploadFile)) and file_field.filename else None

        def _opt_str(key: str) -> Optional[str]:
            val = form.get(key)
            return str(val) if val is not None else None

        return {
            "title": _opt_str("title"),
            "subject": _opt_str("subject"),
            "topic": _opt_str("topic"),
            "document_type": _opt_str("document_type"),
            "description": _opt_str("description"),
            "academic_year": _opt_str("academic_year"),
            "semester": _opt_str("semester"),
            "visibility_raw": _opt_str("visibility"),
            "replacement_file": replacement_file,
        }

    try:
        raw_body = await request.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid request body. Send JSON or multipart/form-data.",
        ) from exc

    parsed = DocumentMetadataUpdate(**raw_body)
    return {
        "title": parsed.title,
        "subject": parsed.subject,
        "topic": parsed.topic,
        "document_type": parsed.document_type,
        "description": parsed.description,
        "academic_year": parsed.academic_year,
        "semester": parsed.semester,
        "visibility_raw": parsed.visibility.value if parsed.visibility else None,
        "replacement_file": None,
    }

