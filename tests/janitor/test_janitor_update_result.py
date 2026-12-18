"""``janitor update``: each request reads its own result (Codex review F10-52 #2, #4).

``.update_exit_code`` and ``.update_engine_committed`` are shared by every run of a home;
a request that names its own result file (``JANITOR_UPDATE_RESULT_FILE``, what the
desktop app sets) gets its run's id, commit point and exit there, and for an exit 2 the
reason (another update holds the lock, or the request is not supported). Real git, the
real lock, two real concurrent processes; only the steps' children are simulated.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap

import pytest

import janitor.update_core as juc
from tests.janitor.update_harness import update

_OWNER = textwrap.dedent("""
    import sys, threading
    from pathlib import Path
    import janitor.update_core as juc
    from tests.janitor.update_harness import FakeChildren, git, update

    class Checkout:
        root = Path(sys.argv[1])
        def head(self):
            return git(self.root, "rev-parse", "HEAD")

    home, holding, go = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
    juc.PROJECT_ROOT = Checkout.root
    juc.get_hermes_home = lambda: home
    fake = FakeChildren(Checkout(), home)

    def child(step, root, payload, **kw):
        if step == "sync" and not holding.exists():
            holding.write_text("", encoding="utf-8")
            pause = threading.Event()
            while not go.exists():
                pause.wait(0.05)
        return fake(step, root, payload, **kw)

    juc._run_child = child
    sys.exit(update())
""")


@pytest.mark.live_system_guard_bypass  # the child updates the test's throwaway clone, never this checkout
def test_two_concurrent_requests_each_get_their_own_result(repo, env, tmp_path, monkeypatch):
    from tests.waiting import wait_until

    _base, home = env
    new = repo.publish("new.txt", "nuevo\n", "two")
    holding, go = tmp_path / "holding", tmp_path / "go"
    owner_result, chat_result = tmp_path / "owner.json", tmp_path / "chat.json"
    owner = subprocess.Popen(
        [sys.executable, "-c", _OWNER, str(repo.root), str(home), str(holding), str(go)],
        cwd=str(juc.REPO_ROOT), env={**os.environ, "HERMES_HOME": str(home), juc.RESULT_FILE_ENV: str(owner_result)},
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    try:
        wait_until(holding.exists, timeout=60, what="the owner to hold the lock mid-update")
        monkeypatch.setenv(juc.RESULT_FILE_ENV, str(chat_result))
        refused = update("--gateway")  # a chat /update arriving meanwhile
        go.write_text("", encoding="utf-8")
        _out, err = owner.communicate(timeout=120)
    finally:
        if owner.poll() is None:
            owner.kill()

    assert refused == 2
    assert json.loads(chat_result.read_text(encoding="utf-8")) == {"schema": 1, "exit": 2, "reason": "locked"}
    assert owner.returncode == 0, err
    mine = json.loads(owner_result.read_text(encoding="utf-8"))
    assert mine["exit"] == 0 and mine["committed"] == new and mine["run_id"]
    assert repo.head() == new


def test_an_unsupported_request_says_so_in_its_result(repo, children, tmp_path, monkeypatch):
    result = tmp_path / "result.json"
    monkeypatch.setenv(juc.RESULT_FILE_ENV, str(result))
    args = juc.parse_update_args([])
    args.force = True

    assert juc.run_janitor_update(args) == 2

    assert json.loads(result.read_text(encoding="utf-8")) == {"schema": 1, "exit": 2, "reason": "unsupported"}
    assert children.calls == []


def test_without_the_variable_no_result_file_is_written(repo, children, tmp_path, monkeypatch):
    monkeypatch.delenv(juc.RESULT_FILE_ENV, raising=False)
    repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    assert not list(tmp_path.glob("*.json"))



def test_the_result_file_is_read_once_and_never_reaches_a_child(repo, children, tmp_path, monkeypatch):
    """The steps' children (and through ``resume`` the gateways the update starts again) are
    spawned from this process's environment: none of them may write this request's result."""
    result = tmp_path / "result.json"
    monkeypatch.setenv(juc.RESULT_FILE_ENV, str(result))
    new = repo.publish("new.txt", "nuevo\n", "two")
    seen: list = []
    real = children.__call__

    def child(step, root, payload, **kw):
        seen.append((step, os.environ.get(juc.RESULT_FILE_ENV), (kw.get("env") or {}).get(juc.RESULT_FILE_ENV)))
        return real(step, root, payload, **kw)

    monkeypatch.setattr(juc, "_run_child", child)

    assert update() == 0

    assert seen and all(inherited is None and passed is None for _step, inherited, passed in seen)
    assert "resume" in [step for step, _i, _p in seen]
    mine = json.loads(result.read_text(encoding="utf-8"))
    assert mine["exit"] == 0 and mine["committed"] == new
    assert juc.RESULT_FILE_ENV not in os.environ

# -- owner decision 2026-12-17: only the channel ------------------------------------------


def test_another_branch_is_refused_before_anything_happens(repo, children, tmp_path, monkeypatch, capsys):
    result = tmp_path / "result.json"
    monkeypatch.setenv(juc.RESULT_FILE_ENV, str(result))
    before = repo.head()
    repo.publish("main-only.txt", "x\n", "main only", branch="main")

    assert update("--branch", "main") == 2

    assert json.loads(result.read_text(encoding="utf-8")) == {"schema": 1, "exit": 2, "reason": "unsupported"}
    assert children.calls == [] and repo.head() == before and repo.transaction() is None
    assert not git_ref_exists(repo, "refs/remotes/origin/main")  # not even fetched
    out = capsys.readouterr().out
    assert "No instalo código sin publicar" in out and "stable" in out


def test_a_commit_is_checked_against_the_channel_even_with_branch_main(repo, children):
    main_only = repo.publish("main-only.txt", "x\n", "main only", branch="main")

    assert update("--branch", "main", "--commit", main_only) == 2
    assert update("--commit", main_only) == 2  # published only on main: refused, not installed

    assert children.calls == []


def test_branch_stable_is_accepted_as_the_app_passes_it(repo, children):
    from janitor.release_channel import RELEASE_BRANCH

    new = repo.publish("new.txt", "nuevo\n", "two")

    assert update("--branch", RELEASE_BRANCH) == 0

    assert repo.head() == new and repo.branch() == f"refs/heads/{RELEASE_BRANCH}"


def git_ref_exists(repo, ref: str) -> bool:
    from tests.janitor.update_harness import git

    return bool(git(repo.root, "rev-parse", "--verify", "--quiet", ref, check=False))


def test_gateways_resumed_by_a_rollback_do_not_have_to_wait_for_it(repo, children, monkeypatch):
    """The launcher waits while a live update is in the moving/syncing phases; a rollback
    leaves them before it resumes the gateways, or each would wait for its own resume."""
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["sync"] = lambda head: head == new
    seen: list = []
    real = children.__call__

    def child(step, root, payload, **kw):
        if step == "resume":
            seen.append(repo.transaction()["phase"])
        return real(step, root, payload, **kw)

    monkeypatch.setattr(juc, "_run_child", child)

    assert update() == 1

    assert seen and seen[0] not in ("moving", "syncing")
