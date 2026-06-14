# LinkedIn AI Recommendation Engine — Design Spec

**Date:** 2026-06-13
**Status:** Approved (design), implementation in progress
**Owner:** Shashank

---

## 1. Summary

A **local-first AI engine** that helps a single user strengthen their LinkedIn presence so they
get discovered by recruiters and founders. The user connects their own LinkedIn (via a Chrome
extension running in their logged-in session), uploads their resume (PDF / DOCX / image), and
answers a few AI-driven follow-up questions. The engine then produces **structured, section-by-section
profile recommendations** with concrete rewrite suggestions optimized for recruiter discoverability.

Two later phases extend it to **content/post generation** and a **feed comment assistant**.

The product is **privacy-first**: all data and AI inference stay on the user's machine. The LLM is
self-hosted (Llama via Ollama) behind a provider abstraction, so it can later be swapped to AWS
Bedrock for a commercial, hosted offering.

## 2. Goals & Non-Goals

### Goals
- Ingest a user's resume (PDF/DOCX/image) and their own LinkedIn profile into one normalized model.
- Run an AI-driven conversational intake to fill gaps (career goals, target roles, etc.).
- Produce a structured profile report: per-section issues + concrete rewrite suggestions + priority +
  discoverability impact.
- Treat **recruiter discoverability** as a first-class scoring dimension (keywords, skills, headline).
- Keep all data and inference **local**; no telemetry, no data leaving the machine.
- Architect the LLM access so the provider (Ollama → Bedrock) is a one-config swap.

