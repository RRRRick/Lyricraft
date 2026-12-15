import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from sonicide_lyrics_fitting.cli import main
from sonicide_lyrics_fitting.fitting import analyze_candidate, evaluate_substitutions
from sonicide_lyrics_fitting.formats import export_csv, export_markdown, import_csv, merge_snapshot, parse_markdown
from sonicide_lyrics_fitting.models import (Alignment, Binding, Candidate, Constraints, Feedback, LyricLine,
                                           Project, Section, VocalSlot, context_hash, get_line, review_status)
from sonicide_lyrics_fitting.phonetic_substitution import (SubstitutionResponse, create_request,
                                                        generate_substitutions, ingest_response)
from sonicide_lyrics_fitting.phonetics import extract_phonetic_features, from_arpabet, from_pinyin, tokenize
from sonicide_lyrics_fitting.storage import load_project, save_project
from sonicide_lyrics_fitting.workflow import add_candidates, finalize, record_singing_feedback, reopen, update_constraints


@pytest.fixture
def project():
    candidate = Candidate(id="c1", family="C", text="余烬，we rise", pronunciation_overrides={
        "余": from_pinyin("yu2"), "烬": from_pinyin("jin4"),
        "we": from_arpabet(["W", "IY1"], "annotation", "test singer reading"),
        "rise": from_arpabet(["R", "AY1", "Z"], "annotation", "test singer reading"),
    })
    line = LyricLine(id="l1", start=0, end=2, candidates=[candidate],
                     constraints=Constraints(target_slot_count=4, source="synthetic test only"))
    return Project(id="project1", sections=[Section(id="s1", name="Verse", lines=[line])])


def feedback(project, status="approved"):
    line = project.all_lines()[0]
    return Feedback(candidate_id="c1", context_hash=context_hash(line, line.candidates[0]),
                    status=status, note="SIMULATED TEST FEEDBACK, not a real singing result")


def approve(project):
    return record_singing_feedback(project, feedback(project), project.revision)


def responses(request):
    return SubstitutionResponse(request_id=request.id, provider="test-fixture", editorial_comparison="Test only.", candidates=[
        Candidate(id="a1", family="A", text="We rise again", parent_id="c1", strategies=["A"], reason="shorter wording"),
        Candidate(id="b1", family="B", text="余烬生光", parent_id="c1", strategies=["B"], reason="Chinese imagery"),
        Candidate(id="d1", family="C", text="微光，rise", parent_id="c1", strategies=["D"], reason="switch at a phrase boundary"),
    ])


def test_mixed_offsets_and_contractions():
    text = "余烬we’re still-alive，42！かな"
    tokens = tokenize(text)
    assert [t.text for t in tokens] == ["余", "烬", "we’re", "still-alive", "4", "2", "か", "な"]
    assert all(text[t.start:t.end] == t.text for t in tokens)
    assert tokens[-1].language == "unknown"


def test_annotated_analysis_and_no_fit_claim(project):
    line = project.all_lines()[0]
    report = analyze_candidate(project, line, line.candidates[0])
    assert report.analysis.count_options == [4]
    assert report.count_deltas == [0]
    assert report.review_status == "awaiting_singing"
    assert any(f.code == "missing_alignment" for f in report.findings)
    assert all(v.source == "annotation" for t in report.analysis.tokens for v in t.variants)


def test_unknown_pronunciation_never_exact(monkeypatch):
    def unavailable():
        raise ImportError("not installed")
    monkeypatch.setattr("sonicide_lyrics_fitting.phonetics.english_dictionary", unavailable)
    result = extract_phonetic_features("Zzxq9")
    assert result.count_options is None
    assert not result.complete
    assert len(result.tokens) == 2
    assert result.missing


