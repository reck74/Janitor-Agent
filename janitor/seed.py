"""Seed a Janitor home: minimal ``config.yaml``, ``SOUL.md``, skin, no upstream skills.

Called by the ``janitor`` launcher before Hermes is imported and by the config
stage of ``scripts/install.sh`` (the path the desktop app takes), so a fresh
machine ends up with a working Janitor home whichever entry point ran first.

Idempotent, and it never overwrites what the user wrote:

* ``config.yaml`` is written only when missing or byte-equal to upstream's
  ``cli-config.yaml.example`` (what ``install.sh`` copies in before this runs).
  Any other file is the user's.
* ``SOUL.md`` is written when missing or still an upstream auto-seeded default
  (``DEFAULT_SOUL_MD`` or one of the legacy templates upstream itself treats
  as carrying zero user intent).
* ``skins/sentry-janitor.yaml`` is copied only when missing.
* ``.no-bundled-skills`` and the layout stamp are written only for a home this
  module just seeded, never for an existing one.
* ``.env`` is never touched.

Every call also installs or refreshes the Janitor desktop plugin
(:func:`janitor.desktop_plugin.sync`: the "Servicios" screen and its backend
routes). That refresh follows the release, not the seed, so it is not part of
the returned list; a copy the user edited is backed up before it is replaced.

A new home is provisioned from the catalog's ``main`` template: the seed
writes ``janitor.template`` and ``janitor.skills`` (plus ``janitor.catalog_seen``)
and generates ``skills.external_dirs`` with ``janitor.catalog.reconcile_config``
— the same reconciliation ``janitor.catalog.apply`` runs later, so applying it
to a just-seeded home is a no-op.

This module imports no ``hermes_cli.config`` (nor does the in-memory catalog
reconciliation it uses): the launcher seeds before ``--profile`` is resolved,
and module state of ``hermes_cli.config`` would bind to the wrong home.
"""

from __future__ import annotations

import argparse
import os
import shlex
import sys
import tempfile
from pathlib import Path
from typing import Optional

import hermes_yaml as yaml

from janitor.home import (
    ASSETS_ROOT,
    LAYOUT_VERSION,
    REPO_ROOT,
    janitor_home,
    read_layout_version,
    write_layout_version,
)

# Same name as tools.skills_sync.NO_BUNDLED_SKILLS_MARKER (not imported: this
# module runs before Hermes is imported and must not touch its import chain).
NO_BUNDLED_SKILLS_MARKER = ".no-bundled-skills"
CONFIG_FILE = "config.yaml"
SOUL_FILE = "SOUL.md"
SKIN_FILE = "sentry-janitor.yaml"
UPSTREAM_CONFIG_EXAMPLE = REPO_ROOT / "cli-config.yaml.example"
COMMAND_NAME = "janitor"
MAIN_TEMPLATE = "main"

_CONFIG_HEADER = (
    "# Janitor config. Only Janitor's changes on top of the Hermes defaults are\n"
    "# listed; every other setting uses the upstream default.\n"
)


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".seed", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def base_config() -> dict:
    """``assets/janitor/config.yaml`` plus ``_config_version``: what every Janitor agent starts from."""
    from hermes_cli.config_defaults import DEFAULT_CONFIG  # the object hermes_cli.config re-exports

    config = yaml.safe_load((ASSETS_ROOT / CONFIG_FILE).read_text(encoding="utf-8"))
    # Stamped at seed time so the first load does not replay every config
    # migration from version 0 over a config that is already current.
    config["_config_version"] = DEFAULT_CONFIG["_config_version"]
    return config


