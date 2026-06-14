import contextlib
import json
import os

from fastapi.testclient import TestClient

from app import obs
from app.config import get_settings
from app.llm.fake import FakeLLMProvider
from app.schemas import RecommendationReport


def test_event_log_rotates_when_oversized(monkeypatch):
    # The daily JSONL log must be bounded: once it exceeds LOG_MAX_BYTES it is
    # rotated to a .1 file so a long-running engine can't fill the disk.
    monkeypatch.setenv("LOG_MAX_BYTES", "200")
    get_settings.cache_clear()
    for i in range(50):
        obs.log_event("pipeline", step="x" * 40, i=i)
    rotated = list(get_settings().logs_dir.glob("events-*.1.jsonl"))
    assert rotated, "expected a rotated (.1) log file"
    get_settings.cache_clear()


def test_old_event_logs_are_pruned(monkeypatch):
    # Daily log files older than the retention window are deleted when a new
    # day's file is first created.
    logs_dir = get_settings().logs_dir
    logs_dir.mkdir(parents=True, exist_ok=True)
    ancient = logs_dir / "events-20000101.jsonl"
    ancient.write_text("{}\n")
    os.utime(ancient, (0, 0))

    monkeypatch.setenv("LOG_RETENTION_DAYS", "14")
    get_settings.cache_clear()
    obs.log_event("pipeline", step="fresh")
    assert not ancient.exists()
    get_settings.cache_clear()


def test_log_event_buffers_and_writes_file():
    obs.log_event("pipeline", step="unit_test", value=1)
    events = obs.recent_events(event_type="pipeline")
    assert events[-1]["step"] == "unit_test"

    day_files = list(get_settings().logs_dir.glob("events-*.jsonl"))
    assert day_files, "expected a JSONL log file to be written"
    last_line = day_files[0].read_text().strip().splitlines()[-1]
    assert json.loads(last_line)["type"] == "pipeline"


def test_recent_events_filter_and_limit():
    for i in range(5):
        obs.log_event("a", n=i)
    obs.log_event("b", n=99)
    assert len(obs.recent_events(limit=2, event_type="a")) == 2
    assert obs.recent_events(event_type="b")[-1]["n"] == 99


def test_complete_json_emits_llm_call_event():
    llm = FakeLLMProvider()
    llm.seed_json({"recommendations": []})
    llm.complete_json("hi", schema=RecommendationReport, task="generate_recommendations")

    calls = obs.recent_events(event_type="llm_call")
    assert calls[-1]["task"] == "generate_recommendations"
    assert calls[-1]["parse_ok"] is True
    assert calls[-1]["kind"] == "complete_json"


def test_llm_bodies_excluded_by_default():
    """PII (prompt/response bodies) must NOT be logged unless explicitly enabled."""
    assert get_settings().log_llm_bodies is False
    llm = FakeLLMProvider()
    llm.seed_json({"recommendations": []})
    llm.complete_json("secret resume text", schema=RecommendationReport)

    last = obs.recent_events(event_type="llm_call")[-1]
    assert "prompt" not in last and "response" not in last
    # Metadata (sizes) is still recorded so the logs stay useful.
    assert last["prompt_chars"] > 0


def test_llm_bodies_included_when_opted_in(monkeypatch):
    monkeypatch.setenv("LOG_LLM_BODIES", "true")
    get_settings.cache_clear()
    llm = FakeLLMProvider()
    llm.seed_json({"recommendations": []})
    llm.complete_json("hi", schema=RecommendationReport)

    last = obs.recent_events(event_type="llm_call")[-1]
    assert "prompt" in last and "response" in last


def test_failed_json_logs_parse_failure():
    class Bad(FakeLLMProvider):
        def generate_json(self, prompt, system=None):
            return "not json"

    with contextlib.suppress(Exception):
        Bad().complete_json("x", schema=RecommendationReport)
    last = obs.recent_events(event_type="llm_call")[-1]
    assert last["parse_ok"] is False
    assert last["retries"] >= 1


def test_chat_emits_event():
    llm = FakeLLMProvider()
    from app.llm.base import Message

    llm.chat([Message(role="user", content="hi")], task="intake_question")
    last = obs.recent_events(event_type="llm_call")[-1]
    assert last["kind"] == "chat"
    assert last["task"] == "intake_question"


def test_debug_endpoints_hidden_by_default():
    """The unauthenticated /debug routes must be off unless explicitly enabled."""
    assert get_settings().debug_endpoints_enabled is False
    from app.main import app

    with TestClient(app) as client:
        assert client.get("/debug/events").status_code == 404
        assert client.get("/debug/events/summary").status_code == 404


def test_debug_events_endpoint(monkeypatch):
    monkeypatch.setenv("DEBUG_ENDPOINTS_ENABLED", "true")
    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as client:
        client.post(
            "/profile/import",
            json={"headline": "Eng", "about": "x", "skills": ["Python"]},
        )
        resp = client.get("/debug/events?type=request")
        assert resp.status_code == 200
        body = resp.json()
        assert body["count"] >= 1
        assert any(e["path"] == "/profile/import" for e in body["events"])

        summary = client.get("/debug/events/summary")
        assert summary.status_code == 200
