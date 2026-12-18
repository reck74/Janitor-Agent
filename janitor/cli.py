#!/usr/bin/env python3
"""
Janitor CLI - A cínico, ciberseguridad-focused wrapper around HermesCLI.

Per JANITOR FORK DIRECTIVES:
- ZERO-RENAMING: Never rename 'hermes' in the core.
- CLI WRAPPER: Janitor extensions inherit from HermesCLI in separate files.
- TUI ISOLATION: Visual changes go through skin_engine.py, not hardcoded.

This module provides the `janitor` command entry point and the JanitorCLI class
that forces the Janitor skin and identity on top of the Hermes core.

Aislamiento: Janitor uses ~/.janitor as HERMES_HOME to stay fully isolated
from any pre-existing Hermes installation at ~/.hermes/.
"""

from __future__ import annotations

import os
import shlex
import shutil
import sys

from pathlib import Path

from janitor.home import ASSETS_ROOT, REPO_ROOT, SKILLS_ROOT, janitor_home, resolve_hermes_home

# AISLAMIENTO CRÍTICO: Must be set BEFORE any hermes_ modules are imported.
# hermes_constants.get_hermes_home() reads this env var at import time.
# A HERMES_HOME that already names a ~/.janitor profile is kept; anything else
# (unset, ~/.hermes, ...) becomes ~/.janitor. ``--profile`` / ``active_profile``
# are resolved by upstream when hermes_cli.main is imported below.
os.environ["HERMES_HOME"] = str(resolve_hermes_home(os.environ.get("HERMES_HOME")))
# Referenced as ${JANITOR_SKILLS_ROOT} in skills.external_dirs so Janitor's
# skills resolve from whichever install tree is running.
os.environ["JANITOR_SKILLS_ROOT"] = str(SKILLS_ROOT)


def _load_janitor_env() -> None:
    env_path = Path(os.environ["HERMES_HOME"]) / ".env"
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip()
                if key and key != "HERMES_HOME":
                    os.environ.setdefault(key, value)
    except FileNotFoundError:
        pass
    except Exception:
        pass


# COMMAND HIJACKING: Intercept `janitor update` before Hermes CLI parses arguments.
# We delegate to a minimal bootstrap helper so this path stays importable
# even when the venv is partially broken (e.g. new Hermes imports after a pull).
# Only this path loads .env by hand: everywhere else Hermes loads the .env of
# the home it resolved, and an early load of the root .env would leak its
# secrets into a ``--profile`` process (the desktop's per-profile backends).
if len(sys.argv) > 1 and sys.argv[1] == "update":
    # The banner and errors below print before hermes_cli repairs the console
    # encoding; a cp1252 pipe on Windows would raise UnicodeEncodeError.
    from janitor.stdio import ensure_utf8_stdio

    ensure_utf8_stdio()
    _load_janitor_env()
    try:
        from janitor.update_bootstrap import run_update
        sys.exit(run_update())
    except Exception as e:
        print(f"✗ La actualización no pudo arrancar: {e}\n  Vuelve a ejecutar `janitor update`.", file=sys.stderr)
        sys.exit(1)

_PROFILE_FLAGS = ("-p", "--profile")

_UNFINISHED_UPDATE_NOTICE = (
    "⚠ Tu última actualización de Janitor quedó a medias: alguien la cortó antes de terminar.\n"
    "  Ejecuta `janitor update` y la remato. Mientras tanto arranco con lo que hay."
)


def _launch_word(argv: list[str]) -> str | None:
    """First positional word of ``argv`` (``-p``/``--profile`` values skipped). A plain
    scan: it runs before ``hermes_cli`` (and its real parser) may be imported."""
    i = 1
    while i < len(argv):
        token = argv[i]
        if token in _PROFILE_FLAGS:
            i += 2
        elif token.startswith("-"):
            i += 1
        else:
            return token
    return None


#: Phases of a ``janitor update`` transaction in which the checkout holds the new code and
#: its dependencies may not be installed yet: a start then would load one with the other.
_UPDATE_MOVING_PHASES = frozenset({"moving", "syncing"})
#: How long a start waits for such an update to finish (seconds), then exits with 75.
_UPDATE_WAIT_SECONDS = 120.0
_UPDATE_RUNNING_NOTICE = (
    "⏳ Hay una actualización de Janitor instalando la versión nueva ahora mismo. "
    "Espero a que termine para no arrancar a medias (hasta 2 minutos)..."
)
_UPDATE_STILL_RUNNING = (
    "✗ La actualización de Janitor sigue en marcha. No arranco con el código a medio cambiar: "
    "vuelve a abrir Janitor cuando termine."
)


