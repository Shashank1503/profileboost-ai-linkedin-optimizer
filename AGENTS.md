# AGENTS.md — ProfileBoost AI

This file is the source of truth for **any agent session** working in this repo. Read it fully before
making changes. Do not drift from the plan below.

> **Product name:** the user-facing brand is **ProfileBoost AI**. Do **not** use "LinkedIn" in the
> product name, extension name, package names, or UI branding — LinkedIn is a Microsoft trademark and
> branding with it creates takedown/IP risk. You **may** reference LinkedIn descriptively (nominative
> fair use: "works with LinkedIn") and you **must** keep the technical `linkedin.com` host
> permissions / content-script matches and the AI prompt context that name the LinkedIn profile —
> these are required for the app to function. Keep the "not affiliated with LinkedIn" disclaimer.

## What we are building

A **local-first, privacy-first AI engine** that helps a single user improve their **LinkedIn** presence
so recruiters/founders discover them. The user connects their own LinkedIn via a Chrome extension,
uploads a resume (PDF/DOCX/image), answers AI-driven follow-up questions, and gets **structured,
section-by-section profile recommendations** optimized for recruiter discoverability.

Authoritative documents (read these before coding):
- Design spec: `docs/specs/2026-06-13-linkedin-ai-engine-design.md`
- Implementation plan: `docs/plans/2026-06-13-linkedin-ai-engine-plan.md`

## Non-negotiable constraints (do not violate)

1. **Local-first.** All data + AI inference stay on the user's machine. No telemetry, no external
   network calls except to the configured LLM provider. Resume data is PII — never log it externally.
2. **No LinkedIn scraping or auto-editing.** Operate only inside the user's own logged-in session.
   Read their own profile/feed; the user **manually copies** suggestions into LinkedIn. This keeps us
   ToS-safe. Never automate profile edits or scrape other people's profiles.
3. **LLM is behind an abstraction.** All model calls go through the `LLMProvider` interface. Never call
   Ollama/Bedrock SDKs directly from services. Providers: `OllamaProvider` (default), `BedrockProvider`
   (commercialization), `FakeLLMProvider` (tests). Swapping providers must be a config-only change.
4. **No marketplace.** Recruiter discovery is achieved by optimizing the profile/content, not by
   building a separate directory. Do not add a marketplace.
5. **Stay in scope / phase.** MVP = Phase 1 only (ingestion + intake + profile recommendations).
   Phase 2 (content generation) and Phase 3 (feed comment assistant) are **later** — do not build them
   unless the current task explicitly says so.

## Tech stack

- **Backend:** Python 3.10+, FastAPI, SQLModel/SQLAlchemy + SQLite, Pydantic. Parsing: pdfplumber (PDF;
  MIT-licensed, chosen over PyMuPDF to keep the project AGPL-free), python-docx (DOCX), pytesseract
  (image OCR). LLM: Ollama client now, AWS Bedrock later.
- **Extension:** TypeScript, Manifest V3, React + Vite (side panel). Vitest for tests.
- **Storage:** SQLite DB + `uploads/` folder under `~/.linkedin-ai-engine/`.
- **Backend base URL (local):** `http://localhost:8000`.

## Conventions

- Keep modules small and single-purpose (one clear responsibility, well-defined interface).
- Backend: services are pure/business logic; FastAPI routers are thin. Validate all LLM output with
  Pydantic; retry-with-repair on malformed JSON (bounded retries).
- Extension: isolate ALL LinkedIn DOM selectors in one module with resilient fallbacks. Warn on empty
  extraction. Never hard-code selectors elsewhere.
- Tests: prefer TDD. Use `FakeLLMProvider` for deterministic AI tests — never hit a real model in unit
  tests. DOM extraction tested against saved HTML fixtures.

## Definition of done (per task)

- Code matches the plan task and respects all constraints above.
- Tests written and passing (`pytest` for backend, `vitest` for extension).
- No linter errors in edited files.
- No secrets committed; no PII logged.

## Commands

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
pytest

# Extension
cd extension
npm install
npm run build      # outputs dist/ to load as an unpacked extension
npm test           # vitest
```

## When in doubt

Re-read the spec and plan. If a request conflicts with the constraints above, flag it rather than
silently drifting. Update the spec/plan first, then code.