def with_template(config: dict, template: str, home: Path) -> dict:
    """``config`` provisioned from catalog template ``template`` for ``home``.

    Sets ``janitor.template`` / ``janitor.skills`` / ``janitor.catalog_seen`` and
    generates ``skills.external_dirs`` (absolute, one entry per skill).
    """
    from janitor import catalog as cat

    catalog = cat.load_catalog()
    ids = cat.skills_for_template(template, catalog=catalog)
    janitor_cfg = config.setdefault("janitor", {})
    janitor_cfg[cat.TEMPLATE_KEY] = template
    janitor_cfg[cat.SKILLS_KEY] = list(ids)
    janitor_cfg[cat.SEEN_KEY] = list(ids)
    new, _ = cat.reconcile_config(config, home, catalog=catalog)
    return new


def seed_config(home: Path) -> dict:
    """The config a new Janitor home starts with: the base config, provisioned from ``main``."""
    return with_template(base_config(), MAIN_TEMPLATE, home)


def _config_is_replaceable(path: Path) -> bool:
    if not path.exists() and not path.is_symlink():
        return True
    try:
        data = path.read_bytes()
        # Upstream's template, copied in by install.sh's config stage: it
        # carries no user intent and lacks the seed-time additions.
        return UPSTREAM_CONFIG_EXAMPLE.is_file() and data == UPSTREAM_CONFIG_EXAMPLE.read_bytes()
    except OSError:
        return False


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff").strip()


def _soul_is_replaceable(path: Path) -> bool:
    if not path.exists() and not path.is_symlink():
        return True
    from hermes_cli.default_soul import DEFAULT_SOUL_MD, is_legacy_template_soul

    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return _normalize(text) == _normalize(DEFAULT_SOUL_MD) or is_legacy_template_soul(text)


def _has_profile_configs(home: Path) -> bool:
    return any((home / "profiles").glob("*/config.yaml"))


def ensure_home(home: Optional[Path] = None) -> list[str]:
    """Seed ``home`` (default ``~/.janitor``). Returns what changed (empty = no-op)."""
    home = Path(home or janitor_home()).expanduser()
    home.mkdir(parents=True, exist_ok=True)
    changes: list[str] = []

    config_path = home / CONFIG_FILE
    fresh = _config_is_replaceable(config_path)
    if fresh:
        body = _CONFIG_HEADER + yaml.safe_dump(
            seed_config(home), sort_keys=False, allow_unicode=True, default_flow_style=False,
            width=yaml.ROUNDTRIP_YAML_WIDTH,
        )
        _atomic_write(config_path, body.encode("utf-8"))
        changes.append(CONFIG_FILE)

    soul_path = home / SOUL_FILE
    if _soul_is_replaceable(soul_path):
        if soul_path.is_symlink():
            soul_path.unlink()
        _atomic_write(soul_path, (ASSETS_ROOT / SOUL_FILE).read_bytes())
        changes.append(SOUL_FILE)

    skin_path = home / "skins" / SKIN_FILE
    if not skin_path.exists():
        skin_path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(skin_path, (ASSETS_ROOT / SKIN_FILE).read_bytes(), mode=0o644)
        changes.append(f"skins/{SKIN_FILE}")

    if fresh:
        marker = home / NO_BUNDLED_SKILLS_MARKER
        if not marker.exists():
            marker.write_text(
                "Janitor homes start without Hermes' bundled skills (essential skills only).\n"
                "Delete this file to re-enable bundled-skill sync on the next update.\n",
                encoding="utf-8",
            )
            changes.append(marker.name)
        # Only a home with nothing older in it is born at the current layout: an existing
        # home whose root config was missing (or upstream's template) still has profiles
        # the migration must bring forward, and it does only while the marker is behind.
        if read_layout_version(home) < LAYOUT_VERSION and not _has_profile_configs(home):
            write_layout_version(LAYOUT_VERSION, home)
            changes.append(f".layout_version={LAYOUT_VERSION}")

    from janitor import desktop_plugin

    desktop_plugin.sync(home)
    return changes


#: Second line of both files :func:`ensure_command_link` writes: a ``janitor`` in the
#: PATH directory without it was not published here and is left alone.
COMMAND_MARKER = "# janitor command, published by `python -m janitor.seed --link-command` (do not edit)"