def _update_running(root: Path | None) -> bool:
    """A live ``janitor update`` holds the update lock of this checkout. A lock module that
    cannot be imported (a partly broken tree) never blocks a start."""
    try:
        from hermes_cli.update_lock import read_live_update
    except Exception:  # health: allow BLE001 -- an unimportable lock module must not keep Janitor from starting
        return False
    return read_live_update(install_root=root or REPO_ROOT) is not None


def _warn_unfinished_update(argv: list[str], root: Path | None = None,
                            limit: float = _UPDATE_WAIT_SECONDS) -> None:
    """Before ``hermes_bootstrap``: while a live ``janitor update`` has the new code on disk
    and is still installing its dependencies, wait (up to ``limit``) for it to finish, and
    exit with 75 if it does not; a record left by an update that is no longer running is
    announced on stderr and the start goes on. ``janitor update`` itself is never held.

    Without a transaction record the cost is one file read: no git, no process."""
    if _launch_word(argv) == "update":
        return
    try:
        from janitor.update_core import pending_transaction

        tx = pending_transaction(root)
    except Exception:  # health: allow BLE001 -- a notice must never keep Janitor from starting
        return
    if tx is None:
        return
    # Before hermes_bootstrap repairs the console: a cp1252 stderr cannot encode «⚠».
    from janitor.stdio import utf8_stream

    stream = utf8_stream(sys.stderr)
    if tx.get("phase") in _UPDATE_MOVING_PHASES and _update_running(root):
        import time

        if stream is not None:
            print(_UPDATE_RUNNING_NOTICE, file=stream, flush=True)
        deadline = time.monotonic() + limit
        while _update_running(root):
            if time.monotonic() >= deadline:
                if stream is not None:
                    print(_UPDATE_STILL_RUNNING, file=stream, flush=True)
                sys.exit(75)
            time.sleep(0.5)
        try:
            tx = pending_transaction(root)
        except Exception:  # health: allow BLE001 -- a notice must never keep Janitor from starting
            return
        if tx is None:
            return
    if stream is not None:  # pythonw: no console, and stdout must stay clean
        print(_UNFINISHED_UPDATE_NOTICE, file=stream)


_warn_unfinished_update(sys.argv)

# Upstream's entry points import hermes_bootstrap before anything else (hermes_cli/main.py):
# Windows UTF-8 stdio, import-path hardening, repair of an interrupted update, finishing a
# pending dependency sync (it may re-exec this same launcher) and PM dependency activation.
# It comes after HERMES_HOME is pinned above, so PM resolves the Janitor root, and after the
# ``update`` intercept, which must still run on a tree whose dependencies do not activate.
# Same guard as upstream: only a missing module is skipped.
try:
    import hermes_bootstrap
except ModuleNotFoundError as exc:
    if exc.name != "hermes_bootstrap" and not "hermes_bootstrap".startswith(f"{exc.name}."):
        raise

import argparse

_original_argparser_init = argparse.ArgumentParser.__init__


def _janitor_argparser_init(self, *args, **kwargs):
    if kwargs.get("prog") == "hermes":
        kwargs["prog"] = "janitor"
    _original_argparser_init(self, *args, **kwargs)


argparse.ArgumentParser.__init__ = _janitor_argparser_init

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Seed a fresh ~/.janitor before Hermes loads its config: that first load
# writes upstream's default SOUL.md. Never blocks startup.
try:
    from janitor.seed import ensure_home

    ensure_home(janitor_home())
except Exception as _seed_exc:  # health: allow BLE001 -- a failed seed must not stop the launcher; it is reported
    print(f"⚠ Janitor home seeding failed: {_seed_exc}", file=sys.stderr)

# Backend messages (TUI gateway, desktop backend, messaging gateways) read
# Janitor's catalogs: upstream's with janitor/locales/ merged in, exported as
# HERMES_BUNDLED_LOCALES so every child process inherits them. On failure the
# engine keeps upstream's catalogs. The Janitor plugin repeats this (a no-op
# here) for processes started without the launcher.
try:
    from janitor.locales import ensure_exported as _export_locales

    _export_locales()
