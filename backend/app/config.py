"""Application settings.

All configuration is read from the environment (or a local ``.env`` file).
The most important knob is ``LLM_PROVIDER`` which selects the backing model
implementation without touching any service code.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_app_data_dir() -> Path:
    """Where local user data (SQLite DB + uploaded files) lives.

    Honors ``APP_DATA_DIR`` so tests can point at a temp directory.
    """
    override = os.environ.get("APP_DATA_DIR")
    if override:
        return Path(override)
    return Path.home() / ".linkedin-ai-engine"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM
    llm_provider: str = "ollama"  # one of: ollama | bedrock | fake
    llm_model: str = "llama3.1"
    ollama_host: str = "http://localhost:11434"

    # AWS Bedrock (only used when llm_provider == "bedrock"). bedrock_model_id
    # may be an on-demand model id, an inference profile id, or an inference
    # profile ARN. Put the real value in .env (gitignored) — never in code.
    bedrock_region: str = "us-east-1"
    bedrock_model_id: str = "meta.llama3-1-70b-instruct-v1:0"
    # Output token cap. Structuring a full resume/profile into JSON (with
    # verbatim descriptions) can be large, so default generously; raise it via
    # BEDROCK_MAX_TOKENS if you still see truncated/"Unterminated string" JSON.
    bedrock_max_tokens: int = 4096
    bedrock_temperature: float = 0.2

    # AWS credentials. Leave blank to use the standard AWS credential chain
    # (env vars, shared ~/.aws config/credentials, SSO, or an IAM role). Set
    # these in .env only if you prefer keeping all secrets in one place. The
    # values are read from the environment / .env and are never committed.
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_session_token: str = ""
    aws_profile: str = ""

    # Storage
    app_data_dir: Path = _default_app_data_dir()

    # Observability: when true, the event log includes full LLM prompts and raw
    # responses. Those contain profile/resume PII, so this is OFF by default
    # (metadata-only) to keep the local logs and the /debug endpoints PII-free.
    # Opt in via LOG_LLM_BODIES=true when you need to debug model output.
    log_llm_bodies: bool = False

    # The /debug/* endpoints surface the raw event buffer (paths, timings, and,
    # when LOG_LLM_BODIES is on, prompt/response PII). They are a developer tool
    # and are NOT needed by the extension, so they are OFF by default and return
    # 404 unless you explicitly enable them. Enable via DEBUG_ENDPOINTS_ENABLED=true.
    debug_endpoints_enabled: bool = False

    # CORS. The extension calls the backend from its own chrome-extension://<id>
    # origin, which is the only origin we allow by default. Arbitrary localhost
    # origins are NOT allowed by default (any other local app/page could
    # otherwise reach this unauthenticated API). Set ALLOW_LOCALHOST_CORS=true
    # only if you front the API from a local web dev server.
    allow_localhost_cors: bool = False

    # Host header allowlist (comma-separated). Defends against DNS rebinding: a
    # malicious site that rebinds its domain to 127.0.0.1 would otherwise become
    # same-origin with this PII-holding local API and bypass CORS entirely. Any
    # request whose Host isn't listed here is refused. Override via ALLOWED_HOSTS.
    allowed_hosts: str = "localhost,127.0.0.1"

    # Event-log retention. The daily JSONL log is rotated once it exceeds
    # LOG_MAX_BYTES (to a single .1 file) and files older than LOG_RETENTION_DAYS
    # are pruned, so a long-running engine can't fill the disk.
    log_max_bytes: int = 5_000_000
    log_retention_days: int = 14

    @property
    def effective_llm_model(self) -> str:
        """The model actually in use for the active provider.

        ``llm_model`` is the Ollama model; Bedrock uses ``bedrock_model_id``, so
        /health and logs report the right thing per provider.
        """
        if self.llm_provider.lower() == "bedrock":
            return self.bedrock_model_id
        return self.llm_model

    @property
    def safe_llm_model(self) -> str:
        """``effective_llm_model`` with any AWS ARN reduced to its resource id.

        A Bedrock inference-profile ARN embeds the 12-digit AWS account id
        (``arn:aws:bedrock:<region>:<account>:inference-profile/<id>``). The
        unauthenticated /health endpoint reports this value, so we strip the ARN
        down to the bare resource id to avoid leaking the account id.
        """
        model = self.effective_llm_model
        if model.startswith("arn:"):
            return model.rsplit("/", 1)[-1]
        return model

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def db_path(self) -> Path:
        return self.app_data_dir / "engine.db"

    @property
    def uploads_dir(self) -> Path:
        return self.app_data_dir / "uploads"

    @property
    def logs_dir(self) -> Path:
        return self.app_data_dir / "logs"

    def ensure_dirs(self) -> None:
        self.app_data_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
