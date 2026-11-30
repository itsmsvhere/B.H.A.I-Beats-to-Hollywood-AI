"""PDF exporter: industry page layout, bundled fonts, HarfBuzz shaping for Indic scripts."""

from __future__ import annotations

import logging
import re
import warnings
from functools import lru_cache

from fpdf import FPDF

from .. import APP_NAME, __version__
from ..fonts import COMPLEX_SCRIPTS, font_chain, font_path, fonts_needed, has_style, split_runs
from ..languages import get_language
from ..models import ExportOptions, Screenplay
from ..textutil import upper
from .layout import PAPERS, Geometry, Page, Row, build_blocks, line_height_for, paginate

log = logging.getLogger("bhai.pdf")


@lru_cache(maxsize=1)
def _shaping_available() -> bool:
    """Tamil and Devanagari need HarfBuzz to order and join their glyphs correctly."""
    try:
        import uharfbuzz  # noqa: F401
    except ImportError:
        log.warning("uharfbuzz is not installed: Tamil/Hindi PDFs will not be shaped. pip install uharfbuzz")
        return False
    return True


_TOKEN_RE = re.compile(r"[A-Za-z0-9À-ɏЀ-ӿ'’.,:;!?\-–—()\"“”]+|\s+|.", re.DOTALL)
_NO_LINE_START = set("、。，．・：；？！ー）」』】〕〉》…‥々!),.:;?]}%")
_NO_LINE_END = set("（「『【〔〈《([{")


