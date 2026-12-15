"""Full JSON/Markdown project snapshots and narrow, append-only CSV exchange."""
import csv
from io import StringIO
import json
import re

from .fitting import evaluate_substitutions
from .models import Candidate, Feedback, LyricLine, Project, ReviewEvent, Section, get_line
from .workflow import add_candidates, clone, record_singing_feedback


def cell(value) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace("|", "&#124;").replace("\n", "<br>")


def markdown_report(project: Project) -> str:
    output = [f"# {project.title}", "", "音节/槽位相符不代表旋律适配；最终可唱性由人工跟唱确认。", ""]
    for section in project.sections:
        output += [f"## {section.name}", "", section.mood, ""]
        for line in section.lines:
            comparison = evaluate_substitutions(project, line)
            output += [f"### {line.id}", "", f"原文：{cell(line.original)}", "",
                       f"情绪/语义：{cell(line.meaning)}", "",
                       f"时间：{line.start if line.start is not None else '未知'}–{line.end if line.end is not None else '未知'} 秒；目标槽位：{comparison['reports'][0]['target_slots'] if comparison['reports'] else line.constraints.target_slot_count}", "",
                       "| 方向 | 候选 ID / 歌词 | 音节可能值 | 槽位差异 | 人工状态 |",
                       "|---|---|---|---|---|"]
            for report in comparison["reports"]:
                output.append(f"| {report['family']} | {report['candidate_id']} / {cell(report['text'])} | {report['analysis']['count_options']} | {report['count_deltas']} | {report['review_status']} |")
            output.append("")
            for report in comparison["reports"]:
                candidate = next(c for c in line.candidates if c.id == report["candidate_id"])
                output += [f"候选 {report['candidate_id']} 的证据与检查：", ""]
                output += [f"来源：{cell(candidate.origin)}；父版本：{candidate.parent_id or '无'}；替换策略：{','.join(candidate.strategies) or '初稿'}；修改原因：{cell(candidate.reason)}", ""]
                for finding in report["findings"]:
                    output.append(f"- [{finding['category']} / {finding['evidence_source']}] {cell(finding['message'])}")
                for token in report["analysis"]["tokens"]:
                    readings = [" ".join(s["pinyin"] or s["nucleus"] for s in v["syllables"]) + f" ({v['source']}: {v['detail']})" for v in token["variants"]]
                    output.append(f"- 读音 {cell(token['text'])} @{token['start']}:{token['end']}：{cell('; '.join(readings) or '未知')}")
                output.append("")
            for feedback in project.feedback:
                if feedback.candidate_id in {c.id for c in line.candidates}:
                    output += [f"跟唱记录 {feedback.candidate_id}：{feedback.status}；{cell(feedback.note)}；上下文 {feedback.context_hash[:12]}", ""]
            for event in project.events:
                if event.line_id == line.id and event.kind == "generation":
                    output += [f"LLM 创作比较（待人工评审）：{cell(event.reason)}", ""]
            final = next((c.text for c in line.candidates if c.id == line.final_candidate_id), "待人工确认")
            output += [f"最终版本：{cell(final)}", "", comparison["editorial_review"], ""]
    return '\n'.join(output)


def export_markdown(project: Project) -> str:
    # Human-facing report plus an exact, editable schema-backed snapshot. This is the supported template.
    snapshot = project.model_dump_json(indent=2)
    # Choose a fence longer than any backtick run in user lyrics to preserve arbitrary text.
    length = max([3] + [len(m.group()) + 1 for m in re.finditer(r"`+", snapshot)])
    fence = '`' * length
    return markdown_report(project) + f"\n<!-- lyricraft-project-v1 -->\n{fence}json\n{snapshot}\n{fence}\n"


def parse_markdown(text: str) -> Project:
    match = re.search(r"<!-- [a-z][a-z0-9-]*-project-v1 -->\n(`{3,})json\n(.*?)\n\1(?:\n|$)", text, re.S)
    if not match:
        raise ValueError("not a Lyricraft Markdown template; expected marked JSON project block")
    return Project.model_validate_json(match.group(2))


