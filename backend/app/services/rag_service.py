"""End-to-end Retrieval-Augmented Generation (RAG) orchestration and chat persistence."""

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional, Tuple

from fastapi import HTTPException, status
from pymongo.database import Database

from app.core.database import parse_object_id
from app.schemas.chat import ChatResponse, SourceCitation
from app.services.activity_service import log_activity
from app.services.llm_service import LLMServiceError, llm_service
from app.services.retrieval_service import retrieve_relevant_chunks

logger = logging.getLogger(__name__)

NO_CONTEXT_MESSAGE = (
    "I could not find relevant information for your question in the university documents "
    "accessible to your account. Please check if the relevant regulation, syllabus, or "
    "subject material has been uploaded and indexed, or try rephrasing your question with "
    "more specific terms."
)


def _format_context_and_citations(
    hits: List[Dict[str, Any]],
) -> Tuple[List[str], List[SourceCitation]]:
    """Build prompt context blocks and deduplicated source citations from retrieved hits."""
    context_blocks: List[str] = []
    citations: List[SourceCitation] = []
    seen_citation_keys: set[tuple[str, int | None]] = set()

    for idx, hit in enumerate(hits, start=1):
        meta = hit["metadata"]
        doc = hit["document"]
        doc_id = str(doc["_id"])
        doc_name = doc.get("title") or meta.get("document_name") or "University Document"
        page_num = meta.get("page_number")
        heading = (meta.get("section_heading") or "").strip() or None
        text = hit["text"]

        header = f"[Source {idx} | Document: {doc_name} | Page: {page_num or 'N/A'}"
        if heading:
            header += f" | Section: {heading}"
        header += f" | Relevance: {hit['similarity']:.2f}]"

        context_blocks.append(
            f"{header}\n<retrieved_document>\n{text}\n</retrieved_document>"
        )

        key = (doc_id, page_num)
        if key not in seen_citation_keys:
            seen_citation_keys.add(key)
            excerpt = text[:280].strip() + ("..." if len(text) > 280 else "")
            citations.append(
                SourceCitation(
                    document_id=doc_id,
                    document_name=doc_name,
                    page_number=page_num,
                    section_heading=heading,
                    excerpt=excerpt,
                    similarity_score=hit["similarity"],
                    uploader_role=doc.get("uploader_role"),
                    subject=doc.get("subject"),
                )
            )

    return context_blocks, citations


def _resolve_or_create_session(
    db: Database,
    user: Dict[str, Any],
    session_id: Optional[str],
    question: str,
) -> str:
    """Validate an existing chat session owned by user or create a new one."""
    user_id = str(user["id"])
    now = datetime.now(timezone.utc)

    if session_id:
        sess_oid = parse_object_id(session_id)
        if sess_oid is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid chat session ID.",
            )
        existing = db.chat_sessions.find_one({"_id": sess_oid, "user_id": user_id})
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found.",
            )
        return str(existing["_id"])

    title = question.strip()[:60] + ("..." if len(question.strip()) > 60 else "")
    inserted = db.chat_sessions.insert_one(
        {
            "user_id": user_id,
            "title": title or "New Conversation",
            "created_at": now,
            "updated_at": now,
        }
    )
    return str(inserted.inserted_id)


def _get_recent_history(db: Database, session_id: str) -> List[Dict[str, Any]]:
    cursor = (
        db.chat_messages.find({"session_id": session_id})
        .sort("created_at", -1)
        .limit(4)
    )
    turns = list(cursor)
    turns.reverse()
    return turns


def _save_chat_message(
    db: Database,
    session_id: str,
    user: Dict[str, Any],
    question: str,
    answer: str,
    found_relevant_context: bool,
    citations: List[SourceCitation],
) -> Tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    user_id = str(user["id"])
    serialized_sources = [c.model_dump() for c in citations]

    msg_res = db.chat_messages.insert_one(
        {
            "session_id": session_id,
            "user_id": user_id,
            "question": question,
            "answer": answer,
            "found_relevant_context": found_relevant_context,
            "retrieved_sources": serialized_sources,
            "retrieved_document_ids": list({c.document_id for c in citations}),
            "source_page_numbers": [c.page_number for c in citations if c.page_number is not None],
            "created_at": now,
        }
    )

    sess_oid = parse_object_id(session_id)
    if sess_oid is not None:
        db.chat_sessions.update_one(
            {"_id": sess_oid},
            {"$set": {"updated_at": now}},
        )

    log_activity(
        db=db,
        user_id=user_id,
        action="AI_QUESTION_ASKED",
        resource_id=str(msg_res.inserted_id),
        details=f"Question in session {session_id} (sources={len(citations)})",
        user_name=user.get("name"),
        user_role=user.get("role"),
    )

    return str(msg_res.inserted_id), now


