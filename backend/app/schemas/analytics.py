"""Dashboard summaries, analytics, and activity log schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class ActivityLogResponse(BaseModel):
    id: str
    user_id: str
    user_name: Optional[str] = None
    user_role: Optional[str] = None
    action: str
    resource_id: Optional[str] = None
    details: Optional[str] = None
    timestamp: datetime


class StatusBreakdownItem(BaseModel):
    status: str
    count: int


class CategoryBreakdownItem(BaseModel):
    category: str
    count: int


class DailyActivityItem(BaseModel):
    date: str
    questions: int
    uploads: int


class AdminDashboardResponse(BaseModel):
    total_users: int
    total_students: int
    total_teachers: int
    total_documents: int
    indexed_documents: int
    failed_documents: int
    processing_documents: int
    total_questions: int
    total_chunks: int
    recent_documents: List[Dict[str, Any]]
    recent_activity: List[ActivityLogResponse]


class AdminAnalyticsResponse(BaseModel):
    documents_by_status: List[StatusBreakdownItem]
    documents_by_type: List[CategoryBreakdownItem]
    users_by_role: List[CategoryBreakdownItem]
    daily_activity: List[DailyActivityItem]


class TeacherDashboardResponse(BaseModel):
    total_my_documents: int
    indexed_my_documents: int
    failed_my_documents: int
    student_shared_documents: int
    accessible_official_documents: int
    total_questions: int
    recent_documents: List[Dict[str, Any]]


class StudentDashboardResponse(BaseModel):
    accessible_official_documents: int
    accessible_teacher_documents: int
    total_questions: int
    total_chat_sessions: int
    recent_documents: List[Dict[str, Any]]
