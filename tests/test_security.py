"""Hacker-pass regressions from the triad review (VULN-01 to VULN-11).

Each test was run against v1.0 and failed there, then passed on v1.1. The tests talk to a real server over
HTTP, so they exercise the same middleware stack a browser hits. New settings are applied with
``settings(**changes)``, which skips fields an older Settings class doesn't have: on v1.0 the server then
runs without the protection and the assertion, not the fixture, fails.
"""

from __future__ import annotations

import asyncio
import socket
import threading
import time
from dataclasses import fields, replace

import httpx
import pytest
import uvicorn

from bhai.config import get_settings
from bhai.main import create_app
from bhai.models import EngineConfig

from .fake_engines import create_fake_cloud, create_fake_ollama
from .test_api import Server

SCENE = {"type": "action", "text": "Rain on the platform."}


def settings(**changes):
    base = replace(get_settings(), default_engine="none", rate_limit_requests=1000)
    known = {f.name for f in fields(base)}
    return replace(base, **{k: v for k, v in changes.items() if k in known})


@pytest.fixture(scope="module")
def fake_ollama():
    with Server(create_fake_ollama()) as srv:
        yield srv


@pytest.fixture(scope="module")
def srv(fake_ollama):
    app = create_app(settings(ollama_url=fake_ollama.url, allowed_hosts=("mypc.local",),
                              max_body_bytes=400_000, max_parse_chars=100_000, max_elements=50))
    with Server(app) as s:
        yield s


def fresh_server(fake_ollama, **changes) -> Server:
    """A server of its own, for tests that may leave it busy (a regex running for seconds on v1.0)."""
    return Server(create_app(settings(ollama_url=fake_ollama.url, **changes)))


# ── VULN-01: DNS rebinding ────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("host", ["attacker.example", "attacker.example:8000", "127.0.0.1.attacker.example",
                                  "localhost.attacker.example", "evil.com:80"])
def test_vuln01_foreign_host_header_is_refused(srv, host):
    for path in ("/api/health", "/api/config", "/"):
        r = httpx.get(srv.url + path, headers={"Host": host})
        assert r.status_code == 421, (path, r.status_code)
        assert r.json()["error"]["code"] == "bad_host"


@pytest.mark.parametrize("host", ["localhost", "localhost:8000", "127.0.0.1:8123", "[::1]:8000",
                                  "192.168.1.20:8000", "10.0.0.7", "app.localhost:8000", "mypc.local:8000"])
def test_vuln01_own_addresses_still_work(srv, host):
    assert httpx.get(srv.url + "/api/health", headers={"Host": host}).status_code == 200


# ── VULN-02: cross-site requests, clickjacking, no CSP ────────────────────────────────────────────

def test_vuln02_cross_origin_post_is_refused_but_same_origin_works(srv):
    body = {"text": "INT. ROOM - DAY\n\nA man waits."}
    evil = httpx.post(srv.url + "/api/parse", json=body, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403 and evil.json()["error"]["code"] == "bad_origin"
    assert httpx.post(srv.url + "/api/parse", json=body, headers={"Origin": "null"}).status_code == 403
    assert httpx.post(srv.url + "/api/parse", json=body, headers={"Origin": srv.url}).status_code == 200
    assert httpx.post(srv.url + "/api/parse", json=body).status_code == 200  # curl and scripts send no Origin


@pytest.mark.parametrize("path", ["/", "/api/health", "/static/js/core.jsx", "/api/docs"])
def test_vuln02_browser_hardening_headers(srv, path):
    h = httpx.get(srv.url + path).headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"
    csp = h["content-security-policy"]
    for part in ("default-src 'self'", "connect-src 'self'", "frame-ancestors 'none'", "object-src 'none'",
                 "base-uri 'none'", "form-action 'self'"):
        assert part in csp, part


def test_vuln02_app_code_is_not_cached(srv):
    for path in ("/", "/static/js/core.jsx", "/static/css/app.css"):
        assert httpx.get(srv.url + path).headers["cache-control"] == "no-cache", path


# ── VULN-03: LAN mode needs a key ─────────────────────────────────────────────────────────────────

def _lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


class LanServer(Server):
    """Listens on every interface; requests sent to the LAN address arrive from a non-loopback client."""

    def __init__(self, app):
        super().__init__(app)
        self.server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=self.port, log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)


LAN_IP = _lan_ip()
needs_lan = pytest.mark.skipif(LAN_IP is None, reason="this machine has no non-loopback IPv4 address")


