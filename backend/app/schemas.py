"""Domain schemas (Pydantic) shared by services, the API, and LLM IO.

These are the normalized shapes the engine reasons about. SQLModel tables in
``app.models`` persist these as JSON.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Priority = Literal["high", "medium", "low"]
Impact = Literal["high", "medium", "low", "none"]
# The concrete edit to make on the LinkedIn profile. These are the only verbs
# the product offers — every recommendation is one of them so the user always
# knows whether to add, replace, enhance, remove, or keep a section.
Action = Literal["add", "replace", "enhance", "remove", "keep"]

# Verbs local models commonly emit, mapped onto our canonical actions.
_ACTION_SYNONYMS = {
    "new": "add",
    "create": "add",
    "include": "add",
    "insert": "add",
    "rewrite": "replace",
    "swap": "replace",
    "rework": "replace",
    "redo": "replace",
    "update": "enhance",
    "edit": "enhance",
    "improve": "enhance",
    "optimize": "enhance",
    "optimise": "enhance",
    "strengthen": "enhance",
    "expand": "enhance",
    "refine": "enhance",
    "revise": "enhance",
    "tweak": "enhance",
    "delete": "remove",
    "drop": "remove",
    "cut": "remove",
    "trim": "remove",
    "retain": "keep",
    "leave": "keep",
}

# Synonyms local models commonly emit for the rating fields.
_RATING_SYNONYMS = {
    "n/a": "none",
    "na": "none",
    "nil": "none",
    "very high": "high",
    "very low": "low",
    "moderate": "medium",
    "mid": "medium",
    "medium-high": "high",
    "med": "medium",
}


def _normalize_rating(value: object, allowed: set[str], default: str) -> str:
    """Coerce model output (e.g. 'High', 'N/A') into an allowed lowercase value.

    Small local models don't reliably honor enums, so we normalize rather than
    reject — keeping generation robust instead of erroring out.
    """
    if not isinstance(value, str):
        return default
    s = value.strip().lower()
    if s in allowed:
        return s
    return _RATING_SYNONYMS.get(s, default)


class Experience(BaseModel):
    title: str = ""
    company: str = ""
    start: str = ""
    end: str = ""
    description: str = ""


class Education(BaseModel):
    school: str = ""
    degree: str = ""
    field: str = ""
    year: str = ""


class CandidateProfile(BaseModel):
    """The unified profile built from resume + LinkedIn + intake answers."""

    headline: str = ""
    about: str = ""
    location: str = ""
    experiences: list[Experience] = Field(default_factory=list)
    educations: list[Education] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    target_roles: list[str] = Field(default_factory=list)
    career_goals: str = ""


class Gap(BaseModel):
    """A detected weakness/missing piece used to drive intake questions."""

    field: str
    severity: Priority
    message: str


class Recommendation(BaseModel):
    id: str = ""
    section: str
    issue: str
    suggestion: str
    original_suggestion: str = ""
    rationale: str = ""
    # What to do to this LinkedIn section. Defaults to "enhance" because most
    # recommendations refine existing content rather than add/remove sections.
    action: Action = "enhance"
    priority: Priority = "medium"
    discoverability_impact: Impact = "medium"

    @field_validator("action", mode="before")
    @classmethod
    def _norm_action(cls, v: object) -> str:
        if not isinstance(v, str):
            return "enhance"
        s = v.strip().lower()
        if s in {"add", "replace", "enhance", "remove", "keep"}:
            return s
        return _ACTION_SYNONYMS.get(s, "enhance")

    @field_validator("priority", mode="before")
    @classmethod
    def _norm_priority(cls, v: object) -> str:
        return _normalize_rating(v, {"high", "medium", "low"}, "medium")

    @field_validator("discoverability_impact", mode="before")
    @classmethod
    def _norm_impact(cls, v: object) -> str:
        return _normalize_rating(v, {"high", "medium", "low", "none"}, "medium")


class RecommendationReport(BaseModel):
    recommendations: list[Recommendation] = Field(default_factory=list)


class IntakeQuestion(BaseModel):
    field: str
    question: str


class IntakeTurn(BaseModel):
    """LLM output for one intake step: either a next question or completion."""

    question: IntakeQuestion | None = None
    done: bool = False


# --- API request/response payloads -------------------------------------------------


class ProfileImport(BaseModel):
    """Profile data extracted from LinkedIn by the extension."""

    headline: str = ""
    about: str = ""
    location: str = ""
    experiences: list[Experience] = Field(default_factory=list)
    educations: list[Education] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class ProfileTextImport(BaseModel):
    """Raw profile text scraped from LinkedIn by the extension, to be
    structured by the LLM (LinkedIn's markup is obfuscated, so we anchor on
    section heading text and let the model parse the content).

    ``sections`` maps canonical section names (about/experience/...) to their
    verbatim text so the backend can fill free-text fields directly instead of
    relying on the model to echo long text back without summarizing it.
    """

    text: str = ""
    sections: dict[str, str] = Field(default_factory=dict)
    sections_found: list[str] = Field(default_factory=list)


class ProfileResponse(BaseModel):
    profile: CandidateProfile
    gaps: list[Gap] = Field(default_factory=list)


class IntakeAnswer(BaseModel):
    session_id: int
    answer: str


class IntakeStartResponse(BaseModel):
    session_id: int
    question: IntakeQuestion | None = None
    done: bool = False


class IntakeAnswerResponse(BaseModel):
    question: IntakeQuestion | None = None
    done: bool = False


class RefinedSuggestion(BaseModel):
    """Validated LLM output for a single refine turn."""

    suggestion: str = ""
    rationale: str = ""


class RefineRequest(BaseModel):
    instruction: str

    @field_validator("instruction")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        # An empty/whitespace instruction has nothing to act on; reject it at the
        # API boundary (FastAPI turns this into a 422) instead of burning an LLM call.
        stripped = v.strip()
        if not stripped:
            raise ValueError("instruction must not be empty")
        return stripped


class RefineMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class RefineResponse(BaseModel):
    recommendation: Recommendation
    thread: list[RefineMessage] = Field(default_factory=list)


class RefineThread(BaseModel):
    recommendation: Recommendation
    thread: list[RefineMessage] = Field(default_factory=list)
