"""Deterministic in-memory provider for tests and offline development.

Responses can be seeded by exact prompt match, by substring match, or fall
back to a default. This lets unit tests assert behavior without a real model.
"""

from __future__ import annotations

import json

from app.llm.base import LLMProvider, Message


class FakeLLMProvider(LLMProvider):
    def __init__(
        self,
        chat_reply: str = "This is a fake reply.",
        default_json: dict | None = None,
    ) -> None:
        self.chat_reply = chat_reply
        self.default_json = default_json or {}
        self._json_by_substring: list[tuple[str, str]] = []
        self.calls: list[str] = []

    def seed_json(self, payload: dict, *, when_prompt_contains: str = "") -> None:
        """Register a JSON payload, optionally gated on a prompt substring."""
        self._json_by_substring.append((when_prompt_contains, json.dumps(payload)))

    def seed_chat(self, reply: str) -> None:
        self.chat_reply = reply

    def _chat_raw(self, messages: list[Message]) -> str:
        self.calls.append("chat")
        return self.chat_reply

    def generate_json(self, prompt: str, system: str | None = None) -> str:
        self.calls.append(prompt)
        for needle, payload in self._json_by_substring:
            if needle and needle in prompt:
                return payload
        for needle, payload in self._json_by_substring:
            if needle == "":
                return payload
        return json.dumps(self.default_json)
