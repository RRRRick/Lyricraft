"""Standalone preview commands. Never load or modify a project."""

import json
from time import perf_counter

from .score import Fixture, compile_pair


def execute(args):
    start = perf_counter()
    if args.action != "doctor":
        try:
            fixture = Fixture.model_validate_json(args.fixture.read_bytes(), strict=True)
        except ValueError as exc:
            raise ValueError(f"MISSING_SCORE: {exc}") from exc
        scores = compile_pair(fixture)
        data = [s.model_dump() for s in scores]
    if args.action != "compile":
        from .backend import probe

        report, sessions = probe(args.voice_dir, args.vocoder_dir)
        data = report.model_dump()
        if args.action == "render":
            if report.missing:
                raise ValueError(" | ".join(report.missing))
            try:
                from .diffsinger_onnx import render

                render(scores, args.voice_dir, report, sessions, args.out, perf_counter() - start)
            except (ValueError, OSError):
                raise
            except Exception as exc:
                raise ValueError(f"RENDER_FAILED: {exc}") from exc
            print(args.out / "manifest.json")
            return
    content = json.dumps(data, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            print(content, file=stream)
    else:
        print(content)
    if args.action == "doctor" and report.missing:
        raise ValueError(" | ".join(report.missing))
