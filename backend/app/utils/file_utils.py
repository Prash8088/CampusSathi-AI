"""File upload validation, magic-byte verification, hashing, and secure storage."""

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".pptx"}

ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".pptx": {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "text/markdown", "application/octet-stream"},
}


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and unsafe characters from a filename."""
    base = os.path.basename(filename or "document")
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return cleaned or "document"


def validate_magic_bytes(ext: str, content: bytes) -> None:
    """Verify file header bytes match the claimed extension."""
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if ext == ".pdf":
        if not content[:1024].lstrip().startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file header.",
            )
    elif ext in {".docx", ".pptx"}:
        if not content[:4] == b"PK\x03\x04":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid {ext.upper().lstrip('.')} archive header.",
            )
    elif ext == ".txt":
        if b"\x00" in content[:4096]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Binary data detected in TXT upload.",
            )


async def validate_and_save_upload(upload_file: UploadFile) -> Tuple[str, str, str, int, str]:
    """
    Validate an uploaded file and persist it safely to disk.

    Returns:
        (safe_original_filename, ext_without_dot, stored_file_path, size_bytes, sha256_hash)
    """
    settings = get_settings()
    safe_name = sanitize_filename(upload_file.filename or "")
    ext = Path(safe_name).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed types: PDF, DOCX, TXT, PPTX.",
        )

    content_type = (upload_file.content_type or "application/octet-stream").lower().split(";")[0].strip()
    if content_type not in ALLOWED_MIME_TYPES[ext]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MIME type '{content_type}' is not valid for {ext} files.",
        )

    # Read up to limit + 1 byte to enforce max file size without buffering huge payloads
    max_bytes = settings.max_file_size_bytes
    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await upload_file.read(1024 * 1024)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {settings.MAX_FILE_SIZE_MB} MB.",
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    validate_magic_bytes(ext, data)

    content_hash = hashlib.sha256(data).hexdigest()
    unique_name = f"{uuid.uuid4().hex}{ext}"
    upload_root = settings.upload_path.resolve()
    dest_path = (upload_root / unique_name).resolve()

    # Guard against path traversal
    if upload_root not in dest_path.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage destination path.",
        )

    dest_path.write_bytes(data)
    return safe_name, ext.lstrip("."), str(dest_path), len(data), content_hash


def remove_stored_file(file_path: str | None) -> None:
    """Safely delete a stored file from disk if it exists inside UPLOAD_DIR."""
    if not file_path:
        return
    settings = get_settings()
    try:
        target = Path(file_path).resolve()
        if settings.upload_path in target.parents and target.is_file():
            target.unlink(missing_ok=True)
    except OSError:
        pass
