"""Manual English preview score. Fixture times are relative integer ms."""

from itertools import accumulate
from typing import Literal

from pydantic import Field, PositiveInt

from ..models import Alignment, Binding, Candidate, Constraints, Model, Note, VocalSlot, validate_alignment


class TimedNote(Model):
    id: str
    pitch: float = Field(ge=0, le=127)
    start_ms: int = Field(ge=0)
    duration_ms: PositiveInt


class Reading(Model):
    phones: list[str]
    durations_ms: list[PositiveInt]


class Lyrics(Model):
    id: Literal["a", "b"]
    language: Literal["en"]
    text: str
    syllables: list[str]
    alignment_version: PositiveInt


class Fixture(Model):
    schema_version: Literal[1]
    line_id: str = Field(min_length=1)
    constraint_version: PositiveInt
    song_offset_ms: int = Field(ge=0)
    pitch_unit: str | None = None
    notes: list[TimedNote] = Field(min_length=1)
    slot_note_ids: list[list[str]] = Field(min_length=1)
    candidates: list[Lyrics] = Field(min_length=2, max_length=2)
    readings: dict[str, Reading]


class Phone(Model):
    word: str
    offset: int
    symbol: str
    duration_ms: PositiveInt


class Score(Model):
    line_id: str
    song_offset_ms: int
    pitch_unit: Literal["midi"]
    language: Literal["en"]
    constraints: Constraints
    candidate: Candidate
    phones: list[Phone]
    duration_ms: PositiveInt


def compile_score(f: Fixture, lyric: Lyrics) -> Score:
    if f.pitch_unit != "midi":
        raise ValueError(f"PITCH_UNIT_UNKNOWN: pitch_unit={f.pitch_unit!r}")
    if lyric.alignment_version != f.constraint_version:
        raise ValueError(f"STALE_ALIGNMENT: {lyric.id} v{lyric.alignment_version} vs v{f.constraint_version}")
    groups = f.slot_note_ids
    if not all(groups) or sum(groups, []) != [n.id for n in f.notes]:
        raise ValueError("MISSING_SCORE: slot_note_ids must cover notes once in order")
    words = lyric.text.split()
    if words != lyric.syllables or len(words) != len(groups):
        raise ValueError(f"MISSING_SCORE: {lyric.id} requires one monosyllabic word per slot")
    notes = [
        Note(id=n.id, pitch=n.pitch, onset=n.start_ms / 1000, duration=n.duration_ms / 1000) for n in f.notes
    ]
    by_id = {n.id: n for n in f.notes}
    slots, bindings, phones = [], [], []
    end = offset = 0
    for i, (group, word) in enumerate(zip(groups, words, strict=True)):
        start = by_id[group[0]].start_ms
        if start > end:
            phones.append(Phone(word="", offset=offset, symbol="SP", duration_ms=start - end))
        for j, key in enumerate(group):
            n = by_id[key]
            if n.start_ms < end or (j and n.start_ms != end):
                raise ValueError(f"MISSING_SCORE: overlap or rest within slot at {key}")
            end = n.start_ms + n.duration_ms
        slot = VocalSlot(id=f"s{i+1}", onset=start / 1000, duration=(end - start) / 1000, note_ids=group)
        slots.append(slot)
        bindings.append(
            Binding(syllable_index=i, slot_ids=[slot.id], technique="melisma" if len(group) > 1 else "normal")
        )
        offset = lyric.text.index(word, offset)
        r = f.readings.get(word)
        vowels = "aa ae ah ao aw ax ay eh er ey ih iy ow oy uh uw".split()
        if not r or sum(p in vowels for p in r.phones) != 1:
            raise ValueError(f"UNMAPPED_PHONE: {word}@{offset} needs one vowel")
        if len(r.phones) != len(r.durations_ms) or sum(r.durations_ms) != end - start:
            raise ValueError(f"MISSING_SCORE: durations_ms for {word}@{offset}")
        phones.extend(
            Phone(word=word, offset=offset, symbol="en/" + p, duration_ms=d)
            for p, d in zip(r.phones, r.durations_ms, strict=True)
        )
        offset += len(word)
    constraints = Constraints(version=f.constraint_version, notes=notes, slots=slots, source="fixture")
    candidate = Candidate(
        id=lyric.id,
        family=lyric.id.upper(),
        text=lyric.text,
        origin="fixture",
        alignment=Alignment(constraint_version=lyric.alignment_version, bindings=bindings),
    )
    validate_alignment(candidate, constraints)
    return Score(
        line_id=f.line_id,
        song_offset_ms=f.song_offset_ms,
        pitch_unit=f.pitch_unit,
        language=lyric.language,
        constraints=constraints,
        candidate=candidate,
        phones=phones,
        duration_ms=end,
    )


def compile_pair(f: Fixture):
    if {c.id for c in f.candidates} != {"a", "b"} or len({c.text for c in f.candidates}) != 2:
        raise ValueError("MISSING_SCORE: require distinct a and b")
    return [compile_score(f, c) for c in f.candidates]


def frame_counts(durations_ms, rate, hop):
    boundaries = [round(t * rate / (1000 * hop)) for t in accumulate(durations_ms, initial=0)]
    counts = [b - a for a, b in zip(boundaries, boundaries[1:])]
    if min(counts) < 1:
        raise ValueError("MISSING_SCORE: phone shorter than one frame")
    return counts
