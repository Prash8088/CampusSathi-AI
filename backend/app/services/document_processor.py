"""Document text extraction, OCR detection/fallback, and text cleaning service."""

import io
import logging
import re
import shutil
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import pymupdf as fitz
from docx import Document as DocxDocument
from pptx import Presentation

from app.models.constants import ExtractedTextStatus

logger = logging.getLogger(__name__)


@dataclass
class ExtractedPage:
    """Represents cleaned extracted text from a single document page or logical section."""

    page_number: int
    heading: Optional[str]
    text: str


@dataclass
class ExtractionResult:
    """Result returned by document extraction."""

    pages: List[ExtractedPage]
    extracted_text_status: ExtractedTextStatus


class DocumentProcessingError(Exception):
    """Raised when document extraction fails with a categorized status."""

    def __init__(self, message: str, text_status: ExtractedTextStatus = ExtractedTextStatus.FAILED) -> None:
        super().__init__(message)
        self.message = message
        self.text_status = text_status


def _clean_text(text: str) -> str:
    """Normalize whitespace while preserving paragraph breaks and headings."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _detect_heading(text: str) -> Optional[str]:
    """Heuristically identify a short leading heading line if present."""
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if len(stripped) <= 100 and not stripped.endswith("."):
            if stripped.startswith("#"):
                return stripped.lstrip("#").strip()
            if stripped.isupper() or re.match(r"^(chapter|unit|section|module|part|\d+\.)\b", stripped, re.I):
                return stripped
        return None
    return None


def _strip_repeated_headers_footers(pages: List[ExtractedPage]) -> List[ExtractedPage]:
    """Remove identical short header/footer lines repeated across >= 60% of multi-page PDFs."""
    if len(pages) < 3:
        return pages

    first_lines: Counter[str] = Counter()
    last_lines: Counter[str] = Counter()

    for page in pages:
        lines = [ln.strip() for ln in page.text.split("\n") if ln.strip()]
        if not lines:
            continue
        if len(lines[0]) <= 120:
            first_lines[lines[0]] += 1
        if len(lines[-1]) <= 120:
            last_lines[lines[-1]] += 1

    threshold = max(3, int(len(pages) * 0.6))
    repeated_headers = {line for line, count in first_lines.items() if count >= threshold}
    repeated_footers = {line for line, count in last_lines.items() if count >= threshold}

    if not repeated_headers and not repeated_footers:
        return pages

    cleaned_pages: List[ExtractedPage] = []
    for page in pages:
        lines = page.text.split("\n")
        if lines and lines[0].strip() in repeated_headers:
            lines = lines[1:]
        if lines and lines[-1].strip() in repeated_footers:
            lines = lines[:-1]
        new_text = _clean_text("\n".join(lines))
        if new_text:
            cleaned_pages.append(
                ExtractedPage(
                    page_number=page.page_number,
                    heading=page.heading or _detect_heading(new_text),
                    text=new_text,
                )
            )
    return cleaned_pages


def _try_ocr_pdf(doc: fitz.Document) -> List[ExtractedPage]:
    """Attempt OCR on scanned PDF pages using pytesseract if Tesseract is installed."""
    if shutil.which("tesseract") is None:
        raise DocumentProcessingError(
            "Scanned PDF detected (no selectable text). OCR engine (Tesseract) is required.",
            ExtractedTextStatus.OCR_REQUIRED,
        )

    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise DocumentProcessingError(
            "Scanned PDF detected, but OCR dependencies are unavailable.",
            ExtractedTextStatus.OCR_REQUIRED,
        ) from exc

    ocr_pages: List[ExtractedPage] = []
    for idx, page in enumerate(doc, start=1):
        pix = page.get_pixmap(dpi=200)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        text = _clean_text(pytesseract.image_to_string(img))
        if text:
            ocr_pages.append(
                ExtractedPage(
                    page_number=idx,
                    heading=_detect_heading(text),
                    text=text,
                )
            )

    if not ocr_pages:
        raise DocumentProcessingError(
            "OCR completed but no readable text could be extracted from the scanned PDF.",
            ExtractedTextStatus.EMPTY,
        )
    return ocr_pages


def _extract_pdf(file_path: Path) -> ExtractionResult:
    try:
        doc = fitz.open(str(file_path))
    except Exception as exc:
        raise DocumentProcessingError(
            f"Corrupted or unreadable PDF file: {exc}",
            ExtractedTextStatus.FAILED,
        ) from exc

    pages: List[ExtractedPage] = []
    has_images = False

    try:
        if doc.needs_pass:
            raise DocumentProcessingError(
                "Password-protected PDF files cannot be processed.",
                ExtractedTextStatus.FAILED,
            )

        for idx, page in enumerate(doc, start=1):
            if page.get_images(full=False):
                has_images = True
            raw_text = page.get_text("text") or ""
            cleaned = _clean_text(raw_text)
            if cleaned:
                pages.append(
                    ExtractedPage(
                        page_number=idx,
                        heading=_detect_heading(cleaned),
                        text=cleaned,
                    )
                )

        total_chars = sum(len(p.text) for p in pages)
        avg_chars = total_chars / max(1, doc.page_count)
        if total_chars < 20 or (has_images and avg_chars < 15):
            if has_images:
                ocr_pages = _try_ocr_pdf(doc)
                return ExtractionResult(
                    pages=_strip_repeated_headers_footers(ocr_pages),
                    extracted_text_status=ExtractedTextStatus.OCR_EXTRACTED,
                )
            raise DocumentProcessingError(
                "PDF contains no extractable text.",
                ExtractedTextStatus.EMPTY,
            )
    finally:
        doc.close()

    cleaned_pages = _strip_repeated_headers_footers(pages)
    if not cleaned_pages:
        raise DocumentProcessingError("PDF text was empty after cleaning.", ExtractedTextStatus.EMPTY)

    return ExtractionResult(
        pages=cleaned_pages,
        extracted_text_status=ExtractedTextStatus.EXTRACTED,
    )


def _extract_docx(file_path: Path) -> ExtractionResult:
    try:
        doc = DocxDocument(str(file_path))
    except Exception as exc:
        raise DocumentProcessingError(
            f"Corrupted or unreadable DOCX file: {exc}",
            ExtractedTextStatus.FAILED,
        ) from exc

    blocks: List[tuple[Optional[str], str]] = []
    current_heading: Optional[str] = None

    for para in doc.paragraphs:
        text = _clean_text(para.text)
        if not text:
            continue
        style_name = (para.style.name or "") if para.style else ""
        if style_name.lower().startswith("heading"):
            current_heading = text[:120]
        blocks.append((current_heading, text))

    for table in doc.tables:
        table_lines: List[str] = []
        for row in table.rows:
            cells = [_clean_text(cell.text).replace("\n", " ") for cell in row.cells]
            if any(cells):
                table_lines.append(" | ".join(cells))
        if table_lines:
            blocks.append((current_heading, "\n".join(table_lines)))

    if not blocks:
        raise DocumentProcessingError("DOCX document contains no text.", ExtractedTextStatus.EMPTY)

    # Group blocks into logical pages (~500 words per page) for consistent citations
    pages: List[ExtractedPage] = []
    buf: List[str] = []
    buf_heading: Optional[str] = blocks[0][0]
    word_count = 0
    page_num = 1

    for heading, text in blocks:
        words = len(text.split())
        if word_count > 0 and word_count + words > 500:
            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    heading=buf_heading,
                    text=_clean_text("\n\n".join(buf)),
                )
            )
            page_num += 1
            buf = []
            buf_heading = heading
            word_count = 0
        if buf_heading is None and heading is not None:
            buf_heading = heading
        buf.append(text)
        word_count += words

    if buf:
        pages.append(
            ExtractedPage(
                page_number=page_num,
                heading=buf_heading,
                text=_clean_text("\n\n".join(buf)),
            )
        )

    return ExtractionResult(pages=pages, extracted_text_status=ExtractedTextStatus.EXTRACTED)


def _extract_pptx(file_path: Path) -> ExtractionResult:
    try:
        prs = Presentation(str(file_path))
    except Exception as exc:
        raise DocumentProcessingError(
            f"Corrupted or unreadable PPTX file: {exc}",
            ExtractedTextStatus.FAILED,
        ) from exc

    pages: List[ExtractedPage] = []
    for slide_idx, slide in enumerate(prs.slides, start=1):
        title_text: Optional[str] = None
        if slide.shapes.title and slide.shapes.title.has_text_frame:
            title_text = _clean_text(slide.shapes.title.text_frame.text) or None

        parts: List[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = _clean_text(shape.text_frame.text)
                if txt:
                    parts.append(txt)
            elif shape.has_table:
                for row in shape.table.rows:
                    cells = [_clean_text(c.text).replace("\n", " ") for c in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = _clean_text(slide.notes_slide.notes_text_frame.text)
            if notes:
                parts.append(f"Speaker Notes: {notes}")

        combined = _clean_text("\n\n".join(parts))
        if combined:
            pages.append(
                ExtractedPage(
                    page_number=slide_idx,
                    heading=title_text or f"Slide {slide_idx}",
                    text=combined,
                )
            )

    if not pages:
        raise DocumentProcessingError("PPTX presentation contains no readable text.", ExtractedTextStatus.EMPTY)

    return ExtractionResult(pages=pages, extracted_text_status=ExtractedTextStatus.EXTRACTED)


def _extract_txt(file_path: Path) -> ExtractionResult:
    raw_bytes = file_path.read_bytes()
    decoded = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            decoded = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        raise DocumentProcessingError("Unable to decode TXT file encoding.", ExtractedTextStatus.FAILED)

    cleaned = _clean_text(decoded)
    if not cleaned:
        raise DocumentProcessingError("TXT file is empty.", ExtractedTextStatus.EMPTY)

    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    pages: List[ExtractedPage] = []
    buf: List[str] = []
    word_count = 0
    page_num = 1

    for para in paragraphs:
        words = len(para.split())
        if word_count > 0 and word_count + words > 500:
            page_text = _clean_text("\n\n".join(buf))
            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    heading=_detect_heading(page_text),
                    text=page_text,
                )
            )
            page_num += 1
            buf = []
            word_count = 0
        buf.append(para)
        word_count += words

    if buf:
        page_text = _clean_text("\n\n".join(buf))
        pages.append(
            ExtractedPage(
                page_number=page_num,
                heading=_detect_heading(page_text),
                text=page_text,
            )
        )

    return ExtractionResult(pages=pages, extracted_text_status=ExtractedTextStatus.EXTRACTED)


def extract_document_text(file_path: str, file_type: str) -> ExtractionResult:
    """Extract cleaned, page-indexed text from PDF, DOCX, PPTX, or TXT files."""
    path = Path(file_path)
    if not path.is_file():
        raise DocumentProcessingError("Stored document file could not be found.", ExtractedTextStatus.FAILED)

    ext = file_type.lower().lstrip(".")
    if ext == "pdf":
        return _extract_pdf(path)
    if ext == "docx":
        return _extract_docx(path)
    if ext == "pptx":
        return _extract_pptx(path)
    if ext == "txt":
        return _extract_txt(path)

    raise DocumentProcessingError(f"Unsupported file type '{file_type}'.", ExtractedTextStatus.FAILED)
