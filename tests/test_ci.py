"""The CI workflow (Level 2 upgrade 8) stays in step with the project."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def test_workflow_runs_every_check():
    for command in ("ruff check .", "ruff format --check .", "pytest --cov=app", "python scripts/real_check.py"):
        assert command in WORKFLOW, command
    assert re.search(r"--cov-fail-under=(\d+)", WORKFLOW).group(1) == "95"
    assert 'python-version: "3.12"' in WORKFLOW


def test_workflow_files_exist():
    for path in re.findall(r"(requirements[\w-]*\.txt|scripts/\w+\.py)", WORKFLOW):
        assert (ROOT / path).is_file(), path


def test_workflow_needs_no_secrets():
    assert "secrets." not in WORKFLOW
    assert "permissions:\n  contents: read" in WORKFLOW
