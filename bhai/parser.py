"""Turn model output (or pasted text) into screenplay elements.

Models are asked for the tagged line format::

    H: INT. COFFEE SHOP - MORNING
    A: Rain streaks the glass.
    C: SARAH
    D: You're late.

The parser also accepts JSON arrays (``[{"t": "h", "x": "..."}]``, the format the
original B.H.A.I prototype used), Fountain, and plain screenplay text, so a model
that ignores the format still produces something usable. It works incrementally
so elements can be streamed to the browser as they are generated.
"""

from __future__ import annotations

import json
import re
from typing import Iterable

from .languages import CHARACTER_EXTENSIONS, LANGUAGES, Language, all_heading_prefixes
from .models import Element, coerce_type
from .textutil import (collapse_spaces, display_width, has_case, is_upper_line, normalize_key,
                       sanitize_text, strip_markdown, upper)

# ── Line patterns ────────────────────────────────────────────────────────────

_LETTER_TAGS = {"H": "heading", "A": "action", "C": "character", "P": "parenthetical",
                "D": "dialogue", "T": "transition", "S": "shot"}
_WORD_TAGS = {
    "HEADING": "heading", "SCENE HEADING": "heading", "SCENE": "heading", "SLUGLINE": "heading",
    "SLUG": "heading", "ACTION": "action", "CHARACTER": "character", "PARENTHETICAL": "parenthetical",
    "PAREN": "parenthetical", "DIALOGUE": "dialogue", "DIALOG": "dialogue",
    "TRANSITION": "transition", "SHOT": "shot",
}
_LETTER_TAG_RE = re.compile(
    r"^\s*(?:[-*•]\s+)?(?:\*\*|__)?\[?(?P<tag>[HACPDTS])\]?(?:\*\*|__)?\s*[:：](?:\*\*|__)?\s?(?P<text>.*)$")
_WORD_TAG_RE = re.compile(
    r"^\s*(?:[-*•]\s+)?(?:\*\*|__)?\[?(?P<tag>SCENE HEADING|HEADING|SCENE|SLUGLINE|SLUG|ACTION|"
    r"CHARACTER|PARENTHETICAL|PAREN|DIALOGUE|DIALOG|TRANSITION|SHOT)\]?(?:\*\*|__)?\s*[:：]"
    r"(?:\*\*|__)?\s?(?P<text>.*)$", re.IGNORECASE)


def _heading_re() -> re.Pattern:
    alts = []
    for prefix in all_heading_prefixes():
        p = prefix.strip()
        if not p:
            continue
        esc = re.escape(p.rstrip("."))
        alts.append(esc + (r"\.?" if p.endswith(".") else ""))
    return re.compile(r"^(?:\d+[.)]?\s+)?(?:" + "|".join(alts) + r")(?:[\s.\-–—/]|$)", re.IGNORECASE)


HEADING_RE = _heading_re()
_EN_TRANSITION_RE = re.compile(
    r"^(?:FADE IN:?|FADE OUT\.?|FADE TO BLACK\.?|CUT TO BLACK\.?|THE END\.?|.{2,30}\bTO:|"
    r"SMASH CUT:?|MATCH CUT:?|JUMP CUT:?|TIME CUT:?|INTERCUT:?)$", re.IGNORECASE)
_NATIVE_TRANSITIONS = {normalize_key(t) for lang in LANGUAGES for t in lang.slugs.get("transitions", [])}
_FENCE_RE = re.compile(r"^\s*```")
_RULE_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,}|={3,})\s*$")
_CHATTER_RE = re.compile(
    r"^\s*(?:here(?:'s| is| are)\b|sure[,!.]|certainly\b|okay[,!.]|of course\b|i hope\b|"
    r"let me know\b|feel free\b|notes?:|this (?:screenplay|script|adaptation|version)\b|"
    r"the screenplay (?:above|below)\b|i(?:'ve| have) (?:adapted|converted|written|kept)\b|"
    r"\(?end of (?:the )?(?:screenplay|script)\)?\.?$|translation notes?\b)",
    re.IGNORECASE)
