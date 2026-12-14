"""Las sesiones de un proyecto, de todos los agentes.

Cada agente guarda sus sesiones en su propio ``state.db``. Un proyecto no pertenece a
un agente, así que su lista junta las de todos: las que se abrieron en la carpeta del
proyecto o en una de sus subcarpetas.

Cada base se abre por su ruta y en solo lectura: no depende del agente que atiende la
llamada ni compite con el proceso que escribe en ella.

El motor guarda la carpeta de una sesión tal como se le pidió, sin resolver enlaces,
y los proyectos se identifican por su ruta resuelta. Por eso una carpeta puede tener
varias formas de escribirse (``formas``): la resuelta y la que eligió el usuario.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Sequence

LIMITE = 50
_PAGINA = 200
# La barra «Sesiones» tampoco enseña las de trabajadores de tareas, herramientas y
# ejecuciones únicas; las programadas tienen su propia pantalla.
_PROGRAMADAS = "cron"


@dataclass(frozen=True)
class Sesion:
    agente: str
    id: str
    titulo: str
    vista_previa: str
    carpeta: str
    origen: str
    modelo: str
    iniciada: float
    ultima_actividad: float
    mensajes: int


@dataclass(frozen=True)
class Sesiones:
    sesiones: tuple[Sesion, ...]
    # Agentes cuya base no se pudo leer: la lista sale igual, pero incompleta.
    sin_leer: tuple[str, ...] = ()


@dataclass(frozen=True)
class Resumen:
    sesiones: int
    ultima_actividad: float


@dataclass(frozen=True)
class Resumenes:
    por_proyecto: dict[str, Resumen]
    sin_leer: tuple[str, ...] = ()


def _formas(carpeta: str, otras: Iterable[str]) -> tuple[str, ...]:
    formas = []
    for ruta in (carpeta, *otras):
        if not isinstance(ruta, str) or not ruta.strip("/\\ "):
            # Vacía (o la raíz del disco) dejaría sin filtro la consulta: todas las sesiones.
            raise ValueError("La carpeta de un proyecto no puede estar vacía")
        ruta = ruta.rstrip("/\\")
        if ruta not in formas:
            formas.append(ruta)
    return tuple(formas)


def _resto(cwd: str, base: str) -> str | None:
    """Lo que queda de ``cwd`` por debajo de ``base``; ``None`` si no está dentro.

    La base de sesiones compara sin distinguir mayúsculas; el disco sí las distingue.
    """
    if cwd == base:
        return ""
    if cwd.startswith(base) and cwd[len(base):len(base) + 1] in ("/", "\\"):
        return cwd[len(base) + 1:]
    return None


def _agentes() -> list[tuple[str, Path]]:
    from hermes_cli.profiles import get_profile_dir, list_profile_names

    return [(nombre, Path(get_profile_dir(nombre))) for nombre in list_profile_names()]


def _numero(valor) -> float:
    return float(valor) if isinstance(valor, (int, float)) else 0.0


def _filas(lector, base: str, tope: int | None) -> Iterator[tuple[dict, str]]:
    """Filas de sesiones abiertas en ``base`` o debajo, con su resto de ruta, de más a menos recientes."""
    from persistence.conversation.sessions import (
        INTERNAL_LISTING_SOURCES, SessionOrder, SessionQuery, SessionWindow,
    )

    consulta = SessionQuery(
        exclude_sources=(*INTERNAL_LISTING_SOURCES, _PROGRAMADAS), cwd_prefix=base, order=SessionOrder.LAST_ACTIVE,
    )
    entregadas = desde = 0
    while tope is None or entregadas < tope:
        pagina = [
            entrada.as_list_row()
            for entrada in lector.sessions.list_sessions(consulta, SessionWindow(limit=_PAGINA, offset=desde),
                                                         compact_rows=True)
        ]
        for fila in pagina:
            resto = _resto(str(fila.get("cwd") or ""), base)
            if resto is not None and (tope is None or entregadas < tope):
                entregadas += 1
                yield fila, resto
        if len(pagina) < _PAGINA:
            return
        desde += _PAGINA


def _sesion(agente: str, fila: dict) -> Sesion:
    return Sesion(
        agente=agente,
        id=str(fila["id"]),
        titulo=str(fila.get("title") or ""),
        vista_previa=str(fila.get("preview") or ""),
        carpeta=str(fila.get("cwd") or ""),
        origen=str(fila.get("source") or ""),
        modelo=str(fila.get("model") or ""),
        iniciada=_numero(fila.get("started_at")),
        ultima_actividad=_numero(fila.get("last_active")) or _numero(fila.get("started_at")),
        mensajes=int(_numero(fila.get("message_count"))),
    )


def _por_agente(formas: Sequence[str], tope: int | None) -> tuple[list[tuple[Sesion, str, str]], tuple[str, ...]]:
    """``(sesión, forma, resto)`` de cada agente, sin repetir, y los agentes ilegibles."""
    from persistence_assembly import open_persistence_reader

    encontradas: list[tuple[Sesion, str, str]] = []
    sin_leer: list[str] = []
    for agente, home in _agentes():
        base_datos = home / "state.db"
        if not base_datos.is_file():
            continue  # un agente que aún no ha conversado no tiene base
        vistas: set[str] = set()
        propias: list[tuple[Sesion, str, str]] = []
        try:
            # Un lector nunca crea, migra ni repara la base, y su ámbito sale de la ruta, no del
            # perfil que atiende la llamada.
            with open_persistence_reader(base_datos) as lector:
                for forma in formas:
                    for fila, resto in _filas(lector, forma, tope):
                        if str(fila["id"]) not in vistas:
                            vistas.add(str(fila["id"]))
                            propias.append((_sesion(agente, fila), forma, resto))
        except Exception:  # una base dañada o de otra versión no esconde las de los demás agentes
            sin_leer.append(agente)
            continue
        encontradas.extend(propias)
    return encontradas, tuple(sin_leer)


def listar(carpeta: str, limite: int = LIMITE, otras_formas: Iterable[str] = ()) -> Sesiones:
    """Las ``limite`` sesiones más recientes abiertas en ``carpeta`` o dentro de ella.

    ``carpeta`` es la ruta de un proyecto tal como la da ``carpeta.listar``;
    ``otras_formas``, la misma carpeta escrita de otro modo. No salen las ocultas, las
    archivadas ni las que no son conversaciones del usuario (tareas, herramientas,
    programadas).
    """
    limite = max(0, int(limite))
    encontradas, sin_leer = _por_agente(_formas(carpeta, otras_formas), limite)
    sesiones = sorted((s for s, _, _ in encontradas), key=lambda s: (s.ultima_actividad, s.agente, s.id), reverse=True)
    return Sesiones(sesiones=tuple(sesiones[:limite]), sin_leer=sin_leer)


def resumir(carpeta_proyectos: str, otras_formas: Iterable[str] = ()) -> Resumenes:
    """Cuántas sesiones tiene cada proyecto y cuándo fue la última, leyendo cada base una vez.

    La clave es el nombre de la subcarpeta directa. Las sesiones abiertas en la propia
    carpeta de proyectos no son de ningún proyecto.
    """
    encontradas, sin_leer = _por_agente(_formas(carpeta_proyectos, otras_formas), None)
    cuenta: dict[str, int] = {}
    ultima: dict[str, float] = {}
    for sesion, _, resto in encontradas:
        nombre = resto.replace("\\", "/").split("/", 1)[0]
        if not nombre:
            continue
        cuenta[nombre] = cuenta.get(nombre, 0) + 1
        ultima[nombre] = max(ultima.get(nombre, 0.0), sesion.ultima_actividad)
    return Resumenes(
        por_proyecto={nombre: Resumen(cuenta[nombre], ultima[nombre]) for nombre in cuenta},
        sin_leer=sin_leer,
    )
