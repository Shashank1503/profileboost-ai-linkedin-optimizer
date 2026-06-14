"""Shared test configuration.

We force a fake LLM provider and an isolated temp data directory *before*
any application module reads settings, so unit tests never touch a real model
or the user's real ``~/.linkedin-ai-engine`` directory.
"""

from __future__ import annotations

import os
import tempfile

import pytest

# Must be set before app.config.get_settings() is first called.
_TMP = tempfile.mkdtemp(prefix="lae-test-")
os.environ["APP_DATA_DIR"] = _TMP
os.environ["LLM_PROVIDER"] = "fake"
os.environ["LLM_MODEL"] = "fake-model"
# Starlette's TestClient uses Host "testserver"; allow it (alongside the real
# localhost defaults) so TrustedHostMiddleware doesn't 400 every test request.
os.environ["ALLOWED_HOSTS"] = "localhost,127.0.0.1,testserver"


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Give each test its own data dir + freshly initialized database."""
    data_dir = tmp_path / "data"
    monkeypatch.setenv("APP_DATA_DIR", str(data_dir))

    from app.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    settings.ensure_dirs()

    import app.db as db

    db.reset_engine()
    db.init_db()

    import app.obs as obs

    obs.reset()
    yield
    get_settings.cache_clear()


@pytest.fixture
def fake_llm():
    from app.llm.fake import FakeLLMProvider

    return FakeLLMProvider()
