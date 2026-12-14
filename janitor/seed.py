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
from typing import List, Optional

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


def ensure_home(home: Optional[Path] = None) -> List[str]:
    """Seed ``home`` (default ``~/.janitor``). Returns what changed (empty = no-op)."""
    home = Path(home or janitor_home()).expanduser()
    home.mkdir(parents=True, exist_ok=True)
    changes: List[str] = []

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
        if read_layout_version(home) < LAYOUT_VERSION:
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
    left alone. On Windows nothing is touched: ``scripts/install.ps1`` owns the command there.
    """
    if platform == "win32":
        return "kept: en Windows el comando janitor lo instala install.ps1"
    root = Path(root or REPO_ROOT).resolve()
    if python is None:
        from hermes_cli._launchers import resolve_store_python

        python = resolve_store_python(root, publication=True)
    if python is None:
        return f"kept: {root} todavía no tiene el Python de PM"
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
    args = parser.parse_args(argv)

    if args.link_command is not None:
        link_dir = args.link_command.expanduser()
        result = ensure_command_link(link_dir)
        shown = _LINK_RESULTS.get(result, result.removeprefix("kept: ") + "; no se tocó")
        print(f"Comando janitor en {link_dir / COMMAND_NAME}: {shown}")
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