_INLINE_CUE_RE = re.compile(
    r"^(?P<name>[^\s:：()（）\"“”]{1,24}(?:\s[^\s:：()（）\"“”]{1,24}){0,3})"
    r"\s*(?P<ext>[(（][^)）]{1,20}[)）])?\s*[:：]\s+(?P<text>.+)$")
_TIME_LIKE_RE = re.compile(r"^\d{1,2}$")
_WRAP_QUOTES = [('"', '"'), ("“", "”"), ("„", "“"), ("«", "»"), ("「", "」"), ("『", "』"),
                ("'", "'"), ("‘", "’")]


def match_tag(line: str) -> tuple[str, str] | None:
    """Return (element type, text) if the line starts with a format tag."""
    m = _LETTER_TAG_RE.match(line)
    if m:
        return _LETTER_TAGS[m.group("tag")], m.group("text")
    m = _WORD_TAG_RE.match(line)
    if m:
        return _WORD_TAGS[m.group("tag").upper()], m.group("text")
    return None


def is_heading_text(text: str) -> bool:
    return bool(HEADING_RE.match(text.strip()))


def is_transition_text(text: str) -> bool:
    s = text.strip()
    if not s or len(s) > 40:
        return False
    if normalize_key(s) in _NATIVE_TRANSITIONS:
        return True
    return bool(_EN_TRANSITION_RE.match(s)) and is_upper_line(s)


def is_chatter(line: str) -> bool:
    return bool(_CHATTER_RE.match(line))


# ── JSON support ─────────────────────────────────────────────────────────────

def _element_from_obj(obj: object) -> Element | None:
    if not isinstance(obj, dict):
        return None
    etype = coerce_type(str(obj.get("t") or obj.get("type") or obj.get("kind") or ""))
    text = obj.get("x", obj.get("text", obj.get("content", "")))
    if etype is None or text is None:
        return None
    text = str(text).strip()
    return Element(type=etype, text=text) if text else None


def try_parse_json(raw: str) -> list[Element] | None:
    """Parse a whole JSON screenplay (array, or object with an "elements" array)."""
    if not raw:
        return None
    s = raw.strip()
    s = re.sub(r"^```(?:json)?", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"```$", "", s).strip()
    data = None
    for opener, closer in (("[", "]"), ("{", "}")):
        start, end = s.find(opener), s.rfind(closer)
        if start == -1 or end <= start:
            continue
        try:
            data = json.loads(s[start:end + 1])
            break
        except json.JSONDecodeError:
            continue
    if isinstance(data, dict):
        data = data.get("elements") or data.get("screenplay") or data.get("script")
    if not isinstance(data, list):
        return None
    out = [e for e in (_element_from_obj(item) for item in data) if e]
    return out or None


class _JsonScanner:
    """Finds complete objects inside a JSON array while the text is still streaming."""

    def __init__(self) -> None:
        self.buf = ""
        self.pos = 0
        self.stack: list[tuple[str, int]] = []
        self.in_str = False
        self.esc = False

    def feed(self, text: str) -> list[Element]:
        self.buf += text
        found: list[Element] = []
        buf = self.buf
        while self.pos < len(buf):
            ch = buf[self.pos]
            if self.in_str:
                if self.esc:
                    self.esc = False
                elif ch == "\\":
                    self.esc = True
                elif ch == '"':
                    self.in_str = False
            elif ch == '"':
                self.in_str = True
            elif ch in "[{":
                self.stack.append((ch, self.pos))
            elif ch in "]}" and self.stack:
                _, start = self.stack.pop()
                if ch == "}" and self.stack and self.stack[-1][0] == "[":
                    try:
                        el = _element_from_obj(json.loads(buf[start:self.pos + 1]))
                    except json.JSONDecodeError:
                        el = None
                    if el:
                        found.append(el)
            self.pos += 1
        return found


# ── Heuristic (plain text) classification ────────────────────────────────────

def _looks_like_cue(line: str, next_line: str | None) -> bool:
    s = line.strip()
    if not s or len(s) > 40 or s.endswith((".", "!", "?", ",", "。", "।", ";")):
        return False
    if is_heading_text(s) or is_transition_text(s):
        return False
    if has_case(s):
        base = re.sub(r"\s*[(（].*?[)）]\s*$", "", s)
        return is_upper_line(base) and len(base.split()) <= 5 and next_line is not None and bool(next_line.strip())
    # scripts without case: a short line ending in a colon is a cue
    return s.endswith((":", "：")) and len(s) <= 26


