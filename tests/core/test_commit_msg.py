"""The commit-msg hook accepts a known type and scope and refuses the rest."""

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "commit_msg", Path(__file__).parents[2] / "scripts/commit_msg.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
commit_msg = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(commit_msg)


@pytest.mark.parametrize(
    "header",
    [
        "feat(tasks): add due dates",
        "fix: keep the session",
        "chore(deps)!: bump python",
        "Merge branch 'x'",
    ],
)
def test_accepts_a_known_type_and_scope(header: str) -> None:
    assert commit_msg.problems(header) == []


@pytest.mark.parametrize(
    ("header", "problem"),
    [
        ("update stuff", "Conventional Commit"),
        ("feature(tasks): add", "type must be"),
        ("feat(billing): add", "scope must be"),
        ("feat(tasks): " + "x" * 100, "at most"),
    ],
)
def test_refuses_the_rest(header: str, problem: str) -> None:
    assert any(problem in found for found in commit_msg.problems(header))
