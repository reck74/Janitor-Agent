#!/usr/bin/env python3
"""Guided holographic install for Janitor: preflight, install-plugin, activate, verify, rollback.

Every command prints ONE JSON document on stdout and human hints in Spanish on stderr.

holographic (local fact store: one SQLite file per profile, no server, no Docker, no API key) left
the engine in v1.0.4: it is the catalog plugin ``holographic`` (``plugin-catalog/holographic.yaml``,
third-party code maintained outside Nous), installed into the profile's ``plugins/`` at the commit
pinned here (``PLUGIN_SHA``) through the engine's own ``janitor plugins install``.

Two steps, as the Honcho skill does: ``install-plugin`` downloads the code disabled and without
Python packages; ``activate`` prepares the packages through the engine's PM (the same call
``janitor plugins install --enable`` makes for a memory provider) and only then sets
``memory.provider: holographic``, recording what was there before so ``rollback`` can go back to
the built-in memory. Nothing here deletes the facts holographic stored, removes the plugin or runs
``sudo``.

Exit codes: 0 ok, 1 refused or failed (``ok: false`` + ``reason``), 2 usage/environment.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SKILL_DIR.parents[3]
# Before any engine import (hermes_yaml, hermes_platform, pm): the script runs as a file, so only its
# own directory is on sys.path until this line.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SCHEMA_VERSION = 1
# The catalog entry Hermes reviewed (plugin-catalog/holographic.yaml): same repository and commit, so
# the install is a catalog install and not a custom source. Moved only after reviewing a new pin.
PLUGIN_NAME = "holographic"
PLUGIN_REPO = "https://github.com/itpartypattaya/hermes-plugin-holographic"
PLUGIN_SHA = "8e91e977510312e7208b649022662d4344a7065b"  # hermes-plugin-holographic 0.41.0
PLUGIN_VERSION = "0.41.0"
# What the user is told before downloading (measured on the pinned commit): the plugin tree with its
# word-form dictionaries, and the Python packages its pyproject declares.
PLUGIN_SIZE_MB = 35
DEPENDENCIES = ("numpy", "snowballstemmer")
# The provider's settings and default store (the names it kept from its in-tree days).
CONFIG_SECTION = "hermes-memory-store"
DEFAULT_DB = "$HERMES_HOME/memory_store.db"
EXTRA_STORES = ("holographic-users", "holographic-chats")
REEXEC_GUARD = "JANITOR_HOLOGRAPHIC_SETUP_REEXEC"


# ── output ────────────────────────────────────────────────────────────────


def hint(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def finish(doc: dict) -> int:
    doc.setdefault("schema_version", SCHEMA_VERSION)
    print(json.dumps(doc, ensure_ascii=False, indent=2, default=str), flush=True)
    return 0 if doc.get("ok", True) else 1


def refuse(command: str, reason: str, **extra) -> int:
    return finish({"command": command, "ok": False, "reason": reason, **extra})


@contextlib.contextmanager
def quiet_stdout():
    """Hermes writers print progress on stdout; keep stdout for our JSON only."""
    with contextlib.redirect_stdout(sys.stderr):
        yield


def run(argv: list[str], *, timeout: float, env: dict, cwd: str):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd,
                              check=False)
    except FileNotFoundError:
        return subprocess.CompletedProcess(argv, 127, "", f"{argv[0]}: not found")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 124, "", f"{argv[0]}: timed out after {timeout}s")


def tail(text: str, lines: int = 30) -> list[str]:
    return text.splitlines()[-lines:] if text else []


def timestamp() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


# ── homes and files ─────────────────────────────────────────────────────


class Homes:
    def __init__(self, profile: Path) -> None:
        self.profile = profile
        self.config_file = profile / "config.yaml"
        self.plugins_dir = profile / "plugins"
        self.plugin_dir = self.plugins_dir / PLUGIN_NAME
        self.state_file = profile / "janitor" / "holographic" / "state.json"


def resolve_homes() -> Homes | None:
    raw = (os.environ.get("HERMES_HOME") or "").strip()
    return Homes(Path(raw).expanduser()) if raw else None


def load_state(homes: Homes) -> dict:
    try:
        data = json.loads(homes.state_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(homes: Homes, state: dict) -> None:
    homes.state_file.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(homes.state_file.parent), prefix=".state.json.")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, homes.state_file)


def read_user_config(homes: Homes) -> tuple[dict | None, str | None]:
    """Raw config.yaml (not merged with defaults). (None, reason) when it cannot be read."""
    if not homes.config_file.exists():
        return {}, None
    try:
        import hermes_yaml as yaml
    except ImportError:  # not the engine's interpreter (hermes_yaml needs ruamel.yaml)
        return None, "hermes_yaml_unavailable"
    try:
        data = yaml.safe_load(homes.config_file.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        return None, f"config_unreadable: {exc.__class__.__name__}"
    return (data if isinstance(data, dict) else {}), None


def memory_provider(cfg: dict | None) -> tuple[str | None, bool]:
    """(provider, present). Missing key or empty string = built-in memory; None = unreadable."""
    if cfg is None:
        return None, False
    memory = cfg.get("memory")
    if not isinstance(memory, dict) or "provider" not in memory:
        return "", False
    return str(memory.get("provider") or ""), True


def data_status(homes: Homes, cfg: dict | None) -> dict:
    """Where holographic keeps (or will keep) this profile's facts. Read-only; never opened."""
    plugins = (cfg or {}).get("plugins")
    section = plugins.get(CONFIG_SECTION) if isinstance(plugins, dict) else None
    raw = (section.get("db_path") if isinstance(section, dict) else None) or DEFAULT_DB
    expanded = str(raw).replace("$HERMES_HOME", str(homes.profile)).replace("${HERMES_HOME}", str(homes.profile))
    db = Path(os.path.expanduser(expanded))
    if not db.is_absolute():
        db = homes.profile / db
    extra = [str(db.parent / name) for name in EXTRA_STORES if (db.parent / name).is_dir()]
    return {"db_path": str(db), "exists": db.is_file(), "other_stores": extra}