def heuristic_lines(lines: Iterable[str]) -> list[Element]:
    """Classify plain screenplay-ish lines (also handles common Fountain markers).

    Consecutive lines without a blank between them are treated as one wrapped
    paragraph, so plain text exported by other apps comes back as whole elements.
    """
    items = [ln.rstrip() for ln in lines]
    out: list[Element] = []
    prev_cue = False
    prev_blank = True
    n = len(items)

    def add(etype: str, text: str) -> None:
        out.append(Element(type=etype, text=text))

    for i, raw in enumerate(items):
        line = strip_markdown(raw).strip()
        if not line:
            prev_cue = False
            prev_blank = True
            continue
        if _FENCE_RE.match(line) or _RULE_RE.match(line) or is_chatter(line):
            continue
        next_line = items[i + 1] if i + 1 < n else None
        continuing = not prev_blank and out and out[-1].type in ("action", "dialogue")
        prev_blank = False
        # Fountain forcing characters
        if line.startswith(".") and not line.startswith("..") and len(line) > 1:
            add("heading", line[1:].strip())
            prev_cue = False
            continue
        if line.startswith("@"):
            add("character", line[1:].strip())
            prev_cue = True
            continue
        if line.startswith("!"):
            add("action", line[1:].strip())
            prev_cue = False
            continue
        if line.startswith(">") and line.endswith("<"):
            add("action", line[1:-1].strip())
            prev_cue = False
            continue
        if line.startswith(">"):
            add("transition", line[1:].strip())
            prev_cue = False
            continue
        if is_heading_text(line):
            add("heading", line)
            prev_cue = False
            continue
        if is_transition_text(line):
            add("transition", line)
            prev_cue = False
            continue
        if re.match(r"^[(（].*[)）]$", line) and (prev_cue or (out and out[-1].type in ("character", "dialogue"))):
            add("parenthetical", line)
            prev_cue = True
            continue
        if continuing and out[-1].type == "dialogue" and prev_cue:
            out[-1].text = (out[-1].text + " " + line.lstrip("~").strip()).strip()
            continue
        if not prev_cue and not continuing:
            m = _INLINE_CUE_RE.match(line)
            if m and not _TIME_LIKE_RE.match(m.group("name")):
                name = m.group("name")
                if (not has_case(name)) or is_upper_line(name) or name.istitle():
                    add("character", name + (" " + m.group("ext") if m.group("ext") else ""))
                    add("dialogue", m.group("text"))
                    prev_cue = False
                    prev_blank = True  # an inline speech is complete on its own line
                    continue
        if _looks_like_cue(line, next_line):
            add("character", line.rstrip(":：").strip())
            prev_cue = True
            continue
        if prev_cue:
            add("dialogue", line.lstrip("~").strip())
            continue
        if continuing and out[-1].type == "action":
            out[-1].text = (out[-1].text + " " + line).strip()
            continue
        add("action", line)
    return out


# ── Streaming parser ─────────────────────────────────────────────────────────

