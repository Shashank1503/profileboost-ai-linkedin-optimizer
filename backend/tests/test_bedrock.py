"""Unit tests for the Bedrock provider.

These never touch AWS: a fake client is injected so we test request shaping and
response parsing only. No real credentials, model ids, or ARNs appear here.
"""

import pytest

from app.llm.base import LLMError, Message
from app.llm.bedrock_provider import BedrockProvider


class _FakeBedrockClient:
    def __init__(self, text: str = "{}") -> None:
        self.text = text
        self.last_kwargs: dict | None = None

    def converse(self, **kwargs):
        self.last_kwargs = kwargs
        return {"output": {"message": {"content": [{"text": self.text}]}}}


def _provider(client) -> BedrockProvider:
    return BedrockProvider(model_id="test-model-id", region="us-east-1", client=client)


def test_generate_json_passes_model_system_and_inference_config():
    client = _FakeBedrockClient('{"headline":"x"}')
    out = _provider(client).generate_json("a prompt", system="be helpful")

    assert out == '{"headline":"x"}'
    assert client.last_kwargs["modelId"] == "test-model-id"
    assert "JSON" in client.last_kwargs["system"][0]["text"]
    assert "be helpful" in client.last_kwargs["system"][0]["text"]
    cfg = client.last_kwargs["inferenceConfig"]
    assert cfg["maxTokens"] == 4096
    assert cfg["temperature"] == pytest.approx(0.2)


def test_chat_excludes_system_role_from_conversation():
    client = _FakeBedrockClient("hello back")
    out = _provider(client).chat(
        [
            Message(role="system", content="SYSPROMPT"),
            Message(role="user", content="HELLO"),
        ],
        task="t",
    )
    assert out == "hello back"
    # System goes in the dedicated `system` field, not the conversation turns.
    assert client.last_kwargs["system"][0]["text"] == "SYSPROMPT"
    convo = client.last_kwargs["messages"][0]["content"][0]["text"]
    assert "HELLO" in convo and "SYSPROMPT" not in convo


def test_invoke_errors_are_wrapped_as_llmerror():
    class Boom:
        def converse(self, **_kwargs):
            raise RuntimeError("network down")

    with pytest.raises(LLMError):
        _provider(Boom()).generate_json("x")


def test_unexpected_response_shape_raises_llmerror():
    class Weird:
        def converse(self, **_kwargs):
            return {"unexpected": True}

    with pytest.raises(LLMError):
        _provider(Weird()).generate_json("x")


def test_explicit_credentials_are_optional():
    # Constructing without creds must not raise; the standard AWS chain is used
    # lazily only when .client is first accessed.
    provider = BedrockProvider(model_id="m", region="us-east-1")
    assert provider.model_id == "m"


def test_factory_builds_bedrock_without_boto3(monkeypatch):
    # Selecting bedrock must not import boto3 until an actual call is made.
    monkeypatch.setenv("LLM_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "some-inference-profile-id")

    from app.config import get_settings
    from app.llm.factory import get_provider

    get_settings.cache_clear()
    try:
        provider = get_provider()
        assert isinstance(provider, BedrockProvider)
        assert provider.model_id == "some-inference-profile-id"
    finally:
        get_settings.cache_clear()
