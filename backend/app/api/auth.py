"""Authentication endpoints: register, login, and current-user profile."""

from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.database import get_database, serialize_mongo_doc
from app.core.dependencies import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.schemas.auth import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.activity_service import log_activity

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_user_response(user_doc: Dict[str, Any]) -> UserResponse:
    serialized = serialize_mongo_doc(user_doc)
    serialized.pop("password_hash", None)
    return UserResponse(**serialized)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Database = Depends(get_database)) -> TokenResponse:
    """Register a new student or teacher account."""
    email = payload.email.strip().lower()
    if db.users.find_one({"email": email}, {"_id": 1}):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    now = datetime.now(timezone.utc)
    user_doc = {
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
        res = db.users.insert_one(user_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    created = db.users.find_one({"_id": res.inserted_id})
    user_resp = _to_user_response(created)

    log_activity(
        db=db,
        user_id=user_resp.id,
        action="USER_REGISTERED",
        resource_id=user_resp.id,
        details=f"Registered {user_resp.role} account ({user_resp.email})",
        user_name=user_resp.name,
        user_role=user_resp.role,
    )

    token = create_access_token(subject=user_resp.id, role=user_resp.role)
    return TokenResponse(access_token=token, user=user_resp)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, db: Database = Depends(get_database)) -> TokenResponse:
    """Authenticate user credentials and issue a signed JWT access token."""
    email = payload.email.strip().lower()
    user = db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact an administrator.",
        )

    user_resp = _to_user_response(user)
    log_activity(
        db=db,
        user_id=user_resp.id,
        action="USER_LOGIN",
        resource_id=user_resp.id,
        details=f"{user_resp.role} signed in",
        user_name=user_resp.name,
        user_role=user_resp.role,
    )

    token = create_access_token(subject=user_resp.id, role=user_resp.role)
    return TokenResponse(access_token=token, user=user_resp)


@router.get("/me", response_model=UserResponse)
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return UserResponse(**current_user)