class StreamParser:
    """Incrementally parse model output. Call feed() with chunks, then close()."""

    DETECT_LINES = 4

    def __init__(self) -> None:
        self._buf = ""
        self._mode: str | None = None  # tagged | json | plain
        self._pending: list[str] = []
        self._current: Element | None = None
        self._ready: list[Element] = []
        self._json = _JsonScanner()
        self._json_text: list[str] = []
        self._json_count = 0
        self._plain: list[str] = []
        self._plain_done = 0
        self.raw_parts: list[str] = []

    @property
    def raw(self) -> str:
        return "".join(self.raw_parts)

    @property
    def mode(self) -> str | None:
        return self._mode

    # public API ---------------------------------------------------------
    def feed(self, text: str) -> list[Element]:
        if not text:
            return []
        self.raw_parts.append(text)
        if self._mode == "json":
            self._feed_json(self._take_buf() + text)
            return self._drain()
        self._buf += text
        *lines, self._buf = self._buf.split("\n")
        for line in lines:
            if self._mode == "json":
                self._feed_json(line + "\n")
            else:
                self._line(line)
        if self._mode is None and not any(p.strip() for p in self._pending):
            head = self._buf.lstrip()
            if head.startswith("[") or head.startswith('{"'):
                self._mode = "json"  # JSON often arrives on a single long line
        if self._mode == "json" and self._buf:
            self._feed_json(self._take_buf())
        return self._drain()

    def close(self) -> list[Element]:
        if self._mode == "json":
            if self._buf:
                self._feed_json(self._take_buf())
            if self._json_count == 0:
                text = "".join(self._json_text)
                self._ready.extend(try_parse_json(text) or heuristic_lines(text.split("\n")))
            return self._drain()
        if self._buf:
            self._line(self._take_buf())
        if self._mode is None:
            self._mode = "plain"
            self._plain.extend(self._pending)
            self._pending = []
        if self._mode == "tagged":
            self._finish_current()
        else:
            self._flush_plain(final=True)
        return self._drain()

    def partial(self) -> tuple[str, str] | None:
        """The element currently being written, for live display."""
        if self._mode != "tagged":
            return None
        tagged = match_tag(self._buf) if self._buf else None
        if tagged:
            return tagged[0], tagged[1]
        if self._current is not None:
            tail = self._buf.strip()
            return self._current.type, (self._current.text + (" " + tail if tail else "")).strip()
        return None

    # internals ------------------------------------------------------------
    def _take_buf(self) -> str:
        buf, self._buf = self._buf, ""
        return buf

    def _drain(self) -> list[Element]:
        out, self._ready = self._ready, []
        return out

    def _feed_json(self, text: str) -> None:
        self._json_text.append(text)
        found = self._json.feed(text)
        self._json_count += len(found)
        self._ready.extend(found)

    def _line(self, line: str) -> None:
        if self._mode is None:
            self._detect(line)
        elif self._mode == "tagged":
            self._tagged_line(line)
        else:
            self._plain.append(line)
            self._flush_plain(final=False)

    def _detect(self, line: str) -> None:
        s = line.strip()
        if not s:
            if self._pending:
                self._pending.append(line)
            return
        if s.startswith("```json") or s.startswith("[") or (s.startswith("{") and '"' in s):
            self._mode = "json"
            self._pending = []
            self._feed_json(line + "\n")
            return
        if match_tag(line):
            self._mode = "tagged"
            for prev in self._pending:  # keep headings written without tags; drop any preamble
                if is_heading_text(prev.strip()):
                    self._ready.append(Element(type="heading", text=prev.strip()))
            self._pending = []
            self._tagged_line(line)
            return
        if _FENCE_RE.match(s):
            return
        self._pending.append(line)
        if len([p for p in self._pending if p.strip()]) >= self.DETECT_LINES:
            self._mode = "plain"
            self._plain.extend(self._pending)
            self._pending = []
            self._flush_plain(final=False)

    def _finish_current(self) -> None:
        if self._current is not None:
            if self._current.text.strip():
                self._ready.append(self._current)
            self._current = None

    def _tagged_line(self, line: str) -> None:
        tagged = match_tag(line)
        if tagged:
            self._finish_current()
            self._current = Element(type=tagged[0], text=tagged[1].strip())
            return
        s = strip_markdown(line).strip()
        if not s or _FENCE_RE.match(s) or _RULE_RE.match(s) or is_chatter(s):
            self._finish_current()
            return
        if self._current is not None and self._current.type in ("action", "dialogue", "parenthetical"):
            self._current.text = (self._current.text + " " + s).strip()
            return
        # An untagged line after a heading, cue or transition: classify it on its own.
        self._finish_current()
        if is_heading_text(s):
            self._ready.append(Element(type="heading", text=s))
        elif is_transition_text(s):
            self._ready.append(Element(type="transition", text=s))
        else:
            self._current = Element(type="action", text=s)

    def _flush_plain(self, final: bool) -> None:
        if final:
            self._ready.extend(heuristic_lines(self._plain[self._plain_done:]))
            self._plain_done = len(self._plain)
            return
        # Commit whole blocks up to the last blank line: classification inside a
        # block depends on its neighbours, but never across a blank line.
        last_blank = None
        for idx in range(len(self._plain) - 1, self._plain_done - 1, -1):
            if not self._plain[idx].strip():
                last_blank = idx
                break
        if last_blank is None:
            return
        self._ready.extend(heuristic_lines(self._plain[self._plain_done:last_blank + 1]))
        self._plain_done = last_blank + 1


