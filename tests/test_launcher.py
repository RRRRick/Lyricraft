"""Exercise the repository launcher without touching the developer's .env."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.fixture
def launch(tmp_path):
    root = tmp_path / "work tree"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    launcher = scripts / "python"
    shutil.copy2(Path(__file__).parents[1] / "scripts/python", launcher)

    def run(config=None, override=None):
        env = os.environ.copy()
        env.pop("LYRICRAFT_PYTHON", None)
        if config is not None:
            (root / ".env").write_text(config)
        if override:
            env["LYRICRAFT_PYTHON"] = override
        return subprocess.run(
            [launcher, "-c", "import sys; print(sys.executable)"],
            cwd=tmp_path, env=env, capture_output=True, text=True,
        )

    return root, run


def test_default_interpreter(launch):
    root, run = launch
    python = root / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    assert run().stdout.strip() == str(python)


def test_literal_config_relative_to_root(launch):
    root, run = launch
    python = root / "python with spaces"
    python.symlink_to(sys.executable)
    result = run('exit 17\nLYRICRAFT_PYTHON="python with spaces"\r\n')
    assert result.stdout.strip() == str(python)


def test_override_and_invalid_config(launch):
    _, run = launch
    bad = run("LYRICRAFT_PYTHON=missing")
    assert bad.returncode != 0 and "LYRICRAFT_PYTHON" in bad.stderr
    assert run(override=sys.executable).stdout.strip() == sys.executable
