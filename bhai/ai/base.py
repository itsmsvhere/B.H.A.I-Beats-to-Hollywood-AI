"""Engine interface, errors and the reasoning-text filter shared by all providers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import AsyncIterator


class EngineError(Exception):
    """An error with a stable code and a message written for the person using the app."""

    def __init__(self, code: str, message: str, *, hint: str = "", status: int = 502,
                 retry_after: float | None = None, data: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.status = status
        self.retry_after = retry_after
        self.data = data or {}

    def to_dict(self) -> dict:
        out = {"code": self.code, "message": self.message}
        if self.hint:
            out["hint"] = self.hint
        if self.retry_after is not None:
            out["retry_after"] = round(self.retry_after, 1)
        if self.data:
            out.update(self.data)
        return out


PROVIDER_NAMES = {"ollama": "Ollama", "gemini": "Google Gemini", "groq": "Groq"}
KEY_URLS = {"gemini": "https://aistudio.google.com/apikey", "groq": "https://console.groq.com/keys"}


def no_engine_error() -> EngineError:
    return EngineError(
        "no_engine", "No AI engine is connected yet.",
        hint="Open Settings to connect one: Ollama runs free on your own computer, or paste a free "
             "Gemini or Groq key to use the cloud. The Writer, preview and exports work without AI.",
        status=503)


@dataclass
class GenParams:
    temperature: float = 0.6
    max_tokens: int = 4096


class Engine:
    provider: str = ""
    local: bool = False

    def __init__(self, model: str):
        self.model = model
        self.truncated = False  # set when the model stopped at its output limit

    @property
    def label(self) -> str:
        return f"{PROVIDER_NAMES.get(self.provider, self.provider)} · {self.model}"

    def describe(self) -> dict:
        return {"provider": self.provider, "model": self.model, "label": self.label,
                "local": self.local}

    async def stream(self, system: str, prompt: str, params: GenParams) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover


class ReasoningFilter:
    """Removes hidden reasoning from streamed model text.

    Handles <think>…</think>, Gemma's <|channel>thought…<channel|> block (which
    appears empty even when thinking is turned off) and harmony-style
    <|channel|>analysis…<|end|> sections, plus stray special tokens.
    """

    PAIRS = (
        ("<think>", "</think>"),
        ("<thinking>", "</thinking>"),
        ("<|channel>thought", "<channel|>"),
        ("<|channel>analysis", "<channel|>"),
        ("<|channel|>analysis", "<|end|>"),
    )
    _SPECIAL = re.compile(r"<\|[a-z_]{1,20}\|>(?:assistant|final|commentary)?|<\|channel>[a-z]*|<channel\|>")

    def __init__(self) -> None:
        self.buf = ""
        self.closing: str | None = None

    def feed(self, text: str) -> str:
        self.buf += text
        out: list[str] = []
        while True:
            if self.closing:
                idx = self.buf.find(self.closing)
                if idx == -1:
                    keep = len(self.closing) - 1
                    self.buf = self.buf[-keep:] if keep and len(self.buf) > keep else self.buf
                    break
                self.buf = self.buf[idx + len(self.closing):]
                self.closing = None
                continue
            hits = [(self.buf.find(o), o, c) for o, c in self.PAIRS]
            hits = [h for h in hits if h[0] != -1]
            if hits:
                idx, opener, closer = min(hits)
                out.append(self.buf[:idx])
                self.buf = self.buf[idx + len(opener):]
                self.closing = closer
                continue
            hold = self._partial_marker_len(self.buf)
            out.append(self.buf[:len(self.buf) - hold])
            self.buf = self.buf[len(self.buf) - hold:]
            break
        return self._SPECIAL.sub("", "".join(out))

    def flush(self) -> str:
        if self.closing:
            self.buf, self.closing = "", None
            return ""
        out, self.buf = self.buf, ""
        return self._SPECIAL.sub("", out)

    def _partial_marker_len(self, s: str) -> int:
        best = 0
        for opener, _ in self.PAIRS:
            for k in range(min(len(opener) - 1, len(s)), 0, -1):
                if s.endswith(opener[:k]):
                    best = max(best, k)
                    break
        # also hold an unfinished special token such as "<|cha"
        m = re.search(r"<\|?[a-z_|]{0,24}$", s)
        if m:
            best = max(best, len(s) - m.start())
        return best


_RETRY_IN = re.compile(r"try again in\s+(?:(\d+)m)?\s*([\d.]+)\s*(ms|s)?", re.IGNORECASE)


def parse_retry_after(message: str, header: str | None = None) -> float | None:
    if header:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass
    m = _RETRY_IN.search(message or "")
    if m:
        minutes = float(m.group(1) or 0)
        value = float(m.group(2))
        if (m.group(3) or "s") == "ms":
            value /= 1000
        return minutes * 60 + value
    m = re.search(r'"retryDelay"\s*:\s*"([\d.]+)s"', message or "")
    if m:
        return float(m.group(1))
    return None
