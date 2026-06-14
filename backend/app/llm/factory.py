"""Select an :class:`LLMProvider` implementation from configuration."""

from __future__ import annotations

from app.config import get_settings
from app.llm.base import LLMProvider


def get_provider(name: str | None = None) -> LLMProvider:
    """Return the provider named (or the one configured in settings).

    Local development defaults to Ollama; ``fake`` is used by tests; ``bedrock``
    is for the hosted/commercial deployment.
    """
    settings = get_settings()
    name = (name or settings.llm_provider).lower()

    if name == "fake":
        from app.llm.fake import FakeLLMProvider

        return FakeLLMProvider()
    if name == "ollama":
        from app.llm.ollama_provider import OllamaProvider

        return OllamaProvider(model=settings.llm_model, host=settings.ollama_host)
    if name == "bedrock":
        from app.llm.bedrock_provider import BedrockProvider

        return BedrockProvider(
            model_id=settings.bedrock_model_id,
            region=settings.bedrock_region,
            max_tokens=settings.bedrock_max_tokens,
            temperature=settings.bedrock_temperature,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
            aws_session_token=settings.aws_session_token,
            aws_profile=settings.aws_profile,
        )
    raise ValueError(f"Unknown LLM provider: {name!r}")
