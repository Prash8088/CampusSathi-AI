"""Teacher dashboard and personal educational material management endpoints."""

import re
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)
from pymongo.database import Database

from app.core.database import get_database, serialize_mongo_doc
from app.core.dependencies import require_roles
from app.models.constants import DocumentVisibility, ProcessingStatus, UserRole
from app.schemas.analytics import TeacherDashboardResponse
from app.schemas.document import DocumentResponse
from app.services.document_service import (
    create_and_queue_document,
    delete_document_record,
    parse_document_update_request,
    update_document_record,
)

router = APIRouter(prefix="/teacher", tags=["Teacher"])
teacher_only = require_roles(UserRole.TEACHER)


@router.get("/dashboard", response_model=TeacherDashboardResponse)
def get_teacher_dashboard(
    current_user: Dict[str, Any] = Depends(teacher_only),
    db: Database = Depends(get_database),
) -> TeacherDashboardResponse:
    """Return teacher-specific metrics and recent uploaded teaching resources."""
    teacher_id = str(current_user["id"])

    total_my_documents = db.documents.count_documents({"uploaded_by": teacher_id})
    indexed_my_documents = db.documents.count_documents(
        {
            "uploaded_by": teacher_id,
            "processing_status": ProcessingStatus.INDEXED_SUCCESSFULLY.value,
        }
    )
    failed_my_documents = db.documents.count_documents(
        {
            "uploaded_by": teacher_id,
            "processing_status": ProcessingStatus.FAILED.value,
        }
    )
    student_shared_documents = db.documents.count_documents(
        {"uploaded_by": teacher_id, "accessible_to_students": True}
    )
    accessible_official_documents = db.documents.count_documents(
        {
            "is_official": True,
            "visibility": DocumentVisibility.OFFICIAL_PUBLIC.value,
            "processing_status": ProcessingStatus.INDEXED_SUCCESSFULLY.value,
        }
    )
    total_questions = db.chat_messages.count_documents({"user_id": teacher_id})

    recent_docs = [
        serialize_mongo_doc(d)
        for d in db.documents.find({"uploaded_by": teacher_id}).sort("uploaded_at", -1).limit(6)
    ]

    return TeacherDashboardResponse(
        total_my_documents=total_my_documents,
        indexed_my_documents=indexed_my_documents,
        failed_my_documents=failed_my_documents,
        student_shared_documents=student_shared_documents,
        accessible_official_documents=accessible_official_documents,
        total_questions=total_questions,
        recent_documents=recent_docs,
    )


@router.post("/documents/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_teacher_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(...),
    document_type: str = Form(default="subject_notes"),
    visibility: str = Form(default=DocumentVisibility.PRIVATE.value),
    subject: Optional[str] = Form(default=None),
    topic: Optional[str] = Form(default=None),
    description: Optional[str] = Form(default=None),
    academic_year: Optional[str] = Form(default=None),
    semester: Optional[str] = Form(default=None),
    current_user: Dict[str, Any] = Depends(teacher_only),
    db: Database = Depends(get_database),
) -> DocumentResponse:
    """Upload a teacher's own subject notes, assignments, or study materials."""
    created = await create_and_queue_document(
        db=db,
        background_tasks=background_tasks,
        user=current_user,
        file=file,
        title=title,
        document_type=document_type,
        visibility_raw=visibility,
        subject=subject,
        topic=topic,
        description=description,
        academic_year=academic_year,
        semester=semester,
    )
    return DocumentResponse(**created)


@router.get("/documents", response_model=List[DocumentResponse])
def list_teacher_documents(
    scope: str = Query(default="mine", pattern="^(mine|accessible|all)$"),
    search: Optional[str] = Query(default=None, max_length=120),
    document_type: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(teacher_only),
    db: Database = Depends(get_database),
) -> List[DocumentResponse]:
    """
    List teacher documents:
    - scope='mine': only documents uploaded by this teacher
    - scope='accessible': official public documents + peer teacher docs shared with teachers
    - scope='all': both own and accessible documents
    """
    teacher_id = str(current_user["id"])

    if scope == "mine":
        access_filter: Dict[str, Any] = {"uploaded_by": teacher_id}
    elif scope == "accessible":
        access_filter = {
            "$and": [
                {"uploaded_by": {"$ne": teacher_id}},
                {
                    "$or": [
                        {
                            "is_official": True,
                            "visibility": DocumentVisibility.OFFICIAL_PUBLIC.value,
                        },
                        {"accessible_to_teachers": True},
                    ]
                },
            ]
        }
    else:
        access_filter = {
            "$or": [
                {"uploaded_by": teacher_id},
                {
                    "is_official": True,
                    "visibility": DocumentVisibility.OFFICIAL_PUBLIC.value,
                },
                {"accessible_to_teachers": True},
            ]
        }

    clauses: List[Dict[str, Any]] = [access_filter]
    if document_type:
        clauses.append({"document_type": document_type})
    if search and search.strip():
        escaped = re.escape(search.strip())
        clauses.append(
            {
                "$or": [
                    {"title": {"$regex": escaped, "$options": "i"}},
                    {"subject": {"$regex": escaped, "$options": "i"}},
                    {"topic": {"$regex": escaped, "$options": "i"}},
                ]
            }
        )

    query = clauses[0] if len(clauses) == 1 else {"$and": clauses}
    docs = db.documents.find(query).sort("uploaded_at", -1)
    return [DocumentResponse(**serialize_mongo_doc(d)) for d in docs]


@router.put("/documents/{doc_id}", response_model=DocumentResponse)
async def update_teacher_document(
    doc_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(teacher_only),
    db: Database = Depends(get_database),
) -> DocumentResponse:
    """Update a teacher's own document metadata or file."""
    payload = await parse_document_update_request(request)
    updated = await update_document_record(
        db=db,
        background_tasks=background_tasks,
        doc_id=doc_id,
        user=current_user,
        **payload,
    )
    return DocumentResponse(**updated)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_teacher_document(
    doc_id: str,
    current_user: Dict[str, Any] = Depends(teacher_only),
    db: Database = Depends(get_database),
) -> None:
    """Delete a teacher's own document and remove its chunks from ChromaDB."""
    delete_document_record(db=db, doc_id=doc_id, user=current_user)