def plugin_status(homes: Homes) -> dict:
    """The plugin in the profile's ``plugins/`` and the commit the engine recorded for it
    (``plugins/.install-metadata.json``). Read-only."""
    record: dict = {}
    with contextlib.suppress(OSError, ValueError):
        meta = json.loads((homes.plugins_dir / ".install-metadata.json").read_text(encoding="utf-8"))
        if isinstance(meta, dict) and isinstance(meta.get(PLUGIN_NAME), dict):
            record = meta[PLUGIN_NAME]
    revision = str(record.get("revision") or "").lower() or None
    return {"installed": (homes.plugin_dir / "__init__.py").is_file(), "path": str(homes.plugin_dir),
            "revision": revision, "pin": PLUGIN_SHA, "at_pin": revision == PLUGIN_SHA,
            "version": PLUGIN_VERSION, "repo": PLUGIN_REPO}


# ── engine runtime ──────────────────────────────────────────────────────


def hermes_runtime_available() -> bool:
    try:
        import hermes_constants
        import hermes_yaml
        return True
    except ImportError:
        return False


def find_hermes_python() -> list[str] | None:
    """argv prefix of the engine's interpreter, as the engine's own launchers resolve it
    (``pm.environments``: stdlib + hermes_constants). None when it does not exist."""
    try:
        from pm.environments import selected_venv, venv_command

        argv = venv_command(REPO_ROOT, selected_venv(REPO_ROOT))
    except Exception:  # health: allow BLE001 -- an install tree PM cannot read: no engine to re-launch under
        return None
    return argv if argv and Path(argv[0]).is_file() and os.access(argv[0], os.X_OK) else None


