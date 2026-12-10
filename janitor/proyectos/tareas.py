"""Tareas de un proyecto (F8-13): una lista sencilla por proyecto que nadie ejecuta.

**Se guarda fuera del kanban de upstream** (plan ``proyectos.md``, 4.4: «si ningún estado
lo garantiza, la lista se guarda fuera del kanban»). Ningún estado de upstream garantiza
que una tarjeta no se ejecute con el dispatcher activo y ``kanban.default_assignee``
configurado:

- ``ready`` sin asignar recibe el agente por defecto y se lanza en el mismo ciclo
  (``hermes_cli/kanban_db_dispatch.py``, ``_dispatch_once_locked``: el bucle de ``ready``
  con ``_apply_default_assignee``); ``review`` asignada también se lanza.
- ``todo`` y ``blocked`` (salvo un bloqueo explícito) pasan solas a ``ready``
  (``kanban_db.py::recompute_ready``, en cada ciclo); ``running`` sin trabajador vuelve a
  ``ready`` (``reconcile_orphaned_running``); ``triage`` la consume la descomposición
  automática del gateway, encendida de fábrica (``kanban.auto_decompose: True``).
- Las que el dispatcher no toca (``scheduled``, ``blocked`` con bloqueo explícito, ``done``,
  ``archived``) no se pueden mover entre sí con la API pública sin pasar por ``ready``:
  ``unblock_task`` es la única salida de ``blocked``/``scheduled`` y deja la tarjeta en
  ``ready`` (o en ``todo`` si tiene un padre sin terminar, que el siguiente ciclo promueve
  cuando termina) en una transacción propia; bloquearla otra vez es otra. En medio, un ciclo del
  dispatcher la asigna y la lanza. Y el tablero es compartido: cualquier agente con la
  herramienta ``kanban_unblock`` la saca de su sitio.

Por eso la lista vive en el estado local de Janitor (``<raíz>/proyectos.yaml``, clave
``tareas``, con el mismo bloqueo que el resto), por proyecto y con la ruta resuelta como
clave, igual que la adopción. No crea tableros ni tarjetas de kanban.

Asignar una tarea a un agente del equipo (F8-20) no pasa por aquí: lo hace
:mod:`janitor.proyectos.ejecucion`, que lleva su propio registro de trabajos fuera de este
archivo y solo usa la lista para leer la tarjeta y moverla a «En curso». Una tarea sin asignar
sigue sin ejecutarse.

Reglas:

- Solo un proyecto adoptado y sin cambios por revisar tiene tareas.
- Retirar la adopción no toca la lista: se conserva y vuelve al adoptarlo de nuevo.
- Nada se borra: archivar la oculta y se puede deshacer.
- Tope de ``TOPE_TARJETAS`` tareas sin archivar (también al recuperar una); las archivadas no
  tienen tope.
- El título es texto del usuario: una línea, limpia para enseñarla, con tope.
"""

from __future__ import annotations

import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from janitor.proyectos import adopcion as _adopcion
from janitor.proyectos import estado as _estado
from janitor.proyectos import texto

CLAVE = "tareas"
POR_HACER = "por_hacer"
COLUMNAS = ((POR_HACER, "Por hacer"), ("en_curso", "En curso"), ("hecha", "Hecha"))
_IDS_COLUMNA = tuple(c for c, _ in COLUMNAS)
TOPE_TITULO = 200
TOPE_TARJETAS = 500
_ID_RE = re.compile(r"^t_[0-9a-f]{12}$")
_CAMBIOS = ("columna", "titulo", "archivada")


class SinTareas(ValueError):
    """El proyecto no está adoptado o tiene cambios por revisar."""


class TareaDesconocida(ValueError):
    """No hay ninguna tarea con ese identificador en el proyecto."""


class TareaInvalida(ValueError):
    """Lo que se pide no se puede guardar; el mensaje dice por qué."""


@dataclass(frozen=True)
class Tarjeta:
    id: str
    titulo: str
    columna: str
    creada: float
    actualizada: float
    archivada: bool


@dataclass(frozen=True)
class Lista:
    proyecto: str
    tarjetas: tuple[Tarjeta, ...]


def _titulo(valor) -> str:
    """Una línea limpia; vacía si no sirve."""
    if not isinstance(valor, str):
        return ""
    # Juntar, limpiar y volver a juntar: quitar un carácter peligroso entre dos espacios no
    # debe dejar un espacio doble, y un separador de línea cuenta como espacio.
    limpio = " ".join(texto.limpiar(" ".join(valor.split())).split())
    return limpio if len(limpio) <= TOPE_TITULO else ""


def _numero(valor) -> float:
    return float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) else 0.0


def _tarjeta(cruda) -> Tarjeta | None:
    """Lo guardado lo puede haber tocado el usuario a mano: lo que no se entiende no se enseña."""
    if not isinstance(cruda, dict) or not isinstance(cruda.get("id"), str) or not _ID_RE.match(cruda["id"]):
        return None
    titulo = _titulo(cruda.get("titulo"))
    if not titulo:
        return None
    columna = cruda.get("columna")
    return Tarjeta(
        id=cruda["id"],
        titulo=titulo,
        columna=columna if columna in _IDS_COLUMNA else POR_HACER,
        creada=_numero(cruda.get("creada")),
        actualizada=_numero(cruda.get("actualizada")),
        archivada=cruda.get("archivada") is True,
    )


def _ruta_vigente(nombre: str, raiz: Path | None) -> str:
    examen = _adopcion.examinar(nombre, raiz)  # nombre validado contra el disco
    if examen.situacion != _adopcion.ADOPTADO:
        raise SinTareas("Solo un proyecto adoptado y sin cambios por revisar tiene tareas")
    return examen.ruta


