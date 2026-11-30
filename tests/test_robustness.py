"""Developer-pass regressions from the triad review (BUG-02 to BUG-07, DEBT-02).

BUG-01 (two tabs) and BUG-04 (full browser storage) live in the browser: see tests/test_ui.py.
Every test here failed on v1.0 and passes on v1.1.
"""

from __future__ import annotations

import asyncio
import io
import json
import math
import socket
import time
from dataclasses import replace

import httpx
import pytest
from defusedxml import ElementTree as SafeET
from docx import Document
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pypdf import PdfReader

import run
from bhai.config import get_settings
from bhai.main import RateLimiter, create_app

from .fake_engines import create_fake_ollama
from .test_api import Server

FORMATS = ("pdf", "docx", "fdx", "txt", "fountain")


def settings(**changes):
    return replace(get_settings(), **{"default_engine": "none", "rate_limit_requests": 1000, **changes})


def post_json(url: str, payload: dict, timeout: float = 60) -> httpx.Response:
    """POST JSON the way a browser's JSON.stringify writes it (lone surrogates as \\ud83d escapes)."""
    return httpx.post(url, content=json.dumps(payload), timeout=timeout,
                      headers={"Content-Type": "application/json"})


@pytest.fixture(scope="module")
def srv():
    with Server(create_fake_ollama()) as fo, Server(create_app(settings(ollama_url=fo.url))) as s:
        yield s


def export(url: str, elements: list[dict], fmt: str, title: str = "Test") -> httpx.Response:
    return post_json(url + "/api/export", {
        "screenplay": {"title_page": {"title": title}, "elements": elements}, "format": fmt})


# ── BUG-02: control characters and lone surrogates in a script ───────────────────────────────────

BAD_TEXT = {
    "form feed (text exported from a PDF)": "Page one.\x0cPage two.",
    "vertical tab (a Word line break)": "One line\x0bthe next",
    "NUL": "a\x00b",
    "U+FFFF": "x￿y",
    "lone surrogate": "half an emoji \ud83d here",
}


@pytest.mark.parametrize("label", list(BAD_TEXT))
@pytest.mark.parametrize("fmt", FORMATS)
def test_bug02_every_format_exports_text_with_control_characters(srv, label, fmt):
    els = [{"type": "heading", "text": "INT. ROOM - DAY"}, {"type": "action", "text": BAD_TEXT[label]},
           {"type": "character", "text": "MEERA"}, {"type": "dialogue", "text": BAD_TEXT[label]}]
    r = export(srv.url, els, fmt, title="Title " + BAD_TEXT[label])
    assert r.status_code == 200, (label, fmt, r.text[:150])
    if fmt == "fdx":
        SafeET.fromstring(r.content)  # valid XML that Final Draft (and B.H.A.I) can open
    elif fmt == "docx":
        Document(io.BytesIO(r.content))
    elif fmt == "pdf":
        assert len(PdfReader(io.BytesIO(r.content)).pages) >= 1


def test_bug02_page_breaks_in_imported_text_become_line_breaks(srv):
    r = httpx.post(srv.url + "/api/import", json={"filename": "s.txt",
                                                  "content": "INT. ROOM - DAY\n\nShe waits.\x0cShe leaves."})
    assert r.status_code == 200
    text = " ".join(e["text"] for e in r.json()["screenplay"]["elements"])
    assert "\x0c" not in text and "She waits." in text and "She leaves." in text


# ── BUG-03: Windows port probe ───────────────────────────────────────────────────────────────────

def test_bug03_a_port_someone_is_listening_on_is_never_reported_free(monkeypatch):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    try:
        # Windows lets a probe socket with SO_REUSEADDR bind a port that is in use; simulate that.
        monkeypatch.setattr(socket.socket, "bind", lambda self, addr: None)
        assert run.port_is_free("127.0.0.1", port) is False
    finally:
        listener.close()


def test_bug03_probe_does_not_use_so_reuseaddr_on_windows(monkeypatch):
    options: list[int] = []

    class Probe(socket.socket):
        def setsockopt(self, level, option, value, *rest):
            options.append(option)

        def bind(self, addr):
            return None

    monkeypatch.setattr(run.os, "name", "nt")
    monkeypatch.setattr(run.socket, "socket", Probe)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free_port = s.getsockname()[1]
    assert run.port_is_free("127.0.0.1", free_port) is True
    assert socket.SO_REUSEADDR not in options


# ── BUG-05: errors that came back as plain text or as "a bug in B.H.A.I" ─────────────────────────

def test_bug05_unexpected_errors_are_json(monkeypatch, srv):
    import bhai.main as main_module

    def broken(_sp):
        raise RuntimeError("simulated bug")

    monkeypatch.setattr(main_module, "stats", broken)
    r = httpx.post(srv.url + "/api/stats", json={"elements": [{"type": "action", "text": "x"}]})
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("application/json")
    assert r.json()["error"]["code"] == "server_error"


