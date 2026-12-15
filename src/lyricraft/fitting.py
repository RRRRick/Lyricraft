"""Explainable checks. No aggregate 'singability' score is produced."""
from itertools import groupby
from typing import Literal

from pydantic import Field

from .models import Candidate, Constraints, LyricLine, Model, Project, context_hash, review_status
from .phonetics import PhoneticAnalysis, VOWEL, extract_phonetic_features


class Finding(Model):
    code: str
    category: Literal["deterministic", "heuristic", "missing_information", "human_confirmation"]
    evidence_source: Literal["dictionary", "annotation", "rule", "llm", "acoustic"]
    message: str
    locations: list[int] = Field(default_factory=list)
    rule_version: str = "1"


class CandidateReport(Model):
    candidate_id: str
    text: str
    family: str
    context_hash: str
    analysis: PhoneticAnalysis
    target_slots: int | None
    count_deltas: list[int] | None
    findings: list[Finding]
    review_status: str
    substitution_suggested: bool


def detect_fit_issues(analysis: PhoneticAnalysis, constraints: Constraints,
                      alignment=None, *, duration: float | None = None,
                      density_threshold: float = 6.0, feedback_tags: list[str] | None = None) -> list[Finding]:
    findings = []

    def add(code, category, message, locations=None, source="rule"):
        findings.append(Finding(code=code, category=category, evidence_source=source,
                                message=message, locations=locations or []))

    target = constraints.target_slot_count
    if target is None and constraints.slots:
        target = len(constraints.slots)
    for message in analysis.missing:
        add("unknown_pronunciation", "missing_information", message)
    if analysis.ambiguous:
        add("ambiguous_pronunciation", "missing_information", "Multiple dictionary readings; select a pronunciation before positional checks.")
    if target is None:
        add("missing_slot_count", "missing_information", "Target vocal slots unknown; no melody-fit claim is possible.")
    elif analysis.count_options is not None:
        deltas = [count - target for count in analysis.count_options]
        add("slot_count", "deterministic", f"Syllable counts {analysis.count_options}; slots {target}; deltas {deltas}. Counts alone do not establish fit.")
        if all(delta != 0 for delta in deltas):
            add("count_mismatch", "heuristic", "Default one-syllable-per-slot layout differs; revise text or explicitly annotate performance mapping.")

    selected = analysis.selected_syllables()
    slot_lookup = {s.id: s for s in constraints.slots}
    bindings = alignment.bindings if alignment else []
    if bindings and alignment.constraint_version not in (None, constraints.version):
        add("stale_alignment", "missing_information", "This candidate's mapping belongs to an older constraint version; create a revised candidate/mapping for the current melody.")
        bindings = []
    if selected is not None:
        for binding in bindings:
            if binding.syllable_index >= len(selected):
                raise ValueError("alignment syllable index exceeds selected pronunciation")
    if not bindings or selected is None:
        add("missing_alignment", "missing_information", "Explicit resolved syllable-to-slot mapping required for positional checks.")
    else:
        mapped = {b.syllable_index for b in bindings}
        used_slots = {sid for b in bindings for sid in b.slot_ids}
        if mapped != set(range(len(selected))) or used_slots != set(slot_lookup):
            add("partial_alignment", "missing_information", "Mapping does not cover every syllable and vocal slot.")
        if not alignment.confirmed:
            add("unconfirmed_alignment", "missing_information", "Mapping is provisional; validate it by singing.")
        for binding in bindings:
            if not set(binding.slot_ids) <= set(slot_lookup):
                raise ValueError("unknown slot in alignment")
            token, syllable = selected[binding.syllable_index]
            slots = [slot_lookup[sid] for sid in binding.slot_ids]
            location = [binding.syllable_index]
            if token.language == "en" and syllable.stress == 1 and any(s.strong is False for s in slots):
                add("stress_risk", "heuristic", f"Primary lexical stress in '{token.text}' maps to a weak musical position; phrase stress may differ.", location)
            if token.language == "zh" and any((syllable.tone == 2 and s.contour == "falling") or
                                                (syllable.tone == 4 and s.contour == "rising") for s in slots):
                add("tone_risk", "heuristic", f"Citation tone of '{token.text}' may oppose annotated within-slot melody contour; verify intelligibility.", location)
            if any(s.sustained for s in slots):
                add("sustain_check", "heuristic", f"Check sustained vowel/final '{syllable.nucleus}' in '{token.text}', register and final-consonant release with singer.", location)
            if any(s.confirmed is False for s in slots):
                add("unconfirmed_slot", "missing_information", "Mapped musical annotation is not yet confirmed.", location)

    if any(t.language == "en" for t in analysis.tokens) and not any(s.strong is not None for s in constraints.slots):
        add("missing_strong_beats", "missing_information", "Musical beat strength unknown; stress check skipped.")
    if any(t.language == "zh" for t in analysis.tokens) and not any(s.contour is not None for s in constraints.slots):
        add("missing_pitch_contour", "missing_information", "Within-slot melodic contours unknown; tone check skipped.")

    if selected is not None:
        for index, (token, syllable) in enumerate(selected):
            consonants = [not bool(VOWEL.fullmatch(phone)) for phone in syllable.phones]
            longest = max((len(list(group)) for value, group in groupby(consonants) if value), default=0)
            if longest >= 3:
                add("consonant_cluster", "heuristic", f"'{token.text}' has a run of {longest} consonants under heuristic syllabification; check articulation.", [index])
        for index in range(1, len(selected)):
            previous, _ = selected[index - 1]
            current, _ = selected[index]
            if current.language != previous.language:
                add("language_switch", "heuristic", f"Check mouth/vowel transition at '{previous.text}' → '{current.text}'.", [index - 1, index])
    if duration is not None and analysis.count_options:
        rates = [round(count / duration, 2) for count in analysis.count_options]
        add("density", "deterministic", f"Whole-line density {rates} syllables/s; this is not a difficulty score.")
        if max(rates) > density_threshold:
            add("density_risk", "heuristic", f"Density exceeds configurable {density_threshold} syllables/s screening threshold; check local articulation and dance breath.")
    else:
        add("missing_duration", "missing_information", "No complete time interval/count; syllables-per-second cannot be computed.")
    if not any(s.breath_after and s.confirmed for s in constraints.slots):
        add("breath_check", "heuristic", "No confirmed breathing gap supplied; singer must check phrase length and dance movement. Punctuation is not a rest.")
    for tag in feedback_tags or []:
        add("singing_feedback", "human_confirmation", f"Singer requested local revision: {tag}", source="annotation")
    return findings


