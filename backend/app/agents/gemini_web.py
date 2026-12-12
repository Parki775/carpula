"""Gemini with Google Search and URL reading, for the agents that look things up on the web.

    search(system, user, timeout) -> WebReply(text, seen_urls)

`seen_urls` holds the real address of every page Google Search returned (Gemini gives redirect
links; code follows each one to its real URL) and every page Gemini read with URL context in this
run. The agents' code checks only accept sources from this set, so a model can't cite a page it
never saw. Key: GEMINI_API_KEY. Model: CARPULA_GEMINI_MODEL.
"""

import base64
import logging
import html
import os
import re
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, quote_plus, urlsplit

import httpx

from ..config import get_settings
from ..pricing.agent import AgentError, AgentRefused, AgentTimeout

log = logging.getLogger("carpula.gemini_web")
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


UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0 Safari/537.36", "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8"}


def _ddg(query: str, client: httpx.Client) -> list[str]:
    r = client.post("https://html.duckduckgo.com/html/", data={"q": query}, headers=UA, timeout=10.0)
    out = []
    for href in re.findall(r'class="result__a"[^>]*href="([^"]+)"', r.text):
        href = html.unescape(href)
        if "uddg=" in href:
            href = parse_qs(urlsplit(href).query).get("uddg", [""])[0]
        if href.startswith("http") and "duckduckgo.com" not in href:
            out.append(href)
    return out


def _unwrap_bing(url: str) -> str | None:
    """Bing result links look like bing.com/ck/a?...&u=a1<base64 of the real URL>."""
    if "bing.com/ck/" not in url:
        return url
    u = parse_qs(urlsplit(url).query).get("u", [""])[0]
    if not u.startswith("a1"):
        return None
    raw = u[2:]
    try:
        return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode()
    except (ValueError, UnicodeDecodeError):
        return None


def _bing(query: str, client: httpx.Client) -> list[str]:
    r = client.get(f"https://www.bing.com/search?q={quote_plus(query)}&setlang=fr", headers=UA, timeout=10.0)
    links = re.findall(r'<li class="b_algo".*?<a[^>]+href="(https?://[^"]+)"', r.text, re.S)
    return [u for u in (_unwrap_bing(html.unescape(x)) for x in links) if u and u.startswith("http")]


def find_pages(queries: list[str], per_query: int = 4, client: httpx.Client | None = None) -> list[str]:
    """Result pages for each query (DuckDuckGo, then Bing). Search by code, so the free tier works."""
    own = client is None
    client = client or httpx.Client(follow_redirects=True)
    pages: list[str] = []
    try:
        for q in queries:
            for engine in (_ddg, _bing):
                try:
                    found = [u for u in engine(q, client) if u not in pages][:per_query]
                except httpx.HTTPError:
                    found = []
                if found:
                    pages += found
                    break
    finally:
        if own:
            client.close()
    return pages


def search(system: str, user: str, timeout: float, model: str | None = None,
           api_key: str | None = None, queries: list[str] | None = None,
           start_urls: list[str] | None = None) -> WebReply:
    """Ask Gemini with web tools. With `queries`, Gemini first reads search engines' result pages
    and picks links (code search as a fallback), then reads those pages plus `start_urls` with URL
    context. This works on the free tier, where Google Search grounding returns 429."""
    key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise AgentError("GEMINI_API_KEY is not set", retryable=False)
    started = time.monotonic()
    if queries or start_urls:
        pages = list(start_urls or [])
        if queries:
            with httpx.Client() as c:
                found = pick_results(c, key, model, user, queries, max(5.0, timeout / 3))
            if not found:
                found = find_pages(queries)
            pages += [u for u in found if u not in pages]
        pages = pages[:15]  # URL context reads at most 20 URLs per request
        log.info("pages to read: %s", pages)
        if pages:
            user += ("\n\nRead these pages (found by a web search) and use only what they say:\n"
                     + "\n".join(pages))
    with httpx.Client() as client:
        cand = _generate(client, key, model, system, user, max(5.0, timeout - (time.monotonic() - started)))
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [])
        if not text.strip():
            raise AgentError(f"no text in response (finishReason={cand.get('finishReason')})", retryable=True)
        if time.monotonic() - started > timeout:
            raise AgentTimeout("web search ran out of time")
        seen = seen_urls_in(cand, client)
        log.info("pages read: %s", sorted(seen))
        return WebReply(text=text, seen_urls=seen)


def _generate(client: httpx.Client, key: str, model: str | None, system: str, user: str, timeout: float) -> dict:
    """One generateContent call with the web tools; returns the first candidate."""
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "tools": [{t.strip(): {}} for t in get_settings().gemini_web_tools.split(",") if t.strip()],
        "generationConfig": {"temperature": 0.1},
    }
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
    return cand


PICK_SYSTEM = ("You read web search result pages. List the result links most likely to state the answer "
               "to the question, best first. You may add specific pages you know publish it (for a car: the "
               "model's page on auto-data.net, ultimatespecs.com, fiches-auto.fr or the maker's site; for tolls or "
               "fuel: the operator's or a news site's tariff page), but only "
               "exact deep links, never home pages. Pages are opened and checked afterwards. Answer with one "
               "JSON array of URL strings and nothing else.")


def pick_results(client: httpx.Client, key: str, model: str | None, question: str, queries: list[str],
                 timeout: float) -> list[str]:
    """Gemini reads search engines' result pages (URL context) and picks the links to open."""
    pages = []
    for q in queries:
        pages += [f"https://www.bing.com/search?q={quote_plus(q)}", f"https://html.duckduckgo.com/html/?q={quote_plus(q)}"]
    user = f"Question: {question}\n\nSearch result pages:\n" + "\n".join(pages) + "\n\nGive up to 8 links."
    try:
        cand = _generate(client, key, model, PICK_SYSTEM, user, timeout)
    except (AgentError, AgentRefused, AgentTimeout):
        return []
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [])
    out = []
    for u in re.findall(r"https?://[^\s\"'\]\),]+", text):
        u = _unwrap_bing(html.unescape(u))
        if u and "bing.com" not in u and "duckduckgo.com" not in u and u not in out:
            out.append(u)
    return out[:8]
