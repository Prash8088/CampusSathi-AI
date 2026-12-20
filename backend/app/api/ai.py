"""AI question-answering, SSE streaming, and chat history endpoints."""

import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pymongo.database import Database

from app.core.database import get_database, parse_object_id, serialize_mongo_doc
from app.core.dependencies import get_current_user
from app.core.rate_limiter import get_ai_rate_limiter
from app.schemas.chat import (
    ChatMessageResponse,
    ChatRequest,
    ChatResponse,
    ChatSessionDetailResponse,
    ChatSessionResponse,
)
from app.services.rag_service import answer_question, stream_question_answer

router = APIRouter(prefix="/ai", tags=["CampusSathi AI Chat"])


@router.post("/chat", response_model=ChatResponse)
def chat_with_ai(
    payload: ChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> ChatResponse:
    """Answer a question using permission-filtered RAG and Google Gemini."""
    get_ai_rate_limiter().check_rate_limit(str(current_user["id"]))
    return answer_question(
        db=db,
        user=current_user,
        question=payload.question,
        session_id=payload.session_id,
        subject_filter=payload.subject_filter,
    )


@router.post("/chat/stream")
def chat_with_ai_stream(
    payload: ChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> StreamingResponse:
    """Stream an AI response via Server-Sent Events (SSE) followed by citations."""
    get_ai_rate_limiter().check_rate_limit(str(current_user["id"]))
    generator = stream_question_answer(
        db=db,
        user=current_user,
        question=payload.question,
        session_id=payload.session_id,
        subject_filter=payload.subject_filter,
    )
    return StreamingResponse(generator, media_type="text/event-stream")


@router.get("/chat/sessions", response_model=List[ChatSessionResponse])
def list_chat_sessions(
    search: Optional[str] = Query(default=None, max_length=120),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> List[ChatSessionResponse]:
    """List chat sessions belonging to the authenticated user, with optional search."""
    user_id = str(current_user["id"])
    query: Dict[str, Any] = {"user_id": user_id}

    if search and search.strip():
        escaped = re.escape(search.strip())
        matching_msg_sessions = db.chat_messages.distinct(
            "session_id",
            {
                "user_id": user_id,
                "$or": [
                    {"question": {"$regex": escaped, "$options": "i"}},
                    {"answer": {"$regex": escaped, "$options": "i"}},
                ],
            },
        )
        matching_oids = [oid for oid in (parse_object_id(sid) for sid in matching_msg_sessions) if oid is not None]
        query["$or"] = [
            {"title": {"$regex": escaped, "$options": "i"}},
            {"_id": {"$in": matching_oids}},
        ]

    sessions = list(db.chat_sessions.find(query).sort("updated_at", -1).limit(100))

    # Count messages per session in one aggregation query
    session_ids = [str(s["_id"]) for s in sessions]
    counts_map: Dict[str, int] = {}
    if session_ids:
        agg = db.chat_messages.aggregate(
            [
                {"$match": {"session_id": {"$in": session_ids}}},
                {"$group": {"_id": "$session_id", "count": {"$sum": 1}}},
            ]
        )
        counts_map = {item["_id"]: item["count"] for item in agg}

    results: List[ChatSessionResponse] = []
    for sess in sessions:
        data = serialize_mongo_doc(sess)
        data["message_count"] = counts_map.get(data["id"], 0)
        results.append(ChatSessionResponse(**data))
    return results


@router.get("/chat/{session_id}", response_model=ChatSessionDetailResponse)
def get_chat_session(
    session_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> ChatSessionDetailResponse:
    """Return a chat session and all its messages for the owning user."""
    sess_oid = parse_object_id(session_id)
    if sess_oid is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid chat session ID.")

    session = db.chat_sessions.find_one({"_id": sess_oid, "user_id": str(current_user["id"])})
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")

    messages_cursor = db.chat_messages.find({"session_id": session_id}).sort("created_at", 1)
    messages = [ChatMessageResponse(**serialize_mongo_doc(m)) for m in messages_cursor]

    sess_data = serialize_mongo_doc(session)
    sess_data["message_count"] = len(messages)
    return ChatSessionDetailResponse(
        session=ChatSessionResponse(**sess_data),
        messages=messages,
    )


@router.delete("/chat/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat_session(
    session_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> None:
    """Delete a chat session and all associated messages owned by the user."""
    sess_oid = parse_object_id(session_id)
    if sess_oid is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid chat session ID.")

    session = db.chat_sessions.find_one({"_id": sess_oid, "user_id": str(current_user["id"])})
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")

    db.chat_messages.delete_many({"session_id": session_id, "user_id": str(current_user["id"])})
    db.chat_sessions.delete_one({"_id": sess_oid})
