"""Sample screenplays used by the tests."""

from bhai.models import Element, Screenplay, TitlePage

E = Element


def english(long_speech: bool = True) -> Screenplay:
    els = [
        E(type="transition", text="FADE IN:"),
        E(type="heading", text="INT. SHARMILI'S FLAT - NIGHT"),
        E(type="action", text="The flat hasn't changed. SHARMILI (40s, healing cuts on her arms) closes "
                              "the door behind her and doesn't switch on the light. Stale cigarettes, "
                              "old plaster. She drops her bag and presses her ribs where the pain lives."),
        E(type="heading", text="EXT. MARINE DRIVE - DUSK"),
        E(type="action", text="She walks along the sea wall. The city lights come on one by one."),
        E(type="heading", text="INT. GOKUL'S BAR - NIGHT"),
        E(type="action", text="FAIZAL (20s, gold chain, too much confidence) snaps his fingers at the "
                              "BARTENDER. When she's slow, he leans in too close."),
        E(type="character", text="SHARMILI"),
        E(type="dialogue", text="Leave her."),
        E(type="action", text="Two words. Not loud. They carry anyway."),
        E(type="character", text="FAIZAL"),
        E(type="parenthetical", text="(smiling, not kindly)"),
        E(type="dialogue", text="Do you know who I am?"),
        E(type="character", text="SHARMILI"),
        E(type="dialogue", text="No."),
    ]
    if long_speech:
        speech = " ".join(
            f"Sentence number {i} of a very long speech that keeps going so the page has to break."
            for i in range(1, 40))
        els += [E(type="character", text="MUTHUVEL PANDIAN (V.O.)"), E(type="dialogue", text=speech)]
        for i in range(30):
            els += [E(type="heading", text=f"INT. CORRIDOR {i} - NIGHT"),
                    E(type="action", text="Footsteps. A door slams somewhere above. " * 3)]
    els.append(E(type="transition", text="FADE OUT."))
    return Screenplay(title_page=TitlePage(title="Leave Her", author="V", draft_date="Draft 1",
                                           contact="v@example.com\n+91 00000 00000"),
                      elements=els, language="English")


def tamil() -> Screenplay:
    els = [
        E(type="heading", text="EXT. ரயில் நடைமேடை - NIGHT"),
        E(type="action", text="தகரக் கூரையில் மழை கொட்டுகிறது. மீரா (30களில், முழுவதும் நனைந்தவள்) "
                              "நடைமேடைக்குள் ஓடி வருகிறாள். கடைசி ரயிலின் சிவப்பு விளக்குகள் இருளில் மறைகின்றன."),
        E(type="character", text="மீரா"),
        E(type="parenthetical", text="(மூச்சிரைக்க)"),
        E(type="dialogue", text="இல்ல... இல்ல, இல்ல..."),
        E(type="character", text="டீக்காரர்"),
        E(type="dialogue", text="கடைசி ரயில் போயிடுச்சு, மேடம். உட்காருங்க. டீ இன்னும் சூடா இருக்கு."),
        E(type="transition", text="CUT TO:"),
    ]
    return Screenplay(title_page=TitlePage(title="கடைசி ரயில்", author="வி"), elements=els,
                      language="Tamil")


def other(language: str) -> Screenplay:
    from bhai.languages import get_language
    from bhai.parser import parse_text

    lang = get_language(language)
    return Screenplay(title_page=TitlePage(title=f"{lang.native} test", author="V"),
                      elements=parse_text(lang.example), language=language)
