"""Split long stories into pieces a model can adapt one at a time."""

from __future__ import annotations

import re

from .textutil import split_sentences

_SCENE_BREAK = re.compile(r"^\s*(?:(?:\*\s*){3,}|(?:#\s*){1,3}|~{3,}|-{3,}|•\s*•\s*•|_{3,})\s*$")


def _paragraphs(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) == 1 and "\n" in paras[0]:
        paras = [p.strip() for p in paras[0].split("\n") if p.strip()]
    return paras


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    pieces: list[str] = []
    cur = ""
    for sentence in split_sentences(paragraph):
        while len(sentence) > max_chars:  # a single enormous sentence
            pieces.append((cur + " " + sentence[:max_chars]).strip() if cur else sentence[:max_chars])
            cur = ""
            sentence = sentence[max_chars:]
        if cur and len(cur) + 1 + len(sentence) > max_chars:
            pieces.append(cur)
            cur = sentence
        else:
            cur = (cur + " " + sentence).strip()
    if cur:
        pieces.append(cur)
    return pieces


def split_story(text: str, target_chars: int, max_chars: int | None = None) -> list[str]:
    """Pack paragraphs into chunks of about `target_chars`, preferring scene breaks."""
    max_chars = max_chars or int(target_chars * 1.3)
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0

    def flush() -> None:
        nonlocal cur, cur_len
        if cur:
            chunks.append("\n\n".join(cur))
        cur, cur_len = [], 0

    for para in _paragraphs(text):
        if _SCENE_BREAK.match(para):
            if cur_len >= target_chars * 0.5:
                flush()
            continue
        for piece in _split_long(para, max_chars):
            if cur and cur_len + len(piece) > target_chars:
                flush()
            cur.append(piece)
            cur_len += len(piece) + 2
    flush()
    # Avoid a tiny last chunk: fold it into the previous one if it fits.
    if len(chunks) >= 2 and len(chunks[-1]) < target_chars * 0.25 \
            and len(chunks[-2]) + len(chunks[-1]) <= max_chars:
        chunks[-2] = chunks[-2] + "\n\n" + chunks.pop()
    return chunks or [text.strip()]


def chunk_target(provider: str, output_factor: float, num_ctx: int = 8192) -> int:
    """How many story characters to send per request for an engine and language."""
    if provider == "gemini":
        base = 9000
    elif provider == "groq":
        base = 2600  # free-tier tokens-per-minute limits are tight
    else:
        # Local model: leave room in the context window for the prompt and the output.
        budget_tokens = max(2000, num_ctx - 1800)
        base = int(budget_tokens * 4 / (1 + 1.3 * output_factor))
        base = min(base, 4200)
    return max(1200, int(base / max(1.0, output_factor ** 0.5)))
