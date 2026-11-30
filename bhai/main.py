"""The B.H.A.I web server: the API plus the browser app.

Run with:  python run.py     (or: uvicorn bhai.main:app)
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from contextlib import aclosing, asynccontextmanager
from typing import AsyncIterator
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import APP_NAME, __version__
from .ai import EngineError, EngineRegistry, GenParams
from .ai.base import KEY_URLS
from .ai.ollama import RECOMMENDED_MODELS, ollama_pull
from .config import Settings, get_settings
from .exporters import ascii_filename, export, stats
from .importers import import_document
from .languages import CHARACTER_EXTENSIONS, EN_SLUGS, LANGUAGES, SHOTS, get_language
from .models import (AssistRequest, ConvertRequest, ELEMENT_TYPES, Element, ExportRequest, ImportRequest,
                     ModelsRequest, ParseRequest, PullRequest, Screenplay, TestRequest, TranslateRequest)
from .parser import characters_in, parse_text
from .paths import FONTS_DIR, WEB_DIR
from .pipelines import assist_events, convert_events, translate_events
from .security import BodyLimit, HostGuard, LanGate, ResponseHeaders
from .validation import check_story

log = logging.getLogger("bhai")


class RateLimiter:
    """A small sliding-window limiter, per client address. Forgets clients that have gone quiet."""

    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self.hits: dict[str, deque] = {}
        self._pruned = time.monotonic()

    def check(self, key: str) -> float | None:
        """Seconds to wait, or None if the request may go ahead."""
        now = time.monotonic()
        if now - self._pruned > self.window:
            self.hits = {k: q for k, q in self.hits.items() if q and now - q[-1] <= self.window}
            self._pruned = now
        q = self.hits.setdefault(key, deque())
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return self.window - (now - q[0])
        q.append(now)
        return None


def too_large(message: str, hint: str = "") -> EngineError:
    return EngineError("too_large", message, hint=hint, status=413)


def _error(exc: EngineError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"error": exc.to_dict()})


def _ndjson(events: AsyncIterator[dict]) -> StreamingResponse:
    async def body() -> AsyncIterator[bytes]:
        try:
            async for event in events:
                yield (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
        except EngineError as exc:
            yield (json.dumps({"type": "error", **exc.to_dict()}, ensure_ascii=False) + "\n").encode()
        except asyncio.CancelledError:  # the browser pressed Stop or closed the tab
            raise
        except Exception:  # noqa: BLE001 - report any bug to the UI instead of a broken stream
            log.exception("Stream failed")
            yield (json.dumps({"type": "error", "code": "server_error",
                               "message": "Something went wrong inside B.H.A.I.",
                               "hint": "Try again. If it keeps happening, check the terminal window "
                                       "for details."}) + "\n").encode()

    return StreamingResponse(body(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # No redirects: httpx strips Authorization on a cross-host redirect, but not Gemini's x-goog-api-key.
        cloud = httpx.AsyncClient(timeout=httpx.Timeout(30.0), follow_redirects=False)
        local = httpx.AsyncClient(timeout=httpx.Timeout(30.0), trust_env=False)
        app.state.registry = EngineRegistry(settings, cloud, local)
        log.info("%s %s ready", APP_NAME, __version__)
        try:
            yield
        finally:
            await cloud.aclose()
            await local.aclose()

    app = FastAPI(title=f"{APP_NAME} API", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
    app.state.settings = settings
    limiter = RateLimiter(settings.rate_limit_requests, settings.rate_limit_window)

    # Outermost last: headers on every answer, then host and network checks, then the size limit.
    app.add_middleware(BodyLimit, max_bytes=settings.max_body_bytes)
    app.add_middleware(LanGate, token=settings.lan_token)
    app.add_middleware(HostGuard, extra_hosts=settings.allowed_hosts)
    app.add_middleware(ResponseHeaders)

    def check_size(elements: int, label: str = "script") -> None:
        if elements > settings.max_elements:
            raise too_large(f"That {label} has {elements:,} elements; the limit is {settings.max_elements:,}.",
                            "Split it into parts, or raise BHAI_MAX_ELEMENTS in your .env file.")

    def registry(request: Request) -> EngineRegistry:
        return request.app.state.registry

    def limited(request: Request) -> JSONResponse | None:
        host = request.client.host if request.client else "local"
        wait = limiter.check(host)
        if wait is None:
            return None
        return _error(EngineError("too_many_requests", "That's a lot of AI requests in a short time.",
                                  hint=f"Try again in {int(wait) + 1} seconds.", status=429,
                                  retry_after=wait))

    @app.exception_handler(EngineError)
    async def engine_error_handler(_: Request, exc: EngineError):
        return _error(exc)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):
        problems = [{"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "message": e.get("msg")}
                    for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": {
            "code": "invalid_request", "message": "The request was missing something or malformed.",
            "details": problems}})

    @app.exception_handler(Exception)
    async def unexpected_error_handler(_: Request, exc: Exception):
        log.error("Unexpected error", exc_info=exc)
        return JSONResponse(status_code=500, content={"error": {
            "code": "server_error", "message": "Something went wrong inside B.H.A.I.",
            "hint": "Try again. If it keeps happening, the B.H.A.I window shows the details."}})

    # ── System ──────────────────────────────────────────────────────────────
    @app.get("/api/health")
    async def health():
        return {"status": "ok", "app": APP_NAME, "version": __version__}

    @app.get("/api/config")
    async def config():
        return {
            "app": APP_NAME, "version": __version__,
            "limits": {"min_story_chars": settings.min_story_chars,
                       "max_story_chars": settings.max_story_chars},
            "languages": [lang.to_public() for lang in LANGUAGES],
            "element_types": list(ELEMENT_TYPES),
            "transitions": EN_SLUGS["transitions"], "times": EN_SLUGS["times"],
            "shots": SHOTS, "extensions": CHARACTER_EXTENSIONS,
            "recommended_models": RECOMMENDED_MODELS, "key_urls": KEY_URLS,
            "default_engine": settings.default_engine, "ollama_url": settings.ollama_url_clean,
            "default_ollama_model": settings.ollama_model,
        }

    @app.post("/api/engines/status")
    async def engines_status(request: Request, cfg: TestRequest):
        return await registry(request).status(cfg.engine)

    @app.post("/api/engines/models")
    async def engines_models(request: Request, body: ModelsRequest):
        models = await registry(request).list_models(body.provider, body.api_key.strip())
        return {"provider": body.provider, "models": models}

    @app.post("/api/engines/test")
    async def engines_test(request: Request, body: TestRequest):
        if (resp := limited(request)) is not None:
            return resp
        engine = await registry(request).resolve(body.engine)
        started = time.monotonic()
        text = ""
        pieces = engine.stream("You are a helpful assistant. Answer in one short line.",
                               "Reply with exactly: Ready to write.", GenParams(temperature=0.0, max_tokens=24))
        async with aclosing(pieces):  # stopping early must still close the connection to the engine
            async for piece in pieces:
                text += piece
                if len(text) > 120:
                    break
        return {"ok": True, "engine": engine.describe(), "reply": text.strip()[:120],
                "seconds": round(time.monotonic() - started, 2)}

    @app.post("/api/ollama/pull")
    async def pull(request: Request, body: PullRequest):
        reg = registry(request)
        model = body.model  # validated: a plain library name, so Ollama can't be sent to another registry

        async def events():
            last, last_status = 0.0, None
            async for item in ollama_pull(reg.local, settings.ollama_url_clean, model):
                now = time.monotonic()
                status = item.get("status", "")
                if status != last_status or now - last > 0.25 or status == "success":
                    last, last_status = now, status
                    yield {"type": "progress", "status": item.get("status", ""),
                           "completed": item.get("completed"), "total": item.get("total")}
            reg.forget_ollama()
            yield {"type": "done", "model": model}

        return _ndjson(events())

    # ── AI jobs ─────────────────────────────────────────────────────────────
    @app.post("/api/convert")
    async def convert(request: Request, body: ConvertRequest):
        problem = check_story(body.story, settings.min_story_chars, settings.max_story_chars)
        if problem:
            raise EngineError(problem.code, problem.message, status=422)
        if (resp := limited(request)) is not None:
            return resp
        reg = registry(request)
        engine = await reg.resolve(body.engine)
        events = convert_events(body, engine, reg, settings)
        if body.stream:
            return _ndjson(events)
        elements: list[dict] = []
        warnings: list[str] = []
        summary: dict = {}
        async for event in events:
            if event["type"] == "element":
                elements.append(event["element"])
            elif event["type"] == "warning":
                warnings.append(event["message"])
            elif event["type"] == "done":
                summary = event
        return {"status": "success", "language": get_language(body.language).code,
                "screenplay": {"title_page": {"title": body.title}, "elements": elements,
                               "language": get_language(body.language).code},
                "stats": summary, "warnings": warnings, "engine": engine.describe()}

    @app.post("/api/assist")
    async def assist(request: Request, body: AssistRequest):
        if not body.target and not body.before and body.action not in ("continue", "ideas"):
            raise EngineError("invalid_request", "Select some lines in the script first.", status=400)
        check_size(len(body.target) + len(body.before), "selection")
        if sum(len(e.text) for e in body.target) > settings.max_story_chars:
            raise too_large("This scene is too long for AI Assist.",
                            "Add scene headings to split it into scenes, then try again.")
        if (resp := limited(request)) is not None:
            return resp
        reg = registry(request)
        engine = await reg.resolve(body.engine)
        return _ndjson(assist_events(body, engine, reg, settings))

    @app.post("/api/translate")
    async def translate(request: Request, body: TranslateRequest):
        if not any(e.text.strip() for e in body.elements):
            raise EngineError("invalid_request", "There's nothing to translate yet.", status=400)
        check_size(len(body.elements))
        if (resp := limited(request)) is not None:
            return resp
        reg = registry(request)
        engine = await reg.resolve(body.engine)
        return _ndjson(translate_events(body, engine, reg, settings))

    # ── Documents ───────────────────────────────────────────────────────────
    @app.post("/api/export")
    async def export_file(body: ExportRequest):
        if not any(e.text.strip() for e in body.screenplay.elements):
            raise EngineError("empty", "There's nothing to export yet.", status=400)
        check_size(len(body.screenplay.elements))
        data, mime, filename = await asyncio.to_thread(export, body.screenplay, body.format, body.options)
        disposition = f"attachment; filename=\"{ascii_filename(filename)}\"; filename*=UTF-8''{quote(filename)}"
        return Response(content=data, media_type=mime,
                        headers={"Content-Disposition": disposition, "X-Filename": quote(filename)})

    @app.post("/api/import")
    async def import_file(body: ImportRequest):
        if len(body.content) > 5_000_000:
            raise EngineError("too_large", "That file is too large to open (5 MB limit).", status=413)
        try:  # in a worker thread: a big file must not freeze the streams of other tabs
            sp, fmt = await asyncio.to_thread(import_document, body.filename, body.content)
        except ValueError as exc:
            raise EngineError("unreadable", str(exc), status=400) from exc
        except RecursionError as exc:
            raise EngineError("unreadable", "That file is nested too deeply to be a screenplay.",
                              status=400) from exc
        check_size(len(sp.elements))
        if not sp.elements:
            raise EngineError("unreadable", "No screenplay was found in that file.",
                              hint="B.H.A.I opens .fdx, .fountain and plain-text screenplays.", status=400)
        return {"format": fmt, "screenplay": sp.model_dump(), "stats": stats(sp),
                "characters": characters_in(sp.elements)}

    @app.post("/api/parse")
    async def parse(body: ParseRequest):
        if len(body.text) > settings.max_parse_chars:
            raise too_large(f"That's {len(body.text):,} characters; B.H.A.I formats up to "
                            f"{settings.max_parse_chars:,} at a time.", "Paste it in smaller parts.")
        elements = await asyncio.to_thread(parse_text, body.text, False)
        return {"elements": [e.model_dump(exclude_none=True) for e in elements]}

    @app.post("/api/stats")
    async def screenplay_stats(body: Screenplay):
        check_size(len(body.elements))
        return await asyncio.to_thread(stats, body)

    @app.get("/api/docs", include_in_schema=False)
    async def api_docs():
        # Served from this computer, not a CDN: this page shares its origin (and so its stored API
        # keys) with the app, and the docs should work offline like everything else.
        return get_swagger_ui_html(openapi_url="/api/openapi.json", title=f"{APP_NAME} API",
                                   swagger_js_url="/static/vendor/swagger-ui/swagger-ui-bundle.js",
                                   swagger_css_url="/static/vendor/swagger-ui/swagger-ui.css",
                                   swagger_favicon_url="/static/favicon.svg")

    # ── The browser app ─────────────────────────────────────────────────────
    @app.get("/", include_in_schema=False)
    async def index():
        return FileResponse(WEB_DIR / "index.html", media_type="text/html")

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        return RedirectResponse("/static/favicon.svg")

    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    app.mount("/fonts", StaticFiles(directory=FONTS_DIR), name="fonts")
    return app


app = create_app()
