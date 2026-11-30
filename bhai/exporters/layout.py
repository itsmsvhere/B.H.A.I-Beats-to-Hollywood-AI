"""Screenplay page geometry and pagination, shared by the PDF and plain-text exporters.

Measurements follow the Final Draft defaults that Scrite also uses: 12-point
Courier (10 characters and 6 lines per inch), a 1.5" left margin and 6" of text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from ..languages import is_fade_in
from ..models import Element
from ..parser import character_name
from ..textutil import upper

LINES_PER_INCH = 6
LINE_PT = 12.0


@dataclass(frozen=True)
class Paper:
    width: float  # inches
    height: float
    top: float = 1.0
    bottom: float = 0.83
    left: float = 1.5
    text_right: float = 7.5  # right edge of the text area, from the left page edge

    @property
    def lines_per_page(self) -> int:
        return self.lines_for(LINE_PT)

    def lines_for(self, line_pt: float) -> int:
        """Lines that fit between the margins at a given line height (points)."""
        return int((self.height - self.top - self.bottom) * 72 / line_pt + 1e-6)


PAPERS = {
    "letter": Paper(8.5, 11.0),
    "a4": Paper(8.27, 11.69, text_right=7.5),
}


@dataclass(frozen=True)
class Geometry:
    left: float  # inches from the page's left edge
    right: float
    before: int  # blank lines before
    upper: bool
    align: str = "L"

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def cells(self) -> int:
        """Width in monospace character cells (10 per inch)."""
        return int(round(self.width * 10))

    @property
    def indent_cells(self) -> int:
        return int(round((self.left - 1.5) * 10))


GEOMETRY: dict[str, Geometry] = {
    "heading": Geometry(1.5, 7.5, 1, True),
    "action": Geometry(1.5, 7.5, 1, False),
    "character": Geometry(3.7, 7.5, 1, True),
    "parenthetical": Geometry(3.0, 5.5, 0, False),
    "dialogue": Geometry(2.5, 6.0, 0, False),
    "transition": Geometry(5.5, 7.5, 1, True, "R"),
    "shot": Geometry(1.5, 7.5, 1, True),
    "fade_in": Geometry(1.5, 7.5, 1, True),  # FADE IN: sits at the left margin
}

# Scripts whose glyphs need more than 12 points of leading at 12-point size.
TALL_SCRIPTS = {"tamil", "devanagari", "japanese", "korean", "chinese"}
TALL_LINE_PT = 15.0


# Characters of those scripts. The browser's page view (core.jsx, TALL_CHAR_RE) uses the same ranges,
# so page counts agree between the Writer, the stats line and the PDF.
TALL_CHAR_RE = re.compile("[\u0900-\u097f\u0b80-\u0bff\u1100-\u11ff\u3000-\u30ff\u3130-\u318f"
                          "\u3400-\u9fff\ua8e0-\ua8ff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]")


def line_height_for(scripts: set[str]) -> float:
    return TALL_LINE_PT if scripts & TALL_SCRIPTS else LINE_PT


def needs_tall_lines(texts) -> bool:
    """True when any text uses an Indic or CJK script, even inside an English script."""
    return any(TALL_CHAR_RE.search(t) for t in texts)

_SENTENCE_END = re.compile(r"[.!?…।。！？][\"'”’)」』）]*$")


@dataclass
class Block:
    kind: str
    lines: list[str]
    before: int
    index: int  # element index
    scene_number: str | None = None
    bold: bool = False


@dataclass
class Row:
    text: str
    kind: str  # element type, or "more" / "contd"
    bold: bool = False
    scene_number: str | None = None
    index: int = -1  # element index, -1 for markers

    @property
    def geometry(self) -> Geometry:
        if self.kind in ("more", "contd"):
            return GEOMETRY["character"]
        return GEOMETRY.get(self.kind, GEOMETRY["action"])


@dataclass
class Page:
    number: int
    rows: list[Row | None] = field(default_factory=list)  # None = blank line


WrapFn = Callable[[str, Geometry, bool], list[str]]


def build_blocks(elements: list[Element], wrap: WrapFn, *, scene_numbers: bool = False,
                 bold_headings: bool = True) -> list[Block]:
    blocks: list[Block] = []
    scene = 0
    for i, el in enumerate(elements):
        text = el.text.strip()
        if not text:
            continue
        kind = el.type
        if kind == "transition" and is_fade_in(text):
            kind = "fade_in"
        geo = GEOMETRY.get(kind, GEOMETRY["action"])
        if geo.upper:
            text = upper(text)
        bold = bold_headings and el.type == "heading"
        number = None
        if el.type == "heading":
            scene += 1
            number = str(scene) if scene_numbers else None
        blocks.append(Block(kind=kind, lines=wrap(text, geo, bold) or [""], before=geo.before,
                            index=i, scene_number=number, bold=bold))
    return blocks


class Paginator:
    """Lays blocks onto pages following common screenplay rules.

    * a scene heading is never the last thing on a page;
    * a character cue keeps at least two lines of its speech with it;
    * long speeches break between lines with (MORE) and NAME (CONT'D);
    * long action breaks only with at least two lines on each side,
      preferably at the end of a sentence.
    """

    def __init__(self, lines_per_page: int, more: str = "(MORE)", contd: str = "(CONT'D)"):
        self.lpp = lines_per_page
        self.more = more
        self.contd = contd
        self.pages: list[Page] = []
        self.page = Page(number=1)
        self.used = 0

    # helpers ----------------------------------------------------------------
    def _new_page(self) -> None:
        self.pages.append(self.page)
        self.page = Page(number=len(self.pages) + 1)
        self.used = 0

    def _space(self, before: int) -> int:
        return before if self.used > 0 else 0

    def _put(self, rows: list[Row], before: int) -> None:
        for _ in range(self._space(before)):
            self.page.rows.append(None)
            self.used += 1
        for row in rows:
            self.page.rows.append(row)
            self.used += 1

    def _rows(self, block: Block) -> list[Row]:
        return [Row(text=ln, kind=block.kind, bold=block.bold,
                    scene_number=block.scene_number if k == 0 else None, index=block.index)
                for k, ln in enumerate(block.lines)]

    def _free(self, before: int) -> int:
        return self.lpp - self.used - self._space(before)

    # main -------------------------------------------------------------------
    def run(self, blocks: list[Block]) -> list[Page]:
        i = 0
        while i < len(blocks):
            b = blocks[i]
            if b.kind == "character":
                j = i + 1
                while j < len(blocks) and blocks[j].kind in ("parenthetical", "dialogue"):
                    j += 1
                self._speech(blocks[i:j])
                i = j
                continue
            if b.kind in ("heading", "shot"):
                nxt = blocks[i + 1] if i + 1 < len(blocks) else None
                keep = (nxt.before + min(2, len(nxt.lines))) if nxt else 0
                if self.used > 0 and self._free(b.before) < len(b.lines) + keep:
                    self._new_page()
                self._put(self._rows(b), b.before)
                i += 1
                continue
            self._flowing(b)
            i += 1
        if self.page.rows or not self.pages:
            self.pages.append(self.page)
        return self.pages

    def _flowing(self, b: Block) -> None:
        rows = self._rows(b)
        before = b.before
        while rows:
            free = self._free(before)
            if len(rows) <= free:
                self._put(rows, before)
                return
            if self.used > 0 and (free < 2 or len(rows) - free < 2):
                self._new_page()
                before = 0
                continue
            cut = max(1, min(free, len(rows) - 2)) if self.used > 0 else free
            for k in range(cut, 1, -1):  # prefer a sentence end
                if _SENTENCE_END.search(rows[k - 1].text):
                    cut = k
                    break
            self._put(rows[:cut], before)
            rows = rows[cut:]
            self._new_page()
            before = 0

    def _speech(self, unit: list[Block]) -> None:
        cue = unit[0]
        rows: list[Row] = []
        breakable: list[bool] = []  # may the page break after this row?
        for blk in unit:
            r = self._rows(blk)
            rows.extend(r)
            breakable.extend([blk.kind == "dialogue"] * len(r))
        n_cue = len(cue.lines)
        before = cue.before
        cue_text = " ".join(cue.lines).strip() or character_name(cue.lines[0] if cue.lines else "")
        contd_text = cue_text if self.contd in cue_text else f"{cue_text} {self.contd}"
        first = True
        while rows:
            free = self._free(before)
            if len(rows) <= free:
                self._put(rows, before)
                return
            # Need room for (MORE): find the latest row we can stop after.
            limit = free - 1
            min_rows = (n_cue + 2) if first else 3
            cut = None
            fallback = None
            for k in range(min(limit, len(rows) - 2), min_rows - 1, -1):
                if not breakable[k - 1]:
                    continue
                if fallback is None:
                    fallback = k
                if _SENTENCE_END.search(rows[k - 1].text):
                    cut = k
                    break
            cut = cut or fallback
            if cut is None:
                if self.used > 0:
                    self._new_page()
                    before = 0
                    continue
                cut = max(1, limit)  # a speech longer than a page with no good break
            self._put(rows[:cut] + [Row(text=self.more, kind="more")], before)
            rows, breakable = rows[cut:], breakable[cut:]
            self._new_page()
            rows = [Row(text=contd_text, kind="contd")] + rows
            breakable = [False] + breakable
            before = 0
            first = False


def paginate(blocks: list[Block], lines_per_page: int) -> list[Page]:
    return Paginator(lines_per_page).run(blocks)


def runtime_label(pages: float) -> str:
    """Screen time at the usual one minute per page."""
    seconds = int(round(pages * 60))
    if seconds < 60:
        return f"{seconds}s"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {sec:02d}s" if sec else f"{minutes}m"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m"
