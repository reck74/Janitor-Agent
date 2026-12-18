"""Updates the desktop app triggers go through Janitor's single update core.

The app applies an update by running ``scripts/desktop-update/posix.sh`` from
the installed checkout, which invokes ``<root>/.hermes/bin/janitor update --yes
[--gateway] [--keep-stash] [--branch B] [--commit SHA]``. Directive #13
requires that to be ``janitor update`` (``janitor/update_core.py``), never
upstream's ``hermes update``. These tests pin the hand-off, the flags the core
must accept, how the hand-off reads the core's result (exit code and the
``.update_engine_committed`` / ``.update_exit_code`` files) and the
``--keep-stash`` contract on a real git checkout.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import janitor.update_core as juc
from janitor.release_channel import RELEASE_BRANCH
from tests.janitor.desktop_update_harness import run_posix_handoff


# ---------------------------------------------------------------------------
# posix.sh hand-off
# ---------------------------------------------------------------------------


@pytest.mark.platforms("linux")
def test_handoff_forwards_the_channel_branch_and_gateway_choice_to_janitor_update(tmp_path):
    seen = run_posix_handoff(tmp_path, "--branch", "stable", "--no-gateway")

    assert seen["hermes"] == []
    assert len(seen["core"]) == 1
    args = seen["core"][0]
    assert args["branch"] == "stable"
    assert args["gateway"] is False
    assert args["keep_stash"] is True
    assert seen["result"]["ok"] is True


@pytest.mark.platforms("linux")
def test_a_branch_other_than_the_channel_is_never_forwarded(tmp_path):
    """Owner decision 2026-12-17: the app reads the branch from the checkout (an old install
    on main); the engine follows its channel and puts the checkout back on it."""
    seen = run_posix_handoff(tmp_path, "--branch", "main")

    (args,) = seen["core"]
    assert args["branch"] is None and seen["result"]["ok"] is True


@pytest.mark.platforms("linux")
def test_handoff_without_janitor_script_still_runs_hermes_update(tmp_path):
    """A checkout whose venv has no `janitor` script keeps upstream behaviour."""
    seen = run_posix_handoff(tmp_path, with_janitor=False)

    assert seen["core"] == []
    assert len(seen["hermes"]) == 1
    assert seen["hermes"][0].split()[:2] == ["update", "--yes"]


@pytest.mark.platforms("linux")
def test_a_janitor_tree_without_its_launcher_still_never_runs_hermes_update(tmp_path):
    """The launcher's own fallback: upstream's launcher running ``janitor.cli``."""
    seen = run_posix_handoff(tmp_path, with_janitor=False, janitor_tree=True)

    assert seen["core"] == []
    assert len(seen["hermes"]) == 1
    assert seen["hermes"][0].split()[:4] == ["--run-module", "janitor.cli", "update", "--yes"]


@pytest.mark.platforms("linux")
def test_upstream_channels_never_reach_janitor_update(tmp_path):
    """``--channel`` has no Janitor meaning: the engine follows its own release branch."""
    seen = run_posix_handoff(tmp_path, "--channel", "stable")

    (args,) = seen["core"]
    assert args["branch"] is None and args["commit"] is None, args
    assert seen["result"]["ok"] is True, seen["result"]


@pytest.mark.platforms("linux")
def test_exit_2_says_another_update_is_running(tmp_path):
    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CORE_EXIT": "2"})

    result = seen["result"]
    assert result["ok"] is False and result["exit_code"] == 2, result
    assert "otra actualización de Janitor en curso" in result["message"], result
    assert len(seen["core"]) == 1  # a refusal is not retried


@pytest.mark.platforms("linux")
def test_a_failure_after_the_commit_point_is_an_error_that_names_the_new_version(tmp_path):
    """Owner decision 2026-12-14: past the commit point a failed step exits with an error."""
    seen = run_posix_handoff(
        tmp_path, env={"JANITOR_TEST_CORE_EXIT": "1", "JANITOR_TEST_CORE_COMMITTED": "1"}
    )

    result = seen["result"]
    assert result["ok"] is False and result["exit_code"] == 1, result
    assert "ya está en la versión nueva" in result["message"] and "janitor update" in result["message"], result


@pytest.mark.platforms("linux")
def test_a_failure_before_the_commit_point_carries_the_engines_own_words(tmp_path):
    says = "✗ No se instaló la versión nueva; tu instalación queda como estaba."
    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CORE_EXIT": "1", "JANITOR_TEST_CORE_SAYS": says})

    result = seen["result"]
    assert result["ok"] is False, result
    assert "falló (salida 1)" in result["message"] and says in result["message"], result
    assert "ya está en la versión nueva" not in result["message"], result


@pytest.mark.platforms("linux")
def test_an_engine_that_dies_before_its_end_is_told_apart_from_a_failure(tmp_path):
    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CORE_EXIT": "137", "JANITOR_TEST_CORE_CRASH": "1"})

    result = seen["result"]
    assert result["ok"] is False and "se cortó antes de terminar" in result["message"], result


@pytest.mark.platforms("linux")
def test_signal_files_of_an_earlier_run_are_not_read_as_this_ones(tmp_path):
    (tmp_path / ".update_engine_committed").write_text('{"commit": "old"}', encoding="utf-8")
    (tmp_path / ".update_exit_code").write_text("0", encoding="utf-8")

    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CORE_EXIT": "1", "JANITOR_TEST_CORE_CRASH": "1"})

    message = seen["result"]["message"]
    assert "ya está en la versión nueva" not in message and "se cortó antes de terminar" in message, message


@pytest.mark.platforms("linux")
def test_a_refused_request_is_told_apart_from_another_update_in_progress(tmp_path):
    """Codex F10-52 #4: exit 2 also means "unsupported request"; the reason travels in this
    request's own result file and the message says which."""
    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CORE_EXIT": "2", "JANITOR_TEST_CORE_REASON": "unsupported"})

    message = seen["result"]["message"]
    assert "no admite la petición" in message and "otra actualización" not in message, message


