"""Open existing screenplays: Final Draft (.fdx), Fountain, B.H.A.I tagged text, plain text."""

from __future__ import annotations

import re

from ..models import Screenplay, TitlePage
from ..parser import match_tag, parse_text
from ..textutil import sanitize_text
from .fdx import parse_fdx
from .fountain import parse_fountain

_TITLE_KEY_RE = re.compile(r"^(title|credit|author|authors|source|draft date|contact|copyright|notes)\s*:",
                           re.IGNORECASE)


def import_document(filename: str, content: str) -> tuple[Screenplay, str]:
    """Return the screenplay and the detected format name."""
    name = (filename or "").lower()
    text = sanitize_text(content).lstrip("\ufeff")
    head = text.lstrip()[:400]
    if name.endswith(".fdx") or head.startswith("<?xml") or "<FinalDraft" in head:
        return parse_fdx(text), "fdx"
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    if name.endswith((".fountain", ".spmd")) or _TITLE_KEY_RE.match(first.strip()):
        return parse_fountain(text), "fountain"
    tagged = sum(1 for ln in text.splitlines()[:40] if match_tag(ln))
    if tagged >= 2:
        return Screenplay(elements=parse_text(text, strict=False), title_page=TitlePage()), "tagged"
    return parse_fountain(text), "text"
