"""``scripts/install.sh`` never moves a checkout to a release of a later line (F10-35).

The app repairs an existing engine by running the installer of its own commit
(the boot-failure screen's «Reintentar»), which fetches the channel and moves the
checkout. Once ``stable`` carries the next line (``pm``, no venv), a 0.21.5
installer must refuse with nothing moved, unless the app pinned a commit of its
own line (``--commit``), which it then installs. Real git: a bare "origin" and a
clone one commit behind it; the repository stage runs end to end.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.janitor.install_sh_harness import run_stage, stage_frame
from tests.janitor.test_janitor_desktop_update import _git, checkout  # noqa: F401  (checkout is a fixture)

pytestmark = pytest.mark.linux_only

FORK_HTTPS = "https://github.com/reck74/Janitor-Agent.git"
FORK_SSH = "git@github.com:reck74/Janitor-Agent.git"


def _publish(tmp_path: Path, files: dict[str, str]) -> str:
    seed = tmp_path / "seed"
    for name, content in files.items():
        path = seed / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "release")
    _git(seed, "push", str(tmp_path / "origin.git"), "main")
    return _git(seed, "rev-parse", "HEAD")


LATER_LINE = {"pm/__init__.py": "", "janitor/desktop-compat.json": json.dumps({"contract": 2})}
LATER_LINE_EXPLICIT = {"janitor/desktop-compat.json": json.dumps({"contract": 2, "install_line": 2})}
SAME_LINE = {"janitor/desktop-compat.json": json.dumps({"contract": 1, "install_line": 1})}


def _repository_stage(tmp_path: Path, install: Path, *extra: str):
    # A fresh clone asks the fork's URLs: they resolve to the local origin.
    gitconfig = Path(tmp_path / "gitconfig")
    origin = (tmp_path / "origin.git").as_uri()
    gitconfig.write_text(
        f'[url "{origin}"]\n\tinsteadOf = {FORK_HTTPS}\n\tinsteadOf = {FORK_SSH}\n', encoding="utf-8"
    )
    return run_stage(tmp_path, "repository", install, tmp_path / ".janitor", "--branch", "main", *extra)


def _state(repo: Path) -> dict:
    return {
        "head": _git(repo, "rev-parse", "HEAD"),
        "status": _git(repo, "status", "--porcelain", "--untracked-files=all"),
        "stash": _git(repo, "stash", "list"),
    }


@pytest.mark.parametrize("release", [LATER_LINE, LATER_LINE_EXPLICIT], ids=["pm", "install_line"])
def test_a_repair_refuses_a_later_line_and_moves_nothing(checkout, tmp_path, release):
    _publish(tmp_path, release)
    before = _state(checkout)

    result = _repository_stage(tmp_path, checkout)

    frame = stage_frame(result.stdout)
    assert frame is not None and frame["ok"] is False, result.stdout + result.stderr
    assert "exige reinstalar" in json.dumps(frame, ensure_ascii=False)
    assert _state(checkout) == before
    assert not (checkout / "pm").exists()


def test_a_repair_on_the_same_line_updates_as_before(checkout, tmp_path):
    published = _publish(tmp_path, SAME_LINE)

    result = _repository_stage(tmp_path, checkout)

    assert stage_frame(result.stdout)["ok"] is True, result.stdout + result.stderr
    assert _git(checkout, "rev-parse", "HEAD") == published


def test_a_repair_pinned_to_its_own_line_installs_the_pin_not_the_later_tip(checkout, tmp_path):
    pinned = _publish(tmp_path, SAME_LINE)
    _publish(tmp_path, LATER_LINE)

    result = _repository_stage(tmp_path, checkout, "--commit", pinned)

    assert stage_frame(result.stdout)["ok"] is True, result.stdout + result.stderr
    assert _git(checkout, "rev-parse", "HEAD") == pinned
    assert not (checkout / "pm").exists()


def test_a_fresh_install_of_a_later_line_is_refused_and_leaves_nothing(checkout, tmp_path):
    _publish(tmp_path, LATER_LINE)
    install = tmp_path / "fresh"

    result = _repository_stage(tmp_path, install)

    frame = stage_frame(result.stdout)
    assert frame is not None and frame["ok"] is False, result.stdout + result.stderr
    assert "exige reinstalar" in json.dumps(frame, ensure_ascii=False)
    assert not install.exists()
