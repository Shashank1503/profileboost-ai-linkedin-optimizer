"""Intake orchestration.

The engine reads the merged profile, detects gaps, and asks one targeted
follow-up question at a time (phrased by the LLM). Answers are applied to the
profile and the next gap is selected until none of the intake-eligible gaps
remain unasked.
"""

from __future__ import annotations

from pydantic import BaseModel, Field
from sqlmodel import select

from app.db import get_session
from app.llm.base import LLMError, LLMProvider, Message
from app.models import IntakeMessageRow, IntakeSessionRow
from app.profile import repository
from app.profile.gaps import detect_gaps
from app.schemas import CandidateProfile, IntakeQuestion, IntakeTurn

# Scalar/list fields intake can fill directly from a user's answer.
INTAKE_FIELDS = ("target_roles", "career_goals", "about", "headline", "skills")
LIST_FIELDS = {"target_roles", "skills", "certifications"}

QUESTION_SYSTEM = (
    "You are a friendly LinkedIn coach. Ask ONE short, specific question to "
    "collect the missing information described. Return only the question text."
)

# Human-readable description of what each list field should contain, used to
# guide the model when turning a prose answer into discrete items.
_LIST_FIELD_LABELS = {
    "target_roles": "target job titles / roles the person wants",
    "skills": "professional skills",
    "certifications": "professional certifications",
}

EXTRACT_SYSTEM = (
    'You extract a clean list of short items from a person\'s free-text answer. '
    'Return JSON {"items": [...]} where each item is a concise phrase (e.g. a '
    "single job title or skill) — never a full sentence, with no duplicates. "
    "If the answer names nothing relevant, return an empty list."
)


class _ListItems(BaseModel):
    items: list[str] = Field(default_factory=list)


def _split_list_answer(answer: str) -> list[str]:
    """Deterministic fallback: split a comma/newline-delimited answer."""
    return [v.strip() for v in answer.replace("\n", ",").split(",") if v.strip()]


def _extract_list_items(llm: LLMProvider, field: str, answer: str) -> list[str]:
    """Turn a (possibly prose) answer into discrete items for a list field.

    Uses the model so sentences like "I'm targeting EM and Director roles"
    become ["Engineering Manager", "Director of Engineering"] instead of one
    long string. Falls back to a simple comma split if the model can't produce
    valid JSON, so intake never hard-fails on this.
    """
    label = _LIST_FIELD_LABELS.get(field, field)
    prompt = (
        f"Extract the distinct {label} from this answer as JSON "
        f'{{"items": [...]}}.\n\nAnswer:\n{answer}'
    )
    try:
        result = llm.complete_json(
            prompt, _ListItems, system=EXTRACT_SYSTEM, task="intake_extract_list"
        )
    except LLMError:
        return _split_list_answer(answer)
    items = [i.strip() for i in result.items if i.strip()]
    return items or _split_list_answer(answer)


def _asked_fields(session_id: int) -> set[str]:
    with get_session() as session:
        rows = session.exec(
            select(IntakeMessageRow).where(
                IntakeMessageRow.session_id == session_id,
                IntakeMessageRow.role == "assistant",
            )
        ).all()
        return {r.field for r in rows}


def _next_gap_field(profile: CandidateProfile, asked: set[str]) -> str | None:
    for gap in detect_gaps(profile):
        if gap.field in INTAKE_FIELDS and gap.field not in asked:
            return gap.field
    return None


def _phrase_question(llm: LLMProvider, field: str, profile: CandidateProfile) -> str:
    gap_message = next(
        (g.message for g in detect_gaps(profile) if g.field == field), field
    )
    prompt = (
        f"The user's LinkedIn profile is missing: {gap_message} "
        f"(field: {field}). Ask one question to collect it."
    )
    return llm.chat(
        [Message(role="system", content=QUESTION_SYSTEM), Message(role="user", content=prompt)],
        task="intake_question",
    ).strip()


def _record_question(session_id: int, field: str, text: str) -> None:
    with get_session() as session:
        session.add(
            IntakeMessageRow(
                session_id=session_id, role="assistant", field=field, content=text
            )
        )
        row = session.get(IntakeSessionRow, session_id)
        if row:
            row.pending_field = field
            session.add(row)
        session.commit()


def _apply_answer(
    profile: CandidateProfile, field: str, answer: str, llm: LLMProvider
) -> CandidateProfile:
    answer = answer.strip()
    if field in LIST_FIELDS:
        values = _extract_list_items(llm, field, answer)
        existing = list(getattr(profile, field))
        seen = {e.lower() for e in existing}
        merged = existing + [v for v in values if v.lower() not in seen]
        setattr(profile, field, merged)
    else:
        setattr(profile, field, answer)
    return profile


def start_intake(llm: LLMProvider) -> tuple[int, IntakeTurn]:
    profile = repository.merged_profile()
    with get_session() as session:
        row = IntakeSessionRow()
        session.add(row)
        session.commit()
        session.refresh(row)
        session_id = row.id

    field = _next_gap_field(profile, asked=set())
    if field is None:
        _mark_done(session_id)
        return session_id, IntakeTurn(done=True)

    text = _phrase_question(llm, field, profile)
    _record_question(session_id, field, text)
    return session_id, IntakeTurn(question=IntakeQuestion(field=field, question=text))


def submit_answer(session_id: int, answer: str, llm: LLMProvider) -> IntakeTurn:
    with get_session() as session:
        row = session.get(IntakeSessionRow, session_id)
        if row is None:
            raise ValueError(f"Unknown intake session {session_id}")
        pending_field = row.pending_field
        session.add(
            IntakeMessageRow(
                session_id=session_id,
                role="user",
                field=pending_field,
                content=answer,
            )
        )
        session.commit()

    if pending_field:
        # Intake answers are source material about the candidate, so they go in
        # the resume/source bucket — not the live LinkedIn profile. The engine
        # can then recommend reflecting them on LinkedIn.
        source = repository.load_resume()
        source = _apply_answer(source, pending_field, answer, llm)
        repository.save_resume(source)

    profile = repository.merged_profile()
    field = _next_gap_field(profile, asked=_asked_fields(session_id))
    if field is None:
        _mark_done(session_id)
        return IntakeTurn(done=True)

    text = _phrase_question(llm, field, profile)
    _record_question(session_id, field, text)
    return IntakeTurn(question=IntakeQuestion(field=field, question=text))


def _mark_done(session_id: int) -> None:
    with get_session() as session:
        row = session.get(IntakeSessionRow, session_id)
        if row:
            row.done = True
            row.pending_field = ""
            session.add(row)
            session.commit()
