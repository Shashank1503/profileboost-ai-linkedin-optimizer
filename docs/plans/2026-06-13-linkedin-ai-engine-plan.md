# LinkedIn AI Recommendation Engine — Phase 1 Implementation Plan

**Goal:** Build the Phase 1 MVP — a local-first engine that ingests a resume + LinkedIn profile, runs an AI-driven intake, and produces structured profile recommendations — plus a Chrome extension that extracts the user's profile and renders the report.

**Architecture:** Chrome extension (TS, MV3, React side panel) talks to a local FastAPI backend on `http://localhost:8000`. The backend parses documents, merges them into a `CandidateProfile`, runs intake + recommendation generation through an `LLMProvider` abstraction (Ollama default, Fake for tests, Bedrock later), and stores everything in SQLite + a local `uploads/` folder under `~/.linkedin-ai-engine/`.

**Tech Stack:** Python 3.10+, FastAPI, SQLModel, Pydantic, pdfplumber, python-docx, pytesseract, Ollama client, pytest. TypeScript, Manifest V3, React, Vite, Vitest.

See spec: `docs/specs/2026-06-13-linkedin-ai-engine-design.md`. Honor `AGENTS.md` constraints (local-first, no scraping/auto-edit, LLM behind abstraction, Phase 1 scope only).

---

## Backend

### Task 1: Backend scaffolding & config

**Files:**
- Create: `backend/pyproject.toml`, `backend/app/__init__.py`, `backend/app/config.py`, `backend/app/main.py`, `backend/.env.example`, `backend/tests/__init__.py`, `backend/tests/conftest.py`

- [ ] **Step 1:** Write `backend/tests/test_config.py` asserting `get_settings().llm_provider == "fake"` when `LLM_PROVIDER=fake` is set, and that the default app data dir resolves under the user home / an override env var.
- [ ] **Step 2:** Run `pytest backend/tests/test_config.py -v` → FAIL (no `config`).
- [ ] **Step 3:** Implement `app/config.py` using `pydantic-settings` (`Settings` with `llm_provider`, `llm_model`, `ollama_host`, `app_data_dir`, `cors_origins`). `get_settings()` is `lru_cache`d. Allow `APP_DATA_DIR` override for tests.
- [ ] **Step 4:** Implement minimal `app/main.py` (`FastAPI()` + CORS for `chrome-extension://*` and localhost + `/health` returning provider/model).
- [ ] **Step 5:** Run tests → PASS. **Commit:** `feat(backend): scaffold FastAPI app + settings`.

### Task 2: LLM provider abstraction (Fake + Ollama)

**Files:**
- Create: `backend/app/llm/__init__.py`, `backend/app/llm/base.py`, `backend/app/llm/fake.py`, `backend/app/llm/ollama_provider.py`, `backend/app/llm/factory.py`, `backend/tests/test_llm.py`

- [ ] **Step 1:** Write `test_llm.py`: `FakeLLMProvider.complete_json(...)` returns a pre-seeded dict; `chat()` returns a canned string; `get_provider("fake")` returns a `FakeLLMProvider`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Define `LLMProvider` Protocol/ABC in `base.py`: `chat(messages) -> str`, `complete_json(prompt, schema_model, system=None) -> BaseModel` (parses + validates with Pydantic, retry-with-repair up to 2x). Implement `FakeLLMProvider` (seedable responses) and `OllamaProvider` (uses `ollama` python client, `format="json"`). `factory.get_provider(name)` maps `fake|ollama|bedrock`.
- [ ] **Step 4:** Run → PASS. **Commit:** `feat(backend): LLM provider abstraction with fake + ollama`.

### Task 3: Domain models & storage

**Files:**
- Create: `backend/app/models.py`, `backend/app/db.py`, `backend/tests/test_db.py`

- [ ] **Step 1:** Write `test_db.py`: create a `CandidateProfile` row, read it back, assert fields persist; in-memory/temp SQLite via `APP_DATA_DIR` tmp.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Define SQLModel tables: `CandidateProfile`, `SourceDocument`, `IntakeSession`, `IntakeMessage`, `Recommendation` (+ JSON columns for list fields like experiences/skills). `db.py` provides `init_db()` + `get_session()`.
- [ ] **Step 4:** Run → PASS. **Commit:** `feat(backend): data models + sqlite storage`.

### Task 4: Resume ingestion (PDF/DOCX/image)

