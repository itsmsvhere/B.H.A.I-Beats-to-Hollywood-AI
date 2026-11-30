"""Prompt templates. The tagged line format keeps output parseable even for small local models."""

from __future__ import annotations

from ..languages import EN_SLUGS, Language, resolve_heading_style
from ..models import Element
from ..parser import characters_in, elements_to_tagged

FORMAT = """FORMAT
Write the screenplay one element per line. Start every line with a tag letter, a colon and a space:
H: scene heading
A: action (what we see and hear)
C: character name, before each speech
P: parenthetical, a brief acting note in brackets, only when needed
D: dialogue
T: transition, used rarely
Output only these tagged lines: no title, no notes, no markdown, no commentary."""


def _heading_rule(lang: Language, style: str) -> str:
    if lang.code == "English":
        return ("Format: INT. (inside) or EXT. (outside), then the place, then a dash and the time "
                "of day, e.g. INT. TRAIN STATION - NIGHT.")
    if style == "english":
        example = lang.example_heading_english.removeprefix("H: ")
        return (f"Write scene headings with English prefixes and times: INT. or EXT., then the place "
                f"in {lang.code}, then - DAY or - NIGHT, e.g. {example}.")
    s = lang.slugs
    example = lang.example.split("\n", 1)[0].removeprefix("H: ")
    return (f"Write scene headings fully in {lang.code}: {s['int']} (inside) or {s['ext']} (outside), "
            f"then the place, then a dash and the time of day, e.g. {example}.")


def _transition_example(lang: Language, style: str) -> str:
    words = EN_SLUGS["transitions"] if style == "english" else lang.slugs.get("transitions", [])
    return words[0] if words else "CUT TO:"


def _example(lang: Language, style: str) -> str:
    if style == "english" and lang.code != "English":
        first, rest = lang.example.split("\n", 1)
        return lang.example_heading_english + "\n" + rest
    return lang.example


def _language_rule(lang: Language) -> str:
    if lang.cased:
        return " Write scene headings, the names in C: lines and transitions in capital letters."
    return " Write each character's name exactly the same way every time."


def writing_system(lang: Language, heading_style: str, role: str) -> str:
    style = resolve_heading_style(heading_style, lang)
    caps = " in CAPITALS" if lang.cased else ""
    return f"""{role}

{FORMAT}

SCREENPLAY RULES
1. Start a new H: line whenever the place or the time changes. {_heading_rule(lang, style)}
2. A: lines show only what the camera can see and hear, in present tense, one to three sentences each. Split longer action into several A: lines.
3. Turn thoughts, memories and backstory into visible behaviour or dialogue. Never describe what a character thinks or feels inside.
4. The first time a character appears, introduce them in an A: line with their name{caps} and a few words of description.
5. Every C: line is followed by a D: line, with an optional P: line between them.
6. Dialogue should sound spoken: short, natural, with subtext.
7. Use T: only between scenes, e.g. T: {_transition_example(lang, style)}

LANGUAGE
Write everything in {lang.code} ({lang.native}).{_language_rule(lang)}
Keep the tags H, A, C, P, D, T as English letters.

EXAMPLE
{_example(lang, style)}"""


# ── Story → screenplay ───────────────────────────────────────────────────────

CONVERT_ROLE = ("You are B.H.A.I, an experienced screenwriter who adapts prose stories into "
                "screenplays. The story may be written in any language. Keep the story's events, order, "
                "characters, names and tone. Do not invent new plot or characters; you may add small "
                "visual details and natural lines of dialogue that the story implies.")


def convert_system(lang: Language, heading_style: str) -> str:
    return writing_system(lang, heading_style, CONVERT_ROLE)


def convert_user(chunk: str, index: int, total: int, so_far: list[Element],
                 strict_reminder: bool = False) -> str:
    reminder = ("Remember: every line must begin with a tag such as H:, A:, C: or D:.\n\n"
                if strict_reminder else "")
    if total == 1:
        return f'{reminder}STORY:\n"""\n{chunk}\n"""\n\nWrite the complete screenplay for this story now.'
    if index == 0:
        return (f"{reminder}This story is long, so it is adapted in {total} parts. This is part 1 of {total}.\n\n"
                f'STORY, PART 1 OF {total}:\n"""\n{chunk}\n"""\n\n'
                "Write the screenplay for this part only. The next part will continue it.")
    names = ", ".join(characters_in(so_far)) or "none yet"
    tail = elements_to_tagged(so_far[-6:]) or "(nothing yet)"
    ending = " This is the last part, so bring the screenplay to its natural end." if index == total - 1 else ""
    return (f"{reminder}This story is adapted in {total} parts. Part {index + 1} of {total} is below.\n\n"
            f"Characters introduced so far: {names}.\n"
            f"The screenplay so far ends with these lines:\n{tail}\n\n"
            f'STORY, PART {index + 1} OF {total}:\n"""\n{chunk}\n"""\n\n'
            "Continue the screenplay with this part. Do not repeat lines that are already written. "
            "Begin with an H: line only if the place or the time changes. Use the same names for "
            f"characters who already appeared.{ending}")