def test_multiple_readings_not_selected_by_slot(monkeypatch):
    monkeypatch.setattr("sonicide_lyrics_fitting.phonetics.english_dictionary", lambda: (
        {"fire": [["F", "AY1", "R"], ["F", "AY1", "ER0"]]}, "test dictionary"))
    result = extract_phonetic_features("fire")
    assert result.count_options == [1, 2]
    assert result.ambiguous and result.selected_syllables() is None


def test_offset_override_selects_only_occurrence(monkeypatch):
    monkeypatch.setattr("sonicide_lyrics_fitting.phonetics.english_dictionary", lambda: ({"go": [["G", "OW1"]]}, "test"))
    result = extract_phonetic_features("go go", {"@0:2": from_arpabet(["G", "OW0"], "annotation", "weak first go")})
    assert result.tokens[0].variants[0].source == "annotation"
    assert result.tokens[1].variants[0].source == "dictionary"
    with pytest.raises(ValueError, match="unused"):
        extract_phonetic_features("go", {"@9:10": from_pinyin("wo3")})


def test_empty_and_invalid_annotations():
    assert extract_phonetic_features("，！ ").count_options is None
    with pytest.raises(ValueError):
        from_arpabet(["Z", "Z"], "annotation", "invalid")
    with pytest.raises(ValueError):
        from_pinyin("wo")


@pytest.mark.parametrize("changes", [{"start": 3, "end": 1}, {"start": float("nan")}, {"constraints": {"target_slot_count": 0}}])
def test_invalid_line_values(changes):
    with pytest.raises(ValidationError):
        LyricLine(id="bad", **changes)


def test_duplicate_refs_rejected(project):
    data = project.model_dump()
    data["sections"][0]["lines"].append(data["sections"][0]["lines"][0])
    with pytest.raises(ValueError):
        Project.model_validate(data)
    with pytest.raises(ValueError):
        Constraints(target_slot_count=3, slots=[VocalSlot(id="s")])
    with pytest.raises(ValueError):
        LyricLine(candidates=[Candidate(family="A", text="go", parent_id="missing")])


def test_explicit_alignment_risks(project):
    line = project.all_lines()[0]
    line.constraints = Constraints(slots=[
        VocalSlot(id="s0", contour="falling", confirmed=True),
        VocalSlot(id="s1", contour="rising", sustained=True, confirmed=True),
        VocalSlot(id="s2", strong=False, confirmed=True),
        VocalSlot(id="s3", strong=True, confirmed=True),
    ])
    line.candidates[0].alignment = Alignment(confirmed=True, bindings=[Binding(syllable_index=i, slot_ids=[f"s{i}"]) for i in range(4)])
    report = analyze_candidate(project, line, line.candidates[0])
    codes = {f.code for f in report.findings}
    assert {"tone_risk", "stress_risk", "sustain_check"} <= codes
    assert not any(f.category == "deterministic" and f.code in {"tone_risk", "stress_risk"} for f in report.findings)


def test_melisma_allowed_and_index_validated(project):
    line = project.all_lines()[0]
    line.constraints = Constraints(slots=[VocalSlot(id=f"s{i}") for i in range(5)])
    line.candidates[0].alignment = Alignment(bindings=[Binding(syllable_index=0, slot_ids=["s0", "s1"], technique="melisma")])
    Project.model_validate(project.model_dump())
    line.candidates[0].alignment.bindings[0].syllable_index = 99
    with pytest.raises(ValueError, match="syllable index"):
        analyze_candidate(project, line, line.candidates[0])
    line.candidates[0].alignment.bindings[0].technique = "normal"
    with pytest.raises(ValueError):
        Project.model_validate(project.model_dump())


def test_approval_and_finalization(project):
    with pytest.raises(ValueError, match="approval"):
        finalize(project, "l1", "c1")
    result = finalize(approve(project), "l1", "c1")
    assert result.all_lines()[0].final_candidate_id == "c1"
    assert project.feedback == []  # Operations do not mutate callers.
    result = reopen(result, "l1", "c1", "user requested a new ending")
    assert result.all_lines()[0].final_candidate_id is None
    assert review_status(result, result.all_lines()[0], result.all_lines()[0].candidates[0]) == "awaiting_singing"
    assert len(result.feedback) == 1


