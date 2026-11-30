"""The 11 screenplay languages, their scene-heading words, fonts and prompt examples."""

from __future__ import annotations

from dataclasses import dataclass, field

# English scene-heading vocabulary (used for every language in "english" heading style).
EN_SLUGS = {
    "int": "INT.",
    "ext": "EXT.",
    "int_ext": "INT./EXT.",
    "times": ["DAY", "NIGHT", "MORNING", "AFTERNOON", "EVENING", "DAWN", "DUSK",
              "CONTINUOUS", "LATER", "MOMENTS LATER", "THE NEXT DAY"],
    "transitions": ["CUT TO:", "FADE IN:", "FADE OUT.", "FADE TO BLACK.", "DISSOLVE TO:",
                    "MATCH CUT TO:", "SMASH CUT TO:", "JUMP CUT TO:", "TIME CUT:", "WIPE TO:"],
}

SHOTS = ["CLOSE ON", "CLOSE-UP", "EXTREME CLOSE-UP", "WIDE", "WIDE ON", "ESTABLISHING",
         "INSERT", "POV", "TWO SHOT", "THREE SHOT", "OVER THE SHOULDER", "AERIAL", "UNDERWATER"]

CHARACTER_EXTENSIONS = ["V.O.", "O.S.", "O.C.", "CONT'D", "PHONE", "INTO PHONE", "FILTERED",
                        "SUBTITLED", "OVER RADIO", "ON TV", "ON SPEAKERPHONE", "OVER INTERCOM"]


@dataclass(frozen=True)
class Language:
    code: str  # English name, used as the identifier (matches the UI)
    native: str
    iso: str
    script: str  # latin | cyrillic | tamil | devanagari | japanese | korean | chinese
    cased: bool  # script has upper/lower case
    wrap: str  # "word" or "char" line breaking
    heading_default: str  # "native" or "english"
    slugs: dict = field(default_factory=dict)
    example: str = ""  # tagged example scene in this language
    example_heading_english: str = ""  # first line of the example in English-slug style
    output_factor: float = 1.0  # rough token cost of output relative to English
    pdf_fonts: tuple[str, ...] = ("courier",)  # font keys, highest priority first
    docx_east_asia: str = ""
    docx_complex: str = ""
    fdx_font: str = ""  # font name used to mark non-Latin text in Final Draft files

    def to_public(self) -> dict:
        return {
            "code": self.code,
            "native": self.native,
            "iso": self.iso,
            "script": self.script,
            "cased": self.cased,
            "wrap": self.wrap,
            "headingDefault": self.heading_default,
            "slugs": self.slugs,
        }


