"""Fake Ollama, Gemini and Groq servers that speak the real wire formats.

Used by the tests, and handy for trying the UI without a model:
    python -m tests.fake_engines --port 11434
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

SCREENPLAY = """<|channel>thought
<channel|>H: INT. SHARMILI'S FLAT - NIGHT
A: The flat hasn't changed. SHARMILI (40s, healing cuts) closes the door and leaves the light off.
A: She drops her bag and presses her ribs where the pain lives.
H: EXT. MARINE DRIVE - DUSK
A: She walks the sea wall alone.
H: INT. GOKUL'S BAR - NIGHT
A: FAIZAL (20s, gold chain) snaps his fingers at the BARTENDER and leans in too close.
C: SHARMILI
D: Leave her.
A: Two words. Not loud. They carry anyway.
C: FAIZAL
P: smiling, not kindly
D: Do you know who I am?
C: SHARMILI
D: No.
A: MUTHUVEL PANDIAN steps between them. Faizal backs off.
C: FAIZAL
D: You'll regret this.
T: CUT TO:"""

CONTINUATION = """A: She lifts her glass. Drinks. Doesn't watch him leave.
H: EXT. GOKUL'S BAR - LATER
A: Rain. The neon sign flickers."""

IDEAS = """1. Faizal waits outside in the rain, and Sharmili has to walk past him.
2. Muthuvel follows Sharmili home and asks why she wasn't afraid.
3. The bartender slips Sharmili a note with Faizal's address."""


def _reply_for(system: str, user: str) -> str:
    if "Reply with exactly" in user:
        return "Ready to write."
    if user.startswith("Translate these"):
        lines = [ln for ln in user.splitlines()[1:] if re.match(r"^[HACPDTS]: ", ln)]
        return "\n".join(f"{ln[:3]}[ta] {ln[3:]}" for ln in lines)
    if "Suggest 3 different" in user:
        return IDEAS
    if "TASK: Continue this scene" in user:
        return "C: SHARMILI\nD: Still here.\nA: The fan turns slowly overhead."
    if "TASK:" in user:  # rewrite / dialogue / expand / custom
        return "H: INT. GOKUL'S BAR - NIGHT\nC: FAIZAL\nD: You don't know me yet."
    if "PART 1 OF" in user or user.startswith("STORY"):
        return SCREENPLAY
    part = re.search(r"PART (\d+) OF", user)
    # Like real models, restate the last two lines it was shown before continuing.
    tail = re.search(r"ends with these lines:\n(.*?)\n\n", user, re.DOTALL)
    repeat = "\n".join(tail.group(1).splitlines()[-2:]) + "\n" if tail else ""
    return repeat + CONTINUATION + (f" Part {part.group(1)}." if part else "")


def _pieces(text: str, size: int = 7):
    for i in range(0, len(text), size):
        yield text[i:i + size]


def create_fake_ollama(delay: float = 0.002, models: list[str] | None = None) -> FastAPI:
    app = FastAPI()
    installed = list(models if models is not None else ["gemma4:12b", "nomic-embed-text:latest"])
    calls: list[dict] = []
    app.state.calls = calls

    @app.get("/api/version")
    async def version():
        return {"version": "0.21.0"}

    @app.get("/api/tags")
    async def tags():
        return {"models": [{"name": m, "model": m, "size": 7_600_000_000,
                            "details": {"family": m.split(":")[0], "parameter_size": "11.9B",
                                        "quantization_level": "Q4_K_M"}} for m in installed]}

    @app.post("/api/show")
    async def show(request: Request):
        body = await request.json()
        caps = ["completion", "vision", "thinking"] if "gemma4" in body.get("model", "") else ["completion"]
        return {"capabilities": caps}

    @app.post("/api/chat")
    async def chat(request: Request):
        body = await request.json()
        calls.append(body)
        if body["model"] not in installed:
            return JSONResponse({"error": f"model '{body['model']}' not found"}, status_code=404)
        system = body["messages"][0]["content"]
        user = body["messages"][1]["content"]
        reply = _reply_for(system, user)

        async def stream():
            for piece in _pieces(reply):
                yield json.dumps({"model": body["model"], "message": {"role": "assistant", "content": piece},
                                  "done": False}) + "\n"
                await asyncio.sleep(delay)
            yield json.dumps({"model": body["model"], "message": {"role": "assistant", "content": ""},
                              "done": True, "done_reason": "stop"}) + "\n"

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    @app.post("/api/pull")
    async def pull(request: Request):
        body = await request.json()

        async def stream():
            yield json.dumps({"status": "pulling manifest"}) + "\n"
            for done in range(0, 101, 25):
                yield json.dumps({"status": "downloading", "digest": "sha256:abc", "total": 100,
                                  "completed": done}) + "\n"
                await asyncio.sleep(0.01)
            installed.append(body["model"])
            yield json.dumps({"status": "success"}) + "\n"

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    return app