**Files:**
- Create: `backend/app/ingestion/__init__.py`, `backend/app/ingestion/parsers.py`, `backend/app/ingestion/service.py`, `backend/tests/test_ingestion.py`, `backend/tests/fixtures/sample_resume.pdf`, `.docx`, `.png`

- [ ] **Step 1:** Write `test_ingestion.py`: `extract_text(path)` returns non-empty text for each fixture; unsupported type raises `UnsupportedFileType`; corrupt file returns a graceful `ParseResult(ok=False, ...)`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `parsers.py`: `parse_pdf` (pdfplumber), `parse_docx` (python-docx), `parse_image` (pytesseract). `extract_text(path)` dispatches by extension. `service.py`: save upload to `uploads/`, parse, then `complete_json` to structure into `CandidateProfile` fields.
- [ ] **Step 4:** Run → PASS. **Commit:** `feat(backend): resume ingestion + parsers`.

### Task 5: Profile merge + gap detection

**Files:**
- Create: `backend/app/profile/__init__.py`, `backend/app/profile/merge.py`, `backend/app/profile/gaps.py`, `backend/tests/test_profile.py`

- [ ] **Step 1:** Write `test_profile.py`: merging a resume-derived profile + a LinkedIn-derived profile produces a union (LinkedIn wins for headline/about if present); `detect_gaps()` flags missing target roles, empty about, <5 skills, missing metrics in experience bullets.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `merge.py` (`merge_profiles(resume, linkedin) -> CandidateProfile`) + `gaps.py` (`detect_gaps(profile) -> list[Gap]`).
- [ ] **Step 4:** Run → PASS. **Commit:** `feat(backend): profile merge + gap detection`.

### Task 6: Conversational intake service

**Files:**
- Create: `backend/app/intake/__init__.py`, `backend/app/intake/service.py`, `backend/tests/test_intake.py`

- [ ] **Step 1:** Write `test_intake.py` (FakeLLMProvider): `start_intake(profile)` returns first question targeting a detected gap; `submit_answer(session, answer)` records the message and returns next question or `done=True`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `service.py`: generate gap-targeted questions via LLM, persist `IntakeSession`/`IntakeMessage`, extract structured answers back into the profile.
- [ ] **Step 4:** Run → PASS. **Commit:** `feat(backend): conversational intake service`.

### Task 7: Recommendation engine

**Files:**
- Create: `backend/app/recommendations/__init__.py`, `backend/app/recommendations/service.py`, `backend/app/recommendations/prompts.py`, `backend/tests/test_recommendations.py`

- [ ] **Step 1:** Write `test_recommendations.py` (FakeLLMProvider returning a valid report): `generate(profile)` returns a list of `Recommendation` with `section`, `issue`, `suggestion`, `priority`, `discoverability_impact`; invalid LLM JSON triggers repair retry then raises if still bad.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `prompts.py` (system + task templates incl. discoverability focus) and `service.py` (`generate(profile) -> list[Recommendation]`, validated via `complete_json`, persisted).
- [ ] **Step 4:** Run → PASS. **Commit:** `feat(backend): recommendation engine`.

### Task 8: API routes

**Files:**
- Create: `backend/app/routers/profile.py`, `intake.py`, `recommendations.py`, `data.py`; Modify: `backend/app/main.py`; Create: `backend/tests/test_api.py`

- [ ] **Step 1:** Write `test_api.py` (FastAPI `TestClient`, `LLM_PROVIDER=fake`): exercise `/health`, `/profile/import`, `/ingest/resume` (multipart), `/profile`, `/intake/start`, `/intake/answer`, `/recommendations/generate`, `/recommendations`, `DELETE /data` end-to-end.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement thin routers calling services; wire into `main.py`; typed error responses.
- [ ] **Step 4:** Run → PASS. **Commit:** `feat(backend): REST API routes + e2e test`.

---

## Extension

### Task 9: Extension scaffolding (MV3 + Vite + React)

**Files:**
- Create: `extension/package.json`, `tsconfig.json`, `vite.config.ts`, `manifest.json`, `src/background.ts`, `src/sidepanel/main.tsx`, `src/sidepanel/index.html`, `src/lib/api.ts`

