"""``janitor update`` never loses the user's work and never gets stuck (review F10-52).

Real git, the real core and lock; only the child processes are simulated
(``tests/janitor/update_harness.py``). The invariant every test here defends: before any
``reset --hard`` or checkout to another commit the tree is clean or saved in a stash with
a stable ref recorded in the transaction, and a stash is dropped only once every saved
change is back on disk. And a pending rollback never blocks the update for good.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import janitor.update_core as juc
from tests.janitor.update_harness import BRANCH, git, update


def _recoverable(repo, text: str) -> bool:
    """``text`` is on disk in the checkout, or in a saved stash the user can apply."""
    for path in repo.root.rglob("*"):
        if ".git" not in path.parts and path.is_file() and text in path.read_text(encoding="utf-8", errors="replace"):
            return True
    shas = set(git(repo.root, "stash", "list", "--format=%H", check=False).split())
    shas |= set(git(repo.root, "for-each-ref", "--format=%(objectname)", "refs/janitor/update-stash/").split())
    return any(text in git(repo.root, "stash", "show", "--include-untracked", "-p", sha, check=False) for sha in shas)


def _wrap(children, monkeypatch, before):
    """Run ``before(step)`` ahead of each simulated child."""
    real = children.__call__

    def wrapped(step, root, payload, **kw):
        before(step)
        return real(step, root, payload, **kw)

    monkeypatch.setattr(juc, "_run_child", wrapped)


# -- 1: a pending rollback always resolves -----------------------------------------


def test_a_detached_engine_cancelled_before_attaching_ends_on_the_branch_and_updates_next(repo, children):
    git(repo.root, "checkout", "-q", "--detach", "HEAD")
    new = repo.publish("tracked.txt", "v2\n", "two")
    children.interrupt_at = "prepare"

    assert update() == 130

    assert repo.transaction() is None
    assert repo.branch() == f"refs/heads/{BRANCH}" and repo.head() == repo.first
    assert update() == 0
    assert repo.head() == new


def test_an_engine_on_another_branch_with_a_failed_pause_ends_on_the_channel(repo, children):
    git(repo.root, "switch", "-q", "-c", "experimento")
    (repo.root / "exp.txt").write_text("x\n", encoding="utf-8")
    git(repo.root, "add", ".")
    git(repo.root, "commit", "-q", "-m", "exp")
    mine = repo.head()
    new = repo.publish("tracked.txt", "v2\n", "two")
    children.fail["prepare"] = True

    assert update() == 1

    assert repo.transaction() is None
    assert repo.branch() == f"refs/heads/{BRANCH}" and repo.head() == mine
    children.fail.clear()
    assert update() == 0
    assert repo.head() == new
    rescued = git(repo.root, "for-each-ref", "--format=%(objectname)", "refs/janitor/rescue/").split()
    assert mine in rescued


def test_an_unknown_previous_selection_never_makes_the_rollback_permanent(repo, children, monkeypatch, capsys):
    real = children.__call__

    def state_unknown(step, root, payload, **kw):
        result = real(step, root, payload, **kw)
        if step == "state":
            return {**result, "selection": None, "selection_error": "registro ilegible"}
        return result

    monkeypatch.setattr(juc, "_run_child", state_unknown)
    new = repo.publish("tracked.txt", "v2\n", "two")
    children.fail["sync"] = True  # no network for PM, not even for the rollback's sync

    assert update() == 1
    assert repo.transaction()["phase"] == "rollback_pending"

    children.fail.clear()  # the network is back
    capsys.readouterr()
    assert update() == 0
    assert repo.head() == new and repo.transaction() is None
    assert "no se pudo comprobar que su entorno" in capsys.readouterr().out


def test_an_old_version_that_no_longer_starts_does_not_block_the_new_one(repo, children):
    pre = repo.head()
    new = repo.publish("tracked.txt", "v2\n", "two")
    children.fail["probe"] = True

    assert update() == 1
    assert repo.transaction()["phase"] == "rollback_pending"

    children.fail["probe"] = lambda head: head == pre  # the new version starts now; the old one never will
    assert update() == 0
    assert repo.head() == new and repo.transaction() is None


# -- 2, 3, 4, 6: the user's changes ------------------------------------------------


def test_edits_made_after_a_failed_run_survive_a_conflicting_carried_stash(repo, children):
    (repo.root / "tracked.txt").write_text("local-1\n", encoding="utf-8")
    repo.publish("tracked.txt", "v2\n", "two")
    children.fail["finish"] = True
    assert update() == 1
    (repo.root / "tracked.txt").write_text("edicion-valiosa\n", encoding="utf-8")
    children.fail.clear()

    assert update() == 1  # the carried stash conflicts: kept, reported

    assert _recoverable(repo, "edicion-valiosa")
    assert _recoverable(repo, "local-1")


def test_a_second_stash_that_conflicts_never_loses_the_first(repo, children):
    (repo.root / "tracked.txt").write_text("local-1\n", encoding="utf-8")
    repo.publish("other.txt", "o2\n", "add other")
    repo.publish("tracked.txt", "v2\n", "two")
    children.fail["finish"] = True
    assert update() == 1
    (repo.root / "other.txt").write_text("segunda-edicion\n", encoding="utf-8")
    repo.publish("tracked.txt", "v3\n", "three")
    children.fail.clear()

    update()

    assert _recoverable(repo, "segunda-edicion")
    assert _recoverable(repo, "local-1")


def test_edits_after_a_run_killed_mid_move_are_saved_before_the_rollback(repo, children, monkeypatch):
    repo.publish("tracked.txt", "v2\n", "two")

    class Killed(BaseException):
        pass

    def die(step):
        if step == "sync":
            raise Killed

    real = juc._run_child
    _wrap(children, monkeypatch, die)
    with pytest.raises(Killed):
        update()
    monkeypatch.setattr(juc, "_run_child", real)
    assert repo.transaction()["phase"] == "syncing"
    (repo.root / "tracked.txt").write_text("edicion-tras-el-fallo\n", encoding="utf-8")

    update()

    assert _recoverable(repo, "edicion-tras-el-fallo")


def test_a_rollback_that_cannot_reapply_the_changes_does_not_say_as_it_was(repo, children, monkeypatch, capsys):
    (repo.root / "tracked.txt").write_text("mi-cambio\n", encoding="utf-8")
    new = repo.publish("tracked.txt", "v2\n", "two")

    def edit_then_fail(step):
        if step == "sync" and repo.head() == new:
            (repo.root / "tracked.txt").write_text("cambio-durante\n", encoding="utf-8")
            children.fail["sync"] = lambda head: head == new

    _wrap(children, monkeypatch, edit_then_fail)

    assert update() == 1

    out = capsys.readouterr().out
    assert juc._ROLLED_BACK_VERIFIED not in out
    assert "git stash apply" in out
    assert _recoverable(repo, "mi-cambio") and _recoverable(repo, "cambio-durante")
    assert repo.transaction()["phase"] == "rollback_pending"


def test_a_clean_rollback_puts_the_users_changes_back(repo, children, capsys):
    pre = repo.head()
    (repo.root / "tracked.txt").write_text("mi-cambio\n", encoding="utf-8")
    (repo.root / "suelto.txt").write_text("nuevo\n", encoding="utf-8")
    new = repo.publish("tracked.txt", "v2\n", "two")
    children.fail["sync"] = lambda head: head == new

    assert update() == 1

    assert repo.head() == pre
    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "mi-cambio\n"
    assert (repo.root / "suelto.txt").exists()
    assert git(repo.root, "stash", "list") == ""
    assert juc._ROLLED_BACK_VERIFIED in capsys.readouterr().out


# -- 5: the parent never imports what the pull brought ------------------------------


def test_the_success_line_reads_the_version_without_importing_new_code(repo, children, monkeypatch, capsys):
    repo.publish("pyproject.toml", '[project]\nname = "x"\nversion = "1.2.3+janitor.4"\n', "version")
    monkeypatch.setitem(sys.modules, "janitor.version", None)  # importing it now raises

    assert update() == 0

    assert f"{juc._SUCCESS_LINE} a la versión 1.2.3-janitor.4." in capsys.readouterr().out


# -- 7: every way out of the run resumes the gateways --------------------------------


def test_an_unexpected_error_rolls_back_and_resumes_the_gateways(repo, children, monkeypatch):
    pre = repo.head()
    new = repo.publish("tracked.txt", "v2\n", "two")

    def boom(step):
        if step == "probe" and repo.head() == new:
            raise RuntimeError("fallo imprevisto")

    _wrap(children, monkeypatch, boom)

    assert update() == 1

    assert repo.head() == pre and children.gateway_running
    assert repo.transaction() is None


def test_a_second_cancel_during_the_rollback_still_resumes_the_gateways(repo, children, monkeypatch):
    new = repo.publish("tracked.txt", "v2\n", "two")
    cancels = {"left": 2}

    def cancel(step):
        if step == "sync" and cancels["left"]:
            cancels["left"] -= 1
            raise KeyboardInterrupt

    _wrap(children, monkeypatch, cancel)

    assert update() == 130

    assert children.gateway_running
    assert repo.transaction() is not None  # the unfinished rollback stays recorded
    monkeypatch.setattr(juc, "_run_child", children)
    assert update() == 0 and repo.head() == new


_SIGNAL_RUN = textwrap.dedent("""
    import os, signal, sys
    from pathlib import Path
    import janitor.update_core as juc
    from tests.janitor.update_harness import FakeChildren, git, update

    class Checkout:
        root = Path(sys.argv[1])
        def head(self):
            return git(self.root, "rev-parse", "HEAD")

    home = Path(sys.argv[2])
    juc.PROJECT_ROOT = Checkout.root
    juc.get_hermes_home = lambda: home
    fake = FakeChildren(Checkout(), home)
    sent = []

    def child(step, root, payload, **kw):
        if step == "sync" and not sent:
            sent.append(step)
            os.kill(os.getpid(), getattr(signal, sys.argv[3]))
        return fake(step, root, payload, **kw)

    juc._run_child = child
    code = update()
    print("RESULT", code, fake.gateway_running, flush=True)