except Exception as _locale_exc:  # health: allow BLE001 -- upstream's catalogs are a working fallback; it is reported
    print(f"⚠ Janitor message catalogs unavailable: {_locale_exc}", file=sys.stderr)

# What a gateway hand-off replays (``_hand_off_gateway``): the argv and
# environment as they are before hermes_cli.main strips ``-p`` and loads .env,
# so the canonical process resolves the same home the launcher did.
_LAUNCH_ARGV = list(sys.argv)
_LAUNCH_ENV = dict(os.environ)

# Upstream resolves ``--profile`` / ``active_profile`` (and loads that home's
# .env) when hermes_cli.main is imported; ``cli`` reads the home at import, so
# it must come second or a profile process starts on the root profile's state.
import hermes_cli.main

# The home is final now (root or the ``--profile`` home): bring its skill
# selection up to the catalog before ``cli`` loads the config. A no-op rewrite
# is skipped, a config without ``janitor.skills`` is untouched, and a broken
# catalog/config only warns.
# The layout migration goes first: it edits ``config.yaml`` in place, keeping the
# user's comments, and the catalog rewrite below would otherwise reach a pre-v3
# selection (retired skill ids) before the migration could map it.
# Both under the home's migration lock: a start that lost it to another process (the app's
# backend, an update) and could not see the layout current in time skips the catalog this
# time instead of rewriting config.yaml under the migration.
from janitor.migrations import migrate_and_apply_catalog

for _catalog_note in migrate_and_apply_catalog([Path(os.environ["HERMES_HOME"])]):
    print(f"⚠ {_catalog_note}", file=sys.stderr)

import cli


def _ensure_janitor_skin_file():
    """Ensure the sentry-janitor skin file exists in ~/.janitor/skins/.

    If the user skin file is missing, copy from the bundled fallback so
    load_skin('sentry-janitor') always works.
    """
    try:
        from pathlib import Path

        from hermes_cli.skin_engine import _skins_dir

        skins_dir = Path(_skins_dir())
        if not skins_dir.exists():
            skins_dir.mkdir(parents=True, exist_ok=True)

        skin_file = skins_dir / "sentry-janitor.yaml"
        if not skin_file.exists():
            bundled = ASSETS_ROOT / "sentry-janitor.yaml"
            if bundled.exists():
                shutil.copy2(bundled, skin_file)
    except Exception:
        pass


class JanitorCLI(cli.HermesCLI):
    """
    Janitor CLI — inherits from HermesCLI to inject cínico/ciberseguridad identity.

    Per CLI WRAPPER directive, we inherit instead of modifying the core HermesCLI.
    This class forces the 'janitor' skin on initialization and ensures all branding
    reflects the Janitor fork identity rather than the base Hermes one.
    """

    def __init__(self, *args, **kwargs):
        _ensure_janitor_skin_file()

        try:
            from hermes_cli.skin_engine import set_active_skin

            set_active_skin("sentry-janitor")
        except Exception:
            pass

        super().__init__(*args, **kwargs)

    @property
    def force_skin(self) -> bool:
        return True

    def get_skin_name(self) -> str:
        return "sentry-janitor"


# Commands that run while the Honcho fail-safe is tripped: the way out of it
# (``memory off``, ``config set``, ``setup``) and diagnostics. They never open
# a session, so no conversation can reach a half-configured Honcho.
_FAILSAFE_EXEMPT_COMMANDS = frozenset({
    "memory", "config", "setup", "doctor", "update", "honcho", "status", "logs",
    "dump", "version", "profile", "uninstall", "help",
})
_FAILSAFE_EXEMPT_FLAGS = frozenset({"-h", "--help", "-V", "--version"})


def _honcho_json_has_credential(path: Path) -> bool:
    """``apiKey`` / ``baseUrl`` / an OAuth grant at the root or in any host block of ``path``."""
    import json

    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    if not isinstance(raw, dict):
        return False
    endpoint = raw.get("endpoint") if isinstance(raw.get("endpoint"), dict) else {}
    hosts = raw.get("hosts") if isinstance(raw.get("hosts"), dict) else {}
    blocks = [raw, endpoint, *(b for b in hosts.values() if isinstance(b, dict))]
    return any(b.get(k) for b in blocks for k in ("apiKey", "baseUrl", "base_url", "oauth"))


