"""LLM provider abstraction.

Every model call in the app goes through :class:`LLMProvider`. Concrete
implementations (Ollama, Bedrock, Fake) are interchangeable and selected by
configuration, so swapping the backing model is a config-only change.
"""

from app.llm.base import LLMError, LLMProvider
from app.llm.factory import get_provider

__all__ = ["LLMError", "LLMProvider", "get_provider"]
