"""Ollama: free local models (https://ollama.com)."""

from __future__ import annotations

import json
from typing import AsyncIterator

import httpx

from .base import Engine, EngineError, GenParams, ReasoningFilter

RECOMMENDED_MODELS = [
    {"name": "gemma4:12b", "size": "7.6 GB",
     "note": "Recommended. Strong in Tamil, Hindi and many other languages. Best with a GPU "
             "that has 10 GB or more, or 16 GB of RAM."},
    {"name": "gemma4:e4b", "size": "9.6 GB", "note": "Lighter on memory, for laptops without a big GPU."},
    {"name": "gemma4:e2b", "size": "7.2 GB", "note": "Smallest Gemma 4. Fastest, lower quality."},
]

_NOT_CHAT = ("embed", "bge-", "mxbai", "minilm", "snowflake-arctic-embed", "nomic-embed", "whisper",
             "reranker")
_FAMILY_ORDER = ("gemma4", "gemma3", "qwen3", "qwen2.5", "llama3.3", "llama3.1", "llama3",
                 "mistral", "phi4", "deepseek", "gemma")


def unreachable_error(url: str) -> EngineError:
    return EngineError(
        "engine_unreachable", "Ollama isn't running on this computer.",
        hint="Install Ollama from ollama.com and open it (it runs in the background), then try "
             f"again. B.H.A.I looks for it at {url}.",
        status=503)


def model_missing_error(model: str, installed: list[str] | None = None) -> EngineError:
    hint = f"Download it from Settings, or run this in a terminal: ollama pull {model}"
    if installed:
        hint += f". Installed models: {', '.join(installed[:6])}."
    return EngineError("model_missing", f"The model {model} isn't downloaded in Ollama yet.",
                       hint=hint, status=503, data={"model": model})


def is_chat_model(name: str) -> bool:
    low = name.lower()
    return not any(tag in low for tag in _NOT_CHAT)


def _same_model(a: str, b: str) -> bool:
    def norm(x: str) -> str:
        x = x.strip().lower()
        return x[:-7] if x.endswith(":latest") else x
    return norm(a) == norm(b)


def find_installed(name: str, installed: list[str]) -> str | None:
    return next((m for m in installed if _same_model(m, name)), None)


def pick_model(installed: list[str], preferred: str) -> str | None:
    """The configured model if installed, else the most suitable installed chat model."""
    hit = find_installed(preferred, installed) if preferred else None
    if hit:
        return hit
    chat = [m for m in installed if is_chat_model(m)]
    for family in _FAMILY_ORDER:
        fam = [m for m in chat if m.lower().startswith(family)]
        if fam:
            fam.sort(key=lambda m: (0 if "12b" in m else 1, m))
            return fam[0]
    return chat[0] if chat else None


async def ollama_version(client: httpx.AsyncClient, base: str) -> str | None:
    try:
        r = await client.get(f"{base}/api/version", timeout=httpx.Timeout(3.0))
        if r.status_code == 200:
            return r.json().get("version")
    except (httpx.HTTPError, ValueError):
        return None
    return None


async def ollama_models(client: httpx.AsyncClient, base: str) -> list[dict]:
    r = await client.get(f"{base}/api/tags", timeout=httpx.Timeout(5.0))
    r.raise_for_status()
    out = []
    for m in r.json().get("models", []):
        name = m.get("name") or m.get("model")
        if not name:
            continue
        details = m.get("details") or {}
        out.append({"name": name, "size": m.get("size"), "family": details.get("family"),
                    "parameters": details.get("parameter_size"),
                    "quantization": details.get("quantization_level"),
                    "chat": is_chat_model(name)})
    return out


async def ollama_capabilities(client: httpx.AsyncClient, base: str, model: str) -> list[str]:
    try:
        r = await client.post(f"{base}/api/show", json={"model": model}, timeout=httpx.Timeout(10.0))
        if r.status_code == 200:
            return list(r.json().get("capabilities") or [])
    except (httpx.HTTPError, ValueError):
        pass
    return []


async def ollama_pull(client: httpx.AsyncClient, base: str, model: str) -> AsyncIterator[dict]:
    try:
        async with client.stream("POST", f"{base}/api/pull", json={"model": model, "stream": True},
                                 timeout=httpx.Timeout(connect=5.0, read=600.0, write=30.0, pool=10.0)) as r:
            if r.status_code != 200:
                body = (await r.aread()).decode("utf-8", "replace")
                raise EngineError("pull_failed", f"Ollama couldn't download {model}: {body[:200]}")
            async for line in r.aiter_lines():
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if data.get("error"):
                    raise EngineError("pull_failed", f"Ollama couldn't download {model}: {data['error']}",
                                      hint="Check the model name and your internet connection.")
                yield data
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise unreachable_error(base) from exc
    except httpx.TransportError as exc:
        raise EngineError("pull_failed", f"The download of {model} stopped.",
                          hint="Check your internet connection and that Ollama is running, then try again. "
                               "Ollama resumes where it left off.") from exc


class OllamaEngine(Engine):
    provider = "ollama"
    local = True

    def __init__(self, client: httpx.AsyncClient, base: str, model: str, *, num_ctx: int = 8192,
                 keep_alive: str = "15m", can_think: bool = False):
        super().__init__(model)
        self.client = client
        self.base = base
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self.can_think = can_think

    async def stream(self, system: str, prompt: str, params: GenParams) -> AsyncIterator[str]:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": {"temperature": params.temperature, "num_ctx": self.num_ctx,
                        "num_predict": params.max_tokens},
        }
        if self.can_think:
            payload["think"] = False
        filt = ReasoningFilter()
        timeout = httpx.Timeout(connect=5.0, read=240.0, write=30.0, pool=30.0)
        try:
            async with self.client.stream("POST", f"{self.base}/api/chat", json=payload,
                                          timeout=timeout) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", "replace")
                    raise self._http_error(resp.status_code, body)
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if data.get("error"):
                        raise self._http_error(500, str(data["error"]))
                    piece = (data.get("message") or {}).get("content") or ""
                    if piece:
                        visible = filt.feed(piece)
                        if visible:
                            yield visible
                    if data.get("done"):
                        self.truncated = data.get("done_reason") == "length"
                        break
            tail = filt.flush()
            if tail:
                yield tail
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise unreachable_error(self.base) from exc
        except httpx.ReadTimeout as exc:
            raise EngineError("timeout", "Ollama stopped responding.",
                              hint="The model may still be loading or the computer is busy. "
                                   "Try again, or pick a smaller model in Settings.") from exc
        except httpx.TransportError as exc:  # Ollama crashed or was closed mid-answer (often out of memory)
            raise EngineError("network", "Ollama stopped in the middle of the answer.",
                              hint="It may have run out of memory. Check that Ollama is still running, "
                                   "or pick a smaller model in Settings.") from exc

    def _http_error(self, status: int, body: str) -> EngineError:
        try:
            message = json.loads(body).get("error", body)
        except (ValueError, AttributeError):
            message = body
        low = str(message).lower()
        if status == 404 or "not found" in low and "model" in low:
            return model_missing_error(self.model)
        if "memory" in low:
            return EngineError("out_of_memory", "This model needs more memory than is free right now.",
                               hint="Close other heavy apps, or pick a smaller model such as "
                                    "gemma4:e4b in Settings.")
        if "does not support thinking" in low:
            return EngineError("think_unsupported", str(message), status=400)
        return EngineError("engine_error", f"Ollama returned an error: {str(message)[:300]}")
