"""Refuse a commit header that is not `type(scope): summary` with a known type and scope."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TYPES = ("feat", "fix", "refactor", "perf", "test", "docs", "build", "ci", "chore", "revert")
REPO_SCOPES = {"repo", "deps", "ci", "docs", "tooling", "db", "docker", "release"}
MAX_HEADER = 100
HEADER = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[a-z0-9-]+)\))?!?: (?P<summary>\S.*)$")


def scopes() -> set[str]:
    """Repo areas plus every package under src/app and src/app/modules: a new module is a scope at once."""
    found = set(REPO_SCOPES)
    for folder in (ROOT / "src/app", ROOT / "src/app/modules"):
        found |= {p.name for p in folder.iterdir() if p.is_dir() and not p.name.startswith("_")}
    return found


def problems(header: str) -> list[str]:
    """What is wrong with a header; empty when it may be committed."""
    if header.startswith(("Merge ", "Revert ")):
        return []
    match = HEADER.match(header)
    if match is None:
        return ["use a Conventional Commit header: type(scope): summary"]
    found: list[str] = []
    if match["type"] not in TYPES:
        found.append(f"type must be one of {', '.join(TYPES)}")
    if match["scope"] is not None and match["scope"] not in scopes():
        found.append(f"scope must be one of {', '.join(sorted(scopes()))}")
    if len(header) > MAX_HEADER:
        found.append(f"header is {len(header)} characters, {MAX_HEADER} at most")
    return found


def main() -> int:
    header = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()[0]
    found = problems(header)
    for problem in found:
        print(f"commit header: {problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
