"""Detect weaknesses in a profile. These drive the intake questions and feed
the recommendation engine. Discoverability-related gaps are weighted highly
because recruiter discovery is the core goal.
"""

from __future__ import annotations

import re

from app.schemas import CandidateProfile, Gap

MIN_SKILLS = 5
MIN_ABOUT_CHARS = 120

_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
_YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")


def _has_quantified_impact(text: str) -> bool:
    """True if ``text`` contains a real metric (%, $, or a number that isn't
    just a calendar year). Bare years like '2019' are common in date ranges and
    are not 'quantified impact', so they don't count.
    """
    if "%" in text or "$" in text:
        return True
    for match in _NUMBER_RE.finditer(text):
        integer_part = match.group().replace(",", "").split(".")[0]
        if not _YEAR_RE.match(integer_part):
            return True
    return False


def detect_gaps(profile: CandidateProfile) -> list[Gap]:
    gaps: list[Gap] = []

    if not profile.target_roles:
        gaps.append(
            Gap(
                field="target_roles",
                severity="high",
                message="No target roles set — recruiters search by role keywords.",
            )
        )

    if not profile.career_goals.strip():
        gaps.append(
            Gap(
                field="career_goals",
                severity="medium",
                message="Career goals are empty — needed to tailor recommendations.",
            )
        )

    if len(profile.about.strip()) < MIN_ABOUT_CHARS:
        gaps.append(
            Gap(
                field="about",
                severity="high",
                message="About section is missing or too short to rank well.",
            )
        )

    if not profile.headline.strip():
        gaps.append(
            Gap(
                field="headline",
                severity="high",
                message="Headline is empty — it is the most-searched field.",
            )
        )

    if len(profile.skills) < MIN_SKILLS:
        gaps.append(
            Gap(
                field="skills",
                severity="medium",
                message=f"Fewer than {MIN_SKILLS} skills listed — hurts search match.",
            )
        )

    has_metrics = any(
        _has_quantified_impact(e.description or "") for e in profile.experiences
    )
    if profile.experiences and not has_metrics:
        gaps.append(
            Gap(
                field="experiences",
                severity="medium",
                message="Experience bullets lack quantified impact (numbers/metrics).",
            )
        )

    return gaps
