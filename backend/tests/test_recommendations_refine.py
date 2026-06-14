import pytest

from app.llm.base import LLMError
from app.llm.fake import FakeLLMProvider
from app.recommendations import refine, service
from app.schemas import CandidateProfile

# Generation prompt contains "Improve the candidate"; refine prompt contains
# "refining the recommendation" — distinct substrings let the fake provider
# return the right payload for each call.
VALID_REPORT = {
    "recommendations": [
        {
            "section": "about",
            "issue": "Thin About section.",
            "suggestion": "Original about text.",
            "priority": "high",
            "discoverability_impact": "high",
        }
    ]
}


def _seed_generate(llm: FakeLLMProvider) -> None:
    llm.seed_json(VALID_REPORT, when_prompt_contains="Improve the candidate")


def _generate_one(llm: FakeLLMProvider):
    report = service.generate(CandidateProfile(), CandidateProfile(), llm)
    return report.recommendations[0]


def test_generated_recommendation_has_id_and_original_suggestion():
    llm = FakeLLMProvider()
    _seed_generate(llm)
    rec = _generate_one(llm)
    assert rec.id  # non-empty, server-assigned
    assert rec.original_suggestion == "Original about text."


def test_refine_revises_and_persists():
    llm = FakeLLMProvider()
    _seed_generate(llm)
    rec = _generate_one(llm)
    llm.seed_json(
        {"suggestion": "About, now mentioning Platform Engineering.", "rationale": "Adds keyword."},
        when_prompt_contains="refining the recommendation",
    )
    resp = refine.refine(rec.id, "add the keyword Platform Engineering", llm)
    assert "Platform Engineering" in resp.recommendation.suggestion
    # The stored report (what GET /recommendations returns) reflects the revision.
    assert service.latest().recommendations[0].suggestion == resp.recommendation.suggestion
    # Original is preserved for revert.
    assert resp.recommendation.original_suggestion == "Original about text."


def test_thread_persists_and_second_refine_sees_history():
    llm = FakeLLMProvider()
    _seed_generate(llm)
    rec = _generate_one(llm)
    llm.seed_json(
        {"suggestion": "First revision.", "rationale": ""},
        when_prompt_contains="refining the recommendation",
    )
    refine.refine(rec.id, "make it punchier", llm)
    thread = refine.load_thread(rec.id)
    assert [m.role for m in thread.thread] == ["user", "assistant"]

    refine.refine(rec.id, "now add metrics", llm)
    refine_prompts = [c for c in llm.calls if "refining the recommendation" in c]
    # The latest refine prompt carries the earlier instruction as context.
    assert "make it punchier" in refine_prompts[-1]


def test_refine_unknown_id_raises():
    llm = FakeLLMProvider()
    with pytest.raises(ValueError):
        refine.refine("does-not-exist", "anything", llm)


def test_refine_detects_report_regenerated_during_llm_call():
    base = FakeLLMProvider()
    _seed_generate(base)
    rec = _generate_one(base)  # report A is the latest row

    class RegeneratingProvider(FakeLLMProvider):
        def generate_json(self, prompt, system=None):
            if "refining the recommendation" in prompt:
                # Simulate the user regenerating mid-call: a NEW RecommendationRow
                # (report B, new ids) becomes the latest row before we persist.
                gen = FakeLLMProvider()
                _seed_generate(gen)
                service.generate(CandidateProfile(), CandidateProfile(), gen)
                return '{"suggestion": "x", "rationale": ""}'
            return super().generate_json(prompt, system)

    with pytest.raises(ValueError):
        refine.refine(rec.id, "tweak", RegeneratingProvider())


def test_refine_bad_json_raises_llm_error():
    llm = FakeLLMProvider()
    _seed_generate(llm)
    rec = _generate_one(llm)

    class Bad(FakeLLMProvider):
        def generate_json(self, prompt, system=None):
            if "refining the recommendation" in prompt:
                return "garbage"
            return super().generate_json(prompt, system)

    with pytest.raises(LLMError):
        refine.refine(rec.id, "x", Bad())


def test_clear_all_removes_refine_messages():
    from sqlmodel import select

    from app.db import get_session
    from app.models import RefineMessageRow
    from app.profile import repository

    llm = FakeLLMProvider()
    _seed_generate(llm)
    rec = _generate_one(llm)
    llm.seed_json(
        {"suggestion": "Tweaked.", "rationale": ""},
        when_prompt_contains="refining the recommendation",
    )
    refine.refine(rec.id, "tweak it", llm)

    with get_session() as session:
        assert session.exec(select(RefineMessageRow)).all()  # rows exist

    repository.clear_all()

    with get_session() as session:
        assert session.exec(select(RefineMessageRow)).all() == []


def test_revert_restores_original():
    llm = FakeLLMProvider()
    _seed_generate(llm)
    rec = _generate_one(llm)
    llm.seed_json(
        {"suggestion": "Changed text.", "rationale": ""},
        when_prompt_contains="refining the recommendation",
    )
    refine.refine(rec.id, "change it", llm)
    reverted = refine.revert(rec.id)
    assert reverted.suggestion == "Original about text."
    assert service.latest().recommendations[0].suggestion == "Original about text."


def test_refine_request_rejects_empty_instruction():
    from pydantic import ValidationError

    from app.schemas import RefineRequest

    with pytest.raises(ValidationError):
        RefineRequest(instruction="   ")


def test_generate_prunes_orphan_refine_threads():
    from sqlmodel import select

    from app.db import get_session
    from app.models import RefineMessageRow

    llm = FakeLLMProvider()
    _seed_generate(llm)
    rec = _generate_one(llm)
    llm.seed_json(
        {"suggestion": "Refined.", "rationale": ""},
        when_prompt_contains="refining the recommendation",
    )
    refine.refine(rec.id, "tweak it", llm)
    with get_session() as session:
        assert session.exec(
            select(RefineMessageRow).where(
                RefineMessageRow.recommendation_id == rec.id
            )
        ).all()

    # Regenerating produces a new report with new ids; the old thread is now
    # orphaned and should be pruned so stale refine history doesn't linger.
    gen2 = FakeLLMProvider()
    _seed_generate(gen2)
    service.generate(CandidateProfile(), CandidateProfile(), gen2)

    with get_session() as session:
        assert (
            session.exec(
                select(RefineMessageRow).where(
                    RefineMessageRow.recommendation_id == rec.id
                )
            ).all()
            == []
        )
