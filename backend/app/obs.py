"""Lightweight, local-first observability.

Every notable thing the engine does (LLM calls, pipeline steps, requests) is
recorded as a structured JSON event. Events are appended to a daily JSONL file
under the app data dir and kept in an in-memory ring buffer so the
``/debug/events`` endpoint can return them instantly.

Logging must never break a request, so all writes are best-effort.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings

_LOCK = threading.Lock()
_BUFFER: deque[dict] = deque(maxlen=1000)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _rotate_if_oversized(path: Path, max_bytes: int) -> None:
    """Roll ``path`` to a single ``.1`` file once it exceeds ``max_bytes``."""
    if max_bytes <= 0:
        return
    try:
        if path.exists() and path.stat().st_size >= max_bytes:
            os.replace(path, path.parent / f"{path.stem}.1.jsonl")
    except OSError:
        pass


def _prune_old_logs(logs_dir: Path, retention_days: int) -> None:
    """Delete daily log files older than the retention window."""
    if retention_days <= 0:
        return
    cutoff = time.time() - retention_days * 86_400
    try:
        for f in logs_dir.glob("events-*.jsonl"):
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
            except OSError:
                pass
    except OSError:
        pass


def log_event(event_type: str, **fields: Any) -> dict:
    """Record one event. Returns the event dict (handy for tests)."""
    event = {"ts": _now(), "type": event_type, **fields}
    try:
        with _LOCK:
            _BUFFER.append(event)
            settings = get_settings()
            settings.ensure_dirs()
            day = datetime.now(timezone.utc).strftime("%Y%m%d")
            path = settings.logs_dir / f"events-{day}.jsonl"
            # Prune stale logs when a new day's file is first created (cheap, runs
            # ~once/day) and rotate the current file before it grows unbounded.
            new_day = not path.exists()
            _rotate_if_oversized(path, settings.log_max_bytes)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(event, default=str) + "\n")
            if new_day:
                _prune_old_logs(settings.logs_dir, settings.log_retention_days)
    except Exception:
        # Observability is never allowed to crash the caller.
        pass
    return event


def recent_events(limit: int = 50, event_type: str | None = None) -> list[dict]:
    with _LOCK:
        items = list(_BUFFER)
    if event_type:
        items = [e for e in items if e.get("type") == event_type]
    return items[-limit:]


def reset() -> None:
    """Clear the in-memory buffer (used by tests)."""
    with _LOCK:
        _BUFFER.clear()
