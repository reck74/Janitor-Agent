"""``janitor update``: the parent's flow against real git (directive #13).

Every test runs the real core (``janitor.update_core``) on a temporary clone of a
local bare origin, with the real update lock, and replaces only the child processes
(``_run_child``, the module's single seam) with :class:`FakeChildren`, which models
what the children do to the install: the selected dependency generation follows the
tree the last ``sync`` saw, a ``prepare`` with ``pause`` stops the gateway and a
``resume`` starts it. Behaviour is asserted on the checkout, the files the update
leaves, the exit code and what the user reads.

Other update test files import the harness from here.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import janitor.update_core as juc
from janitor.release_channel import RELEASE_BRANCH

BRANCH = RELEASE_BRANCH


# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------


def git(cwd: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {result.stderr}")
    return result.stdout.strip()


class Repo:
    """Origin (bare), a seed clone that publishes, and the install checkout."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.origin = base / "origin.git"
        self.seed = base / "seed"
        self.root = base / "hermes-agent"
        git(base, "init", "--bare", "-b", BRANCH, str(self.origin))
        git(base, "init", "-b", BRANCH, str(self.seed))
        self.first = self.publish("tracked.txt", "v1\n", "one")
        git(base, "clone", "-b", BRANCH, str(self.origin), str(self.root))

    def publish(self, name: str, content: str, message: str, branch: str = BRANCH) -> str:
        git(self.seed, "checkout", "-q", "-B", branch)
        path = self.seed / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        git(self.seed, "add", ".")
        git(self.seed, "commit", "-q", "-m", message)
        git(self.seed, "push", "-q", "-f", str(self.origin), f"{branch}:{branch}")
        return git(self.seed, "rev-parse", "HEAD")

    def head(self) -> str:
        return git(self.root, "rev-parse", "HEAD")

    def branch(self) -> str | None:
        out = git(self.root, "symbolic-ref", "-q", "HEAD", check=False)
        return out or None

    def transaction(self) -> dict | None:
        path = self.root / ".git" / "janitor-update-transaction.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


class FakeChildren:
    """Stand-in for ``janitor/update_child.py``: same result shapes, effects modelled.

    ``fail[step]`` is a predicate on the HEAD the step runs at; when true the step returns
    a failure as the real one does.
    """

    def __init__(self, repo: Repo, home: Path) -> None:
        self.repo = repo
        self.home = home
        self.selected = f"gen-{repo.head()}"
        self.gateway_running = True
        self.calls: list[tuple[str, str, dict]] = []
        self.fail: dict[str, object] = {}
        self.observed: dict[str, object] = {}
        self.interrupt_at: str | None = None

    def _failing(self, step: str, head: str) -> bool:
        rule = self.fail.get(step)
        return bool(rule(head) if callable(rule) else rule)

    def __call__(self, step, root, payload, *, python=None, env=None):
        head = self.repo.head()
        self.calls.append((step, head, dict(payload)))
        if step in ("prepare", "probe", "finish", "resume"):
            assert env, f"{step} must run with the dependency environment"
        if self.interrupt_at == step:
            self.interrupt_at = None  # once: the rollback runs the same step again
            raise KeyboardInterrupt
        launch = {"python": sys.executable, "env": {"FAKE_ENV": "1"}}
        if step == "state":
            return {"ok": True, "selection": self.selected, **launch}
        if step == "sync":
            if self._failing("sync", head):
                return {"ok": False, "failed_step": "python_deps", "error": "sin red"}
            self.selected = f"gen-{head}"
            return {"ok": True, "selection": self.selected, **launch}
        if step == "prepare":
            result = {"ok": True, "token": None, "backup": None}
            if payload.get("pause"):
                self.gateway_running = False
                result["token"] = {"platform": "posix", "resume_needed": True}
                result["paused"] = [{"pid": 41, "home": str(self.home), "unit": "hermes-gateway"}]
            if self._failing("prepare", head):
                return {**result, "ok": False, "failed_step": "gateway_pause", "error": "no se pudo"}
            return result
        if step == "probe":
            if self._failing("probe", head):
                return {"ok": False, "failed_step": "probe", "error": "ImportError: roto"}
            assert payload.get("selection") == self.selected
            return {"ok": True, "selection": self.selected}
        if step == "finish":
            if self._failing("finish", head):
                return {"ok": False, "failed_step": "node_deps", "error": "fallaron: tui", "warnings": []}
            return {"ok": True, "warnings": []}
        if step == "resume":
            self.observed["exit_code_before_resume"] = (self.home / ".update_exit_code").exists()
            self.observed["engine_signal_at_resume"] = (self.home / ".update_engine_committed").exists()
            if payload.get("token"):
                self.gateway_running = True
            if self._failing("resume", head):
                return {"ok": False, "failed_step": "gateway_restart", "error": "x",
                        "stale": [{"pid": 7, "profile": "coder"}], "down": [], "notices": []}
            return {"ok": True, "down": [], "stale": [], "notices": []}
        raise AssertionError(f"unknown step {step}")

    def steps(self) -> list[str]:
        return [call[0] for call in self.calls]


