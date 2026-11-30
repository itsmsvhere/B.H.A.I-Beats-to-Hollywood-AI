"""Choose the engine for a request: Ollama locally, or Gemini/Groq with the user's key."""

from __future__ import annotations

import asyncio
import hashlib
import time

import httpx

from ..config import Settings
from ..models import EngineConfig
from .base import Engine, EngineError, no_engine_error
from .cloud import GeminiEngine, GroqEngine, gemini_models, groq_models, pick_gemini_model, pick_groq_model
from .ollama import (RECOMMENDED_MODELS, OllamaEngine, find_installed, model_missing_error,
                     ollama_capabilities, ollama_models, ollama_version, pick_model, unreachable_error)


def _key_id(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:16]


class EngineRegistry:
    OLLAMA_TTL = 4.0
    MODELS_TTL = 600.0

    def __init__(self, settings: Settings, client: httpx.AsyncClient,
                 local_client: httpx.AsyncClient | None = None):
        self.settings = settings
        self.client = client  # internet requests (honours proxy settings)
        self.local = local_client or client  # Ollama on this machine (never through a proxy)
        self.ollama_slots = asyncio.Semaphore(settings.ollama_concurrency)
        self._ollama: tuple[float, dict] | None = None
        self._caps: dict[str, list[str]] = {}
        self._models: dict[tuple[str, str], tuple[float, list[dict]]] = {}

    # ── Ollama ──────────────────────────────────────────────────────────────
    async def ollama_status(self, force: bool = False) -> dict:
        now = time.monotonic()
        if not force and self._ollama and now - self._ollama[0] < self.OLLAMA_TTL:
            return self._ollama[1]
        base = self.settings.ollama_url_clean
        status = {"available": False, "version": None, "models": [], "url": base,
                  "recommended": RECOMMENDED_MODELS, "default_model": self.settings.ollama_model}
        version = await ollama_version(self.local, base)
        if version is not None:
            status["available"] = True
            status["version"] = version
            try:
                status["models"] = await ollama_models(self.local, base)
            except (httpx.HTTPError, ValueError):
                status["models"] = []
        self._ollama = (now, status)
        return status

    def forget_ollama(self) -> None:
        self._ollama = None

    async def _can_think(self, model: str) -> bool:
        if model not in self._caps:
            self._caps[model] = await ollama_capabilities(self.local, self.settings.ollama_url_clean, model)
        return "thinking" in self._caps[model]

    async def _ollama_engine(self, requested: str, strict: bool) -> OllamaEngine:
        status = await self.ollama_status()
        if not status["available"]:
            raise unreachable_error(self.settings.ollama_url_clean)
        installed = [m["name"] for m in status["models"]]
        preferred = requested or self.settings.ollama_model
        model = find_installed(preferred, installed) if strict and requested else pick_model(installed, preferred)
        if not model:
            raise model_missing_error(preferred, installed)
        return OllamaEngine(self.local, self.settings.ollama_url_clean, model,
                            num_ctx=self.settings.ollama_num_ctx,
                            keep_alive=self.settings.ollama_keep_alive,
                            can_think=await self._can_think(model))

    # ── Cloud ───────────────────────────────────────────────────────────────
    async def list_models(self, provider: str, key: str) -> list[dict]:
        if provider == "ollama":
            status = await self.ollama_status(force=True)
            return [m for m in status["models"] if m.get("chat", True)]
        if not key:
            raise EngineError("missing_key", "Paste an API key first.", status=400)
        cache_key = (provider, _key_id(key))
        cached = self._models.get(cache_key)
        if cached and time.monotonic() - cached[0] < self.MODELS_TTL:
            return cached[1]
        models = await (gemini_models if provider == "gemini" else groq_models)(self.client, key)
        self._models[cache_key] = (time.monotonic(), models)
        return models

    async def _cloud_engine(self, provider: str, key: str, requested: str) -> Engine:
        configured = self.settings.gemini_model if provider == "gemini" else self.settings.groq_model
        model = requested or configured
        if not model:
            models = await self.list_models(provider, key)
            ids = [m["name"] for m in models]
            model = (pick_gemini_model if provider == "gemini" else pick_groq_model)(ids)
            if not model:
                raise EngineError("model_missing", "No usable models were found for this key.",
                                  hint="Check the key's permissions in the provider's console.")
        cls = GeminiEngine if provider == "gemini" else GroqEngine
        return cls(self.client, key, model)

    def _key(self, cfg: EngineConfig, provider: str) -> str:
        env = self.settings.gemini_api_key if provider == "gemini" else self.settings.groq_api_key
        return cfg.key_for(provider) or env

    # ── Selection ───────────────────────────────────────────────────────────
    async def resolve(self, cfg: EngineConfig) -> Engine:
        provider = cfg.provider
        if provider == "auto" and self.settings.default_engine in ("ollama", "gemini", "groq", "none"):
            provider = self.settings.default_engine
        if provider == "none":
            raise no_engine_error()
        if provider == "ollama":
            return await self._ollama_engine(cfg.model_for("ollama"), strict=bool(cfg.model_for("ollama")))
        if provider in ("gemini", "groq"):
            key = self._key(cfg, provider)
            if not key:
                raise EngineError("missing_key", f"Add your free {provider.title()} API key in Settings.",
                                  hint="Settings → AI engine.", status=400)
            return await self._cloud_engine(provider, key, cfg.model_for(provider))
        # auto: local first, then any cloud key we have
        status = await self.ollama_status()
        if status["available"]:
            installed = [m["name"] for m in status["models"]]
            if pick_model(installed, cfg.model_for("ollama") or self.settings.ollama_model):
                return await self._ollama_engine(cfg.model_for("ollama"), strict=False)
        for cloud in ("gemini", "groq"):
            key = self._key(cfg, cloud)
            if key:
                return await self._cloud_engine(cloud, key, cfg.model_for(cloud))
        if status["available"]:
            raise model_missing_error(cfg.model_for("ollama") or self.settings.ollama_model, [])
        raise no_engine_error()

    async def status(self, cfg: EngineConfig) -> dict:
        """Everything the Settings screen and the engine badge need."""
        ollama = await self.ollama_status(force=True)
        result = {
            "ollama": ollama,
            "gemini": {"has_key": bool(self._key(cfg, "gemini")),
                       "server_key": bool(self.settings.gemini_api_key)},
            "groq": {"has_key": bool(self._key(cfg, "groq")),
                     "server_key": bool(self.settings.groq_api_key)},
            "selected": None,
            "error": None,
        }
        try:
            engine = await self.resolve(cfg)
            result["selected"] = engine.describe()
        except EngineError as exc:
            result["error"] = exc.to_dict()
        return result
