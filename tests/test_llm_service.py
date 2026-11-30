"""Urutan endpoint LLM: Claude bila key diisi, lalu Ollama sebagai cadangan. Tanpa panggilan jaringan."""
from types import SimpleNamespace

import pytest

from app import llm_service
from app.config import get_settings


class FakeAnthropic:
    calls: list[dict] = []
    fail = False

    def __init__(self, **kwargs):
        self.messages = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def create(self, **kwargs):
        FakeAnthropic.calls.append(kwargs)
        if FakeAnthropic.fail:
            raise RuntimeError("overloaded")
        block = SimpleNamespace(type="tool_use", name="get_ship_sensor", input={"ship_name": "ORBIT PROTOTYPE"})
        return SimpleNamespace(content=[SimpleNamespace(type="thinking"), block])


class FakeOpenAI:
    calls = 0

    def __init__(self, **kwargs):
        self.chat = SimpleNamespace(completions=self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def create(self, **kwargs):
        FakeOpenAI.calls += 1
        fn = SimpleNamespace(name="get_ship_position", arguments='{"ship_name": ""}')
        message = SimpleNamespace(tool_calls=[SimpleNamespace(function=fn)])
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def llms(monkeypatch):
    FakeAnthropic.calls, FakeAnthropic.fail, FakeOpenAI.calls = [], False, 0
    monkeypatch.setattr(llm_service, "AsyncAnthropic", FakeAnthropic)
    monkeypatch.setattr(llm_service, "AsyncOpenAI", FakeOpenAI)
    monkeypatch.setattr(get_settings(), "ANTHROPIC_API_KEY", "test-key")


async def test_claude_is_used_when_key_is_set(llms):
    result = await llm_service.classify("data sensor orbit prototype", ["ORBIT PROTOTYPE"])
    assert result == {"intent": "sensor", "ship_name": "ORBIT PROTOTYPE"}
    assert FakeOpenAI.calls == 0
    request = FakeAnthropic.calls[0]
    assert request["model"] == "claude-haiku-5-5" and request["output_config"] == {"effort": "low"}
    assert "temperature" not in request


async def test_claude_name_not_in_message_is_dropped(llms):
    result = await llm_service.classify("data sensor orbit", ["ORBIT PROTOTYPE"])
    assert result == {"intent": "sensor", "ship_name": ""}


async def test_falls_back_to_ollama_when_claude_fails(llms):
    FakeAnthropic.fail = True
    result = await llm_service.classify("kapal di mana", ["ORBIT PROTOTYPE"])
    assert result["intent"] == "position" and FakeOpenAI.calls == 1


async def test_without_key_only_ollama_is_called(llms, monkeypatch):
    monkeypatch.setattr(get_settings(), "ANTHROPIC_API_KEY", "")
    await llm_service.classify("kapal di mana", ["ORBIT PROTOTYPE"])
    assert FakeAnthropic.calls == [] and FakeOpenAI.calls == 1
