"""Backup and atomic writes for layout migrations (directive #10).

Every step writes nothing before :func:`make_backup` has copied each file it is
about to change, plus a consistent copy of every affected ``state.db`` (SQLite
backup API, WAL included), into ``<home>/.backup/v<N>-<timestamp>/``. Paths
inside the backup mirror the home (``config.yaml``, ``profiles/<n>/config.yaml``)
so :func:`restore` can put back exactly what was copied.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Iterable


def backup_dir(home: Path, version: int) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    root = home / ".backup"
    candidate = root / f"v{version}-{stamp}"
    n = 1
    while candidate.exists():
        candidate = root / f"v{version}-{stamp}-{n}"
        n += 1
    candidate.mkdir(parents=True)
    for path in (root, candidate):
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
    return candidate


def backup_sqlite(src: Path, dest: Path) -> None:
    """Consistent copy of a live SQLite DB (WAL included) via the backup API."""
    source = sqlite3.connect(str(src))
    try:
        target = sqlite3.connect(str(dest))
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


def make_backup(home: Path, version: int, files: Iterable[Path], databases: Iterable[Path]) -> Path:
    """Copy ``files`` and ``databases`` (all under ``home``) into a fresh backup dir."""
    dest = backup_dir(home, version)
    for src in files:
        target = dest / src.relative_to(home)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    for src in databases:
        target = dest / src.relative_to(home)
        target.parent.mkdir(parents=True, exist_ok=True)
        backup_sqlite(src, target)
    return dest


def atomic_write(path: Path, data: bytes) -> None:
    """Replace ``path``'s content with ``data`` keeping its mode (a symlink keeps pointing at it)."""
    real = path.resolve()
    fd, tmp = tempfile.mkstemp(prefix=f".{real.name}.", suffix=".migrate", dir=str(real.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        shutil.copymode(real, tmp)
        os.replace(tmp, real)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def restore(home: Path, backup: Path, files: Iterable[Path]) -> None:
    """Put back ``files`` (paths under ``home``) from ``backup``."""
    for path in files:
        saved = backup / path.relative_to(home)
        atomic_write(path, saved.read_bytes())
