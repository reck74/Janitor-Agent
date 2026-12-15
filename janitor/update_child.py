"""The steps of ``janitor update`` that need the engine's own code, one process each.

``janitor/update_core.py`` (the parent, P0) moves the checkout with git and holds the
update lock, using the standard library only: it never imports code the pull brings.
Every step below runs from the tree it acts on, launched as a file::

    <python> -I -S -u -X utf8 <root>/janitor/update_child.py <step> <request.json> <result.json>

so each step executes the checkout as it is on disk at that moment (the previous
version before the move, the new one after it). The request and the result are JSON
files (``"schema": 1``); the result always carries ``ok`` and, on failure, ``error``
(Spanish, shown to the user) and ``failed_step``. Upstream output goes to the parent's
log file, never to the user's terminal.

Steps, and the interpreter they need:

* ``state`` (stdlib, the parent's Python): the selected dependency generation, the
  interpreter and environment the dependency steps run with, and upstream's refusal to
  update a checkout another user owns.
* ``sync`` (stdlib, the parent's Python): PM's tools and dependency generation for the
  checkout as it is now (upstream's ``update_completion._prepare`` without its tail).
  Plugins are never evicted: an incompatible one fails the step, before any config
  changes, so a rollback has nothing of the user's to put back.
* ``prepare`` (dependencies, previous version): upstream's pre-update backup and the
  pause of this install's gateways (``update_cmd_posix_pause`` / the Windows pause).
* ``probe`` (dependencies): imports the entry modules and checks the loaded generation is
  the selected one. Never repairs anything: the parent sets
  ``HERMES_DISABLE_LAZY_INSTALLS`` so ``hermes_bootstrap.prepare_launch`` stays out of it.
* ``finish`` (dependencies, after the commit point): the checkout's own launchers (never
  ``publish_launchers``/``expose_cli``: no ``hermes`` command reaches the PATH) and the
  ``janitor`` command (``janitor.seed.ensure_command_link``, the helper the installer
  shares, so a Python repin reaches it), the
  products (TUI, web), the config migration of every profile, the Janitor skill catalog
  and the install stamp. Upstream's maintenance routine (bundled skills, default plugins,
  model catalog) never runs.
* ``resume`` (dependencies): starts the gateways ``prepare`` paused, restarts the ones the
  pause left on the old code and verifies the fleet serves this checkout.

The login service the installer sets up (F10-49) keeps upstream's name for this home
(``hermes-gateway-<hash>``, ``ai.hermes.gateway-<hash>``, ``Hermes_Gateway_<hash>``; owner's
exception to directive #5), so upstream's pause and restart find it with no Janitor code:
systemd by the ``hermes-gateway*`` listing and the unit's ``HERMES_HOME`` being in the
update's scope, launchd by ``legacy_launchd_labels_for_install`` (a plist pinning this
root), Windows by the task name ``get_task_name`` derives.

Only the standard library is imported at module level.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SCHEMA = 1

#: Entry modules a launch of the new version imports; a probe that cannot import them
#: means the version cannot start.
PROBE_MODULES = (
    "hermes_cli.main",
    "gateway.run",
    "run_agent",
    "janitor.plugin",
    "janitor.update_core",
    "janitor.home",
)

#: Upstream's ``support_floor_message()`` text: a config still behind after a migration is
#: only acceptable when upstream says it is too old to migrate.
_SUPPORT_FLOOR_MARKERS = ("predates version", "no longer be auto-migrated")


class StepFailed(Exception):
    """A step failed in a way the parent reports by name."""

    def __init__(self, failed_step: str, message: str) -> None:
        super().__init__(message)
        self.failed_step = failed_step


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Process setup
# ---------------------------------------------------------------------------


def _bootstrap(root: Path, *, dependencies: bool) -> None:
    """Make the checkout importable (``-I -S`` keeps it off ``sys.path``); with
    ``dependencies``, activate the selected generation before any third-party import,
    as upstream's prepared completion child does."""
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from hermes_agent.compat import install
    except ImportError:
        pass
    else:
        install()
    if dependencies:
        from pm.environments import activate_dependencies

        activate_dependencies(root)


