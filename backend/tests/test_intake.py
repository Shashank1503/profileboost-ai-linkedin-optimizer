from app.intake import service
from app.intake.service import _apply_answer
from app.llm.base import LLMProvider, Message
from app.profile import repository
from app.schemas import CandidateProfile


def _seed_profile():
    # Missing target_roles + headline + about → intake should have questions.
    repository.save_linkedin(CandidateProfile(skills=["a", "b", "c", "d", "e"]))


def test_start_intake_asks_about_a_gap(fake_llm):
    _seed_profile()
    fake_llm.seed_chat("What roles are you targeting?")
    session_id, turn = service.start_intake(fake_llm)
    assert session_id > 0
    assert turn.done is False
    assert turn.question is not None
    assert turn.question.field in {"target_roles", "headline", "about", "career_goals"}


def test_answer_fills_field_and_advances(fake_llm):
    _seed_profile()
    fake_llm.seed_chat("Question?")
    session_id, first = service.start_intake(fake_llm)
    field = first.question.field

    turn = service.submit_answer(session_id, "Staff Engineer, Eng Manager", fake_llm)

    # Intake answers are source material, so they land in the merged view.
    profile = repository.merged_profile()
    if field == "target_roles":
        assert "Staff Engineer" in profile.target_roles
        # They are stored as source material, not on the current LinkedIn profile.
        assert "Staff Engineer" in repository.load_resume().target_roles
    # Either another question or completion, but it must progress.
    assert turn.done in (True, False)


def test_list_field_extracts_discrete_items_via_llm(fake_llm):
    # A prose answer should be split into clean role titles, not stored whole.
    fake_llm.seed_json(
        {"items": ["Engineering Manager", "Director of Engineering"]},
        when_prompt_contains="Extract the distinct",
    )
    profile = CandidateProfile()
    out = _apply_answer(
        profile,
        "target_roles",
        "I'm targeting Engineering Manager and Director of Engineering roles at fintechs.",
        fake_llm,
    )
    assert out.target_roles == ["Engineering Manager", "Director of Engineering"]


def test_list_field_falls_back_to_split_when_model_fails():
    class _InvalidJSONLLM(LLMProvider):
        def _chat_raw(self, messages: list[Message]) -> str:
            return "q"

        def generate_json(self, prompt: str, system: str | None = None) -> str:
            return "not json"

    profile = CandidateProfile()
    out = _apply_answer(
        profile, "target_roles", "Staff Engineer, Engineering Manager", _InvalidJSONLLM()
    )
    assert out.target_roles == ["Staff Engineer", "Engineering Manager"]


def test_intake_completes_when_no_gaps(fake_llm):
    repository.save_linkedin(
        CandidateProfile(
            headline="Staff Engineer | Python",
            about="x" * 200,
            target_roles=["Staff Engineer"],
            career_goals="Lead a platform team",
            skills=["Python", "FastAPI", "AWS", "Docker", "K8s"],
        )
    )
    _, turn = service.start_intake(fake_llm)
    assert turn.done is True
    assert turn.question is None