def create_fake_cloud() -> FastAPI:
    """Gemini (/v1beta/...) and Groq (/openai/v1/...) in one app."""
    app = FastAPI()
    state = {"groq_calls": 0, "gemini_calls": 0}
    app.state.counts = state

    @app.get("/v1beta/models")
    async def gemini_models(request: Request):
        if request.headers.get("x-goog-api-key") != "good-gemini":
            return JSONResponse({"error": {"code": 400, "message": "API key not valid.",
                                           "status": "INVALID_ARGUMENT"}}, status_code=400)
        names = ["gemini-3-flash", "gemini-3-pro", "gemini-3-flash-lite", "text-embedding-004",
                 "gemini-2.0-flash"]
        return {"models": [{"name": f"models/{n}", "displayName": n,
                            "supportedGenerationMethods": ["embedContent"] if "embedding" in n
                            else ["generateContent", "countTokens"]} for n in names]}

    @app.post("/v1beta/models/{model}:streamGenerateContent")
    async def gemini_stream(model: str, request: Request):
        if request.headers.get("x-goog-api-key") != "good-gemini":
            return JSONResponse({"error": {"code": 400, "message": "API key not valid."}}, status_code=400)
        body = await request.json()
        state["gemini_calls"] += 1
        system = body["systemInstruction"]["parts"][0]["text"]
        user = body["contents"][0]["parts"][0]["text"]
        reply = _reply_for(system, user).replace("<|channel>thought\n<channel|>", "")

        async def stream():
            yield "data: " + json.dumps({"candidates": [{"content": {"parts": [
                {"text": "Planning the scenes…", "thought": True}]}}]}) + "\n\n"
            for piece in _pieces(reply, 40):
                yield "data: " + json.dumps({"candidates": [{"content": {"parts": [{"text": piece}],
                                                                         "role": "model"}}]}) + "\n\n"
            yield "data: " + json.dumps({"candidates": [{"content": {"parts": [{"text": ""}]},
                                                         "finishReason": "STOP"}]}) + "\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.get("/openai/v1/models")
    async def groq_models(request: Request):
        if request.headers.get("authorization") != "Bearer good-groq":
            return JSONResponse({"error": {"message": "Invalid API Key"}}, status_code=401)
        ids = ["whisper-large-v3", "llama-3.3-70b-versatile", "openai/gpt-oss-120b", "meta-llama/llama-guard-4-12b"]
        return {"data": [{"id": i, "active": True, "context_window": 131072} for i in ids]}

    @app.post("/openai/v1/chat/completions")
    async def groq_chat(request: Request):
        if request.headers.get("authorization") != "Bearer good-groq":
            return JSONResponse({"error": {"message": "Invalid API Key"}}, status_code=401)
        state["groq_calls"] += 1
        if state["groq_calls"] == 1:  # first call is rate limited, like a busy free tier
            return JSONResponse({"error": {"message": "Rate limit reached for model on tokens per minute "
                                                      "(TPM). Please try again in 0.3s."}},
                                status_code=429, headers={"retry-after": "0.3"})
        body = await request.json()
        reply = _reply_for(body["messages"][0]["content"], body["messages"][1]["content"])
        reply = reply.replace("<|channel>thought\n<channel|>", "<think>hmm</think>")

        async def stream():
            for piece in _pieces(reply, 25):
                yield "data: " + json.dumps({"choices": [{"delta": {"content": piece}, "index": 0}]}) + "\n\n"
            yield "data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]}) + "\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    return app


if __name__ == "__main__":
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=11434)
    ap.add_argument("--delay", type=float, default=0.03)
    args = ap.parse_args()
    uvicorn.run(create_fake_ollama(delay=args.delay), host="127.0.0.1", port=args.port, log_level="warning")
