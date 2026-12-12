"""Gemini with Google Search and URL reading, for the agents that look things up on the web.

    search(system, user, timeout) -> WebReply(text, seen_urls)

`seen_urls` holds the real address of every page Google Search returned (Gemini gives redirect
links; code follows each one to its real URL) and every page Gemini read with URL context in this
run. The agents' code checks only accept sources from this set, so a model can't cite a page it
never saw. Key: GEMINI_API_KEY. Model: CARPULA_GEMINI_MODEL.
"""

import os
import time
from dataclasses import dataclass

import httpx

from ..config import get_settings
from ..pricing.agent import AgentError, AgentRefused, AgentTimeout

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
BLOCKED = ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII")


@dataclass
class WebReply:
    text: str
    seen_urls: set[str]


def _real_url(uri: str, client: httpx.Client) -> str | None:
    """Google's grounding links redirect to the page found; return that page's address."""
    if "grounding-api-redirect" not in uri and "vertexaisearch" not in uri:
        return uri
    try:
        r = client.get(uri, follow_redirects=False, timeout=5.0)
    except httpx.HTTPError:
        return None
    return r.headers.get("location") if r.is_redirect else None


def seen_urls_in(candidate: dict, client: httpx.Client) -> set[str]:
    seen: set[str] = set()
    for chunk in (candidate.get("groundingMetadata") or {}).get("groundingChunks") or []:
        uri = (chunk.get("web") or {}).get("uri")
        if uri and (real := _real_url(uri, client)):
            seen.add(real)
    for meta in (candidate.get("urlContextMetadata") or {}).get("urlMetadata") or []:
        if meta.get("retrievedUrl") and "SUCCESS" in str(meta.get("urlRetrievalStatus", "")):
            seen.add(meta["retrievedUrl"])
    return seen


def search(system: str, user: str, timeout: float, model: str | None = None,
           api_key: str | None = None) -> WebReply:
    key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise AgentError("GEMINI_API_KEY is not set", retryable=False)
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "tools": [{t.strip(): {}} for t in get_settings().gemini_web_tools.split(",") if t.strip()],
        "generationConfig": {"temperature": 0.1},
    }
    started = time.monotonic()
    with httpx.Client() as client:
        try:
            r = client.post(URL.format(model=model or get_settings().gemini_model), json=body,
                            timeout=timeout, headers={"x-goog-api-key": key})
        except httpx.TimeoutException as e:
            raise AgentTimeout(str(e)) from e
        except httpx.HTTPError as e:
            raise AgentError(f"connection: {e}", retryable=True) from e
        if r.status_code != 200:
            try:
                msg = r.json().get("error", {}).get("message", "")
            except ValueError:
                msg = r.text[:200]
            raise AgentError(f"{r.status_code}: {msg}", retryable=r.status_code == 429 or r.status_code >= 500)

        data = r.json()
        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise AgentRefused(data["promptFeedback"]["blockReason"])
        candidates = data.get("candidates") or []
        if not candidates:
            raise AgentError("no candidates in response", retryable=True)
        cand = candidates[0]
        if cand.get("finishReason") in BLOCKED:
            raise AgentRefused(cand["finishReason"])
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [])
        if not text.strip():
            raise AgentError(f"no text in response (finishReason={cand.get('finishReason')})", retryable=True)
        if time.monotonic() - started > timeout:
            raise AgentTimeout("web search ran out of time")
        return WebReply(text=text, seen_urls=seen_urls_in(cand, client))