# ── Cleaning and structure fixes ─────────────────────────────────────────────

_HEADING_PREFIX_FIX = re.compile(r"^(INT|EXT|EST|I/E|INT\./EXT|INT/EXT)(?=\s)", re.IGNORECASE)
_DASHES = re.compile(r"\s+[–—―-]{1,2}\s+")
_EXT_RE = re.compile(r"\(\s*(cont'?d|cont’d|v\.?o\.?|o\.?s\.?|o\.?c\.?)\s*\)", re.IGNORECASE)


def _strip_wrapping_quotes(text: str) -> str:
    t = text.strip()
    for left, right in _WRAP_QUOTES:
        if len(t) >= 2 and t.startswith(left) and t.endswith(right):
            inner = t[len(left):-len(right)].strip()
            # only strip if the quote marks don't also appear inside
            if left not in inner and right not in inner:
                return inner
    return t


def clean_element(el: Element, keep_markup: bool = False) -> Element | None:
    """Tidy one element. ``keep_markup`` keeps * and _ as typed: right for a Final Draft file, whose
    text has no Markdown, wrong for model output, which often wraps words in **bold**."""
    text = el.text.replace("\r", "")
    unmark = (lambda t: t) if keep_markup else strip_markdown
    if el.type in ("action", "dialogue"):
        text = "\n".join(collapse_spaces(unmark(p)) for p in text.split("\n"))
        text = re.sub(r"\n{2,}", "\n", text).strip()
    else:
        text = collapse_spaces(unmark(text.replace("\n", " ")))
    if not text:
        return None
    t = el.type
    if t == "heading":
        text = re.sub(r"^(?:SCENE\s*\d+[:.]?\s*|\d+[.)]\s+)", "", text, flags=re.IGNORECASE)
        text = _HEADING_PREFIX_FIX.sub(lambda m: m.group(1) + ".", text)
        text = _DASHES.sub(" - ", text)
        text = text.rstrip(".:").strip()
        text = upper(text)
    elif t == "character":
        text = text.rstrip(":：").strip().strip("*_").strip()
        text = _EXT_RE.sub(lambda m: "(" + m.group(1).upper().replace("’", "'") + ")", text)
        text = upper(text)
        if text.upper().endswith("(CONTD)"):
            text = text[:-7] + "(CONT'D)"
    elif t == "transition":
        text = upper(text)
        if has_case(text) and re.search(r"\bTO$", text):
            text += ":"
    elif t == "shot":
        text = upper(text)
    elif t == "parenthetical":
        inner = text.strip()
        if not (inner.startswith(("(", "（")) and inner.endswith((")", "）"))):
            inner = "(" + inner.strip("()（）").strip() + ")"
        text = inner
    elif t == "dialogue":
        text = _strip_wrapping_quotes(text)
    if not text.strip("()（） "):
        return None
    return Element(type=t, text=text, id=el.id)


class Normalizer:
    """Cleans elements one at a time and fixes structure, with one element of lookahead."""

    def __init__(self, strict: bool = True, prev: Element | None = None, keep_markup: bool = False) -> None:
        self._held: Element | None = None
        self._prev: Element | None = prev  # the element just before (when continuing a script)
        self._strict = strict  # strict: model output; lenient: the writer's own text
        self._keep_markup = keep_markup

    @property
    def last_emitted(self) -> Element | None:
        return self._prev

    def push(self, el: Element) -> list[Element]:
        cleaned = clean_element(el, self._keep_markup)
        if cleaned is None:
            return []
        if self._held is None:
            self._held = cleaned
            return []
        out = self._finalize(self._held, cleaned)
        self._held = cleaned
        return out

    def push_many(self, elements: Iterable[Element]) -> list[Element]:
        out: list[Element] = []
        for el in elements:
            out.extend(self.push(el))
        return out

    def flush(self) -> list[Element]:
        if self._held is None:
            return []
        out = self._finalize(self._held, None)
        self._held = None
        return out

    def _finalize(self, el: Element, nxt: Element | None) -> list[Element]:
        prev = self._prev
        speech = ("character", "dialogue", "parenthetical")
        if el.type in ("dialogue", "parenthetical") and (prev is None or prev.type not in speech):
            el = Element(type="action", text=el.text, id=el.id)
        elif el.type == "character":
            if nxt is None or nxt.type not in ("dialogue", "parenthetical"):
                long_text = display_width(el.text) > 38 or el.text.endswith((".", "!", "?", "。", "।"))
                if nxt is None and not long_text:
                    if self._strict:
                        return []  # an unfinished cue at the end of model output
                else:
                    el = Element(type="action", text=el.text, id=el.id)
        elif el.type == "heading" and prev is not None and prev.type == "heading" \
                and normalize_key(prev.text) == normalize_key(el.text):
            return []
        self._prev = el
        return [el]


