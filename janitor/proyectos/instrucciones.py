"""Qué archivos de instrucciones cargará el motor al abrir un chat en un proyecto.

El motor carga un solo tipo de contexto, el primero que encuentre con contenido:
``.hermes.md`` (hacia arriba hasta la raíz Git), la cadena de ``AGENTS.md`` (de la raíz
Git a la carpeta), ``CLAUDE.md`` o ``.cursorrules`` (``agent/prompt_builder.py``,
``build_context_files_prompt``). Lo hace en cualquier carpeta, adoptada o no.

Mirar un proyecto que el usuario aún no ha aceptado no puede colgarse con un FIFO ni
cargar en memoria un archivo enorme, así que cada candidato se lee con tope y solo para
saber si tiene contenido. Cuando eso no se puede saber con seguridad (no es un archivo
normal, pasa del tope, no se deja leer, no es UTF-8), el archivo es **incierto**: se
enseña y no corta la búsqueda. La lista peca por exceso, nunca por defecto: todo lo
que el motor cargaría está en ella. Una prueba la compara con lo que el motor carga.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from janitor.proyectos import archivos

_HERMES = (".hermes.md", "HERMES.md")
_AGENTS = ("AGENTS.override.md", "AGENTS.md", "agents.md")
_CLAUDE = ("CLAUDE.md", "claude.md")
# Solo para decidir si hay contenido; el motor recorta por su cuenta lo que carga.
_TOPE = 256 * 1024


@dataclass(frozen=True)
class Instruccion:
    etiqueta: str
    ruta: str
    tamano: int  # bytes; 0 si no es un archivo normal
    heredado: bool  # está por encima del proyecto: llega de la carpeta que lo contiene
    apunta_fuera: bool  # es un enlace cuyo destino está fuera del proyecto
    legible: bool  # False: no se pudo comprobar su contenido; puede que el motor lo cargue


def _info(ruta: Path) -> os.stat_result | None:
    try:
        return os.stat(ruta)  # siguiendo enlaces, como el motor
    except (OSError, ValueError):
        return None


def _es_archivo(ruta: Path) -> bool:
    info = _info(ruta)
    return info is not None and stat.S_ISREG(info.st_mode)


def _contenido(ruta: Path) -> bool | None:
    """Si el motor leería texto en ``ruta``: sí, no, o ``None`` cuando no se puede saber."""
    info = _info(ruta)
    if info is None:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_size > _TOPE:
        return None
    if info.st_size == 0:
        return False
    try:
        # Resuelta: el motor sigue enlaces y la lectura acotada no.
        texto = archivos.leer_acotado(Path(os.path.realpath(ruta)), _TOPE + 1).decode("utf-8")
    except (OSError, ValueError):
        return None
    return bool(texto.strip()) if len(texto.encode("utf-8")) <= _TOPE else None


def _raiz_git(carpeta: Path) -> Path | None:
    return next((p for p in (carpeta, *carpeta.parents) if _info(p / ".git") is not None), None)


def _hermes_md(carpeta: Path) -> list[list[Path]]:
    raiz = _raiz_git(carpeta)
    for directorio in ([carpeta, *carpeta.parents] if raiz else [carpeta]):
        hallado = next((directorio / n for n in _HERMES if _es_archivo(directorio / n)), None)
        if hallado or directorio == raiz:
            return [[hallado]] if hallado else []
    return []


def _agents_md(carpeta: Path) -> list[list[Path]]:
    raiz = _raiz_git(carpeta)
    if raiz is None or raiz == carpeta:
        cadena = [carpeta]
    else:
        partes = carpeta.relative_to(raiz).parts
        cadena = [raiz] + [raiz.joinpath(*partes[: i + 1]) for i in range(len(partes))]
    return [[directorio / nombre for nombre in _AGENTS] for directorio in cadena]


def _claude_md(carpeta: Path) -> list[list[Path]]:
    return [[carpeta / nombre for nombre in _CLAUDE]]


def _cursorrules(carpeta: Path) -> list[list[Path]]:
    candidatos = [carpeta / ".cursorrules"]
    extension = (lambda n: n.casefold()) if os.name == "nt" else (lambda n: n)
    try:
        candidatos += sorted(p for p in (carpeta / ".cursor" / "rules").iterdir() if extension(p.name).endswith(".mdc"))
    except OSError:
        pass
    return [[c] for c in candidatos]  # se concatenan todos: ninguno tapa a otro


# Cada tipo devuelve grupos de candidatos; dentro de un grupo, el primero con contenido tapa a los demás.
_TIPOS = (_hermes_md, _agents_md, _claude_md, _cursorrules)


def _dentro(ruta: str, base: str) -> bool:
    try:
        return os.path.commonpath([ruta, base]) == base
    except ValueError:
        return False


def _instruccion(archivo: Path, proyecto: str, seguro: bool) -> Instruccion:
    info = _info(archivo)
    heredado = not _dentro(str(archivo), proyecto)
    return Instruccion(
        etiqueta=os.path.relpath(archivo, proyecto),
        ruta=str(archivo),
        tamano=info.st_size if info is not None and stat.S_ISREG(info.st_mode) else 0,
        heredado=heredado,
        apunta_fuera=not heredado and not _dentro(os.path.realpath(archivo), proyecto),
        legible=seguro,
    )


def enumerar(proyecto: str) -> tuple[Instruccion, ...]:
    """Los archivos que el motor puede cargar en ``proyecto`` (su ruta resuelta).

    El tipo de contexto que gana es el primero con un archivo de contenido seguro; los
    inciertos de ese tipo y de los anteriores salen también, marcados.
    """
    carpeta = Path(proyecto)
    hallados: list[Instruccion] = []
    for buscar in _TIPOS:
        gana = False
        for grupo in buscar(carpeta):
            for candidato in grupo:
                estado = _contenido(candidato)
                if estado is False:
                    continue
                hallados.append(_instruccion(candidato, proyecto, seguro=estado is True))
                if estado:
                    gana = True
                    break
        if gana:
            break
    return tuple(hallados)