def _join_checkout_lock(root: Path) -> None:
    """Join the parent's checkout lock so the processes this step starts stay in the
    update's custody: POSIX finds the descriptor the parent passed; Windows, where nothing
    is inherited, takes a lease byte of its own (as upstream's completion children do)."""
    try:
        from hermes_cli.update_lock import _acquire_checkout
    except ImportError:
        return
    refused = _acquire_checkout(root)
    if refused is not None and sys.platform == "win32":
        raise RuntimeError("no se pudo unir al bloqueo de la actualización "
                           f"({refused.reason or f'lo tiene el proceso {refused.pid}'})")


def _selection(root: Path) -> str | None:
    from pm.environments import committed_venv

    selected = committed_venv(root)
    return str(selected) if selected is not None else None


def _dependency_python(root: Path) -> str:
    """The interpreter a launch of this checkout runs on: PM's store Python (what the
    installed launchers exec), else the selected generation's, else this one."""
    try:
        from hermes_cli._launchers import resolve_store_python
    except ImportError:
        store = None
    else:
        store = resolve_store_python(root)
    if store is not None and Path(store).exists():
        return str(store)
    from pm.environments import project_python

    python = project_python(root)
    return str(python) if python.exists() else sys.executable


def _launch_facts(root: Path) -> dict:
    from pm.environments import activation_environment

    return {"selection": _selection(root), "python": _dependency_python(root),
            "env": activation_environment(root)}


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------


def step_state(root: Path, request: dict) -> dict:
    """What a rollback must restore, read before the checkout moves."""
    from hermes_cli.venv_sync import refuse_foreign_owned_venv

    try:
        refuse_foreign_owned_venv(root)
    except RuntimeError as exc:
        raise StepFailed("ownership", "otro usuario es dueño de una parte de la instalación; "
                         f"no se cambió nada ({exc})") from exc
    try:
        facts = _launch_facts(root)
    except RuntimeError as exc:
        # An unreadable record: the update can still repair it, but nothing can be
        # verified against it afterwards.
        return {"ok": True, "selection": None, "selection_error": str(exc),
                "python": sys.executable, "env": None}
    return {"ok": True, **facts}


def step_sync(root: Path, request: dict) -> dict:
    import pm
    from pm.client import ensure_tools_for_sync
    from pm.extras import first_generation_selection
    from hermes_cli.venv_sync import record_failed_sync

    _join_checkout_lock(root)
    try:
        ensure_tools_for_sync()
        pm.sync_venv(first_generation_selection(root), explicit=True, project_root=root,
                     evict_incompatible_plugins=False)
    except Exception as exc:
        record_failed_sync(root)
        raise StepFailed("python_deps", f"no se pudieron instalar las dependencias: {exc}") from exc
    if not pm.venv_is_current(project_root=root):
        raise StepFailed("python_deps", "las dependencias siguen sin corresponder a esta versión")
    return {"ok": True, **_launch_facts(root)}


def step_prepare(root: Path, request: dict) -> dict:
    """Backup, then pause. A pause that cannot finish is upstream's protection, not a gate:
    it restarts what it stopped and the update goes on; only a refusal stops the update.

    Once ``arm_pause`` returned a token, the result carries it whatever happens next (an
    exception in the pause or after it included): the parent records it and resumes what
    it names; a step that died without it would leave those gateways stopped."""
    result: dict = {"ok": True, "token": None, "backup": None}
    refused = None
    try:
        if request.get("backup_args") is not None:
            import argparse

            from hermes_cli.update_cmd_maint import _run_pre_update_backup

            result["backup"] = _run_pre_update_backup(argparse.Namespace(**request["backup_args"]))
        if request.get("pause"):
            from hermes_cli import update_cmd_posix_pause as posix
            from hermes_cli.update_cmd_windows import _pause_windows_gateways_for_update

            result["token"] = _pause_windows_gateways_for_update() or posix.arm_pause(no_gateway_restart=False)
            token = result["token"]
            refused = posix.pause_at_commit_point() if token and token.get("platform") == "posix" else None
    except Exception as exc:  # health: allow BLE001 -- the token must reach the parent; the failure is reported by name
        result.update(ok=False, failed_step="prepare", error=f"{type(exc).__name__}: {exc}")
    finally:
        result["paused"] = _paused_entries(result.get("token"))  # the pause fills the token in place
    if refused:
        result.update(ok=False, failed_step="gateway_pause", error=f"no se pudieron pausar los gateways: {refused}")
    return result


