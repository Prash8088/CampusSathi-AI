"""Permission-aware vector retrieval and relevance filtering service."""

from typing import Any, Dict, List, Optional

from pymongo.database import Database

from app.core.config import get_settings
from app.core.database import parse_object_id
from app.core.dependencies import can_user_access_document
from app.models.constants import ProcessingStatus, UserRole
from app.services.embedding_service import embedding_service
from app.services.vector_store import vector_store


def build_chroma_permission_filter(
    user: Dict[str, Any],
    subject_filter: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Build a ChromaDB metadata filter enforcing user role and ownership boundaries."""
    role = user.get("role")
    user_id = str(user.get("id") or "")

    conditions: List[Dict[str, Any]] = []

    if role == UserRole.STUDENT.value:
        conditions.append({"accessible_to_students": True})
    elif role == UserRole.TEACHER.value:
        conditions.append(
            {
                "$or": [
                    {"uploader_id": user_id},
                    {"accessible_to_teachers": True},
                ]
            }
        )
    elif role == UserRole.ADMIN.value:
        pass
    else:
        # Unknown role retrieves nothing
        conditions.append({"document_id": "__none__"})

    if subject_filter and subject_filter.strip():
        conditions.append({"subject": subject_filter.strip()})

    if not conditions:
        return None
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


def retrieve_relevant_chunks(
    db: Database,
    user: Dict[str, Any],
    question: str,
    subject_filter: Optional[str] = None,
    top_k: Optional[int] = None,
    min_similarity: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """
    Embed the user's question, query ChromaDB with permission filters, verify live
    MongoDB status & access control, and filter out low-relevance chunks.
    """
    settings = get_settings()
    k = top_k or settings.RETRIEVAL_TOP_K
    threshold = min_similarity if min_similarity is not None else settings.RETRIEVAL_MIN_SIMILARITY

    query_embedding = embedding_service.embed_query(question)
    where_filter = build_chroma_permission_filter(user, subject_filter=subject_filter)

    raw_hits = vector_store.query_chunks(
        query_embedding=query_embedding,
        where_filter=where_filter,
        top_k=k,
    )
    if not raw_hits:
        return []

    # Defense-in-depth: validate against live MongoDB documents to guarantee
    # deleted, non-indexed, or restricted documents are never returned.
    doc_ids = {
        hit["metadata"].get("document_id")
        for hit in raw_hits
        if hit["metadata"].get("document_id")
    }
    doc_oids = [oid for oid in (parse_object_id(did) for did in doc_ids) if oid is not None]
    live_docs_cursor = db.documents.find(
        {
            "_id": {"$in": doc_oids},
            "processing_status": ProcessingStatus.INDEXED_SUCCESSFULLY.value,
        }
    )
    live_docs = {str(d["_id"]): d for d in live_docs_cursor}

    verified_hits: List[Dict[str, Any]] = []
    for hit in raw_hits:
        doc_id = hit["metadata"].get("document_id")
        doc = live_docs.get(doc_id)
        if not doc:
            continue
        if not can_user_access_document(user, doc):
            continue
        if hit["similarity"] < threshold:
            continue
        # Enrich with latest MongoDB title/metadata in case metadata was updated
        hit["document"] = doc
        verified_hits.append(hit)

    verified_hits.sort(key=lambda item: item["similarity"], reverse=True)
    return verified_hits