def _command_launcher(root: Path, python: Path) -> str:
    """``<root>/.hermes/bin/janitor``: ``janitor.cli`` as ``__main__`` on PM's store Python.

    The launcher runs the Janitor entry module itself, never upstream's ``hermes`` launcher
    first: ``janitor update`` is intercepted before ``hermes_bootstrap`` (directive #13), so a
    stale dependency generation is repaired by Janitor's updater, not by upstream's English
    tail. ``HERMES_HOME`` gets the value ``janitor.home.resolve_hermes_home`` gives it, for the
    fallback below. When the store Python is gone (a Python repin this file has not followed
    yet) it goes through upstream's ``.hermes/bin/hermes``, which every update republishes.
    """
    script = (
        "import os, runpy, sys; "
        "os.environ.pop('PYTHONHOME', None); os.environ.pop('PYTHONPATH', None); "
        "os.environ.pop('VIRTUAL_ENV', None); "
        f"sys.path.insert(0, {str(root)!r}); "
        "runpy.run_module('janitor.cli', run_name='__main__', alter_sys=True)"
    )
    upstream = root / ".hermes" / "bin" / "hermes"
    return (
        "#!/bin/sh\n"
        f"{COMMAND_MARKER}\n"
        'case "${HERMES_HOME:-}" in "$HOME"/.janitor/profiles/?*) ;; *) HERMES_HOME="$HOME/.janitor" ;; esac\n'
        "export HERMES_HOME\n"
        f"if [ -x {shlex.quote(str(python))} ]; then\n"
        f'    exec {shlex.join([str(python), "-I", "-c", script])} "$@"\n'
        "fi\n"
        f'exec {shlex.quote(str(upstream))} --run-module janitor.cli "$@"\n'
    )


def _windows_command_script(root: Path) -> str:
    """``__main__.py`` of ``janitor.exe``: :func:`_command_launcher`'s Python on Windows.

    ``janitor.cli`` runs as ``__main__`` before anything imports ``hermes_bootstrap``, and it
    sets ``HERMES_HOME`` itself (``janitor.home.resolve_hermes_home``). distlib's ``t64.exe``
    runs ``python -I janitor.exe``, which puts the exe on ``sys.path`` as a zip: it goes off
    again first, so nothing keeps it open and ``janitor update`` can rename it aside
    (upstream's ``hermes_bootstrap._drop_zipapp_launcher_from_sys_path``).
    """
    return (
        f"{COMMAND_MARKER}\n"
        "import os, runpy, sys\n"
        "for name in ('PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'):\n"
        "    os.environ.pop(name, None)\n"
        "for entry in [p for p in sys.path if p.lower().endswith('.exe')]:\n"
        "    sys.path.remove(entry)\n"
        "    sys.path_importer_cache.pop(entry, None)\n"
        f"sys.path.insert(0, {str(root)!r})\n"
        "runpy.run_module('janitor.cli', run_name='__main__', alter_sys=True)\n"
    )


def _upstream_exe_tools(python: Path):
    """The private ``hermes_cli._launchers`` helpers ``janitor.exe`` is published with.

    The one place this module reaches into upstream's private launcher code, so a sync that
    changes it fails ``tests/janitor/test_janitor_monkeypatch_signatures.py``, not a user's
    install. Returns ``(ScriptMaker or None, install_staged, collect_retired)``: distlib's
    ``ScriptMaker`` (standalone, pip's vendored copy, or the one in the pip of the store
    Python being bound), the atomic publication that renames a running exe aside, and the
    sweep of the aside copies whose process has exited.
    """
    from hermes_cli import _launchers

    maker = _launchers._load_script_maker() or _launchers._store_script_maker(python)
    return maker, _launchers._install_staged_exe, _launchers._collect_retired


def _exe_parts(path: Path) -> Optional[tuple[bytes, bytes]]:
    """``(loader + shebang, __main__.py)`` of a distlib launcher, or None for anything else."""
    from zipfile import BadZipFile, ZipFile

    try:
        with ZipFile(path) as archive:
            if archive.namelist() != ["__main__.py"]:
                return None
            return path.read_bytes()[: archive.infolist()[0].header_offset], archive.read("__main__.py")
    except (OSError, BadZipFile, KeyError):
        return None


