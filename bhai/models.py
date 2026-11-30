"""Shared data models for the screenplay and the API payloads."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .textutil import sanitize_text

_KEY_RE = re.compile(r"[\x21-\x7e]{1,512}")  # printable ASCII only: no spaces, control characters or unicode

# A model id as Ollama, Gemini and Groq spell them: "gemma4:12b", "gemini-2.5-flash",
# "openai/gpt-oss-120b", "hf.co/user/repo:Q4_K_M". No "..", "?", "#", "%" or spaces, so an id can't
# change the path of the URL it is placed in.
MODEL_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/\-]{0,127}")


def clean_api_key(value: str | None) -> str:
    """The key as sent to a provider, or "" when it can't be a real key (stops header injection)."""
    value = (value or "").strip()
    return value if _KEY_RE.fullmatch(value) else ""


def is_model_id(value: str) -> bool:
    return bool(MODEL_ID_RE.fullmatch(value)) and ".." not in value and "//" not in value


def _clean(value: object) -> str:
    return "" if value is None else sanitize_text(str(value))

ElementType = Literal["heading", "action", "character", "parenthetical", "dialogue",
                      "transition", "shot"]
ELEMENT_TYPES: tuple[str, ...] = ("heading", "action", "character", "parenthetical", "dialogue",
                                  "transition", "shot")

_TYPE_ALIASES = {
    "h": "heading", "scene": "heading", "scene heading": "heading", "slugline": "heading",
    "a": "action", "general": "action", "description": "action",
    "c": "character", "cue": "character", "name": "character",
    "p": "parenthetical", "paren": "parenthetical", "wryly": "parenthetical",
    "d": "dialogue", "dialog": "dialogue", "line": "dialogue",
    "t": "transition", "tr": "transition",
    "s": "shot",
}


def coerce_type(value: str | None) -> str | None:
    if not value:
        return None
    key = str(value).strip().lower()
    if key in ELEMENT_TYPES:
        return key
    return _TYPE_ALIASES.get(key)


class Element(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: ElementType = "action"
    text: str = ""
    id: str | None = None

    @field_validator("type", mode="before")
    @classmethod
    def _coerce(cls, value: object) -> str:
        return coerce_type(str(value)) or "action"

    @field_validator("text", mode="before")
    @classmethod
    def _text(cls, value: object) -> str:
        return _clean(value)

    @field_validator("id", mode="before")
    @classmethod
    def _id(cls, value: object) -> str | None:
        return None if value is None else str(value)[:64]


class TitlePage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = ""
    credit: str = "Written by"
    author: str = ""
    source: str = ""
    draft_date: str = ""
    contact: str = ""
    notes: str = ""

    @field_validator("title", "credit", "author", "source", "draft_date", "contact", "notes", mode="before")
    @classmethod
    def _text(cls, value: object) -> str:
        return _clean(value)

    def has_content(self) -> bool:
        return bool(self.title.strip() or self.author.strip())


class Screenplay(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title_page: TitlePage = Field(default_factory=TitlePage)
    elements: list[Element] = Field(default_factory=list)
    language: str = "English"


class EngineConfig(BaseModel):
    """Which AI engine to use. Keys come from the browser and are never stored."""

    model_config = ConfigDict(extra="ignore")

    provider: Literal["auto", "ollama", "gemini", "groq", "none"] = "auto"
    models: dict[str, str] = Field(default_factory=dict)  # provider → model id
    keys: dict[str, str] = Field(default_factory=dict)  # provider → API key

    @field_validator("models", mode="after")
    @classmethod
    def _model_ids(cls, value: dict[str, str]) -> dict[str, str]:
        for provider, model in value.items():
            if model.strip() and not is_model_id(model.strip()):
                raise ValueError(f"{provider} model {model[:40]!r} is not a valid model name")
        return value

    def key_for(self, provider: str) -> str:
        return clean_api_key(self.keys.get(provider))

    def model_for(self, provider: str) -> str:
        return (self.models.get(provider) or "").strip()


HeadingStyle = Literal["auto", "native", "english"]


class ConvertRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    story: str
    language: str = "English"
    heading_style: HeadingStyle = "auto"
    creativity: float = Field(0.5, ge=0.0, le=1.0)
    title: str = Field("", max_length=300)
    engine: EngineConfig = Field(default_factory=EngineConfig)
    stream: bool = True


AssistAction = Literal["continue", "rewrite", "dialogue", "expand", "ideas", "custom", "format"]


class AssistRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    action: AssistAction
    instruction: str = Field("", max_length=4000)
    target: list[Element] = Field(default_factory=list)  # the part being worked on
    before: list[Element] = Field(default_factory=list)  # context that comes before it
    characters: list[str] = Field(default_factory=list, max_length=500)
    language: str = "English"
    heading_style: HeadingStyle = "auto"
    title: str = Field("", max_length=300)
    creativity: float = Field(0.6, ge=0.0, le=1.0)
    engine: EngineConfig = Field(default_factory=EngineConfig)


class TranslateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    elements: list[Element]
    target_language: str
    heading_style: HeadingStyle = "auto"
    engine: EngineConfig = Field(default_factory=EngineConfig)


class ExportOptions(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title_page: bool = True
    scene_numbers: bool = False
    bold_headings: bool = True
    paper: Literal["letter", "a4"] = "letter"
    filename: str = Field("", max_length=255)


ExportFormat = Literal["pdf", "docx", "fdx", "txt", "fountain"]


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    screenplay: Screenplay
    format: ExportFormat
    options: ExportOptions = Field(default_factory=ExportOptions)


class ImportRequest(BaseModel):
    filename: str = Field("", max_length=255)
    content: str


class ParseRequest(BaseModel):
    text: str
    language: str = "English"


# An Ollama model name: "name", "name:tag" or "namespace/name:tag". A dotted first segment would make
# Ollama fetch from that web address instead of its own library, so namespaces cannot contain dots.
MODEL_NAME_RE = re.compile(r"(?:[a-z0-9][a-z0-9_-]{0,63}/)?[a-z0-9][a-z0-9._-]{0,63}(?::[A-Za-z0-9][A-Za-z0-9._-]{0,63})?")


class PullRequest(BaseModel):
    model: str

    @field_validator("model", mode="after")
    @classmethod
    def _safe_name(cls, value: str) -> str:
        value = value.strip()
        if not MODEL_NAME_RE.fullmatch(value):
            raise ValueError("not a plain Ollama model name")
        return value


class ModelsRequest(BaseModel):
    provider: Literal["ollama", "gemini", "groq"]
    api_key: str = ""

    @field_validator("api_key", mode="after")
    @classmethod
    def _clean_key(cls, value: str) -> str:
        return clean_api_key(value)


class TestRequest(BaseModel):
    engine: EngineConfig = Field(default_factory=EngineConfig)
