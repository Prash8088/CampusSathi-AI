"""Student dashboard and accessible knowledge resource endpoints."""

import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pymongo.database import Database

from app.core.database import get_database, serialize_mongo_doc
from app.core.dependencies import require_roles
from app.models.constants import ProcessingStatus, UserRole
from app.schemas.analytics import StudentDashboardResponse
from app.schemas.document import DocumentResponse

router = APIRouter(prefix="/student", tags=["Student"])
student_only = require_roles(UserRole.STUDENT)


@router.get("/dashboard", response_model=StudentDashboardResponse)
def get_student_dashboard(
    current_user: Dict[str, Any] = Depends(student_only),
    db: Database = Depends(get_database),
) -> StudentDashboardResponse:
    """Return student-accessible resource counts and personal AI usage stats."""
    student_id = str(current_user["id"])

    accessible_official_documents = db.documents.count_documents(
        {
            "is_official": True,
            "accessible_to_students": True,
            "processing_status": ProcessingStatus.INDEXED_SUCCESSFULLY.value,
        }
    )
    accessible_teacher_documents = db.documents.count_documents(
        {
            "is_official": False,
            "accessible_to_students": True,
            "processing_status": ProcessingStatus.INDEXED_SUCCESSFULLY.value,
        }
    )
    total_questions = db.chat_messages.count_documents({"user_id": student_id})
    total_chat_sessions = db.chat_sessions.count_documents({"user_id": student_id})

    recent_docs = [
        serialize_mongo_doc(d)
        for d in db.documents.find(
            {
                "accessible_to_students": True,
                "processing_status": ProcessingStatus.INDEXED_SUCCESSFULLY.value,
            }
        )
        .sort("uploaded_at", -1)
        .limit(6)
    ]

    return StudentDashboardResponse(
        accessible_official_documents=accessible_official_documents,
        accessible_teacher_documents=accessible_teacher_documents,
        total_questions=total_questions,
        total_chat_sessions=total_chat_sessions,
        recent_documents=recent_docs,
    )


@router.get("/documents", response_model=List[DocumentResponse])
def list_student_documents(
    search: Optional[str] = Query(default=None, max_length=120),
    document_type: Optional[str] = Query(default=None),
    subject: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None, pattern="^(official|teacher)$"),
    current_user: Dict[str, Any] = Depends(student_only),
    db: Database = Depends(get_database),
) -> List[DocumentResponse]:
    """List official university documents and teacher materials shared with students."""
    query: Dict[str, Any] = {
        "accessible_to_students": True,
        "processing_status": ProcessingStatus.INDEXED_SUCCESSFULLY.value,
    }
    if document_type:
        query["document_type"] = document_type
    if subject:
        query["subject"] = subject
    if source == "official":
        query["is_official"] = True
    elif source == "teacher":
        query["is_official"] = False

    if search and search.strip():
        escaped = re.escape(search.strip())
        query["$or"] = [
            {"title": {"$regex": escaped, "$options": "i"}},
            {"subject": {"$regex": escaped, "$options": "i"}},
            {"topic": {"$regex": escaped, "$options": "i"}},
            {"description": {"$regex": escaped, "$options": "i"}},
        ]

    docs = db.documents.find(query).sort("uploaded_at", -1)
    return [DocumentResponse(**serialize_mongo_doc(d)) for d in docs]