""")


@pytest.mark.platforms("posix")
@pytest.mark.live_system_guard_bypass  # the child updates the test's throwaway clone, never this checkout
@pytest.mark.parametrize("signame", ["SIGTERM", "SIGHUP"])
def test_a_termination_signal_is_an_orderly_cancellation(repo, env, signame):
    _base, home = env
    pre = repo.head()
    repo.publish("tracked.txt", "v2\n", "two")

    result = subprocess.run(
        [sys.executable, "-c", _SIGNAL_RUN, str(repo.root), str(home), signame],
        capture_output=True, text=True, timeout=120, check=False, cwd=str(juc.REPO_ROOT),
        env={**os.environ, "HERMES_HOME": str(home)},
    )

    assert "RESULT 130 True" in result.stdout, (result.returncode, result.stdout, result.stderr)
    assert repo.head() == pre and repo.transaction() is None


# -- round 2 (review F10-52) ------------------------------------------------------------


def test_untracked_files_hidden_by_the_users_git_config_are_never_deleted(repo, children, env):
    """U1: with `status.showUntrackedFiles=no` (and a global excludes file) an untracked file
    is still saved before anything moves, and a re-apply that fails never deletes it."""
    base, _home = env
    excludes = base / "excludes"
    excludes.write_text("oculto-global.txt\n", encoding="utf-8")
    (base / "gitconfig").write_text(
        f"[status]\n\tshowUntrackedFiles = no\n[core]\n\texcludesFile = {excludes.as_posix()}\n", encoding="utf-8")
    (repo.root / "tracked.txt").write_text("local-1\n", encoding="utf-8")
    repo.publish("tracked.txt", "v2\n", "two")
    children.fail["finish"] = True
    assert update() == 1
    (repo.root / "mis-notas.txt").write_text("no lo pierdas\n", encoding="utf-8")
    (repo.root / "oculto-global.txt").write_text("tampoco esto\n", encoding="utf-8")
    children.fail.clear()

    update()

    assert _recoverable(repo, "no lo pierdas")
    assert _recoverable(repo, "tampoco esto")
    assert _recoverable(repo, "local-1")


def test_an_ignored_local_file_survives_every_path(repo, children):
    """An ignored `.env` inside the checkout is never saved, moved or deleted by the flow."""
    repo.publish(".gitignore", ".env\n", "ignore")
    git(repo.root, "pull", "-q", "--ff-only")
    (repo.root / ".env").write_text("SECRETO=1\n", encoding="utf-8")
    (repo.root / "tracked.txt").write_text("local-1\n", encoding="utf-8")
    new = repo.publish("tracked.txt", "v2\n", "two")
    children.fail["finish"] = True
    assert update() == 1                          # committed, the stash conflicts later
    (repo.root / "tracked.txt").write_text("otra\n", encoding="utf-8")
    children.fail = {"sync": lambda head: head != new}
    repo.publish("tracked.txt", "v3\n", "three")
    update()                                      # moves, fails, rolls back, re-applies

    assert (repo.root / ".env").read_text(encoding="utf-8") == "SECRETO=1\n"


def _killed_with_a_stale_index_lock(repo, children, monkeypatch, capsys) -> None:
    """A run killed after the move, leaving `.git/index.lock` behind (older than any later run)."""

    class Killed(BaseException):
        pass

    def die(step):
        if step == "sync":
            lock = repo.root / ".git" / "index.lock"
            lock.write_text("", encoding="utf-8")
            os.utime(lock, (1, 1))
            raise Killed

    real = juc._run_child
    _wrap(children, monkeypatch, die)
    with pytest.raises(Killed):
        update()
    monkeypatch.setattr(juc, "_run_child", real)
    capsys.readouterr()


@pytest.mark.platforms("linux")  # whether a git still works on the checkout is read from /proc
def test_a_stale_index_lock_is_removed_and_the_update_goes_on(repo, children, monkeypatch, capsys):
    """L1: a run killed after the move left `.git/index.lock`; the next run removes it (no
    git is running on the checkout and it predates the run) and completes."""
    new = repo.publish("tracked.txt", "v2\n", "two")
    _killed_with_a_stale_index_lock(repo, children, monkeypatch, capsys)

    assert update() == 0

    assert repo.head() == new and not (repo.root / ".git" / "index.lock").exists()
    assert "index.lock" in capsys.readouterr().out


@pytest.mark.platforms("macos", "windows")
def test_without_proc_a_stale_index_lock_is_kept_and_named(repo, children, monkeypatch, capsys):
    """L1 where no /proc tells whether a git still works on the checkout: the lock is never
    removed on a guess; the run stops (exit 1) naming the file and what to do."""
    repo.publish("tracked.txt", "v2\n", "two")
    _killed_with_a_stale_index_lock(repo, children, monkeypatch, capsys)

    assert update() == 1

    lock = repo.root / ".git" / "index.lock"
    out = capsys.readouterr().out
    assert lock.exists() and "index.lock" in out and "borra ese archivo" in out


def test_a_cleanup_step_that_hangs_is_cut_after_its_time_limit(tmp_path, env):
    root = tmp_path / "colgado"
    (root / "janitor").mkdir(parents=True)
    (root / "janitor" / "update_child.py").write_text("import threading\nthreading.Event().wait()\n",
                                                       encoding="utf-8")

    result = juc._run_child("sync", root, {}, timeout=1)

    assert result["ok"] is False and "tardó más de 1 s" in result["error"]


@pytest.mark.platforms("posix")
def test_children_started_during_the_cleanup_keep_the_default_signals():
    probe = ("import signal; print(signal.getsignal(signal.SIGTERM) == signal.SIG_DFL, "
             "signal.getsignal(signal.SIGHUP) == signal.SIG_DFL, "
             "signal.getsignal(signal.SIGINT) is signal.default_int_handler)")
    with juc._Shielded():
        shielded = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True)
    restore = juc._ignore_hangup(True)
    try:
        detached = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True)
    finally:
        restore()

    assert shielded.stdout.split() == ["True", "True", "True"]
    assert detached.stdout.split() == ["True", "True", "True"]


def test_gateways_a_verified_rollback_could_not_resume_stay_recorded(repo, children, capsys):
    """#7: the code is back, but the paused gateways did not come back: their token is kept,
    the exact command is shown, and the next run resumes them."""
    pre = repo.head()
    new = repo.publish("tracked.txt", "v2\n", "two")
    children.fail["sync"] = lambda head: head == new
    children.fail["resume"] = True

    assert update() == 1

    tx = repo.transaction()
    assert repo.head() == pre
    assert tx["phase"] == "resume_pending" and tx["gateway"]["platform"] == "posix"
    assert "janitor gateway start" in capsys.readouterr().out

    children.fail.clear()
    children.gateway_running = False
    assert update() == 0
    assert children.gateway_running and repo.transaction() is None


_SLOW_GIT_RUN = textwrap.dedent("""
    import sys
    from pathlib import Path
    import janitor.update_core as juc
    from tests.janitor.update_harness import FakeChildren, git, update

    class Checkout:
        root = Path(sys.argv[1])
        def head(self):
            return git(self.root, "rev-parse", "HEAD")

    home = Path(sys.argv[2])
    juc.PROJECT_ROOT = Checkout.root
    juc.get_hermes_home = lambda: home
    juc._run_child = FakeChildren(Checkout(), home)
    code = update()
    Path(sys.argv[3]).write_text(str(code), encoding="utf-8")