def test_approved_parent_locked_until_reopened(project):
    result = approve(project)
    replacement = Candidate(family="B", text="灰烬生光", parent_id="c1", reason="local revision")
    with pytest.raises(ValueError, match="protected"):
        add_candidates(result, "l1", [replacement])
    with pytest.raises(ValueError, match="protected"):
        create_request(result, "l1", "c1")
    result = reopen(result, "l1", "c1", "user asked for Chinese")
    result = add_candidates(result, "l1", [replacement])
    assert len(result.all_lines()[0].candidates) == 2
    assert result.all_lines()[0].candidates[0].text == project.all_lines()[0].candidates[0].text


def test_constraints_invalidate_but_do_not_unlock(project):
    result = finalize(approve(project), "l1", "c1")
    result = update_constraints(result, "l1", Constraints(version=2, target_slot_count=5))
    line = result.all_lines()[0]
    assert line.final_candidate_id is None
    assert review_status(result, line, line.candidates[0]) == "awaiting_singing"
    with pytest.raises(ValueError, match="protected"):
        create_request(result, "l1", "c1")
    with pytest.raises(ValueError, match="stale"):
        record_singing_feedback(result, feedback(project), result.revision)


def test_storage_revision_and_atomic_failure(project, tmp_path, monkeypatch):
    path = tmp_path / "song.json"
    initial = save_project(path, project, None)
    assert load_project(path) == initial
    saved = save_project(path, approve(initial), 0)
    assert saved.revision == 1
    with pytest.raises(ValueError, match="conflict"):
        save_project(path, initial, 0)
    previous = path.read_bytes()
    def fail(*args):
        raise OSError("simulated failed replacement")
    monkeypatch.setattr("sonicide_lyrics_fitting.storage.os.replace", fail)
    with pytest.raises(OSError):
        save_project(path, saved, 1)
    assert path.read_bytes() == previous


def test_handoff_and_ingest(project):
    result = generate_substitutions(project, "l1", "c1")
    assert result["status"] == "awaiting_generation" and "candidates" not in result
    request = create_request(project, "l1", "c1", "make the last vowel easier to sustain")
    generated = ingest_response(project, request, responses(request))
    assert len(generated.all_lines()[0].candidates) == 4
    assert len(project.all_lines()[0].candidates) == 1
    assert all(c.origin.startswith("llm:") for c in generated.all_lines()[0].candidates[1:])
    with pytest.raises(ValueError, match="stale"):
        ingest_response(generated, request, responses(request))


def test_strategy_validation_and_foreign_parent(project):
    request = create_request(project, "l1", "c1")
    response = responses(request)
    response.candidates[1].strategies = ["A"]
    with pytest.raises(ValueError, match="distinct primary"):
        ingest_response(project, request, response)
    response = responses(request)
    response.candidates[0].parent_id = "another"
    with pytest.raises(ValueError, match="parent"):
        ingest_response(project, request, response)


def test_markdown_roundtrip_and_protected_import(project):
    project.all_lines()[0].original = '含竖线|换行\n和```json\n标记'
    assert parse_markdown(export_markdown(project)) == project
    approved = approve(project)
    incoming = Project.model_validate(approved.model_dump())
    incoming.all_lines()[0].candidates[0].text = "unauthorized change"
    with pytest.raises(ValueError, match="immutable"):
        merge_snapshot(approved, incoming)


