"""Single JSON authority; lock + optimistic revision + atomic replacement."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import tempfile

from .models import Project


def load_project(path: str | Path) -> Project:
    return Project.model_validate_json(Path(path).read_text(encoding="utf-8"))


@contextmanager
def project_lock(path: Path):
    with path.with_suffix(path.suffix + ".lockfile").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def save_project(path: str | Path, project: Project, expected_revision: int | None) -> Project:
    path = Path(path)
    # Revalidate mutations: assignment itself is deliberately not the persistence boundary.
    checked = Project.model_validate(project.model_dump())
    path.parent.mkdir(parents=True, exist_ok=True)
    with project_lock(path):
        if path.exists():
            previous = load_project(path)
            if expected_revision is None or previous.revision != expected_revision:
                raise ValueError("revision conflict; reload project before saving")
            if checked.id != previous.id:
                raise ValueError("cannot replace a different project")
            if checked.revision != expected_revision:
                raise ValueError("project revision does not match expected revision")
            # Old versions and audit records are append-only, even for library callers.
            for key in ("feedback", "events"):
                old_items = getattr(previous, key)
                new_items = getattr(checked, key)
                if new_items[:len(old_items)] != old_items:
                    raise ValueError(f"{key} history is append-only")
            old_lines = {line.id: line for line in previous.all_lines()}
            new_lines = {line.id: line for line in checked.all_lines()}
            for line_id, old_line in old_lines.items():
                if line_id not in new_lines:
                    raise ValueError("existing lines cannot be removed")
                new_line = new_lines[line_id]
                if new_line.candidates[:len(old_line.candidates)] != old_line.candidates:
                    raise ValueError("existing candidates are immutable; add a child version")
                if new_line.constraint_history[:len(old_line.constraint_history)] != old_line.constraint_history:
                    raise ValueError("constraint history is append-only")
                if new_line.constraints != old_line.constraints:
                    if new_line.constraints.version <= old_line.constraints.version or old_line.constraints not in new_line.constraint_history:
                        raise ValueError("constraint updates must advance version and preserve old context")
                if len(new_line.candidates) > len(old_line.candidates):
                    from .workflow import locked
                    if old_line.final_candidate_id and locked(checked, old_line.final_candidate_id):
                        raise ValueError("approved line protected; reopen before adding alternatives")
                    for candidate in new_line.candidates[len(old_line.candidates):]:
                        if candidate.parent_id and locked(checked, candidate.parent_id):
                            raise ValueError("approved parent protected; reopen before revising")
            checked.revision = previous.revision + 1
        elif expected_revision is not None:
            raise ValueError("project disappeared; refusing update")
        else:
            checked.revision = 0
        fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(checked.model_dump_json(indent=2) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, path)
        finally:
            if os.path.exists(name):
                os.unlink(name)
    return checked
