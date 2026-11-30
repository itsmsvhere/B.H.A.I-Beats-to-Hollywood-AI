"""Input checks with plain-language messages."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .textutil import detect_script


@dataclass
class Problem:
    code: str
    message: str


def looks_like_gibberish(text: str) -> bool:
    s = text.strip()
    compact = re.sub(r"\s+", "", s)
    if len(compact) < 20:
        return False
    if len(set(compact.lower())) < 8:
        return True  # "aaaaaaa…", "asdasdasd…"
    if re.search(r"(.)\1{19,}", compact):
        return True  # a single character repeated 20+ times
    letters = sum(1 for c in compact if unicodedata.category(c)[0] in ("L", "M"))
    if letters / len(compact) < 0.5:
        return True  # mostly digits, symbols or emoji
    script = detect_script(s)
    if script not in ("japanese", "chinese"):
        words = s.split()
        if words and sum(len(w) for w in words) / len(words) > 25:
            return True  # no word breaks at all
    return False


def check_story(text: str, min_chars: int, max_chars: int) -> Problem | None:
    s = (text or "").strip()
    if not s:
        return Problem("empty", "Paste a story or scene first.")
    if len(s) < min_chars:
        return Problem("too_short",
                       f"That's a little short to adapt. Write at least {min_chars} characters "
                       f"(you have {len(s)}).")
    if len(s) > max_chars:
        return Problem("too_long",
                       f"That's {len(s):,} characters. The limit is {max_chars:,}. "
                       "Convert it a chapter at a time.")
    if looks_like_gibberish(s):
        return Problem("gibberish",
                       "This doesn't read like a story. Paste prose with events, people and "
                       "places, and B.H.A.I will turn it into scenes.")
    return None
