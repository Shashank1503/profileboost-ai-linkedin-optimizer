"""Recommendation generation + persistence."""

from __future__ import annotations

from uuid import uuid4

from sqlmodel import Session, select

from app.db import get_session
from app.llm.base import LLMProvider
from app.models import RecommendationRow
from app.recommendations.prompts import SYSTEM, build_prompt
from app.schemas import CandidateProfile, RecommendationReport


def _latest_row(session: Session) -> RecommendationRow | None:
    """The most recently generated recommendation report row, or None."""
    return session.exec(
        select(RecommendationRow).order_by(RecommendationRow.id.desc())
    ).first()


def generate(
    linkedin: CandidateProfile,
    resume: CandidateProfile,
    llm: LLMProvider,
) -> RecommendationReport:
    """Produce a validated recommendation report for the LinkedIn profile.

    ``linkedin`` is the current LinkedIn profile (what we improve); ``resume`` is
    the resume + intake answers used as read-only source material.
    """
    report = llm.complete_json(
        build_prompt(linkedin, resume),
        schema=RecommendationReport,
        system=SYSTEM,
        task="generate_recommendations",
    )
    # Each recommendation needs a stable id so a refine thread can anchor to it,
    # and we capture the first suggestion so the user can revert later.
    for rec in report.recommendations:
        if not rec.id:
            rec.id = uuid4().hex
        if not rec.original_suggestion:
            rec.original_suggestion = rec.suggestion
    _persist(report)
    # Refine threads anchored to the prior report's recommendations are now
    # orphaned; drop them so stale follow-up history doesn't accumulate.
    from app.recommendations import refine

    refine.prune_orphan_threads(report)
    return report


def _persist(report: RecommendationReport) -> None:
    with get_session() as session:
        session.add(RecommendationRow(data=report.model_dump()))
        session.commit()


def latest() -> RecommendationReport:
    with get_session() as session:
        row = _latest_row(session)
        if row is None:
            return RecommendationReport()
        return RecommendationReport.model_validate(row.data)