def _crudas(datos: dict, ruta: str, *, crear: bool = False) -> list:
    todas = datos.get(CLAVE)
    if todas is None:
        if not crear:
            return []
        todas = datos[CLAVE] = {}
    if not isinstance(todas, dict):
        raise _estado.EstadoIlegible("La lista de tareas de proyectos.yaml no tiene la forma esperada; corrígela")
    entrada = todas.get(ruta)
    if entrada is None:
        if not crear:
            return []
        entrada = todas[ruta] = {"tarjetas": []}
    if not isinstance(entrada, dict) or not isinstance(entrada.get("tarjetas"), list):
        raise _estado.EstadoIlegible("Las tareas de este proyecto en proyectos.yaml no tienen la forma esperada; corrígelas")
    return entrada["tarjetas"]


def _activas(crudas: list) -> int:
    """Las tareas que cuentan para el tope: las que se ven y no están archivadas."""
    return sum(1 for t in map(_tarjeta, crudas) if t is not None and not t.archivada)


def _tope_alcanzado() -> TareaInvalida:
    return TareaInvalida(
        f"Este proyecto ya tiene {TOPE_TARJETAS} tareas sin archivar, el máximo; archiva alguna antes"
    )


def _lista(nombre: str, crudas: list) -> Lista:
    return Lista(proyecto=nombre, tarjetas=tuple(t for t in map(_tarjeta, crudas) if t is not None))


def leer(nombre: str, raiz: Path | None = None) -> Lista:
    """Las tareas del proyecto adoptado ``nombre``. Abrir la lista no escribe nada."""
    ruta = _ruta_vigente(nombre, raiz)
    return _lista(nombre, _crudas(_estado.contenido(raiz), ruta))


def tarjeta(nombre: str, tarea, raiz: Path | None = None) -> Tarjeta:
    """La tarjeta ``tarea`` del proyecto adoptado ``nombre`` (archivada o no). Solo lee."""
    encontrada = next((t for t in leer(nombre, raiz).tarjetas if t.id == tarea), None) if isinstance(tarea, str) else None
    if encontrada is None:
        raise TareaDesconocida("Esa tarea ya no existe en este proyecto")
    return encontrada


def crear(nombre: str, titulo, raiz: Path | None = None) -> Lista:
    """Añade una tarea al final de «Por hacer»."""
    limpio = _titulo(titulo)
    if not limpio:
        raise TareaInvalida(f"La tarea necesita un título de una línea, de hasta {TOPE_TITULO} caracteres")
    with _estado.modificar(raiz) as datos:
        ruta = _ruta_vigente(nombre, raiz)  # bajo el bloqueo: nadie lo retira mientras tanto
        crudas = _crudas(datos, ruta, crear=True)
        # Las archivadas no cuentan: nada se borra, y contarlas dejaría el proyecto sin poder añadir.
        if _activas(crudas) >= TOPE_TARJETAS:
            raise _tope_alcanzado()
        usados = {c.get("id") for c in crudas if isinstance(c, dict)}
        nuevo = "t_" + secrets.token_hex(6)
        while nuevo in usados:
            nuevo = "t_" + secrets.token_hex(6)
        ahora = time.time()
        crudas.append({"id": nuevo, "titulo": limpio, "columna": POR_HACER, "creada": ahora, "actualizada": ahora})
        return _lista(nombre, crudas)


def _validar_cambios(cambios) -> dict:
    if not isinstance(cambios, dict) or not cambios or set(cambios) - set(_CAMBIOS):
        raise TareaInvalida("Una tarea solo admite cambiar: " + ", ".join(_CAMBIOS))
    validos = {}
    if "columna" in cambios:
        if cambios["columna"] not in _IDS_COLUMNA:
            raise TareaInvalida("Las columnas son: " + ", ".join(t for _, t in COLUMNAS))
        validos["columna"] = cambios["columna"]
    if "titulo" in cambios:
        validos["titulo"] = _titulo(cambios["titulo"])
        if not validos["titulo"]:
            raise TareaInvalida(f"La tarea necesita un título de una línea, de hasta {TOPE_TITULO} caracteres")
    if "archivada" in cambios:
        if not isinstance(cambios["archivada"], bool):
            raise TareaInvalida("«archivada» es sí o no")
        validos["archivada"] = cambios["archivada"]
    return validos


def cambiar(nombre: str, tarea: str, cambios, raiz: Path | None = None) -> Lista:
    """Mueve una tarea de columna (al final de la nueva), le cambia el título o la archiva."""
    validos = _validar_cambios(cambios)
    with _estado.modificar(raiz) as datos:
        ruta = _ruta_vigente(nombre, raiz)
        crudas = _crudas(datos, ruta)
        indice = next(
            (i for i, c in enumerate(crudas) if _tarjeta(c) is not None and c["id"] == tarea),
            None,
        ) if isinstance(tarea, str) else None
        if indice is None:
            raise TareaDesconocida("Esa tarea ya no existe en este proyecto")
        cruda = crudas[indice]
        if validos.get("archivada") is False and _tarjeta(cruda).archivada and _activas(crudas) >= TOPE_TARJETAS:
            raise _tope_alcanzado()
        if "columna" in validos and validos["columna"] != _tarjeta(cruda).columna:
            cruda["columna"] = validos["columna"]
            crudas.append(crudas.pop(indice))
        if "titulo" in validos:
            cruda["titulo"] = validos["titulo"]
        if validos.get("archivada") is True:
            cruda["archivada"] = True
        elif validos.get("archivada") is False:
            cruda.pop("archivada", None)
        cruda["actualizada"] = time.time()
        return _lista(nombre, crudas)