def _honcho_config_path() -> Path:
    """The Honcho config file in effect: ``$HERMES_HOME/honcho.json``, else the root home's
    ``honcho.json``, else ``~/.honcho/config.json`` (the first that exists; the last one when
    none does). The order Honcho's Hermes client has always used. Honcho is no longer part
    of the engine (a catalog plugin, plan decision D8), so the launcher reads the files
    itself instead of importing the plugin."""
    from hermes_constants import get_default_hermes_root

    home = Path(os.environ["HERMES_HOME"])
    for path in (home / "honcho.json", Path(get_default_hermes_root()) / "honcho.json"):
        if path.is_file():
            return path
    return Path.home() / ".honcho" / "config.json"


def _honcho_credential_configured() -> bool:
    """Does Honcho have something to connect with: a key or URL in the environment, or an API
    key / OAuth grant / base URL in the Honcho config file in effect (:func:`_honcho_config_path`)?"""
    if any(os.environ.get(n, "").strip() for n in ("HONCHO_API_KEY", "HONCHO_BASE_URL", "HONCHO_URL")):
        return True
    return _honcho_json_has_credential(_honcho_config_path())


def _honcho_failsafe_refusal(cfg: dict) -> str | None:
    """The Spanish refusal when ``cfg`` selects Honcho with nothing to connect with, else None."""
    memory = cfg.get("memory") if isinstance(cfg.get("memory"), dict) else {}
    if memory.get("provider") != "honcho" or _honcho_credential_configured():
        return None
    from hermes_constants import display_hermes_home

    home = Path(os.environ["HERMES_HOME"])
    janitor = f"janitor -p {home.name}" if home.parent.name == "profiles" else "janitor"
    return (
        "FATAL: memory.provider es 'honcho' pero Honcho no tiene credencial: ni HONCHO_API_KEY ni "
        "HONCHO_BASE_URL, ni apiKey, baseUrl o acceso OAuth en honcho.json.\n"
        "Janitor no arranca con una integración de Honcho incompleta (fail-safe OWASP).\n"
        f"Para volver a la memoria integrada:  {janitor} memory off\n"
        f"Para usar Honcho cloud:  {janitor} config set HONCHO_API_KEY <tu-clave>  "
        f"(se guarda en {display_hermes_home()}/.env)\n"
        "Para Honcho local, vuelve a la memoria integrada y pide a Janitor que instale Honcho "
        "(skill janitor-honcho)."
    )


def _failsafe_applies(argv: list[str]) -> bool:
    """False for the recovery and diagnostic commands, which must run while it is tripped."""
    words = _command_words(argv)
    if words:
        return words[0] not in _FAILSAFE_EXEMPT_COMMANDS
    return not any(token in _FAILSAFE_EXEMPT_FLAGS for token in argv[1:])


def _owasp_honcho_fail_safe(argv: list[str] | None = None):
    """OWASP fail-safe: never open a session on a Honcho integration without credentials.

    Exits 1 when ``memory.provider`` is ``honcho`` and neither the environment nor the
    resolved Honcho config has an API key, an OAuth grant or a base URL, unless the command
    is one of ``_FAILSAFE_EXEMPT_COMMANDS`` (``janitor memory off`` is the way back).
    """
    if not _failsafe_applies(sys.argv if argv is None else argv):
        return
    from cli import load_cli_config

    try:
        cfg = load_cli_config()
    except Exception:
        return
    refusal = _honcho_failsafe_refusal(cfg if isinstance(cfg, dict) else {})
    if refusal:
        print(refusal, file=sys.stderr)
        sys.exit(1)


def _first_positional(argv: list[str]) -> int | None:
    """Index in ``argv`` of the first positional word of a launcher argv, or None.

    Values of top-level flags are skipped with the sets upstream derives from
    its real parser (``top_level_value_flag_sets``, as ``_scan_profile_flag``
    does), plus ``-p`` / ``--profile``, which upstream strips before parsing.
    Not upstream's ``hermes_cli.main._first_positional_argv``: that one reads
    ``sys.argv`` after the profile flag was stripped and returns the word, while
    the gateway hand-off scans the launch argv (``-p`` still in it) and the
    ``profile create`` check needs the index.
    """
    from hermes_cli._parser import top_level_value_flag_sets

    required, optional = top_level_value_flag_sets()
    i = 1
    while i < len(argv):
        token = argv[i]
        if token == "--":
            return i + 1 if i + 1 < len(argv) else None
        if not token.startswith("-"):
            return i
        takes_value = "=" not in token and i + 1 < len(argv) and (
            token in required or token in _PROFILE_FLAGS
            or (token in optional and not argv[i + 1].startswith("-"))
        )
        i += 2 if takes_value else 1
    return None