""")


@pytest.mark.platforms("linux")
@pytest.mark.live_system_guard_bypass  # the child updates the test's throwaway clone, never this checkout
def test_a_sigterm_while_git_writes_the_checkout_waits_for_git(repo, env, tmp_path):
    """L1 cause: SIGTERM while a real `git merge` checks files out (a smudge filter that
    takes seconds, holding index.lock). The cancellation waits for git; nothing is left locked."""
    from tests.waiting import wait_until

    _base, home = env
    pre = repo.head()
    started = tmp_path / "smudge-started"
    git(repo.root, "config", "filter.lento.smudge", f"sh -c 'touch {started}; sleep 3; cat'")
    git(repo.root, "config", "filter.lento.clean", "cat")
    repo.publish(".gitattributes", "*.lento filter=lento\n", "attrs")
    git(repo.root, "pull", "-q", "--ff-only")
    pre = repo.head()
    repo.publish("archivo.lento", "contenido\n", "slow")
    result = tmp_path / "result"

    proc = subprocess.Popen(
        [sys.executable, "-c", _SLOW_GIT_RUN, str(repo.root), str(home), str(result)],
        cwd=str(juc.REPO_ROOT), env={**os.environ, "HERMES_HOME": str(home)},
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    try:
        wait_until(started.exists, timeout=60, what="git to start writing the checkout")
        os.kill(proc.pid, signal.SIGTERM)
        _out, err = proc.communicate(timeout=120)
    finally:
        if proc.poll() is None:
            proc.kill()

    assert result.read_text(encoding="utf-8") == "130", err
    assert not (repo.root / ".git" / "index.lock").exists()
    assert repo.head() == pre and repo.transaction() is None


_HANGUP_RUN = textwrap.dedent("""
    import sys, threading
    from pathlib import Path
    import janitor.update_core as juc
    from tests.janitor.update_harness import FakeChildren, git, update

    class Checkout:
        root = Path(sys.argv[1])
        def head(self):
            return git(self.root, "rev-parse", "HEAD")

    home, marker, closed, result = (Path(a) for a in sys.argv[2:6])
    juc.PROJECT_ROOT = Checkout.root
    juc.get_hermes_home = lambda: home
    fake = FakeChildren(Checkout(), home)

    def child(step, root, payload, **kw):
        if step == "sync" and not marker.exists():
            marker.write_text("", encoding="utf-8")
            pause = threading.Event()
            while not closed.exists():
                pause.wait(0.05)
            pause.wait(5)  # the SIGHUP arrives here
        return fake(step, root, payload, **kw)

    juc._run_child = child
    code = update()
    result.write_text(f"{code} {fake.gateway_running}", encoding="utf-8")
