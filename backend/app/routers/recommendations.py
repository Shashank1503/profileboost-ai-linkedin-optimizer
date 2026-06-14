"""Recommendation generation + retrieval endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import obs
from app.llm.base import LLMError
from app.llm.factory import get_provider
from app.profile import repository
from app.recommendations import refine as refine_svc
from app.recommendations import service
from app.schemas import (
    Recommendation,
    RecommendationReport,
    RefineRequest,
    RefineResponse,
    RefineThread,
)

router = APIRouter(tags=["recommendations"])


@router.post("/recommendations/generate", response_model=RecommendationReport)
def generate() -> RecommendationReport:
    linkedin = repository.load_linkedin()
    resume = repository.load_resume()
    try:
        report = service.generate(linkedin, resume, get_provider())
    except LLMError as exc:
        # Real cause is recorded locally; the client gets a generic message so we
        # don't leak schema/model internals over the API.
        obs.log_event("pipeline", step="recommendations_failed", error=str(exc))
        raise HTTPException(
            status_code=502,
            detail="Could not generate recommendations from the model.",
        ) from exc
    obs.log_event(
        "pipeline",
        step="recommendations_generated",
        count=len(report.recommendations),
        sections=[r.section for r in report.recommendations],
    )
    return report


@router.get("/recommendations", response_model=RecommendationReport)
def latest() -> RecommendationReport:
    return service.latest()


@router.post("/recommendations/{rec_id}/refine", response_model=RefineResponse)
def refine(rec_id: str, payload: RefineRequest) -> RefineResponse:
    try:
        return refine_svc.refine(rec_id, payload.instruction, get_provider())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LLMError as exc:
        obs.log_event("pipeline", step="refine_failed", error=str(exc))
        raise HTTPException(
            status_code=502,
            detail="Could not refine this recommendation from the model.",
        ) from exc


@router.get("/recommendations/{rec_id}/thread", response_model=RefineThread)
def thread(rec_id: str) -> RefineThread:
    try:
        return refine_svc.load_thread(rec_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/recommendations/{rec_id}/revert", response_model=Recommendation)
def revert(rec_id: str) -> Recommendation:
    try:
        return refine_svc.revert(rec_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