_EXAMPLES = {
    "English": """H: EXT. RAILWAY PLATFORM - NIGHT
A: Rain drums on the tin roof. MEERA (30s, soaked through) runs onto the platform, too late. The last train's red lights shrink into the dark.
C: MEERA
P: (breathless)
D: No. No, no, no...
A: Behind her, an old TEA SELLER lifts the lid of his kettle. Steam curls up.
C: TEA SELLER
D: Last train's gone, madam. Sit. The tea is still hot.""",
    "Tamil": """H: வெளியே. ரயில் நடைமேடை - இரவு
A: தகரக் கூரையில் மழை கொட்டுகிறது. மீரா (30களில், முழுவதும் நனைந்தவள்) நடைமேடைக்குள் ஓடி வருகிறாள். தாமதமாகிவிட்டது. கடைசி ரயிலின் சிவப்பு விளக்குகள் இருளில் மறைகின்றன.
C: மீரா
P: (மூச்சிரைக்க)
D: இல்ல... இல்ல, இல்ல...
A: அவளுக்குப் பின்னால், ஒரு வயதான டீக்காரர் தன் கெட்டிலின் மூடியைத் திறக்கிறார். ஆவி மேலே சுருள்கிறது.
C: டீக்காரர்
D: கடைசி ரயில் போயிடுச்சு, மேடம். உட்காருங்க. டீ இன்னும் சூடா இருக்கு.""",
    "Hindi": """H: बाहर. रेलवे प्लेटफ़ॉर्म - रात
A: टीन की छत पर बारिश बरस रही है। मीरा (30 के आसपास, पूरी तरह भीगी हुई) दौड़ती हुई प्लेटफ़ॉर्म पर आती है। बहुत देर हो चुकी है। आख़िरी ट्रेन की लाल बत्तियाँ अँधेरे में गुम हो जाती हैं।
C: मीरा
P: (हाँफते हुए)
D: नहीं... नहीं, नहीं, नहीं...
A: उसके पीछे, एक बूढ़ा चायवाला अपनी केतली का ढक्कन उठाता है। भाप ऊपर उठती है।
C: चायवाला
D: आख़िरी ट्रेन चली गई, मैडम। बैठिए। चाय अभी भी गरम है।""",
    "Spanish": """H: EXT. ANDÉN DE TREN - NOCHE
A: La lluvia golpea el techo de chapa. MEERA (treinta y tantos, empapada) entra corriendo al andén. Demasiado tarde. Las luces rojas del último tren se pierden en la oscuridad.
C: MEERA
P: (sin aliento)
D: No. No, no, no...
A: Detrás de ella, un viejo VENDEDOR DE TÉ levanta la tapa de su tetera. El vapor sube.
C: VENDEDOR DE TÉ
D: El último tren ya se fue, señora. Siéntese. El té todavía está caliente.""",
    "French": """H: EXT. QUAI DE GARE - NUIT
A: La pluie martèle le toit de tôle. MEERA (la trentaine, trempée) déboule sur le quai. Trop tard. Les feux rouges du dernier train s'éloignent dans le noir.
C: MEERA
P: (à bout de souffle)
D: Non. Non, non, non...
A: Derrière elle, un vieux MARCHAND DE THÉ soulève le couvercle de sa bouilloire. La vapeur s'élève.
C: MARCHAND DE THÉ
D: Le dernier train est parti, madame. Asseyez-vous. Le thé est encore chaud.""",
    "German": """H: AUSSEN. BAHNSTEIG - NACHT
A: Regen trommelt auf das Blechdach. MEERA (Mitte 30, völlig durchnässt) rennt auf den Bahnsteig. Zu spät. Die roten Rücklichter des letzten Zuges verschwinden in der Dunkelheit.
C: MEERA
P: (außer Atem)
D: Nein. Nein, nein, nein...
A: Hinter ihr hebt ein alter TEEVERKÄUFER den Deckel seines Kessels. Dampf steigt auf.
C: TEEVERKÄUFER
D: Der letzte Zug ist weg, junge Frau. Setzen Sie sich. Der Tee ist noch heiß.""",
    "Japanese": """H: 屋外. 駅のホーム - 夜
A: トタン屋根を雨が激しく叩く。ミーラ（30代、全身ずぶ濡れ）がホームに駆け込む。間に合わない。最終列車の赤いテールランプが闇に消えていく。
C: ミーラ
P: （息を切らして）
D: うそ……うそ、うそ……
A: 彼女の背後で、年老いたお茶売りがやかんの蓋を持ち上げる。湯気が立ちのぼる。
C: お茶売り
D: 最終はもう出ちまったよ、お嬢さん。座りな。お茶はまだ温かいよ。""",
    "Korean": """H: 실외. 기차역 플랫폼 - 밤
A: 양철 지붕 위로 빗줄기가 세차게 쏟아진다. 미라(30대, 흠뻑 젖은)가 플랫폼으로 뛰어든다. 너무 늦었다. 막차의 붉은 불빛이 어둠 속으로 사라진다.
C: 미라
P: (숨을 헐떡이며)
D: 안 돼... 안 돼, 안 돼...
A: 그녀 뒤에서 늙은 차 장수가 주전자 뚜껑을 연다. 김이 피어오른다.
C: 차 장수
D: 막차는 벌써 떠났어요, 아가씨. 앉아요. 차는 아직 따뜻해요.""",
    "Mandarin": """H: 外景. 火车站台 - 夜
A: 雨点猛烈地敲打着铁皮屋顶。米拉（三十多岁，浑身湿透）冲上站台。太迟了。末班车的红色尾灯消失在黑暗中。
C: 米拉
P: （上气不接下气）
D: 不……不，不，不……
A: 她身后，一位年迈的卖茶人掀开水壶的盖子。热气袅袅升起。
C: 卖茶人
D: 末班车已经开走了，姑娘。坐吧。茶还热着呢。""",
    "Portuguese": """H: EXT. PLATAFORMA DA ESTAÇÃO - NOITE
A: A chuva castiga o telhado de zinco. MEERA (trinta e poucos anos, encharcada) chega correndo à plataforma. Tarde demais. As luzes vermelhas do último trem somem na escuridão.
C: MEERA
P: (ofegante)
D: Não. Não, não, não...
A: Atrás dela, um velho VENDEDOR DE CHÁ levanta a tampa da chaleira. O vapor sobe.
C: VENDEDOR DE CHÁ
D: O último trem já foi, senhora. Sente-se. O chá ainda está quente.""",
    "Russian": """H: НАТ. ЖЕЛЕЗНОДОРОЖНАЯ ПЛАТФОРМА - НОЧЬ
A: Дождь барабанит по жестяной крыше. МИРА (за тридцать, промокшая насквозь) выбегает на платформу. Слишком поздно. Красные огни последнего поезда тают в темноте.
C: МИРА
P: (задыхаясь)
D: Нет. Нет, нет, нет...
A: За её спиной старый ПРОДАВЕЦ ЧАЯ поднимает крышку чайника. Вверх поднимается пар.
C: ПРОДАВЕЦ ЧАЯ
D: Последний поезд ушёл, барышня. Садитесь. Чай ещё горячий.""",
}

