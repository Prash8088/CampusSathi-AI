"""Pytest fixtures for isolated MongoDB, ChromaDB, and upload directory testing."""

import os
import shutil
import tempfile
from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app modules
TEST_TMP_ROOT = Path(tempfile.mkdtemp(prefix="campussathi_test_"))
os.environ["MONGODB_DB_NAME"] = "campussathi_ai_test"
os.environ["UPLOAD_DIR"] = str(TEST_TMP_ROOT / "uploads")
os.environ["CHROMA_PERSIST_DIR"] = str(TEST_TMP_ROOT / "chroma_db")
os.environ["CHROMA_COLLECTION_NAME"] = "campussathi_test_docs"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-campussathi-integration-suite-32chars"
os.environ["GEMINI_API_KEY"] = ""
os.environ["AI_RATE_LIMIT_REQUESTS"] = "200"

from app.core.config import get_settings  # noqa: E402
from app.core.database import db_manager, seed_default_admin  # noqa: E402
from app.main import app  # noqa: E402
from app.services.vector_store import vector_store  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_root() -> Generator[None, None, None]:
    yield
    vector_store.reset_connection()
    db_manager.close()
    shutil.rmtree(TEST_TMP_ROOT, ignore_errors=True)


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Provide a TestClient with a fresh test database and fresh Chroma collection per test module/case."""
    get_settings.cache_clear()
    db = db_manager.connect()

    # Clean MongoDB collections for deterministic test state
    for name in ("users", "documents", "document_pages", "chat_sessions", "chat_messages", "activity_logs"):
        db[name].delete_many({})

    # Reset ChromaDB collection
    vector_store.reset_connection()
    collection = vector_store._get_collection()
    existing_ids = collection.get(include=[])["ids"]
    if existing_ids:
        collection.delete(ids=existing_ids)

    seed_default_admin(db)

    with TestClient(app) as test_client:
        yield test_client