def analyze_candidate(project: Project, line: LyricLine, candidate: Candidate, density_threshold=6.0) -> CandidateReport:
    analysis = extract_phonetic_features(candidate.text, candidate.pronunciation_overrides)
    relevant = [f for f in project.feedback if f.candidate_id == candidate.id
                and f.context_hash == context_hash(line, candidate)]
    tags = relevant[-1].tags if relevant and relevant[-1].status == "needs_revision" else []
    duration = line.end - line.start if line.start is not None and line.end is not None else None
    findings = detect_fit_issues(analysis, line.constraints, candidate.alignment, duration=duration,
                                density_threshold=density_threshold, feedback_tags=tags)
    target = line.constraints.target_slot_count
    if target is None and line.constraints.slots:
        target = len(line.constraints.slots)
    triggers = {"count_mismatch", "stress_risk", "tone_risk", "sustain_check", "consonant_cluster",
                "density_risk", "singing_feedback", "language_switch"}
    return CandidateReport(candidate_id=candidate.id, text=candidate.text, family=candidate.family,
                           context_hash=context_hash(line, candidate), analysis=analysis, target_slots=target,
                           count_deltas=[n - target for n in analysis.count_options] if target is not None and analysis.count_options else None,
                           findings=findings, review_status=review_status(project, line, candidate),
                           substitution_suggested=any(f.code in triggers for f in findings))


def evaluate_substitutions(project: Project, line: LyricLine, candidates: list[Candidate] | None = None):
    reports = [analyze_candidate(project, line, c) for c in (candidates if candidates is not None else line.candidates)]
    # Explain a conservative screening preference. Never compare unknown counts as if they were 0.
    known = [r for r in reports if r.count_deltas is not None and not r.analysis.ambiguous]
    recommendation = None
    if known:
        best = min(known, key=lambda r: min(abs(d) for d in r.count_deltas))
        recommendation = {"candidate_id": best.candidate_id, "basis": "Smallest known absolute count delta under default mapping; tie uses input order. This does not assess literary quality or prove singability."}
    return {"line_id": line.id, "reports": [r.model_dump() for r in reports],
            "candidate_metadata": [{"id": c.id, "parent_id": c.parent_id, "strategies": c.strategies,
                                    "reason": c.reason, "origin": c.origin} for c in (candidates if candidates is not None else line.candidates)],
            "screening_recommendation": recommendation,
            "editorial_review": "LLM/user must compare emotional meaning, imagery, naturalness and rhyme; no numeric literary score.",
            "final_candidate_id": line.final_candidate_id}