_EXAMPLE_HEADING_EN = {
    "English": "H: EXT. RAILWAY PLATFORM - NIGHT",
    "Tamil": "H: EXT. ரயில் நடைமேடை - NIGHT",
    "Hindi": "H: EXT. रेलवे प्लेटफ़ॉर्म - NIGHT",
    "Spanish": "H: EXT. ANDÉN DE TREN - NIGHT",
    "French": "H: EXT. QUAI DE GARE - NIGHT",
    "German": "H: EXT. BAHNSTEIG - NIGHT",
    "Japanese": "H: EXT. 駅のホーム - NIGHT",
    "Korean": "H: EXT. 기차역 플랫폼 - NIGHT",
    "Mandarin": "H: EXT. 火车站台 - NIGHT",
    "Portuguese": "H: EXT. PLATAFORMA DA ESTAÇÃO - NIGHT",
    "Russian": "H: EXT. ЖЕЛЕЗНОДОРОЖНАЯ ПЛАТФОРМА - NIGHT",
}


def _lang(code: str, native: str, iso: str, script: str, *, cased: bool, wrap: str = "word",
          heading_default: str = "native", slugs: dict | None = None, output_factor: float = 1.0,
          pdf_fonts: tuple[str, ...] = ("courier",), docx_east_asia: str = "",
          docx_complex: str = "", fdx_font: str = "") -> Language:
    return Language(
        code=code, native=native, iso=iso, script=script, cased=cased, wrap=wrap,
        heading_default=heading_default, slugs=slugs or EN_SLUGS,
        example=_EXAMPLES[code], example_heading_english=_EXAMPLE_HEADING_EN[code],
        output_factor=output_factor, pdf_fonts=pdf_fonts, docx_east_asia=docx_east_asia,
        docx_complex=docx_complex, fdx_font=fdx_font,
    )


