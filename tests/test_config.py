import pytest

from bhai.config import DEFAULT_OLLAMA_URL, normalize_ollama_url


@pytest.mark.parametrize("value, expected", [
    ("", DEFAULT_OLLAMA_URL),
    ("0.0.0.0", "http://127.0.0.1:11434"),           # common OLLAMA_HOST for LAN access
    ("0.0.0.0:11434", "http://127.0.0.1:11434"),
    (":11500", "http://127.0.0.1:11500"),
    ("[::]:11434", "http://127.0.0.1:11434"),
    ("[::1]:11434", "http://[::1]:11434"),
    ("localhost", "http://localhost:11434"),
    ("192.168.1.20:11434", "http://192.168.1.20:11434"),
    ("http://127.0.0.1:11434/", "http://127.0.0.1:11434"),
    ("https://ollama.example.com", "https://ollama.example.com"),
    ("https://example.com/ollama/", "https://example.com/ollama"),
    ("http://host:notaport", DEFAULT_OLLAMA_URL),
])
def test_normalize_ollama_url(value, expected):
    assert normalize_ollama_url(value) == expected


def test_ollama_host_fallback(monkeypatch):
    from bhai import config
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    monkeypatch.setenv("OLLAMA_HOST", "0.0.0.0")
    monkeypatch.setattr(config, "_load_dotenv", lambda: None)
    config.get_settings.cache_clear()
    try:
        assert config.get_settings().ollama_url == "http://127.0.0.1:11434"
    finally:
        config.get_settings.cache_clear()
