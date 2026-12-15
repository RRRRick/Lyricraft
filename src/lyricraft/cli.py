"""CLI glue; domain logic remains usable without a server or a model API."""
import argparse
from importlib import metadata
import json
import math
from pathlib import Path
import sys

from . import __version__
from .fitting import analyze_candidate, evaluate_substitutions
from .formats import export_csv, export_markdown, import_csv, merge_snapshot, parse_markdown
from .models import (Candidate, Constraints, Feedback, LyricLine, Project, ReviewEvent, Section,
                     context_hash, get_candidate, get_line, uid)
from .phonetic_substitution import SubstitutionRequest, SubstitutionResponse, generate_substitutions, ingest_response
from .storage import load_project, save_project
from .workflow import add_candidates, clone, finalize, record_singing_feedback, reopen, update_constraints


def emit(value):
    print(json.dumps(value, indent=2, ensure_ascii=False))


def write_output(path, content, *, project_path=None):
    if path:
        target = Path(path)
        if project_path and target.resolve() == Path(project_path).resolve():
            raise ValueError("output must not overwrite the project; use workflow commands")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    else:
        print(content, end="" if content.endswith('\n') else '\n')


def parser():
    root = argparse.ArgumentParser(prog="lyricraft", description="Lyricraft bilingual lyrics fitting; human singing approval required")
    root.add_argument("--version", action="version", version=__version__)
    commands = root.add_subparsers(dest="command", required=True)
    preview = commands.add_parser("preview").add_subparsers(dest="action", required=True)
    for action in ("doctor", "compile", "render"):
        sub = preview.add_parser(action)
        if action != "compile":
            sub.add_argument("--voice-dir", type=Path, required=True)
            sub.add_argument("--vocoder-dir", type=Path)
        if action != "doctor":
            sub.add_argument("--fixture", type=Path, required=True)
        if action == "render":
            sub.add_argument("--out", type=Path, required=True)
        else:
            sub.add_argument("--output", type=Path)
    p = commands.add_parser("doctor", help="Report interpreter and dependency availability")
    p = commands.add_parser("schema")
    p.add_argument("--output")
    p.add_argument("--kind", choices=["project", "request", "response"], default="project")
    p = commands.add_parser("init")
    p.add_argument("project")
    p.add_argument("--title", default="Untitled")

    def project_command(name):
        p = commands.add_parser(name)
        p.add_argument("--project", required=True)
        return p

    p = project_command("line-add")
    p.add_argument("--section", required=True, help="Existing or new section ID")
    p.add_argument("--section-name", default="Verse")
    p.add_argument("--id")
    p.add_argument("--original", default="")
    p.add_argument("--meaning", default="")
    p.add_argument("--start", type=float)
    p.add_argument("--end", type=float)
    p.add_argument("--constraints", help="Constraints JSON file")
    p = project_command("candidate-add")
    p.add_argument("--line", required=True)
    p.add_argument("--input", required=True, help="Candidate JSON file")
    p = project_command("constraints-set")
    p.add_argument("--line", required=True)
    p.add_argument("--input", required=True)
    for name in ("analyze", "compare"):
        p = project_command(name)
        p.add_argument("--line")
        p.add_argument("--section")
        if name == "analyze":
            p.add_argument("--density-threshold", type=float, default=6.0)
    p = project_command("feedback")
    p.add_argument("--candidate", required=True)
    p.add_argument("--status", choices=["approved", "needs_revision", "awaiting_singing"], required=True)
    p.add_argument("--note", required=True)
    p.add_argument("--singer")
    p.add_argument("--tag", action="append", default=[])
    for name in ("reopen", "finalize"):
        p = project_command(name)
        p.add_argument("--line", required=True)
        p.add_argument("--candidate", required=True)
        if name == "reopen":
            p.add_argument("--reason", required=True)
    p = project_command("export")
    p.add_argument("--format", choices=["json", "markdown", "csv"], required=True)
    p.add_argument("--table", choices=["lines", "candidates", "feedback"], default="candidates")
    p.add_argument("--output")
    p = project_command("import")
    p.add_argument("input")
    p.add_argument("--format", choices=["json", "markdown", "csv"], required=True)
    p.add_argument("--table", choices=["lines", "candidates", "feedback"], default="candidates")
    p = commands.add_parser("substitute")
    sub = p.add_subparsers(dest="action", required=True)
    p = sub.add_parser("request")
    p.add_argument("--project", required=True)
    p.add_argument("--line", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--instruction", default="")
    p.add_argument("--output")
    p = sub.add_parser("ingest")
    p.add_argument("response")
    p.add_argument("--request", required=True)
    p.add_argument("--project", required=True)
    return root


def run(args):
    command = args.command
    if command == "preview":
        from .preview import execute
        return execute(args)
    if command == "doctor":
        dependencies = {}
        for package in ("pydantic", "pytest", "cmudict", "pypinyin", "uv"):
            try:
                dependencies[package] = metadata.version(package)
            except metadata.PackageNotFoundError:
                dependencies[package] = "missing"
        emit({"python": sys.executable, "python_version": sys.version.split()[0], "dependencies": dependencies})
        return
    if command == "schema":
        cls = {"project": Project, "request": SubstitutionRequest, "response": SubstitutionResponse}[args.kind]
        write_output(args.output, json.dumps(cls.model_json_schema(), indent=2, ensure_ascii=False))
        return
    if command == "init":
        project = save_project(args.project, Project(title=args.title), None)
        emit({"project_id": project.id, "revision": project.revision})
        return
    if command == "import" and not Path(args.project).exists():
        text = Path(args.input).read_text(encoding="utf-8-sig")
        if args.format == "csv":
            project = import_csv(Project(), text, args.table)
        else:
            project = parse_markdown(text) if args.format == "markdown" else Project.model_validate_json(text)
        saved = save_project(args.project, project, None)
        emit({"project_id": saved.id, "revision": saved.revision})
        return
    project = load_project(args.project)
    expected = project.revision
    if command in {"analyze", "compare"}:
        if args.line and args.section:
            raise ValueError("choose either --line or --section")
        if command == "analyze" and (not math.isfinite(args.density_threshold) or args.density_threshold <= 0):
            raise ValueError("density threshold must be positive")
        if args.line:
            lines = [get_line(project, args.line)]
        elif args.section:
            section = next((s for s in project.sections if s.id == args.section), None)
            if section is None:
                raise ValueError("unknown section")
            lines = section.lines
        else:
            lines = project.all_lines()
        if command == "compare":
            emit([evaluate_substitutions(project, line) for line in lines])
        else:
            emit([analyze_candidate(project, line, candidate, args.density_threshold).model_dump()
                  for line in lines for candidate in line.candidates])
        return
    if command == "export":
        content = (project.model_dump_json(indent=2) if args.format == "json" else
                   export_markdown(project) if args.format == "markdown" else export_csv(project, args.table))
        write_output(args.output, content, project_path=args.project)
        return
    if command == "substitute" and args.action == "request":
        result = generate_substitutions(project, args.line, args.candidate, instruction=args.instruction)
        write_output(args.output, json.dumps(result, indent=2, ensure_ascii=False), project_path=args.project)
        return
    if command == "line-add":
        project = clone(project)
        section = next((s for s in project.sections if s.id == args.section), None)
        if section is None:
            section = Section(id=args.section, name=args.section_name)
            project.sections.append(section)
        line = LyricLine(id=args.id or uid(), original=args.original, meaning=args.meaning,
                         start=args.start, end=args.end,
                         constraints=Constraints.model_validate_json(Path(args.constraints).read_text()) if args.constraints else Constraints())
        section.lines.append(line)
        project.events.append(ReviewEvent(kind="import", line_id=line.id, reason="manual line entry"))
    elif command == "candidate-add":
        candidate = Candidate.model_validate_json(Path(args.input).read_text(encoding="utf-8"))
        project = add_candidates(project, args.line, [candidate])
    elif command == "constraints-set":
        constraints = Constraints.model_validate_json(Path(args.input).read_text(encoding="utf-8"))
        project = update_constraints(project, args.line, constraints)
    elif command == "feedback":
        line = next((l for l in project.all_lines() if args.candidate in {c.id for c in l.candidates}), None)
        if line is None:
            raise ValueError("unknown candidate")
        candidate = get_candidate(line, args.candidate)
        feedback = Feedback(candidate_id=candidate.id, context_hash=context_hash(line, candidate),
                            status=args.status, note=args.note, tags=args.tag, singer=args.singer)
        project = record_singing_feedback(project, feedback, expected)
    elif command == "reopen":
        project = reopen(project, args.line, args.candidate, args.reason)
    elif command == "finalize":
        project = finalize(project, args.line, args.candidate)
    elif command == "import":
        text = Path(args.input).read_text(encoding="utf-8-sig")
        if args.format == "csv":
            project = import_csv(project, text, args.table)
        else:
            incoming = parse_markdown(text) if args.format == "markdown" else Project.model_validate_json(text)
            project = merge_snapshot(project, incoming)
    elif command == "substitute":
        raw = json.loads(Path(args.request).read_text(encoding="utf-8"))
        request = SubstitutionRequest.model_validate(raw.get("request", raw))
        response = SubstitutionResponse.model_validate_json(Path(args.response).read_text(encoding="utf-8"))
        project = ingest_response(project, request, response)
    else:
        raise ValueError("unknown command")
    saved = save_project(args.project, project, expected)
    emit({"project_id": saved.id, "revision": saved.revision})


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        run(args)
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0
