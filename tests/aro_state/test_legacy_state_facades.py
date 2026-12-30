"""Pre-OLYQA ``hermes_*`` root module names keep resolving for add-ons, outside pytest.

First-party code imports ``aro_*``. The old names are served by the finder in
``aro_constants``; ``tests/conftest.py`` installs one of its own, so these checks run
in a fresh interpreter where a name nobody serves fails.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_STATE_IMPORT = re.compile(r"^[ \t]*(?:from|import)[ \t]+((?:hermes|aro)_state\w*)", re.MULTILINE)
_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "website", "apps", "web", "ui-tui", "prototype"}


def _root_modules() -> set[str]:
    return {p.stem for p in ROOT.glob("*.py")}


def _python_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for name in filenames:
            if name.endswith(".py"):
                yield Path(dirpath, name)


def test_state_module_imports_resolve_to_files():
    roots = _root_modules()
    broken: list[str] = []
    for path in _python_files():
        try:
            source = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for match in _STATE_IMPORT.finditer(source):
            if match.group(1) not in roots:
                line = source.count("\n", 0, match.start()) + 1
                broken.append(f"{path.relative_to(ROOT)}:{line} imports {match.group(1)}")
    assert not broken, "imports of state modules that do not exist:\n" + "\n".join(broken)


def test_old_names_alias_the_canonical_modules_in_a_fresh_interpreter():
    # hermes_bootstrap is the first import of every installed launcher and of the desktop's probe.
    code = (
        "import importlib, pathlib, sys\n"
        "import hermes_bootstrap\n"
        "bad = []\n"
        "for p in sorted(pathlib.Path(sys.argv[1]).glob('aro_*.py')):\n"
        "    if p.stem == 'aro_migration': continue\n"  # new in OLYQA: never had an old name
        "    legacy = importlib.import_module('hermes_' + p.stem[len('aro_'):])\n"
        "    if legacy is not importlib.import_module(p.stem): bad.append(p.stem)\n"
        "sys.exit('not aliased: ' + ', '.join(bad) if bad else 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, str(ROOT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
