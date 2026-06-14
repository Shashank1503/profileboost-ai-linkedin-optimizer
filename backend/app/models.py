"""SQLModel tables. List/nested fields are stored as JSON columns.

The app is single-user. The profile is split across two rows so the engine can
tell apart what is *currently on LinkedIn* (the thing we improve) from the
*resume + intake answers* (read-only source material we draw from):
``LINKEDIN_PROFILE_ID`` and ``RESUME_PROFILE_ID``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Column
from sqlalchemy.types import JSON
from sqlmodel import Field, SQLModel

# The candidate's current LinkedIn profile (the deliverable we recommend edits to).
LINKEDIN_PROFILE_ID = 1
# Source material: resume data + intake answers. Never edited; only drawn from.
RESUME_PROFILE_ID = 2


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProfileRow(SQLModel, table=True):
    __tablename__ = "profile"

    id: int | None = Field(default=None, primary_key=True)
    data: dict = Field(default_factory=dict, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=_utcnow)


class DocumentRow(SQLModel, table=True):
    __tablename__ = "document"

    id: int | None = Field(default=None, primary_key=True)
    filename: str
    content_type: str = ""
    stored_path: str = ""
    parsed_ok: bool = False
    error: str = ""
    created_at: datetime = Field(default_factory=_utcnow)


class IntakeSessionRow(SQLModel, table=True):
    __tablename__ = "intake_session"

    id: int | None = Field(default=None, primary_key=True)
    done: bool = False
    pending_field: str = ""
    created_at: datetime = Field(default_factory=_utcnow)


class IntakeMessageRow(SQLModel, table=True):
    __tablename__ = "intake_message"

    id: int | None = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="intake_session.id")
    role: str  # "assistant" (question) | "user" (answer)
    content: str
    field: str = ""
    created_at: datetime = Field(default_factory=_utcnow)


class RecommendationRow(SQLModel, table=True):
    __tablename__ = "recommendation"

    id: int | None = Field(default=None, primary_key=True)
    data: dict = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=_utcnow)


class RefineMessageRow(SQLModel, table=True):
    __tablename__ = "refine_message"

    id: int | None = Field(default=None, primary_key=True)
    # The Recommendation.id this follow-up turn belongs to.
    recommendation_id: str = Field(index=True)
    role: str  # "user" (instruction) | "assistant" (revised suggestion)
    content: str
    created_at: datetime = Field(default_factory=_utcnow)
