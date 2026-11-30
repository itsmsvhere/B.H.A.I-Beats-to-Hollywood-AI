"""Cloud engines with free tiers: Google Gemini and Groq. Keys come from the user."""

from __future__ import annotations

import json
import os
import re
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from .base import KEY_URLS, Engine, EngineError, GenParams, ReasoningFilter, parse_retry_after

# Overridable for testing or for a compatible gateway.
GEMINI_BASE = os.environ.get("BHAI_GEMINI_BASE", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
GROQ_BASE = os.environ.get("BHAI_GROQ_BASE", "https://api.groq.com/openai/v1").rstrip("/")

_STREAM_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=30.0)


def _auth_error(provider: str, name: str) -> EngineError:
    return EngineError("auth_failed", f"{name} rejected the API key.",
                       hint=f"Check the key in Settings. You can create a free one at "
                            f"{KEY_URLS[provider]}.", status=401)


def _rate_error(name: str, message: str, retry_after: float | None, daily: bool) -> EngineError:
    if daily:
        return EngineError("quota_exhausted", f"{name}'s free daily limit has been used up.",
                           hint="It resets tomorrow. Meanwhile, switch to Ollama or another key in "
                                "Settings.", status=429, retry_after=retry_after)
    return EngineError("rate_limited", f"{name}'s free tier is busy for a moment.",
                       hint="B.H.A.I waits and retries automatically. If it keeps happening, "
                            "convert a shorter story or switch engine.", status=429,
                       retry_after=retry_after)


def _dropped(name: str) -> EngineError:
    return EngineError("network", f"The connection to {name} dropped in the middle of the answer.",
                       hint="Check your internet connection and try again. What was written so far is kept.")


def _error_code(error: object) -> int:
    """The HTTP-style code in a streamed error object, which isn't always a dict with an int."""
    try:
        return int(error.get("code", 500))  # type: ignore[union-attr]
    except (AttributeError, TypeError, ValueError):
        return 500


async def _sse_lines(resp: httpx.Response) -> AsyncIterator[dict]:
    async for line in resp.aiter_lines():
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            yield json.loads(payload)
        except json.JSONDecodeError:
            continue


# ── Gemini ───────────────────────────────────────────────────────────────────

_GEMINI_SKIP = ("embedding", "aqa", "imagen", "veo", "tts", "image", "audio", "live", "robotics",
                "computer-use", "learnlm", "native", "vision")


def _gemini_version(model_id: str) -> float:
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", model_id)
    return float(m.group(1)) if m else 0.0


def pick_gemini_model(ids: list[str]) -> str | None:
    def score(mid: str) -> float:
        s = _gemini_version(mid) * 10
        s += 100 if "flash" in mid else 0
        s -= 35 if "lite" in mid else 0
        s -= 30 if ("preview" in mid or "exp" in mid) else 0
        s -= 60 if "pro" in mid else 0  # tiny free quota
        s -= 20 if mid.startswith("gemma") else 0
        s -= 5 if "latest" in mid else 0
        return s
    return max(ids, key=score) if ids else None


async def gemini_models(client: httpx.AsyncClient, key: str) -> list[dict]:
    try:
        r = await client.get(f"{GEMINI_BASE}/models", params={"pageSize": 1000},
                             headers={"x-goog-api-key": key}, timeout=httpx.Timeout(15.0))
    except httpx.HTTPError as exc:
        raise EngineError("network", "Couldn't reach Google Gemini.",
                          hint="Check your internet connection.") from exc
    if r.status_code in (400, 401, 403):
        raise _auth_error("gemini", "Google Gemini")
    if r.status_code != 200:
        raise EngineError("engine_error", f"Gemini returned {r.status_code} while listing models.")
    out = []
    for m in r.json().get("models", []):
        mid = (m.get("name") or "").removeprefix("models/")
        methods = m.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        if not (mid.startswith("gemini") or mid.startswith("gemma")):
            continue
        if any(tag in mid for tag in _GEMINI_SKIP):
            continue
        out.append({"name": mid, "label": m.get("displayName") or mid,
                    "input_limit": m.get("inputTokenLimit"), "output_limit": m.get("outputTokenLimit")})
    best = pick_gemini_model([m["name"] for m in out])
    out.sort(key=lambda m: (m["name"] != best, -_gemini_version(m["name"]), m["name"]))
    return out


