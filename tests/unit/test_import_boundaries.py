"""Risky modules are imported only where the threat model expects them (ARCHITECTURE.md)."""

import ast
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2] / "app"

# Top-level module -> the only paths under app/ that may import it.
ALLOWED_IMPORTERS: dict[str, tuple[str, ...]] = {
    # Container limits and network phases are enforced in one place (PLAN.md §7).
    "docker": ("sandbox/",),
    # Only host-side git runs processes; it holds the GitHub token, so keep the surface small.
    "subprocess": ("github/git_ops.py",),
}


def imported_top_level_modules(source: str) -> set[str]:
    """Return the top-level names of every absolute import in ``source``."""
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    return modules


def find_violations(app_dir: Path) -> list[str]:
    """List every file under ``app_dir`` that imports a risky module from a disallowed path."""
    violations: list[str] = []
    for path in sorted(app_dir.rglob("*.py")):
        relative_path = path.relative_to(app_dir).as_posix()
        risky_modules = imported_top_level_modules(path.read_text()) & ALLOWED_IMPORTERS.keys()
        violations.extend(
            f"app/{relative_path} imports {module}"
            for module in sorted(risky_modules)
            if not relative_path.startswith(ALLOWED_IMPORTERS[module])
        )
    return violations


def write_module(app_dir: Path, relative_path: str, source: str) -> None:
    path = app_dir / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source)


def test_app_imports_risky_modules_only_from_allowed_paths() -> None:
    assert find_violations(APP_DIR) == []


@pytest.mark.parametrize(
    ("relative_path", "source"),
    [
        ("orchestrator/nodes.py", "import docker\n"),
        ("orchestrator/nodes.py", "from docker.models.containers import Container\n"),
        ("worker.py", "def run() -> None:\n    import docker\n"),
        ("sandbox/runner.py", "import subprocess\n"),
        ("github/webhooks.py", "from subprocess import run\n"),
    ],
)
def test_risky_import_outside_allowed_path_is_a_violation(
    tmp_path: Path, relative_path: str, source: str
) -> None:
    write_module(tmp_path, relative_path, source)

    assert len(find_violations(tmp_path)) == 1


@pytest.mark.parametrize(
    ("relative_path", "source"),
    [
        ("sandbox/runner.py", "import docker\n"),
        ("sandbox/network.py", "from docker.errors import NotFound\n"),
        ("github/git_ops.py", "import subprocess\n"),
        ("orchestrator/nodes.py", "from . import docker_labels\n"),
    ],
)
def test_import_in_allowed_path_is_not_a_violation(
    tmp_path: Path, relative_path: str, source: str
) -> None:
    write_module(tmp_path, relative_path, source)

    assert find_violations(tmp_path) == []
