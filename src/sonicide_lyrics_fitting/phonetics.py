"""Text features, with explicit dictionary/annotation provenance and uncertainty."""
from __future__ import annotations

from functools import lru_cache
from importlib.metadata import version
import re
import unicodedata
from typing import Literal

from pydantic import Field

from .models import Model, Pronunciation, Syllable

PHONE = re.compile(r"^[A-Z]+[012]?$")
VOWEL = re.compile(r"^(AA|AE|AH|AO|AW|AY|EH|ER|EY|IH|IY|OW|OY|UH|UW)([012])$")


class Token(Model):
    text: str
    start: int
    end: int
    language: Literal["en", "zh", "unknown"]
    variants: list[Pronunciation] = Field(default_factory=list)
    # Multiple variants remain unresolved until the user explicitly supplies an override.
    selected: int | None = None


class PhoneticAnalysis(Model):
    text: str
    tokens: list[Token]
    count_options: list[int] | None
    complete: bool
    ambiguous: bool
    missing: list[str]

    def selected_syllables(self) -> list[tuple[Token, Syllable]] | None:
        if any(t.selected is None for t in self.tokens):
            return None
        return [(token, syllable) for token in self.tokens
                for syllable in token.variants[token.selected].syllables]


def is_han(char: str) -> bool:
    n = ord(char)
    return (0x3400 <= n <= 0x4DBF or 0x4E00 <= n <= 0x9FFF
            or 0x20000 <= n <= 0x323AF or 0xF900 <= n <= 0xFAFF)


def tokenize(text: str) -> list[Token]:
    tokens = []
    pos = 0
    while pos < len(text):
        char = text[pos]
        if char.isspace() or unicodedata.category(char).startswith("P"):
            pos += 1
            continue
        if is_han(char):
            tokens.append(Token(text=char, start=pos, end=pos + 1, language="zh"))
            pos += 1
        elif char.isascii() and char.isalpha():
            match = re.match(r"[A-Za-z]+(?:['’\-][A-Za-z]+)*", text[pos:])
            end = pos + len(match.group())
            tokens.append(Token(text=text[pos:end], start=pos, end=end, language="en"))
            pos = end
        else:
            # Preserve unsupported text (including digits) as unresolved, never drop it.
            tokens.append(Token(text=char, start=pos, end=pos + 1, language="unknown"))
            pos += 1
    return tokens


@lru_cache(maxsize=1)
def english_dictionary():
    import cmudict
    return cmudict.dict(), f"cmudict {version('cmudict')} / ARPAbet"


def from_arpabet(phones: list[str], source: str, detail: str) -> Pronunciation:
    if any(not PHONE.fullmatch(phone) for phone in phones):
        raise ValueError("invalid ARPAbet phone")
    nuclei = [i for i, phone in enumerate(phones) if VOWEL.fullmatch(phone)]
    if not nuclei:
        raise ValueError("ARPAbet needs at least one stressed vowel nucleus")
    # Consonant ownership is a heuristic, not a syllabification dictionary claim.
    syllables = []
    for index, nucleus in enumerate(nuclei):
        left = 0 if index == 0 else nuclei[index - 1] + 1
        right = nucleus + 1 if index < len(nuclei) - 1 else len(phones)
        syllables.append(Syllable(nucleus=phones[nucleus][:-1], stress=int(phones[nucleus][-1]),
                                  phones=phones[left:right]))
    return Pronunciation(syllables=syllables, source=source, detail=detail)


def from_pinyin(value: str, initial: str = "", final: str = "", *, source="annotation", detail="user pinyin") -> Pronunciation:
    if not re.fullmatch(r"[a-züvê]+[1-5]", value.lower()):
        raise ValueError("pinyin must include a tone digit 1–5 (neutral=5)")
    value = value.lower()
    # Written y/w and j/q/x+u cannot be split into phonetic initials/finals by a regex.
    # When not supplied, keep them unknown instead of mislabelling (e.g. yu -> y + u).
    if not final:
        detail += "; initial/final not annotated; nucleus retains pinyin spelling"
    return Pronunciation(source=source, detail=detail, syllables=[Syllable(
        nucleus=final or value[:-1], pinyin=value, tone=int(value[-1]), initial=initial or None, final=final or None)])