def test_csv_roundtrip_and_repeated_import_rejected(project):
    project.all_lines()[0].original = '原文,"引号"\n第二行'
    lines = export_csv(project, "lines")
    empty = Project(id="empty")
    populated = import_csv(empty, lines, "lines")
    assert populated.all_lines()[0].original == project.all_lines()[0].original
    populated = import_csv(populated, export_csv(project, "candidates"), "candidates")
    assert populated.all_lines()[0].candidates[0].pronunciation_overrides == project.all_lines()[0].candidates[0].pronunciation_overrides
    with pytest.raises(ValueError, match="already exists"):
        import_csv(populated, export_csv(project, "candidates"), "candidates")
    assert empty.sections == []


def test_feedback_csv_cannot_approve_old_context(project):
    text = export_csv(approve(project), "feedback")
    changed = update_constraints(project, "l1", Constraints(version=2, target_slot_count=5))
    with pytest.raises(ValueError, match="stale"):
        import_csv(changed, text, "feedback")


def test_comparison_does_not_score_unknowns(project):
    report = evaluate_substitutions(project, project.all_lines()[0])
    assert report["screening_recommendation"]["candidate_id"] == "c1"
    project.all_lines()[0].constraints = Constraints()
    report = evaluate_substitutions(project, project.all_lines()[0])
    assert report["screening_recommendation"] is None
    assert report["reports"][0]["count_deltas"] is None


def test_cli_complete_flow_and_rejection(project, tmp_path, capsys):
    source = tmp_path / "source.json"
    source.write_text(project.model_dump_json())
    target = tmp_path / "working.json"
    base = ["--project", str(target)]
    assert main(["import", str(source), *base, "--format", "json"]) == 0
    assert main(["analyze", *base, "--line", "l1"]) == 0
    assert main(["finalize", *base, "--line", "l1", "--candidate", "c1"]) == 2
    request_path = tmp_path / "request.json"
    assert main(["substitute", "request", *base, "--line", "l1", "--candidate", "c1", "--output", str(request_path)]) == 0
    from sonicide_lyrics_fitting.phonetic_substitution import SubstitutionRequest
    request = SubstitutionRequest.model_validate_json(json.dumps(json.loads(request_path.read_text())["request"]))
    response = tmp_path / "response.json"
    response.write_text(responses(request).model_dump_json())
    assert main(["substitute", "ingest", str(response), *base, "--request", str(request_path)]) == 0
    assert main(["feedback", *base, "--candidate", "c1", "--status", "approved", "--note", "SIMULATED TEST FEEDBACK"]) == 0
    assert main(["finalize", *base, "--line", "l1", "--candidate", "c1"]) == 0
    before = target.read_bytes()
    assert main(["substitute", "request", *base, "--line", "l1", "--candidate", "c1"]) == 2
    assert target.read_bytes() == before
    output = tmp_path / "report.md"
    assert main(["export", *base, "--format", "markdown", "--output", str(output)]) == 0
    assert parse_markdown(output.read_text()).all_lines()[0].final_candidate_id == "c1"
    assert main(["export", *base, "--format", "markdown", "--output", str(target)]) == 2
    assert target.read_bytes() == before
    capsys.readouterr()


def test_approved_line_cannot_bypass_parent_protection(project):
    with pytest.raises(ValueError, match="protected"):
        add_candidates(finalize(approve(project), "l1", "c1"), "l1", [Candidate(family="B", text="别的表达")])


def test_storage_rejects_history_rewrite(project, tmp_path):
    path = tmp_path / "protected.json"
    saved = save_project(path, approve(project), None)
    changed = Project.model_validate(saved.model_dump())
    changed.all_lines()[0].candidates[0].text = "different words"
    with pytest.raises(ValueError, match="immutable"):
        save_project(path, changed, 0)
    assert load_project(path) == saved
    changed = Project.model_validate(saved.model_dump())
    changed.feedback[0].note = "rewritten human feedback"
    with pytest.raises(ValueError, match="append-only"):
        save_project(path, changed, 0)


