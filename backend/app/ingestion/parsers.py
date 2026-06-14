"""Text extraction from resume files.

Each parser returns a :class:`ParseResult` so callers can handle corrupt files
gracefully (partial ingestion is allowed) instead of crashing the request.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

PDF_EXTS = {".pdf"}
DOCX_EXTS = {".docx"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".bmp"}
SUPPORTED_EXTS = PDF_EXTS | DOCX_EXTS | IMAGE_EXTS

# Resource caps for untrusted uploads. A 10 MB file can still decompress into a
# huge page count or text blob, so bound what we read to protect memory/CPU. A
# real resume is comfortably under these limits.
MAX_PDF_PAGES = 100
MAX_PARSED_TEXT_CHARS = 200_000


class UnsupportedFileTypeError(ValueError):
    """Raised when a file extension is not a supported resume format."""


@dataclass
class ParseResult:
    ok: bool
    text: str = ""
    error: str = ""


def is_supported_file(filename: str | Path) -> bool:
    """True if the file's extension is a resume format we can parse."""
    return Path(filename).suffix.lower() in SUPPORTED_EXTS


def _truncate(text: str) -> str:
    return text[:MAX_PARSED_TEXT_CHARS]


def parse_pdf(path: Path) -> ParseResult:
    try:
        import pdfplumber

        parts: list[str] = []
        size = 0
        with pdfplumber.open(path) as pdf:
            for i, page in enumerate(pdf.pages):
                if i >= MAX_PDF_PAGES:
                    break
                text = page.extract_text() or ""
                parts.append(text)
                size += len(text)
                if size > MAX_PARSED_TEXT_CHARS:
                    break
        return ParseResult(ok=True, text=_truncate("\n".join(parts).strip()))
    except Exception as exc:
        return ParseResult(ok=False, error=f"PDF parse failed: {exc}")


def parse_docx(path: Path) -> ParseResult:
    try:
        import docx

        document = docx.Document(str(path))
        text = "\n".join(p.text for p in document.paragraphs)
        return ParseResult(ok=True, text=_truncate(text.strip()))
    except Exception as exc:
        return ParseResult(ok=False, error=f"DOCX parse failed: {exc}")


def parse_image(path: Path) -> ParseResult:
    if shutil.which("tesseract") is None:
        return ParseResult(
            ok=False,
            error="Tesseract OCR is not installed; cannot read image resumes.",
        )
    try:
        import pytesseract
        from PIL import Image

        text = pytesseract.image_to_string(Image.open(path))
        return ParseResult(ok=True, text=_truncate(text.strip()))
    except Exception as exc:
        return ParseResult(ok=False, error=f"Image OCR failed: {exc}")


def extract_text(path: str | Path) -> ParseResult:
    """Dispatch to the right parser based on the file extension."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext in PDF_EXTS:
        return parse_pdf(path)
    if ext in DOCX_EXTS:
        return parse_docx(path)
    if ext in IMAGE_EXTS:
        return parse_image(path)
    raise UnsupportedFileTypeError(f"Unsupported resume file type: {ext!r}")
