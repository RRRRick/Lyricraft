from pathlib import Path

import pytest

from lyricraft.preview.backend import check_vocoder, probe
from lyricraft.preview.score import Fixture, compile_pair, frame_counts

PAIR = Path(__file__).parents[1] / "examples/preview/en_pair.json"


@pytest.fixture
def pair():
    return Fixture.model_validate_json(PAIR.read_bytes(), strict=True)


def test_pair(pair):
    a, b = compile_pair(pair)
    assert a.constraints == b.constraints
    assert a.phones != b.phones
    for s in (a, b):
        assert s.song_offset_ms == 12000
        assert len(s.constraints.notes) == 7 and len(s.constraints.slots) == 6
        assert s.constraints.notes[3].onset == 2
        assert s.constraints.slots[-1].duration == 1.75
        assert s.constraints.slots[-1].note_ids == ["n6", "n7"]
        assert s.candidate.alignment.bindings[-1].technique == "melisma"
        assert [p.duration_ms for p in s.phones if p.symbol == "SP"] == [250]
        durations = [p.duration_ms for p in s.phones]
        assert sum(durations) == s.duration_ms == 5000
        assert sum(frame_counts(durations, 44100, 512)) == 431
        for p in s.phones:
            assert s.candidate.text.startswith(p.word, p.offset)


@pytest.mark.parametrize(
    "change,code",
    [
        (lambda f: setattr(f, "pitch_unit", None), "PITCH_UNIT_UNKNOWN"),
        (lambda f: setattr(f, "constraint_version", 2), "STALE_ALIGNMENT"),
        (lambda f: f.slot_note_ids[0].append("bad"), "slot_note_ids"),
        (lambda f: setattr(f.notes[1], "start_ms", 490), "overlap"),
        (lambda f: setattr(f.notes[-1], "start_ms", 4010), "rest within slot"),
        (lambda f: f.readings.pop("glow"), "UNMAPPED_PHONE: glow@23"),
        (lambda f: f.readings["rain"].durations_ms.pop(), "durations_ms"),
        (lambda f: f.candidates.reverse() or setattr(f.candidates[0], "id", "a"), "distinct"),
    ],
)
def test_invalid(pair, change, code):
    change(pair)
    with pytest.raises(ValueError, match=code):
        compile_pair(pair)


def test_no_voice(tmp_path):
    report, sessions = probe(tmp_path)
    assert not sessions and "dsconfig.yaml" in str(report.missing)


def test_vocoder_mismatch():
    with pytest.raises(ValueError, match="VOCODER_MISMATCH: sample_rate"):
        check_vocoder({"sample_rate": 44100}, {"sample_rate": 48000})


def test_published_pair(pair):
    import json
    import wave
    from array import array
    from lyricraft.preview.backend import digest, fingerprint

    folder = PAIR.parent / "qixuan"
    manifest = json.loads((folder / "manifest.json").read_text())
    probe_data = json.loads((PAIR.parents[2] / "docs/preview/probe.json").read_text())
    assert not probe_data["missing"]
    assert len({a["wav_sha256"] for a in manifest["assets"]}) == 2
    for score, data, asset in zip(compile_pair(pair), manifest["inputs"], manifest["assets"], strict=True):
        assert data == score.model_dump(exclude={"candidate": {"created_at"}})
        assert asset["candidate_id"] == score.candidate.id
        assert asset["voice_hash"] == fingerprint(probe_data["files"])
        assert asset["input_hash"] == fingerprint(
            [
                data,
                asset["voice_hash"],
                asset["backend_version"],
                manifest["settings"],
                manifest["dependencies"],
            ]
        )
        path = folder / asset["wav_path"]
        assert digest(path) == asset["wav_sha256"]
        with wave.open(str(path)) as audio:
            assert audio.getnchannels() == 1 and audio.getsampwidth() == 2
            assert audio.getframerate() == asset["sample_rate"] == 44100
            assert asset["play_end_ms"] - asset["play_start_ms"] == score.duration_ms
            assert audio.getnframes() >= asset["play_end_ms"] * 44.1
            audio.setpos(round(asset["play_start_ms"] * 44.1))
            samples = array("h", audio.readframes(220500))
            assert len(samples) == 220500 and max(samples) > 100


def test_render_without_voice_does_not_publish(tmp_path, capsys):
    from lyricraft.cli import main

    out = tmp_path / "absent"
    assert (
        main(["preview", "render", "--fixture", str(PAIR), "--out", str(out), "--voice-dir", str(tmp_path)])
        == 2
    )
    assert "VOICE_ASSET_MISSING" in capsys.readouterr().err
    assert not out.exists()


def test_compile_refuses_to_overwrite(tmp_path):
    from lyricraft.cli import main

    target = tmp_path / "song.json"
    target.write_bytes(b"existing project")
    assert main(["preview", "compile", "--fixture", str(PAIR), "--output", str(target)]) == 2
    assert target.read_bytes() == b"existing project"