def _ollama_that_dies_mid_answer() -> FastAPI:
    app = FastAPI()

    @app.get("/api/version")
    async def version():
        return {"version": "0.12.0"}

    @app.get("/api/tags")
    async def tags():
        return {"models": [{"name": "gemma4:12b", "details": {}}]}

    @app.post("/api/show")
    async def show():
        return {"capabilities": ["completion"]}

    @app.post("/api/chat")
    async def chat():
        async def lines():
            yield json.dumps({"message": {"content": "H: INT. ROOM - DAY\n"}, "done": False}) + "\n"
            await asyncio.sleep(0.05)
            raise RuntimeError("the model process was killed")  # the connection drops mid-body
        return StreamingResponse(lines(), media_type="application/x-ndjson")

    return app


def test_bug05_a_dropped_connection_is_reported_as_a_network_problem():
    with Server(_ollama_that_dies_mid_answer()) as dying:
        app = create_app(settings(ollama_url=dying.url, default_engine="ollama"))
        with Server(app) as s:
            story = "Meera runs to the platform. The train has gone. She sits down and waits for morning. " * 3
            r = httpx.post(s.url + "/api/convert", timeout=30, json={"story": story, "engine": {"provider": "ollama"}})
    events = [json.loads(line) for line in r.text.splitlines() if line.strip()]
    errors = [e for e in events if e["type"] == "error"]
    assert errors and errors[-1]["code"] == "network", errors


# ── BUG-06: the stats line and the PDF disagreed about the page count ───────────────────────────

def test_bug06_page_estimate_matches_the_pdf_for_mixed_script(srv):
    els = [{"type": "heading", "text": "INT. STATION - NIGHT"}]
    for i in range(70):
        els += [{"type": "character", "text": "MEERA"},
                {"type": "dialogue", "text": f"கடைசி ரயில் போயிடுச்சு. நாளைக்கு காலையில வரேன். {i}"}]
    pages = httpx.post(srv.url + "/api/stats", json={"elements": els, "language": "English"}).json()["pages"]
    pdf = PdfReader(io.BytesIO(export(srv.url, els, "pdf").content))
    assert math.ceil(pages) == len(pdf.pages) - 1  # the PDF has a title page first


# ── BUG-07: Fountain round trip lost literal * and _ ──────────────────────────────────────────────

def test_bug07_fountain_round_trip_keeps_asterisks_and_underscores(srv):
    els = [{"type": "heading", "text": "INT. LAB - NIGHT"},
           {"type": "action", "text": "She types rm -rf /* and opens file_name_here, 2 * 3."},
           {"type": "character", "text": "MEERA"},
           {"type": "dialogue", "text": "It's *not* a joke_file."}]
    text = export(srv.url, els, "fountain").text
    back = httpx.post(srv.url + "/api/import", json={"filename": "x.fountain", "content": text}).json()
    assert [(e["type"], e["text"]) for e in back["screenplay"]["elements"]] == [(e["type"], e["text"]) for e in els]


def test_bug07_intraword_underscores_survive_fountain_import(srv):
    r = httpx.post(srv.url + "/api/import", json={"filename": "x.fountain",
                                                  "content": "INT. A - DAY\n\nOpen config_file_name now. *Really.*\n"})
    texts = [e["text"] for e in r.json()["screenplay"]["elements"]]
    assert "Open config_file_name now. Really." in texts


# ── DEBT-02: the rate limiter kept every client it ever saw ──────────────────────────────────────

def test_debt02_rate_limiter_forgets_quiet_clients():
    limiter = RateLimiter(limit=5, window=0.05)
    for i in range(3000):
        limiter.check(f"10.0.{i // 250}.{i % 250}")
    time.sleep(0.1)
    limiter.check("someone-new")
    assert len(limiter.hits) < 100


# ── BUG-08 (found by the property test): Final Draft import dropped * and _ ──────────────────────

def test_bug08_fdx_import_keeps_asterisks_and_underscores(srv):
    els = [{"type": "heading", "text": "INT. LAB - NIGHT"},
           {"type": "action", "text": "The sign reads **WET PAINT** and _do not touch_."},
           {"type": "character", "text": "MEERA"},
           {"type": "dialogue", "text": "A **a**, b_c_d."}]
    fdx = export(srv.url, els, "fdx").text
    back = httpx.post(srv.url + "/api/import", json={"filename": "x.fdx", "content": fdx}).json()
    assert [(e["type"], e["text"]) for e in back["screenplay"]["elements"]] == [(e["type"], e["text"]) for e in els]
