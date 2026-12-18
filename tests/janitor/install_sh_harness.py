"""Run the fork's ``scripts/install.sh`` stages offline against a temp HOME.

``engine_checkout`` stands in for the checkout the ``repository`` stage would clone
(links to this repository plus a ``venv/bin/python`` that runs this test interpreter),
and ``bootstrap_tools`` puts a uv where the installer's store looks, whose bootstrap
Python logs every call and stands in for ``-m pm.cli``. Nothing is downloaded and
nothing outside ``root`` is written.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALL_SH = REPO_ROOT / "scripts" / "install.sh"

_UV_TARGETS = ("linux-x64", "linux-arm64", "linux-x64-musl", "linux-arm64-musl")
# Not linked into the stand-in checkout: git state, environments, build output.
_NOT_LINKED = {".git", "venv", ".venv", "node_modules", ".hermes", "install-stamp.json", "__pycache__"}


def _uv_pin_version() -> str:
    match = re.search(r'^UV_PIN_VERSION="([^"]+)"', INSTALL_SH.read_text(encoding="utf-8"), re.MULTILINE)
    assert match, "install.sh no longer declares UV_PIN_VERSION"
    return match.group(1)


def engine_checkout(root: Path) -> Path:
    """A checkout the config stage can run the real seed from: every top-level entry of this
    repository linked in, and a ``venv/bin/python`` (what PM's ``project_python`` resolves
    when no generation is recorded) that runs this test interpreter."""
    install = root / "install"
    install.mkdir()
    for entry in REPO_ROOT.iterdir():
        if entry.name not in _NOT_LINKED:
            (install / entry.name).symlink_to(entry)
    write_fakes(install / "venv" / "bin", {"python": f'#!/bin/sh\nexec "{sys.executable}" "$@"\n'})
    return install


def bootstrap_tools(root: Path, home: Path) -> Path:
    """A uv in every store slot install.sh may look in, whose ``python find`` answers with a
    bootstrap Python that logs its argv to ``calls.log`` and stands in for ``-m pm.cli``."""
    calls = root / "calls.log"
    python = root / "fakebin" / "python3"
    write_fakes(python.parent, {
        "python3": (
            "#!/bin/sh\n"
            f'echo "$*" >> "{calls}"\n'
            'if [ "$1 $2" = "-m pm.cli" ]; then exit 0; fi\n'
            f'exec "{sys.executable}" "$@"\n'
        ),
    })
    uv = f'#!/bin/sh\ncase "$1" in --version) echo "uv {_uv_pin_version()}" ;; python) echo "{python}" ;; esac\n'
    for target in _UV_TARGETS:
        write_fakes(home / "tools" / f"uv-{_uv_pin_version()}-{target}", {"uv": uv})
    return calls


def run_install_sh(root: Path, *args: str, env: Optional[dict] = None) -> subprocess.CompletedProcess:
    """HOME is ``root``; no inherited ``HERMES_*``/``GIT_*``, a bare PATH (no developer
    tool is found and run) and the C locale (git speaks English)."""
    base = {k: v for k, v in os.environ.items() if not k.startswith(("HERMES_", "GIT_"))}
    base.update({"HOME": str(root), "SHELL": "/bin/bash", "PATH": "/usr/bin:/bin", "LC_ALL": "C"})
    base.update(env or {})
    return subprocess.run(["bash", str(INSTALL_SH), *args], env=base, cwd=str(root),
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300, check=False)


def run_stage(root: Path, stage: str, install: Path, home: Path, *extra: str,
              env: Optional[dict] = None) -> subprocess.CompletedProcess:
    return run_install_sh(root, "--stage", stage, "--non-interactive", "--json", "--dir", str(install),
                          "--hermes-home", str(home), *extra, env=env)


def stage_frame(stdout: str) -> Optional[dict]:
    """The desktop's parser: the last stdout line that is a stage result frame."""
    for line in reversed([l for l in stdout.splitlines() if l.strip()]):
        try:
            parsed = json.loads(line)
        except ValueError:
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("ok"), bool) and isinstance(parsed.get("stage"), str):
            return parsed
    return None


def tree_snapshot(root: Path) -> dict:
    """Every entry under ``root``: file bytes, symlink target, or ``dir``."""
    snap = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            snap[rel] = ("link", os.readlink(path))
        elif path.is_dir():
            snap[rel] = ("dir", path.stat().st_mode)
        else:
            snap[rel] = ("file", path.stat().st_mode, path.read_bytes())
    return snap


def write_fakes(bin_dir: Path, fakes: dict) -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name, body in fakes.items():
        (bin_dir / name).write_text(body, encoding="utf-8")
        (bin_dir / name).chmod(0o755)
