"""Module boundaries: a module talks to another module only through its service.

Importing another module's `repository` (or its DB session usage through it) is forbidden;
use `<other>.service` instead.
"""

import ast
import re
import tokenize
import tomllib
from collections.abc import Iterator
from pathlib import Path

MODULES_DIR = Path(__file__).resolve().parents[2] / "src/app/modules"


def test_modules_do_not_import_other_modules_repositories() -> None:
    violations = []
    for path in MODULES_DIR.rglob("*.py"):
        own = path.relative_to(MODULES_DIR).parts[0]
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                parts = node.module.split(".")
                if parts[:2] == ["app", "modules"] and len(parts) > 3:
                    other, layer = parts[2], parts[3]
                    if other != own and layer == "repository":
                        violations.append(f"{path.relative_to(MODULES_DIR)}: {node.module}")
    assert not violations, "Use the other module's service instead:\n" + "\n".join(violations)


def test_only_services_commit() -> None:
    """Repositories flush and routers delegate; the service owns the transaction boundary."""
    violations = [
        f"{path.relative_to(MODULES_DIR)}:{node.lineno}"
        for name in ("repository.py", "router.py")
        for path in MODULES_DIR.glob(f"*/{name}")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.Attribute) and node.attr == "commit"
    ]
    assert not violations, "Commit in the service, after the repository flushes:\n" + "\n".join(
        violations
    )


def test_every_module_is_covered_by_the_layer_contract() -> None:
    pyproject = tomllib.loads((MODULES_DIR.parents[2] / "pyproject.toml").read_text())
    contract = next(
        c for c in pyproject["tool"]["importlinter"]["contracts"] if c["type"] == "layers"
    )
    modules = {
        f"app.modules.{p.name}" for p in MODULES_DIR.iterdir() if (p / "__init__.py").exists()
    }
    missing = modules - set(contract["containers"])
    assert not missing, f"Add to the import-linter layers contract in pyproject.toml: {missing}"


SUPPRESSION_REASON = {
    "noqa": re.compile(r"(?:^|\s)# noqa: [A-Z0-9, ]+ -- \S"),
    "type: ignore": re.compile(r"^# type: ignore\[[\w, -]+\]  # \S"),
    "pyright: ignore": re.compile(r"# pyright: ignore\[\w+(?:, \w+)*\] -- \S"),
}


def _comments(path: Path) -> Iterator[tuple[int, str]]:
    with path.open("rb") as source:
        for token in tokenize.tokenize(source.readline):
            if token.type == tokenize.COMMENT:
                yield token.start[0], token.string


def test_every_suppression_says_why() -> None:
    """A silenced linter or type error carries its reason on the same line."""
    root = MODULES_DIR.parents[2]
    violations = [
        f"{path.relative_to(root)}:{line}"
        for folder in ("src", "tests", "migrations", "scripts")
        for path in (root / folder).rglob("*.py")
        for line, comment in _comments(path)
        for marker, pattern in SUPPRESSION_REASON.items()
        if marker in comment and not pattern.search(comment)
    ]
    assert not violations, (
        "Write `# noqa: <code> -- <why>`, `# type: ignore[<code>]  # <why>` or\n"
        "`# pyright: ignore[<rule>] -- <why>`:\n" + "\n".join(violations)
    )


# The same limits the TypeScript bases hold (max-lines, max-lines-per-function).
MAX_FILE_LINES = 300
MAX_FUNCTION_LINES = 60


def _source_files() -> Iterator[Path]:
    yield from (MODULES_DIR.parents[1] / "app").rglob("*.py")


def test_files_stay_short() -> None:
    """A file past the limit holds more than one job: split it by what it does."""
    long_files = [
        f"{path.name}: {count}"
        for path in _source_files()
        if (count := sum(1 for line in path.read_text().splitlines() if line.strip()))
        > MAX_FILE_LINES
    ]
    assert not long_files, long_files


def test_functions_stay_short() -> None:
    """A function past the limit does several steps: name each step as its own function."""
    long_functions = [
        f"{path.name}:{node.lineno} {node.name}"
        for path in _source_files()
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and (node.end_lineno or node.lineno) - node.lineno + 1 > MAX_FUNCTION_LINES
    ]
    assert not long_functions, long_functions
