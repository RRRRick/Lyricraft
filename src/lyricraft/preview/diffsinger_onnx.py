"""Qixuan 2.7 OpenUtau profile, CPU inference only."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import wave

import numpy as np

from ..models import Model
from .backend import digest, fingerprint
from .score import frame_counts

SETTINGS = dict(
    steps=32,
    depth=0.6,
    margin_ms=200,
    velocity=1.0,
    gender=0.0,
    pitch="score MIDI with 58ms transitions",
    device="CPUExecutionProvider",
)
VERSION = "qixuan-onnx-1"


class Asset(Model):
    candidate_id: str
    constraint_version: int
    input_hash: str
    voice_id: str
    voice_hash: str
    backend_version: str
    wav_path: str
    wav_sha256: str
    sample_rate: int
    duration_ms: float
    play_start_ms: int
    play_end_ms: int
    song_offset_ms: int
    inference_seconds: float
    peak: float
    rms: float


class Manifest(Model):
    assets: list[Asset]
    inputs: list[dict]
    dependencies: dict
    settings: dict
    load_seconds: float
    credit: str = "AI 合成试听稿 · 绮萱 Qixuan v2.7.0 · DiffSinger / OpenVPI"


def run(session, **feeds):
    types = {"tensor(float)": np.float32, "tensor(int64)": np.int64, "tensor(bool)": np.bool_}
    if set(feeds) != {i.name for i in session.get_inputs()}:
        raise ValueError(
            f"UNSUPPORTED_MODEL_INPUT: expected {[i.name for i in session.get_inputs()]}, got {list(feeds)}"
        )
    for node in session.get_inputs():
        x = feeds[node.name]
        if (
            x.dtype != types.get(node.type)
            or x.ndim != len(node.shape)
            or any(isinstance(d, int) and d != n for d, n in zip(node.shape, x.shape))
        ):
            raise ValueError(f"UNSUPPORTED_MODEL_INPUT: {node.name} {node.type} {node.shape}")
    outputs = session.run(None, feeds)
    if not all(np.isfinite(x).all() for x in outputs):
        raise ValueError("RENDER_FAILED: nonfinite model output")
    return dict(zip([o.name for o in session.get_outputs()], outputs, strict=True))


def encode(score, folder, cfg, languages):
    table = json.loads((folder / cfg["phonemes"]).read_text(encoding="utf-8-sig"))
    tokens, ids = [table["SP"]], [0]
    for p in score.phones:
        if p.symbol not in table:
            raise ValueError(f"UNMAPPED_PHONE: {p.word}@{p.offset} {p.symbol}")
        tokens.append(table[p.symbol])
        ids.append(0 if p.symbol == "SP" else languages["en"])
    return dict(
        tokens=np.array([tokens + [table["SP"]]], np.int64), languages=np.array([ids + [0]], np.int64)
    )


def infer(score, root, report, sessions):
    ac, var = (report.configs[k] for k in ("acoustic", "dsvariance"))
    rate, hop = ac["sample_rate"], ac["hop_size"]
    if (rate, hop) != (var["sample_rate"], var["hop_size"]) or ac["max_depth"] < SETTINGS["depth"]:
        raise ValueError("UNSUPPORTED_MODEL_INPUT: variance frame rate or max_depth")
    margin = SETTINGS["margin_ms"]
    counts = frame_counts([margin, *(p.duration_ms for p in score.phones), margin], rate, hop)
    dur = np.array([counts], np.int64)
    frames = sum(counts)
    # SP handles rests. Keep pitch continuous through unvoiced frames as in singing training data.
    notes = score.constraints.notes
    ms = (np.arange(frames) + 0.5) * hop * 1000 / rate - margin
    midi = np.full(frames, notes[0].pitch)
    for prev, note in zip(notes, notes[1:]):
        midi += (note.pitch - prev.pitch) * np.clip((ms - note.onset * 1000) / 58 + 0.5, 0, 1)
    pitch = midi[None].astype(np.float32)
    f0 = (440 * 2 ** ((pitch - 69) / 12)).astype(np.float32)
    steps = np.array(SETTINGS["steps"], np.int64)
    linguistic = run(
        sessions["voice/dsvariance/" + var["linguistic"]],
        ph_dur=dur,
        **encode(score, root / "dsvariance", var, report.languages["dsvariance"]),
    )
    # Both masked channels are regenerated over the whole phrase.
    curves = run(
        sessions["voice/dsvariance/" + var["variance"]],
        encoder_out=linguistic["encoder_out"],
        ph_dur=dur,
        pitch=pitch,
        retake=np.ones((1, frames, 2), bool),
        steps=steps,
        breathiness=np.zeros_like(pitch),
        voicing=np.zeros_like(pitch),
    )
    mel = run(
        sessions["voice/" + ac["acoustic"]],
        durations=dur,
        f0=f0,
        steps=steps,
        depth=np.array(SETTINGS["depth"], np.float32),
        gender=np.full_like(pitch, SETTINGS["gender"]),
        velocity=np.full_like(pitch, SETTINGS["velocity"]),
        breathiness=curves["breathiness_pred"],
        voicing=curves["voicing_pred"],
        **encode(score, root, ac, report.languages["acoustic"]),
    )["mel"]
    if mel.shape != (1, frames, ac["num_mel_bins"]):
        raise ValueError(f"VOCODER_MISMATCH: mel {mel.shape}")
    wav = run(sessions["vocoder/" + report.configs["vocoder"]["model"]], mel=mel, f0=f0)["waveform"]
    if wav.shape != (1, frames * hop):
        raise ValueError(f"RENDER_FAILED: waveform {wav.shape}")
    return wav[0]


def save_wav(path, samples, rate, start, end):
    if not np.isfinite(samples).all() or len(samples) * 1000 < end * rate:
        raise ValueError("RENDER_FAILED: nonfinite or truncated audio")
    gain = min(1.0, 0.98 / max(float(np.abs(samples).max()), 1e-9))
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", ""))
        stream.writeframes(np.rint(samples * gain * 32767).astype("<i2").tobytes())
    with wave.open(str(path), "rb") as stream:
        if stream.getframerate() != rate or stream.getnframes() != len(samples):
            raise ValueError("RENDER_FAILED: WAV header")
        decoded = np.frombuffer(stream.readframes(len(samples)), dtype="<i2") / 32768
    active = decoded[round(start * rate / 1000) : round(end * rate / 1000)]
    rms = float(np.sqrt(np.mean(active**2)))
    if rms < 1e-5:
        raise ValueError("RENDER_FAILED: silent WAV")
    return dict(rms=rms, peak=float(np.max(np.abs(decoded))), wav_sha256=digest(path))


def render(scores, root, report, sessions, out: Path, load_seconds):
    if out.exists():
        raise ValueError(f"RENDER_FAILED: choose a new output directory: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    rate = report.configs["acoustic"]["sample_rate"]
    start = SETTINGS["margin_ms"]
    voice_hash = fingerprint(report.files)
    assets, inputs = [], []
    with TemporaryDirectory(dir=out.parent) as temp:
        for score in scores:
            before = perf_counter()
            wav = infer(score, root, report, sessions)
            elapsed = perf_counter() - before
            path = Path(temp) / (score.candidate.id + ".wav")
            end = start + score.duration_ms
            data = score.model_dump(exclude={"candidate": {"created_at"}})
            inputs.append(data)
            key = fingerprint([data, voice_hash, VERSION, SETTINGS, report.dependencies])
            assets.append(
                Asset(
                    candidate_id=score.candidate.id,
                    constraint_version=score.constraints.version,
                    input_hash=key,
                    voice_id=report.voice_id,
                    voice_hash=voice_hash,
                    backend_version=VERSION,
                    wav_path=path.name,
                    sample_rate=rate,
                    duration_ms=1000 * len(wav) / rate,
                    play_start_ms=start,
                    play_end_ms=end,
                    song_offset_ms=score.song_offset_ms,
                    inference_seconds=elapsed,
                    **save_wav(path, wav, rate, start, end),
                )
            )
        if len({a.wav_sha256 for a in assets}) != 2:
            raise ValueError("RENDER_FAILED: identical WAVs")
        manifest = Manifest(
            assets=assets,
            inputs=inputs,
            dependencies=report.dependencies,
            settings=SETTINGS,
            load_seconds=load_seconds,
        )
        (Path(temp) / "manifest.json").write_text(manifest.model_dump_json(indent=2) + "\n")
        Path(temp).rename(out)
