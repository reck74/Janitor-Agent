"""``janitor update``: what happens after the commit point (fix forward).

Once the new version is installed and starts, a later failure never goes back: the
run exits 1, names the pending step and the next run finishes it. Real git; the
children are simulated (harness in update_harness, fixtures in conftest).
"""

from __future__ import annotations

import json

import pytest

from tests.janitor.update_harness import git, update

import janitor.update_core as juc


@pytest.mark.parametrize("step", sorted(juc._FAILED_STEP_MESSAGES))
def test_each_finish_step_failure_is_named_and_left_pending(repo, children, step, capsys):
    new = repo.publish("new.txt", "nuevo\n", "two")
    original = children.__call__

    def failing_finish(name, root, payload, **kw):
        if name == "finish":
            children.calls.append((name, repo.head(), payload))
            return {"ok": False, "failed_step": step, "error": "detalle", "warnings": ["aviso"]}
        return original(name, root, payload, **kw)

    juc._run_child = failing_finish
    assert update() == 1

    assert repo.head() == new  # never rolled back after the commit point
    tx = repo.transaction()
    assert tx["phase"] == "committed" and tx["pending"] == step
    out = capsys.readouterr().out
    assert juc._FAILED_STEP_MESSAGES[step] in out
    assert "⚠ aviso" in out


def test_gateways_that_do_not_come_back_leave_the_restart_pending(repo, children):
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["resume"] = True

    assert update() == 1

    tx = repo.transaction()
    assert tx["pending"] == "gateway_restart" and tx["committed"] == new

    children.fail.clear()
    children.calls.clear()
    assert update() == 0
    resume = [payload for step, _head, payload in children.calls if step == "resume"]
    assert resume and resume[-1]["check_stale"] is True  # the retry checks the fleet again
    assert repo.transaction() is None


def test_gateway_mode_writes_the_failure_code_after_a_post_commit_failure(repo, children, env):
    _base, home = env
    repo.publish("new.txt", "nuevo\n", "two")
    children.fail["finish"] = True

    assert update("--gateway") == 1

    assert (home / ".update_exit_code").read_text(encoding="utf-8") == "1"
    assert json.loads((home / ".update_engine_committed").read_text())["commit"] == repo.head()


@pytest.mark.parametrize("argv", [(), ("--no-gateway-restart",)])
def test_without_gateway_mode_the_app_still_reads_a_committed_failure(repo, children, env, argv):
    """The app runs ``janitor update --yes [--no-gateway-restart]`` without ``--gateway`` for a
    remote-served app (scripts/desktop-update/janitor-app.sh reads both files in every mode):
    a failure after the commit point must still read as "installed, a step is owed"."""
    _base, home = env
    (home / ".update_engine_committed").write_text("{}", encoding="utf-8")  # a previous run's
    repo.publish("new.txt", "nuevo\n", "two")
    children.fail["finish"] = True

    assert update(*argv) == 1

    assert (home / ".update_exit_code").read_text(encoding="utf-8") == "1"
    assert json.loads((home / ".update_engine_committed").read_text())["commit"] == repo.head()


def test_without_gateway_mode_a_failure_before_the_commit_point_leaves_no_engine_signal(repo, children, env):
    _base, home = env
    (home / ".update_engine_committed").write_text("{}", encoding="utf-8")  # a previous run's
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["probe"] = lambda head: head == new

    assert update("--no-gateway-restart") == 1

    assert not (home / ".update_engine_committed").exists()
    assert (home / ".update_exit_code").read_text(encoding="utf-8") == "1"


def test_a_terminal_update_leaves_the_exit_code_of_a_waiting_chat_update_alone(repo, children, env):
    """A chat ``/update`` (``--gateway``) still waiting for its watcher owns ``.update_exit_code``."""
    _base, home = env
    (home / ".update_pending.claimed.json").write_text("{}", encoding="utf-8")
    (home / ".update_exit_code").write_text("2", encoding="utf-8")
    repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    assert (home / ".update_exit_code").read_text(encoding="utf-8") == "2"
    assert json.loads((home / ".update_engine_committed").read_text())["commit"] == repo.head()


def test_a_raised_contract_prints_the_app_release_notice(repo, children, capsys):
    repo.publish("janitor/desktop-compat.json", json.dumps({"contract": 1}), "c1")
    git(repo.root, "pull", "-q", "--ff-only")
    repo.publish("janitor/desktop-compat.json", json.dumps({"contract": 2}), "c2")

    assert update() == 0

    assert "Esta versión necesita la app nueva: https://github.com/reck74/Janitor-Agent/releases/latest" \
        in capsys.readouterr().out


def test_the_success_line_names_the_installed_version(repo, children, capsys):
    repo.publish("pyproject.toml", '[project]\nname = "x"\nversion = "1.2.3"\n', "version")

    assert update() == 0

    assert f"{juc._SUCCESS_LINE} a la versión" in capsys.readouterr().out


def test_finish_runs_with_the_environment_of_the_new_generation(repo, children):
    new = repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    finish = next(c for c in children.calls if c[0] == "finish")
    assert finish[1] == new and children.selected == f"gen-{new}"