def test_quantity_mismatch_and_density_are_not_failure_verdicts(project):
    line = project.all_lines()[0]
    line.constraints = Constraints(target_slot_count=3)
    line.end = 0.25
    report = analyze_candidate(project, line, line.candidates[0])
    assert report.count_deltas == [1]
    assert {"density_risk", "count_mismatch"} <= {f.code for f in report.findings}
    assert all(f.category == "heuristic" for f in report.findings if f.code in {"density_risk", "count_mismatch"})
    assert report.review_status == "awaiting_singing"


def test_manual_pinyin_does_not_invent_phonetic_finals():
    reading = from_pinyin("yu2")
    assert reading.syllables[0].initial is None
    assert reading.syllables[0].final is None
    assert "not annotated" in reading.detail


def test_invalid_csv_rolls_back_whole_import(project):
    text = export_csv(project, "candidates")
    empty = Project(sections=[Section(id="s1", name="Verse", lines=[LyricLine(id="l1")])])
    # Same candidate twice in a batch must not leave the first row imported.
    duplicated = text + text.split('\n', 1)[1]
    with pytest.raises(ValueError, match="already exists"):
        import_csv(empty, duplicated, "candidates")
    assert empty.all_lines()[0].candidates == []


def test_feedback_events_must_match_records(project):
    from sonicide_lyrics_fitting.models import ReviewEvent
    project.events.append(ReviewEvent(kind="feedback", line_id="l1", candidate_id="c1", reason="missing record"))
    with pytest.raises(ValueError, match="matching feedback"):
        Project.model_validate(project.model_dump())


def test_real_original_example_has_no_false_approval():
    root = Path(__file__).resolve().parents[1]
    project = load_project(root / "examples/demo-session.json")
    line = project.all_lines()[0]
    assert len(line.candidates) == 6
    assert line.final_candidate_id is None and project.feedback == []
    assert all(analyze_candidate(project, line, c).review_status == "awaiting_singing" for c in line.candidates)


def test_old_mappings_keep_constraint_snapshot(project, tmp_path):
    line = project.all_lines()[0]
    line.constraints = Constraints(version=1, slots=[VocalSlot(id=f"old{i}") for i in range(4)])
    line.candidates[0].alignment = Alignment(bindings=[Binding(syllable_index=i, slot_ids=[f"old{i}"]) for i in range(4)])
    project = Project.model_validate(project.model_dump())
    assert project.all_lines()[0].candidates[0].alignment.constraint_version == 1
    path = tmp_path / "history.json"
    project = save_project(path, approve(project), None)
    updated = update_constraints(project, "l1", Constraints(version=2, slots=[VocalSlot(id="new0")]))
    updated = save_project(path, updated, 0)
    line = updated.all_lines()[0]
    assert line.constraint_history[0].slots[0].id == "old0"
    report = analyze_candidate(updated, line, line.candidates[0])
    assert any(f.code == "stale_alignment" for f in report.findings)
    assert report.review_status == "awaiting_singing"
    assert load_project(path) == updated


def test_committed_example_handoff_replays():
    from sonicide_lyrics_fitting.phonetic_substitution import SubstitutionRequest
    root = Path(__file__).resolve().parents[1] / "examples"
    project = load_project(root / "original.json")
    request = SubstitutionRequest.model_validate(json.loads((root / "demo-request.json").read_text())["request"])
    response = SubstitutionResponse.model_validate_json((root / "substitutions.json").read_text())
    result = ingest_response(project, request, response)
    assert len(result.all_lines()[0].candidates) == 6
    assert result.feedback == []


def test_nonfinal_approved_alternative_does_not_freeze_other_drafts(project):
    project = add_candidates(project, "l1", [Candidate(id="draft", family="B", text="微光")])
    project = approve(project)
    # Approval protects c1; a different, nonfinal draft may still be explored.
    result = add_candidates(project, "l1", [Candidate(id="draft2", parent_id="draft", family="B", text="余光")])
    assert len(result.all_lines()[0].candidates) == 3
    assert review_status(result, result.all_lines()[0], result.all_lines()[0].candidates[0]) == "approved"
