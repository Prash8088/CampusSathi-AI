"""Shared document status, reprocessing, preview, and download endpoints."""

from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pymongo.database import Database

from app.core.database import get_database, serialize_mongo_doc
from app.core.dependencies import get_current_user
from app.schemas.document import (
    DocumentPreviewPage,
    DocumentPreviewResponse,
    DocumentResponse,
    DocumentStatusResponse,
)
from app.services.document_service import get_authorized_document, reprocess_document_record

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get("/{doc_id}/status", response_model=DocumentStatusResponse)
def get_document_status(
    doc_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> DocumentStatusResponse:
    """Return current processing and indexing status for an authorized document."""
    doc = get_authorized_document(db, doc_id, current_user)
    serialized = serialize_mongo_doc(doc)
    return DocumentStatusResponse(
        id=serialized["id"],
        title=serialized["title"],
        processing_status=serialized["processing_status"],
        extracted_text_status=serialized["extracted_text_status"],
        error_message=serialized.get("error_message"),
        page_count=serialized.get("page_count", 0),
        chunk_count=serialized.get("chunk_count", 0),
        updated_at=serialized["updated_at"],
    )


@router.post("/{doc_id}/reprocess", response_model=DocumentResponse)
def reprocess_document(
    doc_id: str,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> DocumentResponse:
    """Trigger fresh text extraction, chunking, embedding, and indexing for a document."""
    updated = reprocess_document_record(db, background_tasks, doc_id, current_user)
    return DocumentResponse(**updated)


@router.get("/{doc_id}/preview", response_model=DocumentPreviewResponse)
def preview_document(
    doc_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> DocumentPreviewResponse:
    """Return extracted page text preview for an authorized document."""
    doc = get_authorized_document(db, doc_id, current_user)
    serialized = serialize_mongo_doc(doc)

    pages_doc = db.document_pages.find_one({"document_id": serialized["id"]})
    raw_pages = (pages_doc or {}).get("pages", [])
    pages = [DocumentPreviewPage(**p) for p in raw_pages]

    return DocumentPreviewResponse(
        id=serialized["id"],
        title=serialized["title"],
        original_filename=serialized["original_filename"],
        file_type=serialized["file_type"],
        processing_status=serialized["processing_status"],
        extracted_text_status=serialized["extracted_text_status"],
        page_count=serialized.get("page_count", len(pages)),
        pages=pages,
    )


@router.get("/{doc_id}/download")
def download_document(
    doc_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> FileResponse:
    """Download the original uploaded file if authorized."""
    doc = get_authorized_document(db, doc_id, current_user)
    file_path = Path(doc.get("stored_file_path", ""))
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file is missing from storage.",
        )

    return FileResponse(
        path=str(file_path),
        filename=doc.get("original_filename") or file_path.name,
        media_type="application/octet-stream",
    )