def normalize(elements: Iterable[Element], strict: bool = True, keep_markup: bool = False) -> list[Element]:
    n = Normalizer(strict=strict, keep_markup=keep_markup)
    out = n.push_many(elements)
    out.extend(n.flush())
    return out


def parse_text(text: str, strict: bool = True) -> list[Element]:
    """Parse a complete block of text (model output, or pasted text with strict=False)."""
    text = sanitize_text(text)
    p = StreamParser()
    raw = p.feed(text if text.endswith("\n") else text + "\n")
    raw.extend(p.close())
    return normalize(raw, strict=strict)


def dedupe_overlap(previous: list[Element], new: list[Element], window: int = 8) -> list[Element]:
    """Drop elements at the start of `new` that repeat what was already written.

    Handles the common ways a continuation repeats itself: restating the last
    lines, restating two or more lines from a little earlier, or repeating the
    current scene heading.
    """
    if not previous or not new:
        return new
    # Compare text only: a repeated line may come back with a different type after cleanup.
    prev_keys = [normalize_key(e.text) for e in previous[-window:]]
    new_keys = [normalize_key(e.text) for e in new[:window]]
    dropped = 0
    for k in range(min(len(prev_keys), len(new_keys)), 0, -1):
        if prev_keys[-k:] == new_keys[:k] and (k >= 2 or len(new_keys[0]) >= 12
                                               or new[0].type == previous[-1].type):
            dropped = k
            break
    if not dropped:
        for j in range(len(prev_keys)):
            k = 0
            while j + k < len(prev_keys) and k < len(new_keys) and prev_keys[j + k] == new_keys[k]:
                k += 1
            if k >= 2:
                dropped = max(dropped, k)
    new = new[dropped:]
    # A repeated scene heading at the start means the same scene continues.
    if new and new[0].type == "heading":
        last_heading = next((e for e in reversed(previous) if e.type == "heading"), None)
        if last_heading and normalize_key(last_heading.text) == normalize_key(new[0].text):
            new = new[1:]
    return new


# ── Serialising for prompts and summaries ────────────────────────────────────

_TAG_FOR = {v: k for k, v in _LETTER_TAGS.items()}


def elements_to_tagged(elements: Iterable[Element]) -> str:
    lines = []
    for el in elements:
        text = el.text.replace("\n", " ").strip()
        if text:
            lines.append(f"{_TAG_FOR.get(el.type, 'A')}: {text}")
    return "\n".join(lines)


def character_name(cue: str) -> str:
    """Base character name from a cue, without extensions like (V.O.) or (CONT'D)."""
    name = re.sub(r"\s*[(（][^)）]*[)）]\s*", " ", cue).strip()
    return collapse_spaces(name.rstrip(":："))


def characters_in(elements: Iterable[Element]) -> list[str]:
    """Characters in order of first appearance."""
    seen: dict[str, str] = {}
    for el in elements:
        if el.type == "character":
            name = character_name(el.text)
            key = normalize_key(name)
            if key and key not in seen:
                seen[key] = name
    return list(seen.values())


def scene_count(elements: Iterable[Element]) -> int:
    return sum(1 for e in elements if e.type == "heading")


def known_extension(text: str) -> bool:
    return text.strip("() ").upper() in CHARACTER_EXTENSIONS


def lang_cases(lang: Language) -> bool:
    return lang.cased
