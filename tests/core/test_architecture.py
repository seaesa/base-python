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


# Which modules each module may import. A new edge is a design decision, so it is written here and
# reviewed. Edges point one way only: a module that needs to talk back takes a callback or a job.
MODULE_DEPS: dict[str, set[str]] = {
    "auth": {"users"},
    "files": {"users"},
    "health": set(),
    "tasks": {"users"},
    "users": set(),
}
# The request guard every router uses, like a framework dependency.
SHARED_SURFACE = {"app.modules.auth.dependencies"}


def _module_dirs() -> set[str]:
    return {p.name for p in MODULES_DIR.iterdir() if (p / "__init__.py").exists()}


def _imports(path: Path) -> Iterator[str]:
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def test_every_module_declares_its_dependencies() -> None:
    assert set(MODULE_DEPS) == _module_dirs(), "List each module in MODULE_DEPS"


def test_modules_only_use_the_modules_they_declare() -> None:
    violations = []
    for path in MODULES_DIR.glob(
        "*/**/*.py"
    ):  # the registry (`modules/__init__.py`) composes them all
        own = path.relative_to(MODULES_DIR).parts[0]
        for module in _imports(path):
            parts = module.split(".")
            if parts[:2] != ["app", "modules"] or len(parts) < 3 or parts[2] == own:
                continue
            if parts[2] not in MODULE_DEPS.get(own, set()) and module not in SHARED_SURFACE:
                violations.append(f"{path.relative_to(MODULES_DIR)}: {module}")
    assert not violations, "Declare the edge in MODULE_DEPS or go through an allowed module:\n" + (
        "\n".join(violations)
    )


def _owned_models() -> dict[str, str]:
    """Model class name -> the module whose models.py defines it."""
    return {
        node.name: path.parent.name
        for path in MODULES_DIR.glob("*/models.py")
        for node in ast.parse(path.read_text()).body
        if isinstance(node, ast.ClassDef) and _is_table(node)
    }


def _is_table(node: ast.ClassDef) -> bool:
    """An ORM table (it sets `__tablename__`), not an enum or value type kept in models.py."""
    return any(
        isinstance(stmt, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in stmt.targets)
        for stmt in node.body
    )


def _names(node: ast.AST) -> Iterator[str]:
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            yield child.id


def test_only_the_owning_module_queries_or_creates_its_rows() -> None:
    """Another module may hold a `User` it was given, but reads and writes go through users' service."""
    owners = _owned_models()
    violations = []
    for path in MODULES_DIR.rglob("*.py"):
        own = path.relative_to(MODULES_DIR).parts[0]
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            callee = node.func.id if isinstance(node.func, ast.Name) else None
            used = {callee} | {name for arg in node.args for name in _names(arg)}
            foreign = {name for name in used if name in owners and owners[name] != own}
            if foreign:
                violations.append(
                    f"{path.relative_to(MODULES_DIR)}:{node.lineno} {sorted(foreign)}"
                )
    assert not violations, "Call the owning module's service instead:\n" + "\n".join(violations)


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
