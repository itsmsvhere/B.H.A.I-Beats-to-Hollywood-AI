import io
import xml.etree.ElementTree as ET

import pytest
from docx import Document
from pypdf import PdfReader

from bhai.exporters import estimate_pages, export, safe_filename, stats
from bhai.exporters.layout import GEOMETRY, Block, paginate
from bhai.importers import import_document
from bhai.languages import LANGUAGES
from bhai.models import ExportOptions

from .fixtures import english, other, tamil


def test_txt_layout_matches_industry_indents():
    data, mime, name = export(english(long_speech=False), "txt")
    text = data.decode("utf-8")
    assert name == "Leave Her.txt" and mime.startswith("text/plain")
    lines = text.splitlines()
    assert any(ln == " " * 22 + "SHARMILI" for ln in lines)  # character at 3.7"
    assert any(ln == " " * 10 + "Leave her." for ln in lines)  # dialogue at 2.5"
    assert any(ln == " " * 15 + "(smiling, not kindly)" for ln in lines)  # parenthetical at 3.0"
    assert any(ln.rstrip().endswith("FADE OUT.") and len(ln) == 60 for ln in lines)  # right aligned
    assert all(len(ln) <= 60 for ln in lines)


def test_fountain_roundtrip():
    sp = english(long_speech=False)
    data, _, _ = export(sp, "fountain")
    back, fmt = import_document("x.fountain", data.decode())
    assert fmt == "fountain"
    assert back.title_page.title == "Leave Her"
    assert [(e.type, e.text) for e in back.elements] == [(e.type, e.text) for e in sp.elements]


def test_fountain_forces_non_latin_elements():
    data, _, _ = export(tamil(), "fountain")
    text = data.decode()
    assert "@மீரா" in text and ".EXT. " not in text
    back, _ = import_document("t.fountain", text)
    assert [e.type for e in back.elements] == [e.type for e in tamil().elements]


def test_fdx_structure_and_roundtrip():
    sp = english(long_speech=False)
    data, mime, name = export(sp, "fdx", ExportOptions(scene_numbers=True))
    root = ET.fromstring(data)
    assert root.tag == "FinalDraft" and root.get("DocumentType") == "Script"
    paras = root.find("Content").findall("Paragraph")
    assert paras[1].get("Type") == "Scene Heading" and paras[1].get("Number") == "1"
    assert {p.get("Type") for p in paras} >= {"Action", "Character", "Dialogue", "Parenthetical",
                                              "Transition"}
    names = [c.text for c in root.find("SmartType/Characters")]
    assert names == ["SHARMILI", "FAIZAL"]
    back, fmt = import_document(name, data.decode())
    assert fmt == "fdx" and back.title_page.title == "LEAVE HER"
    assert [(e.type, e.text) for e in back.elements] == [(e.type, e.text) for e in sp.elements]


def test_fdx_marks_tamil_runs_with_a_tamil_font():
    data, _, _ = export(tamil(), "fdx")
    root = ET.fromstring(data)
    heading = root.find("Content").findall("Paragraph")[0]
    runs = [(t.get("Font"), t.text) for t in heading.findall("Text")]
    assert runs[0] == ("Courier Final Draft", "EXT. ")
    assert runs[1][0] == "Nirmala UI" and runs[1][1].startswith("ரயில்")


def test_docx_styles_and_page_setup():
    data, _, _ = export(english(long_speech=False), "docx")
    doc = Document(io.BytesIO(data))
    body = [p for p in doc.paragraphs if p.style.name in ("Scene Heading", "Character", "Dialogue")]
    assert body[0].style.name == "Scene Heading" and body[0].text == "INT. SHARMILI'S FLAT - NIGHT"
    char = doc.styles["Character"].paragraph_format
    assert round(char.left_indent.inches, 2) == 2.2
    dialogue = doc.styles["Dialogue"].paragraph_format
    assert round(dialogue.left_indent.inches, 2) == 1.0 and round(dialogue.right_indent.inches, 2) == 1.5
    sec = doc.sections[-1]
    assert round(sec.left_margin.inches, 2) == 1.5 and round(sec.page_width.inches, 2) == 8.5
    assert len(doc.sections) == 2  # title page + script