### Non-Goals (for the MVP)
- No separate recruiter marketplace/directory (discoverability is achieved by optimizing the profile).
- No auto-editing of the user's LinkedIn profile (user copies suggestions manually — ToS-safe).
- No scraping of other people's profiles or large-scale data collection.
- No multi-user accounts / cloud SaaS in the MVP (structured to allow it later).
- No official LinkedIn API dependency (its API can't read the feed or arbitrary profiles).

## 3. Key Decisions (from brainstorming)

| Decision | Choice | Rationale |
|---|---|---|
| Platform | LinkedIn | Where professional profiles, posts, and recruiter discovery live. |
| Data access | Chrome extension in the user's own logged-in session | Only realistic + ToS-respecting way to read the feed/own profile. |
| Recruiter discovery | Optimize-only (no marketplace) | Strong profile + content → organic discovery. |
| MVP core | Profile analysis + recommendations | Highest-value capability. |
| LLM | Self-hosted Llama (Ollama) now; Bedrock later | Privacy/cost control now; commercialization path later. |
| Backend | Python / FastAPI | Best AI + document-parsing ecosystem. |
| Extension | TypeScript (Manifest V3) + React/Vite side panel | Required for Chrome; React for the UI surface. |
| Deployment | Local-first, single-user | Max privacy; matches self-hosted Llama. |
| Intake | AI-driven conversational gap-filling | Smarter than a fixed form; less user effort. |

## 4. Architecture (Approach A)

Three locally-running parts:

### 4.1 Chrome Extension (TypeScript, Manifest V3)
- **Content script** injected on `linkedin.com`: extracts the user's *own* profile from the DOM
  (headline, About, experience, education, skills). Phase 3 reads home-feed posts. DOM selectors are
  isolated in a single module with resilient fallbacks + empty-extraction warnings.
- **Side panel UI** (React + Vite): the main surface — intake chat, recommendation report, content
  drafts (P2), comment suggestions (P3).
- **Background service worker**: message bridge between content script and side panel; talks to the
  local backend at `http://localhost:8000`.

### 4.2 Local Backend (Python / FastAPI)
- **Ingestion service**: PDF (pdfplumber), DOCX (python-docx), image OCR (pytesseract; optional local
  vision model) → normalized `CandidateProfile`. Per-file graceful failure; partial ingestion allowed.
- **Intake service**: detects gaps in the profile and generates AI follow-up questions; records answers.
- **Analysis service**: merges resume + LinkedIn profile + intake answers into a unified profile, scores
  each section + discoverability, and generates concrete rewrite suggestions via the LLM.
- **LLM provider layer**: `LLMProvider` interface with `OllamaProvider` (default) and `BedrockProvider`
  (commercialization), plus a `FakeLLMProvider` for tests. Structured outputs validated with Pydantic;
  retry-with-repair on malformed JSON.
- **Storage**: SQLite (SQLModel/SQLAlchemy) for structured data + a local `uploads/` folder for files,
  all under `~/.linkedin-ai-engine/`.

### 4.3 LLM Runtime
- Ollama serving a Llama model locally (e.g., `llama3.1`); optional vision model for image resumes.
- Selected via `.env`: `LLM_PROVIDER=ollama|bedrock`, model name, host/credentials.

### 4.4 Repo layout
```
linkedin-ai-engine/
├── backend/          # FastAPI app, services, LLM providers, tests
├── extension/        # TS Chrome extension (content script, side panel, worker)
├── docs/             # specs + plans
└── AGENTS.md         # guardrails for any agent session
```

## 5. Core Data Flow (Phase 1)

1. User runs the backend + Ollama, installs the extension.
2. User opens their LinkedIn profile → content script extracts profile JSON → `POST /profile/import`.
3. User uploads resume in the side panel → `POST /ingest/resume` → parsed to structured data.
4. Backend merges resume + LinkedIn profile → unified `CandidateProfile`; detects gaps.
5. Intake chat: backend returns AI-generated follow-up questions → user answers → `POST /intake/answer`
   → profile enriched.
6. `POST /recommendations/generate` → engine scores each section + discoverability and generates a
   structured report (per-section issue, suggested rewrite, rationale, priority, discoverability impact).
7. UI renders the report; the **user copies suggestions manually into LinkedIn** (we never auto-edit).
8. **Follow-up (refine):** for any single recommendation the user can hold a threaded conversation to
   refine its suggestion (`POST /recommendations/{id}/refine`) — e.g. "add keyword X", "make it
   shorter". The latest revision replaces the card's suggestion and is persisted; the user can revert.
   See `docs/specs/2026-06-14-recommendation-follow-up-design.md`.

## 6. Data Model

- **CandidateProfile**: `headline`, `about`, `experiences[]`, `educations[]`, `skills[]`,
  `certifications[]`, `location`, `target_roles[]`, `career_goals`, `source_refs`.
- **SourceDocument**: uploaded file metadata (filename, type, parsed status, extracted text ref).
- **IntakeSession** / **IntakeMessage**: conversational intake history + structured extracted answers.
- **Recommendation**: `id`, `section`, `action`, `issue`, `suggestion` (current text),
  `original_suggestion`, `rationale`, `priority`, `discoverability_impact`.
- **RefineMessage**: per-recommendation follow-up turn — `recommendation_id`, `role`
  (`user` instruction / `assistant` revision), `content`. (See the follow-up design spec.)
- **ContentDraft** (Phase 2): `topic`, `body`, `hashtags`, `rationale`.
- **CommentSuggestion** (Phase 3): `post_ref`, `suggested_comment`, `tone`, `rationale`.

## 7. API Surface (Phase 1)

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness + LLM provider/model status (extension uses this to detect "engine running"). |
| POST | `/profile/import` | Store extracted LinkedIn profile JSON. |
| POST | `/ingest/resume` | Upload + parse a resume file (PDF/DOCX/image). |
| GET | `/profile` | Get the current unified `CandidateProfile` + detected gaps. |
| POST | `/intake/start` | Begin intake; returns first AI follow-up questions. |
| POST | `/intake/answer` | Submit an answer; returns next question or completion. |
| POST | `/recommendations/generate` | Generate the structured profile report. |
| GET | `/recommendations` | Fetch the latest report. |
| POST | `/recommendations/{id}/refine` | Threaded follow-up: refine one recommendation's suggestion. |
| GET | `/recommendations/{id}/thread` | Fetch a recommendation's follow-up conversation. |
| POST | `/recommendations/{id}/revert` | Restore a recommendation's original suggestion. |
| DELETE | `/data` | Delete all local user data (privacy). |

## 8. Error Handling & Resilience

- **Backend/Ollama down** → extension shows a clear "start your local engine" state via `/health`.
- **Parsing failures** (corrupt PDF, poor OCR) → per-file graceful errors; partial ingestion allowed.
- **LLM malformed JSON** → bounded retries with a repair prompt, then a friendly surfaced error.
- **LinkedIn DOM changes** → selectors isolated in one module with fallbacks; warn if extraction is empty.
- All endpoints return typed error responses; the UI surfaces actionable messages.

## 9. Testing Strategy

- **Backend (`pytest`)**: unit tests for parsers (sample PDF/DOCX/image fixtures), profile-merge logic,
  recommendation schema validation, and **recommendation refine** (threaded follow-up: revision
  persists, thread carries prior turns, revert restores the original); a **FakeLLMProvider** for
  deterministic AI tests (no real model calls in unit tests); one end-to-end integration test of the
  full flow with the fake provider.
- **Extension (`vitest`)**: DOM-extraction tests against saved LinkedIn profile HTML fixtures; messaging
  tests.
- TDD where practical: write the failing test, then the implementation.

## 10. Phasing

- **Phase 1 (MVP)**: Ingestion + AI intake + profile recommendations (this spec's focus).
- **Phase 2**: Content/post generation (`ContentDraft`, reach-optimized posts, content calendar).
- **Phase 3**: Feed analysis + comment assistant (`CommentSuggestion`).

Phases 2–3 reuse Phase 1 foundations (extension bridge, LLM layer, profile model), so MVP work is not
throwaway.

## 11. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| LinkedIn DOM changes break extraction | Isolate selectors; resilient fallbacks; empty-extraction warnings; fixture tests. |
| Local LLM output quality varies | Strict Pydantic schemas + repair retries; prompt templates tuned per task; provider swap to Bedrock for higher quality. |
| Setup friction (Ollama + backend) | Clear README + `/health`-driven onboarding; future Phase = Tauri desktop bundle. |
| Image-resume OCR accuracy | Tesseract baseline + optional local vision model; allow user correction during intake. |
| ToS / account risk | No scraping, no auto-edit; operate only in the user's own session; manual copy of suggestions. |
