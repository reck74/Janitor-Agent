"""The project's own package metadata, which the test environment lacks and installs have.

pm installs the checkout itself (editable) into the runtime environment of every install, so
``importlib.metadata`` there sees what ``pyproject.toml`` declares: the ``janitor`` console
script and the ``hermes_agent.plugins`` entry point through which upstream's plugin discovery
finds the Janitor plugin. The side environment the suite runs in (setup-pm's
``test-environment``, ``pm.operations.ensure_project_environment``) is built with
``--no-install-project``: without this, every test that goes through plugin discovery sees no
Janitor plugin. A developer checkout that still carries an old ``hermes_agent.egg-info`` at its
root (ignored by git) hid the difference; CI does not have one.

:func:`ensure_project_metadata` writes the same ``dist-info`` an install has (name, version and
entry points read from ``pyproject.toml``, nothing else) into a temporary directory, on
``sys.path`` and on ``PYTHONPATH`` for the processes a test starts. When the environment already
has the project's metadata it does nothing.
"""

from __future__ import annotations

import atexit
import importlib
import importlib.metadata
import os
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _entry_points_txt(project: dict) -> str:
    groups = {"console_scripts": project.get("scripts", {}), **project.get("entry-points", {})}
    sections = []
    for group, entries in groups.items():
        lines = [f"[{group}]", *(f"{name} = {value}" for name, value in entries.items())]
        sections.append("\n".join(lines))
    return "\n\n".join(sections) + "\n"


def ensure_project_metadata() -> Path | None:
    """The directory added to the import path, or None when the metadata was already there."""
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    try:
        importlib.metadata.distribution(project["name"])
    except importlib.metadata.PackageNotFoundError:
        pass
    else:
        return None
    target = Path(tempfile.mkdtemp(prefix="janitor-project-metadata-"))
    atexit.register(shutil.rmtree, target, True)
    dist_name = project["name"].replace("-", "_")
    info = target / f"{dist_name}-{project['version']}.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {project['name']}\nVersion: {project['version']}\n", encoding="utf-8")
    (info / "entry_points.txt").write_text(_entry_points_txt(project), encoding="utf-8")
    sys.path.append(str(target))
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [os.environ.get("PYTHONPATH"), str(target)]))
    importlib.invalidate_caches()
    return target
