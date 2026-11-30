"""Microsoft Word (.docx) exporter with real screenplay paragraph styles."""

from __future__ import annotations

import io

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

from ..languages import Language, get_language
from ..models import ExportOptions, Screenplay
from ..textutil import upper
from .layout import GEOMETRY, PAPERS

LATIN_FONT = "Courier New"
STYLE_NAMES = {
    "heading": "Scene Heading", "action": "Action", "character": "Character",
    "parenthetical": "Parenthetical", "dialogue": "Dialogue", "transition": "Transition",
    "shot": "Shot",
}


def _set_run_fonts(rpr, lang: Language) -> None:
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    fonts.set(qn("w:ascii"), LATIN_FONT)
    fonts.set(qn("w:hAnsi"), LATIN_FONT)
    fonts.set(qn("w:eastAsia"), lang.docx_east_asia or LATIN_FONT)
    fonts.set(qn("w:cs"), lang.docx_complex or LATIN_FONT)
    lang_el = rpr.find(qn("w:lang"))
    if lang_el is None:
        lang_el = OxmlElement("w:lang")
        rpr.append(lang_el)
    lang_el.set(qn("w:val"), "en-US")
    if lang.docx_east_asia:
        lang_el.set(qn("w:eastAsia"), {"ja": "ja-JP", "ko": "ko-KR", "zh": "zh-CN"}.get(lang.iso, "en-US"))
    if lang.docx_complex:
        lang_el.set(qn("w:bidi"), {"ta": "ta-IN", "hi": "hi-IN"}.get(lang.iso, "en-US"))
    if lang.script in ("latin", "cyrillic"):
        lang_el.set(qn("w:val"), {"es": "es-ES", "fr": "fr-FR", "de": "de-DE", "pt": "pt-BR",
                                  "ru": "ru-RU"}.get(lang.iso, "en-US"))


def _size(rpr, pt: float) -> None:
    for tag in ("w:sz", "w:szCs"):
        el = rpr.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            rpr.append(el)
        el.set(qn("w:val"), str(int(pt * 2)))


def _add_page_number_field(paragraph) -> None:
    run = paragraph.add_run()
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)
    paragraph.add_run(".")


def _setup_section(section, paper_key: str) -> None:
    paper = PAPERS[paper_key]
    section.page_width = Inches(paper.width)
    section.page_height = Inches(paper.height)
    section.left_margin = Inches(paper.left)
    section.right_margin = Inches(paper.width - paper.text_right)
    section.top_margin = Inches(paper.top)
    section.bottom_margin = Inches(paper.bottom)
    section.header_distance = Inches(0.5)
    section.footer_distance = Inches(0.4)


def export_docx(sp: Screenplay, options: ExportOptions) -> bytes:
    lang = get_language(sp.language)
    complex_script = bool(lang.docx_complex or lang.docx_east_asia)
    doc = Document()

    normal = doc.styles["Normal"]
    normal.font.name = LATIN_FONT
    normal.font.size = Pt(12)
    _set_run_fonts(normal.element.get_or_add_rPr(), lang)
    _size(normal.element.get_or_add_rPr(), 12)
    npf = normal.paragraph_format
    npf.space_before = Pt(0)
    npf.space_after = Pt(0)
    npf.line_spacing = Pt(12)
    npf.line_spacing_rule = WD_LINE_SPACING.AT_LEAST if complex_script else WD_LINE_SPACING.EXACTLY

    paper = PAPERS[options.paper]
    styles = {}
    for etype, name in STYLE_NAMES.items():
        geo = GEOMETRY[etype]
        style = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = normal
        style.quick_style = True
        pf = style.paragraph_format
        pf.left_indent = Inches(max(0.0, geo.left - paper.left))
        pf.right_indent = Inches(max(0.0, paper.text_right - geo.right))
        pf.space_before = Pt(12 * geo.before)
        pf.space_after = Pt(0)
        pf.widow_control = True
        if geo.align == "R":
            pf.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if etype in ("heading", "character", "parenthetical", "shot"):
            pf.keep_with_next = True
        if etype == "heading" and options.bold_headings:
            style.font.bold = True
        if geo.upper:
            style.font.all_caps = True
        styles[etype] = style

    section = doc.sections[0]
    _setup_section(section, options.paper)
    tp = sp.title_page

    if options.title_page and tp.has_content():
        def centered(text: str, *, before: float = 0, bold: bool = False) -> None:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(before)
            r = p.add_run(text)
            r.bold = bold

        centered(upper(tp.title.strip() or "UNTITLED"), before=12 * 20, bold=True)
        if tp.author.strip():
            centered(tp.credit.strip() or "Written by", before=24)
            centered(tp.author.strip(), before=12)
        for src in tp.source.strip().splitlines():
            centered(src, before=12)
        tail = tp.contact.strip().splitlines()
        if tail or tp.draft_date.strip():
            first = True
            for c in tail:
                p = doc.add_paragraph(c)
                if first:
                    p.paragraph_format.space_before = Pt(12 * 16)
                    first = False
            if tp.draft_date.strip():
                p = doc.add_paragraph(tp.draft_date.strip())
                if first:
                    p.paragraph_format.space_before = Pt(12 * 16)
        section = doc.add_section(WD_SECTION.NEW_PAGE)
        _setup_section(section, options.paper)

    # Script pages: number from 1, with no number on the first page.
    section.different_first_page_header_footer = True
    header = section.header
    header.is_linked_to_previous = False
    hp = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _add_page_number_field(hp)
    pg = OxmlElement("w:pgNumType")
    pg.set(qn("w:start"), "1")
    section._sectPr.append(pg)

    scene = 0
    first_para = True
    for el in sp.elements:
        text = el.text.strip()
        if not text:
            continue
        p = doc.add_paragraph(style=styles.get(el.type, styles["action"]))
        if first_para:
            p.paragraph_format.space_before = Pt(0)
            first_para = False
        if el.type == "heading":
            scene += 1
            if options.scene_numbers:
                text = f"{scene}. {text}"
        lines = text.split("\n")
        for k, line in enumerate(lines):
            run = p.add_run(line)
            if k < len(lines) - 1:
                run.add_break()

    if first_para:  # an empty screenplay still opens cleanly
        doc.add_paragraph(style=styles["action"])

    core = doc.core_properties
    core.title = tp.title.strip() or "Untitled Screenplay"
    core.author = tp.author.strip()
    core.comments = "Created with B.H.A.I"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
