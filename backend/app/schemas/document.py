"""Document upload, metadata, status, and preview schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.constants import DocumentVisibility


class DocumentMetadataUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    subject: Optional[str] = Field(default=None, max_length=120)
    topic: Optional[str] = Field(default=None, max_length=160)
    document_type: Optional[str] = Field(default=None, max_length=60)
    description: Optional[str] = Field(default=None, max_length=1000)
    academic_year: Optional[str] = Field(default=None, max_length=40)
    semester: Optional[str] = Field(default=None, max_length=40)
    visibility: Optional[DocumentVisibility] = None


class DocumentResponse(BaseModel):
    id: str
    title: str
    original_filename: str
    file_type: str
    file_size_bytes: int = 0
    uploaded_by: str
    uploader_name: Optional[str] = None
    uploader_role: str
    is_official: bool = False
    subject: Optional[str] = None
    topic: Optional[str] = None
    document_type: str
    description: Optional[str] = None
    academic_year: Optional[str] = None
    semester: Optional[str] = None
    visibility: str
    accessible_to_students: bool
    accessible_to_teachers: bool
    processing_status: str
    extracted_text_status: str
    error_message: Optional[str] = None
    page_count: int = 0
    chunk_count: int = 0
    uploaded_at: datetime
    updated_at: datetime


class DocumentStatusResponse(BaseModel):
    id: str
    title: str
    processing_status: str
    extracted_text_status: str
    error_message: Optional[str] = None
    page_count: int = 0
    chunk_count: int = 0
    updated_at: datetime


class DocumentPreviewPage(BaseModel):
    page_number: int
    heading: Optional[str] = None
    text: str


class DocumentPreviewResponse(BaseModel):
    id: str
    title: str
    original_filename: str
    file_type: str
    processing_status: str
    extracted_text_status: str
    page_count: int
    pages: List[DocumentPreviewPage]
