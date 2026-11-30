"""La lista de proyectos: las subcarpetas directas de la carpeta de proyectos.

Se lee del disco en cada llamada; no hay copia que se desincronice. Un proyecto es
toda subcarpeta directa no oculta, con o sin Git. Los enlaces simbólicos no cuentan:
uno que sale de la carpeta haría trabajar fuera de ella, y uno que apunta dentro
repetiría un proyecto que ya está en la lista. Se devuelven aparte, como omitidos.

Las rutas que salen de aquí están resueltas (sin enlaces en el camino): son la clave
con la que el estado guarda un proyecto adoptado y el prefijo con el que se buscan
sus sesiones, así que tienen que ser las mismas se llegue por donde se llegue.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path, PurePath

from janitor.proyectos import ficha as _ficha
from janitor.proyectos import git as _git
from janitor.proyectos import archivos, texto


class CarpetaNoDisponible(ValueError):
    """La carpeta de proyectos no existe o no se puede leer."""


class ProyectoDesconocido(ValueError):
    """El nombre no corresponde a un proyecto de la carpeta."""


@dataclass(frozen=True)
class Proyecto:
    nombre: str
    ruta: str
    git: _git.InfoGit | None
    tiene_ficha: bool


@dataclass(frozen=True)
class Omitido:
    nombre: str
    motivo: str


@dataclass(frozen=True)
class Listado:
    carpeta: str
    proyectos: tuple[Proyecto, ...]
    omitidos: tuple[Omitido, ...] = ()
    # La carpeta elegida es ella misma un repositorio: suele ser un error del usuario.
    carpeta_es_repo: bool = False


def _oculto(nombre: str) -> bool:
    return nombre.startswith(".")


def _mostrable(nombre: str) -> bool:
    # Un nombre que no es UTF-8 no cabe en la respuesta de la API, y uno con caracteres de
    # control pintaría secuencias de terminal en la lista.
    return texto.mostrable(nombre)


def nombre_valido(nombre, tipo_ruta: type[PurePath] = PurePath) -> bool:
    """Un solo tramo de ruta. ``tipo_ruta`` es dato: en Windows «C:x» cambia de unidad."""
    return (
        isinstance(nombre, str)
        and bool(nombre)
        and not _oculto(nombre)
        and "/" not in nombre
        and "\\" not in nombre
        and "\x00" not in nombre
        and _mostrable(nombre)
        and tipo_ruta(nombre).name == nombre
    )


def _proyecto(nombre: str, ruta: Path) -> Proyecto:
    return Proyecto(nombre=nombre, ruta=str(ruta), git=_git.leer(ruta), tiene_ficha=_ficha.existe(ruta))


def listar(carpeta: str) -> Listado:
    base = Path(os.path.realpath(carpeta))
    try:
        entradas = sorted(os.scandir(base), key=lambda e: (e.name.casefold(), e.name))
    except FileNotFoundError as exc:
        raise CarpetaNoDisponible(f"La carpeta de proyectos {carpeta} ya no existe") from exc
    except NotADirectoryError as exc:
        raise CarpetaNoDisponible(f"{carpeta} no es una carpeta") from exc
    except PermissionError as exc:
        raise CarpetaNoDisponible(f"No hay permiso para leer {carpeta}") from exc
    except OSError as exc:
        raise CarpetaNoDisponible(f"No se puede leer {carpeta}: {exc.strerror or exc}") from exc
    proyectos, omitidos = [], []
    for entrada in entradas:
        if _oculto(entrada.name):
            continue
        if not _mostrable(entrada.name):
            omitidos.append(Omitido(texto.legible(entrada.name), "el nombre tiene caracteres no válidos"))
            continue
        try:
            if archivos.es_enlace(entrada.path):
                if entrada.is_dir():
                    omitidos.append(Omitido(entrada.name, "es un enlace a otra carpeta"))
                continue
            if not entrada.is_dir(follow_symlinks=False):
                continue
            if not os.access(entrada.path, os.R_OK | os.X_OK):
                omitidos.append(Omitido(entrada.name, "no hay permiso para leerla"))
                continue
            proyectos.append(_proyecto(entrada.name, Path(entrada.path)))
        except OSError as exc:
            omitidos.append(Omitido(entrada.name, f"no se pudo leer: {exc.strerror or exc}"))
    return Listado(
        carpeta=str(base),
        proyectos=tuple(proyectos),
        omitidos=tuple(omitidos),
        carpeta_es_repo=_git.leer(base) is not None,
    )


def resolver(carpeta: str, nombre: str) -> Path:
    """La ruta del proyecto ``nombre``, comprobada contra el disco.

    El nombre llega de fuera (la app, un comando): no puede traer rutas, ``..`` ni
    llevar a un enlace, o serviría para leer cualquier carpeta del usuario.
    """
    if not nombre_valido(nombre):
        raise ProyectoDesconocido("Ese nombre de proyecto no es válido")
    base = Path(os.path.realpath(carpeta))
    ruta = base / nombre
    if ruta.parent != base or not archivos.es_carpeta_propia(ruta):
        raise ProyectoDesconocido(f"No hay ningún proyecto llamado «{nombre}» en la carpeta de proyectos")
    return ruta
