"""Profile import, resume ingestion, and unified profile retrieval."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from app import obs
from app.ingestion.parsers import UnsupportedFileTypeError
from app.ingestion.service import ingest_resume
from app.llm.base import LLMError
from app.llm.factory import get_provider
from app.profile import repository
from app.profile.gaps import detect_gaps
from app.profile.merge import merge_profiles
from app.profile.structuring import structure_text
from app.schemas import (
    CandidateProfile,
    ProfileImport,
    ProfileResponse,
    ProfileTextImport,
)

router = APIRouter(tags=["profile"])

# Resumes are small; cap the upload so a huge/garbage file can't exhaust memory.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


@router.post("/profile/import", response_model=ProfileResponse)
def import_profile(payload: ProfileImport) -> ProfileResponse:
    """Store profile data extracted from LinkedIn by the extension."""
    incoming = CandidateProfile(**payload.model_dump())
    existing = repository.load_linkedin()
    # The newest LinkedIn import is the live source of truth; the prior import
    # backfills. This updates the *LinkedIn* bucket only — resume/intake data is
    # kept separate so we never confuse the two when recommending.
    linkedin = merge_profiles(resume=existing, linkedin=incoming)
    repository.save_linkedin(linkedin)
    merged = repository.merged_profile()
    gaps = detect_gaps(merged)
    obs.log_event(
        "pipeline",
        step="profile_imported",
        gaps=[g.field for g in gaps],
        skills=len(merged.skills),
        experiences=len(merged.experiences),
    )
    return ProfileResponse(profile=merged, gaps=gaps)


@router.post("/profile/import_text", response_model=ProfileResponse)
def import_profile_text(payload: ProfileTextImport):
    """Import a LinkedIn profile from raw section text and structure it via LLM."""
    try:
        structured = structure_text(payload.text, get_provider(), task="structure_linkedin")
    except LLMError as exc:
        # Log the real cause locally; don't leak schema/model internals to the client.
        obs.log_event("pipeline", step="profile_text_import_failed", error=str(exc))
        raise HTTPException(
            status_code=502,
            detail="Could not structure the profile text from the model.",
        ) from exc

    # Small models tend to summarize long free-text. Where the scraper captured
    # the verbatim section text, use it directly so nothing is lost.
    about_raw = payload.sections.get("about", "").strip()
    if len(about_raw) > len(structured.about or ""):
        structured.about = about_raw

    existing = repository.load_linkedin()
    # Updates the LinkedIn bucket; the newest import wins for free-text fields.
    linkedin = merge_profiles(resume=existing, linkedin=structured)
    repository.save_linkedin(linkedin)
    merged = repository.merged_profile()
    gaps = detect_gaps(merged)
    obs.log_event(
        "pipeline",
        step="profile_text_imported",
        sections_found=payload.sections_found,
        text_chars=len(payload.text),
        gaps=[g.field for g in gaps],
    )
    return ProfileResponse(profile=merged, gaps=gaps)


@router.post("/ingest/resume", response_model=ProfileResponse)
async def ingest_resume_endpoint(file: UploadFile = File(...)) -> ProfileResponse:
    """Upload + parse a resume and merge it into the stored profile."""
    # Read one byte past the limit so we can reject oversized files without
    # ever pulling the whole thing into memory.
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Resume exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
        )
    try:
        resume_profile, parse = ingest_resume(
            filename=file.filename or "resume",
            content=content,
            content_type=file.content_type or "",
            llm=get_provider(),
        )
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    obs.log_event(
        "pipeline",
        step="resume_ingested",
        # Log only the extension, not the (potentially identifying) filename.
        file_ext=Path(file.filename or "").suffix.lower(),
        parse_ok=parse.ok,
        error=parse.error,
    )
    existing = repository.load_resume()
    # Resume uploads update the source bucket only (never the LinkedIn bucket).
    # The newest resume wins for free text; prior resume data + intake answers
    # already stored here backfill anything missing.
    resume = merge_profiles(resume=existing, linkedin=resume_profile)
    repository.save_resume(resume)
    merged = repository.merged_profile()
    return ProfileResponse(profile=merged, gaps=detect_gaps(merged))


@router.get("/profile", response_model=ProfileResponse)
def get_profile() -> ProfileResponse:
    profile = repository.merged_profile()
    return ProfileResponse(profile=profile, gaps=detect_gaps(profile))
