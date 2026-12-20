"""Shared domain constants for roles, document statuses, visibility, and types."""

from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    TEACHER = "teacher"
    STUDENT = "student"


class ProcessingStatus(str, Enum):
    UPLOADED = "Uploaded"
    PROCESSING = "Processing"
    EXTRACTING_TEXT = "Extracting text"
    GENERATING_EMBEDDINGS = "Generating embeddings"
    INDEXING = "Indexing"
    INDEXED_SUCCESSFULLY = "Indexed successfully"
    FAILED = "Failed"


class ExtractedTextStatus(str, Enum):
    PENDING = "PENDING"
    EXTRACTED = "EXTRACTED"
    OCR_EXTRACTED = "OCR_EXTRACTED"
    OCR_REQUIRED = "OCR_REQUIRED"
    EMPTY = "EMPTY"
    FAILED = "FAILED"


class DocumentVisibility(str, Enum):
    OFFICIAL_PUBLIC = "official_public"
    ADMIN_ONLY = "admin_only"
    PRIVATE = "private"
    TEACHERS_ONLY = "teachers_only"
    STUDENTS_ONLY = "students_only"
    STUDENTS_AND_TEACHERS = "students_and_teachers"


ADMIN_VISIBILITIES = {
    DocumentVisibility.OFFICIAL_PUBLIC,
    DocumentVisibility.ADMIN_ONLY,
}

TEACHER_VISIBILITIES = {
    DocumentVisibility.PRIVATE,
    DocumentVisibility.TEACHERS_ONLY,
    DocumentVisibility.STUDENTS_ONLY,
    DocumentVisibility.STUDENTS_AND_TEACHERS,
}

DOCUMENT_TYPES = {
    "regulation",
    "syllabus",
    "academic_calendar",
    "notice",
    "exam_notification",
    "attendance_policy",
    "scholarship",
    "placement",
    "subject_notes",
    "study_material",
    "assignment",
    "reference_pdf",
    "teaching_resource",
    "other",
}


def resolve_access_flags(visibility: DocumentVisibility, is_official: bool) -> tuple[bool, bool]:
    """Return (accessible_to_students, accessible_to_teachers) booleans for a visibility mode."""
    if is_official:
        if visibility == DocumentVisibility.OFFICIAL_PUBLIC:
            return True, True
        return False, False

    if visibility == DocumentVisibility.PRIVATE:
        return False, False
    if visibility == DocumentVisibility.TEACHERS_ONLY:
        return False, True
    if visibility == DocumentVisibility.STUDENTS_ONLY:
        return True, False
    if visibility == DocumentVisibility.STUDENTS_AND_TEACHERS:
        return True, True
    return False, False