def ensure_runtime() -> None:
    """Re-run under the engine's interpreter when this one cannot import the engine."""
    if hermes_runtime_available() or os.environ.get(REEXEC_GUARD):
        return
    argv = find_hermes_python()
    if not argv or Path(argv[0]).resolve() == Path(sys.executable).resolve():
        return
    os.environ[REEXEC_GUARD] = "1"
    command = [*argv, str(Path(__file__).resolve()), *sys.argv[1:]]
    if os.name == "nt":  # execv on Windows detaches: the caller would lose the child's output
        raise SystemExit(subprocess.call(command))  # health: allow HX006 -- re-runs this same script under the engine; it lasts as long as the script
    os.execv(argv[0], command)


def locate(name: str) -> str | None:
    from hermes_platform.resolver.core import locate_command

    found = locate_command(name).command
    return found[0] if found else None


def git_available() -> bool:
    from hermes_platform.resolver.git import resolve_usable_git

    return resolve_usable_git() is not None


def engine_command() -> list[str] | None:
    """How to run a ``janitor`` command for the active profile: the launcher on PATH, else the
    engine's interpreter running ``janitor.cli`` (what the app starts as its backend)."""
    launcher = locate("janitor")
    if launcher:
        return [launcher]
    if hermes_runtime_available():
        return [sys.executable, "-m", "janitor.cli"]
    return None


def engine_env(homes: Homes) -> dict[str, str]:
    env = dict(os.environ)
    env["HERMES_HOME"] = str(homes.profile)
    env.pop(REEXEC_GUARD, None)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(REPO_ROOT), env.get("PYTHONPATH", "")) if p)
    return env


def dependencies_present() -> dict[str, bool]:
    """Whether the engine's interpreter can already import each declared package (no download then)."""
    return {name: importlib.util.find_spec(name) is not None for name in DEPENDENCIES}


def engine_view(homes: Homes) -> dict:
    """What the engine itself sees of the provider: where it resolves, whether plugins.disabled
    parks it, and whether its declared packages import. Needs the engine's interpreter."""
    os.environ["HERMES_HOME"] = str(homes.profile)
    out: dict = {"resolves_to": None, "resolves_here": False, "turned_off": None, "dependencies": "unknown",
                 "missing": []}
    with quiet_stdout():
        from plugins.memory import find_provider_dir, parked_provider_notice

        provider_dir = find_provider_dir(PLUGIN_NAME)
        if provider_dir is None:
            return out
        out["resolves_to"] = str(provider_dir)
        out["resolves_here"] = provider_dir.resolve() == homes.plugin_dir.resolve()
        out["turned_off"] = parked_provider_notice(PLUGIN_NAME)
        with contextlib.suppress(Exception):
            from hermes_cli.plugins_loader import installed_in_selected_environment, missing_dependencies_in

            missing = list(missing_dependencies_in(provider_dir))
            out["missing"] = missing
            if not missing:
                out["dependencies"] = "ok"
            elif installed_in_selected_environment(missing):
                out["dependencies"] = "restart_required"
            else:
                out["dependencies"] = "missing"
    return out


# ── preflight ───────────────────────────────────────────────────────────


def recommendation_for(provider: str | None, plugin: dict, blockers: list[str], engine: dict | None) -> str:
    if blockers:
        return "blocked"
    if provider == PLUGIN_NAME:
        return "already-active" if plugin["installed"] else "repair"
    if not plugin["installed"]:
        return "install"
    if not plugin["at_pin"]:
        return "not-at-pin"
    if engine and engine.get("turned_off"):
        return "turned-off"
    return "activate"