def _command_words(argv: list[str]) -> list[str]:
    """Positional words of a launcher argv (``argv[1:]``): flags and flag values dropped."""
    start = _first_positional(argv)
    if start is None:
        return []
    words: list[str] = [argv[start]]
    skip = False
    for token in argv[start + 1:]:
        if skip:
            skip = False
        elif token in _PROFILE_FLAGS:
            skip = True
        elif not token.startswith("-"):
            words.append(token)
    return words


def _gateway_handoff_argv(argv: list[str], python: str) -> list[str] | None:
    """``python -m hermes_cli.main <args>`` when ``argv`` makes this process a gateway runtime.

    A gateway started as ``janitor gateway run`` (console script) or ``python
    -m janitor.cli gateway run`` keeps that command line for life, and
    upstream's discovery (``gateway.status.looks_like_gateway_command_line``,
    behind ``find_gateway_pids``, PID-file validation and the update fleet
    restart) only recognises Hermes entrypoints, so that gateway is invisible
    to status, stop and every update. The decision is upstream's own runtime
    matcher applied to the canonical command line.
    """
    from gateway.status import looks_like_gateway_runtime_command_line

    words = _command_words(argv)
    if not words or words[0] != "gateway":
        return None
    canonical = [python, "-m", "hermes_cli.main", *argv[1:]]
    return canonical if looks_like_gateway_runtime_command_line(shlex.join(canonical)) else None


def _hand_off_gateway() -> None:
    """Replace this launcher with the canonical gateway process; return when it is not one.

    Everything the launcher gives a gateway is done by now (seed, migration,
    catalogs, skill selection, fail-safe) or travels with it: the environment
    (``HERMES_HOME``, ``JANITOR_SKILLS_ROOT``, ``HERMES_BUNDLED_LOCALES``) and
    the Janitor plugin (catalogs, tips). The in-process patches below do not
    matter to a gateway: ``/update`` runs a separate updater process.
    """
    argv = _gateway_handoff_argv(_LAUNCH_ARGV, sys.executable)
    if argv is None:
        return
    sys.stdout.flush()
    sys.stderr.flush()
    if os.name == "nt":  # no exec on Windows: the child is the gateway, the launcher waits
        import subprocess

        sys.exit(subprocess.call(argv, env=_LAUNCH_ENV))
    os.execve(sys.executable, argv, _LAUNCH_ENV)


def _profile_create_args(argv: list[str]):
    """The parsed arguments of a ``profile create`` in ``argv``, or None (another command).

    Read with upstream's own ``profile`` parser. A fresh profile gets
    ``--no-skills`` added to ``argv`` in place, so upstream's skill pack is
    never synced into it (directive #19); the rest of its setup comes after
    upstream created it (:func:`_finish_profile_create`).
    """
    import contextlib
    import io

    from hermes_cli.subcommands.profile import build_profile_parser

    start = _first_positional(argv)
    if start is None or argv[start:start + 2] != ["profile", "create"]:
        return None
    parser = argparse.ArgumentParser(add_help=False)
    build_profile_parser(parser.add_subparsers(dest="command"), cmd_profile=lambda _args: None)
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            args = parser.parse_args(argv[start:])
    except SystemExit:  # malformed or --help: upstream reports it
        return None
    if not (args.clone or args.clone_all or args.clone_from is not None or args.no_skills):
        argv.insert(start + 2, "--no-skills")
    return args


def _profile_to_create(args) -> Path | None:
    """The directory ``profile create`` would make, or None when there is nothing it may touch.

    Read before upstream runs: a name that is not a profile id, or a directory
    that already exists, is never touched afterwards (upstream may return
    without dispatching, as with ``--version``, or refuse the name). The one
    existing directory accepted is the one upstream's ``create_profile``
    itself replaces: a deleted profile's shell that something recreated
    (tombstoned and carrying no identity file).
    """
    if args is None:
        return None
    from hermes_cli.profiles import get_profile_dir
    from hermes_constants import named_profile_has_identity, named_profile_is_deleted

    try:
        profile = Path(get_profile_dir(args.profile_name))
    except ValueError:
        return None
    if profile.is_symlink():
        return None
    if profile.exists() and (named_profile_has_identity(profile) or not named_profile_is_deleted(profile)):
        return None
    return profile


