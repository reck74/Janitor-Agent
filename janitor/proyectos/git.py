"""La rama de un proyecto, leída de sus archivos sin ejecutar Git.

Un repositorio clonado es contenido ajeno: su ``.git/config`` puede nombrar programas
(``core.fsmonitor``, ``core.sshCommand``, hooks) que Git ejecutaría. Aquí no se lanza
ningún proceso ni se lee esa configuración: solo ``HEAD``, y de él solo sale un nombre
de rama o un identificador de commit con la forma esperada.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from janitor.proyectos import archivos

_TOPE = 1024
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_PREFIJO_RAMA = "ref: refs/heads/"
_GITDIR = "gitdir:"


@dataclass(frozen=True)
class InfoGit:
    rama: str | None  # None con HEAD suelto o ilegible
    commit: str | None = None  # abreviado; solo con HEAD suelto


def _primera_linea(ruta: Path) -> str | None:
    try:
        crudo = archivos.leer_acotado(ruta, _TOPE)
    except (OSError, ValueError):  # ValueError: la ruta venía de un ``gitdir:`` con un byte nulo
        return None
    try:
        return crudo.decode("utf-8").split("\n", 1)[0].strip()
    except UnicodeDecodeError:
        return None


def _carpeta_git(proyecto: Path) -> Path | None:
    marca = proyecto / ".git"
    if archivos.es_carpeta_propia(marca):
        return marca
    if not archivos.es_archivo_normal(marca):
        return None  # tampoco un enlace: llevaría a leer el repositorio de otra carpeta
    # Copias de trabajo y submódulos: ``.git`` es un archivo que apunta a la carpeta real.
    linea = _primera_linea(marca)
    if not linea or not linea.startswith(_GITDIR):
        return None
    apunta = linea[len(_GITDIR):].strip()
    # Una ruta de red haría conectar con el servidor que diga el repositorio solo por listarlo
    # (en Windows, enviándole las credenciales del usuario).
    if not apunta or "\x00" in apunta or (len(apunta) > 1 and apunta[0] in "/\\" and apunta[1] in "/\\"):
        return None
    destino = Path(apunta)
    return destino if destino.is_absolute() else proyecto / destino


def _rama_valida(nombre: str) -> bool:
    return bool(nombre) and len(nombre) <= 200 and nombre.isprintable() and ".." not in nombre and " " not in nombre


def leer(proyecto: Path) -> InfoGit | None:
    """``None`` si la carpeta no es un repositorio."""
    carpeta = _carpeta_git(Path(proyecto))
    if carpeta is None:
        return None
    cabeza = _primera_linea(carpeta / "HEAD")
    if cabeza is None:
        return InfoGit(rama=None)
    if cabeza.startswith(_PREFIJO_RAMA):
        rama = cabeza[len(_PREFIJO_RAMA):]
        return InfoGit(rama=rama if _rama_valida(rama) else None)
    if _COMMIT.fullmatch(cabeza):
        return InfoGit(rama=None, commit=cabeza[:12])
    return InfoGit(rama=None)
