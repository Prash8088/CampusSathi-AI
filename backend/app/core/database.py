"""MongoDB connection, collection accessors, index creation, and admin seeding."""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.constants import UserRole

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages MongoDB client lifecycle and database instance."""

    def __init__(self) -> None:
        self._client: Optional[MongoClient] = None
        self._db: Optional[Database] = None

    def connect(self) -> Database:
        if self._client is None:
            settings = get_settings()
            self._client = MongoClient(
                settings.MONGODB_URI,
                serverSelectionTimeoutMS=5000,
            )
            # Trigger lightweight server check
            self._client.admin.command("ping")
            self._db = self._client[settings.MONGODB_DB_NAME]
            self._ensure_indexes(self._db)
            logger.info("Connected to MongoDB database '%s'", settings.MONGODB_DB_NAME)
        return self._db  # type: ignore[return-value]

    def get_db(self) -> Database:
        if self._db is None:
            return self.connect()
        return self._db

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
            self._db = None
            logger.info("Closed MongoDB connection")

    def _ensure_indexes(self, db: Database) -> None:
        """Create required MongoDB indexes if they do not exist."""
        db.users.create_index([("email", ASCENDING)], unique=True)
        db.users.create_index([("role", ASCENDING)])

        db.documents.create_index([("uploaded_by", ASCENDING)])
        db.documents.create_index([("processing_status", ASCENDING)])
        db.documents.create_index([("visibility", ASCENDING)])
        db.documents.create_index([("accessible_to_students", ASCENDING)])
        db.documents.create_index([("accessible_to_teachers", ASCENDING)])
        db.documents.create_index([("content_hash", ASCENDING)])
        db.documents.create_index([("uploaded_at", DESCENDING)])

        db.chat_sessions.create_index([("user_id", ASCENDING), ("updated_at", DESCENDING)])
        db.chat_messages.create_index([("session_id", ASCENDING), ("created_at", ASCENDING)])
        db.chat_messages.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])

        db.activity_logs.create_index([("timestamp", DESCENDING)])
        db.activity_logs.create_index([("user_id", ASCENDING), ("timestamp", DESCENDING)])


db_manager = DatabaseManager()


def get_database() -> Database:
    """FastAPI dependency returning the active MongoDB database."""
    return db_manager.get_db()


def parse_object_id(value: str) -> Optional[ObjectId]:
    """Safely parse a string into a BSON ObjectId."""
    if not value or not ObjectId.is_valid(value):
        return None
    return ObjectId(value)


def serialize_mongo_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Convert MongoDB document _id into a string id field without mutating input."""
    if not doc:
        return doc
    result = dict(doc)
    if "_id" in result:
        result["id"] = str(result.pop("_id"))
    return result


def seed_default_admin(db: Database) -> None:
    """Create the initial admin account if it does not already exist."""
    settings = get_settings()
    email = settings.SEED_ADMIN_EMAIL.strip().lower()
    existing = db.users.find_one({"email": email})
    if existing:
        return

    now = datetime.now(timezone.utc)
    db.users.insert_one(
        {
            "name": settings.SEED_ADMIN_NAME,
            "email": email,
            "password_hash": hash_password(settings.SEED_ADMIN_PASSWORD),
            "role": UserRole.ADMIN.value,
            "department": "Administration",
            "semester": None,
            "created_at": now,
            "is_active": True,
        }
    )
    logger.info("Seeded default admin account (%s)", email)
