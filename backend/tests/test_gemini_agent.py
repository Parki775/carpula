"""GeminiAgent maps Gemini's REST replies onto the harness's agent contract (no network)."""

import httpx
import pytest

from app.pricing import agent as agent_mod
from app.pricing.agent import AgentError, AgentRefused, AgentTimeout, GeminiAgent


def fake_post(status: int, payload: dict | None = None, exc: Exception | None = None):
    def post(url, json, timeout, headers):
        assert headers["x-goog-api-key"] == "test-key"
        assert json["generationConfig"]["responseMimeType"] == "application/json"
        if exc:
            raise exc
        return httpx.Response(status, json=payload or {})
    return post


def call(monkeypatch, post):
    monkeypatch.setattr(agent_mod.httpx, "post", post)
    return GeminiAgent(model="m", api_key="test-key")("sys", "user", {"type": "object"}, 5.0)


def test_returns_the_text(monkeypatch):
    reply = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '{"a":'}, {"text": " 1}"}]}}]}
    assert call(monkeypatch, fake_post(200, reply)) == '{"a": 1}'


def test_safety_block_is_a_refusal(monkeypatch):
    with pytest.raises(AgentRefused):
        call(monkeypatch, fake_post(200, {"candidates": [{"finishReason": "SAFETY", "content": {}}]}))


def test_rate_limit_is_retryable(monkeypatch):
    with pytest.raises(AgentError) as e:
        call(monkeypatch, fake_post(429, {"error": {"message": "quota"}}))
    assert e.value.retryable


def test_bad_key_is_not_retryable(monkeypatch):
    with pytest.raises(AgentError) as e:
        call(monkeypatch, fake_post(400, {"error": {"message": "API key not valid"}}))
    assert not e.value.retryable


def test_timeout(monkeypatch):
    with pytest.raises(AgentTimeout):
        call(monkeypatch, fake_post(200, exc=httpx.ReadTimeout("slow")))


def test_missing_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(AgentError):
        GeminiAgent(model="m")("sys", "user", {}, 5.0)


def test_provider_switch(monkeypatch):
    monkeypatch.setenv("CARPULA_AI_PROVIDER", "gemini")
    from app.config import get_settings
    get_settings.cache_clear() if hasattr(get_settings, "cache_clear") else None
    try:
        assert isinstance(agent_mod.make_agent(), GeminiAgent)
    finally:
        monkeypatch.delenv("CARPULA_AI_PROVIDER")
        get_settings.cache_clear() if hasattr(get_settings, "cache_clear") else None
