"""Bundled fonts and per-character font selection for PDF export."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .paths import FONTS_DIR

# key → style ("" regular, "B" bold, "I" italic, "BI") → relative path
FONT_FILES: dict[str, dict[str, str]] = {
    "courier": {
        "": "courier-prime/CourierPrime-Regular.ttf",
        "B": "courier-prime/CourierPrime-Bold.ttf",
        "I": "courier-prime/CourierPrime-Italic.ttf",
        "BI": "courier-prime/CourierPrime-BoldItalic.ttf",
    },
    "cousine": {
        "": "cousine/Cousine-Regular.ttf",
        "B": "cousine/Cousine-Bold.ttf",
        "I": "cousine/Cousine-Italic.ttf",
        "BI": "cousine/Cousine-BoldItalic.ttf",
    },
    "tamil": {"": "noto-tamil/NotoSansTamil-Regular.ttf", "B": "noto-tamil/NotoSansTamil-Bold.ttf"},
    "devanagari": {"": "noto-devanagari/NotoSansDevanagari-Regular.ttf",
                   "B": "noto-devanagari/NotoSansDevanagari-Bold.ttf"},
    "japanese": {"": "noto-cjk/NotoSansJP-Regular.otf"},
    "korean": {"": "noto-cjk/NotoSansKR-Regular.otf"},
    "chinese": {"": "noto-cjk/NotoSansSC-Regular.otf"},
}

FALLBACK_ORDER = ("courier", "cousine", "tamil", "devanagari", "japanese", "korean", "chinese")
COMPLEX_SCRIPTS = {"tamil", "devanagari"}  # need OpenType shaping (HarfBuzz)


def font_path(key: str, style: str = "") -> Path | None:
    files = FONT_FILES.get(key, {})
    rel = files.get(style) or files.get("")
    if not rel:
        return None
    path = FONTS_DIR / rel
    return path if path.exists() else None


def has_style(key: str, style: str) -> bool:
    return style in FONT_FILES.get(key, {}) and font_path(key, style) is not None


@lru_cache(maxsize=None)
def coverage(key: str) -> frozenset[int]:
    path = font_path(key)
    if path is None:
        return frozenset()
    from fontTools.ttLib import TTFont

    font = TTFont(str(path), lazy=True)
    try:
        return frozenset(font.getBestCmap().keys())
    finally:
        font.close()


def font_chain(preferred: tuple[str, ...]) -> list[str]:
    """Preferred fonts first, then the rest of the fallback order; only fonts that exist."""
    chain: list[str] = []
    for key in list(preferred) + list(FALLBACK_ORDER):
        if key not in chain and font_path(key) is not None:
            chain.append(key)
    return chain


def split_runs(text: str, chain: list[str]) -> list[tuple[str, str]]:
    """Split text into (font key, substring) runs, keeping a run's font while it still fits.

    Spaces, punctuation and combining marks stay with the current run, so a Tamil
    word and the space after it are shaped together.
    """
    runs: list[tuple[str, str]] = []
    cur_key: str | None = None
    cur: list[str] = []
    covers = {k: coverage(k) for k in chain}
    for ch in text:
        cp = ord(ch)
        if cur_key is not None and cp in covers[cur_key]:
            cur.append(ch)
            continue
        key = next((k for k in chain if cp in covers[k]), chain[0] if chain else "courier")
        if key != cur_key:
            if cur:
                runs.append((cur_key, "".join(cur)))  # type: ignore[arg-type]
            cur_key, cur = key, [ch]
        else:
            cur.append(ch)
    if cur and cur_key is not None:
        runs.append((cur_key, "".join(cur)))
    return runs


def fonts_needed(texts: list[str], chain: list[str]) -> list[str]:
    """Which fonts of the chain a document actually uses."""
    needed: list[str] = []
    covers = {k: coverage(k) for k in chain}
    for text in texts:
        for ch in set(text):
            cp = ord(ch)
            key = next((k for k in chain if cp in covers[k]), None)
            if key and key not in needed:
                needed.append(key)
    if chain and chain[0] not in needed:
        needed.insert(0, chain[0])
    return needed