@pytest.fixture
def env(tmp_path, monkeypatch):
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("", encoding="utf-8")
    for key, value in {
        "GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }.items():
        monkeypatch.setenv(key, value)
    home = tmp_path / "home" / ".janitor"
    home.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr(juc, "get_hermes_home", lambda: home)
    from hermes_cli import update_lock

    monkeypatch.setattr(update_lock, "CHECKOUT_CONTENTION_WAIT_SECONDS", 0.1)
    return tmp_path, home


@pytest.fixture
def repo(env, monkeypatch) -> Repo:
    base, _home = env
    made = Repo(base)
    monkeypatch.setattr(juc, "PROJECT_ROOT", made.root)
    return made


@pytest.fixture
def children(repo, env, monkeypatch) -> FakeChildren:
    fake = FakeChildren(repo, env[1])
    monkeypatch.setattr(juc, "_run_child", fake)
    return fake


def update(*argv: str) -> int:
    return juc.run_janitor_update(juc.parse_update_args(list(argv)))


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_update_moves_to_the_channel_tip_and_runs_every_step_in_order(repo, children, capsys):
    new = repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    assert repo.head() == new
    assert repo.branch() == f"refs/heads/{BRANCH}"
    assert children.steps() == ["state", "prepare", "sync", "probe", "finish", "resume"]
    assert children.selected == f"gen-{new}"
    assert repo.transaction() is None
    out = capsys.readouterr().out
    assert juc._SUCCESS_LINE in out and "Hermes" not in out


def test_already_current_does_not_move_pause_or_back_up(repo, children, capsys):
    before = repo.head()

    assert update() == 0

    assert repo.head() == before
    assert "prepare" not in children.steps()
    assert children.gateway_running
    assert juc._UP_TO_DATE_MESSAGE in capsys.readouterr().out


def test_sync_failure_rolls_back_and_says_the_install_is_as_it_was(repo, children, capsys):
    pre = repo.head()
    (repo.root / "tracked.txt").write_text("mi cambio\n", encoding="utf-8")
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["sync"] = lambda head: head == new

    assert update() == 1

    assert repo.head() == pre
    assert repo.branch() == f"refs/heads/{BRANCH}"
    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "mi cambio\n"
    assert children.selected == f"gen-{pre}"
    assert children.gateway_running
    assert repo.transaction() is None
    out = capsys.readouterr().out
    assert juc._ROLLED_BACK_VERIFIED in out


def test_probe_failure_rolls_back_to_the_previous_generation(repo, children, capsys):
    pre = repo.head()
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["probe"] = lambda head: head == new

    assert update() == 1

    assert repo.head() == pre
    assert children.selected == f"gen-{pre}"
    # The previous version was started again before "como estaba" was said.
    probes = [head for step, head, _ in children.calls if step == "probe"]
    assert probes == [new, pre]
    assert juc._ROLLED_BACK_VERIFIED in capsys.readouterr().out


def test_a_rollback_that_cannot_start_the_old_version_stays_pending(repo, children, capsys):
    pre = repo.head()
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["probe"] = True  # neither version starts

    assert update() == 1

    assert repo.head() == pre
    out = capsys.readouterr().out
    assert juc._ROLLED_BACK_VERIFIED not in out
    assert "el código volvió a la versión anterior" in out.lower()
    tx = repo.transaction()
    assert tx is not None and tx["phase"] == "rollback_pending" and tx["pre"] == pre
    assert json.loads((juc.get_hermes_home() / "update-incomplete.json").read_text())["failed_step"] == "rollback"

    # Once the old version starts again, the next run settles it and updates.
    children.fail.clear()
    assert update() == 0
    assert repo.head() == new and repo.transaction() is None


def test_syntax_error_in_a_critical_file_rolls_back_before_any_dependency_step(repo, children, capsys):
    pre = repo.head()
    repo.publish("janitor/cli.py", "def roto(:\n", "broken")

    assert update() == 1

    assert repo.head() == pre
    assert not (repo.root / "janitor" / "cli.py").exists()
    moved_steps = [step for step, head, _ in children.calls if head != pre]
    assert moved_steps == []
    assert "janitor/cli.py" in capsys.readouterr().out


def test_failure_after_the_commit_point_keeps_the_new_version_and_retry_finishes(repo, children, capsys):
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["finish"] = True

    assert update() == 1

    assert repo.head() == new
    tx = repo.transaction()
    assert tx["phase"] == "committed" and tx["committed"] == new and tx["pending"] == "node_deps"
    marker = json.loads((juc.get_hermes_home() / "update-incomplete.json").read_text())
    assert marker["failed_step"] == "node_deps"
    assert children.gateway_running  # resumed even though the update failed
    assert "termina lo que falta" in capsys.readouterr().out

    children.fail.clear()
    children.calls.clear()
    assert update() == 0
    assert repo.head() == new
    assert "finish" in children.steps()
    assert repo.transaction() is None
    assert not (juc.get_hermes_home() / "update-incomplete.json").exists()


def test_a_pending_rollback_is_resolved_first_even_when_the_channel_advanced(repo, children):
    pre = repo.head()
    moved_to = repo.publish("new.txt", "nuevo\n", "two")
    # A run killed mid-move: the checkout is on the new commit, the record says "moving".
    git(repo.root, "fetch", "-q", "origin")
    git(repo.root, "reset", "-q", "--hard", moved_to)
    tx = {"schema": 1, "run_id": "dead", "phase": "moving", "root": str(repo.root), "branch": BRANCH,
          "pre": pre, "target": moved_to, "selection": f"gen-{pre}", "stashes": [], "rescue_refs": [],
          "gateway": None, "paused": [], "committed": None, "pending": None}
    (repo.root / ".git" / "janitor-update-transaction.json").write_text(json.dumps(tx), encoding="utf-8")
    newest = repo.publish("newest.txt", "más\n", "three")

    assert update() == 0

    heads = [head for step, head, _ in children.calls if step == "sync"]
    assert heads[0] == pre  # the rollback re-selected the previous generation first
    assert repo.head() == newest
    assert repo.transaction() is None


def test_lock_held_by_another_update_refuses_with_2_and_touches_nothing(repo, children, env, capsys):
    _base, home = env
    (repo.root / "tracked.txt").write_text("mi cambio\n", encoding="utf-8")
    repo.publish("new.txt", "nuevo\n", "two")
    before = repo.head()
    holder = subprocess.Popen(
        [sys.executable, "-c", textwrap.dedent(f"""
            import sys
            from pathlib import Path
            from hermes_cli.update_lock import UpdateLock
            lock = UpdateLock(install_root=Path({str(repo.root)!r}))
            assert lock.acquire()
            print("held", flush=True)
            sys.stdin.read()
            lock.release()
        """)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        env={**os.environ, "HERMES_HOME": str(home)}, cwd=str(Path(juc.REPO_ROOT)),
    )
    try:
        assert holder.stdout.readline().strip() == "held"
        assert update("--gateway") == 2
    finally:
        holder.communicate("", timeout=30)

    assert repo.head() == before
    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "mi cambio\n"
    assert children.calls == []
    assert not (home / ".update_exit_code").exists()  # it belongs to the update holding the lock
    assert "Ya hay una actualización en marcha" in capsys.readouterr().out


def test_gateway_mode_reports_the_exit_code_only_after_the_restart(repo, children, env):
    _base, home = env
    repo.publish("new.txt", "nuevo\n", "two")

    assert update("--gateway") == 0

    assert children.observed["exit_code_before_resume"] is False
    assert children.observed["engine_signal_at_resume"] is True
    assert (home / ".update_exit_code").read_text(encoding="utf-8") == "0"


def test_gateway_is_paused_before_the_move_and_resumed_after_success(repo, children):
    pre = repo.head()
    new = repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    prepare = next(c for c in children.calls if c[0] == "prepare")
    resume = next(c for c in children.calls if c[0] == "resume")
    assert prepare[1] == pre and prepare[2]["pause"] is True  # paused on the old tree
    assert resume[1] == new and resume[2]["token"]["platform"] == "posix"
    assert resume[2]["restart_fleet"] is True
    assert children.gateway_running


def test_gateway_is_resumed_after_a_failed_update(repo, children):
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["sync"] = lambda head: head == new

    assert update() == 1

    assert children.steps().count("resume") == 1
    assert children.gateway_running


def test_cancel_before_the_commit_point_rolls_back_and_exits_130(repo, children):
    pre = repo.head()
    repo.publish("new.txt", "nuevo\n", "two")
    children.interrupt_at = "probe"

    assert update() == 130

    assert repo.head() == pre
    assert repo.transaction() is None
    assert children.gateway_running


def test_no_gateway_restart_neither_pauses_nor_restarts(repo, children, capsys):
    repo.publish("new.txt", "nuevo\n", "two")

    assert update("--no-gateway-restart") == 0

    prepare = next(c for c in children.calls if c[0] == "prepare")
    assert prepare[2]["pause"] is False
    assert "resume" not in children.steps()
    assert "--no-gateway-restart" in capsys.readouterr().out


def test_gateways_left_on_old_code_fail_the_update_with_the_janitor_command(repo, children, capsys):
    repo.publish("new.txt", "nuevo\n", "two")
    children.fail["resume"] = True

    assert update() == 1

    out = capsys.readouterr().out
    assert "janitor -p coder gateway restart" in out
    assert "hermes" not in out.lower()


def test_stash_conflict_keeps_the_new_version_and_the_local_changes_saved(repo, children, capsys):
    (repo.root / "tracked.txt").write_text("mi versión\n", encoding="utf-8")
    new = repo.publish("tracked.txt", "versión oficial\n", "two")

    assert update() == 1

    assert repo.head() == new
    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "versión oficial\n"
    assert git(repo.root, "status", "--porcelain") == ""
    saved = git(repo.root, "for-each-ref", "--format=%(objectname)", "refs/janitor/update-stash/")
    assert saved and f"git stash apply {saved}" in capsys.readouterr().out
    assert repo.transaction() is None


def test_local_changes_are_reapplied_after_a_clean_update(repo, children):
    (repo.root / "tracked.txt").write_text("mi cambio\n", encoding="utf-8")
    (repo.root / "suelto.txt").write_text("nuevo archivo\n", encoding="utf-8")
    new = repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    assert repo.head() == new
    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "mi cambio\n"
    assert (repo.root / "suelto.txt").exists()
    assert git(repo.root, "for-each-ref", "refs/janitor/update-stash/") == ""


def test_keep_stash_parks_the_changes(repo, children, capsys):
    (repo.root / "tracked.txt").write_text("mi cambio\n", encoding="utf-8")
    repo.publish("new.txt", "nuevo\n", "two")

    assert update("--keep-stash") == 0

    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "v1\n"
    assert "git stash apply" in capsys.readouterr().out


def test_a_diverged_checkout_is_replaced_and_its_commits_rescued(repo, children):
    (repo.root / "local.txt").write_text("local\n", encoding="utf-8")
    git(repo.root, "add", ".")
    git(repo.root, "commit", "-q", "-m", "local")
    local = repo.head()
    new = repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    assert repo.head() == new
    rescued = git(repo.root, "for-each-ref", "--format=%(objectname)", "refs/janitor/rescue/")
    assert local in rescued.split()


def test_a_checkout_on_another_branch_returns_to_the_channel_saving_its_commits(repo, children):
    git(repo.root, "switch", "-q", "-c", "experimento")
    (repo.root / "exp.txt").write_text("x\n", encoding="utf-8")
    git(repo.root, "add", ".")
    git(repo.root, "commit", "-q", "-m", "exp")
    mine = repo.head()
    new = repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    assert repo.branch() == f"refs/heads/{BRANCH}"
    assert repo.head() == new
    rescued = git(repo.root, "for-each-ref", "--format=%(objectname)", "refs/janitor/rescue/")
    assert mine in rescued.split()


def test_nothing_released_is_a_success_that_changes_nothing(env, monkeypatch, capsys):
    base, home = env
    made = Repo(base)
    # Origin only has another branch: the channel was never published.
    git(base, "--git-dir", str(made.origin), "branch", "-m", BRANCH, "main")
    git(made.root, "update-ref", "-d", f"refs/remotes/origin/{BRANCH}")
    monkeypatch.setattr(juc, "PROJECT_ROOT", made.root)
    fake = FakeChildren(made, home)
    monkeypatch.setattr(juc, "_run_child", fake)

    assert update() == 0

    assert fake.calls == []
    assert juc._NO_RELEASE_MESSAGE in capsys.readouterr().out


@pytest.mark.parametrize("flag", sorted(juc._UNSUPPORTED_FLAGS))
def test_upstream_modes_are_refused_with_2_before_touching_anything(repo, children, flag, capsys):
    repo.publish("new.txt", "nuevo\n", "two")
    before = repo.head()
    args = juc.parse_update_args([])
    setattr(args, flag, "x" if flag in ("install_id", "channel", "set_channel") else True)

    assert juc.run_janitor_update(args) == 2

    assert repo.head() == before and children.calls == []
    assert juc._UNSUPPORTED_FLAGS[flag] in capsys.readouterr().out


def test_check_reports_without_locking_or_moving(repo, children, capsys):
    repo.publish("new.txt", "nuevo\n", "two")
    before = repo.head()

    assert update("--check") == 0

    assert repo.head() == before and children.calls == []
    assert "Hay una versión nueva" in capsys.readouterr().out


def test_fetch_failure_changes_nothing(repo, children, capsys):
    git(repo.root, "remote", "set-url", "origin", str(repo.base / "no-existe.git"))

    assert update() == 1

    assert children.calls == []
    assert "No se pudo descargar" in capsys.readouterr().out


def test_the_early_intercept_never_imports_the_engine_cli(repo, env):
    """``janitor update`` through the launcher's intercept: the parent never imports
    ``hermes_cli.main`` or ``hermes_cli.update_cmd`` (those are new code after the pull)."""
    base, _home = env
    repo.publish("new.txt", "nuevo\n", "two")
    probe = textwrap.dedent(f"""
        import sys
        sys.argv = ["janitor", "update"]
        import janitor.update_core as core
        from pathlib import Path
        core.PROJECT_ROOT = Path({str(repo.root)!r})
        launch = {{"python": sys.executable, "env": {{"X": "1"}}}}
        def fake(step, root, payload, *, python=None, env=None):
            if step in ("state", "sync"):
                return {{"ok": True, "selection": "g", **launch}}
            return {{"ok": True, "selection": "g", "token": None, "warnings": [],
                    "down": [], "stale": [], "notices": []}}
        core._run_child = fake
        try:
            import janitor.cli
        except SystemExit as exc:
            code = exc.code
        loaded = sorted(m for m in ("hermes_cli.main", "hermes_cli.update_cmd") if m in sys.modules)
        print("RESULT", code, ",".join(loaded) or "-")
    """)
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                            env={**os.environ, "HOME": str(base / "home")}, timeout=120, check=False)
    line = [ln for ln in result.stdout.splitlines() if ln.startswith("RESULT")]
    assert line, (result.stdout, result.stderr)
    assert line[0] == "RESULT 0 -", (result.stdout, result.stderr)
    assert repo.head() == git(repo.seed, "rev-parse", "HEAD")


def test_parse_rejects_an_abbreviated_commit():
    with pytest.raises(SystemExit) as exc:
        juc.parse_update_args(["--commit", "abc123"])
    assert exc.value.code == 2


def test_run_core_rejects_a_malformed_commit_from_the_patched_entry(repo, children):
    args = argparse.Namespace(check=False, gateway=False, backup=False, no_backup=False, branch=None,
                              yes=True, keep_stash=False, commit="HEAD~1", no_gateway_restart=False)
    assert juc.run_janitor_update(args) == 2
    assert children.calls == []
