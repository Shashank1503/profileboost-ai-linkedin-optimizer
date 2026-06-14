import pytest

from app.llm.base import LLMError
from app.llm.fake import FakeLLMProvider
from app.recommendations import service
from app.recommendations.prompts import SYSTEM, build_prompt
from app.schemas import CandidateProfile, Experience, Recommendation

VALID_REPORT = {
    "recommendations": [
        {
            "section": "headline",
            "issue": "Generic headline",
            "suggestion": "Senior Backend Engineer | Python, AWS | Scaling APIs",
            "rationale": "Keywords improve recruiter search hits.",
            "priority": "high",
            "discoverability_impact": "high",
        }
    ]
}


def test_generate_assigns_ids_and_original_suggestion():
    llm = FakeLLMProvider()
    llm.seed_json(VALID_REPORT)
    report = service.generate(CandidateProfile(), CandidateProfile(), llm)
    rec = report.recommendations[0]
    assert rec.id  # server-assigned, non-empty
    assert rec.original_suggestion == rec.suggestion


def test_generate_returns_validated_report():
    llm = FakeLLMProvider()
    llm.seed_json(VALID_REPORT)
    report = service.generate(
        CandidateProfile(headline="Engineer"), CandidateProfile(), llm
    )
    assert len(report.recommendations) == 1
    assert report.recommendations[0].discoverability_impact == "high"


def test_generate_persists_and_latest_returns_it():
    llm = FakeLLMProvider()
    llm.seed_json(VALID_REPORT)
    service.generate(CandidateProfile(), CandidateProfile(), llm)
    latest = service.latest()
    assert latest.recommendations[0].section == "headline"


def test_generate_raises_on_bad_llm_output():
    class BadProvider(FakeLLMProvider):
        def generate_json(self, prompt, system=None):
            return "garbage"

    with pytest.raises(LLMError):
        service.generate(CandidateProfile(), CandidateProfile(), BadProvider())


def test_capitalized_ratings_are_normalized():
    """Small models emit 'High'/'Medium'; the schema should coerce, not reject."""
    llm = FakeLLMProvider()
    llm.seed_json(
        {
            "recommendations": [
                {
                    "section": "Headline",
                    "issue": "weak",
                    "suggestion": "Punchy headline",
                    "priority": "High",
                    "discoverability_impact": "Medium",
                }
            ]
        }
    )
    report = service.generate(CandidateProfile(), CandidateProfile(), llm)
    rec = report.recommendations[0]
    assert rec.priority == "high"
    assert rec.discoverability_impact == "medium"


def test_prompt_targets_linkedin_and_forbids_editing_the_resume():
    """The engine improves the LinkedIn profile; the resume is read-only input.

    Regression guard: the model was advising the user to fix their resume.
    """
    system = SYSTEM.lower()
    assert "linkedin profile" in system
    # The resume must be framed as input that is never itself edited.
    assert "resume" in system
    assert "never" in system or "do not" in system
    assert "read-only" in system or "source" in system or "do not suggest" in system


def test_prompt_frames_inputs_as_source_material():
    prompt = build_prompt(
        CandidateProfile(headline="Engineer"),
        CandidateProfile(about="Built APIs."),
    ).lower()
    assert "linkedin profile" in prompt
    # The resume/intake data is presented as evidence about the candidate.
    assert "resume" in prompt


def test_prompt_keeps_current_linkedin_separate_from_resume_source():
    """Regression: a resume role with a different title/company must NOT appear
    inside the 'current LinkedIn profile' section, or the model invents
    'duplicate entries to consolidate' that don't exist on LinkedIn.
    """
    linkedin = CandidateProfile(
        experiences=[
            Experience(
                title="Software Development Team Lead",
                company="TeenTribe",
                start="Aug 2023",
                end="Present",
            )
        ]
    )
    resume = CandidateProfile(
        experiences=[
            Experience(
                title="Software Development Team Lead & Principal Architect",
                company="TeenTribe, Gurugram (Remote)",
                start="Apr 2023",
                end="Present",
            )
        ]
    )
    prompt = build_prompt(linkedin, resume)

    # The prompt must clearly separate the two inputs.
    lower = prompt.lower()
    assert "current linkedin profile" in lower
    assert "source material" in lower

    # The current-LinkedIn section only contains the real LinkedIn role; the
    # resume's differently-titled variant lives only in the source section.
    head, _, source_section = prompt.partition("SOURCE MATERIAL")
    assert "Principal Architect" not in head
    assert "Principal Architect" in source_section


def test_recommendation_action_field_defaults_and_normalizes():
    """Each recommendation is a LinkedIn edit action (add/replace/enhance/remove/keep)."""
    default = Recommendation(section="headline", issue="weak", suggestion="x")
    assert default.action == "enhance"

    assert (
        Recommendation(section="skills", issue="i", suggestion="s", action="Add").action
        == "add"
    )
    # Common model phrasings should map onto the canonical verbs.
    assert (
        Recommendation(section="about", issue="i", suggestion="s", action="rewrite").action
        == "replace"
    )
    assert (
        Recommendation(section="about", issue="i", suggestion="s", action="update").action
        == "enhance"
    )
    assert (
        Recommendation(section="about", issue="i", suggestion="s", action="delete").action
        == "remove"
    )
    # Unknown values fall back to a safe default rather than rejecting output.
    assert (
        Recommendation(section="about", issue="i", suggestion="s", action="banana").action
        == "enhance"
    )


def test_generate_preserves_action_in_report():
    llm = FakeLLMProvider()
    llm.seed_json(
        {
            "recommendations": [
                {
                    "section": "skills",
                    "issue": "Missing key skills present on the resume.",
                    "suggestion": "Add Kubernetes and Terraform to your LinkedIn Skills.",
                    "action": "add",
                    "priority": "high",
                    "discoverability_impact": "high",
                }
            ]
        }
    )
    report = service.generate(CandidateProfile(), CandidateProfile(), llm)
    assert report.recommendations[0].action == "add"


def test_rating_synonyms_and_unknowns():
    r = Recommendation(
        section="x",
        issue="i",
        suggestion="s",
        priority="very high",
        discoverability_impact="N/A",
    )
    assert r.priority == "high"
    assert r.discoverability_impact == "none"

    r2 = Recommendation(
        section="x", issue="i", suggestion="s", priority="banana",
        discoverability_impact="weird",
    )
    assert r2.priority == "medium"
    assert r2.discoverability_impact == "medium"