- [ ] **Step 1:** Define `manifest.json` (MV3): `side_panel`, `content_scripts` on `*://*.linkedin.com/*`, `background` service worker, host permission for `http://localhost:8000/*`.
- [ ] **Step 2:** Implement `lib/api.ts` (typed fetch wrapper to backend + `health()`), `background.ts` (open side panel on action click, relay messages), minimal React side panel shell.
- [ ] **Step 3:** Run `npm run build` → `dist/` produced. **Commit:** `feat(ext): MV3 + React side panel scaffold`.

### Task 10: LinkedIn profile extraction (DOM)

**Files:**
- Create: `extension/src/content/extract.ts`, `extension/src/content/selectors.ts`, `extension/src/content/index.ts`, `extension/src/content/extract.test.ts`, `extension/tests/fixtures/profile.html`

- [ ] **Step 1:** Save a representative LinkedIn profile HTML fixture. Write `extract.test.ts` (Vitest + jsdom): `extractProfile(document)` returns `{headline, about, experiences[], skills[], educations[]}` from the fixture; empty doc → warning + empty fields.
- [ ] **Step 2:** Run `npm test` → FAIL.
- [ ] **Step 3:** Implement `selectors.ts` (ALL selectors centralized w/ fallbacks) + `extract.ts`. `content/index.ts` listens for an "extract" message and posts the result to the side panel/background.
- [ ] **Step 4:** Run → PASS. **Commit:** `feat(ext): LinkedIn profile DOM extraction`.

### Task 11: Side panel UI flow

**Files:**
- Create: `extension/src/sidepanel/App.tsx`, `components/HealthBanner.tsx`, `components/ResumeUpload.tsx`, `components/IntakeChat.tsx`, `components/Report.tsx`, `state.ts`

- [ ] **Step 1:** Build the flow: HealthBanner (polls `/health`, shows "start your local engine" if down) → "Import my LinkedIn profile" button (triggers content extraction) → ResumeUpload → IntakeChat → "Generate recommendations" → Report (section cards with copy buttons).
- [ ] **Step 2:** Wire to `lib/api.ts`. Handle loading/error states.
- [ ] **Step 3:** `npm run build` → loads as unpacked extension. **Commit:** `feat(ext): side panel intake + report UI`.

---

## Recommendation Follow-up (Refine)

> Added 2026-06-14. See `docs/specs/2026-06-14-recommendation-follow-up-design.md`.
> Adds a per-recommendation threaded refine conversation: the user gives free-text instructions on a
> single card ("add keyword X", "make it shorter"), the AI returns a revised suggestion that remembers
> earlier turns, the latest revision replaces the card's suggestion (persisted), and the user can revert.
> Approach A (additive): keep the JSON-blob report, give each recommendation a stable id, store the
> thread in a new table, and update the matching recommendation in place inside the latest report row.

### Task 12: Backend — recommendation refine (schema, model, service, prompt, API)

**Files:**
- Modify: `backend/app/schemas.py` (add `id`/`original_suggestion` to `Recommendation`; add refine schemas)
- Modify: `backend/app/models.py` (add `RefineMessageRow`)
- Modify: `backend/app/recommendations/service.py` (stamp `id` + `original_suggestion` in `generate`)
- Create: `backend/app/recommendations/refine.py`
- Modify: `backend/app/recommendations/prompts.py` (add `REFINE_SYSTEM` + `build_refine_prompt`)
- Modify: `backend/app/routers/recommendations.py` (add 3 endpoints)
- Modify: `backend/app/profile/repository.py` (delete `RefineMessageRow` in `clear_all`)
- Create: `backend/tests/test_recommendations_refine.py`
- Modify: `backend/tests/test_recommendations.py` (assert generated recs get `id` + `original_suggestion`)

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_recommendations_refine.py`:

```python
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
```

Add to `backend/tests/test_recommendations.py` (alongside the existing tests):

```python
def test_generate_assigns_ids_and_original_suggestion():
    llm = FakeLLMProvider()
    llm.seed_json(VALID_REPORT)
    report = service.generate(CandidateProfile(), CandidateProfile(), llm)
    rec = report.recommendations[0]
    assert rec.id  # server-assigned, non-empty
    assert rec.original_suggestion == rec.suggestion
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest backend/tests/test_recommendations_refine.py -v`
Expected: FAIL (`ModuleNotFoundError: app.recommendations.refine` / missing schema fields).

- [ ] **Step 3: Implement**

In `backend/app/schemas.py`, add the two fields to `Recommendation` (place `id` first, `original_suggestion` right after `suggestion`):

```python
class Recommendation(BaseModel):
    id: str = ""
    section: str
    issue: str
    suggestion: str
    original_suggestion: str = ""
    rationale: str = ""
    # ... existing action/priority/discoverability_impact fields + validators unchanged ...
