"""Merge a resume-derived profile and a LinkedIn-derived profile.

Strategy: LinkedIn is the live source of truth for free-text fields when it
has content (headline/about/location); the resume backfills anything missing.
List fields (experiences/skills/etc.) are unioned and de-duplicated.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

from app.schemas import CandidateProfile, Education, Experience

T = TypeVar("T", bound=BaseModel)

# Trailing org words that don't change a company's identity, so "Globex" and
# "Globex Systems" are treated as the same employer when de-duplicating roles.
_ORG_SUFFIXES = {
    "inc",
    "incorporated",
    "llc",
    "ltd",
    "limited",
    "corp",
    "corporation",
    "co",
    "company",
    "gmbh",
    "ag",
    "sa",
    "srl",
    "bv",
    "plc",
    "pvt",
    "private",
    "technologies",
    "technology",
    "systems",
    "solutions",
    "labs",
    "software",
    "group",
    "holdings",
}


def _normalize_text(value: str) -> str:
    """Lowercase, drop punctuation, and collapse whitespace for key matching."""
    cleaned = re.sub(r"[^\w\s]", " ", value.lower())
    return " ".join(cleaned.split())


def _normalize_org(value: str) -> str:
    """Normalize a company name so trivial variants collapse to one key.

    Strips trailing corporate suffixes ("Globex Systems" -> "globex") but never
    reduces the name to nothing.
    """
    tokens = _normalize_text(value).split()
    while len(tokens) > 1 and tokens[-1] in _ORG_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def _pick(primary: str, fallback: str) -> str:
    return primary.strip() if primary and primary.strip() else fallback.strip()


def _dedupe_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        key = v.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(v.strip())
    return out


def _exp_key(e: Experience) -> str:
    return f"{_normalize_text(e.title)}@{_normalize_org(e.company)}"


def _edu_key(e: Education) -> str:
    return f"{_normalize_text(e.degree)}@{_normalize_text(e.school)}"


def _backfill(
    target: BaseModel, src: BaseModel, prefer_longer: frozenset[str] = frozenset()
) -> None:
    """Fill empty string fields on ``target`` from ``src`` (in place).

    Lets two records for the same role/school be combined without losing data:
    e.g. LinkedIn supplies title+company while the resume supplies the richer
    description and dates. For fields in ``prefer_longer`` (free text like a
    job description), the longer of the two values wins so we keep the more
    detailed wording rather than the first one seen.
    """
    fields = type(target).model_fields
    for name in fields:
        # Only backfill plain string fields; never replace a list/other-typed
        # field (this helper is used on the all-string Experience/Education).
        if fields[name].annotation is not str:
            continue
        current = str(getattr(target, name, ""))
        value = getattr(src, name, "")
        if not current.strip():
            if str(value).strip():
                setattr(target, name, value)
        elif name in prefer_longer and len(str(value)) > len(current):
            setattr(target, name, value)


def _combine(
    items: list[T],
    key: Callable[[T], str],
    prefer_longer: frozenset[str] = frozenset(),
) -> list[T]:
    """De-duplicate by ``key`` while merging non-empty fields across duplicates."""
    by_key: dict[str, T] = {}
    order: list[str] = []
    for item in items:
        k = key(item)
        if k == "@":
            continue
        if k not in by_key:
            by_key[k] = item.model_copy()
            order.append(k)
        else:
            _backfill(by_key[k], item, prefer_longer)
    return [by_key[k] for k in order]


def merge_profiles(
    resume: CandidateProfile, linkedin: CandidateProfile
) -> CandidateProfile:
    """Combine two partial profiles into one unified profile."""
    return CandidateProfile(
        headline=_pick(linkedin.headline, resume.headline),
        about=_pick(linkedin.about, resume.about),
        location=_pick(linkedin.location, resume.location),
        experiences=_combine(
            [*linkedin.experiences, *resume.experiences],
            _exp_key,
            prefer_longer=frozenset({"description"}),
        ),
        educations=_combine([*linkedin.educations, *resume.educations], _edu_key),
        skills=_dedupe_strings([*linkedin.skills, *resume.skills]),
        certifications=_dedupe_strings(
            [*linkedin.certifications, *resume.certifications]
        ),
        target_roles=_dedupe_strings([*linkedin.target_roles, *resume.target_roles]),
        career_goals=_pick(linkedin.career_goals, resume.career_goals),
    )
