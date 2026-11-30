"""Final Draft (.fdx) exporter.

The structure mirrors what Scrite writes (FinalDraft/Content/Paragraph[@Type]/Text,
plus SmartType lists) so files open in Final Draft, Scrite, Fade In and others.
Text in non-Latin scripts is marked with a font that has those glyphs, the same
idea as Scrite's "mark languages explicitly" option.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from ..languages import EN_SLUGS, Language, get_language
from ..models import ExportOptions, Screenplay
from ..parser import character_name
from ..textutil import upper

_FDX_TYPES = {
    "heading": "Scene Heading", "action": "Action", "character": "Character",
    "parenthetical": "Parenthetical", "dialogue": "Dialogue", "transition": "Transition",
    "shot": "Shot",
}
LATIN_FONT = "Courier Final Draft"

_SCRIPT_RANGES = {
    "tamil": [(0x0B80, 0x0BFF)],
    "devanagari": [(0x0900, 0x097F), (0xA8E0, 0xA8FF)],
    "cyrillic": [(0x0400, 0x052F)],
    "japanese": [(0x3000, 0x30FF), (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xFF00, 0xFFEF)],
    "korean": [(0x1100, 0x11FF), (0x3130, 0x318F), (0xAC00, 0xD7AF), (0x3000, 0x303F), (0xFF00, 0xFFEF)],
    "chinese": [(0x3000, 0x303F), (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xFF00, 0xFFEF)],
}


def _in_script(ch: str, script: str) -> bool:
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _SCRIPT_RANGES.get(script, []))


def _runs(text: str, lang: Language) -> list[tuple[str, str]]:
    font = lang.fdx_font or ("Courier New" if lang.script == "cyrillic" else "")
    if not font:
        return [(LATIN_FONT, text)]
    runs: list[tuple[str, str]] = []
    cur_font, cur = None, []
    for ch in text:
        if ch.isspace() or not ch.isalnum() and not _in_script(ch, lang.script):
            f = cur_font or LATIN_FONT  # spaces and punctuation stay with the current run
        else:
            f = font if _in_script(ch, lang.script) else LATIN_FONT
        if f != cur_font and cur:
            runs.append((cur_font, "".join(cur)))  # type: ignore[arg-type]
            cur = []
        cur_font = f
        cur.append(ch)
    if cur:
        runs.append((cur_font or LATIN_FONT, "".join(cur)))
    return runs


def _add_text(para: ET.Element, text: str, lang: Language, style: str | None = None) -> None:
    for font, chunk in _runs(text, lang):
        t = ET.SubElement(para, "Text", {"Font": font})
        if style:
            t.set("Style", style)
        t.text = chunk


def export_fdx(sp: Screenplay, options: ExportOptions) -> bytes:
    lang = get_language(sp.language)
    root = ET.Element("FinalDraft", {"DocumentType": "Script", "Template": "No", "Version": "5"})
    content = ET.SubElement(root, "Content")
    scene = 0
    for el in sp.elements:
        text = el.text.strip()
        if not text:
            continue
        ptype = _FDX_TYPES.get(el.type, "Action")
        attrs = {"Type": ptype}
        if el.type in ("heading", "character", "transition", "shot"):
            text = upper(text)
        if el.type == "heading":
            scene += 1
            if options.scene_numbers:
                attrs["Number"] = str(scene)
        para = ET.SubElement(content, "Paragraph", attrs)
        _add_text(para, text, lang)

    tp = sp.title_page
    if options.title_page and tp.has_content():
        title_page = ET.SubElement(root, "TitlePage")
        tcontent = ET.SubElement(title_page, "Content")

        def line(text: str = "", align: str = "Center", style: str | None = None) -> None:
            p = ET.SubElement(tcontent, "Paragraph", {"Alignment": align})
            if text:
                _add_text(p, text, lang, style)
            else:
                ET.SubElement(p, "Text")

        for _ in range(18):
            line()
        line(upper(tp.title.strip() or "UNTITLED"), style="Bold")
        if tp.author.strip():
            line()
            line(tp.credit.strip() or "Written by")
            line()
            line(tp.author.strip())
        for src in tp.source.strip().splitlines():
            line()
            line(src)
        tail = tp.contact.strip().splitlines()
        if tail or tp.draft_date.strip():
            for _ in range(14):
                line()
            for c in tail:
                line(c, align="Left")
            if tp.draft_date.strip():
                line(tp.draft_date.strip(), align="Right")

    smart = ET.SubElement(root, "SmartType")
    chars = ET.SubElement(smart, "Characters")
    seen = set()
    for el in sp.elements:
        if el.type == "character":
            name = upper(character_name(el.text))
            if name and name not in seen:
                seen.add(name)
                ET.SubElement(chars, "Character").text = name
    times = ET.SubElement(smart, "TimesOfDay", {"Separator": " - "})
    for t in EN_SLUGS["times"]:
        ET.SubElement(times, "TimeOfDay").text = t
    intros = ET.SubElement(smart, "SceneIntros", {"Separator": ". "})
    for intro in ("INT", "EXT", "INT./EXT", "I/E"):
        ET.SubElement(intros, "SceneIntro").text = intro
    trans = ET.SubElement(smart, "Transitions")
    for t in EN_SLUGS["transitions"]:
        ET.SubElement(trans, "Transition").text = t
    ET.SubElement(root, "Watermarking", {"Text": "B.H.A.I"})

    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="no" ?>\n' + body + "\n").encode("utf-8")