class GeminiEngine(Engine):
    provider = "gemini"

    def __init__(self, client: httpx.AsyncClient, key: str, model: str):
        super().__init__(model)
        self.client = client
        self.key = key

    async def stream(self, system: str, prompt: str, params: GenParams) -> AsyncIterator[str]:
        # The model id goes into the URL path: quote it so it can only ever name a model.
        url = f"{GEMINI_BASE}/models/{quote(self.model.removeprefix('models/'), safe='.-_')}:streamGenerateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": params.temperature,
                                 "maxOutputTokens": max(params.max_tokens, 8192)},
        }
        filt = ReasoningFilter()
        produced = False
        try:
            async with self.client.stream("POST", url, params={"alt": "sse"}, json=body,
                                          headers={"x-goog-api-key": self.key},
                                          timeout=_STREAM_TIMEOUT) as resp:
                if resp.status_code != 200:
                    text = (await resp.aread()).decode("utf-8", "replace")
                    raise self._error(resp.status_code, text, resp.headers.get("retry-after"))
                async for data in _sse_lines(resp):
                    if "error" in data:
                        raise self._error(_error_code(data["error"]), json.dumps(data), None)
                    feedback = data.get("promptFeedback") or {}
                    if feedback.get("blockReason"):
                        raise self._blocked()
                    for cand in data.get("candidates") or []:
                        for part in (cand.get("content") or {}).get("parts") or []:
                            if part.get("thought"):
                                continue
                            text = part.get("text")
                            if text:
                                visible = filt.feed(text)
                                if visible:
                                    produced = True
                                    yield visible
                        reason = cand.get("finishReason")
                        if reason == "MAX_TOKENS":
                            self.truncated = True
                        elif reason in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII") and not produced:
                            raise self._blocked()
            tail = filt.flush()
            if tail:
                yield tail
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise EngineError("network", "Couldn't reach Google Gemini.",
                              hint="Check your internet connection, or use Ollama offline.") from exc
        except httpx.ReadTimeout as exc:
            raise EngineError("timeout", "Gemini took too long to answer.", hint="Try again.") from exc
        except httpx.TransportError as exc:  # connection reset or a broken stream half-way through
            raise _dropped("Google Gemini") from exc

    @staticmethod
    def _blocked() -> EngineError:
        return EngineError("blocked", "Gemini declined to write this passage (safety filter).",
                           hint="Rephrase the most graphic part, or use Ollama, which runs locally.",
                           status=422)

    def _error(self, status: int, text: str, retry_header: str | None) -> EngineError:
        low = text.lower()
        if status in (401, 403) or "api key not valid" in low or "api_key_invalid" in low:
            return _auth_error("gemini", "Google Gemini")
        if status == 404:
            return EngineError("model_missing", f"The Gemini model {self.model} isn't available.",
                               hint="Pick another model in Settings.", status=404)
        if status == 429:
            daily = "perday" in low.replace(" ", "") or "per day" in low
            return _rate_error("Google Gemini", text, parse_retry_after(text, retry_header), daily)
        if status >= 500:
            return EngineError("engine_error", "Gemini is having trouble right now.",
                               hint="Try again in a minute.")
        try:
            message = json.loads(text)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            message = text[:300]
        return EngineError("engine_error", f"Gemini returned an error: {message}")


# ── Groq ─────────────────────────────────────────────────────────────────────

_GROQ_SKIP = ("whisper", "guard", "tts", "playai", "compound", "orpheus", "distil")
_GROQ_PREFERRED = ("openai/gpt-oss-120b", "moonshotai/kimi-k2-instruct-0905", "moonshotai/kimi-k2-instruct",
                   "llama-3.3-70b-versatile", "meta-llama/llama-4-maverick-17b-128e-instruct",
                   "qwen/qwen3-32b", "openai/gpt-oss-20b")


