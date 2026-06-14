"""Load/save the single-user profile.

The profile is stored as **two** rows so we never lose track of what is
currently on the user's LinkedIn versus what only came from their resume/intake
answers (see ``app.models``). ``merged_profile`` unions the two for display and
gap detection, but the recommendation engine consumes them separately so it can
recommend bringing resume content *onto* LinkedIn instead of mistaking the two
for duplicate entries.
"""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import select

from app.db import get_session
from app.models import LINKEDIN_PROFILE_ID, RESUME_PROFILE_ID, ProfileRow
from app.profile.merge import merge_profiles
from app.schemas import CandidateProfile


def _load(profile_id: int) -> CandidateProfile:
    with get_session() as session:
        row = session.get(ProfileRow, profile_id)
        if row is None:
            return CandidateProfile()
        return CandidateProfile.model_validate(row.data)


def _save(profile_id: int, profile: CandidateProfile) -> CandidateProfile:
    with get_session() as session:
        row = session.get(ProfileRow, profile_id)
        if row is None:
            row = ProfileRow(id=profile_id, data=profile.model_dump())
        else:
            row.data = profile.model_dump()
            row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
    return profile


def load_linkedin() -> CandidateProfile:
    """The candidate's current LinkedIn profile (the thing we improve)."""
    return _load(LINKEDIN_PROFILE_ID)


def save_linkedin(profile: CandidateProfile) -> CandidateProfile:
    return _save(LINKEDIN_PROFILE_ID, profile)


def load_resume() -> CandidateProfile:
    """Source material: resume data + intake answers (read-only evidence)."""
    return _load(RESUME_PROFILE_ID)


def save_resume(profile: CandidateProfile) -> CandidateProfile:
    return _save(RESUME_PROFILE_ID, profile)


def merged_profile() -> CandidateProfile:
    """Union of LinkedIn + resume/source, for display and gap detection.

    LinkedIn is the live source of truth for free-text fields; the resume/intake
    data backfills anything missing.
    """
    return merge_profiles(resume=load_resume(), linkedin=load_linkedin())


def _empty_dir(path: Path) -> None:
    """Best-effort removal of every entry inside ``path`` (keeps the dir)."""
    if not path.exists():
        return
    for child in path.iterdir():
        try:
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
        except OSError:
            # Deleting user data must never raise; skip what we can't remove.
            pass


def clear_all() -> None:
    """Delete ALL locally stored user data (privacy: 'delete all my data').

    This removes database rows **and** the on-disk PII that lives outside the
    DB: uploaded resume files and the structured event log (which can contain
    full LLM prompts/responses). It also clears the in-memory event buffer so
    nothing PII-bearing remains retrievable via ``/debug/events``.
    """
    from app import obs
    from app.config import get_settings
    from app.models import (
        DocumentRow,
        IntakeMessageRow,
        IntakeSessionRow,
        RecommendationRow,
        RefineMessageRow,
    )

    with get_session() as session:
        for model in (
            RefineMessageRow,
            RecommendationRow,
            IntakeMessageRow,
            IntakeSessionRow,
            DocumentRow,
            ProfileRow,
        ):
            for row in session.exec(select(model)).all():
                session.delete(row)
        session.commit()

    settings = get_settings()
    _empty_dir(settings.uploads_dir)
    _empty_dir(settings.logs_dir)
    obs.reset()
