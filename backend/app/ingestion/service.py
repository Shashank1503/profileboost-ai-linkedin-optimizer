"""Turn an uploaded resume file into structured profile fields.

Flow: persist the upload, extract raw text, then ask the LLM to structure that
text into a :class:`CandidateProfile`. The structured result is merged into the
stored profile by the caller.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from app.config import get_settings
from app.db import get_session
from app.ingestion.parsers import (
    ParseResult,
    UnsupportedFileTypeError,
    extract_text,
    is_supported_file,
)
from app.llm.base import LLMProvider
from app.models import DocumentRow
from app.profile.structuring import structure_text
from app.schemas import CandidateProfile


def save_upload(filename: str, content: bytes) -> Path:
    settings = get_settings()
    settings.ensure_dirs()
    safe = f"{uuid.uuid4().hex}_{Path(filename).name}"
    dest = settings.uploads_dir / safe
    dest.write_bytes(content)
    return dest


def ingest_resume(
    filename: str,
    content: bytes,
    content_type: str,
    llm: LLMProvider,
) -> tuple[CandidateProfile, ParseResult]:
    """Persist + parse a resume, returning the structured profile and parse status."""
    # Validate the type BEFORE writing to disk so a rejected upload never leaves
    # an orphan file in the uploads directory.
    if not is_supported_file(filename):
        ext = Path(filename).suffix.lower()
        raise UnsupportedFileTypeError(f"Unsupported resume file type: {ext!r}")

    stored = save_upload(filename, content)
    parsed = extract_text(stored)

    profile = CandidateProfile()
    if parsed.ok and parsed.text:
        profile = structure_text(parsed.text, llm, task="structure_resume")

    with get_session() as session:
        session.add(
            DocumentRow(
                filename=filename,
                content_type=content_type,
                stored_path=str(stored),
                parsed_ok=parsed.ok,
                error=parsed.error,
            )
        )
        session.commit()

    return profile, parsed
