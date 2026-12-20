"""FastAPI authentication and role-based access control dependencies."""

from typing import Any, Callable, Dict

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.core.database import get_database, parse_object_id, serialize_mongo_doc
from app.core.security import decode_access_token
from app.models.constants import DocumentVisibility, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Database = Depends(get_database),
) -> Dict[str, Any]:
    """Authenticate caller from Bearer JWT and load active user from MongoDB."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    payload = decode_access_token(credentials.credentials)
    user_id = parse_object_id(payload["sub"])
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier in token.",
        )

    user = db.users.find_one({"_id": user_id})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account no longer exists.",
        )

    if not user.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact an administrator.",
        )

    serialized = serialize_mongo_doc(user)
    serialized.pop("password_hash", None)
    return serialized


def require_roles(*allowed_roles: UserRole) -> Callable[[Dict[str, Any]], Dict[str, Any]]:
    """Return a dependency enforcing that the authenticated user holds one of allowed_roles."""
    allowed_values = {role.value for role in allowed_roles}

    def role_checker(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if current_user.get("role") not in allowed_values:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return current_user

    return role_checker


def can_user_access_document(user: Dict[str, Any], document: Dict[str, Any]) -> bool:
    """Enforce document-level read/preview/retrieval permissions."""
    role = user.get("role")
    user_id = user.get("id") or str(user.get("_id", ""))

    if role == UserRole.ADMIN.value:
        return True

    if role == UserRole.TEACHER.value:
        if document.get("uploaded_by") == user_id:
            return True
        if document.get("is_official") and document.get("visibility") == DocumentVisibility.OFFICIAL_PUBLIC.value:
            return True
        return bool(document.get("accessible_to_teachers", False))

    if role == UserRole.STUDENT.value:
        return bool(document.get("accessible_to_students", False))

    return False


def can_user_modify_document(user: Dict[str, Any], document: Dict[str, Any]) -> bool:
    """Enforce document-level update/delete/reprocess permissions."""
    role = user.get("role")
    user_id = user.get("id") or str(user.get("_id", ""))

    if role == UserRole.ADMIN.value:
        return True

    if role == UserRole.TEACHER.value:
        return (
            not document.get("is_official", False)
            and document.get("uploaded_by") == user_id
        )

    return False