```

And append the refine schemas at the end of `schemas.py` (after `IntakeAnswerResponse`):

```python
class RefinedSuggestion(BaseModel):
    """Validated LLM output for a single refine turn."""

    suggestion: str = ""
    rationale: str = ""


class RefineRequest(BaseModel):
    instruction: str


class RefineMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class RefineResponse(BaseModel):
    recommendation: Recommendation
    thread: list[RefineMessage] = Field(default_factory=list)


class RefineThread(BaseModel):
    recommendation: Recommendation
    thread: list[RefineMessage] = Field(default_factory=list)
```

In `backend/app/models.py`, add a new table (after `RecommendationRow`):

```python
class RefineMessageRow(SQLModel, table=True):
    __tablename__ = "refine_message"

    id: Optional[int] = Field(default=None, primary_key=True)
    # The Recommendation.id this follow-up turn belongs to.
    recommendation_id: str = Field(index=True)
    role: str  # "user" (instruction) | "assistant" (revised suggestion)
    content: str
    created_at: datetime = Field(default_factory=_utcnow)
```

In `backend/app/recommendations/service.py`, stamp ids in `generate` (add the import and the loop):

```python
from uuid import uuid4
# ...
def generate(
    linkedin: CandidateProfile,
    resume: CandidateProfile,
    llm: LLMProvider,
) -> RecommendationReport:
    report = llm.complete_json(
        build_prompt(linkedin, resume),
        schema=RecommendationReport,
        system=SYSTEM,
        task="generate_recommendations",
    )
    # Each recommendation needs a stable id so a refine thread can anchor to it,
    # and we capture the first suggestion so the user can revert later.
    for rec in report.recommendations:
        if not rec.id:
            rec.id = uuid4().hex
        if not rec.original_suggestion:
            rec.original_suggestion = rec.suggestion
    _persist(report)
    return report
```

Create `backend/app/recommendations/refine.py`:

```python
"""Per-recommendation follow-up (refine) conversation.

Generation lives in ``service.py``; this module handles refining ONE existing
recommendation through a threaded conversation. The latest report is stored as a
single JSON blob (``RecommendationRow``); we find the target recommendation by id
and update it in place so ``GET /recommendations`` reflects the newest revision.
"""

from __future__ import annotations

from sqlmodel import select

from app.db import get_session
from app.llm.base import LLMProvider
from app.models import RecommendationRow, RefineMessageRow
from app.profile import repository
from app.recommendations.prompts import REFINE_SYSTEM, build_refine_prompt
from app.schemas import (
    Recommendation,
    RecommendationReport,
    RefinedSuggestion,
    RefineMessage,
    RefineResponse,
    RefineThread,
)


def _latest_row_id_and_report() -> tuple[int | None, RecommendationReport]:
    with get_session() as session:
        row = session.exec(
            select(RecommendationRow).order_by(RecommendationRow.id.desc())
        ).first()
        if row is None:
            return None, RecommendationReport()
        return row.id, RecommendationReport.model_validate(row.data)


def _find(report: RecommendationReport, rec_id: str) -> Recommendation | None:
    return next((r for r in report.recommendations if r.id == rec_id), None)


def _thread_messages(rec_id: str) -> list[RefineMessage]:
    with get_session() as session:
        rows = session.exec(
            select(RefineMessageRow)
            .where(RefineMessageRow.recommendation_id == rec_id)
            .order_by(RefineMessageRow.id)
        ).all()
        return [RefineMessage(role=r.role, content=r.content) for r in rows]


def _require_rec(rec_id: str) -> tuple[int, Recommendation]:
    row_id, report = _latest_row_id_and_report()
    rec = _find(report, rec_id)
    if rec is None or row_id is None:
        raise ValueError(f"Unknown recommendation {rec_id}")
    return row_id, rec


def load_thread(rec_id: str) -> RefineThread:
    _, rec = _require_rec(rec_id)
    return RefineThread(recommendation=rec, thread=_thread_messages(rec_id))


