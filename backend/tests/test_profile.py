from app.profile.gaps import detect_gaps
from app.profile.merge import merge_profiles
from app.schemas import CandidateProfile, Experience


def test_linkedin_wins_for_free_text():
    resume = CandidateProfile(headline="Resume Headline", about="resume about")
    linkedin = CandidateProfile(headline="LinkedIn Headline", about="")
    merged = merge_profiles(resume=resume, linkedin=linkedin)
    assert merged.headline == "LinkedIn Headline"
    # LinkedIn about is empty, so resume backfills it.
    assert merged.about == "resume about"


def test_lists_are_unioned_and_deduped():
    resume = CandidateProfile(skills=["Python", "AWS"])
    linkedin = CandidateProfile(skills=["python", "Docker"])
    merged = merge_profiles(resume=resume, linkedin=linkedin)
    lowered = [s.lower() for s in merged.skills]
    assert lowered.count("python") == 1
    assert "docker" in lowered and "aws" in lowered


def test_experiences_deduped_by_title_company():
    e = Experience(title="Engineer", company="Acme")
    merged = merge_profiles(
        resume=CandidateProfile(experiences=[e]),
        linkedin=CandidateProfile(experiences=[e]),
    )
    assert len(merged.experiences) == 1


def test_duplicate_experience_keeps_richer_fields():
    # LinkedIn has title+company but no description; the resume has the details.
    linkedin = CandidateProfile(
        experiences=[Experience(title="Engineer", company="Acme")]
    )
    resume = CandidateProfile(
        experiences=[
            Experience(
                title="Engineer",
                company="Acme",
                start="2020",
                end="2023",
                description="Cut latency by 40%.",
            )
        ]
    )
    merged = merge_profiles(resume=resume, linkedin=linkedin)
    assert len(merged.experiences) == 1
    exp = merged.experiences[0]
    assert exp.description == "Cut latency by 40%."
    assert exp.start == "2020" and exp.end == "2023"


def test_experiences_dedupe_ignores_company_suffix():
    # Same role recorded as "Globex" (LinkedIn) and "Globex Systems" (resume)
    # should collapse to one entry, not two.
    linkedin = CandidateProfile(
        experiences=[Experience(title="Senior Software Engineer", company="Globex")]
    )
    resume = CandidateProfile(
        experiences=[
            Experience(title="Senior Software Engineer", company="Globex Systems")
        ]
    )
    merged = merge_profiles(resume=resume, linkedin=linkedin)
    assert len(merged.experiences) == 1


def test_duplicate_experience_prefers_longer_description():
    # Both sides have a description; the richer (longer) one should win rather
    # than the first-seen short one.
    linkedin = CandidateProfile(
        experiences=[
            Experience(
                title="Senior Software Engineer",
                company="Globex",
                description="Built APIs.",
            )
        ]
    )
    resume = CandidateProfile(
        experiences=[
            Experience(
                title="Senior Software Engineer",
                company="Globex Systems",
                description=(
                    "Built core REST and gRPC APIs in Python and Go, scaling to "
                    "50k+ merchants at p99 < 120ms; owned the CI/CD migration."
                ),
            )
        ]
    )
    merged = merge_profiles(resume=resume, linkedin=linkedin)
    assert len(merged.experiences) == 1
    assert "50k+ merchants" in merged.experiences[0].description


def test_backfill_does_not_corrupt_non_string_fields():
    # _backfill is meant for the all-string Experience/Education records. It must
    # never touch list/other-typed fields, even when asked to prefer the longer
    # value, or it would replace a list with another list (data corruption).
    from app.profile.merge import _backfill

    target = CandidateProfile(skills=["a"])
    src = CandidateProfile(skills=["a", "b", "c"])
    _backfill(target, src, prefer_longer=frozenset({"skills"}))
    assert target.skills == ["a"]


def test_detect_gaps_flags_missing_fields():
    profile = CandidateProfile()
    fields = {g.field for g in detect_gaps(profile)}
    assert {"target_roles", "about", "headline"}.issubset(fields)


def _profile_with_experience(description: str) -> CandidateProfile:
    return CandidateProfile(
        headline="Engineer",
        about="x" * 200,
        target_roles=["Staff Engineer"],
        career_goals="grow",
        skills=["a", "b", "c", "d", "e"],
        experiences=[Experience(title="Eng", company="Acme", description=description)],
    )


def test_no_metric_gap_when_bullets_have_numbers():
    fields = {g.field for g in detect_gaps(_profile_with_experience("Cut costs 30%"))}
    assert "experiences" not in fields


def test_metric_gap_when_only_a_year_is_present():
    # A bare year is not 'quantified impact' — the gap should still fire.
    fields = {
        g.field
        for g in detect_gaps(_profile_with_experience("Joined the team in 2019"))
    }
    assert "experiences" in fields


def test_no_metric_gap_for_plain_counts():
    fields = {
        g.field
        for g in detect_gaps(_profile_with_experience("Managed a team of 12 engineers"))
    }
    assert "experiences" not in fields
