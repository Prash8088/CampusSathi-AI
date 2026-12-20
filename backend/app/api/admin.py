"""Administrator dashboard, official document management, user management, and analytics."""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.database import get_database, parse_object_id, serialize_mongo_doc
from app.core.dependencies import require_roles
from app.core.security import hash_password
from app.models.constants import DocumentVisibility, ProcessingStatus, UserRole
from app.schemas.analytics import (
    ActivityLogResponse,
    AdminAnalyticsResponse,
    AdminDashboardResponse,
    CategoryBreakdownItem,
    DailyActivityItem,
    StatusBreakdownItem,
)
from app.schemas.auth import AdminCreateUserRequest, UpdateUserStatusRequest, UserResponse
from app.schemas.document import DocumentResponse
from app.services.activity_service import log_activity
from app.services.document_service import (
    create_and_queue_document,
    delete_document_record,
    parse_document_update_request,
    update_document_record,
)

router = APIRouter(prefix="/admin", tags=["Admin"])
admin_only = require_roles(UserRole.ADMIN)


@router.get("/dashboard", response_model=AdminDashboardResponse)
def get_admin_dashboard(
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> AdminDashboardResponse:
    """Return system-wide metrics, recent documents, and recent activity logs."""
    total_users = db.users.count_documents({})
    total_students = db.users.count_documents({"role": UserRole.STUDENT.value})
    total_teachers = db.users.count_documents({"role": UserRole.TEACHER.value})
    total_documents = db.documents.count_documents({})
    indexed_documents = db.documents.count_documents(
        {"processing_status": ProcessingStatus.INDEXED_SUCCESSFULLY.value}
    )
    failed_documents = db.documents.count_documents(
        {"processing_status": ProcessingStatus.FAILED.value}
    )
    processing_documents = db.documents.count_documents(
        {
            "processing_status": {
                "$nin": [
                    ProcessingStatus.INDEXED_SUCCESSFULLY.value,
                    ProcessingStatus.FAILED.value,
                ]
            }
        }
    )
    total_questions = db.chat_messages.count_documents({})

    chunk_agg = list(
        db.documents.aggregate([{"$group": {"_id": None, "total": {"$sum": "$chunk_count"}}}])
    )
    total_chunks = int(chunk_agg[0]["total"]) if chunk_agg else 0

    recent_docs = [
        serialize_mongo_doc(d)
        for d in db.documents.find({}).sort("uploaded_at", -1).limit(6)
    ]
    recent_logs = [
        ActivityLogResponse(**serialize_mongo_doc(log))
        for log in db.activity_logs.find({}).sort("timestamp", -1).limit(12)
    ]

    return AdminDashboardResponse(
        total_users=total_users,
        total_students=total_students,
        total_teachers=total_teachers,
        total_documents=total_documents,
        indexed_documents=indexed_documents,
        failed_documents=failed_documents,
        processing_documents=processing_documents,
        total_questions=total_questions,
        total_chunks=total_chunks,
        recent_documents=recent_docs,
        recent_activity=recent_logs,
    )


@router.post("/documents/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_official_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(...),
    document_type: str = Form(default="regulation"),
    visibility: str = Form(default=DocumentVisibility.OFFICIAL_PUBLIC.value),
    subject: Optional[str] = Form(default=None),
    topic: Optional[str] = Form(default=None),
    description: Optional[str] = Form(default=None),
    academic_year: Optional[str] = Form(default=None),
    semester: Optional[str] = Form(default=None),
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> DocumentResponse:
    """Upload an official university document and trigger automatic RAG indexing."""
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
def list_all_documents(
    search: Optional[str] = Query(default=None, max_length=120),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    document_type: Optional[str] = Query(default=None),
    uploader_role: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> List[DocumentResponse]:
    """List all official and teacher-uploaded documents across the platform."""
    query: Dict[str, Any] = {}
    if status_filter:
        query["processing_status"] = status_filter
    if document_type:
        query["document_type"] = document_type
    if uploader_role:
        query["uploader_role"] = uploader_role
    if search and search.strip():
        escaped = re.escape(search.strip())
        query["$or"] = [
            {"title": {"$regex": escaped, "$options": "i"}},
            {"subject": {"$regex": escaped, "$options": "i"}},
            {"original_filename": {"$regex": escaped, "$options": "i"}},
        ]

    docs = db.documents.find(query).sort("uploaded_at", -1)
    return [DocumentResponse(**serialize_mongo_doc(d)) for d in docs]


@router.put("/documents/{doc_id}", response_model=DocumentResponse)
async def update_any_document(
    doc_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> DocumentResponse:
    """Update any document's metadata or replace its file with full vector sync."""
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
def delete_any_document(
    doc_id: str,
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> None:
    """Delete a document and purge its vectors and stored file."""
    delete_document_record(db=db, doc_id=doc_id, user=current_user)


@router.get("/users", response_model=List[UserResponse])
def list_users(
    role: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> List[UserResponse]:
    """List user accounts with optional role and text search filters."""
    query: Dict[str, Any] = {}
    if role:
        query["role"] = role
    if search and search.strip():
        escaped = re.escape(search.strip())
        query["$or"] = [
            {"name": {"$regex": escaped, "$options": "i"}},
            {"email": {"$regex": escaped, "$options": "i"}},
            {"department": {"$regex": escaped, "$options": "i"}},
        ]

    users = []
    for u in db.users.find(query).sort("created_at", -1):
        data = serialize_mongo_doc(u)
        data.pop("password_hash", None)
        users.append(UserResponse(**data))
    return users


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user_account(
    payload: AdminCreateUserRequest,
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> UserResponse:
    """Allow admin to provision a new admin, teacher, or student account."""
    email = payload.email.strip().lower()
    now = datetime.now(timezone.utc)
    doc = {
        "name": payload.name.strip(),
        "email": email,
        "password_hash": hash_password(payload.password),
        "role": payload.role,
        "department": payload.department.strip() if payload.department else None,
        "semester": payload.semester.strip() if payload.semester else None,
        "created_at": now,
        "is_active": True,
    }
    try:
        res = db.users.insert_one(doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    created = serialize_mongo_doc(db.users.find_one({"_id": res.inserted_id}))
    created.pop("password_hash", None)

    log_activity(
        db=db,
        user_id=str(current_user["id"]),
        action="USER_CREATED_BY_ADMIN",
        resource_id=created["id"],
        details=f"Created {created['role']} account ({created['email']})",
        user_name=current_user.get("name"),
        user_role=current_user.get("role"),
    )
    return UserResponse(**created)


@router.put("/users/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: str,
    payload: UpdateUserStatusRequest,
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> UserResponse:
    """Activate or deactivate a teacher or student account."""
    if user_id == str(current_user["id"]) and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own admin account.",
        )

    oid = parse_object_id(user_id)
    if oid is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user ID.")

    res = db.users.find_one_and_update(
        {"_id": oid},
        {"$set": {"is_active": payload.is_active}},
        return_document=ReturnDocument.AFTER,
    )
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    data = serialize_mongo_doc(res)
    data.pop("password_hash", None)

    log_activity(
        db=db,
        user_id=str(current_user["id"]),
        action="USER_STATUS_UPDATED",
        resource_id=user_id,
        details=f"Set is_active={payload.is_active} for {data['email']}",
        user_name=current_user.get("name"),
        user_role=current_user.get("role"),
    )
    return UserResponse(**data)


@router.get("/analytics", response_model=AdminAnalyticsResponse)
def get_admin_analytics(
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> AdminAnalyticsResponse:
    """Return aggregated analytics for charts on the admin dashboard."""
    status_agg = db.documents.aggregate(
        [{"$group": {"_id": "$processing_status", "count": {"$sum": 1}}}]
    )
    documents_by_status = [
        StatusBreakdownItem(status=item["_id"] or "Unknown", count=item["count"])
        for item in status_agg
    ]

    type_agg = db.documents.aggregate(
        [{"$group": {"_id": "$document_type", "count": {"$sum": 1}}}]
    )
    documents_by_type = [
        CategoryBreakdownItem(category=item["_id"] or "other", count=item["count"])
        for item in type_agg
    ]

    role_agg = db.users.aggregate(
        [{"$group": {"_id": "$role", "count": {"$sum": 1}}}]
    )
    users_by_role = [
        CategoryBreakdownItem(category=item["_id"] or "unknown", count=item["count"])
        for item in role_agg
    ]

    # 7-day rolling window of questions & document uploads
    today = datetime.now(timezone.utc).date()
    start_dt = datetime.combine(today - timedelta(days=6), datetime.min.time(), tzinfo=timezone.utc)

    q_agg = {
        item["_id"]: item["count"]
        for item in db.chat_messages.aggregate(
            [
                {"$match": {"created_at": {"$gte": start_dt}}},
                {
                    "$group": {
                        "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
                        "count": {"$sum": 1},
                    }
                },
            ]
        )
    }
    u_agg = {
        item["_id"]: item["count"]
        for item in db.documents.aggregate(
            [
                {"$match": {"uploaded_at": {"$gte": start_dt}}},
                {
                    "$group": {
                        "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$uploaded_at"}},
                        "count": {"$sum": 1},
                    }
                },
            ]
        )
    }

    daily_activity: List[DailyActivityItem] = []
    for offset in range(6, -1, -1):
        day_str = (today - timedelta(days=offset)).isoformat()
        daily_activity.append(
            DailyActivityItem(
                date=day_str,
                questions=q_agg.get(day_str, 0),
                uploads=u_agg.get(day_str, 0),
            )
        )

    return AdminAnalyticsResponse(
        documents_by_status=documents_by_status,
        documents_by_type=documents_by_type,
        users_by_role=users_by_role,
        daily_activity=daily_activity,
    )


@router.get("/activity-logs", response_model=List[ActivityLogResponse])
def get_activity_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(admin_only),
    db: Database = Depends(get_database),
) -> List[ActivityLogResponse]:
    """Return recent system activity logs."""
    logs = db.activity_logs.find({}).sort("timestamp", -1).limit(limit)
    return [ActivityLogResponse(**serialize_mongo_doc(item)) for item in logs]