def refine(rec_id: str, instruction: str, llm: LLMProvider) -> RefineResponse:
    row_id, rec = _require_rec(rec_id)
    linkedin = repository.load_linkedin()
    resume = repository.load_resume()
    thread = _thread_messages(rec_id)

    prompt = build_refine_prompt(rec, linkedin, resume, thread, instruction)
    refined = llm.complete_json(
        prompt,
        schema=RefinedSuggestion,
        system=REFINE_SYSTEM,
        task="refine_recommendation",
    )

    with get_session() as session:
        session.add(
            RefineMessageRow(recommendation_id=rec_id, role="user", content=instruction)
        )
        session.add(
            RefineMessageRow(
                recommendation_id=rec_id, role="assistant", content=refined.suggestion
            )
        )
        row = session.get(RecommendationRow, row_id)
        report = RecommendationReport.model_validate(row.data)
        target = _find(report, rec_id)
        if not target.original_suggestion:
            target.original_suggestion = target.suggestion
        target.suggestion = refined.suggestion
        if refined.rationale:
            target.rationale = refined.rationale
        row.data = report.model_dump()
        session.add(row)
        session.commit()
        session.refresh(row)
        updated = _find(RecommendationReport.model_validate(row.data), rec_id)

    return RefineResponse(recommendation=updated, thread=_thread_messages(rec_id))


def revert(rec_id: str) -> Recommendation:
    row_id, _ = _require_rec(rec_id)
    with get_session() as session:
        row = session.get(RecommendationRow, row_id)
        report = RecommendationReport.model_validate(row.data)
        target = _find(report, rec_id)
        if target.original_suggestion:
            target.suggestion = target.original_suggestion
        row.data = report.model_dump()
        session.add(row)
        session.commit()
        session.refresh(row)
        return _find(RecommendationReport.model_validate(row.data), rec_id)
```

In `backend/app/recommendations/prompts.py`, add (after `build_prompt`):

```python
REFINE_SYSTEM = (
    "You are an expert LinkedIn profile coach and technical recruiter. You are "
    "refining ONE existing recommendation's suggested text based on the user's "
    "instruction.\n"
    "Rules:\n"
    "- Improve only the candidate's LinkedIn profile. NEVER edit or critique their "
    "resume; the resume is read-only evidence.\n"
    "- Do not invent facts about the candidate; stay truthful to the profile and "
    "resume provided.\n"
    "- Honor the user's instruction (e.g. add a keyword, add detail, make it "
    "shorter) while keeping the suggestion optimized for recruiter discoverability.\n"
    '- Return JSON of the form {"suggestion": "...", "rationale": "..."} where '
    "suggestion is the FULL revised, copy-pasteable text the user pastes into "
    "LinkedIn (not a diff or partial edit), and rationale briefly explains the change."
)


def build_refine_prompt(
    rec: "Recommendation",
    linkedin: CandidateProfile,
    resume: CandidateProfile,
    thread: list["RefineMessage"],
    instruction: str,
) -> str:
    history = (
        "\n".join(
            f"{'User instruction' if m.role == 'user' else 'Your revision'}: {m.content}"
            for m in thread
        )
        or "(no previous turns)"
    )
    return (
        f"You are refining the recommendation for the LinkedIn '{rec.section}' "
        f"section (action: {rec.action}).\n"
        f"Issue being addressed: {rec.issue}\n\n"
        "=== CURRENT SUGGESTION (the text to revise) ===\n"
        f"{rec.suggestion}\n\n"
        "=== CURRENT LINKEDIN PROFILE (read-only context) ===\n"
        f"{linkedin.model_dump_json(indent=2)}\n\n"
        "=== SOURCE MATERIAL: resume + intake answers (read-only evidence) ===\n"
        f"{resume.model_dump_json(indent=2)}\n\n"
        "=== CONVERSATION SO FAR ===\n"
        f"{history}\n\n"
        "=== NEW INSTRUCTION FROM THE USER ===\n"
        f"{instruction}\n\n"
        "Rewrite the suggestion to satisfy the new instruction, taking the "
        "conversation so far into account. Return ONLY the JSON object described "
        "in the system prompt."
    )
```

Add the imports `build_refine_prompt` needs at the top of `prompts.py`:

```python
from app.schemas import CandidateProfile, Recommendation, RefineMessage
```

In `backend/app/routers/recommendations.py`, add the endpoints (and imports):

```python
from app.recommendations import refine as refine_svc
from app.schemas import (
    Recommendation,
    RecommendationReport,
    RefineRequest,
    RefineResponse,
    RefineThread,
)


