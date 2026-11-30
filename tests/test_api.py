"""End-to-end API tests over real HTTP, with fake engine servers."""

from __future__ import annotations

import json
import socket
import threading
import time
from dataclasses import replace

import httpx
import pytest
import uvicorn

import bhai.ai.cloud as cloud
from bhai.config import get_settings
from bhai.main import create_app

from .fake_engines import create_fake_cloud, create_fake_ollama

SAMPLE = ("The flat hadn't changed. Sharmili closed the door behind her and didn't switch on the light. "
          "She walked Marine Drive at dusk. At Gokul's Bar a young man named Faizal snapped his fingers at "
          "the bartender. \"Leave her,\" Sharmili said. Two words. Not loud. They carried anyway.")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, app):
        self.port = _free_port()
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port,
                                                    log_level="warning", lifespan="on"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        for _ in range(200):
            if self.server.started:
                return self
            time.sleep(0.02)
        raise RuntimeError("server didn't start")

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(5)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


@pytest.fixture(scope="module")
def fake_ollama():
    app = create_fake_ollama()
    with Server(app) as srv:
        srv.app = app
        yield srv


@pytest.fixture(scope="module")
def fake_cloud():
    app = create_fake_cloud()
    with Server(app) as srv:
        cloud.GEMINI_BASE = f"{srv.url}/v1beta"
        cloud.GROQ_BASE = f"{srv.url}/openai/v1"
        yield srv


@pytest.fixture(scope="module")
def bhai(fake_ollama, fake_cloud):
    settings = replace(get_settings(), ollama_url=fake_ollama.url, gemini_api_key="", groq_api_key="",
                       default_engine="auto", max_story_chars=60000, rate_limit_requests=1000)
    with Server(create_app(settings)) as srv:
        yield srv


@pytest.fixture(scope="module")
def bhai_no_ollama(fake_cloud):
    settings = replace(get_settings(), ollama_url=f"http://127.0.0.1:{_free_port()}", gemini_api_key="",
                       groq_api_key="", default_engine="auto", rate_limit_requests=1000)
    with Server(create_app(settings)) as srv:
        yield srv


def stream(url: str, path: str, body: dict) -> list[dict]:
    events = []
    with httpx.stream("POST", url + path, json=body, timeout=30) as r:
        assert r.status_code == 200, r.read()
        assert r.headers["content-type"].startswith("application/x-ndjson")
        for line in r.iter_lines():
            if line.strip():
                events.append(json.loads(line))
    return events


def elements(events):
    return [e["element"] for e in events if e["type"] == "element"]


def test_health_config_and_index(bhai):
    assert httpx.get(bhai.url + "/api/health").json()["status"] == "ok"
    cfg = httpx.get(bhai.url + "/api/config").json()
    assert [lang["code"] for lang in cfg["languages"]][:3] == ["English", "Tamil", "Hindi"]
    assert len(cfg["languages"]) == 11
    page = httpx.get(bhai.url + "/")
    assert page.status_code == 200 and "B.H.A.I" in page.text


def test_engine_status_prefers_local_ollama(bhai):
    status = httpx.post(bhai.url + "/api/engines/status", json={"engine": {}}).json()
    assert status["ollama"]["available"] and status["ollama"]["version"] == "0.21.0"
    assert status["selected"]["provider"] == "ollama" and status["selected"]["model"] == "gemma4:12b"


def test_convert_streams_elements_and_strips_thought_block(bhai, fake_ollama):
    events = stream(bhai.url, "/api/convert", {"story": SAMPLE, "language": "English"})
    types = [e["type"] for e in events]
    assert types[0] == "start" and types[-1] == "done"
    assert "partial" in types
    els = elements(events)
    assert els[0] == {"type": "heading", "text": "INT. SHARMILI'S FLAT - NIGHT"}
    assert all("channel" not in e["text"] for e in els)
    assert {"type": "parenthetical", "text": "(smiling, not kindly)"} in els
    done = events[-1]
    assert done["scenes"] == 3 and done["characters"] == ["SHARMILI", "FAIZAL"]
    sent = fake_ollama.app.state.calls[-1]
    assert sent["think"] is False and sent["options"]["num_ctx"] == 8192


def test_long_story_is_chunked_and_overlap_removed(bhai):
    story = "\n\n".join([SAMPLE] * 46)  # ~12.6k characters → three parts
    events = stream(bhai.url, "/api/convert", {"story": story})
    start = events[0]
    assert start["parts"] >= 3
    els = elements(events)
    # each continuation restates the last two lines it was shown; those must be dropped
    texts = [e["text"] for e in els]
    assert [t for t in texts if t.startswith("Rain.")] == [f"Rain. The neon sign flickers. Part {n}."
                                                           for n in range(2, start["parts"] + 1)]
    assert texts.count("CUT TO:") == 1
    assert texts.count("She lifts her glass. Drinks. Doesn't watch him leave.") == start["parts"] - 1
    assert texts.count("EXT. GOKUL'S BAR - LATER") == start["parts"] - 1


def test_convert_non_streaming(bhai):
    r = httpx.post(bhai.url + "/api/convert", json={"story": SAMPLE, "stream": False, "title": "Leave Her"},
                   timeout=30)
    body = r.json()
    assert body["status"] == "success" and body["screenplay"]["elements"][0]["type"] == "heading"
    assert body["stats"]["pages"] > 0


@pytest.mark.parametrize("story,code", [("too short", "too_short"), ("a" * 300, "gibberish"),
                                        ("", "empty")])