@needs_lan
def test_vuln03_other_devices_are_refused_without_network_mode(fake_ollama):
    with LanServer(create_app(settings(ollama_url=fake_ollama.url))) as s:
        url = f"http://{LAN_IP}:{s.port}"
        assert httpx.get(f"http://127.0.0.1:{s.port}/api/health").status_code == 200  # this computer
        r = httpx.get(url + "/api/health")
        assert r.status_code == 403 and r.json()["error"]["code"] == "local_only"
        assert httpx.post(url + "/api/ollama/pull", json={"model": "gemma4:12b"}).status_code == 403


@needs_lan
def test_vuln03_network_key_lets_a_device_in(fake_ollama):
    with LanServer(create_app(settings(ollama_url=fake_ollama.url, lan_token="k3y-for-tests"))) as s:
        url = f"http://{LAN_IP}:{s.port}"
        assert httpx.get(url + "/api/health").status_code == 401
        page = httpx.get(url + "/", headers={"Accept": "text/html"})
        assert page.status_code == 401 and "network key" in page.text
        assert httpx.get(url + "/?key=wrong").status_code == 401
        first = httpx.get(url + "/?key=k3y-for-tests")
        assert first.status_code == 303 and first.headers["location"] == "/"
        cookie = first.headers["set-cookie"]
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
        with httpx.Client(cookies=first.cookies) as device:
            assert device.get(url + "/api/health").status_code == 200
            assert device.post(url + "/api/parse", json={"text": "A: Hello."}).status_code == 200


def test_vuln03_lan_startup_warns_about_keys_and_quota():
    import run
    notes = getattr(run, "security_notes", None)
    assert notes is not None, "run.py prints no warning when it listens on the network"
    assert notes("127.0.0.1", has_server_keys=True) == []
    assert any("anyone on your network" in line.lower() for line in notes("0.0.0.0", has_server_keys=False))
    assert any("api key" in line.lower() and "quota" in line.lower() for line in notes("0.0.0.0", has_server_keys=True))


# ── VULN-04: Ollama pulls from other registries ───────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["evil.example/ns/model:latest", "hf.co/user/repo:Q4_K_M", "../../x",
                                  "http://169.254.169.254/", "x\r\ny", "a" * 300, "a b", "-rf", "",
                                  "127.0.0.1:5000/m", "a/b/c"])
def test_vuln04_pull_refuses_names_outside_the_library(srv, name):
    r = httpx.post(srv.url + "/api/ollama/pull", json={"model": name})
    assert r.status_code == 422, r.text[:200]
    assert r.json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize("name", ["gemma4:12b", "gemma4:e4b", "llama3.2:3b", "qwen3:8b-q4_K_M", "library/gemma4"])
def test_vuln04_pull_still_accepts_library_models(srv, name):
    r = httpx.post(srv.url + "/api/ollama/pull", json={"model": name}, timeout=20)
    assert r.status_code == 200 and '"done"' in r.text


# ── VULN-05: model id spliced into the Gemini URL path ───────────────────────────────────────────

@pytest.fixture()
def gemini_fake(monkeypatch):
    seen: list[str] = []
    cloud = create_fake_cloud()

    @cloud.middleware("http")
    async def record(request, call_next):
        seen.append(request.url.path)
        return await call_next(request)

    with Server(cloud) as c:
        from bhai.ai import cloud as cloud_module
        monkeypatch.setattr(cloud_module, "GEMINI_BASE", c.url + "/v1beta")
        yield seen


@pytest.mark.parametrize("model", ["../../files", "gemini-3-flash:streamGenerateContent?alt=json#", "x/../../cachedContents"])
def test_vuln05_model_id_cannot_change_the_url_path(fake_ollama, gemini_fake, model):
    with fresh_server(fake_ollama) as s:
        r = httpx.post(s.url + "/api/engines/test", timeout=20, json={
            "engine": {"provider": "gemini", "keys": {"gemini": "good-gemini"}, "models": {"gemini": model}}})
    assert r.status_code == 422, r.text[:200]
    assert all(p.startswith("/v1beta/models") for p in gemini_fake), gemini_fake


def test_vuln05_normal_gemini_model_still_works(fake_ollama, gemini_fake):
    with fresh_server(fake_ollama) as s:
        r = httpx.post(s.url + "/api/engines/test", timeout=20, json={
            "engine": {"provider": "gemini", "keys": {"gemini": "good-gemini"}, "models": {"gemini": "gemini-3-flash"}}})
    assert r.status_code == 200 and r.json()["ok"]