def _paused_entries(token: dict | None) -> list[dict]:
    """Identity of each paused gateway (what ``resume`` must bring back)."""
    entries = []
    for entry in (token or {}).get("posix_units") or []:
        entries.append({"pid": entry.get("pid"), "home": entry.get("home"),
                        "unit": entry.get("unit") or entry.get("label"), "scope": entry.get("scope")})
    for entry in (token or {}).get("unmapped") or []:
        if entry.get("argv"):
            entries.append({"pid": entry.get("pid"), "home": entry.get("home"), "unit": None, "scope": None})
    return entries


def step_probe(root: Path, request: dict) -> dict:
    import importlib

    for name in PROBE_MODULES:
        try:
            importlib.import_module(name)
        except BaseException as exc:
            raise StepFailed("probe", f"la versión no arranca: falla al importar {name} ({exc})") from exc
    expected = request.get("selection")
    selected = _selection(root)
    if expected is not None and selected != expected:
        raise StepFailed("probe", "el entorno seleccionado no es el que se instaló "
                         f"({selected} en vez de {expected})")
    if selected is not None:
        from pm.environments import site_packages

        site = Path(site_packages(Path(selected))).resolve()
        if not any(Path(entry).resolve() == site for entry in sys.path if entry):
            raise StepFailed("probe", f"el proceso no cargó el entorno seleccionado ({selected})")
    return {"ok": True, "selection": selected}


def config_migration(check, migrate, due=None) -> list[str]:
    """Config migration of one home, upstream helpers injected.

    ``check()`` returns ``(current, latest)``; ``migrate()`` upstream's results dict; ``due``
    (default: ``current < latest``) upstream's ``migration_due``. Returns the warnings to
    show. Before migrating, a version that cannot be read leaves the config untouched with
    a warning (the update must not rewrite a file it cannot read). After migrating, every
    non-success raises ``StepFailed("config_migration")``: a check that fails or returns
    something invalid, a migration that raises or reports a failed step, and a config left
    behind without upstream's support-floor explanation, or ahead of what the engine knows.
    """

    def read() -> tuple[int, int]:
        try:
            value = check()
        except Exception as exc:
            raise StepFailed("config_migration", f"no se pudo leer la versión de la configuración ({exc})") from exc
        if not (isinstance(value, tuple) and len(value) == 2 and all(
                isinstance(v, int) and not isinstance(v, bool) for v in value)):
            raise StepFailed("config_migration", f"la versión de la configuración no es válida ({value!r})")
        return value

    try:
        current, latest = read()
    except StepFailed as exc:
        return [f"{exc}; la configuración se deja como está"]
    if not (due(current, latest) if due is not None else current < latest):
        return []  # current, or written by a newer engine: left as it is
    try:
        results = migrate()
    except Exception as exc:
        raise StepFailed("config_migration", f"la migración de la configuración falló ({exc})") from exc
    results = results if isinstance(results, dict) else {}
    warnings = [str(w) for w in results.get("warnings") or [] if w]
    if results.get("failed_step") is not None:
        raise StepFailed("config_migration", f"la migración de la configuración se paró en {results['failed_step']}")
    after, latest_after = read()
    if after > latest_after:
        raise StepFailed("config_migration",
                         f"tras migrar, la configuración quedó en v{after}, por encima de v{latest_after}")
    if after < latest_after and not any(m in w.lower() for w in warnings for m in _SUPPORT_FLOOR_MARKERS):
        raise StepFailed("config_migration",
                         f"la configuración sigue en v{after} (objetivo v{latest_after}) sin un motivo conocido")
    return warnings


def _migrate_configs() -> list[str]:
    from hermes_cli.config import check_config_version, migrate_config
    from hermes_cli.config_migrations import migration_due
    from hermes_cli.update_cmd_config import _migrate_sibling_profile_configs

    warnings = config_migration(lambda: check_config_version(raise_on_parse_error=True),
                                lambda: migrate_config(interactive=False, quiet=True), migration_due)
    stopped: dict[str, int] = {}
    _migrate_sibling_profile_configs(stopped=stopped)
    if stopped:
        names = ", ".join(sorted(stopped))
        raise StepFailed("config_migration", f"no se pudo migrar la configuración de: {names}")
    return warnings