LANGUAGES: list[Language] = [
    _lang("English", "English", "en", "latin", cased=True),
    _lang("Tamil", "தமிழ்", "ta", "tamil", cased=False, heading_default="english",
          slugs={"int": "உள்ளே.", "ext": "வெளியே.", "int_ext": "உள்ளே/வெளியே.",
                 "times": ["பகல்", "இரவு", "காலை", "மதியம்", "மாலை", "விடியல்", "தொடர்ச்சி",
                           "சற்று நேரம் கழித்து"],
                 "transitions": ["கட் டு:", "ஃபேட் இன்:", "ஃபேட் அவுட்."]},
          output_factor=2.2, pdf_fonts=("courier", "tamil"), docx_complex="Nirmala UI",
          fdx_font="Nirmala UI"),
    _lang("Hindi", "हिन्दी", "hi", "devanagari", cased=False, heading_default="english",
          slugs={"int": "अंदर.", "ext": "बाहर.", "int_ext": "अंदर/बाहर.",
                 "times": ["दिन", "रात", "सुबह", "दोपहर", "शाम", "भोर", "लगातार", "कुछ देर बाद"],
                 "transitions": ["कट टू:", "फ़ेड इन:", "फ़ेड आउट."]},
          output_factor=1.8, pdf_fonts=("courier", "devanagari"), docx_complex="Nirmala UI",
          fdx_font="Nirmala UI"),
    _lang("Spanish", "Español", "es", "latin", cased=True,
          slugs={"int": "INT.", "ext": "EXT.", "int_ext": "INT./EXT.",
                 "times": ["DÍA", "NOCHE", "MAÑANA", "TARDE", "ATARDECER", "AMANECER", "CONTINUO",
                           "MÁS TARDE"],
                 "transitions": ["CORTE A:", "FUNDIDO DE ENTRADA:", "FUNDIDO A NEGRO.",
                                 "DISOLVENCIA A:"]},
          output_factor=1.15),
    _lang("French", "Français", "fr", "latin", cased=True,
          slugs={"int": "INT.", "ext": "EXT.", "int_ext": "INT./EXT.",
                 "times": ["JOUR", "NUIT", "MATIN", "APRÈS-MIDI", "SOIR", "AUBE", "CRÉPUSCULE",
                           "CONTINU", "PLUS TARD"],
                 "transitions": ["CUT :", "OUVERTURE EN FONDU :", "FONDU AU NOIR.",
                                 "FONDU ENCHAÎNÉ :"]},
          output_factor=1.15),
    _lang("German", "Deutsch", "de", "latin", cased=True,
          slugs={"int": "INNEN.", "ext": "AUSSEN.", "int_ext": "INNEN/AUSSEN.",
                 "times": ["TAG", "NACHT", "MORGEN", "NACHMITTAG", "ABEND", "MORGENGRAUEN",
                           "DÄMMERUNG", "DURCHGEHEND", "SPÄTER"],
                 "transitions": ["SCHNITT:", "AUFBLENDE:", "ABBLENDE.", "ÜBERBLENDE:"]},
          output_factor=1.2),
    _lang("Japanese", "日本語", "ja", "japanese", cased=False, wrap="char",
          slugs={"int": "屋内.", "ext": "屋外.", "int_ext": "屋内/屋外.",
                 "times": ["昼", "夜", "朝", "夕方", "夜明け", "夕暮れ", "続き", "しばらくして"],
                 "transitions": ["カット:", "フェードイン:", "フェードアウト.", "ディゾルブ:"]},
          output_factor=1.3, pdf_fonts=("courier", "japanese"), docx_east_asia="MS Mincho",
          fdx_font="MS Mincho"),
    _lang("Korean", "한국어", "ko", "korean", cased=False, wrap="word",
          slugs={"int": "실내.", "ext": "실외.", "int_ext": "실내/실외.",
                 "times": ["낮", "밤", "아침", "오후", "저녁", "새벽", "황혼", "연속", "잠시 후"],
                 "transitions": ["컷:", "페이드 인:", "페이드 아웃.", "디졸브:"]},
          output_factor=1.3, pdf_fonts=("courier", "korean"), docx_east_asia="Batang",
          fdx_font="Batang"),
    _lang("Mandarin", "中文", "zh", "chinese", cased=False, wrap="char",
          slugs={"int": "内景.", "ext": "外景.", "int_ext": "内/外景.",
                 "times": ["日", "夜", "晨", "黄昏", "黎明", "傍晚", "连续", "稍后"],
                 "transitions": ["切至：", "淡入：", "淡出。", "叠化至："]},
          output_factor=1.3, pdf_fonts=("courier", "chinese"), docx_east_asia="SimSun",
          fdx_font="SimSun"),
    _lang("Portuguese", "Português", "pt", "latin", cased=True,
          slugs={"int": "INT.", "ext": "EXT.", "int_ext": "INT./EXT.",
                 "times": ["DIA", "NOITE", "MANHÃ", "TARDE", "ENTARDECER", "AMANHECER", "CONTÍNUO",
                           "MAIS TARDE"],
                 "transitions": ["CORTA PARA:", "FADE IN:", "FADE OUT.", "FUSÃO PARA:"]},
          output_factor=1.15),
    _lang("Russian", "Русский", "ru", "cyrillic", cased=True,
          slugs={"int": "ИНТ.", "ext": "НАТ.", "int_ext": "ИНТ./НАТ.",
                 "times": ["ДЕНЬ", "НОЧЬ", "УТРО", "ВЕЧЕР", "РАССВЕТ", "СУМЕРКИ", "ПРОДОЛЖЕНИЕ",
                           "ПОЗЖЕ"],
                 "transitions": ["СКЛЕЙКА:", "ИЗ ЗАТЕМНЕНИЯ:", "ЗАТЕМНЕНИЕ.", "НАПЛЫВ:"]},
          output_factor=1.4, pdf_fonts=("cousine",)),
]

