"""The three AI jobs (convert, assist, translate) as streams of small JSON events.

Events (one JSON object per line on the wire):
  start      {engine, parts, language}
  progress   {part, parts}
  queued     {message}                  waiting for the local model to be free
  wait       {seconds, message}         waiting out a free-tier rate limit
  partial    {element}                  the element being written right now
  element    {element[, index]}         a finished element
  idea       {index, text}              (assist: ideas)
  warning    {message}
  done       {...stats}
  error      {code, message, hint}
"""

from __future__ import annotations

import asyncio
import re
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

from .ai import Engine, EngineError, GenParams
from .ai import prompts
from .ai.registry import EngineRegistry
from .chunker import chunk_target, split_story
from .config import Settings
from .exporters import stats
from .languages import get_language
from .models import AssistRequest, ConvertRequest, Element, Screenplay, TranslateRequest
from .parser import (Normalizer, StreamParser, character_name, characters_in, clean_element,
                     dedupe_overlap, match_tag)

PARTIAL_INTERVAL = 0.08
HOLD_FOR_DEDUPE = 6
MAX_RATE_RETRIES = 4


def _el(e: Element) -> dict:
    return {"type": e.type, "text": e.text}


def _temperature(creativity: float, low: float = 0.3, high: float = 0.95) -> float:
    return round(low + (high - low) * max(0.0, min(1.0, creativity)), 2)


def _max_tokens(engine: Engine, settings: Settings, prompt_chars: int) -> int:
    if engine.provider == "ollama":
        prompt_tokens = prompt_chars // 3 + 200
        return max(1024, min(8192, settings.ollama_num_ctx - prompt_tokens))
    if engine.provider == "groq":
        return 4096
    return 8192


def _queue_notice(engine: Engine, registry: EngineRegistry) -> dict | None:
    if engine.provider == "ollama" and registry.ollama_slots.locked():
        return {"type": "queued", "message": "Waiting for the local model to finish another job…"}
    return None


@asynccontextmanager
async def _slot(engine: Engine, registry: EngineRegistry):
    """Local models run one job at a time; cloud engines don't need a slot."""
    if engine.provider != "ollama":
        yield
        return
    async with registry.ollama_slots:
        yield


async def _generate(engine: Engine, registry: EngineRegistry, system: str, prompt: str,
                    params: GenParams, *, previous: list[Element] | None = None) -> AsyncIterator[dict]:
    """Stream one model call as partial/element events (with overlap removal)."""
    retries = 0
    while True:
        parser = StreamParser()
        norm = Normalizer(prev=previous[-1] if previous else None)
        hold: list[Element] = []
        holding = bool(previous)
        last_partial = 0.0
        yielded = False

        def settle(clean: list[Element]) -> list[dict]:
            nonlocal hold, holding
            out: list[dict] = []
            for e in clean:
                if holding:
                    hold.append(e)
                    if len(hold) >= HOLD_FOR_DEDUPE:
                        out.extend({"type": "element", "element": _el(x)}
                                   for x in dedupe_overlap(previous or [], hold))
                        hold, holding = [], False
                else:
                    out.append({"type": "element", "element": _el(e)})
            return out

        try:
            notice = _queue_notice(engine, registry)
            if notice:
                yield notice
            async with _slot(engine, registry):
                async for piece in engine.stream(system, prompt, params):
                    for event in settle(norm.push_many(parser.feed(piece))):
                        yielded = True
                        yield event
                    now = time.monotonic()
                    if now - last_partial >= PARTIAL_INTERVAL:
                        partial = parser.partial()
                        if partial and partial[1].strip():
                            last_partial = now
                            yield {"type": "partial", "element": {"type": partial[0], "text": partial[1]}}
            break
        except EngineError as exc:
            if exc.code == "rate_limited" and not yielded and retries < MAX_RATE_RETRIES:
                wait = min(max(exc.retry_after or 6.0, 2.0), 60.0)
                retries += 1
                yield {"type": "wait", "seconds": round(wait, 1),
                       "message": f"{engine.label.split(' · ')[0]} free tier is busy; retrying in {round(wait)}s…"}
                await asyncio.sleep(wait)
                continue
            raise
    rest = norm.push_many(parser.close()) + norm.flush()
    for event in settle(rest):
        yield event
    if hold:
        for x in dedupe_overlap(previous or [], hold):
            yield {"type": "element", "element": _el(x)}


