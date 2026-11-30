#!/usr/bin/env python3
"""Start B.H.A.I and open it in your browser.

    python run.py                  # http://127.0.0.1:8000 (or the next free port)
    python run.py --port 9000
    python run.py --host 0.0.0.0   # let other devices on your network open it
    python run.py --no-browser
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

if sys.version_info < (3, 10):
    sys.exit("B.H.A.I needs Python 3.10 or newer. You have " + sys.version.split()[0] + ".")


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def port_is_free(host: str, port: int) -> bool:
    """True when nothing is listening on the port and B.H.A.I may bind it.

    First asks whether anything answers there. Then tries to bind: on Windows with
    SO_EXCLUSIVEADDRUSE, because SO_REUSEADDR there lets a socket bind a port that another
    program is already listening on, which made a busy port look free.
    """
    probe = "127.0.0.1" if host in ("0.0.0.0", "") else ("::1" if host == "::" else host)
    try:
        with socket.create_connection((probe, port), timeout=0.3):
            return False  # something is already serving there
    except OSError:
        pass
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as s:
        if os.name == "nt":
            s.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # ignore connections still in TIME_WAIT
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def security_notes(host: str, has_server_keys: bool) -> list[str]:
    """What to tell the person when B.H.A.I listens on the network instead of this computer only."""
    if host in LOOPBACK_HOSTS:
        return []
    notes = ["Anyone on your network who has this address, key included, can use B.H.A.I on this computer.",
             "Share it only on networks you trust. Pages travel unencrypted, so paste API keys on this "
             "computer rather than on other devices."]
    if has_server_keys:
        notes.append("Their AI requests use the API keys in your .env file and count against your quota.")
    return notes


def pick_port(host: str, preferred: int) -> int:
    for port in range(preferred, preferred + 25):
        if port_is_free(host, port):
            return port
    with socket.socket() as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def lan_address() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def running_bhai(url: str) -> bool:
    """True when a B.H.A.I server already answers at this address."""
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=1.5) as response:
            return json.loads(response.read().decode("utf-8")).get("app") == "B.H.A.I"
    except (OSError, ValueError):
        return False


def open_when_ready(url: str) -> None:
    for _ in range(80):
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=1):
                webbrowser.open(url)
                return
        except OSError:
            time.sleep(0.25)


REQUIRED = (("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("httpx", "httpx"), ("pydantic", "pydantic"),
            ("docx", "python-docx"), ("fpdf", "fpdf2"), ("fontTools", "fonttools"), ("defusedxml", "defusedxml"))


def check_dependencies() -> None:
    import importlib.util

    missing = [package for module, package in REQUIRED if importlib.util.find_spec(module) is None]
    if missing:
        sys.exit("\n  Missing packages: " + ", ".join(missing) + "\n"
                 "  Double-click start.bat (Windows) or run ./start.sh (macOS/Linux) and it installs them.\n"
                 "  Or install them yourself:  python -m pip install -r requirements.txt\n")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):  # never crash on a console that can't print "→"
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    check_dependencies()

    from bhai import APP_NAME, __version__
    from bhai.config import get_settings

    settings = get_settings()
    ap = argparse.ArgumentParser(description=f"{APP_NAME} {__version__}")
    ap.add_argument("--host", default=settings.host, help="address to listen on (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=settings.port, help="port (default 8000)")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser")
    ap.add_argument("--reload", action="store_true", help="restart on code changes (development)")
    args = ap.parse_args()

    local = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    if not port_is_free(args.host, args.port) and running_bhai(f"http://{local}:{args.port}"):
        # Started twice: reuse the running copy so scripts stay at the same address.
        url = f"http://{local}:{args.port}"
        print(f"\n  {APP_NAME} is already running at {url}. Opening it in your browser.\n")
        if not args.no_browser:
            webbrowser.open(url)
        return

    port = pick_port(args.host, args.port)
    url = f"http://{local}:{port}"
    lan_mode = args.host not in LOOPBACK_HOSTS
    if lan_mode:
        # Other devices need this key; the server reads it from the environment (reload workers too).
        os.environ["BHAI_LAN_TOKEN"] = os.environ.get("BHAI_LAN_TOKEN") or secrets.token_urlsafe(12)
        get_settings.cache_clear()
        settings = get_settings()

    print()
    print(f"  {APP_NAME} {__version__} · Story → Screenplay")
    print(f"  Open {url} in your browser.")
    if port != args.port:
        print(f"  (Port {args.port} is busy. Scripts are saved per address, so ones written at")
        print(f"  http://{local}:{args.port} show up there again once that port is free.)")
    if lan_mode:
        lan = lan_address() if args.host in ("0.0.0.0", "::") else args.host
        if lan:
            print(f"  On your network: http://{lan}:{port}/?key={settings.lan_token}")
        for note in security_notes(args.host, bool(settings.gemini_api_key or settings.groq_api_key)):
            print(f"  ! {note}")
    print(f"  AI: Ollama at {settings.ollama_url}, or add a free Gemini/Groq key in Settings.")
    print("  Keep this window open while you write. Press Ctrl+C to stop.")
    print()

    if not args.no_browser:
        threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()

    import uvicorn

    uvicorn.run("bhai.main:app", host=args.host, port=port, reload=args.reload,
                log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