# ── VULN-06: API keys ────────────────────────────────────────────────────────────────────────────

def test_vuln06_cloud_client_never_follows_redirects(fake_ollama):
    app = create_app(settings(ollama_url=fake_ollama.url))
    with Server(app):
        assert app.state.registry.client.follow_redirects is False


@pytest.mark.parametrize("key", ["a\r\nX-Injected: 1", "a b", "k" * 600, "tab\tkey", "ключ"])
def test_vuln06_malformed_keys_count_as_missing(key):
    assert EngineConfig(keys={"gemini": key}).key_for("gemini") == ""


def test_vuln06_normal_key_is_kept():
    assert EngineConfig(keys={"gemini": "  AIzaSyD-abc_123  "}).key_for("gemini") == "AIzaSyD-abc_123"


def test_vuln06_header_breaking_key_is_a_clean_error_not_a_crash(srv):
    r = httpx.post(srv.url + "/api/engines/models", json={"provider": "gemini", "api_key": "AIza\r\nX-Evil: 1"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "missing_key"


# ── VULN-07: regex blow-ups that froze the whole server ──────────────────────────────────────────

def _quick(s: Server, path: str, body: dict, budget: float) -> httpx.Response:
    try:
        return httpx.post(s.url + path, json=body, timeout=budget)
    except httpx.TimeoutException:
        pytest.fail(f"{path} took longer than {budget}s (super-linear parsing)")


def test_vuln07_paste_with_unclosed_emphasis_is_fast(fake_ollama):
    with fresh_server(fake_ollama) as s:
        started = time.monotonic()
        r = _quick(s, "/api/parse", {"text": " *a" * 20_000}, budget=4)
        assert r.status_code == 200 and time.monotonic() - started < 2


@pytest.mark.parametrize("content", ["/*a" * 20_000, "[[" * 20_000, "INT. A - DAY\n\n" + " *a" * 8_000,
                                     "INT. A - DAY\n\n" + " _a" * 8_000])
def test_vuln07_crafted_fountain_imports_are_fast(fake_ollama, content):
    with fresh_server(fake_ollama) as s:
        r = _quick(s, "/api/import", {"filename": "x.fountain", "content": content}, budget=4)
        assert r.status_code in (200, 400)


def test_vuln07_heavy_parse_does_not_freeze_other_requests(fake_ollama):
    with fresh_server(fake_ollama, max_parse_chars=6_000_000, max_body_bytes=12_000_000) as s:
        heavy = "A: hello world\n" * 240_000  # three to four seconds of honest parsing
        took: list[float] = []

        def paste():
            t0 = time.monotonic()
            httpx.post(s.url + "/api/parse", json={"text": heavy}, timeout=120)
            took.append(time.monotonic() - t0)

        worker = threading.Thread(target=paste)
        worker.start()
        time.sleep(0.3)
        started = time.monotonic()
        assert httpx.get(s.url + "/api/health", timeout=30).status_code == 200
        waited = time.monotonic() - started
        worker.join()
        # Blocked, the health check would wait for the rest of the parse (seconds); free, it answers at once.
        assert waited < min(1.0, took[0] / 3), f"a health check waited {waited:.2f}s behind a {took[0]:.1f}s parse"


# ── VULN-08: request sizes ───────────────────────────────────────────────────────────────────────

def test_vuln08_oversized_body_is_refused_early(srv):
    r = httpx.post(srv.url + "/api/parse", json={"text": "x" * 600_000})
    assert r.status_code == 413 and r.json()["error"]["code"] == "too_large"


def test_vuln08_oversized_chunked_body_is_refused(srv):
    def chunks():
        for _ in range(100):
            yield b"x" * 10_000  # no Content-Length: a 1 MB chunked upload
    r = httpx.post(srv.url + "/api/parse", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_vuln08_paste_has_its_own_limit(srv):
    assert httpx.post(srv.url + "/api/parse", json={"text": "a" * 150_000}).status_code == 413


@pytest.mark.parametrize("path, body", [
    ("/api/stats", {"elements": [SCENE] * 51}),
    ("/api/export", {"screenplay": {"elements": [SCENE] * 51}, "format": "txt"}),
    ("/api/translate", {"elements": [SCENE] * 51, "target_language": "Tamil"}),
    ("/api/assist", {"action": "rewrite", "target": [SCENE] * 30, "before": [SCENE] * 30}),
])
def test_vuln08_too_many_elements_is_refused(srv, path, body):
    r = httpx.post(srv.url + path, json=body)
    assert r.status_code == 413 and r.json()["error"]["code"] == "too_large", (path, r.text[:120])


def test_vuln08_element_limit_leaves_normal_scripts_alone(srv):
    assert httpx.post(srv.url + "/api/stats", json={"elements": [SCENE] * 50}).status_code == 200


def test_vuln08_assist_refuses_a_scene_longer_than_a_story(srv):
    long_scene = [{"type": "action", "text": "x" * 41_000}]
    r = httpx.post(srv.url + "/api/assist", json={"action": "rewrite", "target": long_scene})
    assert r.status_code == 413


def test_vuln08_free_text_fields_are_bounded(srv):
    r = httpx.post(srv.url + "/api/assist", json={"action": "custom", "instruction": "x" * 5_000, "target": [SCENE]})
    assert r.status_code == 422


# ── VULN-09: crafted Final Draft files ───────────────────────────────────────────────────────────

def import_fdx(url: str, xml: str) -> httpx.Response:
    return httpx.post(url + "/api/import", json={"filename": "a.fdx", "content": xml}, timeout=60)


@pytest.mark.parametrize("payload", [
    '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
    '<FinalDraft><Content><Paragraph Type="Action"><Text>&x;</Text></Paragraph></Content></FinalDraft>',
    '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
    '<FinalDraft><Content><Paragraph Type="Action"><Text>&b;</Text></Paragraph></Content></FinalDraft>',
])
def test_vuln09_entity_attacks_get_a_friendly_refusal(srv, payload):
    r = import_fdx(srv.url, payload)
    assert r.status_code == 400
    message = r.json()["error"]["message"]
    assert "root:" not in message and "EntitiesForbidden" not in message
    assert "unsafe" in message.lower()


def test_vuln09_deep_dual_dialogue_is_not_a_crash(srv):
    xml = ('<FinalDraft><Content>' + '<Paragraph Type="Action"><DualDialogue>' * 3000
           + '</DualDialogue></Paragraph>' * 3000 + '</Content></FinalDraft>')
    r = import_fdx(srv.url, xml)
    assert r.status_code in (200, 400) and r.headers["content-type"].startswith("application/json")


def test_vuln09_extremely_deep_xml_still_gets_a_clean_answer(fake_ollama):
    xml = "<FinalDraft><Content>" + "<a>" * 150_000 + "</a>" * 150_000 + "</Content></FinalDraft>"
    with fresh_server(fake_ollama) as s:
        r = import_fdx(s.url, xml)
    assert r.status_code == 400 and r.json()["error"]["code"] == "unreadable"


# ── VULN-10: API docs pulled code from a CDN into the app's origin ───────────────────────────────

def test_vuln10_api_docs_load_only_local_code(srv):
    page = httpx.get(srv.url + "/api/docs")
    assert page.status_code == 200
    assert "cdn.jsdelivr.net" not in page.text and "unpkg.com" not in page.text
    assert "/static/vendor/swagger-ui/swagger-ui-bundle.js" in page.text
    js = httpx.get(srv.url + "/static/vendor/swagger-ui/swagger-ui-bundle.js")
    assert js.status_code == 200 and len(js.content) > 100_000


# ── VULN-11: download names ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("title, fallback", [("ßßß", "screenplay.txt"), ("கடைசி ரயில்", "screenplay.txt"),
                                             ("Café Noir", "Cafe Noir.txt")])
def test_vuln11_ascii_fallback_name_is_never_a_hidden_file(srv, title, fallback):
    r = httpx.post(srv.url + "/api/export", json={
        "screenplay": {"title_page": {"title": title}, "elements": [SCENE]}, "format": "txt"})
    disposition = r.headers["content-disposition"]
    assert f'filename="{fallback}"' in disposition
    assert "filename*=UTF-8''" in disposition


def test_vuln11_bidi_override_cannot_disguise_the_name(srv):
    r = httpx.post(srv.url + "/api/export", json={
        "screenplay": {"title_page": {"title": "invoice‮fdp.exe"}, "elements": [SCENE]}, "format": "pdf"})
    assert "%E2%80%AE" not in r.headers["content-disposition"]  # U+202E RIGHT-TO-LEFT OVERRIDE
    assert r.headers["x-filename"].endswith(".pdf")