def chinese_run(run: str) -> list[list[Pronunciation]]:
    import pypinyin
    from pypinyin import Style, pinyin
    # Phrase context first; then preserve alternative character readings for manual choice.
    primary = pinyin(run, style=Style.TONE3, neutral_tone_with_five=True, errors=lambda x: list(x))
    alternatives = pinyin(run, style=Style.TONE3, heteronym=True, neutral_tone_with_five=True,
                          errors=lambda x: list(x))
    result = []
    for preferred, choices in zip(primary, alternatives, strict=True):
        variants = []
        for reading in dict.fromkeys(preferred + choices):
            if re.fullmatch(r"[a-züvê]+[1-5]", reading):
                from pypinyin.contrib.tone_convert import to_initials, to_finals
                variants.append(from_pinyin(reading, to_initials(reading, strict=True),
                                            to_finals(reading, strict=True), source="dictionary",
                                            detail=f"pypinyin {pypinyin.__version__}; phrase preference first; citation tone"))
        result.append(variants)
    return result


def extract_phonetic_features(text: str, pronunciation_overrides: dict[str, Pronunciation] | None = None) -> PhoneticAnalysis:
    overrides = pronunciation_overrides or {}
    tokens = tokenize(text)
    missing = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        key = f"@{token.start}:{token.end}"
        override = overrides.get(key) or overrides.get(token.text) or overrides.get(token.text.lower())
        if override:
            token.variants = [override]
            token.selected = 0
            index += 1
            continue
        if token.language == "en":
            try:
                dictionary, detail = english_dictionary()
                token.variants = [from_arpabet(p, "dictionary", detail)
                                  for p in dictionary.get(token.text.lower().replace('’', "'"), [])]
            except ImportError:
                missing.append("cmudict unavailable; install dependency or provide annotated pronunciations")
        elif token.language == "zh":
            end = index + 1
            while end < len(tokens) and tokens[end].language == "zh" and tokens[end].start == tokens[end - 1].end:
                other = tokens[end]
                if any(k in overrides for k in (f"@{other.start}:{other.end}", other.text)):
                    break
                end += 1
            try:
                results = chinese_run(''.join(t.text for t in tokens[index:end]))
                for current, variants in zip(tokens[index:end], results, strict=True):
                    current.variants = variants
                    current.selected = 0 if len(variants) == 1 else None
            except ImportError:
                missing.append("pypinyin unavailable; install dependency or provide annotated pronunciations")
            for current in tokens[index:end]:
                if not current.variants:
                    missing.append(f"unknown pronunciation: {current.text} @{current.start}")
            index = end
            continue
        if len(token.variants) == 1:
            token.selected = 0
        elif not token.variants:
            missing.append(f"unknown pronunciation: {token.text} @{token.start}")
        index += 1
    valid_override_keys = {k for t in tokens for k in (t.text, t.text.lower(), f"@{t.start}:{t.end}")}
    if set(overrides) - valid_override_keys:
        raise ValueError(f"unused pronunciation overrides: {sorted(set(overrides) - valid_override_keys)}")
    complete = bool(tokens) and all(t.variants for t in tokens)
    counts = {0}
    if complete:
        for token in tokens:
            counts = {a + len(v.syllables) for a in counts for v in token.variants}
    ambiguous = any(len(t.variants) > 1 for t in tokens)
    return PhoneticAnalysis(text=text, tokens=tokens, count_options=sorted(counts) if complete else None,
                            complete=complete, ambiguous=ambiguous, missing=list(dict.fromkeys(missing)))
