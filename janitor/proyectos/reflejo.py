"""Reflejo de un proyecto adoptado en la lista de proyectos de upstream de un agente.

Upstream trae su propia lista de «Projects», una por agente (``<home>/projects.db``),
que usan la herramienta ``desktop_project`` del agente, la barra de estado y el salto
rápido. La lista de Janitor manda (la carpeta de proyectos); al abrir una sesión de un
proyecto adoptado se anota también en la lista del agente que la abre, para que los dos
hablen del mismo proyecto (plan ``proyectos.md``, 3.1 C y F8-12).

Reglas:

- Solo un proyecto adoptado y sin cambios por revisar, y solo para un agente de su equipo.
- Se guarda el identificador de upstream por proyecto y agente, en la entrada del proyecto
  del estado local, junto con si el registro lo creó Janitor o ya existía
  (``reflejo: {agente: {id, creado_por_janitor}}``): una tarea que algún día renombre o
  retire en upstream no debe apropiarse de un registro ajeno (riesgo 15 del plan).
- El nombre que se da a un registro nuevo es el de la ficha (texto ajeno) en una sola línea
  y con el mismo tope que en la sección del prompt (``contexto.nombre_de_proyecto``); si
  queda vacío, el de la carpeta.
- Antes de crear se busca: el registro guardado si sigue sobre la carpeta; si no, uno que
  ya esté sobre la carpeta (también uno que el usuario creó a mano), que se reutiliza tal
  cual. Solo si no hay ninguno se crea. Repetir no duplica, y dos aperturas a la vez
  tampoco: todo ocurre bajo el bloqueo del estado.
- Nunca borra, renombra, archiva, desarchiva ni cambia un registro que ya existe, ni mueve
  el proyecto activo de upstream (lo comparten las conversaciones abiertas de ese agente).
  Un registro archivado se reutiliza tal cual y se dice (``archivado``): mientras siga
  archivado, ``desktop_project list`` no lo nombra.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from janitor.proyectos import adopcion as _adopcion
from janitor.proyectos import contexto as _contexto
from janitor.proyectos import equipo as _equipo
from janitor.proyectos import estado as _estado
from janitor.proyectos import texto

CLAVE = "reflejo"


class NoSeRefleja(ValueError):
    """El proyecto o el agente no admiten el reflejo; el mensaje dice por qué."""


class AlmacenNoDisponible(ValueError):
    """La lista de proyectos del agente no se pudo leer ni escribir."""


@dataclass(frozen=True)
class Reflejo:
    id: str
    nombre: str  # como lo nombra upstream (puede no ser el de Janitor si ya existía), limpio para enseñarlo
    creado: bool  # True si lo creó esta llamada
    creado_por_janitor: bool | None  # si el registro lo creó Janitor; None si no se sabe (formato antiguo)
    archivado: bool  # un registro archivado se respeta: ``desktop_project list`` no lo nombra


def _misma(a: str, b: str) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def _sobre(proyecto, ruta: str) -> bool:
    return any(_misma(carpeta.path, ruta) for carpeta in proyecto.folders)


def _principal(proyecto, ruta: str) -> bool:
    return bool(proyecto.primary_path) and _misma(proyecto.primary_path, ruta)


def _buscar(pdb, conn, ruta: str, guardado):
    """El registro guardado si sigue sobre la carpeta; si no, el que ya esté sobre ella
    (primero el que la tiene como principal, después el más antiguo)."""
    todos = pdb.list_projects(conn, include_archived=True)
    propio = next((p for p in todos if p.id == guardado), None)
    if propio is not None and _sobre(propio, ruta):
        return propio
    sobre = [p for p in todos if _sobre(p, ruta)]  # ya vienen del más antiguo al más nuevo
    return next((p for p in sobre if _principal(p, ruta)), sobre[0] if sobre else None)


def _guardado(valor) -> tuple[str | None, bool | None]:
    """``(id, creado_por_janitor)`` de lo guardado para un agente; un id suelto es el formato
    de antes de saber quién creó el registro."""
    if isinstance(valor, str):
        return valor, None
    if isinstance(valor, dict) and isinstance(valor.get("id"), str):
        propio = valor.get("creado_por_janitor")
        return valor["id"], propio if isinstance(propio, bool) else None
    return None, None


def _crear(pdb, conn, ruta: str, titulo: str, guardado):
    """``(registro, creado)``. Si upstream rechaza crearlo (otro proceso, por ejemplo el agente
    con ``desktop_project create``, anotó la carpeta justo antes), se vuelve a buscar."""
    try:
        return pdb.get_project(conn, pdb.create_project(conn, name=titulo, primary_path=ruta)), True
    except ValueError as exc:
        registro = _buscar(pdb, conn, ruta, guardado)
        if registro is None:
            raise NoSeRefleja("La lista de proyectos del agente no admitió este proyecto") from exc
        return registro, False


def reflejar(nombre: str, agente: str, raiz: Path | None = None) -> Reflejo:
    """Anota el proyecto adoptado ``nombre`` en la lista de proyectos de upstream de ``agente``."""
    from hermes_cli import projects_db as pdb
    from hermes_cli.profiles import get_profile_dir

    with _estado.modificar(raiz) as datos:
        examen = _adopcion.examinar(nombre, raiz)  # bajo el bloqueo: nadie lo cambia mientras tanto
        entrada = datos["proyectos"].get(examen.ruta)
        if examen.situacion != _adopcion.ADOPTADO or not isinstance(entrada, dict):
            raise NoSeRefleja("Solo se anota un proyecto adoptado y sin cambios por revisar")
        # Un agente que ya no existe sigue en un equipo guardado: no se le crea nada (abrir su
        # base crearía de nuevo su carpeta).
        if _equipo.rol_de(entrada, agente) is None or agente not in _equipo.agentes():
            raise NoSeRefleja("Ese agente no está en el equipo de este proyecto")
        home = Path(get_profile_dir(agente))

        guardados = entrada.get(CLAVE)
        guardados = dict(guardados) if isinstance(guardados, dict) else {}
        id_guardado, propio_guardado = _guardado(guardados.get(agente))
        de_ficha = _contexto.nombre_de_proyecto(examen.ficha.nombre) if examen.ficha else ""
        titulo = de_ficha or _contexto.nombre_de_proyecto(examen.nombre)
        try:
            with pdb.connect_closing(home / "projects.db") as conn:
                registro = _buscar(pdb, conn, examen.ruta, id_guardado)
                creado = registro is None
                if creado:
                    registro, creado = _crear(pdb, conn, examen.ruta, titulo, id_guardado)
        except sqlite3.Error as exc:
            raise AlmacenNoDisponible(
                f"No se pudo leer ni escribir la lista de proyectos del agente «{agente}»"
            ) from exc
        # Repetir conserva lo que se sabía del registro guardado; uno que ya estaba es ajeno.
        propio = True if creado else (propio_guardado if registro.id == id_guardado else False)
        guardados[agente] = {"id": registro.id, "creado_por_janitor": propio}
        entrada[CLAVE] = guardados
    return Reflejo(id=registro.id, nombre=texto.legible(registro.name), creado=creado,
                   creado_por_janitor=propio, archivado=registro.archived)