def _exe_is_ours(path: Path) -> bool:
    parts = _exe_parts(path)
    return parts is not None and parts[1].decode("utf-8", "replace").splitlines()[:1] == [COMMAND_MARKER]


def _ensure_windows_command(link_dir: Path, root: Path, python: Path) -> str:
    """:func:`ensure_command_link` on Windows: ``janitor.exe`` in ``link_dir``.

    A distlib launcher like upstream's ``hermes.exe`` (``hermes_cli._launchers.mint_launcher``),
    bound to PM's store Python with ``-I``, running :func:`_windows_command_script`. Unlike
    POSIX there is no stable forwarder: an exe launcher names its interpreter, so any
    forwarder changes with every Python repin too; the one exe is rewritten instead. An
    unchanged launcher is left alone (distlib's ZIP records the time, so loader, shebang and
    script are compared); a running one (``janitor update`` runs from it) is renamed aside to
    ``janitor.exe.<pid>.deleteme`` and swept by the next publication.
    """
    import tempfile

    target = link_dir / f"{COMMAND_NAME}.exe"
    if target.exists() and not _exe_is_ours(target):
        return f"kept: {target} no lo publicó Janitor"
    maker_cls, install_staged, collect_retired = _upstream_exe_tools(python)
    if maker_cls is None:
        return f"kept: no hay distlib para generar {target}"
    script = _windows_command_script(root)

    class _JanitorScriptMaker(maker_cls):  # type: ignore[misc,valid-type]
        def _get_script_text(self, entry):
            return script

    link_dir.mkdir(parents=True, exist_ok=True)
    state = "updated" if target.exists() else "created"
    with tempfile.TemporaryDirectory(prefix=f".{COMMAND_NAME}-", dir=link_dir) as staging:
        maker = _JanitorScriptMaker(None, staging, add_launchers=True)
        # Quoted when it has a space (``C:\\Users\\Ana Pérez``), as distlib does for the
        # interpreter it picks itself; an explicit one it leaves to the caller.
        maker.executable = f'"{python}"' if " " in str(python) else str(python)
        maker.variants = {""}
        maker.clobber = True
        try:
            made = maker.make(f"{COMMAND_NAME} = janitor.cli:main", {"interpreter_args": ["-I"]})
        except Exception as exc:  # health: allow BLE001 -- distlib's own errors (no launcher for this machine, a bad shebang); reported in the result
            return f"kept: distlib no generó {target} ({exc})"
        candidate = next((Path(p) for p in made if Path(p).suffix.lower() == ".exe"), None)
        if candidate is None:
            return f"kept: distlib no generó {target}"
        if state == "updated" and _exe_parts(target) == _exe_parts(candidate):
            state = "unchanged"
        elif install_staged(candidate, target)[0] is None:
            return f"kept: no se pudo reemplazar {target}"
    collect_retired(target)
    return state


def _is_ours(path: Path) -> bool:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    return len(lines) > 1 and lines[1] == COMMAND_MARKER


def _publish(path: Path, body: str) -> bool:
    """Write ``body`` as an executable script; False when it was already there."""
    if not path.is_symlink() and _is_ours(path) and path.read_text(encoding="utf-8") == body:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        path.unlink()
    _atomic_write(path, body.encode("utf-8"), mode=0o755)
    return True


