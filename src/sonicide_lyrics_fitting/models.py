"""Validated project format; unknown musical information is represented by None."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


def uid() -> str:
    return uuid4().hex


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Syllable(Model):
    nucleus: str
    phones: list[str] = Field(default_factory=list)
    stress: Literal[0, 1, 2] | None = None
    pinyin: str | None = None
    initial: str | None = None
    final: str | None = None
    tone: Literal[1, 2, 3, 4, 5] | None = None


class Pronunciation(Model):
    syllables: list[Syllable] = Field(min_length=1)
    source: Literal["dictionary", "annotation", "rule"]
    detail: str = Field(min_length=1)


class Note(Model):
    id: str = Field(min_length=1)
    pitch: float | None = None
    onset: float | None = Field(default=None, ge=0)
    duration: float | None = Field(default=None, gt=0)


class VocalSlot(Model):
    id: str = Field(min_length=1)
    onset: float | None = Field(default=None, ge=0)
    duration: float | None = Field(default=None, gt=0)
    strong: bool | None = None
    contour: Literal["rising", "falling", "level", "complex"] | None = None
    sustained: bool | None = None
    breath_after: bool | None = None
    note_ids: list[str] = Field(default_factory=list)
    source: str = "manual annotation"
    confirmed: bool = False


class Constraints(Model):
    version: int = Field(default=1, ge=1)
    target_slot_count: int | None = Field(default=None, ge=1)
    slots: list[VocalSlot] = Field(default_factory=list)
    notes: list[Note] = Field(default_factory=list)
    source: str = "unspecified"
    confirmed: bool = False

    @model_validator(mode="after")
    def valid_refs(self):
        slot_ids = [s.id for s in self.slots]
        note_ids = [n.id for n in self.notes]
        if len(set(slot_ids)) != len(slot_ids) or len(set(note_ids)) != len(note_ids):
            raise ValueError("duplicate slot or note ID")
        if self.slots and self.target_slot_count is not None and len(self.slots) != self.target_slot_count:
            raise ValueError("target_slot_count differs from explicit slots")
        for slot in self.slots:
            if not set(slot.note_ids) <= set(note_ids):
                raise ValueError("slot refers to unknown note")
            if len(set(slot.note_ids)) != len(slot.note_ids):
                raise ValueError("duplicate note reference")
        return self


class Binding(Model):
    syllable_index: int = Field(ge=0)
    slot_ids: list[str] = Field(min_length=1)
    technique: Literal["normal", "melisma", "compression", "liaison", "weak_form"] = "normal"


class Alignment(Model):
    bindings: list[Binding] = Field(default_factory=list)
    constraint_version: int | None = Field(default=None, ge=1)
    confirmed: bool = False
    note: str = ""


class Candidate(Model):
    id: str = Field(default_factory=uid, min_length=1)
    family: Literal["A", "B", "C"]
    text: str = Field(min_length=1)
    parent_id: str | None = None
    strategies: list[Literal["A", "B", "C", "D", "E", "F"]] = Field(default_factory=list)
    reason: str = "initial candidate"
    origin: str = "user"
    created_at: str = Field(default_factory=now)
    pronunciation_overrides: dict[str, Pronunciation] = Field(default_factory=dict)
    alignment: Alignment = Field(default_factory=Alignment)

    @model_validator(mode="after")
    def meaningful(self):
        if not self.text.strip():
            raise ValueError("empty lyrics")
        if len(set(self.strategies)) != len(self.strategies):
            raise ValueError("duplicate substitution strategy")
        return self


Status = Literal["awaiting_singing", "needs_revision", "approved"]


class Feedback(Model):
    id: str = Field(default_factory=uid, min_length=1)
    candidate_id: str
    context_hash: str
    status: Status
    note: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)
    singer: str | None = None
    created_at: str = Field(default_factory=now)


class ReviewEvent(Model):
    id: str = Field(default_factory=uid, min_length=1)
    kind: Literal["feedback", "reopen", "finalize", "add_candidate", "constraints", "generation", "import"]
    line_id: str
    candidate_id: str | None = None
    reason: str
    context_hash: str | None = None
    created_at: str = Field(default_factory=now)


class LyricLine(Model):
    id: str = Field(default_factory=uid, min_length=1)
    original: str = ""
    meaning: str = ""
    start: float | None = Field(default=None, ge=0)
    end: float | None = Field(default=None, ge=0)
    constraints: Constraints = Field(default_factory=Constraints)
    constraint_history: list[Constraints] = Field(default_factory=list)
    candidates: list[Candidate] = Field(default_factory=list)
    final_candidate_id: str | None = None

    @model_validator(mode="after")
    def valid_line(self):
        if self.start is not None and self.end is not None and self.end <= self.start:
            raise ValueError("end must be greater than start")
        ids = [c.id for c in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate candidate ID")
        seen = set()
        versions = [c.version for c in self.constraint_history]
        if len(set(versions)) != len(versions) or any(v >= self.constraints.version for v in versions):
            raise ValueError("constraint history needs unique versions older than current")
        contexts = {c.version: c for c in self.constraint_history + [self.constraints]}
        for candidate in self.candidates:
            if candidate.parent_id is not None and candidate.parent_id not in seen:
                raise ValueError("parent must be an earlier candidate in this line")
            seen.add(candidate.id)
            if candidate.alignment.bindings and candidate.alignment.constraint_version is None:
                candidate.alignment.constraint_version = self.constraints.version
            mapped_version = candidate.alignment.constraint_version or self.constraints.version
            if mapped_version not in contexts:
                raise ValueError("alignment refers to unknown constraint version")
            validate_alignment(candidate, contexts[mapped_version])
        if self.final_candidate_id is not None and self.final_candidate_id not in ids:
            raise ValueError("unknown final candidate")
        return self


class Section(Model):
    id: str = Field(default_factory=uid, min_length=1)
    name: str
    mood: str = ""
    lines: list[LyricLine] = Field(default_factory=list)


class MusicSource(Model):
    id: str = Field(default_factory=uid, min_length=1)
    platform: str
    share_url: str
    track_id: str | None = None
    status: Literal["resolved", "needs_audio", "needs_auth", "preview_only", "unavailable", "unsupported", "ready"] = "needs_audio"
    title: str | None = None
    artist: str | None = None


class AudioAsset(Model):
    id: str = Field(default_factory=uid, min_length=1)
    source_id: str
    local_path: str
    provenance: str
    content_hash: str
    duration: float = Field(gt=0)
    offset: float = Field(default=0, ge=0)
    version_confirmed: bool = False


class Project(Model):
    schema_version: Literal[1] = 1
    id: str = Field(default_factory=uid, min_length=1)
    title: str = "Untitled"
    revision: int = Field(default=0, ge=0)
    sections: list[Section] = Field(default_factory=list)
    feedback: list[Feedback] = Field(default_factory=list)
    events: list[ReviewEvent] = Field(default_factory=list)
    sources: list[MusicSource] = Field(default_factory=list)
    audio_assets: list[AudioAsset] = Field(default_factory=list)

    def all_lines(self):
        return [line for section in self.sections for line in section.lines]

    @model_validator(mode="after")
    def valid_project(self):
        lines = self.all_lines()
        candidates = [c for line in lines for c in line.candidates]
        for objects in (self.sections, lines, candidates, self.feedback, self.events, self.sources, self.audio_assets):
            ids = [obj.id for obj in objects]
            if len(ids) != len(set(ids)):
                raise ValueError("duplicate ID in project")
        candidate_ids = {c.id for c in candidates}
        line_ids = {line.id for line in lines}
        for feedback in self.feedback:
            if feedback.candidate_id not in candidate_ids:
                raise ValueError("feedback refers to unknown candidate")
            if not feedback.note.strip():
                raise ValueError("feedback note cannot be whitespace")
        feedback_by_id = {f.id: f for f in self.feedback}
        for event in self.events:
            if event.line_id not in line_ids or (event.candidate_id and event.candidate_id not in candidate_ids):
                raise ValueError("event refers to unknown line/candidate")
            if event.candidate_id and event.candidate_id not in {c.id for c in get_line(self, event.line_id).candidates}:
                raise ValueError("event candidate belongs to another line")
            if event.kind == "feedback":
                item = feedback_by_id.get(event.reason)
                if item is None or item.candidate_id != event.candidate_id or item.context_hash != event.context_hash:
                    raise ValueError("feedback event must reference matching feedback and context")
        if any(a.source_id not in {s.id for s in self.sources} for a in self.audio_assets):
            raise ValueError("audio asset refers to unknown source")
        for line in lines:
            if line.final_candidate_id:
                candidate = get_candidate(line, line.final_candidate_id)
                if review_status(self, line, candidate) != "approved":
                    raise ValueError("final candidate must have current human approval")
        return self


def get_line(project: Project, line_id: str) -> LyricLine:
    for line in project.all_lines():
        if line.id == line_id:
            return line
    raise ValueError(f"unknown line: {line_id}")


def get_candidate(line: LyricLine, candidate_id: str) -> Candidate:
    for candidate in line.candidates:
        if candidate.id == candidate_id:
            return candidate
    raise ValueError(f"unknown candidate in line {line.id}: {candidate_id}")


def context_hash(line: LyricLine, candidate: Candidate) -> str:
    data = {"constraints": line.constraints.model_dump(), "start": line.start, "end": line.end,
            "candidate": candidate.model_dump(exclude={"created_at"})}
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def review_status(project: Project, line: LyricLine, candidate: Candidate) -> Status:
    context = context_hash(line, candidate)
    status: Status = "awaiting_singing"
    feedback_by_id = {f.id: f for f in project.feedback}
    for event in project.events:
        if event.candidate_id != candidate.id or event.context_hash != context:
            continue
        if event.kind == "reopen":
            status = "awaiting_singing"
        elif event.kind == "feedback":
            feedback = feedback_by_id.get(event.reason)
            if feedback is not None and feedback.context_hash == context:
                status = feedback.status
    return status


def validate_alignment(candidate: Candidate, constraints: Constraints) -> None:
    slots = {s.id for s in constraints.slots}
    indices = set()
    for binding in candidate.alignment.bindings:
        if binding.syllable_index in indices:
            raise ValueError("duplicate syllable binding")
        indices.add(binding.syllable_index)
        if len(set(binding.slot_ids)) != len(binding.slot_ids) or not set(binding.slot_ids) <= slots:
            raise ValueError("alignment refers to duplicate/unknown slot")
        if len(binding.slot_ids) > 1 and binding.technique != "melisma":
            raise ValueError("multiple slots require explicit melisma")
    for slot in slots:
        bindings = [b for b in candidate.alignment.bindings if slot in b.slot_ids]
        if len(bindings) > 1 and any(b.technique not in {"compression", "liaison"} for b in bindings):
            raise ValueError("shared slot requires compression or liaison")
