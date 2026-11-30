"""Property-based tests (Hypothesis): invariants that must hold for any input, not just the examples.

Hypothesis generates hundreds of inputs per property and shrinks any failure to the smallest example.
On v1.0 these found the control-character export crash within the first few examples.
"""

from __future__ import annotations

import io
import string

import pytest
from defusedxml import ElementTree as SafeET
from docx import Document
from hypothesis import HealthCheck, given, settings, strategies as st

from bhai.exporters import export
from bhai.importers import import_document
from bhai.models import ELEMENT_TYPES, Element, ExportOptions, Screenplay, TitlePage
from bhai.parser import parse_text

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")  # fpdf2 notes glyphs a font lacks

FAST = settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
SLOW = settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])

any_text = st.text(max_size=300)  # every code point Hypothesis can draw, surrogates and controls included
elements = st.lists(st.builds(lambda t, x: Element(type=t, text=x), st.sampled_from(ELEMENT_TYPES), any_text),
                    min_size=1, max_size=12)


@FAST
@given(any_text)
def test_element_text_is_always_writable(text):
    """Whatever the browser sends, the stored text is valid UTF-8 and valid XML 1.0 character data."""
    clean = Element(text=text).text
    clean.encode("utf-8")
    assert not any(ord(c) < 32 and c not in "\t\n" for c in clean)
    assert "￾" not in clean and "￿" not in clean
    assert Element(text=clean).text == clean  # cleaning twice changes nothing


@SLOW
@given(elements, any_text)
def test_every_format_exports_any_script(els, title):
    sp = Screenplay(title_page=TitlePage(title=title, author="A"), elements=els)
    for fmt in ("pdf", "docx", "fdx", "txt", "fountain"):
        data, _, name = export(sp, fmt, ExportOptions())
        assert data and name.endswith("." + fmt)
        if fmt == "fdx":
            SafeET.fromstring(data)
        elif fmt == "docx":
            Document(io.BytesIO(data))


@FAST
@given(st.text(max_size=2000))
def test_parser_never_fails_and_returns_clean_elements(text):
    for el in parse_text(text, strict=False):
        assert el.type in ELEMENT_TYPES
        assert el.text.strip()
        el.text.encode("utf-8")


@FAST
@given(st.text(max_size=2000), st.sampled_from(["a.fountain", "a.txt", "a.fdx", "notes"]))
def test_import_never_crashes(content, filename):
    try:
        sp, fmt = import_document(filename, content)
    except ValueError:
        return  # a clean "couldn't read this" is fine; any other exception is a bug
    assert fmt in ("fdx", "fountain", "tagged", "text")
    assert all(e.text.strip() for e in sp.elements)


# A screenplay made of well-formed parts: Fountain must give back exactly what it was given.
WORD = st.text(alphabet=string.ascii_letters + "*_", min_size=1, max_size=9).filter(lambda w: w.strip("*_"))
SENTENCE = st.lists(WORD, min_size=2, max_size=10).map(lambda ws: " ".join(ws).capitalize() + ".")
NAME = st.text(alphabet=string.ascii_uppercase, min_size=3, max_size=10)
PLACE = st.text(alphabet=string.ascii_uppercase + " ", min_size=3, max_size=16).map(
    lambda s: " ".join(s.split())).filter(bool)


@st.composite
def scripts(draw):
    els = []
    for _ in range(draw(st.integers(1, 3))):
        els.append(Element(type="heading", text=f"INT. {draw(PLACE)} - DAY"))
        els.append(Element(type="action", text=draw(SENTENCE)))
        for _ in range(draw(st.integers(0, 2))):
            els.append(Element(type="character", text=draw(NAME)))
            els.append(Element(type="dialogue", text=draw(SENTENCE)))
    return els


@FAST
@given(scripts())
def test_fountain_round_trip_is_lossless(els):
    data, _, _ = export(Screenplay(elements=els), "fountain", ExportOptions(title_page=False))
    back, fmt = import_document("x.fountain", data.decode("utf-8"))
    assert [(e.type, e.text) for e in back.elements] == [(e.type, e.text) for e in els]


@FAST
@given(scripts())
def test_fdx_round_trip_is_lossless(els):
    data, _, _ = export(Screenplay(elements=els), "fdx", ExportOptions(title_page=False))
    back, fmt = import_document("x.fdx", data.decode("utf-8"))
    assert fmt == "fdx"
    assert [(e.type, e.text) for e in back.elements] == [(e.type, e.text) for e in els]