""")


@pytest.mark.platforms("linux")
@pytest.mark.live_system_guard_bypass  # the child updates the test's throwaway clone, never this checkout
def test_a_hangup_with_the_terminal_gone_still_rolls_back(repo, env, tmp_path):
    """#4: the terminal closes (writes fail with EIO) and SIGHUP arrives: the rollback runs
    and the rest of the output goes to the update log."""
    import pty

    from tests.waiting import wait_until

    _base, home = env
    pre = repo.head()
    repo.publish("tracked.txt", "v2\n", "two")
    marker, closed, result = tmp_path / "sync", tmp_path / "closed", tmp_path / "result"
    master, slave = pty.openpty()
    proc = subprocess.Popen(
        [sys.executable, "-c", _HANGUP_RUN, str(repo.root), str(home), str(marker), str(closed), str(result)],
        cwd=str(juc.REPO_ROOT), env={**os.environ, "HERMES_HOME": str(home)},
        stdin=subprocess.DEVNULL, stdout=slave, stderr=subprocess.DEVNULL,
    )
    os.close(slave)
    try:
        wait_until(marker.exists, timeout=60, what="the update to reach the sync step")
        os.close(master)  # the terminal is gone: every write now fails with EIO
        closed.write_text("", encoding="utf-8")
        os.kill(proc.pid, signal.SIGHUP)
        proc.wait(timeout=120)
    finally:
        if proc.poll() is None:
            proc.kill()

    assert result.read_text(encoding="utf-8") == "130 True"
    assert repo.head() == pre and repo.transaction() is None
    assert "Actualización cancelada" in (home / "logs" / "janitor-update.log").read_text(encoding="utf-8")


def _fake_proc(base, processes: dict) -> object:
    """A ``/proc`` stand-in: ``{pid: (comm, cwd or None)}``; a None cwd is a process that
    exited between reading its name and its directory (its ``cwd`` link is gone)."""
    proc = base / "proc"
    for pid, (comm, cwd) in processes.items():
        entry = proc / str(pid)
        entry.mkdir(parents=True)
        (entry / "comm").write_text(comm + "\n", encoding="utf-8")
        if cwd is not None:
            (entry / "cwd").symlink_to(cwd)
    return proc


@pytest.mark.platforms("posix")
def test_a_git_of_another_repository_that_exits_mid_scan_is_not_a_doubt(repo, tmp_path):
    """The stale-lock check must not turn every git that ends while it looks (another
    repository, another program) into "cannot know": it would keep the lock for ever."""
    elsewhere = tmp_path / "otro-repo"
    elsewhere.mkdir()
    proc = _fake_proc(tmp_path, {10: ("git", elsewhere), 11: ("git", None), 12: ("bash", repo.root)})

    assert juc._git_running_on(repo.root, proc) is False


@pytest.mark.platforms("posix")
def test_a_git_working_in_the_checkout_or_its_git_dir_is_seen(repo, tmp_path):
    proc = _fake_proc(tmp_path / "a", {20: ("git", repo.root / "sub")})
    (repo.root / "sub").mkdir()
    assert juc._git_running_on(repo.root, proc) is True
    proc = _fake_proc(tmp_path / "b", {21: ("git-remote-ht", repo.root / ".git")})
    assert juc._git_running_on(repo.root, proc) is True


# -- round 3 (review F10-52) ------------------------------------------------------------


def test_a_file_the_user_ignores_globally_stays_in_the_checkout(repo, children, env):
    """(1) `.envrc` in the user's global gitignore is not a local change: it is never
    stashed away, so `--keep-stash` (what the app always passes) cannot take it off disk."""
    base, _home = env
    excludes = base / "excludes"
    excludes.write_text(".envrc\n.idea/\n", encoding="utf-8")
    (base / "gitconfig").write_text(f"[core]\n\texcludesFile = {excludes.as_posix()}\n", encoding="utf-8")
    (repo.root / ".envrc").write_text("export X=1\n", encoding="utf-8")
    (repo.root / ".idea").mkdir()
    (repo.root / ".idea" / "workspace.xml").write_text("<x/>\n", encoding="utf-8")
    (repo.root / "tracked.txt").write_text("mi cambio\n", encoding="utf-8")
    new = repo.publish("new.txt", "nuevo\n", "two")

    assert update("--keep-stash") == 0

    assert repo.head() == new
    assert (repo.root / ".envrc").read_text(encoding="utf-8") == "export X=1\n"
    assert (repo.root / ".idea" / "workspace.xml").exists()
    assert _recoverable(repo, "mi cambio")


def test_only_gits_that_write_the_checkout_defer_a_cancellation(repo, monkeypatch):
    """(3) Reads are always cancellable; a move downloads what it needs before the
    uncancellable section, so a hung network never holds a cancellation."""
    from hermes_cli import update_custody

    seen: list = []
    real_run_git, real_prefetch = update_custody.run_git, update_custody._prefetch_for_move

    def run_git(git_cmd, args, **kw):
        seen.append(("git", args[0], juc._DEFER["depth"]))
        return real_run_git(git_cmd, args, **kw)

    def prefetch(git_cmd, args, kwargs):
        seen.append(("prefetch", args[0], juc._DEFER["depth"]))
        return real_prefetch(git_cmd, args, kwargs)

    monkeypatch.setattr(update_custody, "run_git", run_git)
    monkeypatch.setattr(update_custody, "_prefetch_for_move", prefetch)

    juc._git(repo.root, "rev-parse", "HEAD")
    juc._git(repo.root, "merge", "--ff-only", "HEAD")

    assert ("git", "rev-parse", 0) in seen
    assert ("prefetch", "merge", 0) in seen and ("git", "merge", 1) in seen


@pytest.mark.platforms("posix")
def test_a_deferred_cancellation_has_a_time_limit(monkeypatch):
    import threading
    import time

    monkeypatch.setattr(juc, "_DEFER_LIMIT", 0.3)
    started = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        with juc._CancellationSignals(False), juc._Uncancellable():
            os.kill(os.getpid(), signal.SIGTERM)
            threading.Event().wait(5)  # a git that never ends
    assert time.monotonic() - started < 4


def test_a_cancel_during_a_failing_stash_still_exits_130(repo, children, monkeypatch):
    """(4) Ctrl-C reaches git too, so the `stash push` it lands on fails: the pending
    cancellation wins (130, rolled back), and the user's change is still there."""
    from hermes_cli import update_custody

    pre = repo.head()
    (repo.root / "tracked.txt").write_text("mi cambio\n", encoding="utf-8")
    repo.publish("new.txt", "nuevo\n", "two")
    real = update_custody.run_git

    fired: list = []

    def run_git(git_cmd, args, **kw):
        if list(args[:2]) == ["stash", "push"] and not fired:
            fired.append(True)
            # raise_signal, not os.kill: on Windows os.kill(pid, SIGINT) terminates the
            # process instead of delivering the signal to its handler.
            signal.raise_signal(signal.SIGINT)
            if kw.get("check"):
                raise subprocess.CalledProcessError(130, ["git", *args])
            return subprocess.CompletedProcess(["git", *args], 130, "", "")
        return real(git_cmd, args, **kw)

    monkeypatch.setattr(update_custody, "run_git", run_git)

    assert update() == 130

    assert repo.head() == pre and children.gateway_running
    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "mi cambio\n"


