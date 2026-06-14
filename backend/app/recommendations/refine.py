"""Per-recommendation follow-up (refine) conversation.

Generation lives in ``service.py``; this module handles refining ONE existing
recommendation through a threaded conversation. The latest report is stored as a
single JSON blob (``RecommendationRow``); we find the target recommendation by id
and update it in place so ``GET /recommendations`` reflects the newest revision.
"""

from __future__ import annotations

from sqlalchemy import delete as sql_delete
from sqlmodel import select

from app.db import get_session
from app.llm.base import LLMProvider
from app.models import RecommendationRow, RefineMessageRow
from app.profile import repository
from app.recommendations.prompts import REFINE_SYSTEM, build_refine_prompt
from app.recommendations.service import _latest_row
from app.schemas import (
    Recommendation,
    RecommendationReport,
    RefinedSuggestion,
    RefineMessage,
    RefineResponse,
    RefineThread,
)


def _latest_row_id_and_report() -> tuple[int | None, RecommendationReport]:
    with get_session() as session:
        row = _latest_row(session)
        if row is None:
            return None, RecommendationReport()
        return row.id, RecommendationReport.model_validate(row.data)


def _find(report: RecommendationReport, rec_id: str) -> Recommendation | None:
    return next((r for r in report.recommendations if r.id == rec_id), None)


def _thread_messages(rec_id: str) -> list[RefineMessage]:
    with get_session() as session:
        rows = session.exec(
            select(RefineMessageRow)
            .where(RefineMessageRow.recommendation_id == rec_id)
            .order_by(RefineMessageRow.id)
        ).all()
        return [RefineMessage(role=r.role, content=r.content) for r in rows]


def _require_rec(rec_id: str) -> tuple[int, Recommendation]:
    row_id, report = _latest_row_id_and_report()
    rec = _find(report, rec_id)
    if rec is None or row_id is None:
        raise ValueError(f"Unknown recommendation {rec_id}")
    return row_id, rec


def load_thread(rec_id: str) -> RefineThread:
    _, rec = _require_rec(rec_id)
    return RefineThread(recommendation=rec, thread=_thread_messages(rec_id))


def refine(rec_id: str, instruction: str, llm: LLMProvider) -> RefineResponse:
    row_id, rec = _require_rec(rec_id)
    linkedin = repository.load_linkedin()
    resume = repository.load_resume()
    thread = _thread_messages(rec_id)

    prompt = build_refine_prompt(rec, linkedin, resume, thread, instruction)
    refined = llm.complete_json(
        prompt,
        schema=RefinedSuggestion,
        system=REFINE_SYSTEM,
        task="refine_recommendation",
    )

    with get_session() as session:
        latest = _latest_row(session)
        # If the report was regenerated while we were calling the model, the
        # recommendation we refined no longer belongs to the latest report.
        if latest is None or latest.id != row_id:
            raise ValueError(f"Unknown recommendation {rec_id}")
        report = RecommendationReport.model_validate(latest.data)
        target = _find(report, rec_id)
        if target is None:
            raise ValueError(f"Unknown recommendation {rec_id}")

        session.add(
            RefineMessageRow(recommendation_id=rec_id, role="user", content=instruction)
        )
        session.add(
            RefineMessageRow(
                recommendation_id=rec_id, role="assistant", content=refined.suggestion
            )
        )
        if not target.original_suggestion:
            target.original_suggestion = target.suggestion
        target.suggestion = refined.suggestion
        if refined.rationale:
            target.rationale = refined.rationale
        latest.data = report.model_dump()
        session.add(latest)
        session.commit()
        session.refresh(latest)
        updated = _find(RecommendationReport.model_validate(latest.data), rec_id)

    return RefineResponse(recommendation=updated, thread=_thread_messages(rec_id))


def prune_orphan_threads(report: RecommendationReport) -> None:
    """Delete refine threads whose recommendation is not in ``report``.

    Called after a new report is generated: the previous report's recommendation
    ids are gone, so their refine conversations are dead weight (and PII we
    needn't keep around). Threads for ``report``'s own recommendations are kept.
    """
    valid = {r.id for r in report.recommendations}
    with get_session() as session:
        session.execute(
            sql_delete(RefineMessageRow).where(
                RefineMessageRow.recommendation_id.not_in(valid)
            )
        )
        session.commit()


def revert(rec_id: str) -> Recommendation:
    row_id, _ = _require_rec(rec_id)
    with get_session() as session:
        row = session.get(RecommendationRow, row_id)
        if row is None:
            raise ValueError(f"Unknown recommendation {rec_id}")
        report = RecommendationReport.model_validate(row.data)
        target = _find(report, rec_id)
        if target is None:
            raise ValueError(f"Unknown recommendation {rec_id}")
        if target.original_suggestion:
            target.suggestion = target.original_suggestion
        row.data = report.model_dump()
        session.add(row)
        session.commit()
        session.refresh(row)
        return _find(RecommendationReport.model_validate(row.data), rec_id)
