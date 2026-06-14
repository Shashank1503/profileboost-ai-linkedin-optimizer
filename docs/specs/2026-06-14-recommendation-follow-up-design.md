# Recommendation Follow-up (Refine) — Design Spec

**Date:** 2026-06-14
**Status:** Approved (design)
**Owner:** Shashank
**Parent spec:** `docs/specs/2026-06-13-linkedin-ai-engine-design.md`

---

## 1. Summary

A **Phase 1 addition** to the recommendation engine: after the engine produces a section-by-section
report, the user can hold a **per-recommendation follow-up conversation** to refine any single
suggestion. They type free-text instructions — "add a line about my AWS work", "rewrite with the
keyword *platform engineering*", "make it shorter" — and the AI returns a revised, copy-pasteable
suggestion that **remembers earlier turns** in that card's thread.

This closes the gap where a generated suggestion is "almost right" but the user has no way to talk back
to it short of regenerating the whole report.

## 2. Goals & Non-Goals

### Goals
- Let the user iteratively refine **one recommendation at a time** via a threaded conversation.
- Keep revisions **grounded**: the model sees the candidate's profile + resume as read-only evidence
  and must not invent facts (same guardrails as generation).
- **Persist** the thread and the latest revision locally; the refined suggestion becomes what the user
  copies, and survives reopening the side panel.
- Allow **revert** to the originally generated suggestion.
- Reuse existing patterns (intake conversational flow, `complete_json` repair retries, JSON-blob
  report storage) so the change is small and low-risk.

### Non-Goals
- No report-level / cross-section conversation (e.g. "add a new recommendation"). Per-card only.
- No change to `section`, `action`, `priority`, or `discoverability_impact` via refine — refine only
  rewrites the `suggestion` text (and its `rationale`).
- No new Phase 2/3 scope. No auto-editing of LinkedIn (user still copies manually).

## 3. Key Decisions (from brainstorming, 2026-06-14)

| Decision | Choice | Rationale |
|---|---|---|
| Interaction model | Threaded refine per card (remembers prior turns) | Matches iterative intent ("add metrics" → "now shorter"). |
| Persistence | Persist & replace: latest revision becomes the card's current suggestion; thread saved | Refined text is what the user wants to copy; should survive reopen. |
| Scope | Per-card only | Tight scope; exactly the described use case. |
| Storage | Approach A — additive (JSON-blob report + rec ids + a refine-message table) | Lowest risk; reuses the working generate/latest path; no DB migration. |
| Grounding | Refine prompt includes profile + resume as read-only evidence | Keeps revisions truthful; same guardrails as generation. |

## 4. Architecture (Approach A — additive)

The report stays a single JSON-blob row (`RecommendationRow`). Each `Recommendation` gets a stable,
server-assigned `id` so a thread can anchor to it. A new table holds the per-recommendation
conversation. Refining updates the matching recommendation **in place** inside the latest report blob,
so `GET /recommendations` always reflects the newest revision.

```
report (RecommendationRow, JSON blob)
  └─ recommendations[]  ── each: { id, section, action, issue,
                                   suggestion (current), original_suggestion,
                                   rationale, priority, discoverability_impact }
RefineMessageRow (new table)
  └─ rows keyed by recommendation_id: (role="user" instruction | "assistant" revision)
```

## 5. Data Model

### `Recommendation` (extended — `app/schemas.py`)
- `id: str = ""` — server-assigned `uuid4().hex` at generation time. The LLM never supplies it.
- `original_suggestion: str = ""` — captured at generation (`= suggestion`); enables revert.
- (unchanged) `section`, `action`, `issue`, `suggestion`, `rationale`, `priority`,
  `discoverability_impact`.

`suggestion` now means **the current (possibly refined) text**; `original_suggestion` preserves the
first generated text.

### `RefineMessageRow` (new SQLModel table — `app/models.py`)
- `id: int` (PK)
- `recommendation_id: str` (indexed) — the `Recommendation.id` this turn belongs to
- `role: str` — `"user"` (instruction) | `"assistant"` (revised suggestion)
- `content: str` — the instruction text, or the revised suggestion text
- `created_at: datetime`

### New Pydantic schemas (`app/schemas.py`)
- `RefineRequest { instruction: str }` — request body.
- `RefinedSuggestion { suggestion: str, rationale: str = "" }` — validated LLM output.
- `RefineMessage { role: Literal["user","assistant"], content: str }` — a thread turn.
- `RefineResponse { recommendation: Recommendation, thread: list[RefineMessage] }` — refine result.
- `RefineThread { recommendation: Recommendation, thread: list[RefineMessage] }` — GET response.

**No DB migration:** the new `Recommendation` fields live inside the existing JSON column;
`RefineMessageRow` is created by `init_db()` / `SQLModel.metadata.create_all`. `repository.clear_all()`
is extended to delete `RefineMessageRow` so "delete all my data" stays complete.

## 6. Backend Service & Prompt

New focused module `app/recommendations/refine.py` (generation stays in `service.py`):

- `refine(rec_id: str, instruction: str, llm: LLMProvider) -> RefineResponse`:
  1. Load the latest report; find the recommendation by `id`. Unknown id → `ValueError`.
  2. Load `repository.load_linkedin()` + `repository.load_resume()` for grounding; load the existing
     thread for `rec_id`.
  3. `prompt = build_refine_prompt(rec, linkedin, resume, thread, instruction)`.
  4. `refined = llm.complete_json(prompt, schema=RefinedSuggestion, system=REFINE_SYSTEM,
     task="refine_recommendation")` — uses the shared repair-retry path.
  5. Append a `user` row (instruction) and an `assistant` row (`refined.suggestion`).
  6. Update the rec in place in the latest report blob: `suggestion = refined.suggestion`;
     `rationale = refined.rationale or rec.rationale`; set `original_suggestion` if it was empty.
     Persist on the **same** `RecommendationRow` so `latest()` reflects it.
  7. Return `RefineResponse(recommendation=updated, thread=full_thread)`.