class PdfRenderer:
    def __init__(self, sp: Screenplay, options: ExportOptions):
        self.sp = sp
        self.options = options
        self.lang = get_language(sp.language)
        self.paper = PAPERS[options.paper]
        pdf = FPDF(unit="pt", format=(self.paper.width * 72, self.paper.height * 72))
        pdf.set_auto_page_break(False)
        pdf.set_margins(0, 0, 0)
        pdf.c_margin = 0
        tp = sp.title_page
        pdf.set_title(tp.title.strip() or "Untitled Screenplay")
        if tp.author.strip():
            pdf.set_author(tp.author.strip())
        pdf.set_creator(f"{APP_NAME} {__version__}")
        pdf.set_lang(self.lang.iso)
        self.pdf = pdf

        texts = [el.text for el in sp.elements] + [tp.title, tp.author, tp.credit, tp.source,
                                                   tp.contact, tp.draft_date, "(MORE) (CONT'D) 0123456789."]
        self.chain = fonts_needed(texts, font_chain(self.lang.pdf_fonts))
        for key in self.chain:
            for style in ("", "B"):
                path = font_path(key, style if has_style(key, style) else "")
                if path is not None:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        pdf.add_font(self._family(key), style, str(path))
        self.line_pt = line_height_for(set(self.chain))
        self.shaping = any(k in COMPLEX_SCRIPTS for k in self.chain) and _shaping_available()
        if self.shaping:
            pdf.set_text_shaping(True)
        self._cache: dict[tuple[str, bool], float] = {}
        self._runs_cache: dict[str, list[tuple[str, str]]] = {}

    # ── measuring ──────────────────────────────────────────────────────────
    @staticmethod
    def _family(key: str) -> str:
        return f"bhai-{key}"

    def _style(self, key: str, bold: bool) -> str:
        return "B" if bold and has_style(key, "B") else ""

    def _runs(self, text: str) -> list[tuple[str, str]]:
        runs = self._runs_cache.get(text)
        if runs is None:
            runs = split_runs(text, self.chain)
            if len(self._runs_cache) < 20000:
                self._runs_cache[text] = runs
        return runs

    def measure(self, text: str, bold: bool = False) -> float:
        key = (text, bold)
        if key in self._cache:
            return self._cache[key]
        width = 0.0
        for font, chunk in self._runs(text):
            self.pdf.set_font(self._family(font), self._style(font, bold), 12)
            width += self.pdf.get_string_width(chunk)
        if len(self._cache) < 50000:
            self._cache[key] = width
        return width

    def wrap(self, text: str, geo: Geometry, bold: bool) -> list[str]:
        limit = geo.width * 72 + 0.01
        lines: list[str] = []
        for para in text.split("\n"):
            lines.extend(self._wrap_para(para.strip(), limit, bold))
        return lines

    def _wrap_para(self, text: str, limit: float, bold: bool) -> list[str]:
        if not text:
            return [""]
        if self.measure(text, bold) <= limit:
            return [text]
        char_mode = self.lang.wrap == "char"
        tokens = _TOKEN_RE.findall(text) if char_mode else re.findall(r"\S+|\s+", text)
        lines: list[str] = []
        cur = ""
        for tok in tokens:
            if not cur and tok.isspace():
                continue
            candidate = cur + tok
            if self.measure(candidate.rstrip(), bold) <= limit:
                cur = candidate
                continue
            if tok.isspace():
                lines.append(cur.rstrip())
                cur = ""
                continue
            if not cur:
                # a single token wider than the line: break it by characters
                piece = ""
                for ch in tok:
                    if piece and self.measure(piece + ch, bold) > limit:
                        lines.append(piece)
                        piece = ""
                    piece += ch
                cur = piece
                continue
            if char_mode and tok[0] in _NO_LINE_START and len(cur.rstrip()) > 1:
                # keep closing punctuation with the previous character
                carry = cur.rstrip()[-1]
                lines.append(cur.rstrip()[:-1])
                cur = carry + tok
                continue
            if char_mode and cur.rstrip() and cur.rstrip()[-1] in _NO_LINE_END and len(cur.rstrip()) > 1:
                carry = cur.rstrip()[-1]
                lines.append(cur.rstrip()[:-1])
                cur = carry + tok
                continue
            lines.append(cur.rstrip())
            cur = tok
        if cur.strip():
            lines.append(cur.rstrip())
        return lines or [""]

    # ── drawing ────────────────────────────────────────────────────────────
    def draw_text(self, text: str, x_left: float, y: float, *, bold: bool = False,
                  align: str = "L", right: float | None = None) -> None:
        """Draw text with its left edge at x_left (pt), or right-aligned at `right`."""
        if not text:
            return
        if align == "R" and right is not None:
            x_left = right - self.measure(text, bold)
        elif align == "C" and right is not None:
            x_left = x_left + (right - x_left - self.measure(text, bold)) / 2
        x = x_left
        for font, chunk in self._runs(text):
            self.pdf.set_font(self._family(font), self._style(font, bold), 12)
            w = self.pdf.get_string_width(chunk)
            self.pdf.set_xy(x, y)
            self.pdf.cell(w=w + 0.01, h=self.line_pt, text=chunk)
            x += w

    def _row(self, row: Row, y: float) -> None:
        geo = row.geometry
        left = geo.left * 72
        right = geo.right * 72
        self.draw_text(row.text, left, y, bold=row.bold, align=geo.align, right=right)
        if row.scene_number:
            num = row.scene_number
            self.draw_text(num, 0, y, bold=row.bold, align="R", right=(self.paper.left - 0.35) * 72)
            self.draw_text(num, (self.paper.text_right + 0.3) * 72, y, bold=row.bold)

    def title_page(self) -> None:
        tp = self.sp.title_page
        pdf = self.pdf
        pdf.add_page()
        left = self.paper.left * 72
        right = self.paper.text_right * 72
        y = 3.5 * 72  # about a third of the way down the page
        title = upper(tp.title.strip() or "UNTITLED")
        geo = Geometry(self.paper.left, self.paper.text_right, 0, True)
        for line in self.wrap(title, geo, True):
            self.draw_text(line, left, y, bold=True, align="C", right=right)
            y += self.line_pt
        if tp.author.strip():
            y += 2 * self.line_pt
            self.draw_text(tp.credit.strip() or "Written by", left, y, align="C", right=right)
            y += 2 * self.line_pt
            self.draw_text(tp.author.strip(), left, y, align="C", right=right)
            y += self.line_pt
        for src in tp.source.strip().splitlines():
            y += self.line_pt
            for line in self.wrap(src, geo, False):
                self.draw_text(line, left, y, align="C", right=right)
                y += self.line_pt
        bottom = (self.paper.height - self.paper.bottom) * 72
        contact = [c for c in tp.contact.strip().splitlines() if c.strip()]
        yb = bottom - self.line_pt * max(1, len(contact))
        for c in contact:
            self.draw_text(c, left, yb)
            yb += self.line_pt
        if tp.draft_date.strip():
            self.draw_text(tp.draft_date.strip(), left, bottom - self.line_pt, align="R", right=right)

    def render(self) -> bytes:
        blocks = build_blocks(self.sp.elements, self.wrap, scene_numbers=self.options.scene_numbers,
                              bold_headings=self.options.bold_headings)
        pages: list[Page] = paginate(blocks, self.paper.lines_for(self.line_pt))
        if self.options.title_page and self.sp.title_page.has_content():
            self.title_page()
        top = self.paper.top * 72
        for page in pages:
            self.pdf.add_page()
            if page.number > 1:
                self.draw_text(f"{page.number}.", 0, 0.5 * 72 - 6, align="R",
                               right=self.paper.text_right * 72)
            y = top
            for row in page.rows:
                if row is not None:
                    self._row(row, y)
                y += self.line_pt
        self.page_count = len(pages)
        return bytes(self.pdf.output())


def export_pdf(sp: Screenplay, options: ExportOptions) -> bytes:
    return PdfRenderer(sp, options).render()
