"""Local observability endpoints.

These expose the in-memory event buffer so you can see what the engine did
(LLM calls with prompts/responses, timings, pipeline steps) without tailing a
file. Intended for local use only.

Because the buffer can contain PII (prompts/responses when LOG_LLM_BODIES is on)
and the API is unauthenticated, these routes are gated behind
``DEBUG_ENDPOINTS_ENABLED`` and return 404 unless explicitly enabled.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app import obs
from app.config import get_settings


def _require_debug_enabled() -> None:
    """Hide the debug endpoints (404) unless explicitly enabled in config."""
    if not get_settings().debug_endpoints_enabled:
        raise HTTPException(status_code=404, detail="Not Found")


router = APIRouter(tags=["debug"], dependencies=[Depends(_require_debug_enabled)])


@router.get("/debug/events")
def events(
    limit: int = Query(50, ge=1, le=1000),
    type: str | None = Query(None, description="Filter by event type, e.g. llm_call"),
) -> dict:
    items = obs.recent_events(limit=limit, event_type=type)
    return {"count": len(items), "events": items}


@router.get("/debug/events/summary")
def summary() -> dict:
    """A quick at-a-glance health view of recent LLM activity."""
    llm = obs.recent_events(limit=1000, event_type="llm_call")
    total = len(llm)
    failures = sum(1 for e in llm if not e.get("parse_ok", True))
    retried = sum(1 for e in llm if e.get("retries", 0) > 0)
    latencies = sorted(e.get("latency_ms", 0) for e in llm)
    by_task: dict[str, int] = {}
    for e in llm:
        by_task[e.get("task", "?")] = by_task.get(e.get("task", "?"), 0) + 1
    return {
        "llm_calls": total,
        "json_failures": failures,
        "calls_with_retries": retried,
        "latency_ms_p50": latencies[len(latencies) // 2] if latencies else 0,
        "latency_ms_max": latencies[-1] if latencies else 0,
        "by_task": by_task,
    }
