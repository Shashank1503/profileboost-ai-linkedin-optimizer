import pytest
from fastapi.testclient import TestClient

from app.config import get_settings


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def _make_pdf_bytes():
    import io

    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    text_obj = c.beginText(72, 720)
    for line in ["Jane Doe", "Backend Engineer", "Python, FastAPI"]:
        text_obj.textLine(line)
    c.drawText(text_obj)
    c.showPage()
    c.save()
    buf.seek(0)
    return buf


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["llm_provider"] == "fake"
    assert "llm_model" in body


def test_effective_llm_model_per_provider():
    from app.config import Settings

    ollama = Settings(llm_provider="ollama", llm_model="llama3.2:3b")
    assert ollama.effective_llm_model == "llama3.2:3b"

    bedrock = Settings(
        llm_provider="bedrock",
        llm_model="llama3.2:3b",
        bedrock_model_id="us.anthropic.claude-3-5-sonnet-v1:0",
    )
    assert bedrock.effective_llm_model == "us.anthropic.claude-3-5-sonnet-v1:0"


def test_full_flow(client):
    # 1. Import LinkedIn profile
    resp = client.post(
        "/profile/import",
        json={
            "headline": "Backend Engineer",
            "about": "I build APIs.",
            "skills": ["Python", "FastAPI"],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["profile"]["headline"] == "Backend Engineer"

    # 2. Upload a resume (PDF)
    resp = client.post(
        "/ingest/resume",
        files={"file": ("resume.pdf", _make_pdf_bytes(), "application/pdf")},
    )
    assert resp.status_code == 200

    # 3. Get unified profile + gaps
    resp = client.get("/profile")
    assert resp.status_code == 200
    assert "gaps" in resp.json()

    # 4. Intake
    resp = client.post("/intake/start")
    assert resp.status_code == 200
    start = resp.json()
    if not start["done"]:
        resp = client.post(
            "/intake/answer",
            json={"session_id": start["session_id"], "answer": "Staff Engineer"},
        )
        assert resp.status_code == 200

    # 5. Generate + fetch recommendations
    resp = client.post("/recommendations/generate")
    assert resp.status_code == 200
    assert "recommendations" in resp.json()

    resp = client.get("/recommendations")
    assert resp.status_code == 200

    # 6. Delete all data
    resp = client.delete("/data")
    assert resp.status_code == 200
    assert resp.json()["status"] == "deleted"


def test_unsupported_resume_type(client):
    import io

    resp = client.post(
        "/ingest/resume",
        files={"file": ("notes.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert resp.status_code == 415


def test_unsupported_resume_is_not_written_to_disk(client):
    # A rejected (unsupported) upload must be validated BEFORE it is persisted,
    # so it never leaves an orphan file in the uploads directory.
    import io

    resp = client.post(
        "/ingest/resume",
        files={"file": ("notes.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert resp.status_code == 415
    uploads = list(get_settings().uploads_dir.iterdir())
    assert uploads == []


def test_rejects_untrusted_host_header(client):
    # DNS-rebinding defense: a request whose Host isn't in the allowlist is
    # refused before reaching any handler (protects this unauthenticated,
    # PII-holding local API).
    resp = client.get("/health", headers={"host": "evil.com"})
    assert resp.status_code == 400


def test_allows_trusted_localhost_host_header(client):
    resp = client.get("/health", headers={"host": "localhost:8000"})
    assert resp.status_code == 200


def test_state_changing_request_from_foreign_origin_is_forbidden(client):
    # CSRF defense: a state-changing request carrying a non-extension Origin is
    # rejected even though the browser would still send the request.
    resp = client.post(
        "/profile/import",
        json={"headline": "x"},
        headers={"Origin": "https://evil.example"},
    )
    assert resp.status_code == 403


def test_state_changing_request_from_extension_origin_allowed(client):
    origin = "chrome-extension://" + "a" * 32
    resp = client.post(
        "/profile/import", json={"headline": "x"}, headers={"Origin": origin}
    )
    assert resp.status_code == 200


def test_health_endpoint_does_not_leak_bedrock_account_id(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "bedrock")
    monkeypatch.setenv(
        "BEDROCK_MODEL_ID",
        "arn:aws:bedrock:us-east-1:123456789012:inference-profile/"
        "us.meta.llama3-1-70b-instruct-v1:0",
    )
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        body = c.get("/health").json()
        assert "123456789012" not in body["llm_model"]
    get_settings.cache_clear()


def test_cors_preflight_allows_delete_for_extension(client):
    origin = "chrome-extension://" + "a" * 32
    resp = client.options(
        "/data",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "DELETE",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
    assert "DELETE" in resp.headers.get("access-control-allow-methods", "")


def test_oversized_resume_rejected(client, monkeypatch):
    import io

    from app.routers import profile

    monkeypatch.setattr(profile, "MAX_UPLOAD_BYTES", 16)
    resp = client.post(
        "/ingest/resume",
        files={"file": ("big.pdf", io.BytesIO(b"x" * 64), "application/pdf")},
    )
    assert resp.status_code == 413


def test_cors_allows_valid_extension_origin(client):
    origin = "chrome-extension://" + "a" * 32
    resp = client.get("/health", headers={"Origin": origin})
    assert resp.headers.get("access-control-allow-origin") == origin


def test_cors_blocks_arbitrary_chrome_extension(client):
    resp = client.get("/health", headers={"Origin": "chrome-extension://evil"})
    assert "access-control-allow-origin" not in resp.headers


def test_cors_blocks_localhost_by_default(client):
    resp = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert "access-control-allow-origin" not in resp.headers


def test_cors_localhost_can_be_opted_in(monkeypatch):
    monkeypatch.setenv("ALLOW_LOCALHOST_CORS", "true")
    from app.config import get_settings
    from app.main import create_app

    get_settings.cache_clear()
    with TestClient(create_app()) as c:
        resp = c.get("/health", headers={"Origin": "http://localhost:5173"})
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_refine_endpoints(client, monkeypatch):
    from app.llm.fake import FakeLLMProvider
    from app.routers import recommendations as rec_router

    fake = FakeLLMProvider()
    fake.seed_json(
        {
            "recommendations": [
                {
                    "section": "about",
                    "issue": "thin",
                    "suggestion": "Original about.",
                    "priority": "high",
                    "discoverability_impact": "high",
                }
            ]
        },
        when_prompt_contains="Improve the candidate",
    )
    fake.seed_json(
        {"suggestion": "Refined with keyword.", "rationale": "adds keyword"},
        when_prompt_contains="refining the recommendation",
    )
    monkeypatch.setattr(rec_router, "get_provider", lambda: fake)

    client.post("/profile/import", json={"headline": "Engineer"})
    gen = client.post("/recommendations/generate")
    assert gen.status_code == 200
    rec_id = gen.json()["recommendations"][0]["id"]
    assert rec_id

    refine_resp = client.post(
        f"/recommendations/{rec_id}/refine", json={"instruction": "make it punchier"}
    )
    assert refine_resp.status_code == 200
    body = refine_resp.json()
    assert body["recommendation"]["id"] == rec_id
    assert body["recommendation"]["suggestion"] == "Refined with keyword."
    assert len(body["thread"]) == 2

    thread = client.get(f"/recommendations/{rec_id}/thread")
    assert thread.status_code == 200
    assert len(thread.json()["thread"]) == 2

    # GET /recommendations now reflects the persisted revision.
    latest = client.get("/recommendations")
    assert latest.json()["recommendations"][0]["suggestion"] == "Refined with keyword."

    revert = client.post(f"/recommendations/{rec_id}/revert")
    assert revert.status_code == 200
    assert revert.json()["suggestion"] == "Original about."

    # Unknown id → 404 on all three.
    assert client.post("/recommendations/nope/refine", json={"instruction": "x"}).status_code == 404
    assert client.get("/recommendations/nope/thread").status_code == 404
    assert client.post("/recommendations/nope/revert").status_code == 404


def test_refine_rejects_empty_instruction(client):
    # Body validation runs before the handler, so an empty/whitespace instruction
    # is a 422 regardless of whether the recommendation id exists.
    resp = client.post(
        "/recommendations/whatever/refine", json={"instruction": "   "}
    )
    assert resp.status_code == 422