@pytest.mark.platforms("linux")
def test_another_runs_shared_exit_code_is_not_read_as_this_ones(tmp_path):
    """Codex F10-52 #2: a chat /update refused meanwhile leaves `2` in the shared
    `.update_exit_code`; this request reads its own result, which has no end: it was cut."""
    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CORE_EXIT": "137", "JANITOR_TEST_CORE_CRASH": "1",
                                            "JANITOR_TEST_OTHER_RUN_EXIT": "2"})

    message = seen["result"]["message"]
    assert "se cortó antes de terminar" in message and "falló" not in message, message


# ---------------------------------------------------------------------------
# posix.sh after updating the engine from an AppImage (design 3.3)
# ---------------------------------------------------------------------------

# Records how it was launched, then stays up like an app that booted.
_FAKE_APPIMAGE = """#!/usr/bin/env bash
printf '%s\\n' "$PWD" "$@" > "$JANITOR_TEST_APPIMAGE_RECORD"
echo $$ > "$JANITOR_TEST_APPIMAGE_RECORD.pid"
exec sleep 30
"""


@pytest.fixture
def appimage(tmp_path):
    """A fake AppImage outside the checkout; killed after the test."""
    path = tmp_path / "Apps" / "Janitor.AppImage"
    path.parent.mkdir()
    path.write_text(_FAKE_APPIMAGE, encoding="utf-8")
    path.chmod(0o755)
    record = tmp_path / "appimage-launch.txt"
    yield path, record
    pid_file = Path(f"{record}.pid")
    if pid_file.exists():
        subprocess.run(["kill", pid_file.read_text(encoding="utf-8").strip()], check=False)


def _from_appimage(tmp_path, appimage_value: str, record: Path, *extra: str) -> dict:
    # The running binary lives in the AppImage's own mount, never under the checkout.
    mounted = tmp_path / ".mount_Janitor" / "janitor"
    return run_posix_handoff(
        tmp_path, "--relaunch-target", str(mounted), *extra,
        env={"APPIMAGE": appimage_value, "JANITOR_TEST_APPIMAGE_RECORD": str(record)},
    )


@pytest.mark.platforms("linux")
def test_engine_update_from_an_appimage_reopens_that_appimage(tmp_path, appimage):
    path, record = appimage
    cwd = tmp_path / "launched-from"
    cwd.mkdir()

    seen = _from_appimage(tmp_path, str(path), record, "--relaunch-cwd", str(cwd), "--", "janitor://chat")

    assert record.read_text(encoding="utf-8").splitlines() == [str(cwd), "janitor://chat"]
    result = seen["result"]
    assert result["ok"] is True and result["manual"] is False, result
    # posix.sh does not know the app/engine contract: neutral, Spanish, points to the app's own check.
    assert "Janitor" in result["message"] and "descarga" in result["message"], result
    assert "hermes" not in result["message"].lower() and "AppImage/deb/rpm" not in result["message"], result


@pytest.mark.platforms("linux")
def test_without_appimage_a_foreign_binary_keeps_the_skew_outcome(tmp_path, appimage):
    _, record = appimage
    mounted = tmp_path / "opt" / "janitor"

    seen = run_posix_handoff(
        tmp_path, "--relaunch-target", str(mounted), env={"JANITOR_TEST_APPIMAGE_RECORD": str(record)}
    )

    assert not record.exists()
    result = seen["result"]
    assert result["ok"] is True and result["manual"] is True, result
    assert "no se puede actualizar sola" in result["message"], result
    assert "AppImage/deb/rpm" not in result["message"], result