- `load_thread(rec_id) -> RefineThread` — the rec + its messages (for GET on panel reopen).
- `revert(rec_id) -> Recommendation` — set `suggestion = original_suggestion` in the blob, persist;
  keep the thread so history stays visible.

`service.generate()` change: after validation, stamp each rec with `id = uuid4().hex` and
`original_suggestion = suggestion` before persisting, then call `refine.prune_orphan_threads(report)`
to delete any `refine_message` rows whose `recommendation_id` is not in the new report (the prior
report's threads are now dead weight / stale PII).

Prompt additions (`app/recommendations/prompts.py`):
- `REFINE_SYSTEM` — same guardrails as `SYSTEM` (improve the LinkedIn profile only, never edit the
  resume, do not invent facts, optimize recruiter discoverability) plus: "You are refining ONE existing
  recommendation's suggested text per the user's instruction. Return JSON
  `{\"suggestion\": ..., \"rationale\": ...}` containing the FULL revised, copy-pasteable suggestion
  (not a diff). Honor the instruction (e.g. add keywords, make it shorter) while staying truthful to
  the profile/resume."
- `build_refine_prompt(rec, linkedin, resume, thread, instruction) -> str` — includes the section /
  action / issue, the current suggestion, the profile + resume (same delimited framing as
  `build_prompt`), the conversation so far, and the new instruction; ends with "Return ONLY the JSON
  object."

## 7. API Surface (added to the recommendations router)

| Method | Path | Purpose |
|---|---|---|
| POST | `/recommendations/{rec_id}/refine` | Body `RefineRequest`; returns `RefineResponse` with the revised rec + full thread. |
| GET | `/recommendations/{rec_id}/thread` | Returns `RefineThread` (rec + messages) to rehydrate the UI. |
| POST | `/recommendations/{rec_id}/revert` | Restore the original suggestion; returns the updated `Recommendation`. |

Errors: empty/whitespace `instruction` → **422** (rejected by a `RefineRequest` field validator before
any model call); unknown `rec_id` → **404**; `LLMError` → **502** with a generic message (no
schema/model internals leaked), mirroring `/recommendations/generate`.

## 8. Extension UI

- `lib/types.ts`: add `id` + `original_suggestion` to `Recommendation`; add `RefineRequest`,
  `RefineMessage`, `RefineResponse`, `RefineThread`.
- `lib/api.ts`: `refineRecommendation(recId, instruction)`, `getRefineThread(recId)`,
  `revertRecommendation(recId)`.
- `Report.tsx`: each `RecCard` gets a collapsible **Refine** section. The thread UI lives in a small
  new `components/RefineThread.tsx` (reusing the intake chat-bubble styles). It:
  - lazy-loads the thread on expand via `getRefineThread`,
  - renders the conversation (user instructions + assistant revisions),
  - offers a text input + Send with a "Refining…" busy state,
  - updates the card's displayed suggestion to the latest revision so the Copy button yields the
    refined text,
  - shows a "Revert to original" link whenever the current suggestion differs from
    `original_suggestion`.

## 9. Error Handling & Resilience

- Empty/whitespace instruction → rejected server-side with **422** (a `RefineRequest` validator strips
  and rejects it) so we never burn an LLM call on an empty ask.
- Malformed refine JSON → bounded repair retries via `complete_json`, then a friendly 502.
- Unknown recommendation id (e.g. report regenerated since the panel loaded) → 404; the UI surfaces an
  actionable "regenerate the report and try again" message.
- Regenerating the report prunes orphaned `refine_message` rows so stale follow-up history never
  lingers in the local DB.
- Optimistic UI: `RefineThread` shows the user's instruction immediately, then rolls it back (and
  restores the typed text for retry) if the refine call fails.
- Backend/Ollama down → existing `BackendError` handling in the extension applies.
- Revert never calls the model; it cannot fail on LLM output.

## 10. Testing Strategy

- **Backend (`pytest`, `FakeLLMProvider`)** — new `backend/tests/test_recommendations_refine.py`:
  refine returns a revised suggestion and `service.latest()` reflects it; the thread persists and a
  second refine's prompt includes the prior turn; unknown id raises `ValueError`; bad LLM JSON raises
  `LLMError`; `revert` restores `original_suggestion`. Extend `test_recommendations.py` to assert each
  generated rec has a non-empty `id` and `original_suggestion == suggestion`. Extend a data-deletion
  test so `clear_all()` removes `RefineMessageRow`. Also: `RefineRequest` rejects an empty instruction
  (+ a `POST /refine` 422 test), and `generate()` prunes orphaned threads from a prior report.
- **Extension (`vitest` + `@testing-library/react`)** — api-client tests for the three new calls; a
  `RefineThread` component test covering the happy path (revised suggestion rendered, parent notified)
  and the failure rollback (optimistic bubble removed, instruction restored, error shown).

## 11. Scope & Phasing

This is part of **Phase 1**. It reuses the LLM abstraction, the JSON-blob report storage, and the
intake conversational pattern, so it adds no new infrastructure. Phase 2/3 remain out of scope.