def _was_created(profile: Path) -> bool:
    """Did upstream create ``profile`` in this run? It exists now and carries no deletion mark.

    ``create_profile`` clears the mark (``clear_named_profile_deleted``) before
    it builds the profile; a run that never got there (``--version``, a refusal)
    leaves a replaceable shell still marked, and a missing directory missing.
    """
    from hermes_constants import named_profile_is_deleted

    return profile.is_dir() and not profile.is_symlink() and not named_profile_is_deleted(profile)


def _finish_profile_create(args, profile: Path) -> int:
    """Janitor's part of a ``profile create`` that just made ``profile`` (F8-22).

    A fresh profile gets the main agent's setup. A clone keeps what it copied
    from its source, plus the source's opt-out of upstream's skill pack, which
    upstream does not copy.
    """
    from hermes_cli.profiles import get_profile_dir
    from hermes_constants import get_default_hermes_root, get_hermes_home

    from janitor import profile_templates as pt

    try:
        if args.clone or args.clone_all or args.clone_from is not None:
            source = Path(get_profile_dir(args.clone_from) if args.clone_from is not None else get_hermes_home())
            pt.carry_skill_opt_out(profile, source)
            return 0
        pt.complete_created_profile(profile, Path(get_default_hermes_root()))
    except Exception as exc:  # health: allow BLE001 -- the profile exists; say what is missing
        print(f"⚠ El agente '{args.profile_name}' se creó, pero sin la configuración de Janitor: {exc}",
              file=sys.stderr)
        return 1
    print(f"Agente '{profile.name}' configurado como Janitor: identidad, idioma, skin y skills del catálogo.")
    return 0


def _janitor_cmd_update(args):
    """Janitor update — delegates to the shared core in ``janitor.update_core``.

    Replaces the built-in ``hermes update`` so it only pulls from the
    Janitor fork and never syncs with the upstream NousResearch/hermes-agent
    repository.
    """
    from janitor import update_core

    return update_core.run_janitor_update(args)


def main():
    """
    Entry point for the `janitor` command.

    Forces the Janitor skin and then delegates to HermesCLI.main().
    We do NOT run HermesCLI here directly — we configure the environment
    first so that when HermesCLI initializes, it picks up the Janitor identity.
    """
    _ensure_janitor_skin_file()

    try:
        from hermes_cli.skin_engine import set_active_skin

        set_active_skin("sentry-janitor")
    except Exception:
        pass

    _owasp_honcho_fail_safe()

    # By now the home is seeded and migrated and the environment exported (``HERMES_HOME``,
    # ``JANITOR_SKILLS_ROOT``, ``HERMES_BUNDLED_LOCALES``). A gateway runtime is handed off
    # here; the desktop's ``gateway ensure --json`` / ``gateway attach`` run in this process,
    # and the launcher writes nothing to stdout, so their one JSON document is all it carries.
    _hand_off_gateway()

    # Janitor's Spanish tips wherever the engine picks one (directive #14).
    from janitor.tips_es import apply_to_engine as _use_janitor_tips

    _use_janitor_tips()

    # A profile created from this process (``janitor profile create``) is prepared as a
    # Janitor agent before upstream seeds skills or default plugins; the gateway gets the
    # same hook from the plugin's ``register()`` (overlay touchpoint profile-create-hooks).
    from hermes_cli.profile_provision import register_create_hook
    from janitor.profile_ensure import on_profile_created

    register_create_hook(on_profile_created)

    # Monkey-patch ``hermes update`` so it pulls from the Janitor fork only.
    import hermes_cli.main as _hermes_main_mod

    _hermes_main_mod.cmd_update = _janitor_cmd_update

    # `janitor profile create`: the new agent is born as a Janitor agent (F8-22).
    # Only a directory this command creates is completed: one that existed
    # before it is never touched, whatever upstream did with the argv.
    profile_create = _profile_create_args(sys.argv)
    new_profile = _profile_to_create(profile_create)

    from hermes_cli.main import main as hermes_main

    rc = hermes_main()
    if new_profile is not None and _was_created(new_profile):
        rc = rc or _finish_profile_create(profile_create, new_profile)
    sys.exit(rc)


if __name__ == "__main__":
    main()