def cmd_preflight(args, homes: Homes) -> int:
    cfg, cfg_error = read_user_config(homes)
    provider, provider_present = memory_provider(cfg)
    plugin = plugin_status(homes)
    runtime = hermes_runtime_available()
    blockers = []
    if not runtime:
        blockers.append("hermes_runtime_missing")
    elif cfg_error:
        blockers.append("config_unreadable")
    if not plugin["installed"]:
        if not git_available():
            blockers.append("git_missing")
        if engine_command() is None:
            blockers.append("janitor_command_missing")
    engine = engine_view(homes) if runtime and plugin["installed"] else None
    if plugin["installed"] and not plugin["at_pin"]:
        hint(f"El plugin holographic instalado no está en el commit fijado ({plugin['revision'] or 'desconocido'}): "
             "no se activa sin tu decisión.")
    for blocker in blockers:
        hint(f"holographic: bloqueado por {blocker}")
    return finish({
        "command": "preflight", "ok": True,
        "home": str(homes.profile),
        "plugin": plugin,
        "engine": engine,
        "download": {"repo": PLUGIN_REPO, "commit": PLUGIN_SHA, "version": PLUGIN_VERSION,
                     "approx_mb": PLUGIN_SIZE_MB, "dependencies": list(DEPENDENCIES),
                     "dependencies_present": dependencies_present() if runtime else None},
        "memory": {"provider": provider, "provider_set": provider_present, "built_in": provider == "",
                   "config_path": str(homes.config_file), "config_error": cfg_error},
        "data": data_status(homes, cfg),
        "activation_record": {"present": bool(load_state(homes).get("activated_at"))},
        "hermes_runtime": runtime,
        "blockers": blockers,
        "recommendation": recommendation_for(provider, plugin, blockers, engine),
    })


# ── install-plugin ──────────────────────────────────────────────────────


def install_argv(repair: bool) -> list[str]:
    """``--no-deps`` leaves the plugin disabled and without packages until ``activate``. The engine
    refuses it while ``memory.provider`` already names holographic (the selected provider joins PM's
    selection), so that repair prepares the packages now (``--yes-deps``) without touching the config."""
    deps = ["--yes-deps", "--no-enable"] if repair else ["--no-deps"]
    return ["plugins", "install", PLUGIN_NAME, "--ref", PLUGIN_SHA, *deps]


def cmd_install_plugin(args, homes: Homes) -> int:
    before = plugin_status(homes)
    if before["installed"]:
        if not before["at_pin"]:
            hint(f"holographic ya está instalado en otro commit ({before['revision'] or 'desconocido'}): "
                 "se deja como está y no se activa sin tu decisión.")
            return refuse("install-plugin", "plugin_not_at_pin", plugin_action="present", plugin=before)
        return finish({"command": "install-plugin", "ok": True, "plugin_action": "present", "plugin": before})
    if not git_available():
        return refuse("install-plugin", "git_missing", plugin=before)
    argv = engine_command()
    if argv is None:
        return refuse("install-plugin", "janitor_command_missing", plugin=before)
    cfg, _ = read_user_config(homes)
    repair = memory_provider(cfg)[0] == PLUGIN_NAME
    command = install_argv(repair)
    shown = f"janitor {' '.join(command)}"
    hint(f"{shown}  (descarga {PLUGIN_REPO}, commit {PLUGIN_SHA[:12]}) ...")
    proc = run([*argv, *command], timeout=args.timeout, env=engine_env(homes), cwd=str(homes.profile))
    after = plugin_status(homes)
    if proc.returncode != 0 or not after["installed"]:
        return refuse("install-plugin", "plugin_install_failed", command_run=shown, exit_code=proc.returncode,
                      log=tail((proc.stdout or "") + (proc.stderr or "")), plugin=after)
    if not after["at_pin"]:
        # Disabled and, unless memory.provider already named holographic (a repair), not selected.
        hint(f"La descarga no quedó en el commit fijado ({after['revision'] or 'desconocido'}): no se activa."
             + (" memory.provider ya nombra holographic: pide un rollback antes de abrir otra sesión." if repair else ""))
        return refuse("install-plugin", "plugin_not_at_pin", plugin_action="installed", command_run=shown,
                      plugin=after, memory_provider_selected=repair)
    return finish({"command": "install-plugin", "ok": True, "plugin_action": "installed", "command_run": shown,
                   "plugin": after, "dependencies": "prepared" if repair else "on_activate",
                   "memory_provider_changed": False})


