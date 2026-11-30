"""Lectura acotada de archivos que vienen dentro de un proyecto.

El contenido de un proyecto es ajeno: donde se espera un archivo puede haber un FIFO
(abrirlo sin escritor bloquea para siempre), un dispositivo o un enlace a cualquier
archivo del usuario. Todo lo que Janitor lee de un proyecto pasa por aquí.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

# Ausentes en Windows, donde tampoco existen los FIFO con nombre en el sistema de archivos.
_BANDERAS = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)


class NoEsArchivoNormal(OSError):
    """En la ruta hay un enlace, un FIFO, un dispositivo o una carpeta."""


def es_enlace(ruta: Path) -> bool:
    """Enlace simbólico o, en Windows, unión de carpetas (que ``lstat`` no delata)."""
    es_union = getattr(os.path, "isjunction", lambda _ruta: False)
    return os.path.islink(ruta) or es_union(ruta)


def es_archivo_normal(ruta: Path) -> bool:
    """Sin seguir enlaces y sin lanzar: lo ilegible cuenta como que no está."""
    try:
        return stat.S_ISREG(os.lstat(ruta).st_mode)
    except OSError:
        return False


def es_carpeta_propia(ruta: Path) -> bool:
    """Una carpeta de verdad, no un enlace a otra."""
    try:
        return stat.S_ISDIR(os.lstat(ruta).st_mode) and not es_enlace(ruta)
    except OSError:
        return False


def leer_acotado(ruta: Path, tope: int) -> bytes:
    """Hasta ``tope`` bytes de un archivo normal. ``FileNotFoundError`` si no existe."""
    if os.path.islink(ruta):  # Windows no tiene O_NOFOLLOW
        raise NoEsArchivoNormal(f"{ruta} es un enlace")
    try:
        fd = os.open(ruta, _BANDERAS)
    except FileNotFoundError:
        raise
    except OSError as exc:
        if os.path.islink(ruta):  # ELOOP: el enlace apareció entre la comprobación y la apertura
            raise NoEsArchivoNormal(f"{ruta} es un enlace") from exc
        raise
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise NoEsArchivoNormal(f"{ruta} no es un archivo normal")
        trozos, falta = [], tope
        while falta > 0:
            trozo = os.read(fd, falta)
            if not trozo:
                break
            trozos.append(trozo)
            falta -= len(trozo)
        return b"".join(trozos)
    finally:
        os.close(fd)