def pick_groq_model(ids: list[str]) -> str | None:
    for pref in _GROQ_PREFERRED:
        if pref in ids:
            return pref
    big = [i for i in ids if "70b" in i or "120b" in i]
    return (big or ids or [None])[0]


async def groq_models(client: httpx.AsyncClient, key: str) -> list[dict]:
    try:
        r = await client.get(f"{GROQ_BASE}/models", headers={"Authorization": f"Bearer {key}"},
                             timeout=httpx.Timeout(15.0))
    except httpx.HTTPError as exc:
        raise EngineError("network", "Couldn't reach Groq.", hint="Check your internet connection.") from exc
    if r.status_code in (401, 403):
        raise _auth_error("groq", "Groq")
    if r.status_code != 200:
        raise EngineError("engine_error", f"Groq returned {r.status_code} while listing models.")
    out = []
    for m in r.json().get("data", []):
        mid = m.get("id") or ""
        if not mid or m.get("active") is False or any(tag in mid.lower() for tag in _GROQ_SKIP):
            continue
        out.append({"name": mid, "label": mid, "input_limit": m.get("context_window"),
                    "output_limit": m.get("max_completion_tokens")})
    best = pick_groq_model([m["name"] for m in out])
    out.sort(key=lambda m: (m["name"] != best, m["name"]))
    return out


class GroqEngine(Engine):
    provider = "groq"

    def __init__(self, client: httpx.AsyncClient, key: str, model: str):
        super().__init__(model)
        self.client = client
        self.key = key

    async def stream(self, system: str, prompt: str, params: GenParams) -> AsyncIterator[str]:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": params.temperature,
            "max_completion_tokens": params.max_tokens,
            "stream": True,
        }
        if "gpt-oss" in self.model:
            body["reasoning_effort"] = "low"
        filt = ReasoningFilter()
        try:
            async with self.client.stream("POST", f"{GROQ_BASE}/chat/completions", json=body,
                                          headers={"Authorization": f"Bearer {self.key}"},
                                          timeout=_STREAM_TIMEOUT) as resp:
                if resp.status_code != 200:
                    text = (await resp.aread()).decode("utf-8", "replace")
                    raise self._error(resp.status_code, text, resp.headers.get("retry-after"))
                async for data in _sse_lines(resp):
                    if "error" in data:
                        raise self._error(500, json.dumps(data), None)
                    for choice in data.get("choices") or []:
                        piece = (choice.get("delta") or {}).get("content")
                        if piece:
                            visible = filt.feed(piece)
                            if visible:
                                yield visible
                        if choice.get("finish_reason") == "length":
                            self.truncated = True
            tail = filt.flush()
            if tail:
                yield tail
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise EngineError("network", "Couldn't reach Groq.",
                              hint="Check your internet connection, or use Ollama offline.") from exc
        except httpx.ReadTimeout as exc:
            raise EngineError("timeout", "Groq took too long to answer.", hint="Try again.") from exc
        except httpx.TransportError as exc:
            raise _dropped("Groq") from exc

    def _error(self, status: int, text: str, retry_header: str | None) -> EngineError:
        low = text.lower()
        try:
            message = json.loads(text)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            message = text[:300]
        if status in (401, 403):
            return _auth_error("groq", "Groq")
        if status == 404 or "model_not_found" in low or "does not exist" in low:
            return EngineError("model_missing", f"The Groq model {self.model} isn't available.",
                               hint="Pick another model in Settings.", status=404)
        if status == 413 or "request too large" in low:
            return EngineError("too_large", "This request is larger than Groq's free tier allows.",
                               hint="Convert a shorter story, or use Gemini or Ollama.", status=413)
        if status == 429:
            daily = "per day" in low or "(tpd)" in low or "(rpd)" in low
            return _rate_error("Groq", message, parse_retry_after(message, retry_header), daily)
        if status >= 500:
            return EngineError("engine_error", "Groq is having trouble right now.", hint="Try again in a minute.")
        return EngineError("engine_error", f"Groq returned an error: {message}")
