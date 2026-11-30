"""Final Draft (.fdx) import."""

from __future__ import annotations

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from ..models import Element, Screenplay, TitlePage
from ..parser import normalize

_TYPES = {
    "scene heading": "heading", "action": "action", "general": "action",
    "character": "character", "dialogue": "dialogue", "dialog": "dialogue",
    "parenthetical": "parenthetical", "transition": "transition", "shot": "shot",
    "new act": "action", "end of act": "action", "cast list": "action", "lyrics": "dialogue",
}


def _paragraph_text(para) -> str:
    # Only direct <Text> children: scene headings can carry a nested synopsis.
    return "".join(t.text or "" for t in para.findall("Text")).strip()


def _paragraphs(container):
    """Paragraphs in reading order, descending into dual dialogue but not into synopses.

    Walks with an explicit stack: a crafted file nested thousands of levels deep must not exhaust
    Python's recursion limit."""
    stack = [iter(container.findall("Paragraph"))]
    while stack:
        try:
            para = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        dual = para.find("DualDialogue")
        if dual is not None:
            stack.append(iter(dual.findall("Paragraph")))
        else:
            yield para


def _title_page(root) -> TitlePage:
    tp = root.find("TitlePage")
    if tp is None:
        return TitlePage()
    content = tp.find("Content")
    lines = [_paragraph_text(p) for p in (content if content is not None else tp).iter("Paragraph")]
    lines = [ln for ln in lines if ln]
    if not lines:
        return TitlePage()
    title = lines[0]
    author, credit = "", "Written by"
    for i, ln in enumerate(lines[1:], start=1):
        low = ln.lower()
        if low in ("written by", "by", "screenplay by", "story by") and i + 1 < len(lines):
            credit = ln
            author = lines[i + 1]
            break
    return TitlePage(title=title, credit=credit, author=author)


def parse_fdx(xml_text: str) -> Screenplay:
    try:
        root = SafeET.fromstring(xml_text.encode("utf-8"))
    except DefusedXmlException as exc:
        raise ValueError("This .fdx file uses unsafe XML features (a DTD or entities), so B.H.A.I "
                         "didn't open it. Export the script from Final Draft again.") from exc
    except SafeET.ParseError as exc:  # type: ignore[attr-defined]
        raise ValueError(f"This .fdx file couldn't be read ({exc}).") from exc
    content = root.find("Content")
    if content is None:
        raise ValueError("This .fdx file has no screenplay content.")
    elements: list[Element] = []
    for para in _paragraphs(content):
        ptype = (para.get("Type") or "Action").strip().lower()
        etype = _TYPES.get(ptype)
        if etype is None:
            continue
        text = _paragraph_text(para)
        if text:
            elements.append(Element(type=etype, text=text))
    # Keep the text exactly as written: asterisks and underscores in a Final Draft file are characters.
    return Screenplay(title_page=_title_page(root), elements=normalize(elements, strict=False, keep_markup=True))