def merge_snapshot(current: Project, incoming: Project) -> Project:
    if incoming.id != current.id or incoming.revision != current.revision:
        raise ValueError("foreign/stale snapshot; import it as a new project instead")
    # Existing lines and candidates are immutable through exchange. Dedicated commands handle state.
    old = current.model_dump()
    new = incoming.model_dump()
    for key in ("schema_version", "id", "title", "revision", "feedback", "events", "sources", "audio_assets"):
        if old[key] != new[key]:
            raise ValueError(f"snapshot cannot change {key}; use workflow commands")
    if len(current.sections) != len(incoming.sections):
        raise ValueError("snapshot append supports candidates only; use lines CSV to add lines")
    result = clone(current)
    for section, added_section in zip(current.sections, incoming.sections, strict=True):
        if section.model_dump(exclude={"lines"}) != added_section.model_dump(exclude={"lines"}) or len(section.lines) != len(added_section.lines):
            raise ValueError("existing section cannot be changed via snapshot")
        for line, added_line in zip(section.lines, added_section.lines, strict=True):
            if line.model_dump(exclude={"candidates"}) != added_line.model_dump(exclude={"candidates"}):
                raise ValueError("existing line cannot be changed via snapshot")
            old_candidates = {c.id: c.model_dump() for c in line.candidates}
            by_id = {c.id: c for c in added_line.candidates}
            if any(cid not in by_id or by_id[cid].model_dump() != data for cid, data in old_candidates.items()):
                raise ValueError("existing candidate is immutable; add a child version")
            result = add_candidates(result, line.id, [c for c in added_line.candidates if c.id not in old_candidates])
    return result


HEADERS = {
    "lines": ["section_id", "section_name", "line_id", "original", "meaning", "start", "end", "constraints_json"],
    "candidates": ["line_id", "candidate_id", "family", "text", "parent_id", "strategies_json", "reason", "origin", "pronunciation_overrides_json", "alignment_json"],
    "feedback": ["feedback_id", "candidate_id", "context_hash", "status", "note", "tags_json", "singer"],
}


def export_csv(project: Project, table: str) -> str:
    if table not in HEADERS:
        raise ValueError("unknown CSV table")
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=HEADERS[table])
    writer.writeheader()
    if table == "lines":
        for section in project.sections:
            for line in section.lines:
                writer.writerow(dict(section_id=section.id, section_name=section.name, line_id=line.id,
                                     original=line.original, meaning=line.meaning, start=line.start, end=line.end,
                                     constraints_json=line.constraints.model_dump_json()))
    elif table == "candidates":
        for line in project.all_lines():
            for c in line.candidates:
                writer.writerow(dict(line_id=line.id, candidate_id=c.id, family=c.family, text=c.text,
                                     parent_id=c.parent_id, strategies_json=json.dumps(c.strategies), reason=c.reason,
                                     origin=c.origin, pronunciation_overrides_json=json.dumps({k: v.model_dump() for k, v in c.pronunciation_overrides.items()}, ensure_ascii=False),
                                     alignment_json=c.alignment.model_dump_json()))
    else:
        for f in project.feedback:
            writer.writerow(dict(feedback_id=f.id, candidate_id=f.candidate_id, context_hash=f.context_hash,
                                 status=f.status, note=f.note, tags_json=json.dumps(f.tags, ensure_ascii=False), singer=f.singer))
    return output.getvalue()


def import_csv(current: Project, text: str, table: str) -> Project:
    reader = csv.DictReader(StringIO(text))
    if table not in HEADERS or reader.fieldnames != HEADERS[table]:
        raise ValueError("CSV headers must match the selected table exactly")
    result = clone(current)
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("malformed CSV row")
        if table == "lines":
            if any(line.id == row["line_id"] for line in result.all_lines()):
                raise ValueError("line ID already exists; CSV never overwrites lines")
            section = next((s for s in result.sections if s.id == row["section_id"]), None)
            if section is None:
                section = Section(id=row["section_id"], name=row["section_name"])
                result.sections.append(section)
            elif section.name != row["section_name"]:
                raise ValueError("section name conflict")
            line = LyricLine(id=row["line_id"], original=row["original"], meaning=row["meaning"],
                             start=float(row["start"]) if row["start"] else None,
                             end=float(row["end"]) if row["end"] else None,
                             constraints=json.loads(row["constraints_json"] or "{}"))
            section.lines.append(line)
            result.events.append(ReviewEvent(kind="import", line_id=line.id, reason="lines CSV append"))
        elif table == "candidates":
            candidate = Candidate(id=row["candidate_id"], family=row["family"], text=row["text"],
                                  parent_id=row["parent_id"] or None, strategies=json.loads(row["strategies_json"] or "[]"),
                                  reason=row["reason"], origin=row["origin"],
                                  pronunciation_overrides=json.loads(row["pronunciation_overrides_json"] or "{}"),
                                  alignment=json.loads(row["alignment_json"] or "{}"))
            result = add_candidates(result, row["line_id"], [candidate])
        else:
            feedback = Feedback(id=row["feedback_id"], candidate_id=row["candidate_id"], context_hash=row["context_hash"],
                                status=row["status"], note=row["note"], tags=json.loads(row["tags_json"] or "[]"), singer=row["singer"] or None)
            result = record_singing_feedback(result, feedback, result.revision)
    return clone(result)
