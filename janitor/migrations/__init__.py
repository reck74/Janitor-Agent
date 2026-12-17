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


LOCK_NAME = ".layout-migration.lock"


class MigrationLock:
    """Exclusive lock on ``<home>/.layout-migration.lock`` while a migration plans, writes
    and stamps: the launcher, the app's backend and ``janitor update`` may all start one at
    once, and the catalog rewrite (:func:`migrate_and_apply_catalog`) holds it too. A kernel
    lock (``flock`` / ``msvcrt.locking``), released if the holder dies; it is retried for at
    most ``wait`` seconds. ``acquired`` says whether this process holds it."""

    def __init__(self, home: Path, *, wait: float = 0.0) -> None:
        self.path = Path(home) / LOCK_NAME
        self.wait = wait
        self.acquired = False
        self._fd: Optional[int] = None

    def _try(self) -> bool:
        assert self._fd is not None
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(self._fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def __enter__(self) -> MigrationLock:
        import os
        import time

        try:
            self._fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            return self
        deadline = time.monotonic() + self.wait
        while not self._try():
            if time.monotonic() >= deadline:
                os.close(self._fd)
                self._fd = None
                return self
            time.sleep(0.05)
        self.acquired = True
        return self

    def __exit__(self, *_exc) -> None:
        import os

        if self._fd is None:
            return
        try:
            if sys.platform == "win32":
                import msvcrt

                os.lseek(self._fd, 0, os.SEEK_SET)
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fd, fcntl.LOCK_UN)
        finally:
            os.close(self._fd)
            self._fd = None
            self.acquired = False


def run(home: Optional[Path] = None, *, dry_run: bool = False, out: Out = print) -> Optional[Path]:
    """Bring ``home`` to the current layout. Returns the backup dir, if one was made.

    Under :class:`MigrationLock`: a process that cannot take it (another one is migrating
    this home) neither writes nor stamps, and says so. A dry run takes no lock."""
    home = home or janitor_home()
    if dry_run:
        return _run(home, dry_run=True, out=out)
    with MigrationLock(home) as lock:
        if not lock.acquired:
            out(f"Otro proceso está poniendo al día {home}: no toco nada.")
            return None
        return _run(home, dry_run=False, out=out)


def _run(home: Path, *, dry_run: bool, out: Out) -> Optional[Path]:
    from janitor.migrations import backup, v3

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


#: How long a process that lost the lock waits for the winner (seconds): a migration of a
#: home is a few small files, so this is a short cap, not a queue.
WAIT_SECONDS = 10.0


#: :func:`migrate` outcome when another process holds the home's lock past the wait.
LOCKED = "locked"


def migrate(home: Optional[Path] = None, *, wait: Optional[float] = None) -> Optional[str]:
    """Bring ``home`` to the current layout, reporting failures on stderr.

    Returns None when the layout is current afterwards, :data:`LOCKED` when another process
    held the lock and did not finish within ``wait`` seconds (:data:`WAIT_SECONDS`), or the
    reason the migration failed (it names the file it could not read)."""
    import time

    home = home or janitor_home()
    if not home.exists() or not pending(home):
        return None

    def _err(line: str) -> None:
        print(line, file=sys.stderr)

    try:
        run(home, out=_err)
    except Exception as exc:  # health: allow BLE001 -- a failed migration must not stop the launcher; it is reported
        _err(f"⚠ No pude poner al día {home}: {exc}")
        _err("  No he borrado nada. Reinténtalo con: bash scripts/migrate-janitor-layout-v3.sh")
        return str(exc) or type(exc).__name__
    deadline = time.monotonic() + (WAIT_SECONDS if wait is None else wait)
    while pending(home) and time.monotonic() < deadline:
        time.sleep(0.1)
    return LOCKED if pending(home) else None


def auto_migrate(home: Optional[Path] = None, *, wait: Optional[float] = None) -> bool:
    """Launcher hook: migrate once; never block startup on failure. Returns whether ``home``
    is at the current layout afterwards (see :func:`migrate`)."""
    return migrate(home, wait=wait) is None


def _catalog_blocker(home: Path) -> Optional[str]:
    """Why the catalog must not be applied to an unmigrated ``home``: its config cannot be
    read, or it still lists skill ids the migration renames (the catalog would drop them)."""
    import hermes_yaml as yaml

    from janitor.migrations import v3

    path = home / "config.yaml"
    if not path.is_file():
        return None
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # health: allow BLE001 -- an unreadable config is reported by name, never rewritten
        return f"{path} no se puede leer ({exc})"
    if config is None:
        return None
    if not isinstance(config, dict):
        return f"{path} no es un mapa YAML"
    janitor_cfg = config.get("janitor") if isinstance(config.get("janitor"), dict) else {}
    ids = {str(i) for key in ("skills", "catalog_seen") for i in (janitor_cfg.get(key) or [])
           if isinstance(janitor_cfg.get(key), list)}
    if ids & (set(v3.SKILL_REPLACED) | set(v3.SKILL_RETIRED)):
        return f"{path} espera a la migración (lleva skills que cambian de nombre)"
    return None


def _ensure_profiles(root: Path) -> list[str]:
    """Every profile of ``root`` a Janitor agent (:mod:`janitor.profile_ensure`), under the
    caller's lock: what it did goes to stderr, what it could not do comes back as notes."""
    try:
        from janitor.profile_ensure import ensure_profiles

        report = ensure_profiles(root)
    except Exception as exc:  # health: allow BLE001 -- the launcher must start; the next start retries
        return [f"no pude revisar los agentes de {root}: {exc}"]
    for line in report.lines:
        print(line, file=sys.stderr)
    return report.failed


def migrate_and_apply_catalog(homes: list[Path], root: Optional[Path] = None, *,
                              wait: Optional[float] = None) -> list[str]:
    """The layout migration, then every profile a Janitor agent (:func:`_ensure_profiles`,
    only once the layout is current), then the Janitor skill catalog of each of ``homes``, every rewrite under the home's lock.
    Returns what the user should be told (empty: all done).

    * Another process holds the lock (migrating, or applying the catalog): nothing is
      applied this time; the next start or update does it.
    * The migration failed (a config it cannot read): the catalog is still applied to every
      home it can safely reach — readable, and without skill ids the migration renames — and
      the message names the broken file. One broken profile never leaves the rest without
      their catalog.
    """
    from janitor.catalog import apply_quietly

    root = root or janitor_home()
    limit = WAIT_SECONDS if wait is None else wait
    outcome = migrate(root, wait=limit)
    if outcome == LOCKED:
        return ["otro proceso estaba poniendo al día el home; el catálogo de skills se aplica en el próximo arranque"]
    notes = [] if outcome is None else [f"la puesta al día del home falló: {outcome}"]
    with MigrationLock(root, wait=limit) as lock:
        if not lock.acquired:
            return [*notes, "otro proceso estaba usando el home; el catálogo de skills se aplica en el próximo arranque"]
        if outcome is None:  # a home still behind its layout is the migration's first (with its backup)
            notes += _ensure_profiles(root)
        for home in homes:
            blocker = None if outcome is None else _catalog_blocker(home)
            if blocker:
                notes.append(f"no se aplicó el catálogo de skills a {home}: {blocker}")
                continue
            apply_quietly(home)
    return notes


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