def _reapply_skill_catalog() -> list[str]:
    """Every Janitor home's ``skills.external_dirs`` from this version's catalog (absolute
    paths into the checkout). Never fails the update."""
    try:
        from hermes_constants import get_hermes_home
        from janitor.catalog import janitor_homes
        from janitor.migrations import migrate_and_apply_catalog

        homes = janitor_homes(Path(get_hermes_home()))
        # Layout first (it maps retired skill ids), then the catalog, both under the home's lock.
        if not migrate_and_apply_catalog(homes, homes[0]):
            return ["no se reaplicó el catálogo de skills: otro proceso estaba poniendo al día el home; "
                    "se aplica en el próximo arranque"]
    except Exception as exc:  # health: allow BLE001 -- the catalog is re-applied on next start; the failure is reported as a warning
        return [f"no se reaplicó el catálogo de skills ({exc})"]
    return []


def step_finish(root: Path, request: dict) -> dict:
    """Everything after the commit point. Each part is attempted; the first that failed
    names the step the next ``janitor update`` finishes."""
    _join_checkout_lock(root)
    failures: list[StepFailed] = []
    warnings: list[str] = []

    def attempt(name: str, action) -> None:
        try:
            warnings.extend(action() or [])
        except StepFailed as exc:
            failures.append(exc)
        except Exception as exc:  # health: allow BLE001 -- every finish step runs; any failure is recorded as a named StepFailed
            failures.append(StepFailed(name, str(exc) or type(exc).__name__))

    def launchers() -> list[str]:
        from hermes_cli._launchers import ensure_install_launchers
        from janitor.seed import ensure_command_link

        local = root / ".hermes" / "bin"
        ensure_install_launchers(root, local)  # out_dir == the checkout's own: nothing reaches the PATH
        published = ensure_command_link(Path.home() / ".local" / "bin", root)
        if published.startswith("kept: "):
            return [f"no se publicó el comando janitor ({published.removeprefix('kept: ')})"]
        return []

    def products() -> None:
        from hermes_cli.source_build import ProductBuildError, build_update_products

        try:
            build_update_products(root, desktop=False)
        except ProductBuildError as exc:
            names = ", ".join(name for name, _error in exc.failures)
            raise StepFailed("node_deps", f"fallaron: {names}") from exc

    def stamp() -> None:
        from hermes_cli.source_stamp import write_source_stamp
        from hermes_cli.venv_sync import clear_completion, collect_superseded_generations

        collect_superseded_generations(root)
        if write_source_stamp(root) is None:
            raise StepFailed("stamp", "git no identifica la versión instalada")
        clear_completion(root)

    attempt("launchers", launchers)
    attempt("node_deps", products)
    attempt("config_migration", _migrate_configs)
    warnings.extend(_reapply_skill_catalog())
    if not failures:
        attempt("stamp", stamp)  # the stamp says "this commit is complete": only when it is
    if failures:
        first = failures[0]
        return {"ok": False, "failed_step": first.failed_step, "warnings": warnings,
                "error": "; ".join(f"{f.failed_step}: {f}" for f in failures)}
    return {"ok": True, "warnings": warnings}


def _gateways_in_update_scope(home: Path) -> list[tuple[int, Path | None]]:
    """``(pid, checkout)`` of every running gateway upstream's restart would touch."""
    from hermes_cli.dashboard_procs import _hermes_home_for_pid
    from hermes_cli.gateway import find_gateway_pids, find_profile_gateway_processes
    from hermes_cli.update_fleet_scope import partition_gateway_pids_by_scope
    from hermes_cli.update_receipt import _gateway_code_root

    pids = list(find_gateway_pids(all_profiles=True))
    mapped = {proc.pid for proc in find_profile_gateway_processes() if proc.pid in pids}
    owned, _other_homes = partition_gateway_pids_by_scope([pid for pid in pids if pid not in mapped])
    rows = []
    for pid in pids:
        if pid not in mapped and pid not in owned:
            continue
        try:
            gateway_home = _hermes_home_for_pid(pid)
        except Exception:  # health: allow BLE001 -- an unreadable process home falls back to the update's own home
            gateway_home = None
        rows.append((pid, _gateway_code_root(pid, Path(gateway_home) if gateway_home else home)))
    return rows


