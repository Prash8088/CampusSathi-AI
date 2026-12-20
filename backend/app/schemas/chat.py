"""AI chat, RAG source citation, and chat session schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    session_id: Optional[str] = None
    subject_filter: Optional[str] = Field(default=None, max_length=120)


class SourceCitation(BaseModel):
    document_id: str
    document_name: str
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    excerpt: str
    similarity_score: float
    uploader_role: Optional[str] = None
    subject: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    message_id: str
    question: str
    answer: str
    found_relevant_context: bool
    sources: List[SourceCitation]
    created_at: datetime


class ChatMessageResponse(BaseModel):
    id: str
    session_id: str
    user_id: str
    question: str
    answer: str
    found_relevant_context: bool = True
    retrieved_sources: List[SourceCitation] = []
    created_at: datetime


class ChatSessionResponse(BaseModel):
    id: str
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ChatSessionDetailResponse(BaseModel):
    session: ChatSessionResponse
    messages: List[ChatMessageResponse]