# ── Convert ──────────────────────────────────────────────────────────────────

async def convert_events(req: ConvertRequest, engine: Engine, registry: EngineRegistry,
                         settings: Settings) -> AsyncIterator[dict]:
    lang = get_language(req.language)
    target = chunk_target(engine.provider, lang.output_factor, settings.ollama_num_ctx)
    chunks = split_story(req.story, target)
    system = prompts.convert_system(lang, req.heading_style)
    yield {"type": "start", "engine": engine.describe(), "parts": len(chunks), "language": lang.code}
    written: list[Element] = []
    temperature = _temperature(req.creativity)
    started = time.monotonic()
    for i, chunk in enumerate(chunks):
        yield {"type": "progress", "part": i + 1, "parts": len(chunks)}
        got = 0
        for attempt in range(2):
            user = prompts.convert_user(chunk, i, len(chunks), written, strict_reminder=attempt > 0)
            params = GenParams(temperature=temperature if attempt == 0 else 0.3,
                               max_tokens=_max_tokens(engine, settings, len(system) + len(user)))
            engine.truncated = False
            async for event in _generate(engine, registry, system, user, params, previous=written):
                if event["type"] == "element":
                    written.append(Element(**event["element"]))
                    got += 1
                yield event
            if got:
                break
            yield {"type": "warning", "message": "The model's answer wasn't in screenplay format. Asking again…"}
        if not got:
            yield {"type": "warning", "message": f"Part {i + 1} of {len(chunks)} didn't produce any "
                                                 "screenplay lines and was skipped."}
        elif engine.truncated:
            yield {"type": "warning", "message": f"Part {i + 1} hit the model's length limit, so its "
                                                 "last scene may be cut short."}
    if not written:
        raise EngineError("bad_output", "The model didn't return a screenplay.",
                          hint="Try again, or choose a larger model in Settings.")
    summary = stats(Screenplay(elements=written, language=lang.code))
    summary.update({"type": "done", "characters": characters_in(written),
                    "seconds": round(time.monotonic() - started, 1), "engine": engine.describe()})
    yield summary


# ── Assist ───────────────────────────────────────────────────────────────────

_IDEA_RE = re.compile(r"^\s*(?:\*\*)?(\d)[.)]\s*(?:\*\*)?\s*(.+)$")


def _ideas_from(text: str) -> list[str]:
    ideas: list[str] = []
    for line in text.splitlines():
        m = _IDEA_RE.match(line)
        if m:
            ideas.append(m.group(2).strip().strip("*").strip())
        elif ideas and line.strip():
            ideas[-1] += " " + line.strip()
    if not ideas:
        ideas = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()][:3]
    return ideas[:5]


async def assist_events(req: AssistRequest, engine: Engine, registry: EngineRegistry,
                        settings: Settings) -> AsyncIterator[dict]:
    lang = get_language(req.language)
    characters = req.characters or characters_in(req.before + req.target)
    before = req.before[-40:]
    yield {"type": "start", "engine": engine.describe(), "action": req.action}
    if req.action == "ideas":
        system = prompts.ideas_system(lang)
        user = prompts.ideas_user(req.instruction, req.target, before, characters, req.title)
        text = ""
        notice = _queue_notice(engine, registry)
        if notice:
            yield notice
        async with _slot(engine, registry):
            async for piece in engine.stream(system, user, GenParams(temperature=0.9, max_tokens=1200)):
                text += piece
                yield {"type": "partial_text", "text": text}
        ideas = _ideas_from(text)
        if not ideas:
            raise EngineError("bad_output", "The model didn't suggest anything.", hint="Try again.")
        for k, idea in enumerate(ideas):
            yield {"type": "idea", "index": k, "text": idea}
        yield {"type": "done", "count": len(ideas)}
        return

    system = prompts.assist_system(lang, req.heading_style)
    user = prompts.assist_user(req.action, req.instruction, req.target, before, characters, req.title)
    params = GenParams(temperature=_temperature(req.creativity, 0.4, 1.0),
                       max_tokens=_max_tokens(engine, settings, len(system) + len(user)))
    count = 0
    previous = req.target if req.action == "continue" else None
    async for event in _generate(engine, registry, system, user, params, previous=previous):
        if event["type"] == "element":
            count += 1
        yield event
    if not count:
        raise EngineError("bad_output", "The model didn't return any screenplay lines.",
                          hint="Try again, or rephrase the instruction.")
    yield {"type": "done", "count": count}


