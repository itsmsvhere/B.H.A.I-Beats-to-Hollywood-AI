"""Small text helpers: character widths, script detection, wrapping, normalising."""

from __future__ import annotations

import re
import unicodedata

# Characters a CJK line may not start or end with (simple kinsoku rules).
_NO_LINE_START = set("、。，．・：；？！ー）」』】〕〉》〙〗〟’”｝」…‥ゝゞヽヾ々!),.:;?]}%")
_NO_LINE_END = set("（「『【〔〈《〘〖〝‘“｛([{")

_SENTENCE_END = re.compile(r"(?<=[.!?।॥。！？…])[\"'”’」』）)]*\s+")


def char_width(ch: str) -> int:
    """Width of a character in monospace cells (CJK = 2, combining marks = 0)."""
    if not ch:
        return 0
    cat = unicodedata.category(ch)
    if cat in ("Mn", "Me", "Cf"):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: str) -> int:
    return sum(char_width(c) for c in text)


def is_wide(ch: str) -> bool:
    return unicodedata.east_asian_width(ch) in ("W", "F")


def detect_script(text: str) -> str:
    """Dominant script of a text: latin, cyrillic, tamil, devanagari, japanese, korean, chinese."""
    counts: dict[str, int] = {}
    for ch in text:
        o = ord(ch)
        if 0x0B80 <= o <= 0x0BFF:
            s = "tamil"
        elif 0x0900 <= o <= 0x097F or 0xA8E0 <= o <= 0xA8FF:
            s = "devanagari"
        elif 0x0400 <= o <= 0x04FF:
            s = "cyrillic"
        elif 0x3040 <= o <= 0x30FF or 0x31F0 <= o <= 0x31FF:
            s = "kana"
        elif 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F:
            s = "korean"
        elif 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF:
            s = "han"
        elif ch.isalpha():
            s = "latin"
        else:
            continue
        counts[s] = counts.get(s, 0) + 1
    if not counts:
        return "latin"
    if counts.get("kana"):
        return "japanese"
    best = max(counts, key=counts.get)
    return "chinese" if best == "han" else best


def has_case(text: str) -> bool:
    return any(c.lower() != c.upper() for c in text)


def upper(text: str) -> str:
    """Uppercase cased letters only; scripts without case are unchanged."""
    return text.upper() if has_case(text) else text


def is_upper_line(text: str) -> bool:
    """True if the line has cased letters and all of them are uppercase."""
    letters = [c for c in text if c.lower() != c.upper()]
    return bool(letters) and all(c == c.upper() for c in letters)


def normalize_key(text: str) -> str:
    """A comparison key: case-folded, without punctuation or spaces."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return "".join(c for c in folded if c.isalnum() or unicodedata.category(c).startswith("M"))


def collapse_spaces(text: str) -> str:
    return re.sub(r"[ \t ]+", " ", text).strip()


# ── Cleaning untrusted text ──────────────────────────────────────────────────

# C0 controls (except tab and newline), DEL, C1 controls and the non-characters U+FFFE/U+FFFF are
# invisible, and XML 1.0 (so .docx and .fdx) cannot hold most of them. Surrogate code points can only
# be lone halves in a Python string and cannot be encoded as UTF-8.
_INVISIBLE = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x84\x86-\x9f\ufffe\uffff]")
_SURROGATE = re.compile("[\ud800-\udfff]")
_LINE_BREAKS = str.maketrans({"\r": "\n", "\x0b": "\n", "\x0c": "\n", "\x85": "\n",
                              "\u2028": "\n", "\u2029": "\n"})


def sanitize_text(text: str) -> str:
    """Text that every exporter can write: one kind of line break, no invisible control characters.

    Form feeds (page breaks in text exported from PDFs) and vertical tabs (Word's line breaks) become
    newlines; a lone surrogate becomes U+FFFD. Idempotent and linear in the length of the text."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").translate(_LINE_BREAKS)
    text = _INVISIBLE.sub("", text)
    return _SURROGATE.sub("\ufffd", text)