_BY_KEY: dict[str, Language] = {}
for _l in LANGUAGES:
    for _key in (_l.code, _l.native, _l.iso):
        _BY_KEY[_key.lower()] = _l
_BY_KEY.update({"chinese": LANGUAGES[8], "zh-cn": LANGUAGES[8], "हिंदी": LANGUAGES[2]})

DEFAULT_LANGUAGE = LANGUAGES[0]


def get_language(name: str | None) -> Language:
    if not name:
        return DEFAULT_LANGUAGE
    return _BY_KEY.get(name.strip().lower(), DEFAULT_LANGUAGE)


def is_known_language(name: str | None) -> bool:
    return bool(name) and name.strip().lower() in _BY_KEY


def resolve_heading_style(style: str | None, lang: Language) -> str:
    """Return "native" or "english"."""
    if lang.code == "English":
        return "english"
    if style in ("native", "english"):
        return style
    return lang.heading_default


def heading_words(lang: Language, style: str) -> dict:
    """Scene-heading vocabulary for a language in the given heading style."""
    return EN_SLUGS if style == "english" else lang.slugs


FADE_IN_WORDS = ["FADE IN:", "FADE IN", "FUNDIDO DE ENTRADA:", "OUVERTURE EN FONDU :", "AUFBLENDE:",
                 "ИЗ ЗАТЕМНЕНИЯ:", "フェードイン:", "페이드 인:", "淡入：", "ஃபேட் இன்:", "फ़ेड इन:"]


def is_fade_in(text: str) -> bool:
    """FADE IN: is written at the left margin even though it is a transition."""
    import unicodedata

    def key(t: str) -> str:
        return "".join(c for c in unicodedata.normalize("NFKC", t).casefold() if c.isalnum())

    k = key(text)
    return bool(k) and any(k == key(w) for w in FADE_IN_WORDS)


def all_heading_prefixes() -> list[str]:
    """Every INT/EXT-style prefix we know, longest first (used by parsers)."""
    prefixes = {"INT./EXT.", "INT/EXT.", "INT./EXT", "INT/EXT", "I/E.", "I/E", "INT.", "EXT.",
                "INT ", "EXT ", "EST.", "EST "}
    for lang in LANGUAGES:
        for key in ("int", "ext", "int_ext"):
            word = lang.slugs.get(key)
            if word:
                prefixes.add(word)
    return sorted(prefixes, key=len, reverse=True)
