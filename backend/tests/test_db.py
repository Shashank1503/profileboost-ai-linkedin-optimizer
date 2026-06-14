from app.profile import repository
from app.schemas import CandidateProfile, Experience


def test_linkedin_and_resume_are_stored_separately():
    """The current LinkedIn profile and the resume/source material are distinct
    stores so the recommendation engine can tell them apart."""
    linkedin = CandidateProfile(
        headline="Team Lead",
        experiences=[Experience(title="Team Lead", company="TeenTribe")],
    )
    resume = CandidateProfile(
        headline="Team Lead & Principal Architect",
        experiences=[
            Experience(title="Team Lead & Principal Architect", company="TeenTribe, Gurugram")
        ],
    )
    repository.save_linkedin(linkedin)
    repository.save_resume(resume)

    assert repository.load_linkedin().headline == "Team Lead"
    assert repository.load_resume().headline == "Team Lead & Principal Architect"
    # Saving one bucket must never overwrite the other.
    assert len(repository.load_linkedin().experiences) == 1
    assert repository.load_linkedin().experiences[0].title == "Team Lead"


def test_save_and_load_linkedin_roundtrip():
    profile = CandidateProfile(
        headline="Senior Engineer",
        about="I build things.",
        skills=["Python", "FastAPI"],
        experiences=[Experience(title="Engineer", company="Acme")],
    )
    repository.save_linkedin(profile)

    loaded = repository.load_linkedin()
    assert loaded.headline == "Senior Engineer"
    assert loaded.skills == ["Python", "FastAPI"]
    assert loaded.experiences[0].company == "Acme"


def test_merged_profile_unions_both_sources():
    repository.save_linkedin(CandidateProfile(headline="LI headline", skills=["Python"]))
    repository.save_resume(CandidateProfile(about="Resume about", skills=["AWS"]))

    merged = repository.merged_profile()
    # LinkedIn is the live source of truth for free text; resume backfills.
    assert merged.headline == "LI headline"
    assert merged.about == "Resume about"
    assert set(merged.skills) == {"Python", "AWS"}


def test_load_empty_profiles_return_default():
    assert repository.load_linkedin() == CandidateProfile()
    assert repository.load_resume() == CandidateProfile()
    assert repository.merged_profile() == CandidateProfile()


def test_clear_all_removes_both_profiles():
    repository.save_linkedin(CandidateProfile(headline="x"))
    repository.save_resume(CandidateProfile(about="y"))
    repository.clear_all()
    assert repository.load_linkedin() == CandidateProfile()
    assert repository.load_resume() == CandidateProfile()


def test_clear_all_wipes_uploads_logs_and_buffer():
    from app import obs
    from app.config import get_settings
    from app.ingestion.service import save_upload

    settings = get_settings()

    # PII on disk: an uploaded resume + an event log containing prompt bodies.
    save_upload("resume.pdf", b"fake resume bytes with PII")
    obs.log_event("llm_call", prompt="Jane Doe's secret resume text")

    assert any(settings.uploads_dir.iterdir())
    assert list(settings.logs_dir.glob("events-*.jsonl"))
    assert obs.recent_events()

    repository.clear_all()

    assert list(settings.uploads_dir.iterdir()) == []
    assert list(settings.logs_dir.glob("events-*.jsonl")) == []
    assert obs.recent_events() == []