@router.post("/recommendations/{rec_id}/refine", response_model=RefineResponse)
def refine(rec_id: str, payload: RefineRequest) -> RefineResponse:
    try:
        return refine_svc.refine(rec_id, payload.instruction, get_provider())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LLMError as exc:
        obs.log_event("pipeline", step="refine_failed", error=str(exc))
        raise HTTPException(
            status_code=502,
            detail="Could not refine this recommendation from the model.",
        ) from exc


@router.get("/recommendations/{rec_id}/thread", response_model=RefineThread)
def thread(rec_id: str) -> RefineThread:
    try:
        return refine_svc.load_thread(rec_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/recommendations/{rec_id}/revert", response_model=Recommendation)
def revert(rec_id: str) -> Recommendation:
    try:
        return refine_svc.revert(rec_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
```

In `backend/app/profile/repository.py`, add `RefineMessageRow` to `clear_all`'s import and deletion loop so "delete all my data" stays complete:

```python
    from app.models import (
        DocumentRow,
        IntakeMessageRow,
        IntakeSessionRow,
        RecommendationRow,
        RefineMessageRow,
    )

    with get_session() as session:
        for model in (
            RefineMessageRow,
            RecommendationRow,
            IntakeMessageRow,
            IntakeSessionRow,
            DocumentRow,
            ProfileRow,
        ):
            for row in session.exec(select(model)).all():
                session.delete(row)
        session.commit()
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest backend/tests/test_recommendations_refine.py backend/tests/test_recommendations.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/schemas.py backend/app/models.py backend/app/recommendations/ \
  backend/app/routers/recommendations.py backend/app/profile/repository.py \
  backend/tests/test_recommendations_refine.py backend/tests/test_recommendations.py
git commit -m "feat(backend): per-recommendation refine (threaded follow-up)"
```

### Task 13: Extension — refine UI (types, API client, RefineThread, Report wiring)

**Files:**
- Modify: `extension/src/lib/types.ts` (add `id`/`original_suggestion` + refine types)
- Modify: `extension/src/lib/api.ts` (add `refineRecommendation`, `getRefineThread`, `revertRecommendation`)
- Create: `extension/src/sidepanel/components/RefineThread.tsx`
- Modify: `extension/src/sidepanel/components/Report.tsx` (expander + current-suggestion state)
- Create: `extension/src/lib/api.test.ts`

- [ ] **Step 1: Write the failing test**

Create `extension/src/lib/api.test.ts`:

```ts
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
});

function mockFetchOnce(body: unknown) {
  return vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    })
  );
}

