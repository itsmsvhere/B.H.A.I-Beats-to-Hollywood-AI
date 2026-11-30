"""Plain text (.txt) and Fountain (.fountain) exporters."""

from __future__ import annotations

import re

from ..languages import get_language, is_fade_in
from ..models import ExportOptions, Screenplay
from ..parser import HEADING_RE, is_transition_text
from ..textutil import display_width, has_case, is_upper_line, upper, wrap_text
from .layout import GEOMETRY

TEXT_WIDTH = 60  # characters across the 6" text area


def _center(line: str, width: int = TEXT_WIDTH) -> str:
    pad = max(0, (width - display_width(line)) // 2)
    return " " * pad + line


def screenplay_to_text(sp: Screenplay, options: ExportOptions | None = None) -> str:
    options = options or ExportOptions()
    lang = get_language(sp.language)
    out: list[str] = []
    tp = sp.title_page
    if options.title_page and tp.has_content():
        out.extend([""] * 6)
        for line in wrap_text(upper(tp.title.strip() or "UNTITLED"), TEXT_WIDTH, lang.wrap):
            out.append(_center(line))
        if tp.author.strip():
            out.extend(["", _center(tp.credit.strip() or "Written by"), "", _center(tp.author.strip())])
        if tp.source.strip():
            out.append("")
            out.extend(_center(s) for s in tp.source.strip().splitlines())
        tail = [s for s in tp.contact.strip().splitlines()] + ([tp.draft_date.strip()] if tp.draft_date.strip() else [])
        if tail:
            out.extend([""] * 8)
            out.extend(tail)
        out.extend(["", "", ""])
    scene = 0
    first = True
    for el in sp.elements:
        text = el.text.strip()
        if not text:
            continue
        geo = GEOMETRY.get(el.type, GEOMETRY["action"])
        if el.type == "transition" and is_fade_in(text):
            geo = GEOMETRY["fade_in"]
        if geo.upper:
            text = upper(text)
        if not first:
            out.extend([""] * geo.before)
        first = False
        if el.type == "heading":
            scene += 1
            if options.scene_numbers:
                text = f"{scene}. {text}"
        lines = wrap_text(text, geo.cells, lang.wrap)
        if geo.align == "R":
            out.extend(" " * max(0, TEXT_WIDTH - display_width(ln)) + ln for ln in lines)
        else:
            indent = " " * geo.indent_cells
            out.extend((indent + ln) if ln else "" for ln in lines)
    return "\n".join(out).rstrip() + "\n"


def export_txt(sp: Screenplay, options: ExportOptions) -> bytes:
    return screenplay_to_text(sp, options).encode("utf-8")


# ── Fountain ─────────────────────────────────────────────────────────────────

_EN_HEADING_RE = re.compile(r"^(INT|EXT|EST|INT\.?/EXT|I/E)[. ]", re.IGNORECASE)


def _literal(text: str) -> str:
    """Escape * and _ so Fountain apps show them as typed, not as emphasis (also defuses "/*")."""
    return text.replace("*", "\\*").replace("_", "\\_")


def _escape_action(text: str) -> str:
    """Force lines that Fountain would misread as other elements to be action."""
    text = _literal(text)
    first = text.split("\n", 1)[0]
    if (_EN_HEADING_RE.match(first) or HEADING_RE.match(first) or is_upper_line(first)
            or first.startswith((".", "@", "!", ">", "~", "=", "#", "["))):
        return "!" + text
    return text


def export_fountain(sp: Screenplay, options: ExportOptions) -> bytes:
    out: list[str] = []
    tp = sp.title_page
    if options.title_page and tp.has_content():
        fields = [("Title", tp.title), ("Credit", tp.credit if tp.author else ""), ("Author", tp.author),
                  ("Source", tp.source), ("Draft date", tp.draft_date), ("Contact", tp.contact),
                  ("Notes", tp.notes)]
        for key, value in fields:
            value = (value or "").strip()
            if not value:
                continue
            lines = _literal(value).splitlines()
            if len(lines) == 1:
                out.append(f"{key}: {lines[0]}")
            else:
                out.append(f"{key}:")
                out.extend("    " + ln for ln in lines)
        out.append("")
    scene = 0
    for el in sp.elements:
        text = el.text.strip()
        if not text:
            continue
        t = el.type
        if t == "heading":
            scene += 1
            line = upper(text)
            if not _EN_HEADING_RE.match(line):
                line = "." + line
            if options.scene_numbers:
                line += f" #{scene}#"
            out.extend(["", line, ""])
        elif t == "character":
            cue = _literal(upper(text))
            forced = not (has_case(cue) and is_upper_line(cue))
            out.extend(["", ("@" + cue) if forced else cue])
        elif t == "parenthetical":
            out.append(_literal(text if text.startswith("(") else f"({text.strip('()（）')})"))
        elif t == "dialogue":
            out.extend(_literal(text).split("\n"))
        elif t == "transition":
            tr = upper(text)
            plain_ok = has_case(tr) and is_upper_line(tr) and tr.endswith("TO:")
            out.extend(["", tr if plain_ok and is_transition_text(tr) else ">" + tr, ""])
        elif t == "shot":
            out.extend(["", "!" + upper(text), ""])
        else:
            out.extend(["", _escape_action(text), ""])
    text_out = "\n".join(out)
    text_out = re.sub(r"\n{3,}", "\n\n", text_out).strip() + "\n"
    return text_out.encode("utf-8")