def test_pdf_pagination_more_and_contd():
    data, mime, _ = export(english(), "pdf")
    assert mime == "application/pdf"
    reader = PdfReader(io.BytesIO(data))
    pages = [p.extract_text() for p in reader.pages]
    assert "LEAVE HER" in pages[0]  # title page
    joined = "\n".join(pages)
    assert "(MORE)" in joined and "MUTHUVEL PANDIAN (V.O.) (CONT'D)" in joined
    assert "2." in pages[2].splitlines()[0] or pages[2].strip().startswith("2.")
    meta = reader.metadata
    assert meta.title == "Leave Her" and "B.H.A.I" in (meta.creator or "")


@pytest.mark.parametrize("language", [lang.code for lang in LANGUAGES])
def test_pdf_renders_every_language(language):
    sp = tamil() if language == "Tamil" else other(language)
    data, _, _ = export(sp, "pdf")
    reader = PdfReader(io.BytesIO(data))
    assert len(reader.pages) == 2
    fonts = set()
    for page in reader.pages:
        res = page.get("/Resources", {}).get("/Font", {})
        fonts.update(str(f.get_object().get("/BaseFont")) for f in res.values())
    expected = {"Tamil": "NotoSansTamil", "Hindi": "NotoSansDevanagari", "Japanese": "NotoSansJP",
                "Korean": "NotoSansKR", "Mandarin": "NotoSansSC", "Russian": "Cousine"}.get(language,
                                                                                          "CourierPrime")
    assert any(expected in f for f in fonts), fonts


def test_paginator_keeps_heading_with_following_text():
    blocks = [Block(kind="action", lines=["x"] * 52, before=1, index=0),
              Block(kind="heading", lines=["INT. A - DAY"], before=1, index=1),
              Block(kind="action", lines=["y", "y"], before=1, index=2)]
    pages = paginate(blocks, 55)
    assert len(pages) == 2
    assert pages[1].rows[0].text == "INT. A - DAY"


def test_paginator_moves_short_speech_instead_of_splitting():
    blocks = [Block(kind="action", lines=["x"] * 51, before=1, index=0),
              Block(kind="character", lines=["TOM"], before=1, index=1),
              Block(kind="dialogue", lines=["a", "b", "c"], before=0, index=2)]
    pages = paginate(blocks, 55)
    assert [r.text for r in pages[1].rows if r] == ["TOM", "a", "b", "c"]
    assert all(r is None or r.kind != "more" for r in pages[0].rows)


def test_stats_and_estimates():
    s = stats(english())
    assert s["scenes"] == 33 and s["pages"] > 2
    assert estimate_pages(english(long_speech=False)) < 1.5
    assert GEOMETRY["dialogue"].cells == 35


def test_safe_filename():
    assert safe_filename('a/b:c*?"<>|') == "a b c"
    assert safe_filename("கடைசி ரயில்") == "கடைசி ரயில்"
    assert safe_filename("CON") == "_CON"
    assert safe_filename("") == "screenplay"


def test_pdf_still_exports_tamil_without_harfbuzz(monkeypatch):
    import sys

    from bhai.exporters import pdf as pdf_module
    monkeypatch.setitem(sys.modules, "uharfbuzz", None)  # import now raises ImportError
    pdf_module._shaping_available.cache_clear()
    try:
        data, mime, _ = export(tamil(), "pdf", ExportOptions())
        assert mime == "application/pdf"
        assert len(PdfReader(io.BytesIO(data)).pages) >= 1
    finally:
        pdf_module._shaping_available.cache_clear()
