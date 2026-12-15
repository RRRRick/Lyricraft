"""Local inventory and signature inspection. Heavy imports stay optional."""

from hashlib import file_digest, sha256
from importlib import metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

from pydantic import Field

from ..models import Model


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def fingerprint(data):
    return sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


class Probe(Model):
    python: str = platform.python_version()
    executable: str = sys.executable
    cpu: str = platform.processor() or platform.machine()
    gpu: str = "nvidia-smi unavailable"
    dependencies: dict[str, str] = Field(default_factory=dict)
    providers: list[str] = Field(default_factory=list)
    files: dict[str, str] = Field(default_factory=dict)
    configs: dict = Field(default_factory=dict)
    signatures: dict = Field(default_factory=dict)
    voice_id: str | None = None
    languages: dict = Field(default_factory=dict)
    missing: list[str] = Field(default_factory=list)
    route: str = "unavailable"


def check_vocoder(ac, voc):
    for k in (
        "sample_rate",
        "hop_size",
        "fft_size",
        "win_size",
        "num_mel_bins",
        "mel_fmin",
        "mel_fmax",
        "mel_base",
        "mel_scale",
        "vocoder",
    ):
        if k not in ac or ac[k] != voc.get("name" if k == "vocoder" else k):
            raise ValueError(f"VOCODER_MISMATCH: {k}")


def signature(nodes):
    return {node.name: dict(dtype=node.type, shape=node.shape) for node in nodes}


def probe(root: Path, vocoder: Path | None = None):
    report = Probe()
    sessions = {}
    vocoder = vocoder or root / "dsvocoder"
    if Path("/proc/cpuinfo").exists():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                report.cpu = line.split(":", 1)[1].strip()
                break
    if shutil.which("nvidia-smi"):
        try:
            proc = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=5)
            report.gpu = (proc.stdout or proc.stderr).strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            report.gpu = str(e)
    for lib in ("onnxruntime", "numpy", "pyyaml", "pydantic"):
        try:
            report.dependencies[lib] = metadata.version(lib)
        except metadata.PackageNotFoundError:
            report.missing.append(f"dependency: {lib}")
    for prefix, folder in (("voice", root), ("vocoder", vocoder)):
        for path in sorted(folder.rglob("*")):
            if prefix == "voice" and vocoder.is_relative_to(root) and path.is_relative_to(vocoder):
                continue
            if path.is_file() and path.suffix.lower() in {".yaml", ".json", ".onnx", ".ckpt", ".emb"}:
                report.files[f"{prefix}/{path.relative_to(folder)}"] = digest(path)
    acoustic_hash = "86c21d6b3a2e60e653af3cd6aa117d68523ea3eefe471a790e85b662bdc9220b"
    if any(k.endswith(".ckpt") for k in report.files) and not (root / "dsconfig.yaml").exists():
        report.missing.append("UNSUPPORTED_MODEL_INPUT: checkpoint needs OpenVPI")
    if any(k.endswith(".ckpt") for k in report.files):
        report.route = "checkpoint detected; requires matching OpenVPI environment"
    for name, folder in (
        ("acoustic", root),
        ("dsvariance", root / "dsvariance"),
        ("dsdur", root / "dsdur"),
        ("dspitch", root / "dspitch"),
        ("vocoder", vocoder),
    ):
        cfg = folder / ("vocoder.yaml" if name == "vocoder" else "dsconfig.yaml")
        if not cfg.is_file():
            if name not in ("dsdur", "dspitch"):
                report.missing.append(f"VOICE_ASSET_MISSING: {cfg}")
            continue
        try:
            import yaml

            config = yaml.safe_load(cfg.read_text(encoding="utf-8-sig"))
            if not isinstance(config, dict):
                raise ValueError("invalid config")
            report.configs[name] = config
            if name in ("acoustic", "dsvariance"):
                for key in ("languages", "phonemes"):
                    table = json.loads((folder / config[key]).read_text(encoding="utf-8-sig"))
                    if key == "languages":
                        report.languages[name] = table
                        if "en" not in table:
                            raise ValueError("missing English language ID")
                    if key == "phonemes" and "SP" not in table:
                        raise ValueError("missing SP")
        except Exception as exc:
            report.missing.append(f"VOICE_ASSET_MISSING: {cfg}: {exc}")
    try:
        if "acoustic" in report.configs and "vocoder" in report.configs:
            check_vocoder(report.configs["acoustic"], report.configs["vocoder"])
        if "acoustic" in report.configs:
            model_name = report.configs["acoustic"].get("acoustic")
            if report.files.get(f"voice/{model_name}") == acoustic_hash:
                report.voice_id = "Qixuan v2.7.0"
            else:
                report.missing.append(f"UNSUPPORTED_MODEL_INPUT: unverified acoustic model {model_name}")
        import onnxruntime as ort

        report.providers = ort.get_available_providers()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        # Default graph optimization aborts in ORT 1.20.1 on this release.
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        for key in report.files:
            if not key.endswith(".onnx"):
                continue
            prefix, rel = key.split("/", 1)
            path = (root if prefix == "voice" else vocoder) / rel
            model = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
            report.signatures[key] = dict(
                inputs=signature(model.get_inputs()), outputs=signature(model.get_outputs())
            )
            sessions[key] = model
        for name, prefix, keys in (
            ("acoustic", "voice/", ["acoustic"]),
            ("dsvariance", "voice/dsvariance/", ["linguistic", "variance"]),
            ("vocoder", "vocoder/", ["model"]),
        ):
            for key in keys:
                path = prefix + report.configs.get(name, {}).get(key, "")
                if path not in sessions:
                    report.missing.append(f"VOICE_ASSET_MISSING: {name}.{key} {path}")
        if not report.missing:
            report.route = (
                "OpenUtau ONNX + external vocoder, CPU; manual timing and pitch, predicted variance"
            )
    except Exception as exc:
        report.missing.append(str(exc))
    return report, sessions
