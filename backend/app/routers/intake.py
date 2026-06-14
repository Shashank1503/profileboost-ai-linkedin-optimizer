"""Conversational intake endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.intake import service
from app.llm.factory import get_provider
from app.schemas import (
    IntakeAnswer,
    IntakeAnswerResponse,
    IntakeStartResponse,
)

router = APIRouter(tags=["intake"])


@router.post("/intake/start", response_model=IntakeStartResponse)
def start() -> IntakeStartResponse:
    session_id, turn = service.start_intake(get_provider())
    return IntakeStartResponse(
        session_id=session_id, question=turn.question, done=turn.done
    )


@router.post("/intake/answer", response_model=IntakeAnswerResponse)
def answer(payload: IntakeAnswer) -> IntakeAnswerResponse:
    try:
        turn = service.submit_answer(payload.session_id, payload.answer, get_provider())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return IntakeAnswerResponse(question=turn.question, done=turn.done)
