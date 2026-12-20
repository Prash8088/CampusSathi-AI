"""Automatic document learning pipeline: extract -> clean -> chunk -> embed -> index."""

import logging
from datetime import datetime, timezone

from pymongo.database import Database

from app.core.database import get_database, parse_object_id
from app.models.constants import ExtractedTextStatus, ProcessingStatus
from app.services.document_processor import DocumentProcessingError, extract_document_text
from app.services.embedding_service import embedding_service
from app.services.text_chunker import chunk_extracted_pages
from app.services.vector_store import vector_store

logger = logging.getLogger(__name__)


def _update_doc_status(
    db: Database,
    doc_oid,
    processing_status: ProcessingStatus,
    extracted_text_status: ExtractedTextStatus | None = None,
    error_message: str | None = None,
    page_count: int | None = None,
    chunk_count: int | None = None,
) -> bool:
    """Update document status fields in MongoDB. Returns False if document was deleted."""
    update_fields: dict = {
        "processing_status": processing_status.value,
        "updated_at": datetime.now(timezone.utc),
    }
    if extracted_text_status is not None:
        update_fields["extracted_text_status"] = extracted_text_status.value
    if error_message is not None:
        update_fields["error_message"] = error_message
    elif processing_status != ProcessingStatus.FAILED:
        update_fields["error_message"] = None
    if page_count is not None:
        update_fields["page_count"] = page_count
    if chunk_count is not None:
        update_fields["chunk_count"] = chunk_count

    res = db.documents.update_one({"_id": doc_oid}, {"$set": update_fields})
    return res.matched_count > 0


def run_document_ingestion(document_id: str, db: Database | None = None) -> None:
    """
    Execute the full ingestion pipeline for a stored document.
    Synchronizes MongoDB status, extracted preview pages, and ChromaDB vector chunks.
    """
    database = db if db is not None else get_database()
    doc_oid = parse_object_id(document_id)
    if doc_oid is None:
        logger.error("Invalid document_id '%s' passed to ingestion pipeline", document_id)
        return

    doc = database.documents.find_one({"_id": doc_oid})
    if not doc:
        logger.warning("Document '%s' not found before ingestion started", document_id)
        return

    try:
        # Step 1: Processing
        if not _update_doc_status(database, doc_oid, ProcessingStatus.PROCESSING):
            return

        # Step 2: Extracting text
        if not _update_doc_status(database, doc_oid, ProcessingStatus.EXTRACTING_TEXT):
            return

        extraction = extract_document_text(
            file_path=doc["stored_file_path"],
            file_type=doc["file_type"],
        )

        # Persist extracted pages for secure preview endpoint
        database.document_pages.delete_many({"document_id": document_id})
        if extraction.pages:
            database.document_pages.insert_one(
                {
                    "document_id": document_id,
                    "pages": [
                        {
                            "page_number": p.page_number,
                            "heading": p.heading,
                            "text": p.text,
                        }
                        for p in extraction.pages
                    ],
                    "updated_at": datetime.now(timezone.utc),
                }
            )

        # Step 3: Chunking & Generating embeddings
        if not _update_doc_status(
            database,
            doc_oid,
            ProcessingStatus.GENERATING_EMBEDDINGS,
            extracted_text_status=extraction.extracted_text_status,
            page_count=len(extraction.pages),
        ):
            return

        doc_metadata = {
            "document_id": document_id,
            "title": doc.get("title"),
            "original_filename": doc.get("original_filename"),
            "uploaded_by": doc.get("uploaded_by"),
            "uploader_role": doc.get("uploader_role"),
            "is_official": doc.get("is_official", False),
            "subject": doc.get("subject"),
            "document_type": doc.get("document_type"),
            "visibility": doc.get("visibility"),
            "accessible_to_students": doc.get("accessible_to_students", False),
            "accessible_to_teachers": doc.get("accessible_to_teachers", False),
            "academic_year": doc.get("academic_year"),
            "semester": doc.get("semester"),
        }
        chunks = chunk_extracted_pages(extraction.pages, doc_metadata)
        if not chunks:
            raise DocumentProcessingError(
                "No indexable text chunks could be created from this document.",
                ExtractedTextStatus.EMPTY,
            )

        embeddings = embedding_service.embed_texts([c.text for c in chunks])
        if len(embeddings) != len(chunks):
            raise RuntimeError("Embedding generation count mismatch.")

        # Ensure document wasn't deleted while embeddings were generating
        if not database.documents.find_one({"_id": doc_oid}, {"_id": 1}):
            vector_store.delete_document_chunks(document_id)
            database.document_pages.delete_many({"document_id": document_id})
            return

        # Step 4: Indexing in persistent ChromaDB
        if not _update_doc_status(database, doc_oid, ProcessingStatus.INDEXING):
            return

        indexed_count = vector_store.upsert_document_chunks(
            document_id=document_id,
            chunks=chunks,
            embeddings=embeddings,
        )

        # Step 5: Mark Indexed successfully
        _update_doc_status(
            database,
            doc_oid,
            ProcessingStatus.INDEXED_SUCCESSFULLY,
            extracted_text_status=extraction.extracted_text_status,
            page_count=len(extraction.pages),
            chunk_count=indexed_count,
        )
        logger.info(
            "Indexed document '%s' (%d pages, %d chunks)",
            document_id,
            len(extraction.pages),
            indexed_count,
        )

    except DocumentProcessingError as exc:
        logger.warning("Document processing failed for '%s': %s", document_id, exc.message)
        vector_store.delete_document_chunks(document_id)
        _update_doc_status(
            database,
            doc_oid,
            ProcessingStatus.FAILED,
            extracted_text_status=exc.text_status,
            error_message=exc.message,
            chunk_count=0,
        )
    except Exception as exc:
        logger.exception("Unexpected error ingesting document '%s'", document_id)
        try:
            vector_store.delete_document_chunks(document_id)
        except Exception:
            pass
        _update_doc_status(
            database,
            doc_oid,
            ProcessingStatus.FAILED,
            extracted_text_status=ExtractedTextStatus.FAILED,
            error_message=f"Indexing failed: {exc}",
            chunk_count=0,
        )
