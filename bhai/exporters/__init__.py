"""Export a screenplay to PDF, Word, Final Draft, plain text or Fountain."""

from __future__ import annotations

import re
import unicodedata

from ..languages import get_language
from ..models import ExportOptions, Screenplay
from ..textutil import wrap_text
from .docx import export_docx
from .fdx import export_fdx
from .layout import (PAPERS, TALL_LINE_PT, TALL_SCRIPTS, build_blocks, needs_tall_lines, paginate,
                     runtime_label)
from .pdf import export_pdf
from .text import export_fountain, export_txt

FORMATS = {
    "pdf": (export_pdf, "application/pdf", "pdf"),
    "docx": (export_docx,
             "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    "fdx": (export_fdx, "application/xml", "fdx"),
    "txt": (export_txt, "text/plain; charset=utf-8", "txt"),
    "fountain": (export_fountain, "text/plain; charset=utf-8", "fountain"),
}


def safe_filename(name: str, default: str = "screenplay") -> str:
    """A filename that is valid on Windows, macOS and Linux (keeps non-Latin letters).

    Removes path and shell characters, control characters and invisible format characters such as
    the right-to-left override, which can make "report\u202eFDP.exe" look like "reportexe.PDF"."""
    name = unicodedata.normalize("NFC", name or "").strip()
    name = "".join(" " if unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") else ch for ch in name)
    name = re.sub(r'[\\/:*?"<>|]+', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if name.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                        *(f"LPT{i}" for i in range(1, 10))}:
        name = f"_{name}"
    return (name[:80].strip(" .") or default)


def export(sp: Screenplay, fmt: str, options: ExportOptions | None = None) -> tuple[bytes, str, str]:
    """Return (file bytes, MIME type, filename)."""
    options = options or ExportOptions()
    if fmt not in FORMATS:
        raise ValueError(f"Unknown export format: {fmt}")
    fn, mime, ext = FORMATS[fmt]
    data = fn(sp, options)
    base = safe_filename(options.filename or sp.title_page.title or "Untitled Screenplay")
    return data, mime, f"{base}.{ext}"


def ascii_filename(filename: str) -> str:
    """The plain-ASCII fallback for a Content-Disposition header ("Café.pdf" -> "Cafe.pdf").

    Never just ".pdf": a name that is all non-Latin letters falls back to "screenplay.pdf"."""
    stem, dot, ext = filename.rpartition(".")
    if not dot:
        stem, ext = filename, ""
    plain = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode()
    plain = re.sub(r"\s+", " ", plain).strip(" .") or "screenplay"
    return f"{plain}.{ext}" if ext else plain


def estimate_pages(sp: Screenplay, paper: str = "letter") -> float:
    """Fast page estimate (monospace cells, same rules as the PDF paginator)."""
    if not sp.elements:
        return 0.0
    lang = get_language(sp.language)
    blocks = build_blocks(sp.elements, lambda text, geo, bold: wrap_text(text, geo.cells, lang.wrap))
    tall = lang.script in TALL_SCRIPTS or needs_tall_lines(e.text for e in sp.elements)
    lpp = PAPERS[paper].lines_for(TALL_LINE_PT) if tall else PAPERS[paper].lines_per_page
    pages = paginate(blocks, lpp)
    if not pages:
        return 0.0
    last = pages[-1]
    fraction = len(last.rows) / lpp
    return round(len(pages) - 1 + max(fraction, 0.05), 2)


def stats(sp: Screenplay) -> dict:
    pages = estimate_pages(sp)
    return {
        "pages": pages,
        "runtime": runtime_label(pages),
        "scenes": sum(1 for e in sp.elements if e.type == "heading"),
        "elements": len(sp.elements),
        "words": sum(len(e.text.split()) for e in sp.elements),
    }
