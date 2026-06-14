import pytest

from app.llm.base import LLMError
from app.llm.factory import get_provider
from app.llm.fake import FakeLLMProvider
from app.schemas import RecommendationReport


def test_factory_returns_fake():
    assert isinstance(get_provider("fake"), FakeLLMProvider)


def test_factory_unknown_raises():
    with pytest.raises(ValueError):
        get_provider("nope")


def test_complete_json_validates_against_schema():
    llm = FakeLLMProvider()
    llm.seed_json(
        {
            "recommendations": [
                {
                    "section": "headline",
                    "issue": "weak",
                    "suggestion": "Make it punchy",
                    "priority": "high",
                    "discoverability_impact": "high",
                }
            ]
        }
    )
    report = llm.complete_json("anything", schema=RecommendationReport)
    assert isinstance(report, RecommendationReport)
    assert report.recommendations[0].section == "headline"


def test_complete_json_raises_on_unrepairable():
    class BadProvider(FakeLLMProvider):
        def generate_json(self, prompt, system=None):
            return "not json at all"

    with pytest.raises(LLMError):
        BadProvider().complete_json("x", schema=RecommendationReport)


def test_chat_returns_seeded_reply():
    llm = FakeLLMProvider()
    llm.seed_chat("Hello there")
    from app.llm.base import Message

    assert llm.chat([Message(role="user", content="hi")]) == "Hello there"
