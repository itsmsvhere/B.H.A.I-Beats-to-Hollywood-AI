"""Request hardening for a server that listens on a writer's own computer.

B.H.A.I has no login, so the network is the only gatekeeper. Four small ASGI middlewares:

* ``HostGuard``        refuses requests whose Host header is not this computer. A "DNS rebinding" page
                       points its own domain at 127.0.0.1 and then sends requests that carry that domain
                       as Host. A browser can't put an IP address in Host for someone else's domain, so
                       IP addresses and localhost always pass. It also refuses POSTs from other sites
                       (an Origin header that isn't this server).
* ``LanGate``          lets this computer in. Other devices need the network key that run.py prints when
                       B.H.A.I is started with --host 0.0.0.0; without that flag they are refused.
* ``BodyLimit``        rejects oversized request bodies before they are read into memory.
* ``ResponseHeaders``  tells the browser to refuse framing, sniffing and requests to other sites, and
                       keeps the app's own code from being cached.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
from http.cookies import CookieError, SimpleCookie
from typing import Awaitable, Callable
from urllib.parse import parse_qs, urlsplit

Scope = dict
Message = dict
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
LAN_COOKIE = "bhai_lan"

# Babel (which compiles the JSX in the browser) needs 'unsafe-eval' and creates inline scripts; a
# precompiled bundle would let these two go. connect-src, form-action, base-uri, object-src and
# frame-ancestors are what keep a stored API key from being sent anywhere but this server.
CSP = ("default-src 'self'; script-src 'self' 'unsafe-eval' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

_NO_CACHE_PREFIXES = ("/static/js/", "/static/css/")


def hostname_of(value: str) -> str | None:
    """The lower-case host name in a Host header or an Origin ("[::1]:8000" -> "::1")."""
    try:
        return urlsplit("//" + value.strip()).hostname
    except ValueError:
        return None


def is_own_host(host_header: str, extra: tuple[str, ...] = ()) -> bool:
    if not host_header:
        return True  # HTTP/1.0 clients; a browser always sends Host
    name = hostname_of(host_header)
    if not name:
        return False
    if name == "localhost" or name.endswith(".localhost") or name in extra:
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return any(entry.startswith(".") and name.endswith(entry) for entry in extra)


def is_loopback(client_host: str) -> bool:
    try:
        addr = ipaddress.ip_address(client_host)
    except ValueError:
        return False
    mapped = getattr(addr, "ipv4_mapped", None)
    return addr.is_loopback or bool(mapped and mapped.is_loopback)


def _header(scope: Scope, name: bytes) -> str:
    for key, value in scope.get("headers", []):
        if key == name:
            return value.decode("latin-1")
    return ""


async def _reply(send: Send, status: int, code: str, message: str, hint: str = "",
                 extra_headers: list[tuple[bytes, bytes]] | None = None) -> None:
    body = json.dumps({"error": {"code": code, "message": message, "hint": hint}}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
               (b"connection", b"close"), *(extra_headers or [])]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


async def _reply_page(send: Send, status: int, title: str, text: str) -> None:
    body = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            f"<title>B.H.A.I</title><body style='font:16px system-ui;max-width:34em;margin:12vh auto;"
            f"padding:0 1.2em;line-height:1.5'><h1 style='font-size:1.3em'>{title}</h1><p>{text}</p>").encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"text/html; charset=utf-8"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class HostGuard:
    def __init__(self, app, extra_hosts: tuple[str, ...] = ()):
        self.app = app
        self.extra = tuple(h.lower() for h in extra_hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        host = _header(scope, b"host")
        if not is_own_host(host, self.extra):
            return await _reply(
                send, 421, "bad_host", "This address isn't allowed to reach B.H.A.I.",
                "Open it as http://127.0.0.1:8000 or http://localhost:8000. To use a custom host name, add "
                "it to BHAI_ALLOWED_HOSTS in your .env file.")
        if scope["method"] not in SAFE_METHODS:
            origin = _header(scope, b"origin")
            if origin:
                origin_host = urlsplit(origin).netloc.lower() if origin != "null" else ""
                same = origin_host == host.strip().lower()
                trusted = bool(origin_host) and hostname_of(origin_host) in self.extra
                if not (same or trusted):
                    return await _reply(send, 403, "bad_origin",
                                        "Requests from other websites aren't allowed.",
                                        "B.H.A.I only accepts requests from its own page.")
        await self.app(scope, receive, send)


class LanGate:
    """This computer always gets in. Another device needs the network key (``token``)."""

    MAX_AGE = 30 * 24 * 3600

    def __init__(self, app, token: str = ""):
        self.app = app
        self.token = token

    def _cookie_ok(self, scope: Scope) -> bool:
        raw = _header(scope, b"cookie")
        if not raw:
            return False
        try:
            jar = SimpleCookie(raw)
        except CookieError:
            return False
        morsel = jar.get(LAN_COOKIE)
        return bool(morsel) and hmac.compare_digest(morsel.value.encode(), self.token.encode())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        client = (scope.get("client") or ("", 0))[0]
        if is_loopback(client):
            return await self.app(scope, receive, send)
        wants_page = scope["method"] in ("GET", "HEAD") and "text/html" in _header(scope, b"accept")
        if not self.token:
            if wants_page:
                return await _reply_page(send, 403, "B.H.A.I is only open on its own computer",
                                         "To use it from this device, start B.H.A.I with "
                                         "<code>start.bat --host 0.0.0.0</code> and open the "
                                         "network address it prints.")
            return await _reply(send, 403, "local_only", "B.H.A.I only accepts connections from its own computer.",
                                "Start it with --host 0.0.0.0 to use it from other devices.")
        if self._cookie_ok(scope):
            return await self.app(scope, receive, send)
        key = (parse_qs(scope.get("query_string", b"").decode("latin-1")).get("key") or [""])[0]
        if key and scope["method"] in ("GET", "HEAD") and hmac.compare_digest(key.encode(), self.token.encode()):
            # Remember this device, then drop the key from the address bar (and from the browser history).
            cookie = (f"{LAN_COOKIE}={self.token}; Path=/; Max-Age={self.MAX_AGE}; HttpOnly; "
                      "SameSite=Strict").encode()
            await send({"type": "http.response.start", "status": 303,
                        "headers": [(b"location", (scope.get("path") or "/").encode()), (b"set-cookie", cookie),
                                    (b"content-length", b"0"), (b"cache-control", b"no-store")]})
            return await send({"type": "http.response.body", "body": b""})
        if wants_page:
            return await _reply_page(send, 401, "This device needs the network key",
                                     "Open the <b>On your network</b> address shown in the B.H.A.I window "
                                     "on the computer. It ends in <code>?key=…</code>.")
        await _reply(send, 401, "lan_key_required", "This device needs the network key.",
                     "Open the 'On your network' address shown in the B.H.A.I window; it ends in ?key=…")


class _TooLarge(Exception):
    pass


class BodyLimit:
    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = _header(scope, b"content-length")
        if declared.isdigit() and int(declared) > self.max_bytes:
            return await self._refuse(send)

        received = 0
        refused = False
        started = False

        async def counting_receive() -> Message:
            nonlocal received, refused
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    refused = True
                    raise _TooLarge
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started
            if refused:
                return  # whatever the app tried to say is replaced by our 413
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except _TooLarge:
            pass
        if refused and not started:
            await self._refuse(send)

    async def _refuse(self, send: Send) -> None:
        mb = self.max_bytes / 1_000_000
        await _reply(send, 413, "too_large", f"That request is too large (the limit is {mb:g} MB).",
                     "Send a shorter text or script.")


class ResponseHeaders:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        app_code = path == "/" or path.startswith(_NO_CACHE_PREFIXES) or path.endswith(".html")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                drop = {b"x-content-type-options", b"x-frame-options", b"referrer-policy",
                        b"content-security-policy", b"permissions-policy"}
                if app_code:
                    drop.add(b"cache-control")
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() not in drop]
                headers += [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                            (b"referrer-policy", b"no-referrer"),
                            (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                            (b"content-security-policy", CSP.encode())]
                if app_code:
                    headers.append((b"cache-control", b"no-cache"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
