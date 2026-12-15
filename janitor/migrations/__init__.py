"""On-disk layout migrations for the Janitor home (``~/.janitor``), directive #10.

``~/.janitor/.layout_version`` records the last layout a home was migrated
to. The ``janitor`` launcher calls :func:`auto_migrate` before Hermes starts,
because the code that pulls a new release is the *previous* release's update
command and cannot be relied on to migrate anything.

Homes from the old terminal installers are uninstalled, not migrated (plan
decision 2.9): v2 is the baseline every home the app or ``scripts/install.sh``
seeded carries, and a home without the marker is treated as v2. Steps:

* ``v3`` — the settings the v1.0.4 seed gives a new home, added to the
  ``config.yaml`` of the root and of every profile (:mod:`janitor.migrations.v3`).

:func:`run` plans every step from what is on disk, writes nothing in a dry run,
backs up each file it will change (plus a consistent copy of ``state.db``) to
``.backup/v<N>-<timestamp>/``, applies, and only then raises the marker. If a
write fails half-way, the files already written are restored from that backup
and the marker stays where it was.

Run manually with ``scripts/migrate-janitor-layout-v3.sh [--dry-run]`` or
``python -m janitor.migrations [--dry-run] [--home DIR]``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable, Optional

from janitor.home import LAYOUT_VERSION, janitor_home, read_layout_version, write_layout_version

Out = Callable[[str], None]

BASELINE = 2


def pending(home: Optional[Path] = None) -> bool:
    return read_layout_version(home or janitor_home()) < LAYOUT_VERSION


def run(home: Optional[Path] = None, *, dry_run: bool = False, out: Out = print) -> Optional[Path]:
    """Bring ``home`` to the current layout. Returns the backup dir, if one was made."""
    from janitor.migrations import backup, v3

    home = home or janitor_home()
    plan = v3.build_plan(home)
    writes = plan.to_write
    current = max(read_layout_version(home), BASELINE)

    if dry_run:
        out(f"Simulación sobre {home}: así quedaría con el layout v{LAYOUT_VERSION}. No escribo nada.")
    elif writes:
        out(f"Pongo al día {home} (layout v{current} → v{LAYOUT_VERSION}). Copia primero, como la gente seria.")
    else:
        out(f"{home} ya tiene todo lo del layout v{LAYOUT_VERSION}: nada que escribir.")
    v3.describe(plan, out)

    if dry_run:
        return None

    saved = None
    if writes:
        files = [h.path for h in writes]
        saved = backup.make_backup(home, v3.VERSION, files, v3.databases(plan))
        out(f"  Copia de seguridad: {saved}")
        done = []
        try:
            for item in writes:
                backup.atomic_write(item.path, item.new)
                done.append(item.path)
        except BaseException:
            backup.restore(home, saved, done)
            out(f"  Algo falló a mitad: dejé los archivos como estaban (copia en {saved}).")
            raise
    write_layout_version(LAYOUT_VERSION, home)
    return saved


def auto_migrate(home: Optional[Path] = None) -> None:
    """Launcher hook: migrate once; never block startup on failure."""
    home = home or janitor_home()
    if not home.exists() or not pending(home):
        return

    def _err(line: str) -> None:
        print(line, file=sys.stderr)

    try:
        run(home, out=_err)
    except Exception as exc:  # health: allow BLE001 -- a failed migration must not stop the launcher; it is reported
        _err(f"⚠ No pude poner al día {home}: {exc}")
        _err("  No he borrado nada. Reinténtalo con: bash scripts/migrate-janitor-layout-v3.sh")


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="migrate-janitor-layout",
        description=(f"Pone ~/.janitor al día con el layout v{LAYOUT_VERSION} de Janitor "
                     "(copia de seguridad primero; se puede repetir)."),
    )
    parser.add_argument("--dry-run", action="store_true", help="enseña lo que cambiaría sin escribir nada")
    parser.add_argument("--home", type=Path, default=None, help="home de Janitor (por defecto: ~/.janitor)")
    args = parser.parse_args(argv)

    home = (args.home or janitor_home()).expanduser()
    if not home.is_dir():
        print(f"Nada que migrar: {home} no existe.")
        return 0
    try:
        run(home, dry_run=args.dry_run)
    except Exception as exc:  # health: allow BLE001 -- reported to the user with the exit code
        print(f"✗ No pude poner al día {home}: {exc}", file=sys.stderr)
        return 1
    return 0
