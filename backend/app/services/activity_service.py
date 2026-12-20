"""System activity logging service."""

from datetime import datetime, timezone
from typing import Optional

from pymongo.database import Database


def log_activity(
    db: Database,
    user_id: str,
    action: str,
    resource_id: Optional[str] = None,
    details: Optional[str] = None,
    user_name: Optional[str] = None,
    user_role: Optional[str] = None,
) -> None:
    """Persist an auditable activity log entry in MongoDB."""
    db.activity_logs.insert_one(
        {
            "user_id": user_id,
            "user_name": user_name,
            "user_role": user_role,
            "action": action,
            "resource_id": resource_id,
            "details": details,
            "timestamp": datetime.now(timezone.utc),
        }
    )
