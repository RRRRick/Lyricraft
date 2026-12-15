"""Local workflow operations; each returns a revalidated copy, never mutates its input."""
from .models import (Candidate, Constraints, Feedback, Project, ReviewEvent, context_hash,
                     get_candidate, get_line, review_status)


def clone(project: Project) -> Project:
    return Project.model_validate(project.model_dump())


def locked(project: Project, candidate_id: str) -> bool:
    """Historical approval stays protected even when musical context changes."""
    status = False
    feedback = {f.id: f for f in project.feedback}
    for event in project.events:
        if event.candidate_id == candidate_id:
            if event.kind == "reopen":
                status = False
            elif event.kind == "feedback" and event.reason in feedback:
                status = feedback[event.reason].status == "approved"
    return status


def add_candidates(project: Project, line_id: str, candidates: list[Candidate]) -> Project:
    result = clone(project)
    line = get_line(result, line_id)
    existing = {c.id for l in result.all_lines() for c in l.candidates}
    for candidate in candidates:
        if line.final_candidate_id and locked(result, line.final_candidate_id):
            raise ValueError("final approved line is protected; explicitly reopen before adding alternatives")
        if candidate.id in existing:
            raise ValueError("candidate ID already exists; versions are immutable")
        if candidate.parent_id:
            get_candidate(line, candidate.parent_id)
            if locked(result, candidate.parent_id):
                raise ValueError("approved parent is protected; explicitly reopen before revising")
        line.candidates.append(candidate)
        existing.add(candidate.id)
        result.events.append(ReviewEvent(kind="add_candidate", line_id=line_id,
                                        candidate_id=candidate.id, reason=candidate.reason))
    return clone(result)


def record_singing_feedback(project: Project, feedback: Feedback, expected_revision: int) -> Project:
    if project.revision != expected_revision:
        raise ValueError("stale feedback revision")
    result = clone(project)
    line = next((l for l in result.all_lines() if feedback.candidate_id in {c.id for c in l.candidates}), None)
    if line is None:
        raise ValueError("unknown candidate")
    candidate = get_candidate(line, feedback.candidate_id)
    if feedback.context_hash != context_hash(line, candidate):
        raise ValueError("feedback belongs to stale musical/lyric context")
    if locked(result, candidate.id) and feedback.status != "approved":
        raise ValueError("approved candidate protected; reopen before changing status")
    result.feedback.append(feedback)
    result.events.append(ReviewEvent(kind="feedback", line_id=line.id, candidate_id=candidate.id,
                                    reason=feedback.id, context_hash=feedback.context_hash))
    return clone(result)


def reopen(project: Project, line_id: str, candidate_id: str, reason: str) -> Project:
    if not reason.strip():
        raise ValueError("reopen requires a reason and explicit user instruction")
    result = clone(project)
    line = get_line(result, line_id)
    candidate = get_candidate(line, candidate_id)
    if line.final_candidate_id == candidate_id:
        line.final_candidate_id = None
    result.events.append(ReviewEvent(kind="reopen", line_id=line_id, candidate_id=candidate_id,
                                    reason=reason, context_hash=context_hash(line, candidate)))
    return clone(result)


def finalize(project: Project, line_id: str, candidate_id: str) -> Project:
    result = clone(project)
    line = get_line(result, line_id)
    candidate = get_candidate(line, candidate_id)
    if review_status(result, line, candidate) != "approved":
        raise ValueError("human singing approval required before finalization")
    line.final_candidate_id = candidate_id
    result.events.append(ReviewEvent(kind="finalize", line_id=line_id, candidate_id=candidate_id,
                                    reason="human selected final candidate", context_hash=context_hash(line, candidate)))
    return clone(result)


def update_constraints(project: Project, line_id: str, constraints: Constraints) -> Project:
    result = clone(project)
    line = get_line(result, line_id)
    if constraints.version <= line.constraints.version:
        raise ValueError("constraint version must increase")
    # Keep the complete old musical context so historical mappings remain interpretable.
    line.constraint_history.append(line.constraints.model_copy(deep=True))
    line.constraints = constraints
    line.final_candidate_id = None
    result.events.append(ReviewEvent(kind="constraints", line_id=line_id,
                                    reason=f"constraints changed to v{constraints.version}; previous approvals require review"))
    return clone(result)
