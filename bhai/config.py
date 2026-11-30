"""Runtime settings, read from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlsplit

from .paths import BASE_DIR

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # python-dotenv is optional
        return
    load_dotenv(BASE_DIR / ".env", override=False)


def _env(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    return default if value is None or value.strip() == "" else value.strip()


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def normalize_ollama_url(value: str) -> str:
    """Turn any form Ollama's own OLLAMA_HOST accepts ("0.0.0.0", ":11434", "host:port", a full URL)
    into a URL we can connect to. A listen-everywhere address means "this machine"."""
    value = (value or "").strip()
    if not value:
        return DEFAULT_OLLAMA_URL
    explicit_scheme = "://" in value
    try:
        parts = urlsplit(value if explicit_scheme else "http://" + value)
        port = parts.port
    except ValueError:
        return DEFAULT_OLLAMA_URL
    host = parts.hostname or "127.0.0.1"
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1"
    if ":" in host:
        host = f"[{host}]"
    if port is None and not explicit_scheme:
        port = 11434
    netloc = host + (f":{port}" if port else "")
    return f"{parts.scheme or 'http'}://{netloc}{parts.path.rstrip('/')}"


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000

    # Engines
    default_engine: str = "auto"  # auto | ollama | gemini | groq | none
    ollama_url: str = DEFAULT_OLLAMA_URL
    ollama_model: str = "gemma4:12b"
    ollama_num_ctx: int = 8192
    ollama_keep_alive: str = "15m"
    ollama_concurrency: int = 1
    gemini_api_key: str = ""
    gemini_model: str = ""  # empty: pick the best available Flash model
    groq_api_key: str = ""
    groq_model: str = ""  # empty: pick automatically

    # Limits
    min_story_chars: int = 50
    max_story_chars: int = 40000
    generation_timeout: float = 600.0
    rate_limit_requests: int = 60  # AI requests per client per window
    rate_limit_window: int = 600  # seconds

    # Request hardening
    allowed_hosts: tuple[str, ...] = ()  # extra host names (besides localhost and IP addresses) that may reach the app
    lan_token: str = ""  # key other devices need when the server listens on the network (set by run.py)
    max_body_bytes: int = 32_000_000  # largest request body accepted (a 5-million-character Tamil file is ~15 MB)
    max_parse_chars: int = 2_000_000  # largest pasted text sent to /api/parse
    max_elements: int = 40_000  # largest screenplay (in elements) accepted by exports, stats and AI tools
    max_element_chars: int = 200_000  # longest single element

    @property
    def ollama_url_clean(self) -> str:
        return self.ollama_url.rstrip("/")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_dotenv()
    return Settings(
        host=_env("BHAI_HOST", "127.0.0.1"),
        port=_env_int("BHAI_PORT", 8000),
        default_engine=_env("BHAI_ENGINE", "auto").lower(),
        ollama_url=normalize_ollama_url(_env("OLLAMA_URL") or _env("OLLAMA_HOST")),
        ollama_model=_env("OLLAMA_MODEL", "gemma4:12b"),
        ollama_num_ctx=_env_int("OLLAMA_NUM_CTX", 8192),
        ollama_keep_alive=_env("OLLAMA_KEEP_ALIVE", "15m"),
        ollama_concurrency=max(1, _env_int("OLLAMA_CONCURRENCY", 1)),
        gemini_api_key=_env("GEMINI_API_KEY"),
        gemini_model=_env("GEMINI_MODEL"),
        groq_api_key=_env("GROQ_API_KEY"),
        groq_model=_env("GROQ_MODEL"),
        min_story_chars=_env_int("BHAI_MIN_STORY_CHARS", 50),
        max_story_chars=_env_int("BHAI_MAX_STORY_CHARS", 40000),
        generation_timeout=_env_float("BHAI_GENERATION_TIMEOUT", 600.0),
        rate_limit_requests=_env_int("BHAI_RATE_LIMIT", 60),
        rate_limit_window=_env_int("BHAI_RATE_WINDOW", 600),
        allowed_hosts=tuple(h.strip().lower() for h in _env("BHAI_ALLOWED_HOSTS").split(",") if h.strip()),
        lan_token=_env("BHAI_LAN_TOKEN"),
        max_body_bytes=_env_int("BHAI_MAX_BODY_MB", 32) * 1_000_000,
        max_parse_chars=_env_int("BHAI_MAX_PARSE_CHARS", 2_000_000),
        max_elements=_env_int("BHAI_MAX_ELEMENTS", 40_000),
        max_element_chars=_env_int("BHAI_MAX_ELEMENT_CHARS", 200_000),
    )
