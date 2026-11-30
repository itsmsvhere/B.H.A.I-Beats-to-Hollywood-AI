import random

from bhai.models import Element
from bhai.parser import (StreamParser, characters_in, dedupe_overlap, elements_to_tagged,
                         normalize, parse_text, try_parse_json)

TAGGED = """Here's the screenplay you asked for:

H: int. gokul's bar - night
A: Smoke hangs under a slow ceiling fan. SHARMILI (40s, healing cuts) sits alone at the far end
of the counter.
**C:** FAIZAL
P: snapping his fingers
D: "Hey. Another one."
C: SHARMILI
D: Leave her.
T: cut to
Let me know if you'd like any changes!
"""


def types(els):
    return [e.type for e in els]


def test_tagged_with_preamble_continuation_and_chatter():
    els = parse_text(TAGGED)
    assert types(els) == ["heading", "action", "character", "parenthetical", "dialogue",
                          "character", "dialogue", "transition"]
    assert els[0].text == "INT. GOKUL'S BAR - NIGHT"
    assert els[1].text.endswith("far end of the counter.")
    assert els[3].text == "(snapping his fingers)"
    assert els[4].text == "Hey. Another one."  # wrapping quotes removed
    assert els[7].text == "CUT TO:"


def test_streaming_matches_one_shot():
    expected = [(e.type, e.text) for e in parse_text(TAGGED)]
    rng = random.Random(7)
    for _ in range(25):
        p = StreamParser()
        raw, i = [], 0
        while i < len(TAGGED):
            n = rng.randint(1, 12)
            raw.extend(p.feed(TAGGED[i:i + n]))
            i += n
        raw.extend(p.close())
        assert [(e.type, e.text) for e in normalize(raw)] == expected


def test_partial_reports_element_in_progress():
    p = StreamParser()
    p.feed("H: INT. HOUSE - DAY\nA: The door creaks")
    assert p.partial() == ("action", "The door creaks")
    p.feed(" open.\nC: MAR")
    assert p.partial() == ("character", "MAR")


def test_json_array_format_from_original_prototype():
    raw = '```json\n[{"t":"h","x":"EXT. MARINE DRIVE - DUSK"},{"t":"a","x":"Waves."},' \
          '{"t":"c","x":"SHARMILI"},{"t":"d","x":"No."}]\n```'
    els = parse_text(raw)
    assert types(els) == ["heading", "action", "character", "dialogue"]
    assert try_parse_json('{"elements":[{"type":"action","text":"Hi"}]}')[0].text == "Hi"


def test_json_streams_incrementally():
    p = StreamParser()
    got = p.feed('[{"t":"h","x":"INT. ROOM - DAY"},{"t":"a",')
    assert [e.text for e in got] == ["INT. ROOM - DAY"]
    got = p.feed('"x":"She waits."}]')
    assert [e.text for e in got] == ["She waits."]


PLAIN = """INT. FLAT - NIGHT

Sharmili closes the door. She doesn't switch on
the light.

SHARMILI
(to herself)
Still here. Still
waiting.

CUT TO:

EXT. MARINE DRIVE - DUSK

She walks.
"""


def test_plain_screenplay_text():
    els = parse_text(PLAIN, strict=False)
    assert types(els) == ["heading", "action", "character", "parenthetical", "dialogue",
                          "transition", "heading", "action"]
    assert els[1].text == "Sharmili closes the door. She doesn't switch on the light."
    assert els[4].text == "Still here. Still waiting."


def test_inline_cue_format_and_non_latin():
    raw = "INT. வீடு - NIGHT\n\nமீரா: இல்ல... இல்ல.\n\nFAIZAL (V.O.): You'll regret this.\n"
    els = parse_text(raw)
    assert types(els) == ["heading", "character", "dialogue", "character", "dialogue"]
    assert els[1].text == "மீரா"
    assert els[3].text == "FAIZAL (V.O.)"


def test_tamil_tagged():
    raw = "H: EXT. ரயில் நடைமேடை - NIGHT\nA: மழை கொட்டுகிறது.\nC: மீரா\nD: இல்ல...\n"
    els = parse_text(raw)
    assert types(els) == ["heading", "action", "character", "dialogue"]
    assert els[0].text == "EXT. ரயில் நடைமேடை - NIGHT"


def test_structure_fixes():
    els = normalize([
        Element(type="dialogue", text="Orphan line"),  # no cue → action
        Element(type="heading", text="INT HOUSE – DAY."),
        Element(type="heading", text="INT. HOUSE - DAY"),  # duplicate heading dropped
        Element(type="character", text="tom:"),
        Element(type="dialogue", text="Hi."),
        Element(type="character", text="SARAH"),  # unfinished cue at the end → dropped
    ])
    assert [(e.type, e.text) for e in els] == [
        ("action", "Orphan line"), ("heading", "INT. HOUSE - DAY"), ("character", "TOM"),
        ("dialogue", "Hi.")]


def test_dedupe_overlap():
    prev = [Element(type="heading", text="INT. BAR - NIGHT"), Element(type="character", text="TOM"),
            Element(type="dialogue", text="Go.")]
    new = [Element(type="character", text="TOM"), Element(type="dialogue", text="Go."),
           Element(type="action", text="He leaves.")]
    assert [e.text for e in dedupe_overlap(prev, new)] == ["He leaves."]
    again = [Element(type="heading", text="INT. BAR - NIGHT"), Element(type="action", text="Later.")]
    assert [e.text for e in dedupe_overlap(prev, again)] == ["Later."]


def test_tagged_roundtrip_and_characters():
    els = parse_text(TAGGED)
    assert characters_in(els) == ["FAIZAL", "SHARMILI"]
    assert [(e.type, e.text) for e in parse_text(elements_to_tagged(els))] == \
        [(e.type, e.text) for e in els]


def test_dedupe_lines_restated_from_earlier_in_the_tail():
    prev = [Element(type="character", text="SARAH"), Element(type="dialogue", text="No."),
            Element(type="action", text="She drinks."), Element(type="transition", text="CUT TO:")]
    new = [Element(type="character", text="SARAH"), Element(type="dialogue", text="No."),
           Element(type="action", text="Rain falls.")]
    assert [e.text for e in dedupe_overlap(prev, new)] == ["Rain falls."]
    single = [Element(type="character", text="SARAH"), Element(type="dialogue", text="Yes.")]
    assert [e.text for e in dedupe_overlap(prev, single)] == ["SARAH", "Yes."]  # one repeat is fine