# ── activate / verify / rollback ────────────────────────────────────────


def verify_active(homes: Homes) -> dict:
    """The configuration on disk as the next session will load it."""
    cfg, cfg_error = read_user_config(homes)
    provider, _ = memory_provider(cfg)
    plugin = plugin_status(homes)
    out: dict = {"memory_provider": provider, "plugin": plugin, "data": data_status(homes, cfg)}
    engine = engine_view(homes) if plugin["installed"] else None
    out["engine"] = engine
    checks = (
        (cfg_error is not None, "config_unreadable"),
        (provider != PLUGIN_NAME, "not_active"),
        (not plugin["installed"], "plugin_not_installed"),
        (engine is not None and engine["resolves_to"] is None, "provider_not_found"),
        (engine is not None and not engine["resolves_here"], "provider_resolves_elsewhere"),
        (engine is not None and bool(engine["turned_off"]), "plugin_turned_off"),
        (engine is not None and engine["dependencies"] == "missing", "dependencies_missing"),
    )
    reason = next((code for failed, code in checks if failed), None)
    out["ok"] = reason is None
    if reason:
        out["reason"] = reason
    return out


def activation_refusal(homes: Homes, cfg_error: str | None,
                       accepted_revision: str | None = None) -> tuple[str, dict] | None:
    """Why activation must not start (nothing changed yet), or None. A plugin at another commit
    than the pin is activated only if the user accepted that exact commit."""
    if cfg_error:
        return "config_unreadable", {"error": cfg_error}
    plugin = plugin_status(homes)
    if not plugin["installed"]:
        hint("Falta el plugin holographic en este perfil: primero install-plugin. No se ha tocado nada.")
        return "plugin_not_installed", {"plugin": plugin}
    accepted = (accepted_revision or "").strip().lower()
    if not plugin["at_pin"] and not (plugin["revision"] and accepted == plugin["revision"]):
        hint(f"holographic está en otro commit ({plugin['revision'] or 'desconocido'}): no se activa sin tu "
             "decisión. No se ha tocado nada.")
        return "plugin_not_at_pin", {"plugin": plugin}
    engine = engine_view(homes)
    if engine["resolves_to"] is None:
        return "provider_not_found", {"engine": engine, "plugin": plugin}
    if not engine["resolves_here"]:
        return "provider_resolves_elsewhere", {"engine": engine, "plugin": plugin}
    if engine["turned_off"]:
        return "plugin_turned_off", {"notice": engine["turned_off"], "plugin": plugin}
    return None


def cmd_activate(args, homes: Homes) -> int:
    if not hermes_runtime_available():
        return refuse("activate", "hermes_runtime_missing")
    cfg, cfg_error = read_user_config(homes)
    refusal = activation_refusal(homes, cfg_error, args.accept_plugin_revision)
    if refusal:
        return refuse("activate", refusal[0], **refusal[1])
    previous, previous_present = memory_provider(cfg)
    if previous == PLUGIN_NAME:
        return finish({"command": "activate", "ok": True, "already_active": True, "changed": [],
                       "post_check": verify_active(homes)})

    from hermes_cli.config import set_config_value
    from hermes_cli.memory_setup import prepare_memory_provider_dependencies

    hint("Preparando las dependencias de holographic con el gestor del motor (puede descargar numpy) ...")
    try:
        with quiet_stdout():
            _, dependencies = prepare_memory_provider_dependencies(PLUGIN_NAME)
    except Exception as exc:  # health: allow BLE001 -- resolver conflict, no network, PM refusal
        hint("No se pudieron preparar las dependencias: config.yaml queda como estaba.")
        return refuse("activate", "plugin_dependencies_failed", error=f"{exc.__class__.__name__}: {exc}"[:400],
                      memory_provider=previous or "(memoria integrada)")
    with quiet_stdout():
        set_config_value("memory.provider", PLUGIN_NAME)
    plugin = plugin_status(homes)
    save_state(homes, {"activated_at": timestamp(), "previous_provider": previous,
                       "previous_provider_present": previous_present, "plugin_revision": plugin["revision"],
                       "dependencies": dependencies})
    return finish({"command": "activate", "ok": True, "already_active": False,
                   "changed": [f"{homes.config_file}: memory.provider={PLUGIN_NAME}"],
                   "previous_provider": previous or "(memoria integrada)", "dependencies": dependencies,
                   "post_check": verify_active(homes), "takes_effect": "next_session",
                   "state_file": str(homes.state_file)})


