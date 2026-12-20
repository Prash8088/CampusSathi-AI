"""Configurable, structure-aware text chunking service."""

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.services.document_processor import ExtractedPage


@dataclass
class TextChunk:
    """A single text chunk paired with complete provenance and permission metadata."""

    chunk_id: str
    text: str
    metadata: Dict[str, Any]


def _estimate_tokens(text: str) -> int:
    """Approximate LLM token count (~1.33 tokens per whitespace-delimited word)."""
    words = len(text.split())
    return max(1, int(words * 1.33))


def _split_into_units(text: str) -> List[str]:
    """Split text into paragraphs, falling back to sentences for oversized paragraphs."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    units: List[str] = []
    for para in paragraphs:
        if _estimate_tokens(para) <= 300:
            units.append(para)
        else:
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", para) if s.strip()]
            for sent in sentences:
                if _estimate_tokens(sent) <= 300:
                    units.append(sent)
                else:
                    # Hard-split extraordinarily long single lines by word count
                    words = sent.split()
                    step = 180
                    for i in range(0, len(words), step):
                        units.append(" ".join(words[i : i + step]))
    return units


def chunk_extracted_pages(
    pages: List[ExtractedPage],
    doc_metadata: Dict[str, Any],
    chunk_size_tokens: Optional[int] = None,
    chunk_overlap_tokens: Optional[int] = None,
) -> List[TextChunk]:
    """
    Split extracted pages into overlapping chunks while preserving page citations and metadata.
    """
    settings = get_settings()
    max_tokens = chunk_size_tokens or settings.CHUNK_SIZE_TOKENS
    overlap_tokens = chunk_overlap_tokens or settings.CHUNK_OVERLAP_TOKENS

    document_id = str(doc_metadata["document_id"])
    chunks: List[TextChunk] = []
    chunk_counter = 0

    current_units: List[str] = []
    current_tokens = 0
    current_page: Optional[int] = None
    current_heading: Optional[str] = None

    def flush_chunk() -> None:
        nonlocal chunk_counter
        if not current_units:
            return
        chunk_text = "\n\n".join(current_units).strip()
        if not chunk_text:
            return
        chunk_counter += 1
        meta = {
            "document_id": document_id,
            "document_name": str(doc_metadata.get("title") or doc_metadata.get("original_filename") or "Document"),
            "original_filename": str(doc_metadata.get("original_filename") or ""),
            "page_number": int(current_page or 1),
            "chunk_number": chunk_counter,
            "section_heading": str(current_heading or ""),
            "uploader_id": str(doc_metadata.get("uploaded_by") or ""),
            "uploader_role": str(doc_metadata.get("uploader_role") or ""),
            "is_official": bool(doc_metadata.get("is_official", False)),
            "subject": str(doc_metadata.get("subject") or ""),
            "document_type": str(doc_metadata.get("document_type") or "other"),
            "visibility": str(doc_metadata.get("visibility") or "private"),
            "accessible_to_students": bool(doc_metadata.get("accessible_to_students", False)),
            "accessible_to_teachers": bool(doc_metadata.get("accessible_to_teachers", False)),
            "academic_year": str(doc_metadata.get("academic_year") or ""),
            "semester": str(doc_metadata.get("semester") or ""),
        }
        chunks.append(
            TextChunk(
                chunk_id=f"{document_id}_chunk_{chunk_counter}",
                text=chunk_text,
                metadata=meta,
            )
        )

    for page in pages:
        units = _split_into_units(page.text)
        for unit in units:
            unit_tokens = _estimate_tokens(unit)

            if current_units and (current_tokens + unit_tokens > max_tokens):
                flush_chunk()

                # Retain trailing units up to overlap_tokens for contextual continuity
                overlap_buf: List[str] = []
                overlap_tok = 0
                for prev in reversed(current_units):
                    ptok = _estimate_tokens(prev)
                    if overlap_tok + ptok > overlap_tokens and overlap_buf:
                        break
                    overlap_buf.insert(0, prev)
                    overlap_tok += ptok

                current_units = overlap_buf
                current_tokens = overlap_tok
                current_page = page.page_number
                current_heading = page.heading or current_heading

            if not current_units:
                current_page = page.page_number
                current_heading = page.heading

            current_units.append(unit)
            current_tokens += unit_tokens
            if page.heading:
                current_heading = page.heading

    flush_chunk()
    return chunks