def ensure_command_link(link_dir: Path, root: Optional[Path] = None, *, python: Optional[Path] = None,
                        platform: str = sys.platform) -> str:
    """Publish the ``janitor`` command of the checkout ``root`` (default: this one) in ``link_dir``.

    The one helper the installer (``scripts/install.sh``, products stage) and ``janitor update``
    call, in the shape upstream publishes ``hermes`` (``hermes_cli._launchers``): the
    checkout's own ``.hermes/bin/janitor`` (:func:`_command_launcher`), rewritten on every
    call because it names PM's store Python, and in ``link_dir`` a forwarder to it that never
    changes. Python comes from ``python`` or PM's store (``resolve_store_python``).

    Returns ``created``, ``updated``, ``unchanged`` or ``kept: <reason>``. A ``janitor`` in
    ``link_dir`` is replaced only when it is this helper's forwarder or a link into ``root``
    (the ``venv/bin/janitor`` the pre-PM installers linked) or to nothing; anything else is
    left alone. On Windows (``platform == "win32"``) the command is ``janitor.exe`` in
    ``link_dir`` (:func:`_ensure_windows_command`).
    """
    root = Path(root or REPO_ROOT).resolve()
    if python is None:
        from hermes_cli._launchers import resolve_store_python

        python = resolve_store_python(root, publication=True)
    if python is None:
        return f"kept: {root} todavía no tiene el Python de PM"
    if platform == "win32":
        return _ensure_windows_command(link_dir, root, Path(python))
    launcher = root / ".hermes" / "bin" / COMMAND_NAME
    _publish(launcher, _command_launcher(root, Path(python)))

    link = link_dir / COMMAND_NAME
    if link.is_symlink():
        current = Path(os.readlink(link))
        current = current if current.is_absolute() else link_dir / current
        if current.exists() and not current.resolve().is_relative_to(root):
            return f"kept: {link} apunta a {current}"
        state = "updated"
    elif link.exists():
        if not _is_ours(link):
            return f"kept: {link} no lo publicó Janitor"
        state = "updated"
    else:
        state = "created"
    forwarder = f"#!/bin/sh\n{COMMAND_MARKER}\nexec {shlex.quote(str(launcher))} \"$@\"\n"
    return state if _publish(link, forwarder) else "unchanged"


_LINK_RESULTS = {"created": "creado", "updated": "actualizado", "unchanged": "sin cambios"}


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m janitor.seed", description=__doc__.split("\n", 1)[0])
    parser.add_argument("--home", type=Path, default=None, help="Janitor home (default: ~/.janitor)")
    parser.add_argument(
        "--link-command",
        type=Path,
        default=None,
        metavar="DIR",
        help="only publish the janitor command of this checkout in DIR (see ensure_command_link)",
    )
    parser.add_argument(
        "--check-command",
        type=Path,
        default=None,
        metavar="DIR",
        help="exit 0 if the janitor command in DIR is the one this helper publishes, 1 if it is "
             "someone else's, 2 if there is none (the installers run it only when it is ours)",
    )
    args = parser.parse_args(argv)

    if args.check_command is not None:
        windows = sys.platform == "win32"
        target = args.check_command.expanduser() / (f"{COMMAND_NAME}.exe" if windows else COMMAND_NAME)
        if not target.exists() and not target.is_symlink():
            return 2
        if _exe_is_ours(target) if windows else (not target.is_symlink() and _is_ours(target)):
            return 0
        print(f"✗ {target} no es el comando janitor de esta instalación.", file=sys.stderr)
        return 1

    if args.link_command is not None:
        link_dir = args.link_command.expanduser()
        result = ensure_command_link(link_dir)
        name = f"{COMMAND_NAME}.exe" if sys.platform == "win32" else COMMAND_NAME
        if result.startswith("kept: "):
            # Not published: whoever asked (the installer) must not go on as if `janitor`
            # in that folder were this install's, and must never run it.
            print(f"✗ No se publicó el comando janitor en {link_dir / name}: "
                  f"{result.removeprefix('kept: ')}; no se tocó.", file=sys.stderr)
            return 1
        print(f"Comando janitor en {link_dir / name}: {_LINK_RESULTS.get(result, result)}")
        return 0

    home = (args.home or janitor_home()).expanduser()
    changes = ensure_home(home)
    if changes:
        print(f"Janitor home {home} seeded: {', '.join(changes)}")
    else:
        print(f"Janitor home {home} already seeded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