def answer_question(
    db: Database,
    user: Dict[str, Any],
    question: str,
    session_id: Optional[str] = None,
    subject_filter: Optional[str] = None,
) -> ChatResponse:
    """Run full permission-checked RAG workflow and persist conversation."""
    clean_question = question.strip()
    active_session_id = _resolve_or_create_session(db, user, session_id, clean_question)

    hits = retrieve_relevant_chunks(
        db=db,
        user=user,
        question=clean_question,
        subject_filter=subject_filter,
    )

    if not hits:
        msg_id, created_at = _save_chat_message(
            db=db,
            session_id=active_session_id,
            user=user,
            question=clean_question,
            answer=NO_CONTEXT_MESSAGE,
            found_relevant_context=False,
            citations=[],
        )
        return ChatResponse(
            session_id=active_session_id,
            message_id=msg_id,
            question=clean_question,
            answer=NO_CONTEXT_MESSAGE,
            found_relevant_context=False,
            sources=[],
            created_at=created_at,
        )

    context_blocks, citations = _format_context_and_citations(hits)
    recent_history = _get_recent_history(db, active_session_id)

    try:
        answer_text = llm_service.generate_answer(
            question=clean_question,
            context_blocks=context_blocks,
            recent_history=recent_history,
        )
    except LLMServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.message,
        ) from exc

    msg_id, created_at = _save_chat_message(
        db=db,
        session_id=active_session_id,
        user=user,
        question=clean_question,
        answer=answer_text,
        found_relevant_context=True,
        citations=citations,
    )

    return ChatResponse(
        session_id=active_session_id,
        message_id=msg_id,
        question=clean_question,
        answer=answer_text,
        found_relevant_context=True,
        sources=citations,
        created_at=created_at,
    )


def stream_question_answer(
    db: Database,
    user: Dict[str, Any],
    question: str,
    session_id: Optional[str] = None,
    subject_filter: Optional[str] = None,
) -> Iterator[str]:
    """Server-Sent Events (SSE) generator streaming tokens followed by final citations."""
    clean_question = question.strip()
    active_session_id = _resolve_or_create_session(db, user, session_id, clean_question)

    hits = retrieve_relevant_chunks(
        db=db,
        user=user,
        question=clean_question,
        subject_filter=subject_filter,
    )

    if not hits:
        msg_id, created_at = _save_chat_message(
            db=db,
            session_id=active_session_id,
            user=user,
            question=clean_question,
            answer=NO_CONTEXT_MESSAGE,
            found_relevant_context=False,
            citations=[],
        )
        yield f"data: {json.dumps({'type': 'token', 'content': NO_CONTEXT_MESSAGE})}\n\n"
        yield f"data: {json.dumps({'type': 'done', 'session_id': active_session_id, 'message_id': msg_id, 'found_relevant_context': False, 'sources': [], 'created_at': created_at.isoformat()})}\n\n"
        return

    context_blocks, citations = _format_context_and_citations(hits)
    recent_history = _get_recent_history(db, active_session_id)

    accumulated: List[str] = []
    try:
        for token in llm_service.stream_answer(
            question=clean_question,
            context_blocks=context_blocks,
            recent_history=recent_history,
        ):
            accumulated.append(token)
            yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
    except LLMServiceError as exc:
        yield f"data: {json.dumps({'type': 'error', 'detail': exc.message})}\n\n"
        return

    full_answer = "".join(accumulated).strip() or NO_CONTEXT_MESSAGE
    msg_id, created_at = _save_chat_message(
        db=db,
        session_id=active_session_id,
        user=user,
        question=clean_question,
        answer=full_answer,
        found_relevant_context=True,
        citations=citations,
    )

    yield f"data: {json.dumps({'type': 'done', 'session_id': active_session_id, 'message_id': msg_id, 'found_relevant_context': True, 'sources': [c.model_dump() for c in citations], 'created_at': created_at.isoformat()})}\n\n"