def restart_fleet(root: Path, home: Path, gateway_mode: bool) -> tuple[list[dict], list[str]]:
    """Upstream's fleet restart onto this checkout, then its verification. Returns the rows
    still on old code and the notices. Never restarts when a gateway of this home runs
    from another checkout: upstream would relaunch it with this install's interpreter."""
    from hermes_cli.update_cmd_fleet import _restart_gateway_fleet_after_update
    from hermes_cli.update_cmd_fleet_verify import _collect_fleet_snapshot

    notices: list[str] = []
    gateways = _gateways_in_update_scope(home)
    if not gateways:
        return [], notices
    ours = root.resolve()
    foreign = [(pid, where) for pid, where in gateways if where is None or Path(where).resolve() != ours]
    if foreign:
        for pid, where in foreign:
            notices.append(f"PID {pid}: corre desde {where or 'una instalación que no se pudo identificar'}; no se toca")
        return [], notices
    outcome = _restart_gateway_fleet_after_update(None, gateway_mode)
    if getattr(outcome, "incomplete", False):
        notices.append("el reinicio de los gateways quedó a medias")
    expected = bool(getattr(outcome, "restarted_services", None) or getattr(outcome, "killed_pids", None)
                    or getattr(outcome, "relaunched_profiles", None))
    rows = _collect_fleet_snapshot(outcome, expected) or []
    return [row for row in rows if isinstance(row, dict) and row.get("state") == "stale"], notices


def _fleet_runs_stale_code() -> bool:
    from hermes_cli.update_receipt import collect_fleet_versions

    return any(row.get("state") == "stale" for row in collect_fleet_versions())


def step_resume(root: Path, request: dict) -> dict:
    """Start the paused gateways and check each one serves its home again; then, when the
    checkout moved (or a gateway still runs old code), the fleet restart."""
    from hermes_constants import get_hermes_home

    _join_checkout_lock(root)
    home = Path(get_hermes_home())
    token = request.get("token")
    down: list[dict] = []
    notices: list[str] = []
    if token:
        from hermes_cli.update_cmd_windows import _resume_windows_gateways_after_update

        try:
            _resume_windows_gateways_after_update(token)
        except Exception as exc:  # health: allow BLE001 -- a gateway that does not resume is reported, never aborts the finished update
            notices.append(f"no se reanudó todo lo pausado ({exc})")
        from gateway.status import live_gateway_pid_for_home

        for entry in request.get("paused") or []:
            if entry.get("home") and live_gateway_pid_for_home(Path(entry["home"])) is None:
                down.append(entry)
    stale: list[dict] = []
    if request.get("restart_fleet") or (request.get("check_stale") and _fleet_runs_stale_code()):
        stale, more = restart_fleet(root, home, bool(request.get("gateway_mode")))
        notices.extend(more)
    ok = not down and not stale
    return {"ok": ok, "down": down, "stale": stale, "notices": notices,
            **({} if ok else {"failed_step": "gateway_restart", "error": "hay gateways sin el código nuevo"})}


STEPS = {
    # name: (function, needs the dependency generation)
    "state": (step_state, False),
    "sync": (step_sync, False),
    "prepare": (step_prepare, True),
    "probe": (step_probe, True),
    "finish": (step_finish, True),
    "resume": (step_resume, True),
}


def _write_result(path: Path, result: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(result, default=str), encoding="utf-8")
    os.replace(tmp, path)


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[0] not in STEPS:
        print(f"uso: update_child.py {{{','.join(STEPS)}}} <petición.json> <resultado.json>", file=sys.stderr)
        return 2
    step, request_path, result_path = argv[0], Path(argv[1]), Path(argv[2])
    request = json.loads(request_path.read_text(encoding="utf-8"))
    root = project_root()
    if request.get("schema") != SCHEMA or Path(request.get("root", "")).resolve() != root:
        _write_result(result_path, {"schema": SCHEMA, "step": step, "ok": False, "failed_step": step,
                                    "error": "la petición no corresponde a esta instalación"})
        return 2
    function, dependencies = STEPS[step]
    code = 0
    try:
        _bootstrap(root, dependencies=dependencies)
        result = function(root, request)
    except KeyboardInterrupt:
        result, code = {"ok": False, "failed_step": step, "error": "cancelado", "interrupted": True}, 130
    except StepFailed as exc:
        result = {"ok": False, "failed_step": exc.failed_step, "error": str(exc)}
    except BaseException as exc:  # health: allow BLE001 -- top-level child boundary: every outcome becomes the JSON result the parent reads
        result = {"ok": False, "failed_step": step, "error": f"{type(exc).__name__}: {exc}"}
    if not result.get("ok") and code == 0:
        code = 1
    _write_result(result_path, {"schema": SCHEMA, "step": step, **result})
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