@pytest.mark.platforms("linux")
@pytest.mark.parametrize("kind", ["not-executable", "relative", "directory"])
def test_an_untrustworthy_appimage_value_is_ignored(tmp_path, appimage, kind):
    path, record = appimage
    if kind == "not-executable":
        path.chmod(0o644)
        value = str(path)
    elif kind == "relative":
        # An executable with that relative name exists in the hand-off's cwd (the checkout).
        (tmp_path / "hermes-agent").mkdir()
        local = tmp_path / "hermes-agent" / "Janitor.AppImage"
        local.write_text(_FAKE_APPIMAGE, encoding="utf-8")
        local.chmod(0o755)
        value = "Janitor.AppImage"
    else:
        value = str(path.parent)

    seen = _from_appimage(tmp_path, value, record)

    assert not record.exists()
    result = seen["result"]
    assert result["ok"] is True and result["manual"] is True, result
    assert "no se puede actualizar sola" in result["message"], result
    assert "AppImage/deb/rpm" not in result["message"], result


@pytest.mark.platforms("linux")
def test_an_appimage_that_dies_at_once_downgrades_to_reopen_by_hand(tmp_path, appimage):
    path, record = appimage
    path.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")

    seen = _from_appimage(tmp_path, str(path), record)

    result = seen["result"]
    assert result["ok"] is True and result["manual"] is True, result
    assert "Janitor" in result["message"] and "hermes" not in result["message"].lower(), result


def test_parser_accepts_every_flag_the_desktop_handoff_passes():
    args = juc.parse_update_args(["--yes", "--gateway", "--keep-stash", "--branch", RELEASE_BRANCH])

    assert (args.yes, args.gateway, args.keep_stash, args.branch) == (True, True, True, RELEASE_BRANCH)
    assert juc.parse_update_args([]).keep_stash is False


# ---------------------------------------------------------------------------
# --keep-stash on a real checkout
# ---------------------------------------------------------------------------


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    """A clone one commit behind its (local, bare) origin with a dirty file."""
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("", encoding="utf-8")
    for key, value in {
        "GIT_CONFIG_GLOBAL": str(gitconfig),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }.items():
        monkeypatch.setenv(key, value)

    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    _git(tmp_path, "init", "--bare", "-b", RELEASE_BRANCH, str(origin))
    _git(tmp_path, "init", "-b", RELEASE_BRANCH, str(seed))
    (seed / "tracked.txt").write_text("v1\n", encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "one")
    _git(seed, "push", str(origin), RELEASE_BRANCH)

    clone = tmp_path / "hermes-agent"
    _git(tmp_path, "clone", str(origin), str(clone))

    (seed / "new.txt").write_text("upstream\n", encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "two")
    _git(seed, "push", str(origin), RELEASE_BRANCH)

    (clone / "tracked.txt").write_text("local edit\n", encoding="utf-8")
    return clone


class _Head:
    def __init__(self, root: Path) -> None:
        self.root = root

    def head(self) -> str:
        return _git(self.root, "rev-parse", "HEAD")


def _stub_everything_but_git(monkeypatch, root: Path, home: Path, parked: list):
    """The real core and lock on a real checkout; only the child processes are simulated."""
    from tests.janitor.update_harness import FakeChildren

    home.mkdir(exist_ok=True)
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr(juc, "PROJECT_ROOT", root)
    monkeypatch.setattr(juc, "get_hermes_home", lambda: home)
    monkeypatch.setattr(juc, "_run_child", FakeChildren(_Head(root), home))
    monkeypatch.setattr(juc, "_park_stash", parked.append)


def test_keep_stash_updates_and_leaves_local_edits_parked(checkout, tmp_path, monkeypatch):
    parked: list = []
    _stub_everything_but_git(monkeypatch, checkout, tmp_path / "home", parked)

    rc = juc.run_janitor_update(juc.parse_update_args(["--yes", "--keep-stash", "--branch", RELEASE_BRANCH]))

    assert rc == 0
    assert _git(checkout, "rev-parse", "HEAD") == _git(checkout, "rev-parse", f"origin/{RELEASE_BRANCH}")
    assert (checkout / "tracked.txt").read_text(encoding="utf-8") == "v1\n"
    stashes = _git(checkout, "stash", "list", "--format=%H").splitlines()
    assert parked == stashes and len(stashes) == 1


def test_without_keep_stash_local_edits_are_restored(checkout, tmp_path, monkeypatch):
    parked: list = []
    _stub_everything_but_git(monkeypatch, checkout, tmp_path / "home", parked)

    rc = juc.run_janitor_update(juc.parse_update_args(["--branch", RELEASE_BRANCH]))

    assert rc == 0
    assert _git(checkout, "rev-parse", "HEAD") == _git(checkout, "rev-parse", f"origin/{RELEASE_BRANCH}")
    assert (checkout / "tracked.txt").read_text(encoding="utf-8") == "local edit\n"
    assert parked == []
    assert _git(checkout, "stash", "list") == ""


@pytest.mark.platforms("linux")
def test_a_commit_not_yet_published_is_told_as_such(tmp_path):
    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CORE_EXIT": "2", "JANITOR_TEST_CORE_REASON": "not_published"})

    message = seen["result"]["message"]
    assert "todavía no está publicada" in message and "otra actualización" not in message, message