# Emphasis markers. Each pattern's inner part cannot contain its own delimiter, so a match attempt
# stops at the next delimiter: the scan is linear even for text full of unmatched "*" or "_".
_MD_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
_BOLD_STAR = re.compile(r"(?<!\\)\*\*(?=[^\s*])([^*\n]*?[^\s*\\])\*\*")
_BOLD_UNDER = re.compile(r"(?<![\w\\])__(?=[^\s_])([^_\n]*?[^\s_\\])__(?!\w)")
_EM_STAR = re.compile(r"(?<![\w*\\])\*(?=[^\s*])([^*\n]*?[^\s*\\])\*(?![\w*])")
_EM_UNDER = re.compile(r"(?<![\w_\\])_(?=[^\s_])([^_\n]*?[^\s_\\])_(?![\w_])")
_ESCAPED_MARK = re.compile(r"\\([*_])")


def strip_emphasis(text: str, unescape: bool = False) -> str:
    """Remove Markdown/Fountain emphasis (**bold**, *italic*, __bold__, _underline_).

    Underscores inside words (file_name_here) are left alone. With ``unescape``, Fountain's escaped
    markers (\\* and \\_) are kept as literal characters."""
    for pattern in (_BOLD_STAR, _BOLD_UNDER, _EM_STAR, _EM_UNDER):
        text = pattern.sub(r"\1", text)
    return unescape_emphasis(text) if unescape else text


def unescape_emphasis(text: str) -> str:
    """Fountain's escaped markers back to literal characters: \\* -> *, \\_ -> _."""
    return _ESCAPED_MARK.sub(r"\1", text)


def strip_markdown(text: str) -> str:
    text = _MD_HEADING.sub("", text)
    return strip_emphasis(text).replace("`", "")


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE_END.split(text) if p and p.strip()]
    return parts or ([text.strip()] if text.strip() else [])


def _break_long_word(word: str, width: int) -> list[str]:
    out, cur, cur_w = [], "", 0
    for ch in word:
        w = char_width(ch)
        if cur and cur_w + w > width:
            out.append(cur)
            cur, cur_w = "", 0
        cur += ch
        cur_w += w
    if cur:
        out.append(cur)
    return out


def wrap_words(text: str, width: int) -> list[str]:
    """Greedy word wrap measured in monospace cells."""
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur, cur_w = "", 0
        for word in words:
            ww = display_width(word)
            if ww > width:
                if cur:
                    lines.append(cur)
                pieces = _break_long_word(word, width)
                lines.extend(pieces[:-1])
                cur, cur_w = pieces[-1], display_width(pieces[-1])
                continue
            if not cur:
                cur, cur_w = word, ww
            elif cur_w + 1 + ww <= width:
                cur += " " + word
                cur_w += 1 + ww
            else:
                lines.append(cur)
                cur, cur_w = word, ww
        lines.append(cur)
    return lines or [""]


def wrap_chars(text: str, width: int) -> list[str]:
    """Character wrap for CJK text, keeping simple kinsoku rules."""
    lines: list[str] = []
    for para in text.split("\n"):
        if not para:
            lines.append("")
            continue
        cur, cur_w = "", 0
        for ch in para:
            w = char_width(ch)
            if cur and cur_w + w > width:
                if ch in _NO_LINE_START and cur:
                    # pull the last character down so punctuation doesn't start a line
                    last = cur[-1]
                    cur = cur[:-1]
                    lines.append(cur)
                    cur, cur_w = last, char_width(last)
                elif cur[-1] in _NO_LINE_END and len(cur) > 1:
                    last = cur[-1]
                    lines.append(cur[:-1])
                    cur, cur_w = last, char_width(last)
                else:
                    lines.append(cur.rstrip())
                    cur, cur_w = "", 0
                    if ch == " ":
                        continue
            cur += ch
            cur_w += w
        lines.append(cur)
    return lines or [""]


def wrap_text(text: str, width: int, mode: str = "word") -> list[str]:
    return wrap_chars(text, width) if mode == "char" else wrap_words(text, width)
