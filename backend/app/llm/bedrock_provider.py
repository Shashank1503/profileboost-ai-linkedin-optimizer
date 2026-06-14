"""AWS Bedrock provider — for hosted/commercial deployments and anyone who'd
rather run a managed model than a local one.

``boto3`` is imported lazily and is an optional dependency (``pip install
'.[bedrock]'``), so the local MVP install stays lightweight. All model access
goes through this class, so switching to Bedrock is a config-only change.

Secrets (model id/ARN, AWS keys) come from settings/``.env`` and are never
hardcoded here, so the repo is safe to open-source.
"""

from __future__ import annotations

import contextlib
import json

from app.llm.base import LLMError, LLMProvider, Message


class BedrockProvider(LLMProvider):
    def __init__(
        self,
        model_id: str,
        region: str,
        *,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        aws_access_key_id: str = "",
        aws_secret_access_key: str = "",
        aws_session_token: str = "",
        aws_profile: str = "",
        client=None,
    ) -> None:
        self.model_id = model_id
        # Alias so the base class's call logging (which reads `.model`) records
        # the Bedrock model id like the other providers do.
        self.model = model_id
        self.region = region
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._aws_access_key_id = aws_access_key_id
        self._aws_secret_access_key = aws_secret_access_key
        self._aws_session_token = aws_session_token
        self._aws_profile = aws_profile
        # `client` may be injected (e.g. in tests) to avoid touching AWS.
        self._client = client

    @property
    def client(self):
        if self._client is None:
            try:
                import boto3
            except ImportError as exc:  # pragma: no cover - import guard
                raise LLMError(
                    "boto3 is required for the Bedrock provider. "
                    "Install it with: pip install 'profileboost-ai[bedrock]' "
                    "(or: pip install boto3)"
                ) from exc

            session_kwargs = {}
            if self._aws_profile:
                session_kwargs["profile_name"] = self._aws_profile
            session = boto3.Session(**session_kwargs)

            client_kwargs = {"region_name": self.region}
            # Only pass explicit keys when provided, so the standard AWS
            # credential chain (env/SSO/role) still works when they're blank.
            if self._aws_access_key_id and self._aws_secret_access_key:
                client_kwargs["aws_access_key_id"] = self._aws_access_key_id
                client_kwargs["aws_secret_access_key"] = self._aws_secret_access_key
                if self._aws_session_token:
                    client_kwargs["aws_session_token"] = self._aws_session_token

            self._client = session.client("bedrock-runtime", **client_kwargs)
        return self._client

    def _invoke(self, prompt: str, system: str | None) -> str:
        kwargs: dict = {
            "modelId": self.model_id,
            "messages": [{"role": "user", "content": [{"text": prompt}]}],
            "inferenceConfig": {
                "maxTokens": self.max_tokens,
                "temperature": self.temperature,
            },
        }
        if system:
            kwargs["system"] = [{"text": system}]
        try:
            resp = self.client.converse(**kwargs)
        except Exception as exc:
            raise LLMError(f"Bedrock invoke failed: {exc}") from exc
        try:
            return resp["output"]["message"]["content"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected Bedrock response shape: {exc}") from exc

    def _chat_raw(self, messages: list[Message]) -> str:
        system = next((m.content for m in messages if m.role == "system"), None)
        convo = "\n".join(
            f"{m.role}: {m.content}" for m in messages if m.role != "system"
        )
        return self._invoke(convo, system)

    def generate_json(self, prompt: str, system: str | None = None) -> str:
        json_system = ((system or "") + "\nRespond with ONLY valid JSON.").strip()
        out = self._invoke(prompt, json_system)
        # Best-effort sanity check; the base class repairs malformed JSON.
        with contextlib.suppress(json.JSONDecodeError):
            json.loads(out)
        return out
