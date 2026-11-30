"""Fountain (https://fountain.io) and plain-text screenplay import."""

from __future__ import annotations

import re

from ..models import Element, Screenplay, TitlePage
from ..parser import heuristic_lines, normalize
from ..textutil import strip_emphasis, unescape_emphasis

_KEY_RE = re.compile(r"^([A-Za-z][A-Za-z ]{1,20}):\s*(.*)$")
_SCENE_NUMBER_RE = re.compile(r"#[\w.\-]+#$")
_KEY_MAP = {"title": "title", "credit": "credit", "author": "author", "authors": "author",
            "source": "source", "draft date": "draft_date", "contact": "contact",
            "notes": "notes", "copyright": "notes"}


def _strip_emphasis(text: str) -> str:
    return strip_emphasis(text, unescape=True)


def remove_spans(text: str, opener: str, closer: str) -> str:
    """Delete every opener…closer span (boneyard /* */, notes [[ ]]) in one left-to-right pass.

    Same result as re.sub(opener + ".*?" + closer, "", text, flags=re.DOTALL), without its
    quadratic time on text with many openers and no closer."""
    out: list[str] = []
    i = 0
    while True:
        j = text.find(opener, i)
        if j < 0:
            break
        k = text.find(closer, j + len(opener))
        if k < 0:
            break
        out.append(text[i:j])
        i = k + len(closer)
    out.append(text[i:])
    return "".join(out)


def _title_page(lines: list[str]) -> tuple[TitlePage, int]:
    """Parse the key/value title page block; returns it and the index where the body starts."""
    tp: dict[str, list[str]] = {}
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    m = _KEY_RE.match(lines[i]) if i < len(lines) else None
    if not m or m.group(1).strip().lower() not in _KEY_MAP:
        return TitlePage(), 0
    key = None
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            break
        m = _KEY_RE.match(line)
        if m and m.group(1).strip().lower() in _KEY_MAP:
            key = _KEY_MAP[m.group(1).strip().lower()]
            tp.setdefault(key, [])
            if m.group(2).strip():
                tp[key].append(m.group(2).strip())
        elif key and (line.startswith((" ", "\t"))):
            tp[key].append(line.strip())
        i += 1
    values = {k: "\n".join(_strip_emphasis(v) for v in vals) for k, vals in tp.items()}
    if "title" in values:
        values["title"] = " ".join(values["title"].split("\n"))
    return TitlePage(**values), i


def parse_fountain(text: str) -> Screenplay:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = remove_spans(text, "/*", "*/")  # boneyard
    text = remove_spans(text, "[[", "]]")  # notes
    lines = text.split("\n")
    title_page, start = _title_page(lines)
    body: list[str] = []
    for line in lines[start:]:
        s = line.strip()
        if s.startswith("#") or (s.startswith("=") and not s.startswith("===")):
            continue  # sections and synopses
        if re.fullmatch(r"={3,}", s):
            body.append("")
            continue
        if s.endswith("#") and (m := _SCENE_NUMBER_RE.search(s)):  # scene numbers
            s = s[:m.start()].rstrip()
        s = s.rstrip("^").rstrip() if s.endswith("^") else s  # dual dialogue marker
        body.append(s)
    # The parser strips emphasis (and leaves escaped \\* and \\_ alone); unescape them only at the end,
    # so a literal "*word*" typed as "\\*word\\*" doesn't get stripped as emphasis on a second pass.
    elements = [Element(type=e.type, text=unescape_emphasis(e.text))
                for e in normalize(heuristic_lines(body), strict=False)]
    return Screenplay(title_page=title_page, elements=elements)