# ── Translate ────────────────────────────────────────────────────────────────

BATCH = 40


def _parse_tagged_lines(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for line in text.splitlines():
        tagged = match_tag(line)
        if tagged:
            out.append((tagged[0], tagged[1].strip()))
        elif line.strip() and out and not line.strip().startswith("```"):
            out[-1] = (out[-1][0], (out[-1][1] + " " + line.strip()).strip())
    return out


def align_translation(batch: list[Element], lines: list[tuple[str, str]]) -> list[str | None]:
    if len(lines) == len(batch):
        return [text for _, text in lines]
    result: list[str | None] = []
    j = 0
    for el in batch:
        k = j
        while k < len(lines) and lines[k][0] != el.type and k - j < 3:
            k += 1
        if k < len(lines) and lines[k][0] == el.type:
            result.append(lines[k][1])
            j = k + 1
        else:
            result.append(None)
    return result


async def translate_events(req: TranslateRequest, engine: Engine, registry: EngineRegistry,
                           settings: Settings) -> AsyncIterator[dict]:
    lang = get_language(req.target_language)
    items = [(i, e) for i, e in enumerate(req.elements) if e.text.strip()]
    batches = [items[k:k + BATCH] for k in range(0, len(items), BATCH)]
    yield {"type": "start", "engine": engine.describe(), "parts": len(batches), "language": lang.code}
    names: dict[str, str] = {}
    missing = 0
    for b, batch in enumerate(batches):
        yield {"type": "progress", "part": b + 1, "parts": len(batches)}
        elements = [e for _, e in batch]
        system = prompts.translate_system(lang, req.heading_style, names)
        user = prompts.translate_user(elements)
        text = ""
        for attempt in range(MAX_RATE_RETRIES + 1):
            try:
                notice = _queue_notice(engine, registry)
                if notice:
                    yield notice
                async with _slot(engine, registry):
                    async for piece in engine.stream(system, user, GenParams(
                            temperature=0.2, max_tokens=_max_tokens(engine, settings, len(system) + len(user)))):
                        text += piece
                break
            except EngineError as exc:
                if exc.code == "rate_limited" and attempt < MAX_RATE_RETRIES and not text:
                    wait = min(max(exc.retry_after or 6.0, 2.0), 60.0)
                    yield {"type": "wait", "seconds": wait, "message": f"Free tier is busy; retrying in {round(wait)}s…"}
                    await asyncio.sleep(wait)
                    continue
                raise
        translated = align_translation(elements, _parse_tagged_lines(text))
        for (index, original), new_text in zip(batch, translated):
            if new_text is None:
                missing += 1
                out = original
            else:
                out = clean_element(Element(type=original.type, text=new_text)) or original
                if original.type == "character":
                    src, dst = character_name(original.text), character_name(out.text)
                    if src and dst and src not in names:
                        names[src] = dst
            yield {"type": "element", "index": index, "element": _el(out)}
    if missing:
        yield {"type": "warning", "message": f"{missing} line(s) couldn't be matched up and were left as they were."}
    yield {"type": "done", "language": lang.code, "missing": missing}