def cmd_verify(args, homes: Homes) -> int:
    if not hermes_runtime_available():
        return refuse("verify", "hermes_runtime_missing")
    return finish({"command": "verify", **verify_active(homes)})


def cmd_rollback(args, homes: Homes) -> int:
    """Back to the built-in memory (MEMORY.md / USER.md). Keeps the plugin, its settings and every
    fact store; a provider that was active before holographic is named, never switched back here."""
    if not hermes_runtime_available():
        return refuse("rollback", "hermes_runtime_missing")
    cfg, cfg_error = read_user_config(homes)
    if cfg_error:
        return refuse("rollback", "config_unreadable", error=cfg_error)
    current, _ = memory_provider(cfg)
    state = load_state(homes)
    changed = []
    if current == PLUGIN_NAME:
        from hermes_cli.config import unset_config_value

        with quiet_stdout():
            unset_config_value("memory.provider")
        changed.append(f"{homes.config_file}: memory.provider (memoria integrada)")
        if state.get("activated_at"):
            state["rolled_back_at"] = timestamp()
            save_state(homes, state)
    data = data_status(homes, cfg)
    kept = [path for path in (data["db_path"] if data["exists"] else None, *data["other_stores"]) if path]
    plugin = plugin_status(homes)
    if plugin["installed"]:
        kept.append(f"{plugin['path']} (plugin holographic, inactivo)")
    earlier = state.get("previous_provider")
    return finish({"command": "rollback", "ok": True, "changed": changed, "was_active": current == PLUGIN_NAME,
                   "memory_provider": "" if current == PLUGIN_NAME else current,
                   "provider_before_holographic": earlier if earlier and earlier != PLUGIN_NAME else None,
                   "kept_on_disk": kept, "data_removed": False, "takes_effect": "next_session"})


# ── CLI ─────────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="holographic_setup.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("preflight", help="Read-only: plugin, pinned commit, memory provider, blockers")
    p = sub.add_parser("install-plugin", help="Download the plugin at the pinned commit (disabled)")
    p.add_argument("--timeout", type=float, default=900, help="seconds for `janitor plugins install`")
    p = sub.add_parser("activate", help="Prepare its packages, then set memory.provider: holographic")
    p.add_argument("--accept-plugin-revision", metavar="COMMIT",
                   help="activate the installed plugin at this commit, not the pinned one (user's decision)")
    sub.add_parser("verify", help="Read-only: what the next session will load")
    sub.add_parser("rollback", help="Back to the built-in memory (keeps every fact and the plugin)")
    return parser


COMMANDS = {"preflight": cmd_preflight, "install-plugin": cmd_install_plugin, "activate": cmd_activate,
            "verify": cmd_verify, "rollback": cmd_rollback}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    homes = resolve_homes()
    if homes is None:
        hint("HERMES_HOME no está definido: ejecútalo desde Janitor (terminal del agente).")
        finish({"command": args.command, "ok": False, "reason": "hermes_home_unset"})
        return 2
    os.environ["HERMES_HOME"] = str(homes.profile)
    ensure_runtime()
    return COMMANDS[args.command](args, homes)


if __name__ == "__main__":
    raise SystemExit(main())