describe("refine api", () => {
  it("posts an instruction to the refine endpoint", async () => {
    const spy = mockFetchOnce({
      recommendation: {
        id: "abc",
        section: "about",
        action: "enhance",
        issue: "thin",
        suggestion: "Revised.",
        original_suggestion: "Original.",
        rationale: "",
        priority: "high",
        discoverability_impact: "high",
      },
      thread: [
        { role: "user", content: "add keyword" },
        { role: "assistant", content: "Revised." },
      ],
    });
    const resp = await api.refineRecommendation("abc", "add keyword");
    expect(resp.recommendation.suggestion).toBe("Revised.");
    expect(resp.thread).toHaveLength(2);
    const [url, init] = spy.mock.calls[0];
    expect(url).toContain("/recommendations/abc/refine");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(init?.body as string)).toEqual({ instruction: "add keyword" });
  });

  it("fetches a recommendation thread", async () => {
    const spy = mockFetchOnce({
      recommendation: { id: "abc", suggestion: "x", original_suggestion: "x" },
      thread: [],
    });
    await api.getRefineThread("abc");
    expect(spy.mock.calls[0][0]).toContain("/recommendations/abc/thread");
  });

  it("reverts a recommendation", async () => {
    const spy = mockFetchOnce({ id: "abc", suggestion: "Original.", original_suggestion: "Original." });
    const rec = await api.revertRecommendation("abc");
    expect(rec.suggestion).toBe("Original.");
    const [url, init] = spy.mock.calls[0];
    expect(url).toContain("/recommendations/abc/revert");
    expect(init?.method).toBe("POST");
  });
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run (from `extension/`): `npm test -- api`
Expected: FAIL (`api.refineRecommendation is not a function`).

- [ ] **Step 3: Implement**

In `extension/src/lib/types.ts`, extend `Recommendation` and add refine types:

```ts
export interface Recommendation {
  id: string;
  section: string;
  action: RecommendationAction;
  issue: string;
  suggestion: string;
  original_suggestion: string;
  rationale: string;
  priority: "high" | "medium" | "low";
  discoverability_impact: "high" | "medium" | "low" | "none";
}

export interface RefineMessage {
  role: "user" | "assistant";
  content: string;
}

export interface RefineResponse {
  recommendation: Recommendation;
  thread: RefineMessage[];
}

export interface RefineThread {
  recommendation: Recommendation;
  thread: RefineMessage[];
}
```

In `extension/src/lib/api.ts`, add to the `api` object and imports:

```ts
import type {
  // ...existing imports...
  Recommendation,
  RefineResponse,
  RefineThread,
} from "./types";

// inside the `api` object:
  refineRecommendation: (recId: string, instruction: string) =>
    request<RefineResponse>(`/recommendations/${recId}/refine`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ instruction }),
    }),

  getRefineThread: (recId: string) =>
    request<RefineThread>(`/recommendations/${recId}/thread`),

  revertRecommendation: (recId: string) =>
    request<Recommendation>(`/recommendations/${recId}/revert`, {
      method: "POST",
    }),
```

Create `extension/src/sidepanel/components/RefineThread.tsx`:

```tsx
import { useEffect, useState } from "react";

import { api, BackendError } from "../../lib/api";
import type { RefineMessage } from "../../lib/types";

interface Props {
  recId: string;
  // Called with the new suggestion text whenever a refine succeeds, so the
  // parent card can update what its Copy button yields.
  onRevised: (suggestion: string) => void;
}

export function RefineThread({ recId, onRevised }: Props) {
  const [messages, setMessages] = useState<RefineMessage[]>([]);
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .getRefineThread(recId)
      .then((t) => active && setMessages(t.thread))
      .catch((err) =>
        active && setError(err instanceof BackendError ? err.message : String(err))
      );
    return () => {
      active = false;
    };
  }, [recId]);

  async function send() {
    const text = instruction.trim();
    if (!text) return;
    setInstruction("");
    setBusy(true);
    setError("");
    setMessages((m) => [...m, { role: "user", content: text }]);
    try {
      const resp = await api.refineRecommendation(recId, text);
      setMessages(resp.thread);
      onRevised(resp.recommendation.suggestion);
    } catch (err) {
      setError(err instanceof BackendError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="refine">
      <div className="chat">
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            {m.content}
          </div>
        ))}
        <div className="row">
          <input
            type="text"
            value={instruction}
            placeholder="e.g. add the keyword 'platform engineering'…"
            onChange={(e) => setInstruction(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && send()}
            disabled={busy}
          />
          <button className="primary" onClick={send} disabled={busy}>
            {busy ? "Refining…" : "Refine"}
          </button>
        </div>
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  );
}
```

Modify `extension/src/sidepanel/components/Report.tsx` so each `RecCard` tracks its current suggestion,
exposes a refine expander, and offers revert:

```tsx
import { useState } from "react";

import { api } from "../../lib/api";
import { RefineThread } from "./RefineThread";
// ...existing imports (types, CopyButton, ACTION_LABELS) ...

function RecCard({ rec }: { rec: Recommendation }) {
  const actionLabel = ACTION_LABELS[rec.action] ?? "Update on LinkedIn";
  const [suggestion, setSuggestion] = useState(rec.suggestion);
  const [open, setOpen] = useState(false);
  const revised = suggestion !== rec.original_suggestion && rec.original_suggestion !== "";

  async function revert() {
    const updated = await api.revertRecommendation(rec.id);
    setSuggestion(updated.suggestion);
  }

  return (
    <div className="rec">
      <div className="meta">
        <span className="tag section">{rec.section}</span>
        <span className={`tag action ${rec.action}`}>{actionLabel}</span>
        <span className={`tag ${rec.priority}`}>{rec.priority} priority</span>
        <span className="tag">find-ability: {rec.discoverability_impact}</span>
      </div>
      {rec.issue && <p className="issue">{rec.issue}</p>}
      <div className="suggestion">
        <div className="suggestion-head">
          <strong>{actionLabel}</strong>
          <CopyButton text={suggestion} />
        </div>
        {suggestion}
      </div>
      {rec.rationale && <p className="muted" style={{ marginTop: 6 }}>{rec.rationale}</p>}
      <div className="rec-actions">
        <button className="ghost" onClick={() => setOpen((o) => !o)}>
          {open ? "Hide follow-up" : "Refine with AI"}
        </button>
        {revised && (
          <button className="ghost" onClick={revert}>
            Revert to original
          </button>
        )}
      </div>
      {open && <RefineThread recId={rec.id} onRevised={setSuggestion} />}
    </div>
  );
}
```

- [ ] **Step 4: Run the test + typecheck + build**

Run (from `extension/`): `npm test -- api` → PASS; `npm run typecheck` → no errors;
`npm run build` → `dist/` produced.

- [ ] **Step 5: Commit**

```bash
git add extension/src/lib/types.ts extension/src/lib/api.ts \
  extension/src/sidepanel/components/RefineThread.tsx \
  extension/src/sidepanel/components/Report.tsx extension/src/lib/api.test.ts
git commit -m "feat(ext): per-recommendation refine UI"
```

- [ ] **Step 6 (post-review addition): restore saved report on mount.** Add a mount
  `useEffect` in `extension/src/sidepanel/App.tsx` that calls `api.getProfile()` +
  `api.getRecommendations()` and, when data exists, sets `imported`/`gaps`/`report` so the
  persisted (possibly refined) report is shown when the side panel reopens. Errors are swallowed so
  a fresh user still sees the empty initial state. This delivers the design's "survives reopening
  the side panel" requirement, which the original task list omitted.

- [ ] **Step 7 (post-review addition): backend tests.** Add a unit test that the in-transaction
  stale-report guard in `refine()` raises when the report is regenerated *during* the LLM call, and
  HTTP-level `TestClient` tests for `POST /refine` / `GET /thread` / `POST /revert` (happy path +
  404 on unknown id), monkeypatching `get_provider` on the recommendations router with a seeded
  `FakeLLMProvider`.

> **Follow-ups (completed 2026-06-14):**
> - [x] Reject empty/whitespace `RefineRequest.instruction` server-side via a Pydantic `field_validator`
>   (FastAPI returns 422 before any LLM call). Tested at the schema and API levels.
> - [x] Roll back the optimistic user bubble in `RefineThread` on refine failure and restore the typed
>   instruction so the user can retry. Covered by a `RefineThread` component test.
> - [x] Garbage-collect orphaned `refine_message` rows when a report is regenerated, via
>   `refine.prune_orphan_threads(report)` called from `service.generate()`.
> - [x] Added `@testing-library/react` + `@testing-library/dom` (dev) and a `RefineThread.test.tsx`
>   covering the happy path (revised suggestion shown, parent notified) and the failure rollback.

---

## Finalization

### Task 14: READMEs, run scripts, .gitignore

**Files:**
- Create: root `README.md`, `backend/README.md`, `extension/README.md`, `.gitignore`, `scripts/dev.sh`

- [ ] **Step 1:** Root README: what it is, prerequisites (Python, Node, Ollama + `ollama pull llama3.1`), run steps, privacy note.
- [ ] **Step 2:** `.gitignore` (`.venv`, `__pycache__`, `node_modules`, `dist`, `*.db`, `.env`, `uploads/`). `scripts/dev.sh` starts backend.
- [ ] **Step 3:** **Commit:** `docs: add READMEs + run scripts`.

---

## Self-Review

- **Spec coverage:** ingestion (T4), intake (T6), recommendations (T7), discoverability (T7 prompts), local storage/privacy (T3, `DELETE /data` T8), LLM abstraction + swap (T2), extension extraction (T10) + UI (T11), health/onboarding (T9/T11), error handling (parsers T4, repair retries T2/T7, empty-extraction T10), recommendation follow-up/refine — threaded, persistent, per-card (backend T12, extension T13; design spec `2026-06-14-recommendation-follow-up-design.md`). All covered.
- **Placeholder scan:** none — each task names exact files, behaviors, and commit messages.
- **Type consistency:** `CandidateProfile`, `Recommendation` (now with `id`/`original_suggestion`), `RefineResponse`/`RefineThread`, `LLMProvider.complete_json`, `extractProfile` used consistently across tasks. Refine prompts use the distinct substring `"refining the recommendation"` so the `FakeLLMProvider` can be seeded per call.
- **Scope:** Phase 1 only; refine reuses existing Phase 1 foundations (LLM abstraction, JSON-blob report storage, intake conversational pattern). Phase 2/3 excluded per `AGENTS.md`.
