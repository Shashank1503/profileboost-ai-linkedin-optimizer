"""Local Llama provider via Ollama (default in development)."""

from __future__ import annotations

from app.llm.base import LLMError, LLMProvider, Message


class OllamaProvider(LLMProvider):
    def __init__(self, model: str, host: str) -> None:
        self.model = model
        self.host = host
        self._client = None

    @property
    def client(self):
        # Imported lazily so the package isn't required for fake-provider tests.
        if self._client is None:
            try:
                import ollama
            except ImportError as exc:  # pragma: no cover - import guard
                raise LLMError(
                    "The 'ollama' package is required for the Ollama provider."
                ) from exc
            self._client = ollama.Client(host=self.host)
        return self._client

    def _chat_raw(self, messages: list[Message]) -> str:
        try:
            resp = self.client.chat(
                model=self.model,
                messages=[m.model_dump() for m in messages],
            )
        except Exception as exc:  # pragma: no cover - network/runtime guard
            raise LLMError(f"Ollama chat failed: {exc}") from exc
        return resp["message"]["content"]

    def generate_json(self, prompt: str, system: str | None = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        try:
            resp = self.client.chat(
                model=self.model,
                messages=messages,
                format="json",
            )
        except Exception as exc:  # pragma: no cover - network/runtime guard
            raise LLMError(f"Ollama generate_json failed: {exc}") from exc
        return resp["message"]["content"]