# ── Writer assist ────────────────────────────────────────────────────────────

ASSIST_ROLE = ("You are B.H.A.I, a screenwriting partner. You help a writer with their own script. "
               "Match their style, voice and the way they write character names. Do exactly the task "
               "asked and nothing else.")

_TASKS = {
    "continue": ("THE SCENE SO FAR",
                 "Continue this scene from exactly where it stops. Write about 8 to 15 new lines that "
                 "move the scene forward{instr}. Output only the new lines."),
    "rewrite": ("LINES TO REWRITE",
                "Rewrite these lines{instr}. Keep the same events, characters and order. Output the "
                "complete rewritten lines."),
    "dialogue": ("LINES TO IMPROVE",
                 "Punch up the dialogue: make every D: line sharper and more natural, with subtext, and "
                 "give each character a distinct voice{instr}. Keep H:, A: and T: lines as they are "
                 "unless a small change is needed. Output all the lines, in order."),
    "expand": ("LINES TO EXPAND",
               "Expand the action: make the A: lines more vivid and cinematic, with concrete images, "
               "sounds and movement{instr}. Do not add new plot and do not change the dialogue. Output "
               "all the lines, in order."),
    "custom": ("LINES TO WORK ON", "{instruction}. Output only tagged screenplay lines."),
    "format": ("ROUGH DRAFT",
               "This is a rough draft or notes. Format it as screenplay lines, keeping the writer's "
               "words and content{instr}. Output the formatted lines."),
}

_DEFAULT_INSTRUCTIONS = {"rewrite": " to make them sharper, more visual and more dramatic"}


def assist_system(lang: Language, heading_style: str) -> str:
    return writing_system(lang, heading_style, ASSIST_ROLE)


def _context(title: str, characters: list[str], before: list[Element]) -> str:
    parts = []
    if title.strip():
        parts.append(f"SCRIPT TITLE: {title.strip()}")
    if characters:
        parts.append("CHARACTERS: " + ", ".join(characters[:40]))
    if before:
        parts.append("EARLIER IN THE SCRIPT (context only, do not rewrite it):\n" + elements_to_tagged(before))
    return "\n\n".join(parts)


def assist_user(action: str, instruction: str, target: list[Element], before: list[Element],
                characters: list[str], title: str) -> str:
    label, task = _TASKS[action]
    instruction = instruction.strip().rstrip(".")
    if action == "custom":
        task = task.format(instruction=instruction or "Improve these lines")
    else:
        instr = (": " + instruction) if instruction else _DEFAULT_INSTRUCTIONS.get(action, "")
        if instruction and action in ("continue", "dialogue", "expand", "format"):
            instr = f" (the writer asks: {instruction})"
        task = task.format(instr=instr)
    body = elements_to_tagged(target) if action != "format" else "\n".join(e.text for e in target)
    ctx = _context(title, characters, before)
    return (ctx + "\n\n" if ctx else "") + f"{label}:\n{body or '(empty: start the scene)'}\n\nTASK: {task}"


def ideas_system(lang: Language) -> str:
    return (f"You are a story consultant helping a screenwriter. Reply in {lang.code} ({lang.native}). "
            "Be specific to their characters and situation. No preamble.")


def ideas_user(instruction: str, target: list[Element], before: list[Element], characters: list[str],
               title: str) -> str:
    ctx = _context(title, characters, before)
    extra = f" The writer is thinking about: {instruction.strip()}." if instruction.strip() else ""
    return ((ctx + "\n\n" if ctx else "") + f"THE CURRENT SCENE:\n{elements_to_tagged(target) or '(empty)'}\n\n"
            "TASK: Suggest 3 different, specific ideas for what could happen next in this scene."
            f"{extra} Each idea is one or two sentences. Number them 1, 2, 3. Output only the three ideas.")


# ── Translation ──────────────────────────────────────────────────────────────

def translate_system(lang: Language, heading_style: str, names: dict[str, str]) -> str:
    style = resolve_heading_style(heading_style, lang)
    name_rule = " Write character names in capital letters." if lang.cased else ""
    mapping = ""
    if names:
        pairs = "; ".join(f"{src} → {dst}" for src, dst in list(names.items())[:40])
        mapping = f"\nUse these spellings for names that were already translated: {pairs}."
    transition = _transition_example(lang, style)
    return f"""You translate screenplays into {lang.code} ({lang.native}).
The input has one screenplay element per line. Each line starts with a tag (H, A, C, P, D, T or S), a colon and a space.
Translate only the text after each tag. Output exactly the same number of lines, with the same tags in the same order.
Keep each character's name consistent every time it appears.{name_rule}{mapping}
Scene headings: {_heading_rule(lang, style)}
Transitions look like: {transition}
Keep parentheticals in brackets. Keep the meaning and tone, and make dialogue sound natural in {lang.code}.
Output only the translated lines."""


def translate_user(batch: list[Element]) -> str:
    return f"Translate these {len(batch)} lines:\n{elements_to_tagged(batch)}"