@pytest.mark.platforms("linux")
def test_a_step_past_its_time_limit_is_killed_with_everything_it_started(tmp_path, env):
    """Residual: the step's own children die with it (process group)."""
    from tests.waiting import wait_until

    pid_file = tmp_path / "grandchild.pid"
    root = tmp_path / "colgado"
    (root / "janitor").mkdir(parents=True)
    (root / "janitor" / "update_child.py").write_text(
        "import subprocess, sys, threading\n"
        "child = subprocess.Popen(['sleep', '300'])\n"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "threading.Event().wait()\n",
        encoding="utf-8",
    )

    result = juc._run_child("sync", root, {}, timeout=2)

    assert result["ok"] is False
    grandchild = int(pid_file.read_text(encoding="utf-8"))
    wait_until(lambda: not Path(f"/proc/{grandchild}").exists()
               or "Z" in Path(f"/proc/{grandchild}/stat").read_text().split()[2],
               timeout=10, what="the step's own child to die with it")


# -- round 4 (review F10-52, X2): ignored files a move would overwrite ---------------------


def _set_aside(repo, text: str) -> bool:
    """``text`` is in a file the update moved to its rescue folder under the git dir."""
    rescue = repo.root / ".git" / "janitor-rescue"
    return rescue.is_dir() and any(
        p.is_file() and text in p.read_text(encoding="utf-8", errors="replace") for p in rescue.rglob("*"))


