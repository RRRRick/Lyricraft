"""Cross-language substitution using real LLM handoff, not a canned replacement list."""
from hashlib import sha256
import json
from typing import Literal, Protocol

from pydantic import Field

from ..fitting import analyze_candidate, detect_fit_issues, evaluate_substitutions
from ..models import Candidate, Model, Project, ReviewEvent, context_hash, get_candidate, get_line, uid
from ..phonetics import extract_phonetic_features
from ..workflow import add_candidates, clone, locked, record_singing_feedback

STRATEGIES = {
    "A": "same-language semantic substitution", "B": "English to Chinese",
    "C": "Chinese to English", "D": "within-line code switching",
    "E": "phoneme/vowel matching", "F": "prosodic restructuring",
}


class SubstitutionRequest(Model):
    id: str = Field(default_factory=uid)
    project_id: str
    expected_revision: int
    line_id: str
    parent_id: str
    context_hash: str
    snapshot_hash: str
    payload: dict
    template_version: str = "1"


class SubstitutionResponse(Model):
    request_id: str
    provider: str = Field(min_length=1)
    candidates: list[Candidate] = Field(min_length=3)
    editorial_comparison: str = Field(min_length=1)


class Provider(Protocol):
    def generate(self, request: SubstitutionRequest) -> SubstitutionResponse | None: ...


class FileHandoffProvider:
    """Caller writes the returned request and lets Codex/Skill create a response file."""
    def generate(self, request: SubstitutionRequest) -> None:
        return None


def snapshot_hash(project: Project) -> str:
    return sha256(json.dumps(project.model_dump(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def create_request(project: Project, line_id: str, parent_id: str, instruction: str = "") -> SubstitutionRequest:
    line = get_line(project, line_id)
    parent = get_candidate(line, parent_id)
    if line.final_candidate_id and locked(project, line.final_candidate_id):
        raise ValueError("final approved line protected; user must explicitly reopen it")
    if locked(project, parent_id):
        raise ValueError("approved line protected; user must explicitly reopen it")
    lines = next(section.lines for section in project.sections if line in section.lines)
    index = lines.index(line)
    neighbors = [{"id": item.id, "meaning": item.meaning,
                  "texts": [c.text for c in item.candidates]} for item in lines[max(0, index - 1):index + 2] if item.id != line.id]
    return SubstitutionRequest(project_id=project.id, expected_revision=project.revision,
                               line_id=line.id, parent_id=parent.id, context_hash=context_hash(line, parent),
                               snapshot_hash=snapshot_hash(project), payload={
                                   "original": line.original, "meaning": line.meaning,
                                   "parent": parent.model_dump(), "constraints": line.constraints.model_dump(),
                                   "report": analyze_candidate(project, line, parent).model_dump(),
                                   "neighbors_read_only": neighbors, "instruction": instruction,
                                   "strategies": STRATEGIES,
                                   "requirements": ["Create at least three candidates with different primary strategies.",
                                                    "Preserve core emotion; compare semantic and literary tradeoffs in prose.",
                                                    "Modify only this line. Neighbors are read-only.",
                                                    "Do not fabricate melody, pronunciations or singing approval.",
                                                    "family A/B/C describes language direction; strategies A-F describe replacement method."]})


def ingest_response(project: Project, request: SubstitutionRequest, response: SubstitutionResponse) -> Project:
    if request.project_id != project.id or request.expected_revision != project.revision or request.snapshot_hash != snapshot_hash(project):
        raise ValueError("stale or foreign generation request; regenerate against current project")
    parent = get_candidate(get_line(project, request.line_id), request.parent_id)
    if context_hash(get_line(project, request.line_id), parent) != request.context_hash:
        raise ValueError("generation context changed")
    if response.request_id != request.id:
        raise ValueError("response request ID mismatch")
    primary = [candidate.strategies[0] if candidate.strategies else None for candidate in response.candidates]
    if None in primary or len(set(primary)) < 3:
        raise ValueError("at least three distinct primary substitution strategies required")
    texts = [candidate.text.strip() for candidate in response.candidates]
    if len(set(texts)) != len(texts) or parent.text.strip() in texts:
        raise ValueError("substitutions must be distinct from one another and parent")
    additions = []
    for candidate in response.candidates:
        if candidate.parent_id != parent.id:
            raise ValueError("all replacements must refer to the requested parent")
        if not candidate.reason.strip():
            raise ValueError("substitution reason required")
        additions.append(candidate.model_copy(update={"origin": f"llm:{response.provider}; template:{request.template_version}"}))
    result = add_candidates(project, request.line_id, additions)
    result.events.append(ReviewEvent(kind="generation", line_id=request.line_id, candidate_id=parent.id,
                                    reason=f"{request.id}; {response.provider}; {response.editorial_comparison}"))
    return clone(result)


def generate_substitutions(project: Project, line_id: str, parent_id: str,
                           provider: Provider | None = None, instruction: str = "") -> dict:
    request = create_request(project, line_id, parent_id, instruction)
    response = (provider or FileHandoffProvider()).generate(request)
    if response is None:
        return {"status": "awaiting_generation", "request": request.model_dump()}
    result = ingest_response(project, request, response)
    line = get_line(result, line_id)
    return {"status": "generated", "project": result.model_dump(),
            "comparison": evaluate_substitutions(result, line, [get_candidate(line, c.id) for c in response.candidates])}


__all__ = ["detect_fit_issues", "extract_phonetic_features", "generate_substitutions",
           "evaluate_substitutions", "record_singing_feedback", "create_request", "ingest_response"]
