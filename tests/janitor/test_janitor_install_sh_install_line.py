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


def test_a_repair_pinned_without_a_local_branch_installs_the_pin(checkout, tmp_path):
    """Review F10-35 (2nd pass, MEDIA 1): no local branch and a detached HEAD. A plain
    `git checkout <branch>` would create it from origin/<branch>, the later line."""
    pinned = _publish(tmp_path, SAME_LINE)
    _publish(tmp_path, LATER_LINE)
    _git(checkout, "checkout", "--detach", _git(checkout, "rev-parse", "HEAD"))
    _git(checkout, "branch", "-D", "main")

    result = _repository_stage(tmp_path, checkout, "--commit", pinned)

    assert stage_frame(result.stdout)["ok"] is True, result.stdout + result.stderr
    assert _git(checkout, "rev-parse", "HEAD") == pinned
    assert not (checkout / "pm").exists()
    assert _git(checkout, "rev-parse", "main") == pinned


def test_a_fresh_install_of_the_same_line_works_pinned_or_not(checkout, tmp_path):
    published = _publish(tmp_path, SAME_LINE)

    plain = _repository_stage(tmp_path, tmp_path / "fresh")
    pinned = _repository_stage(tmp_path, tmp_path / "fresh-pinned", "--commit", published)

    for result, install in ((plain, tmp_path / "fresh"), (pinned, tmp_path / "fresh-pinned")):
        assert stage_frame(result.stdout)["ok"] is True, result.stdout + result.stderr
        assert _git(install, "rev-parse", "HEAD") == published


def test_a_fresh_install_pinned_to_its_line_while_the_tip_is_later_installs_the_pin(checkout, tmp_path):
    """A .7 app installed from scratch after v1 is out: its pin wins, the tip is never kept."""
    pinned = _publish(tmp_path, SAME_LINE)
    _publish(tmp_path, LATER_LINE)
    install = tmp_path / "fresh"

    result = _repository_stage(tmp_path, install, "--commit", pinned)

    assert stage_frame(result.stdout)["ok"] is True, result.stdout + result.stderr
    assert _git(install, "rev-parse", "HEAD") == pinned
    assert not (install / "pm").exists()


def test_an_inherited_fresh_clone_flag_never_deletes_an_existing_checkout(checkout, tmp_path, monkeypatch):
    _publish(tmp_path, SAME_LINE)
    later = _publish(tmp_path, LATER_LINE)
    (checkout / "mi-trabajo.txt").write_text("no me borres\n", encoding="utf-8")
    monkeypatch.setenv("JANITOR_FRESH_CLONE", "true")

    result = _repository_stage(tmp_path, checkout, "--commit", later)

    assert stage_frame(result.stdout)["ok"] is False, result.stdout + result.stderr
    assert (checkout / "mi-trabajo.txt").read_text(encoding="utf-8") == "no me borres\n"


def test_a_malformed_commit_is_refused_before_git_sees_it(checkout, tmp_path):
    before = _git(checkout, "rev-parse", "HEAD")

    result = _repository_stage(tmp_path, checkout, "--commit", "--upload-pack=x")

    frame = stage_frame(result.stdout)
    assert frame is not None and frame["ok"] is False
    assert "--commit expects a hex SHA" in result.stdout + result.stderr
    assert _git(checkout, "rev-parse", "HEAD") == before


@pytest.mark.parametrize(
    "compat",
    [
        "{not json", "[1]", "null", "﻿" + json.dumps({"install_line": 1}),
        json.dumps({"install_line": "2"}), json.dumps({"install_line": 0}), json.dumps({"install_line": True}),
        json.dumps({"install_line": -1}), json.dumps({"install_line": 2.0}), json.dumps({"install_line": 1.5}),
        json.dumps({"install_line": 10**30}), json.dumps({"install_line": 1}), json.dumps({"install_line": 2}),
        json.dumps({"contract": 1}),
    ],
    ids=["broken", "list", "null", "bom", "string", "zero", "true", "negative", "float", "fraction",
         "huge", "one", "two", "absent"],
)
def test_the_installer_reads_install_line_exactly_like_the_engine(checkout, tmp_path, compat):
    """Parity with janitor/update_core.py _published_install_line (review F10-35, BAJA 2)."""
    from janitor.update_core import _git_cmd, _published_install_line

    sha = _publish(tmp_path, {"janitor/desktop-compat.json": compat})

    result = _repository_stage(tmp_path, checkout)

    engine_line = _published_install_line(_git_cmd(), checkout, sha)[0]
    frame = stage_frame(result.stdout)
    reason = json.dumps(frame, ensure_ascii=False)
    if engine_line is None:
        assert frame["ok"] is False and "No se pudo comprobar" in reason, reason
    elif engine_line > 1:
        assert frame["ok"] is False and "exige reinstalar" in reason, reason
    else:
        assert frame["ok"] is True, result.stdout + result.stderr
        assert _git(checkout, "rev-parse", "HEAD") == sha


def test_on_a_mac_intel_the_installer_promises_no_new_app(checkout, tmp_path):
    """Review F10-35 (BAJA 6): v1 publishes no app for Mac Intel."""
    _publish(tmp_path, LATER_LINE)
    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    uname = fakebin / "uname"
    uname.write_text(
        '#!/bin/sh\ncase "$1" in -s) echo Darwin ;; -m) echo x86_64 ;; *) /usr/bin/uname "$@" ;; esac\n',
        encoding="utf-8",
    )
    uname.chmod(0o755)
    gitconfig = Path(tmp_path / "gitconfig")
    gitconfig.write_text("", encoding="utf-8")

    result = run_stage(tmp_path, "repository", checkout, tmp_path / ".janitor", "--branch", "main", path_prefix=fakebin)

    reason = json.dumps(stage_frame(result.stdout), ensure_ascii=False)
    assert "no existe para Mac Intel" in reason and "releases" not in reason, reason