def _global_ignore(env, *patterns: str) -> None:
    base, _home = env
    excludes = base / "excludes"
    excludes.write_text("".join(f"{p}\n" for p in patterns), encoding="utf-8")
    (base / "gitconfig").write_text(f"[core]\n\texcludesFile = {excludes.as_posix()}\n", encoding="utf-8")


def test_a_globally_ignored_file_the_new_version_starts_tracking_is_set_aside(repo, children, env, capsys):
    _global_ignore(env, ".envrc")
    (repo.root / ".envrc").write_text("export SECRETO=1\n", encoding="utf-8")
    new = repo.publish(".envrc", "# el del proyecto\n", "track .envrc")

    assert update("--keep-stash") == 0

    assert repo.head() == new
    assert (repo.root / ".envrc").read_text(encoding="utf-8") == "# el del proyecto\n"
    assert _set_aside(repo, "SECRETO=1")
    assert ".envrc" in capsys.readouterr().out


def test_a_file_ignored_by_the_repository_is_set_aside_too(repo, children):
    repo.publish(".gitignore", "config.local\n", "ignore")
    git(repo.root, "pull", "-q", "--ff-only")
    (repo.root / "config.local").write_text("clave=mia\n", encoding="utf-8")
    repo.publish("config.local", "clave=del-proyecto\n", "track it")

    assert update() == 0

    assert _set_aside(repo, "clave=mia")


def test_a_rollback_puts_a_set_aside_ignored_file_back(repo, children, env):
    _global_ignore(env, ".envrc")
    pre = repo.head()
    (repo.root / ".envrc").write_text("export SECRETO=1\n", encoding="utf-8")
    new = repo.publish(".envrc", "# el del proyecto\n", "track .envrc")
    children.fail["sync"] = lambda head: head == new

    assert update() == 1

    assert repo.head() == pre
    assert (repo.root / ".envrc").read_text(encoding="utf-8") == "export SECRETO=1\n"


def test_an_ignored_directory_where_the_new_version_puts_a_file_is_set_aside(repo, children, env):
    _global_ignore(env, "cache/")
    (repo.root / "cache").mkdir()
    (repo.root / "cache" / "datos.bin").write_text("datos-del-usuario\n", encoding="utf-8")
    new = repo.publish("cache", "ahora es un archivo\n", "cache file")

    assert update() == 0

    assert repo.head() == new
    assert (repo.root / "cache").read_text(encoding="utf-8") == "ahora es un archivo\n"
    assert _set_aside(repo, "datos-del-usuario")
