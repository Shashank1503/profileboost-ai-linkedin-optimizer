"""LLM provider interface + shared JSON-with-repair logic + call logging."""

from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app import obs
from app.config import get_settings

T = TypeVar("T", bound=BaseModel)

MAX_REPAIR_ATTEMPTS = 2


class LLMError(RuntimeError):
    """Raised when the model cannot produce usable output."""


class Message(BaseModel):
    role: str  # "system" | "user" | "assistant"
    content: str


class LLMProvider(ABC):
    """Base class for all model providers.

    Subclasses implement raw text generation (``generate_json`` and
    ``_chat_raw``); structured JSON parsing, validation, repair retries, and
    observability live here so every provider behaves identically.
    """

    @abstractmethod
    def _chat_raw(self, messages: list[Message]) -> str:
        """Return the assistant's text reply (provider-specific)."""

    @abstractmethod
    def generate_json(self, prompt: str, system: str | None = None) -> str:
        """Return a raw JSON string for the prompt (provider-specific)."""

    # -- public, instrumented API ----------------------------------------------

    def chat(self, messages: list[Message], task: str = "chat") -> str:
        start = time.perf_counter()
        error = ""
        text = ""
        try:
            text = self._chat_raw(messages)
            return text
        except Exception as exc:  # broad: logged then re-raised
            error = str(exc)
            raise
        finally:
            self._log_llm(
                task=task,
                kind="chat",
                latency_ms=_ms(start),
                prompt="\n".join(f"{m.role}: {m.content}" for m in messages),
                response=text,
                parse_ok=not error,
                retries=0,
                error=error,
            )

    def complete_json(
        self,
        prompt: str,
        schema: type[T],
        system: str | None = None,
        task: str = "complete_json",
    ) -> T:
        """Generate JSON and validate it against ``schema``.

        On malformed/invalid JSON, retry up to ``MAX_REPAIR_ATTEMPTS`` times
        with a repair instruction, then raise :class:`LLMError`.
        """
        start = time.perf_counter()
        last_error: Exception | None = None
        last_raw = ""
        current_prompt = prompt
        for attempt in range(MAX_REPAIR_ATTEMPTS + 1):
            last_raw = self.generate_json(current_prompt, system=system)
            try:
                data = json.loads(_strip_code_fence(last_raw))
                result = schema.model_validate(data)
                self._log_llm(
                    task=task,
                    kind="complete_json",
                    latency_ms=_ms(start),
                    prompt=prompt,
                    response=last_raw,
                    parse_ok=True,
                    retries=attempt,
                    error="",
                )
                return result
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                current_prompt = (
                    f"{prompt}\n\nYour previous response was invalid: {exc}\n"
                    f"Previous response:\n{last_raw[:1000]}\n"
                    "Respond again with ONLY valid JSON matching the schema."
                )
        self._log_llm(
            task=task,
            kind="complete_json",
            latency_ms=_ms(start),
            prompt=prompt,
            response=last_raw,
            parse_ok=False,
            retries=MAX_REPAIR_ATTEMPTS,
            error=str(last_error),
        )
        raise LLMError(f"Could not obtain valid JSON after retries: {last_error}")

    # -- logging ---------------------------------------------------------------

    def _log_llm(
        self,
        *,
        task: str,
        kind: str,
        latency_ms: int,
        prompt: str,
        response: str,
        parse_ok: bool,
        retries: int,
        error: str,
    ) -> None:
        fields: dict = {
            "task": task,
            "kind": kind,
            "provider": type(self).__name__,
            "model": getattr(self, "model", "") or getattr(self, "model_id", "") or "",
            "latency_ms": latency_ms,
            "prompt_chars": len(prompt),
            "response_chars": len(response),
            "parse_ok": parse_ok,
            "retries": retries,
        }
        if error:
            fields["error"] = error
        if get_settings().log_llm_bodies:
            fields["prompt"] = prompt
            fields["response"] = response
        obs.log_event("llm_call", **fields)


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def _strip_code_fence(text: str) -> str:
    """Tolerate models that wrap JSON in ```json fences."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1] if "\n" in stripped else stripped
        if stripped.endswith("```"):
            stripped = stripped[: -len("```")]
        if stripped.startswith("json"):
            stripped = stripped[len("json") :]
    return stripped.strip()