def test_convert_validation(bhai, story, code):
    r = httpx.post(bhai.url + "/api/convert", json={"story": story})
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_assist_continue_and_ideas(bhai):
    target = [{"type": "heading", "text": "INT. GOKUL'S BAR - NIGHT"},
              {"type": "character", "text": "SHARMILI"}, {"type": "dialogue", "text": "Leave her."}]
    els = elements(stream(bhai.url, "/api/assist", {"action": "continue", "target": target}))
    assert els == [{"type": "character", "text": "SHARMILI"}, {"type": "dialogue", "text": "Still here."},
                   {"type": "action", "text": "The fan turns slowly overhead."}]
    ideas = [e for e in stream(bhai.url, "/api/assist", {"action": "ideas", "target": target})
             if e["type"] == "idea"]
    assert len(ideas) == 3 and ideas[0]["text"].startswith("Faizal waits")


def test_translate_keeps_structure(bhai):
    src = [{"type": "heading", "text": "INT. BAR - NIGHT"}, {"type": "character", "text": "TOM"},
           {"type": "dialogue", "text": "Go."}, {"type": "action", "text": ""}]
    events = stream(bhai.url, "/api/translate", {"elements": src, "target_language": "Tamil"})
    out = [(e["index"], e["element"]) for e in events if e["type"] == "element"]
    assert [i for i, _ in out] == [0, 1, 2]
    assert out[2][1] == {"type": "dialogue", "text": "[ta] Go."}


def test_export_and_import_roundtrip(bhai):
    sp = {"title_page": {"title": "கடைசி ரயில்", "author": "V"}, "language": "Tamil",
          "elements": [{"type": "heading", "text": "EXT. நடைமேடை - NIGHT"},
                       {"type": "character", "text": "மீரா"}, {"type": "dialogue", "text": "இல்ல."}]}
    for fmt, mime in [("pdf", "application/pdf"), ("docx", "officedocument"), ("fdx", "xml"),
                      ("txt", "text/plain"), ("fountain", "text/plain")]:
        r = httpx.post(bhai.url + "/api/export", json={"screenplay": sp, "format": fmt}, timeout=60)
        assert r.status_code == 200 and mime in r.headers["content-type"]
        assert "filename*=UTF-8''" in r.headers["content-disposition"]
        if fmt in ("fdx", "fountain"):
            back = httpx.post(bhai.url + "/api/import", json={"filename": f"x.{fmt}", "content": r.text}).json()
            assert [e["type"] for e in back["screenplay"]["elements"]] == ["heading", "character", "dialogue"]
    r = httpx.post(bhai.url + "/api/export", json={"screenplay": {"elements": []}, "format": "pdf"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "empty"


def test_parse_endpoint(bhai):
    r = httpx.post(bhai.url + "/api/parse", json={"text": "INT. A - DAY\n\nTOM\nHi.\n"}).json()
    assert [e["type"] for e in r["elements"]] == ["heading", "character", "dialogue"]


def test_ollama_pull(bhai):
    events = stream(bhai.url, "/api/ollama/pull", {"model": "gemma4:e4b"})
    assert events[-1] == {"type": "done", "model": "gemma4:e4b"}
    assert any(e.get("total") == 100 for e in events)
    models = httpx.post(bhai.url + "/api/engines/models", json={"provider": "ollama"}).json()["models"]
    assert "gemma4:e4b" in [m["name"] for m in models]
    assert "nomic-embed-text:latest" not in [m["name"] for m in models]


def test_explicit_missing_ollama_model(bhai):
    r = httpx.post(bhai.url + "/api/convert",
                   json={"story": SAMPLE, "engine": {"provider": "ollama", "models": {"ollama": "llama9:70b"}}})
    assert r.status_code == 503 and r.json()["error"]["code"] == "model_missing"


def test_no_engine_when_ollama_is_off_and_no_keys(bhai_no_ollama):
    r = httpx.post(bhai_no_ollama.url + "/api/convert", json={"story": SAMPLE})
    assert r.status_code == 503 and r.json()["error"]["code"] == "no_engine"
    r = httpx.post(bhai_no_ollama.url + "/api/convert", json={"story": SAMPLE, "engine": {"provider": "ollama"}})
    assert r.json()["error"]["code"] == "engine_unreachable"


def test_gemini_with_user_key(bhai_no_ollama):
    models = httpx.post(bhai_no_ollama.url + "/api/engines/models",
                        json={"provider": "gemini", "api_key": "good-gemini"}).json()["models"]
    assert models[0]["name"] == "gemini-3-flash"
    assert "text-embedding-004" not in [m["name"] for m in models]
    events = stream(bhai_no_ollama.url, "/api/convert",
                    {"story": SAMPLE, "engine": {"provider": "auto", "keys": {"gemini": "good-gemini"}}})
    assert events[0]["engine"]["provider"] == "gemini" and events[0]["engine"]["model"] == "gemini-3-flash"
    els = elements(events)
    assert els[0]["text"] == "INT. SHARMILI'S FLAT - NIGHT"
    assert not any("Planning" in e["text"] for e in els)  # thought parts are skipped
    bad = httpx.post(bhai_no_ollama.url + "/api/engines/models", json={"provider": "gemini", "api_key": "nope"})
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "auth_failed"


def test_groq_retries_after_rate_limit(bhai_no_ollama):
    events = stream(bhai_no_ollama.url, "/api/convert",
                    {"story": SAMPLE, "engine": {"provider": "groq", "keys": {"groq": "good-groq"}}})
    assert events[0]["engine"]["model"] == "openai/gpt-oss-120b"
    waits = [e for e in events if e["type"] == "wait"]
    assert len(waits) == 1 and waits[0]["seconds"] >= 0.3
    assert events[-1]["type"] == "done"
    assert not any("hmm" in e["text"] for e in elements(events))  # <think> removed
