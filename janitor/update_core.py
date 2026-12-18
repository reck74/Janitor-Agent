"""Janitor update core: the one update flow behind both ``janitor update`` entry points.

Both the early intercept in ``janitor/cli.py`` (through ``janitor/update_bootstrap.py``)
and the monkey-patched ``cmd_update`` delegate to :func:`run_janitor_update`
(directive #13). This module is the parent process (P0): git, the update lock, the
release channel and every line the user reads, in Spanish. It imports only the
standard library, ``janitor.home``/``janitor.release_channel`` and, from upstream,
``hermes_cli.update_lock`` and ``hermes_cli.update_custody``, both before the checkout
moves: it never runs code the pull brings. Everything that needs the engine's own code runs in
``janitor/update_child.py``, one child process per step, from the tree on disk.

The sequence:

 1. Refuse upstream modes the flow does not implement (exit 2). ``--check`` only fetches.
 2. Take the update lock with the checkout lock (``UpdateLock(install_root=root)``); a
    module that cannot be imported degrades to an unlocked update (directive #13).
 3. Resolve the transaction a previous run left (``<git dir>/janitor-update-transaction.json``):
    before its commit point it is rolled back; after it, its stash and paused gateways
    are carried into this run, which finishes what it left pending (fix forward).
 4. Fetch; a channel with nothing released is a success that changes nothing. ``--commit``
    must be a commit ``origin/<branch>`` contains; one HEAD is already past is never gone
    back to (the checkout is still attached to the branch).
 5. ``state`` child (previous version): selection, interpreter, ownership refusal. The
    transaction is written, then the ``prepare`` child takes the backup and pauses this
    install's gateways (only when the checkout will move).
 6. Autostash (only when moving), attach to the branch (``switch -C`` from HEAD, after
    saving under ``refs/janitor/rescue/`` any commit that would lose its last ref), then
    ``merge --ff-only`` to the target, or ``reset --hard`` to it.
 7. Syntax guard, ``sync`` child (PM generation of the new tree), ``probe`` child (the new
    version starts on that generation). Any failure rolls back: git to the previous
    commit, the previous generation re-selected, verified with a probe of the previous
    version; only then "tu instalación queda como estaba".
 8. Commit point. ``finish`` child: launchers, products, config, skill catalog, stamp. A
    failure exits 1 with the step pending for the next run.
 9. Stash restored (parked with ``--keep-stash``), gateways resumed and verified by the
    ``resume`` child, checkout verified on the branch. The exit code is left only now,
    after the restart (``.update_exit_code``: the chat's watcher with ``--gateway``, the
    app's updater in every mode); the commit point leaves ``.update_engine_committed``
    before it. A run refused by the lock leaves neither: they belong to the holder.

Exit codes: 0 updated, 1 failed, 2 refused before anything changed (another update holds
the lock, an unsupported request, or a ``--commit`` the channel never published; the
request's result file says which: ``locked``, ``unsupported``, ``not_published``), 130
cancelled.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Callable, Optional

from janitor.home import REPO_ROOT
from janitor.release_channel import RELEASE_BRANCH

#: The checkout this process updates (tests point it at a temporary clone).
PROJECT_ROOT: Path = REPO_ROOT

#: Files whose syntax error would keep the updated engine (or the updater) from starting.
#: Checked after the move with ``py_compile``; a missing file is skipped.
_JANITOR_CRITICAL_FILES = (
    "janitor/__init__.py",
    "janitor/home.py",
    "janitor/cli.py",
    "janitor/update_core.py",
    "janitor/update_child.py",
    "janitor/update_bootstrap.py",
    "janitor/version.py",
    "janitor/tips_es.py",
    "janitor/release_channel.py",
    "janitor_version.py",
    "hermes_bootstrap.py",
    "hermes_cli/main.py",
    "hermes_cli/update_lock.py",
    "pm/__init__.py",
    "pm/client.py",
)

#: Upstream ``hermes update`` options with no Janitor meaning. The patched ``cmd_update``
#: receives upstream's parsed namespace, so each is refused instead of becoming an update.
_UNSUPPORTED_FLAGS = {
    "plan": "--plan",
    "list_venv_holders": "--list-venv-holders",
    "switch_branch": "--switch-branch",
    "force": "--force",
    "force_venv": "--force-venv",
    "set_channel": "--set-channel",
    "install_id": "--install-id",
    "channel": "--channel",
}

_COMMIT_RE = re.compile(r"[0-9a-f]{40}")

# Mirrors hermes_cli.update_lock.UPDATE_EXIT_CONCURRENT for a tree where it cannot be imported.
_UPDATE_EXIT_CONCURRENT = 2

_TRANSACTION_NAME = "janitor-update-transaction.json"
_TRANSACTION_SCHEMA = 1
_COMMITTED = "committed"

#: Steps whose child must not repair or relaunch itself (``hermes_bootstrap.prepare_launch``).
_NO_SELF_REPAIR_STEPS = frozenset({"prepare", "probe", "finish"})

# Messages ------------------------------------------------------------------

_BROKEN_INSTALL_MESSAGE = (
    "✗ La instalación del motor está dañada (le falta su historial de versiones).\n"
    "  Reinstala Janitor desde la app."
)
_UP_TO_DATE_MESSAGE = "✓ Ya tienes la última versión."
_NO_RELEASE_MESSAGE = (
    "✓ Todavía no hay ninguna versión publicada a la que actualizar.\n"
    "  Tu instalación se queda como está."
)
_COMMIT_NOT_PUBLISHED_MESSAGE = (
    "✗ La versión pedida ({short}) no está publicada en '{branch}'.\n"
    "  No se cambió nada. Vuelve a comprobar si hay actualizaciones."
)
_COMMIT_OLDER_MESSAGE = (
    "✓ El motor ya está en una versión igual o más nueva que la pedida ({short}).\n"
    "  No se baja de versión."
)
_DETAIL_PREFIX = "Detalle técnico: "
_SUCCESS_LINE = "✓ Janitor actualizado"
_ROLLED_BACK_VERIFIED = "✗ No se instaló la versión nueva; tu instalación queda como estaba."

_FAILED_STEP_MESSAGES = {
    "python_deps": "✗ No se pudieron instalar las dependencias de Python de la versión nueva.",
    "probe": "✗ La versión nueva no arranca en este equipo.",
    "node_deps": "✗ Fallaron las dependencias de Node.js o la compilación de las interfaces.",
    "config_migration": "✗ Falló la migración de la configuración.",
    "launchers": "✗ No se pudieron preparar los lanzadores del motor.",
    "stamp": "✗ No se pudo registrar la versión instalada.",
    "gateway_restart": "✗ El motor se actualizó, pero hay gateways que no volvieron con el código nuevo.",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def get_hermes_home() -> Path:
    """The active home (``~/.janitor`` or a profile of it).

    ``hermes_constants`` first; a non-empty ``HERMES_HOME`` when it cannot be imported;
    never a guessed path: a write into the wrong directory would lose user work.
    """
    try:
        from hermes_constants import get_hermes_home as _home

        return Path(_home())
    except Exception:
        value = os.environ.get("HERMES_HOME", "").strip()
        if value:
            return Path(value)
        raise RuntimeError(
            "get_hermes_home failed: hermes_constants is not importable "
            "and HERMES_HOME env var is unset or empty"
        )


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


_STDOUT_BROKEN = False


def _say(*parts: object) -> None:
    """Every line the user reads. Never raises: once the terminal is gone (EIO after a
    hangup, a closed descriptor) the rest goes only to the update log."""
    global _STDOUT_BROKEN
    text = " ".join(str(part) for part in parts)
    if not _STDOUT_BROKEN:
        try:
            print(text, flush=True)
            return
        except (OSError, ValueError):
            _STDOUT_BROKEN = True
    try:
        log = _update_log()
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    except Exception:  # health: allow BLE001 -- the user's output must never stop the update
        pass


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


#: The only settings forced on every git of the flow, each for a reason; the user's own
#: configuration (and their global ignore file: an ignored `.envrc` or `.idea/` is not a
#: local change and is never stashed away) applies otherwise, the same for the checks and
#: the saves:
#: * ``status.showUntrackedFiles=all``: an untracked file a user setting hides would look
#:   like a clean tree and go unsaved before a reset (review F10-52, U1);
#: * ``core.hooksPath``: no hook of the user runs inside the update (a post-checkout hook
#:   that writes files would make the tree dirty half-way through a move);
#: * ``core.fsmonitor=false``: whether the tree is clean is asked to git itself, never to a
#:   file-system monitor daemon that may answer late.
_GIT_NEUTRAL = (
    "-c", "status.showUntrackedFiles=all",
    "-c", f"core.hooksPath={os.devnull}",
    "-c", "core.fsmonitor=false",
)


def _git_cmd() -> list[str]:
    base = ["git", *_GIT_NEUTRAL]
    if sys.platform == "win32":
        return [*base, "-c", "windows.appendAtomically=false"]
    return base


def _git(root: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    """Run git in ``root`` through upstream's custody runner (the lock fd only into local
    mutators, no detached gc, no hooks); plain ``subprocess`` when it cannot be imported."""
    kwargs: dict[str, Any] = dict(cwd=root, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace")
    try:
        from hermes_cli import update_custody
    except Exception:  # health: allow BLE001 -- an engine without update_custody (older tree) still runs git directly
        with _Uncancellable() if args[:1] in _WRITERS else contextlib.nullcontext():
            return subprocess.run(_git_cmd() + list(args), check=check, **kwargs)
    git_cmd = _git_cmd()
    if not update_custody.is_local_mutator(update_custody.git_argv(git_cmd, list(args))[1:]):
        return update_custody.run_git(git_cmd, list(args), check=check, **kwargs)  # reads: always cancellable
    # A git that writes the checkout or the index is never killed half-way by a cancellation
    # (it would leave index.lock behind): the cancellation waits for it, up to a limit. What
    # a move would download from a partial clone is fetched first, outside that section, so
    # a hung network never holds a cancellation; the runner's own prefetch then finds it local.
    update_custody._prefetch_for_move(git_cmd, list(args), dict(kwargs))
    with _Uncancellable():
        return update_custody.run_git(git_cmd, list(args), check=check, **kwargs)


#: First words of the git commands that write the checkout, for a tree without update_custody.
_WRITERS = frozenset({("reset",), ("merge",), ("switch",), ("checkout",), ("stash",), ("update-ref",),
                      ("branch",)})


def _git_ok(root: Path, *args: str) -> bool:
    return _git(root, *args).returncode == 0


def _git_out(root: Path, *args: str) -> Optional[str]:
    result = _git(root, *args)
    return result.stdout.strip() if result.returncode == 0 else None


def _head(root: Path) -> Optional[str]:
    return _git_out(root, "rev-parse", "HEAD")


def _symbolic_head(root: Path) -> Optional[str]:
    return _git_out(root, "symbolic-ref", "-q", "HEAD") or None


def _first_line(text: str) -> str:
    lines = (text or "").strip().splitlines()
    return lines[0] if lines else ""


def _git_dir(root: Path) -> Path:
    """The checkout's git directory, read from disk without running git (the launcher asks
    on every start, :func:`pending_transaction`): ``.git`` itself, or where a ``gitdir:``
    file (a worktree) points."""
    dot_git = root / ".git"
    if dot_git.is_file():
        try:
            text = dot_git.read_text(encoding="utf-8").strip()
        except OSError:
            return dot_git
        if text.startswith("gitdir:"):
            target = Path(text.removeprefix("gitdir:").strip())
            return target if target.is_absolute() else root / target
    return dot_git


# ---------------------------------------------------------------------------
# Channel and target
# ---------------------------------------------------------------------------


def _report_fetch_failure(stderr: str) -> None:
    """Explain a failed download in the user's terms; git's own text only when unclassified."""
    if "Could not resolve host" in stderr or "unable to access" in stderr:
        _say("✗ Sin conexión: no se llega al servidor de actualizaciones.")
        _say("  Revisa la red y vuelve a ejecutar `janitor update`.")
    elif "Authentication failed" in stderr or "could not read Username" in stderr:
        _say("✗ El servidor de actualizaciones rechazó la descarga (pide credenciales).")
        _say("  El motor apunta a un repositorio privado o equivocado: reinstala Janitor desde la app.")
    else:
        _say("✗ No se pudo descargar la versión nueva.")
        if stderr:
            _say(f"  {_DETAIL_PREFIX}{_first_line(stderr)}")
        _say("  Vuelve a ejecutar `janitor update`; si se repite, revisa la conexión.")


def _fetch(root: Path) -> bool:
    _say("→ Descargando la versión nueva...")
    result = _git(root, "fetch", "origin")
    if result.returncode == 0:
        return True
    _report_fetch_failure(result.stderr.strip())
    return False


def _channel_published(root: Path, branch: str) -> bool:
    """Whether ``origin/<branch>`` exists after the fetch; a single-branch clone asks for it
    by name once before concluding nothing was released."""
    ref = f"refs/remotes/origin/{branch}"
    if _git_ok(root, "rev-parse", "--verify", "--quiet", ref):
        return True
    _git(root, "fetch", "origin", f"+refs/heads/{branch}:{ref}")
    return _git_ok(root, "rev-parse", "--verify", "--quiet", ref)


def _commit_published(root: Path, branch: str, commit: str) -> bool:
    """Whether ``origin/<branch>`` contains ``commit`` (the app's signed manifest names it)."""
    ref = f"refs/remotes/origin/{branch}"

    def published() -> bool:
        return _git_ok(root, "cat-file", "-e", f"{commit}^{{commit}}") and _git_ok(
            root, "merge-base", "--is-ancestor", commit, ref)

    if published():
        return True
    _git(root, "fetch", "origin", f"+refs/heads/{branch}:{ref}")
    return published()


def _check_only(root: Path, branch: str) -> int:
    """Read-only: fetch and report how far behind the channel HEAD is. No lock."""
    if not (root / ".git").exists():
        _say(_BROKEN_INSTALL_MESSAGE)
        return 1
    _say("→ Buscando la versión nueva...")
    result = _git(root, "fetch", "origin")
    if result.returncode != 0:
        _report_fetch_failure(result.stderr.strip())
        return 1
    if not _channel_published(root, branch):
        _say(_NO_RELEASE_MESSAGE)
        return 0
    behind = int(_git(root, "rev-list", f"HEAD..origin/{branch}", "--count", check=True).stdout.strip())
    if behind == 0:
        _say(_UP_TO_DATE_MESSAGE)
    else:
        _say(f"⚕ Hay una versión nueva ({behind} cambios).")
        _say("  Instálala con `janitor update`.")
    return 0


# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------


def _commit_argument(value: str) -> str:
    """argparse type of ``--commit``: a full lowercase SHA-1, nothing git could read as a
    ref name, an option or a revision expression."""
    import argparse

    if not _COMMIT_RE.fullmatch(value):
        raise argparse.ArgumentTypeError("debe ser un commit completo: 40 hexadecimales en minúscula")
    return value


def parse_update_args(argv: list[str]):
    """Parse ``janitor update`` arguments for the early intercept. Only flags the core
    implements are accepted: anything else is an argparse error (exit 2)."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="janitor update",
        description="Actualiza el motor de Janitor a la última versión publicada.",
    )
    parser.add_argument("--check", action="store_true",
                        help="Solo dice si hay una versión nueva; no instala nada")
    parser.add_argument("--gateway", action="store_true",
                        help="Modo gateway: deja el resultado en archivos (lo usa /update internamente)")
    parser.add_argument("--backup", action="store_true",
                        help="Fuerza una copia de seguridad completa antes de actualizar")
    parser.add_argument("--no-backup", action="store_true",
                        help="No hace ninguna copia de seguridad antes de actualizar")
    parser.add_argument("--branch", default=None, metavar="NAME",
                        help=f"Solo se admite '{RELEASE_BRANCH}', el canal publicado (la app la pasa); "
                             "cualquier otra rama se rechaza")
    # The desktop updater always passes these two; the core never prompts.
    parser.add_argument("--yes", "-y", action="store_true",
                        help="Lo pasa el actualizador de la app; janitor update nunca pregunta")
    parser.add_argument("--keep-stash", action="store_true",
                        help="No reaplica los cambios locales tras actualizar; quedan apartados en git stash")
    parser.add_argument("--commit", default=None, metavar="SHA", type=_commit_argument,
                        help="Instala exactamente esta versión (40 hexadecimales), no la punta de la rama; "
                             "lo pasa la app con el commit de su manifiesto firmado")
    parser.add_argument("--no-gateway-restart", action="store_true",
                        help="Actualiza sin pausar ni reiniciar los gateways: siguen con el código anterior")
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Lock
# ---------------------------------------------------------------------------


def _acquire_update_lock(root: Path):
    """Claim the update marker shared with ``hermes update``, the dashboard and the desktop
    updaters, together with the checkout's kernel lock.

    Returns ``(lock, refusal)``. A lock module that cannot be imported (a partially broken
    tree) means an unlocked update, said out loud (directive #13): exclusion is then not
    guaranteed.
    """
    try:
        from hermes_cli.update_lock import UpdateLock
    except Exception:
        _say("  ⚠ No se pudo tomar el bloqueo de actualización: se sigue sin él.")
        return None, None
    lock = UpdateLock(install_root=root)
    if not lock.acquire():
        return None, _describe_update_holder(lock.holder)
    return lock, None


def _describe_update_holder(holder) -> str:
    """Spanish refusal naming the running update by age and PID (upstream's
    ``describe_holder`` sends the user to ``hermes update``)."""
    reason = getattr(holder, "reason", None)
    if reason:
        return ("✗ No se puede bloquear la instalación para actualizarla.\n"
                f"  {_DETAIL_PREFIX}{reason}")
    pid = getattr(holder, "pid", None)
    seconds = int(max(getattr(holder, "age_seconds", 0) or 0, 0))
    minutes = seconds // 60
    since = f"{minutes} min" if minutes else f"{seconds} s"
    who = f" (proceso {pid})" if pid else ""
    return (
        f"✗ Ya hay una actualización en marcha desde hace {since}{who}.\n"
        "  Dos a la vez rompen la instalación. Espera a que termine "
        "y vuelve a ejecutar `janitor update` si hace falta."
    )


# ---------------------------------------------------------------------------
# Child processes (the only seam the tests replace)
# ---------------------------------------------------------------------------


def _update_log() -> Path:
    return get_hermes_home() / "logs" / "janitor-update.log"


def _spawn(argv: list[str], *, timeout: Optional[float] = None, **kwargs) -> int:
    """Run a child in the update's custody (lock fd inherited on POSIX, job-bound on Windows).

    With ``timeout`` (the cleanup's steps) the child runs in a process group of its own on
    POSIX, and a child past its limit is killed with everything it started (raises
    ``TimeoutExpired``). On Windows only the child is killed there; its descendants stay in
    the update's kill-on-close job and die when the update ends."""
    try:
        from hermes_cli import update_custody
    except Exception:  # health: allow BLE001 -- an engine without update_custody (older tree) still runs the child directly
        return subprocess.run(argv, timeout=timeout, **kwargs).returncode  # noqa: PLW1510 — the code is the result
    if timeout is None or sys.platform == "win32":
        return update_custody.run(argv, inherit_lock=True, timeout=timeout, **kwargs).returncode
    proc = update_custody.popen(argv, inherit_lock=True, process_group=0, **kwargs)
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        import signal

        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        raise


def _run_child(step: str, root: Path, payload: dict, *, python: Optional[str] = None,
               env: Optional[dict] = None, timeout: Optional[float] = None) -> dict:
    """Run ``janitor/update_child.py <step>`` from ``root`` and return its result.

    ``python``/``env`` are the dependency launch facts a ``state``/``sync`` child reported;
    without them the child runs on this interpreter with a clean environment. Its output
    (upstream's, in English) goes to the update log, never to the user.
    """
    with tempfile.TemporaryDirectory(prefix="janitor-update-") as directory:
        request_path = Path(directory) / "request.json"
        result_path = Path(directory) / "result.json"
        home = get_hermes_home()
        request_path.write_text(json.dumps({"schema": 1, "root": str(root), "home": str(home), **payload},
                                           default=str), encoding="utf-8")
        child_env = dict(os.environ if env is None else env)
        if env is None:
            for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
                child_env.pop(key, None)
        child_env.update(HERMES_HOME=str(home), PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        if step in _NO_SELF_REPAIR_STEPS:
            child_env["HERMES_DISABLE_LAZY_INSTALLS"] = "1"
        argv = [python or sys.executable, "-I", "-S", "-u", "-X", "utf8",
                str(root / "janitor" / "update_child.py"), step, str(request_path), str(result_path)]
        log = _update_log()
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "ab") as out:
            out.write(f"\n=== {_now()} {step} ===\n".encode())
            out.flush()
            try:
                code = _spawn(argv, timeout=timeout, cwd=root, env=child_env, stdin=subprocess.DEVNULL,
                              stdout=out, stderr=subprocess.STDOUT)
            except subprocess.TimeoutExpired:
                return {"ok": False, "failed_step": step,
                        "error": f"el paso «{step}» tardó más de {int(timeout or 0)} s y se cortó"}
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result = {"ok": False, "failed_step": step,
                      "error": f"el paso terminó con código {code} sin dejar resultado"}
    if code == 130 or result.get("interrupted"):
        raise KeyboardInterrupt
    return result


# ---------------------------------------------------------------------------
# Transaction record
# ---------------------------------------------------------------------------


def _transaction_path(root: Path) -> Path:
    return _git_dir(root) / _TRANSACTION_NAME


def _read_transaction(root: Path) -> Optional[dict]:
    try:
        data = json.loads(_transaction_path(root).read_text(encoding="utf-8"))
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError):
        return {"schema": _TRANSACTION_SCHEMA, "phase": "unreadable"}
    return data if isinstance(data, dict) else {"schema": _TRANSACTION_SCHEMA, "phase": "unreadable"}


def pending_transaction(root: Optional[Path] = None) -> Optional[dict]:
    """The transaction a previous ``janitor update`` left unresolved (``PROJECT_ROOT`` by
    default), or None. Only reads files: no git, no child process."""
    return _read_transaction(Path(PROJECT_ROOT if root is None else root))


def _write_transaction(root: Path, tx: dict) -> None:
    """Persisted BEFORE each mutation it describes; a failure stops the update before it."""
    _atomic_write_text(_transaction_path(root), json.dumps(tx, indent=1, sort_keys=True, default=str))


def _clear_transaction(root: Path) -> None:
    _transaction_path(root).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Markers for the user, the app and the gateway
# ---------------------------------------------------------------------------


def _marker_path() -> Path:
    return get_hermes_home() / "update-incomplete.json"


def _write_incomplete_marker(failed_step: str, stash_ref: Optional[str]) -> None:
    """``update-incomplete.json``: what the last run left pending, for the app and support."""
    payload = {"stash_ref": stash_ref, "failed_step": failed_step, "timestamp": _now()}
    try:
        _atomic_write_text(_marker_path(), json.dumps(payload))
    except OSError as exc:
        _say(f"  ⚠ No se pudo guardar la marca de actualización incompleta: {exc}")


def _read_legacy_marker_stash() -> Optional[str]:
    try:
        payload = json.loads(_marker_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        return None
    stash = payload.get("stash_ref") if isinstance(payload, dict) else None
    return stash if isinstance(stash, str) and stash else None


def _clear_incomplete_marker() -> bool:
    try:
        _marker_path().unlink()
    except FileNotFoundError:
        return True
    except OSError as exc:
        _say(f"  ⚠ No se pudo quitar la marca de actualización incompleta: {exc}")
        return False
    return True


def _engine_signal_path() -> Path:
    return get_hermes_home() / ".update_engine_committed"


#: A chat ``/update`` waiting for its result (``gateway/slash_commands.py``): its watcher
#: reads ``.update_exit_code`` while one of these exists.
_CHAT_UPDATE_MARKERS = (".update_pending.json", ".update_pending.claimed.json")


def _write_exit_code(code: int, gateway_mode: bool) -> None:
    """``.update_exit_code``, written once, at the end: the chat's watcher waits for it
    (``--gateway``) and the app's updater reads it in every mode. Outside ``--gateway``
    it is left alone while a chat ``/update`` still waits for its own result."""
    try:
        home = get_hermes_home()
        if not gateway_mode and any((home / name).exists() for name in _CHAT_UPDATE_MARKERS):
            return
        _atomic_write_text(home / ".update_exit_code", str(code))
    except (OSError, RuntimeError) as exc:
        _say(f"  ⚠ No se pudo dejar el resultado de la actualización: {exc}")


def _ignored(_signum, _frame) -> None:
    """A Python-level "ignore": unlike ``SIG_IGN`` it is not inherited by the processes
    started meanwhile (a relaunched gateway, a dependency sync), which keep the defaults."""


#: Environment variable naming a result file of this request alone (the desktop app sets
#: it): unlike the shared ``.update_exit_code`` / ``.update_engine_committed``, no other run
#: writes it, so a refused run never reads as another one's end. An engine that predates it
#: ignores the variable, and the app falls back to the shared files. Read once per request
#: and taken out of the environment (:func:`_claim_result_file`): the steps' children and the
#: gateways the update resumes never inherit it.
RESULT_FILE_ENV = "JANITOR_UPDATE_RESULT_FILE"
_RESULT: dict = {}
_RESULT_FILE: dict = {"path": ""}


def _claim_result_file() -> None:
    """This request's result file, from :data:`RESULT_FILE_ENV`, which leaves ``os.environ``."""
    _RESULT.clear()
    _RESULT_FILE["path"] = os.environ.pop(RESULT_FILE_ENV, "").strip()


def _record_result(**fields: Any) -> None:
    """Merge ``fields`` into this request's result file (``{"schema": 1, "run_id", "committed",
    "exit", "reason"}``), written atomically at once; nothing without :data:`RESULT_FILE_ENV`."""
    path = _RESULT_FILE["path"]
    if not path:
        return
    _RESULT.update(fields)
    try:
        _atomic_write_text(Path(path), json.dumps({"schema": 1, **_RESULT}, sort_keys=True))
    except OSError as exc:
        _say(f"  ⚠ No se pudo dejar el resultado de esta actualización en {path}: {exc}")


def _ignore_hangup(gateway_mode: bool) -> Callable[[], None]:
    """``/update`` runs detached; a gateway that stops must not take the update with it."""
    import signal

    if not gateway_mode or not hasattr(signal, "SIGHUP"):
        return lambda: None
    previous = _set_handlers({signal.SIGHUP: _ignored})
    return lambda: _set_handlers(previous)


class _Cancelled(KeyboardInterrupt):
    """SIGTERM (or SIGHUP outside ``--gateway``): an orderly cancellation, like Ctrl-C."""


def _set_handlers(handlers: dict) -> dict:
    """Install ``{signum: handler}``; returns the previous handlers (empty off the main thread)."""
    import signal

    previous: dict = {}
    for signum, handler in handlers.items():
        try:
            previous[signum] = signal.signal(signum, handler)
        except ValueError:  # not the main thread: signals stay as they are
            break
    return previous


#: Cancellation deferred while a git that writes the checkout runs (:class:`_Uncancellable`).
_DEFER: dict = {"depth": 0, "pending": None, "since": None}

#: Longest a cancellation waits for a git that writes the checkout (seconds). A local write
#: takes far less; past this the git is taken as hung and the cancellation goes through.
_DEFER_LIMIT = 120.0


class _Uncancellable:
    """A section a cancellation does not interrupt: one that arrives meanwhile is raised
    when the section ends, whatever way it ends (a git killed by the same Ctrl-C fails, and
    the cancellation still wins: 130, not 1), or once it has waited :data:`_DEFER_LIMIT`
    seconds. Only while :class:`_CancellationSignals` is installed."""

    def __enter__(self):
        _DEFER["depth"] += 1
        return self

    def __exit__(self, exc_type, exc, _tb) -> None:
        _DEFER["depth"] -= 1
        if _DEFER["depth"] == 0 and _DEFER["pending"] is not None:
            _DEFER.update(pending=None, since=None)
            _cancel_watchdog()
            if exc_type is None or not issubclass(exc_type, KeyboardInterrupt):
                raise _Cancelled from exc


_WATCHDOG: dict = {"timer": None}


def _cancel_watchdog() -> None:
    timer = _WATCHDOG.pop("timer", None)
    _WATCHDOG["timer"] = None
    if timer is not None:
        timer.cancel()


def _arm_watchdog(signum: int) -> None:
    """Re-deliver a deferred cancellation once the wait limit is over (the handler then
    raises it even inside the section)."""
    import threading

    _cancel_watchdog()
    timer = threading.Timer(_DEFER_LIMIT, lambda: os.kill(os.getpid(), signum))
    timer.daemon = True
    _WATCHDOG["timer"] = timer
    timer.start()


class _CancellationSignals:
    """While the update runs, Ctrl-C, SIGTERM and (outside ``--gateway``, where it is
    ignored) SIGHUP cancel it, so the rollback and the gateway resume still run; one that
    arrives while git writes the checkout waits for that git to finish."""

    def __init__(self, gateway_mode: bool) -> None:
        import signal

        def cancel(signum, _frame):
            if _DEFER["depth"]:
                since = _DEFER["since"]
                if since is None:
                    _DEFER.update(pending=signum, since=time.monotonic())
                    _arm_watchdog(signum)
                    return
                if time.monotonic() - since < _DEFER_LIMIT * 0.9:  # the watchdog fires at the limit
                    return
                _DEFER.update(pending=None, since=None)  # waited long enough: the git is hung
            if signum == getattr(signal, "SIGINT", None):
                raise KeyboardInterrupt
            raise _Cancelled

        names = ["SIGINT", "SIGTERM"] + ([] if gateway_mode else ["SIGHUP"])
        self._handlers = {getattr(signal, n): cancel for n in names if hasattr(signal, n)}
        self._previous: dict = {}

    def __enter__(self):
        _DEFER.update(depth=0, pending=None, since=None)
        self._previous = _set_handlers(self._handlers)
        return self

    def __exit__(self, *_exc) -> None:
        _set_handlers(self._previous)
        _cancel_watchdog()
        _DEFER.update(depth=0, pending=None, since=None)


class _Shielded:
    """Cleanup (rollback, gateway resume) runs to the end: a second Ctrl-C or a SIGTERM
    during it is ignored by this process only. Children keep the default dispositions (a
    hung step can still be interrupted, and each cleanup step has a time limit)."""

    def __enter__(self):
        import signal

        names = ("SIGINT", "SIGTERM", "SIGHUP")
        self._previous = _set_handlers({getattr(signal, n): _ignored for n in names if hasattr(signal, n)})
        return self

    def __exit__(self, *_exc) -> None:
        _set_handlers(self._previous)


# ---------------------------------------------------------------------------
# Stash
# ---------------------------------------------------------------------------


def _stash_ref_name(run_id: str, index: int) -> str:
    return f"refs/janitor/update-stash/{run_id}-{index}"


def _local_stash(root: Path, ref_name: str) -> Optional[str]:
    """Autostash local changes; returns the stash commit, also kept under ``ref_name`` so a
    dropped stash list never loses it."""
    status = _git(root, "status", "--porcelain", "--untracked-files=all", check=True)
    if not status.stdout.strip():
        return None
    if _git_out(root, "ls-files", "--unmerged"):
        _say(" → Limpiando restos de un conflicto anterior...")
        _git(root, "reset")
    _say(" → El motor tiene cambios locales: se apartan antes de actualizar...")
    name = datetime.now(UTC).strftime("janitor-update-autostash-%Y%m%d-%H%M%S")
    _git(root, "stash", "push", "--include-untracked", "-m", name, check=True)
    sha = _git(root, "rev-parse", "--verify", "refs/stash", check=True).stdout.strip()
    _git(root, "update-ref", ref_name, sha)
    return sha


def _stash_selector(root: Path, sha: str) -> Optional[str]:
    listing = _git_out(root, "stash", "list", "--format=%gd %H") or ""
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == sha:
            return parts[0]
    return None


def _drop_stash_refs(root: Path, sha: str) -> None:
    refs = _git_out(root, "for-each-ref", "--format=%(refname) %(objectname)", "refs/janitor/update-stash/") or ""
    for line in refs.splitlines():
        name, _, value = line.partition(" ")
        if value == sha:
            _git(root, "update-ref", "-d", name)


def _tree_is_clean(root: Path) -> bool:
    status = _git(root, "status", "--porcelain", "--untracked-files=all")
    return status.returncode == 0 and not status.stdout.strip()


def _stash_ref_of(root: Path, sha: str) -> Optional[str]:
    refs = _git_out(root, "for-each-ref", "--format=%(refname) %(objectname)", "refs/janitor/update-stash/") or ""
    for line in refs.splitlines():
        name, _, value = line.partition(" ")
        if value == sha:
            return name
    return None


def _report_saved_stashes(root: Path, shas: list[str]) -> None:
    """Where each saved copy of the user's changes is, and how to get it back."""
    for sha in shas:
        ref = _stash_ref_of(root, sha)
        where = f" (guardado en {ref})" if ref else ""
        _say(f"   git stash apply {sha}{where}")


def _stash_untracked(root: Path, sha: str) -> list[str]:
    """The untracked files ``stash push --include-untracked`` saved in ``sha`` (its third parent)."""
    if not _git_ok(root, "rev-parse", "--verify", "--quiet", f"{sha}^3"):
        return []
    listing = _git(root, "ls-tree", "-r", "-z", "--name-only", f"{sha}^3").stdout or ""
    return [rel for rel in listing.split("\0") if rel]


def _remove_created(root: Path, created: set[str]) -> None:
    """Delete the untracked files a failed re-apply wrote (``created``), never a tracked one."""
    for rel in sorted(created):
        path = root / rel
        if not (path.exists() or path.is_symlink()) or _git_ok(root, "ls-files", "--error-unmatch", "--", rel):
            continue
        try:
            path.unlink()
        except OSError:
            _say(f"   ⚠ No se pudo quitar {path}: quedó de una reaplicación que no terminó.")


_CLASH_PATTERNS = (
    re.compile(r"CONFLICT \([^)]*\): (?:Merge conflict in )?(.+)$"),
    re.compile(r"^(.+) already exists, no checkout$"),
)


def _clashing_paths(output: str) -> list[str]:
    """The files a failed ``git stash apply`` names: merge conflicts, untracked files in the
    way, and the indented list after "would be overwritten"."""
    found: list[str] = []
    listing = False
    for line in output.splitlines():
        if "would be overwritten" in line:
            listing = True
            continue
        if listing and line.startswith("\t"):
            found.append(line.strip())
            continue
        listing = False
        for pattern in _CLASH_PATTERNS:
            match = pattern.search(line.strip())
            if match:
                found.append(match.group(1).strip())
                break
    return list(dict.fromkeys(found))


def _apply_stashes(root: Path, shas: list[str], clashes: Optional[list[str]] = None) -> bool:
    """Re-apply the user's saved changes, oldest first, all or nothing.

    Runs only on a clean tree (the caller saved whatever was there in a stash of its own),
    so undoing a half-applied set never touches an unsaved change. Nothing is dropped from
    the stash list, nor its ``refs/janitor/update-stash/`` ref deleted, until every stash
    applied; on any failure the tree goes back to clean and every stash stays saved.
    """
    if not shas:
        return True
    present = [sha for sha in shas if _git_ok(root, "cat-file", "-e", f"{sha}^{{commit}}")]
    for sha in shas:
        if sha not in present:
            _say(f" ⚠ No aparece la copia apartada de tus cambios locales ({sha[:10]}). Búscala con `git stash list`.")
    if not _tree_is_clean(root):
        _say(" ⚠ El motor tiene cambios sin guardar: no se reaplican tus cambios apartados encima.\n"
              "   Siguen guardados; recupéralos cuando quieras con:")
        _report_saved_stashes(root, present)
        return False
    _say(" → Reaplicando tus cambios locales...")
    # The untracked files these stashes bring back and that are not on disk now: the only
    # untracked paths an undo may delete (never a `git clean`).
    created = {rel for sha in present for rel in _stash_untracked(root, sha)
               if not (root / rel).exists() and not (root / rel).is_symlink()}
    for sha in present:
        applied = _git(root, "stash", "apply", sha)
        if applied.returncode != 0:
            if clashes is not None:
                clashes.extend(_clashing_paths(f"{applied.stdout}\n{applied.stderr}"))
            # The tree was clean before the first apply and every stash is still saved:
            # the undo drops only what the applies wrote.
            _git(root, "reset", "--hard", "HEAD")
            _remove_created(root, created)
            _say(" ⚠ Tus cambios locales chocan con esta versión y siguen guardados. Recupéralos con:")
            _report_saved_stashes(root, present)
            return False
    for sha in present:
        selector = _stash_selector(root, sha)
        if selector:
            _git(root, "stash", "drop", selector)
        _drop_stash_refs(root, sha)
    return len(present) == len(shas)


def _park_stash(sha: str) -> None:
    _say()
    _say(" ℹ Tus cambios locales quedaron apartados y no se reaplicaron (--keep-stash).")
    _say(f"  Referencia: {sha}")
    _say(f"  Para recuperarlos: git stash apply {sha}")


# ---------------------------------------------------------------------------
# Version and app contract
# ---------------------------------------------------------------------------

# Where a Janitor app release is published; the only URL the contract notice prints.
_FORK_RELEASES_URL = "https://github.com/reck74/Janitor-Agent/releases/latest"
_FORK_URL_PREFIX = "https://github.com/reck74/Janitor-Agent/"


def _read_desktop_compat(project_root: Path) -> tuple[Optional[int], str]:
    """``(contract, release_url)`` from ``janitor/desktop-compat.json`` (``None`` when absent
    or malformed); the URL falls back to the fork's releases page."""
    try:
        payload = json.loads((Path(project_root) / "janitor" / "desktop-compat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, _FORK_RELEASES_URL
    if not isinstance(payload, dict):
        return None, _FORK_RELEASES_URL
    contract = payload.get("contract")
    if isinstance(contract, bool) or not isinstance(contract, int):
        contract = None
    url = payload.get("release_url")
    if not (isinstance(url, str) and url.startswith(_FORK_URL_PREFIX) and url.isprintable() and " " not in url):
        url = _FORK_RELEASES_URL
    return contract, url


def _app_update_notice(before: Optional[int], project_root: Path) -> Optional[str]:
    """The closing line when the new engine raised the app/engine contract."""
    after, url = _read_desktop_compat(project_root)
    if before is None or after is None or after <= before:
        return None
    return f"Esta versión necesita la app nueva: {url}"


def _installed_version(project_root: Path) -> Optional[str]:
    import tomllib

    try:
        with (Path(project_root) / "pyproject.toml").open("rb") as handle:
            raw = tomllib.load(handle).get("project", {}).get("version")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(raw, str) or not raw:
        return None
    # janitor.version.display_version's rule, inline: the parent never imports code the
    # pull brought (this runs after the commit point).
    return raw.replace("+", "-", 1)


def _validate_janitor_files_syntax(root: Path) -> tuple[bool, Optional[str], Optional[str]]:
    """``py_compile`` each critical file under ``root``: ``(ok, failing path, error)``."""
    import py_compile

    with tempfile.TemporaryDirectory(prefix="janitor-syntax-check-") as tmpdir:
        for relpath in _JANITOR_CRITICAL_FILES:
            path = Path(root) / relpath
            if not path.exists():
                continue
            cfile = Path(tmpdir) / (relpath.replace("/", "__") + "c")
            try:
                py_compile.compile(str(path), cfile=str(cfile), doraise=True)
            except py_compile.PyCompileError as exc:
                return False, str(path), str(exc)
            except OSError as exc:
                return False, str(path), f"no se pudo leer: {exc}"
    return True, None, None


def _gateway_restart_command(profile: Any) -> str:
    if not profile or profile == "default":
        return "janitor gateway restart"
    return f"janitor -p {profile} gateway restart"


def _user_detail(error: str) -> list[str]:
    """What the user reads of an engine error (the whole text is in the update log): its
    first line without the raw output tail upstream appends to "exited N:" (cut at a fixed
    length, it starts mid-path), the ``error:`` lines and the hint, with upstream's
    ``hermes`` commands named as this install runs them (``janitor pm doctor`` works through
    the launcher; no ``hermes`` command is on a Janitor install's PATH)."""
    lines = [line.strip() for line in error.strip().splitlines() if line.strip()]
    if not lines:
        return []
    first = re.sub(r"(exited \d+):\s.*$", r"\1", lines[0])
    kept = [first] + [line for line in lines[1:] if line.startswith(("error:", "hint:"))][:5]
    return [line.replace("`hermes ", "`janitor ") for line in kept]


#: Time limits of the cleanup's steps (seconds): a hung step must not keep a rollback, or
#: the gateways it would resume, waiting for ever.
_CLEANUP_TIMEOUTS = {"state": 120, "sync": 1800, "probe": 300, "resume": 600}


def _start_commands(paused: list[dict]) -> list[str]:
    """``janitor [-p <perfil>] gateway start`` for each paused gateway's home."""
    commands: list[str] = []
    for entry in paused or [{}]:
        home = Path(str(entry.get("home") or ""))
        profile = home.name if home.parent.name == "profiles" else None
        command = f"janitor -p {profile} gateway start" if profile else "janitor gateway start"
        if command not in commands:
            commands.append(command)
    return commands


def _git_running_on(root: Path, proc: Path = Path("/proc")) -> Optional[bool]:
    """Whether a git process works on ``root``: its working directory is in the checkout or
    in its git directory. ``None`` when that cannot be known (no ``/proc``, or a git process
    of this user whose directory cannot be read).

    A process that exits while it is being looked at is simply gone, not a doubt: other
    git commands on the machine start and end all the time. A git of another user cannot
    be inspected, and is not the one that left this user's ``index.lock``: it is skipped.
    """
    if not proc.is_dir():
        return None
    places = {root.resolve(), _git_dir(root).resolve()}
    me = os.getuid() if hasattr(os, "getuid") else None
    for entry in proc.iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            name = (entry / "comm").read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue  # exited, or not readable: not a git we can tell anything about
        if not name.startswith("git"):
            continue
        try:
            cwd = Path(os.readlink(entry / "cwd")).resolve()
        except FileNotFoundError:
            continue  # it exited between the two reads
        except OSError:
            try:
                owner = entry.stat().st_uid
            except OSError:
                continue  # exited
            if me is not None and owner != me:
                continue
            return None
        if any(cwd == place or place in cwd.parents for place in places):
            return True
    return False


# ---------------------------------------------------------------------------
# The update
# ---------------------------------------------------------------------------


class _Updater:
    """One run of the update. Each attribute is what a rollback or a later run needs."""

    def __init__(self, root: Path, args) -> None:
        self.root = root
        self.args = args
        self.branch = RELEASE_BRANCH  # the only channel: run_janitor_update refused any other
        self.gateway_mode = bool(getattr(args, "gateway", False))
        self.keep_stash = bool(getattr(args, "keep_stash", False))
        self.no_restart = bool(getattr(args, "no_gateway_restart", False))
        self.commit = getattr(args, "commit", None) or None
        self.run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + f"-{os.getpid()}"
        _record_result(run_id=self.run_id)
        self.tx: Optional[dict] = None
        self.launch: Optional[dict] = None  # python/env of the tree as it is on disk now
        self.carried: dict = {}
        self.committed = False
        self.moved = False
        self.contract_before: Optional[int] = None
        self.rollback_result: Optional[str] = None  # verified | code_only | failed
        self.clashes: list[str] = []  # files the user's saved changes clash with
        self.unapplied: list[str] = []  # stashes that stayed saved, oldest first
        self.finishing = False  # this run finishes what a committed run left
        self.refusal: Optional[str] = None  # why a request was refused before anything changed
        self.started = time.time()
        self._stash_count = 0

    # -- persistence ---------------------------------------------------------

    def _save(self, **changes) -> None:
        assert self.tx is not None
        self.tx.update(changes)
        _write_transaction(self.root, self.tx)

    def _child(self, step: str, payload: dict, *, dependencies: bool, timeout: Optional[float] = None) -> dict:
        """One step in its own process; ``timeout`` caps the cleanup's steps (rollback, resume)."""
        limit = {"timeout": timeout} if timeout else {}
        if dependencies:
            if not self.launch or not self.launch.get("env"):
                return {"ok": False, "failed_step": step,
                        "error": "no se pudo leer el entorno de dependencias de esta instalación"}
            return _run_child(step, self.root, payload, python=self.launch.get("python"), env=self.launch["env"],
                              **limit)
        return _run_child(step, self.root, payload, **limit)

    def _clear_stale_index_lock(self) -> bool:
        """``<git dir>/index.lock`` left by a git that died (a killed run): removed when it is
        older than this run and no git process works on this checkout; otherwise named,
        with what to do. True when there is no lock left."""
        lock = _git_dir(self.root) / "index.lock"
        try:
            age = lock.stat().st_mtime
        except FileNotFoundError:
            return True
        except OSError:
            age = None
        if age is not None and age < self.started and _git_running_on(self.root) is False:
            try:
                lock.unlink()
            except OSError:
                pass
            else:
                _say(f"  ℹ Quité {lock}: lo dejó un git que ya no está en marcha.")
                return True
        _say(f"  ⚠ El repositorio del motor está bloqueado por {lock}.")
        _say("  Si no hay ningún git en marcha sobre el motor, borra ese archivo y vuelve a ejecutar `janitor update`.")
        return False

    def _guard_tree(self, phase: Optional[str] = None) -> Optional[str]:
        """Save whatever is in the tree (tracked or not) in a stash with a stable ref,
        recorded in the transaction BEFORE anything destructive (``reset --hard``, a
        checkout to another commit) runs. Raises CalledProcessError if it cannot save."""
        assert self.tx is not None
        ref = _stash_ref_name(self.run_id, self._stash_count)
        sha = _local_stash(self.root, ref)
        if sha:
            self._stash_count += 1
            changes: dict = {"stashes": [sha, *self.tx.get("stashes", [])]}
            if phase:
                changes["phase"] = phase
            self._save(**changes)
        return sha

    # -- the run -------------------------------------------------------------

    def run(self) -> int:
        _say("⚕ Actualizando Janitor...")
        _say()
        _engine_signal_path().unlink(missing_ok=True)
        with _CancellationSignals(self.gateway_mode):
            try:
                resolved = self._resolve_pending()
                if resolved is not None:
                    return resolved
                return self._update()
            except KeyboardInterrupt:
                _say("\n✗ Actualización cancelada.")
                return self._cleanup(130)
            except subprocess.CalledProcessError as exc:
                cmd = " ".join(str(p) for p in exc.cmd) if isinstance(exc.cmd, (list, tuple)) else exc.cmd
                _say(f"\n✗ La actualización falló en un paso interno ({cmd}).")
                return self._cleanup(1)
            except Exception as exc:  # health: allow BLE001 -- any failure still rolls back and resumes the gateways
                _say(f"\n✗ La actualización falló: {exc}")
                return self._cleanup(1)
            finally:
                self._ensure_resumed()

    def _cleanup(self, code: int) -> int:
        """The rollback (or pending record) of a run that stopped half-way, shielded from a
        second cancellation. If it cannot finish, the transaction stays for the next run."""
        with _Shielded():
            try:
                return self._after_failure(code)
            except BaseException as exc:  # health: allow BLE001 -- the next `janitor update` resolves what is recorded
                _say(f"  ⚠ No se pudo terminar de deshacer la actualización ({type(exc).__name__}: {exc}).")
                _say("  Queda registrada: el próximo `janitor update` la resuelve antes de nada.")
                return code

    def _ensure_resumed(self) -> None:
        """Whatever way the run ends, gateways it paused do not stay paused."""
        if not self.tx or not self.tx.get("gateway"):
            return
        with _Shielded():
            try:
                self._resume_paused()
            except BaseException as exc:  # health: allow BLE001 -- reported; the next run resumes the recorded pause
                _say(f"  ⚠ No se pudieron reanudar los gateways pausados ({exc}): arráncalos con `janitor gateway start`.")

    def _after_failure(self, code: int) -> int:
        """An interrupted or crashed run: roll back before the commit point, leave the rest
        pending after it. Paused gateways are always resumed."""
        if self.tx is None:
            return code
        if self.committed:
            self._save(pending=self.tx.get("pending") or "finish")
            _write_incomplete_marker(self.tx["pending"], next(iter(self.tx.get("stashes") or []), None))
            self._resume_paused()
            _say("  El motor ya está en la versión nueva; el próximo `janitor update` termina lo que falta.")
            return code
        return self._roll_back(code)

    def _update(self) -> int:
        begun = self._begin()
        if isinstance(begun, int):
            return begun
        head, target = begun
        moving = head != target
        failed = self._install(head, target, moving)
        if failed is not None:
            return failed
        return self._complete(target, moving)

    def _begin(self):
        """Fetch, choose the target and record the transaction: ``(head, target)`` or an exit code."""
        root = self.root
        if not _fetch(root):
            return self._resume_carried(1)
        if not _channel_published(root, self.branch):
            _say(_NO_RELEASE_MESSAGE)
            return self._resume_carried(0)
        target = self._target()
        if target is None:
            if self.refusal:
                # A request refused before anything changed (directive 13: 2, not a failure).
                _record_result(reason=self.refusal)
                return self._resume_carried(2)
            return self._resume_carried(1)
        head = _head(root)
        if head == target and not any(self.carried.values()):
            _say(_UP_TO_DATE_MESSAGE)
        state = self._child("state", {}, dependencies=False)
        if not state.get("ok"):
            _say(f"✗ {state.get('error') or 'No se pudo leer el estado de la instalación.'}")
            return self._resume_carried(1)
        if state.get("selection_error"):
            _say("  ⚠ No se pudo leer qué entorno de dependencias está seleccionado: "
                  "si algo falla, no se podrá comprobar la vuelta atrás.")
        self.launch = {"python": state.get("python"), "env": state.get("env")}
        if head != target:
            self.contract_before = _read_desktop_compat(root)[0]
        self.tx = {
            "schema": _TRANSACTION_SCHEMA, "run_id": self.run_id, "started": _now(), "phase": "prepared",
            "root": str(root), "branch": self.branch, "pre": head, "target": target,
            "previous_ref": _symbolic_head(root), "selection": state.get("selection"),
            "stashes": list(self.carried.get("stashes") or []), "rescue_refs": [],
            "gateway": self.carried.get("gateway"), "paused": list(self.carried.get("paused") or []),
            "committed": None, "pending": None,
        }
        self._save()
        return head, target

    def _install(self, head: Optional[str], target: str, moving: bool) -> Optional[int]:
        """Everything before the commit point; any failure rolls back. ``None`` once committed."""
        assert self.tx is not None  # recorded by _begin (or _resolve_pending) before any step
        root = self.root
        self._clear_stale_index_lock()
        if moving:
            if self.tx.get("gateway"):
                self._resume_paused()  # a carried pause first: the new one records its own token
            # A carried token that could not be resumed is kept (never overwritten by a new pause).
            if not self._prepare(pause=not self.no_restart and not self.tx.get("gateway")):
                return self._roll_back(1)
            self._guard_tree(phase="stashed")
        if _symbolic_head(root) != f"refs/heads/{self.branch}":
            self._attach(head)
        if moving:
            self._save(phase="moving")
            self.moved = True
            if not self._move(target) or not self._syntax_ok():
                return self._roll_back(1)
        self._save(phase="syncing")
        _say("→ Instalando las dependencias de la versión nueva..." if moving
              else "→ Comprobando las dependencias...")
        synced = self._child("sync", {}, dependencies=False)
        if not synced.get("ok"):
            self._report_failure(synced)
            return self._roll_back(1)
        self.launch = {"python": synced.get("python"), "env": synced.get("env")}
        _say("→ Comprobando que la versión arranca...")
        probe = self._child("probe", {"selection": synced.get("selection")}, dependencies=True)
        if not probe.get("ok"):
            self._report_failure(probe)
            return self._roll_back(1)
        # Commit point: from here on, fix forward.
        self.committed = True
        self._save(phase=_COMMITTED, committed=target, committed_at=_now())
        _record_result(committed=target)
        try:
            _atomic_write_text(_engine_signal_path(), json.dumps({"commit": target}))
        except OSError as exc:
            _say(f"  ⚠ No se pudo dejar la señal de que el motor nuevo ya está instalado: {exc}")
        return None

    def _syntax_ok(self) -> bool:
        ok, failing_path, error = _validate_janitor_files_syntax(self.root)
        if not ok:
            _say("✗ La versión nueva trae un error de sintaxis en un archivo crítico:")
            _say(f"  {failing_path}")
            for line in str(error).splitlines()[:6]:
                _say(f"    {line}")
        return ok

    def _complete(self, target: str, moving: bool) -> int:
        """After the commit point: finish, local changes, gateways, checks. Never rolls back."""
        assert self.tx is not None  # recorded by _begin (or _resolve_pending) before any step
        root = self.root
        _say("→ Terminando la instalación (interfaces, configuración)...")
        finished = self._child("finish", {}, dependencies=True)
        for warning in finished.get("warnings") or []:
            _say(f"  ⚠ {warning}")
        if not finished.get("ok"):
            step = finished.get("failed_step") or "finish"
            self._report_failure(finished)
            self._save(pending=step)
            _write_incomplete_marker(step, next(iter(self.tx["stashes"]), None))
            self._resume_paused()
            _say(f"  El motor ya está en la versión nueva ({target[:10]}).")
            _say("  Vuelve a ejecutar `janitor update`: termina lo que falta.")
            return 1
        stash_failed = self._settle_stashes()
        restarted = self._restart()
        if not self._verify_branch():
            return 1
        if not restarted:
            self._save(pending="gateway_restart", stashes=[])
            return 1
        _clear_transaction(root)
        version = _installed_version(root)
        if stash_failed:
            self._report_unapplied(target, version)
            _clear_incomplete_marker()
            return 1
        if not _clear_incomplete_marker():
            return 1
        _say()
        if not (moving or self.finishing):
            # Nothing moved: say what was checked, not that anything was updated.
            shown = f" {version}" if version else ""
            _say(f"✓ Ya estabas en la versión{shown} ({target[:10]}); comprobé la instalación y está en orden.")
            return 0
        _say(f"{_SUCCESS_LINE}{f' a la versión {version}' if version else ''}.")
        _say("  Reinicia Janitor para usar la versión nueva.")
        notice = _app_update_notice(self.contract_before, root) if moving else None
        if notice:
            _say(notice)
        return 0

    def _report_unapplied(self, target: str, version: Optional[str]) -> None:
        """The closing of an update whose engine is installed but whose local changes clashed."""
        shown = f"{version}, " if version else ""
        _say()
        _say(f"✗ El motor ya está en la versión nueva ({shown}commit {target[:10]}), pero tus cambios "
             "locales no se reaplicaron.")
        if self.clashes:
            _say(f"  Chocan con la versión nueva en: {', '.join(self.clashes)}.")
        _say("  No están en el disco: siguen guardados, ninguno se perdió. Para recuperarlos:")
        for sha in self.unapplied:
            ref = _stash_ref_of(self.root, sha)
            _say(f"    cd {self.root} && git stash apply {sha}" + (f"   (guardado en {ref})" if ref else ""))

    # -- steps ---------------------------------------------------------------

    def _target(self) -> Optional[str]:
        root = self.root
        if self.commit:
            if not _commit_published(root, self.branch, self.commit):
                _say(_COMMIT_NOT_PUBLISHED_MESSAGE.format(short=self.commit[:10], branch=self.branch))
                self.refusal = "not_published"
                return None
            head = _head(root)
            if head != self.commit and _git_ok(root, "merge-base", "--is-ancestor", self.commit, "HEAD"):
                # HEAD already contains it: never go back. The checkout is still attached.
                _say(_COMMIT_OLDER_MESSAGE.format(short=self.commit[:10]))
                return head
            return self.commit
        return _git_out(root, "rev-parse", f"refs/remotes/origin/{self.branch}")

    def _prepare(self, *, pause: bool) -> bool:
        """Backup and, when the checkout will move, the pause of this install's gateways."""
        payload = {"pause": pause,
                   "backup_args": {"backup": bool(getattr(self.args, "backup", False)),
                                   "no_backup": bool(getattr(self.args, "no_backup", False))}}
        result = self._child("prepare", payload, dependencies=True)
        token = result.get("token")
        if token:
            self._save(phase="paused", gateway=token, paused=result.get("paused") or [])
            if result.get("paused"):
                _say(f"⏸ Gateways en pausa mientras se actualiza: {len(result['paused'])}.")
        if result.get("ok"):
            return True
        if result.get("failed_step") == "gateway_pause":
            _say(f"✗ {result.get('error')}")
            _say("  No se cambió nada.")
            return False
        _say("  ⚠ No se pudo hacer la copia previa ni pausar los gateways: "
              f"{result.get('error') or 'motivo desconocido'}. Se sigue sin pausa.")
        return True

    def _attach(self, head: Optional[str]) -> None:
        """Put the checkout on the channel branch at HEAD, saving any commit that would lose
        its last reference (the previous tip of the branch, a detached or foreign HEAD)."""
        assert self.tx is not None  # recorded by _begin (or _resolve_pending) before any step
        root, branch = self.root, self.branch
        current = _symbolic_head(root)
        label = "una versión suelta, sin rama" if current is None else f"la rama '{current.removeprefix('refs/heads/')}'"
        _say(f"  ⚠ El motor estaba en {label}: se pasa a '{branch}'...")
        upstream_ref = f"refs/remotes/origin/{branch}"
        rescue = list(self.tx.get("rescue_refs") or [])
        local = _git_out(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
        for name, sha in ((f"{branch}-tip", local), ("head", head)):
            if sha and not _git_ok(root, "merge-base", "--is-ancestor", sha, upstream_ref) and not (
                    name == f"{branch}-tip" and sha == head):
                ref = f"refs/janitor/rescue/{self.run_id}-{name}"
                _git(root, "update-ref", ref, sha, check=True)
                rescue.append(ref)
                _say(f"  ℹ Commits locales guardados en {ref}.")
        self._save(phase="attaching", rescue_refs=rescue)
        _git(root, "switch", "-C", branch, "HEAD", check=True)
        _git(root, "branch", f"--set-upstream-to=origin/{branch}", branch)

    def _set_aside_overwritten(self, dest: str) -> None:
        """Before the checkout moves to ``dest``: what is on disk, untracked (ignored ones
        included), at a path ``dest`` starts to track -- or at a path in the way of one (an
        ignored directory where ``dest`` puts a file, a file where it puts a directory) -- is
        moved to ``<git dir>/janitor-rescue/<run>/``, recorded in the transaction first.
        git treats ignored files as disposable and a move would overwrite them unsaved; an
        ignored file ``dest`` does not touch stays where it is."""
        assert self.tx is not None
        root, head = self.root, _head(self.root)
        if not head or head == dest:
            return
        listing = _git(root, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=A", head, dest, check=True)
        at_risk: set[str] = set()
        for rel in (p for p in listing.stdout.split("\0") if p):
            parts = rel.split("/")
            for depth in range(1, len(parts)):
                prefix = "/".join(parts[:depth])
                path = root / prefix
                if (path.is_symlink() or (path.exists() and not path.is_dir())) and \
                        not _git_ok(root, "cat-file", "-e", f"{head}:{prefix}"):
                    at_risk.add(prefix)
                    break
            else:
                if (root / rel).exists() or (root / rel).is_symlink():
                    at_risk.add(rel)
        if not at_risk:
            return
        rescue = _git_dir(root) / "janitor-rescue" / self.run_id
        for rel in sorted(at_risk):
            copy = rescue / rel
            while copy.exists() or copy.is_symlink():
                copy = copy.with_name(copy.name + ".otra")
            self._save(rescued=[*(self.tx.get("rescued") or []), {"path": rel, "copy": str(copy)}])
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(root / rel), str(copy))
            _say(f"  ℹ {rel} (no lo sigue git) choca con la versión de destino: lo aparté en {copy}.")
            _say(f"    Para recuperarlo: mv {copy} {root / rel}  (si esa versión trae el suyo, compáralos antes)")

    def _put_back_set_aside(self) -> None:
        """After a rollback: what ``_set_aside_overwritten`` moved goes back where it was,
        when nothing occupies that path now; otherwise it stays in the rescue folder, named."""
        assert self.tx is not None
        kept = []
        for item in self.tx.get("rescued") or []:
            copy, original = Path(item["copy"]), self.root / item["path"]
            if not (copy.exists() or copy.is_symlink()):
                continue
            if original.exists() or original.is_symlink():
                kept.append(item)
                _say(f"  ℹ {item['path']} sigue apartado en {copy}: en su sitio hay otro archivo.")
                continue
            original.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(copy), str(original))
        self._save(rescued=kept)

    def _move(self, target: str) -> bool:
        assert self.tx is not None  # recorded by _begin (or _resolve_pending) before any step
        root = self.root
        _say("→ Instalando la versión nueva...")
        self._set_aside_overwritten(target)
        if _git_ok(root, "merge", "--ff-only", target):
            return True
        _say("  ⚠ La copia local del motor se desvió de la oficial: se reemplaza por la versión oficial...")
        head = _head(root)
        if head and not _git_ok(root, "merge-base", "--is-ancestor", head, target):
            ref = f"refs/janitor/rescue/{self.run_id}-diverged"
            _git(root, "update-ref", ref, head)
            self._save(rescue_refs=[*self.tx["rescue_refs"], ref])
        self._guard_tree()
        result = _git(root, "reset", "--hard", target)
        if result.returncode == 0:
            return True
        _say("✗ No se pudo reemplazar el código del motor por la versión nueva.")
        if result.stderr.strip():
            _say(f"  {_DETAIL_PREFIX}{_first_line(result.stderr)}")
        _say(f"  Revisa el espacio en disco y los permisos de {root}.")
        return False

    def _report_failure(self, result: dict) -> None:
        step = result.get("failed_step") or ""
        _say(_FAILED_STEP_MESSAGES.get(step, "✗ Falló un paso de la actualización."))
        detail = _user_detail(result.get("error") or "")
        if detail:
            _say(f"  {_DETAIL_PREFIX}{detail[0]}")
            for line in detail[1:]:
                _say(f"    {line}")
        _say(f"  Registro completo: {_update_log()}")

    # -- rollback ------------------------------------------------------------

    def _rescue(self, name: str, sha: Optional[str], keep: Optional[str]) -> None:
        """Save ``sha`` under ``refs/janitor/rescue/`` when moving the branch to ``keep`` would
        leave it without a ref (not on ``origin/<branch>`` and not behind ``keep``)."""
        assert self.tx is not None
        branch = self.branch  # a record from before 2026-12-17 may name another branch: back to the channel
        if not sha or sha == keep:
            return
        if _git_ok(self.root, "merge-base", "--is-ancestor", sha, f"refs/remotes/origin/{branch}"):
            return
        if keep and _git_ok(self.root, "merge-base", "--is-ancestor", sha, keep):
            return
        ref = f"refs/janitor/rescue/{self.run_id}-{name}"
        _git(self.root, "update-ref", ref, sha, check=True)
        self._save(rescue_refs=[*(self.tx.get("rescue_refs") or []), ref])
        _say(f"  ℹ Commits locales guardados en {ref}.")

    def _back_to_pre(self, pre: str) -> bool:
        """The channel branch at ``pre``, checked out, whatever HEAD was (detached, another
        branch, the new commit). The tree is already saved (``_guard_tree``)."""
        assert self.tx is not None
        root = self.root
        branch = self.branch  # a record from before 2026-12-17 may name another branch: back to the channel
        head = _head(root)
        self._rescue("rollback-head", head, pre)
        self._rescue("rollback-tip", _git_out(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"), pre)
        self._set_aside_overwritten(pre)
        if _symbolic_head(root) == f"refs/heads/{branch}":
            result = _git(root, "reset", "--hard", pre) if head != pre else None
        else:
            result = _git(root, "switch", "-C", branch, pre)
            _git(root, "branch", f"--set-upstream-to=origin/{branch}", branch)
        if result is not None and result.returncode != 0:
            _say(f"  {_DETAIL_PREFIX}{_first_line(result.stderr)}")
            return False
        return _head(root) == pre and _symbolic_head(root) == f"refs/heads/{branch}"

    def _verify_previous(self) -> tuple[list[str], bool]:
        """Re-select the previous generation and start the previous version. Returns the
        problems and whether the selection it ran on is the one recorded before the update."""
        assert self.tx is not None
        tx = self.tx
        moved_or_synced = tx.get("phase") in ("moving", "syncing", "restored", "rollback_pending")
        step = "sync" if moved_or_synced else "state"
        restored = self._child(step, {}, dependencies=False, timeout=_CLEANUP_TIMEOUTS[step])
        if not restored.get("ok"):
            return [f"no se pudo volver a seleccionar el entorno anterior ({restored.get('error')})"], False
        self.launch = {"python": restored.get("python"), "env": restored.get("env")}
        expected = tx.get("selection")
        if expected is not None and restored.get("selection") != expected:
            return ["el entorno de dependencias no es el de antes"], True
        # Unknown before the update: the generation selected now is the one the previous
        # version gets, and starting on it is the check.
        probe = self._child("probe", {"selection": restored.get("selection")}, dependencies=True,
                            timeout=_CLEANUP_TIMEOUTS["probe"])
        if not probe.get("ok"):
            return [f"la versión anterior no arranca ({probe.get('error')})"], expected is not None
        return [], expected is not None

    def _roll_back(self, code: int) -> int:
        """Back to the previous commit on the channel branch, the previous generation and the
        running gateways. "Como estaba" only when SHA, branch, generation, a start of the
        previous version and the user's changes are all back. Never resets an unsaved change.

        Sets ``rollback_result``: ``verified``, ``code_only`` (the code is back, something
        else could not be checked) or ``failed`` (the code could not be put back)."""
        tx = self.tx
        assert tx is not None
        root, pre = self.root, tx.get("pre")
        _say("→ Volviendo a la versión anterior...")
        problems: list[str] = []
        known_selection = True
        try:
            self._clear_stale_index_lock()
            self._guard_tree()
            git_ok = bool(pre) and self._back_to_pre(pre)
        except subprocess.CalledProcessError as exc:
            _say(f"  {_DETAIL_PREFIX}{_first_line(exc.stderr or '') or exc}")
            _say("  No se pudieron apartar tus cambios locales: no se tocó el código.")
            git_ok = False
        if git_ok:
            self._put_back_set_aside()
            problems, known_selection = self._verify_previous()
            stashes = list(reversed(tx.get("stashes") or []))
            if _apply_stashes(root, stashes):
                self._save(stashes=[])
            else:
                problems.append("tus cambios locales no se pudieron reaplicar (siguen guardados, ver arriba)")
            if tx.get("phase") in ("moving", "syncing"):
                # The previous code is back: a start no longer has to wait for this update
                # (janitor/cli.py), so a gateway resumed next does not wait for its own resume.
                self._save(phase="restored")
        self._resume_paused()
        if git_ok and not problems:
            return self._rolled_back(code, known_selection)
        self.rollback_result = "code_only" if git_ok else "failed"
        self._save(phase="rollback_pending")
        _write_incomplete_marker("rollback", next(iter(tx.get("stashes") or []), None))
        if git_ok:
            assert pre is not None  # git_ok implies a recorded previous commit
            _say(f"✗ No se instaló la versión nueva. El código volvió a la versión anterior "
                  f"({pre[:10]}, rama '{self.branch}'), pero {'; '.join(problems)}.")
            _say("  El próximo `janitor update` lo vuelve a comprobar y sigue con la actualización.")
        else:
            _say("✗ No se pudo volver a la versión anterior.")
            if (_git_dir(root) / "index.lock").exists():
                self._clear_stale_index_lock()
            if tx.get("stashes"):
                _say("  Tus cambios locales están guardados en:")
                _report_saved_stashes(root, list(reversed(tx["stashes"])))
            _say("  Vuelve a ejecutar `janitor update` cuando lo hayas revisado.")
        return code

    def _rolled_back(self, code: int, known_selection: bool) -> int:
        """A verified rollback: the record goes, unless paused gateways did not come back
        (their token stays, ``resume_pending``, and the next run resumes them)."""
        assert self.tx is not None
        self.rollback_result = "verified"
        if self.tx.get("gateway"):
            self._save(phase="resume_pending")
        else:
            _clear_transaction(self.root)
        _clear_incomplete_marker()
        if known_selection:
            _say(_ROLLED_BACK_VERIFIED)
        else:
            _say("✗ No se instaló la versión nueva. Se volvió a la versión anterior y arranca; "
                 "no se pudo comprobar que su entorno de dependencias sea el de antes de actualizar.")
        if code == 1:
            _say("  Vuelve a ejecutar `janitor update` más tarde.")
        return code

    def _resolve_pending(self) -> Optional[int]:
        """Settle the transaction a previous run left before anything else; ``None`` to go on.

        A rollback that put the code back but could not verify the rest never blocks the
        update for good: this run goes on towards the new version, carrying what is still
        saved. Only a rollback whose code could not be put back stops here."""
        tx = _read_transaction(self.root)
        legacy = _read_legacy_marker_stash()
        if tx is None:
            if legacy and _git_ok(self.root, "cat-file", "-e", f"{legacy}^{{commit}}"):
                self.carried = {"stashes": [legacy]}
            return None
        if tx.get("phase") == "unreadable" or not tx.get("pre"):
            _say("✗ El registro de la actualización anterior está dañado:")
            _say(f"    {_transaction_path(self.root)}")
            _say("  Revísalo o bórralo y vuelve a ejecutar `janitor update`.")
            return 1
        _say("→ Una actualización anterior quedó a medias: se resuelve antes de seguir.")
        self.finishing = tx.get("phase") == _COMMITTED
        if tx.get("phase") in (_COMMITTED, "resume_pending"):
            # Committed: finish what it left. resume_pending: its rollback is done, only the
            # gateways it paused are still down; this run resumes them on its way out.
            self.carried = {"stashes": tx.get("stashes") or [], "gateway": tx.get("gateway"),
                            "paused": tx.get("paused") or []}
            return None
        self.tx = tx
        rolled = self._roll_back(1)
        if self.rollback_result == "failed":
            return rolled
        if self.rollback_result == "code_only":
            _say("→ Se sigue con la actualización.")
        # What the rollback could not settle (saved changes, gateways it could not resume)
        # goes on with this run, never dropped with the old record.
        self.carried = {"stashes": self.tx.get("stashes") or [], "gateway": self.tx.get("gateway"),
                        "paused": self.tx.get("paused") or []}
        self.tx = None
        self.launch = None
        self.rollback_result = None
        _say()
        return None

    # -- after the commit point ---------------------------------------------

    def _settle_stashes(self) -> bool:
        """Re-apply (or park) the user's saved changes, all or nothing; True when they could
        not be re-applied (they stay saved, and the user is told where)."""
        assert self.tx is not None  # recorded by _begin (or _resolve_pending) before any step
        if not self.tx.get("stashes"):
            return False
        if self.keep_stash:
            for sha in reversed(self.tx["stashes"]):
                _park_stash(sha)
            self._save(stashes=[])
            return False
        self._guard_tree()  # edits made while the update ran are saved first, never reset away
        shas = list(reversed(self.tx["stashes"]))
        failed = not _apply_stashes(self.root, shas, self.clashes)
        if failed:
            self.unapplied = shas
        self._save(stashes=[])
        return failed

    def _resume_paused(self) -> None:
        """Start what the pause stopped, whatever happened (success, failure, cancel)."""
        if not self.tx or not self.tx.get("gateway"):
            return
        result = self._child("resume", {"token": self.tx["gateway"], "paused": self.tx.get("paused") or [],
                                        "restart_fleet": False, "check_stale": False,
                                        "gateway_mode": self.gateway_mode}, dependencies=True,
                             timeout=_CLEANUP_TIMEOUTS["resume"])
        if result.get("ok"):
            paused = self.tx.get("paused") or []
            self._save(gateway=None, paused=[])
            if paused:
                _say(f"  ▶ Gateways reanudados: {len(paused)}.")
            return
        # The token stays in the transaction: the next `janitor update` resumes them.
        _say("  ⚠ No se pudieron reanudar los gateways pausados; el próximo `janitor update` lo reintenta.")
        _say("  Para arrancarlos ya:")
        for command in _start_commands(self.tx.get("paused") or []):
            _say(f"    {command}")

    def _restart(self) -> bool:
        assert self.tx is not None  # recorded by _begin (or _resolve_pending) before any step
        if self.no_restart:
            if self.moved:
                _say("→ Los gateways no se reinician (--no-gateway-restart).")
            return True
        if self.moved or self.tx.get("paused"):
            _say("→ Reanudando los gateways con el código nuevo...")
        result = self._child("resume", {"token": self.tx.get("gateway"), "paused": self.tx.get("paused") or [],
                                        "restart_fleet": self.moved, "check_stale": not self.moved,
                                        "gateway_mode": self.gateway_mode}, dependencies=True)
        self._save(gateway=None, paused=[])
        for notice in result.get("notices") or []:
            _say(f"  ↷ {notice}")
        if result.get("ok"):
            return True
        _say()
        _say(_FAILED_STEP_MESSAGES["gateway_restart"])
        for row in result.get("stale") or []:
            _say(f"  PID {row.get('pid')} (perfil {row.get('profile') or 'default'}): "
                  f"{_gateway_restart_command(row.get('profile'))}")
        for entry in result.get("down") or []:
            _say(f"  {entry.get('unit') or 'gateway'} ({entry.get('home')}): no volvió a arrancar; "
                  "arráncalo con `janitor gateway start`")
        if not result.get("stale") and not result.get("down") and result.get("error"):
            _say(f"  {_DETAIL_PREFIX}{result['error']}")
        _say("  Ejecuta esa orden; hasta entonces ese gateway puede fallar.")
        return False

    def _resume_carried(self, code: int) -> int:
        """An early exit of a run that carried a committed transaction: its gateways still run."""
        if self.carried.get("gateway"):
            self.tx = _read_transaction(self.root)
            self._resume_paused()
        return code

    def _verify_branch(self) -> bool:
        if _symbolic_head(self.root) == f"refs/heads/{self.branch}":
            return True
        _say(f"✗ El motor no quedó en la rama '{self.branch}'. Arréglalo con:")
        _say(f"    cd {self.root} && git switch {self.branch}")
        return False


def _unsupported(args) -> list[str]:
    return [flag for attr, flag in _UNSUPPORTED_FLAGS.items() if getattr(args, attr, None) not in (None, False)]


def run_janitor_update(args) -> int:
    """Canonical Janitor update flow (directive #13); see the module docstring.

    ``args`` attributes: ``check``, ``gateway``, ``backup``, ``no_backup``, ``branch``
    (default: the release channel), ``commit`` (exact commit, never older than HEAD),
    ``keep_stash``, ``no_gateway_restart``, ``yes`` (ignored: the flow never prompts).
    Returns 0 updated, 1 failed, 2 refused, 130 cancelled.
    """
    _claim_result_file()
    unsupported = _unsupported(args)
    if unsupported:
        _say(f"✗ `janitor update` no admite {', '.join(unsupported)}. "
              "Para ver si hay una versión nueva: `janitor update --check`.")
        _record_result(exit=2, reason="unsupported")
        return 2
    asked = getattr(args, "branch", None)
    if asked not in (None, "", RELEASE_BRANCH):
        # Owner decision 2026-12-17: Janitor installs only what its channel published.
        _say(f"✗ ¿`--branch {asked}`? No instalo código sin publicar: Janitor se actualiza solo "
             f"desde su canal, '{RELEASE_BRANCH}'. Quita `--branch` y vuelve a probar.")
        _record_result(exit=2, reason="unsupported")
        return 2
    commit = getattr(args, "commit", None) or None
    if commit is not None and not _COMMIT_RE.fullmatch(str(commit)):
        _say("✗ `--commit` debe ser un commit completo: 40 hexadecimales en minúscula.")
        _record_result(exit=2, reason="unsupported")
        return 2
    root = Path(PROJECT_ROOT)
    if getattr(args, "check", False):
        return _check_only(root, RELEASE_BRANCH)
    gateway_mode = bool(getattr(args, "gateway", False))
    if not (root / ".git").exists():
        _say(_BROKEN_INSTALL_MESSAGE)
        _write_exit_code(1, gateway_mode)
        _record_result(exit=1)
        return 1

    restore_hangup = _ignore_hangup(gateway_mode)
    lock, refusal = None, None
    code = 1
    try:
        lock, refusal = _acquire_update_lock(root)
        if refusal is not None:
            # The shared exit-code file belongs to the update that holds the lock; this
            # request's own result says why it was refused.
            _say(refusal)
            _record_result(exit=_UPDATE_EXIT_CONCURRENT, reason="locked")
            return _UPDATE_EXIT_CONCURRENT
        code = _Updater(root, args).run()
        return code
    except KeyboardInterrupt:
        _say("\n✗ Actualización cancelada.")
        code = 130
        return code
    finally:
        if refusal is None:
            _write_exit_code(code, gateway_mode)
            _record_result(exit=code)
        if lock is not None:
            lock.release()
        restore_hangup()
