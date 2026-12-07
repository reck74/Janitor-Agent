"""Vistas de la pantalla Obreros para el backend del plugin de escritorio (F7-09).

Las rutas viven en :mod:`janitor.desktop_plugin.api`; aquí está lo que devuelven. Nada se
reimplementa: el estado, la activación, los trabajos y las copias salen de
:mod:`janitor.obreros` (lo mismo que usa ``janitor obreros``), y los topes de lectura, de
:mod:`janitor.plugin.obreros` (los mismos que ``obreros_ver``).

Reglas:

* La activación es por agente (perfil), como en la orden, y explícita (directiva #19): sin
  ``confirmar`` solo se devuelve el aviso de la orden y su ``vista``; confirmar exige esa
  misma ``vista``, así que se activa lo que se enseñó, con el tope que se enseñó (no prueba
  que alguien lo leyera: un cliente con el token de la sesión puede pedir el aviso y
  confirmar). La escritura es la misma de la orden (``trabajos.activar``/``desactivar``).
* Activar o desactivar desde la app olvida, en este mismo proceso, los resultados de
  ``check_fn`` del motor; «Comprobar de nuevo» olvida además la lista de herramientas ya
  calculada. Una conversación que se abra justo después ya ve (o deja de ver) las
  herramientas sin esperar ni reiniciar (límite «Activación reciente» del plan, 6.4). Una
  conversación ya abierta conserva su lista: eso protege la caché del prompt.
* Detectar los programas ejecuta los del usuario (``--version`` y estado de sesión). Se
  hace al pedirlo la pantalla, como mucho una vez cada ``TTL_DETECCION`` segundos salvo que
  se pida de nuevo a mano, y nunca dos a la vez.
* Listar y ver trabajos no lanza ningún programa: lee el registro, tras la misma
  reconciliación que hace cada orden (que solo mira si los ejecutores siguen vivos).
* El texto de un obrero es dato ajeno: sale sin caracteres de control (``orden.a_la_vista``)
  y recortado; la pantalla lo pinta como texto.
* Sin botones para enviar, cancelar, autorizar carpetas ni crear o retirar copias: eso
  sigue en la orden (decisiones abiertas del dueño). Carpetas y copias solo se muestran.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

from janitor.obreros import ajustes as ajustes_mod
from janitor.obreros import copias, deteccion, orden, registro, trabajos
from janitor.obreros.trabajos import Rechazo
from janitor.plugin import obreros as herramientas

# Los mismos cinco minutos que la disponibilidad de las herramientas.
TTL_DETECCION = herramientas._TTL_DETECCION
# Trabajos que lista la pantalla, de los más recientes; los demás, con «janitor obreros lista».
TOPE_LISTA = 50

_CLAVES_ACTIVAR = ("tope_tokens_dia", "vista", "confirmar")
# El guardado se niega a pisar un config.yaml que no puede leer; su mensaje es del motor y en inglés.
NO_SE_GUARDA = ("No se pudo guardar el config.yaml de este agente: no se puede leer o escribir. "
                "Revísalo y vuelve a intentarlo; no se cambió nada.")

_deteccion: dict = {}
_cerrojo_deteccion = threading.Lock()


class ErrorDeObreros(Exception):
    def __init__(self, codigo: int, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


def _ajustes(home: Path) -> ajustes_mod.Ajustes:
    try:
        return ajustes_mod.leer(home)
    except ValueError as exc:  # config.yaml con error de formato
        raise ErrorDeObreros(409, str(exc)) from None


# ── Programas ──────────────────────────────────────────────────────────────


def _programa(p: deteccion.Programa) -> dict:
    # Lo mismo que «janitor obreros estado --json», sin la ruta del ejecutable.
    return {
        "nombre": p.nombre,
        "instalado": p.ruta is not None,
        "version": p.version,
        "sesion": p.sesion,
        "disponible": p.disponible,
        "detalle": p.detalle,
    }


def programas(forzar: bool = False, detectar=None) -> dict:
    """Claude Code y Codex: instalado, versión, sesión y el motivo si no se pueden usar.

    Con ``forzar`` se vuelve a comprobar aunque haya un resultado reciente (y se guarda,
    para que volver a la pantalla no repita la detección), y se ponen al día las
    herramientas: la próxima conversación de este proceso usa la misma respuesta que ve el
    usuario (:func:`_herramientas_tras_detectar`). Si eso no se pudo, ``aviso`` lo dice.
    """
    detectar = detectar or deteccion.detectar
    with _cerrojo_deteccion:
        guardado = _deteccion.get("valor")
        if not forzar and guardado is not None and time.monotonic() - _deteccion["cuando"] < TTL_DETECCION:
            return guardado
        valor = {
            "programas": [_programa(detectar(nombre)) for nombre in deteccion.PROGRAMAS],
            "comprobado": registro.ahora(),
        }
        _deteccion.update(valor=valor, cuando=time.monotonic())
    if forzar:
        aviso = _herramientas_tras_detectar()
        if aviso:
            return {**valor, "aviso": aviso}
    return valor


def olvidar_programas() -> None:
    with _cerrojo_deteccion:
        _deteccion.clear()


# ── Trabajos ───────────────────────────────────────────────────────────────


def _texto(valor, limite: int) -> str | None:
    recortado = herramientas._recortar(valor, limite)
    return None if recortado is None else orden.a_la_vista(recortado)


def _fila(t: trabajos.Trabajo) -> dict:
    d = t.a_dict()
    return {
        "id": d["id"],
        "programa": d["programa"],
        "modo": d["modo"],
        "estado": d["estado"],
        "creado": d["creado"],
        "inicio": d["inicio"],
        "fin": d["fin"],
        "copia": d["copia"],
        "anterior": d["anterior"],
        "detalle": _texto(d["detalle"], herramientas._RECORTE_LISTA) or "",
        # Ya filtradas por forma de nombre de herramienta (``encargo.nombres_de_herramientas``).
        "negadas": d["negadas"],
        "pregunta": _texto(d["pregunta"], herramientas._RECORTE_LISTA),
    }


def estado(home: Path) -> dict:
    """Activación, topes, carpetas, copias y trabajos de un agente. No ejecuta ningún programa."""
    conf = _ajustes(home)
    trabajos.reconciliar(home)
    lista = trabajos.listar(home)
    recientes = list(reversed(lista[-TOPE_LISTA:]))
    return {
        "activo": conf.activo,
        "topes": {
            "trabajos_a_la_vez": conf.trabajos_a_la_vez,
            "minutos_por_trabajo": conf.minutos_por_trabajo,
            "tope_tokens_dia": conf.tope_tokens_dia,
            "tokens_ultimas_24h": trabajos.tokens_ultimas_24h(home),
        },
        "carpetas": list(conf.carpetas),
        "copias": [c.a_dict() for c in copias.listar(home)],
        "trabajos": [_fila(t) for t in recientes],
        "total_trabajos": len(lista),
    }


def ver(home: Path, id_trabajo: str) -> dict:
    """Un trabajo con su resultado, con los topes de ``obreros_ver``. No consume el aviso:
    el agente que lo encargó se enterará igual en su siguiente mensaje."""
    if not registro.es_id(id_trabajo):
        raise ErrorDeObreros(400, "Identificador de trabajo no válido")
    trabajos.reconciliar(home)
    try:
        t = trabajos.leer(id_trabajo, home)
    except Rechazo as exc:
        raise ErrorDeObreros(404, str(exc)) from None
    d = t.a_dict()
    for campo in ("respuesta", "pregunta"):
        d[campo] = _texto(d[campo], herramientas._RECORTE_VER)
    d["detalle"] = _texto(d["detalle"], herramientas._RECORTE_VER) or ""
    return d


# ── Activación ─────────────────────────────────────────────────────────────


def _vista(perfil: str, tope) -> str:
    texto = json.dumps({"aviso": orden.AVISO_ACTIVAR, "perfil": perfil, "tope_tokens_dia": tope},
                       sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _tope_pedido(valor, actual: int | None) -> int:
    tope = actual if valor is None else valor
    if type(tope) is not int or tope <= 0:
        raise ErrorDeObreros(400, "Hace falta un tope de tokens por día: un número entero mayor que 0")
    return tope


# La próxima conversación puede no enterarse: se dice, en vez de fallar tras haber hecho el resto.
AVISO_SIN_REFRESCAR = (
    "La pantalla está al día, pero una conversación nueva de la app puede no verlo hasta que "
    "reinicies Janitor."
)


def _herramientas_al_dia() -> None:
    """Que la próxima conversación de este proceso vea la activación nueva (plan, 6.4).

    El motor guarda 30 s el resultado de cada ``check_fn``, y con él calcula la lista de
    herramientas: una conversación abierta justo después de activar podía quedarse sin las
    herramientas hasta reiniciar. Basta con olvidar esos resultados: la lista calculada se
    guarda por firma de ``config.yaml``, que acaba de cambiar.
    """
    from tools.registry import invalidate_check_fn_cache

    invalidate_check_fn_cache()


def _herramientas_tras_detectar() -> str | None:
    """Tras «Comprobar de nuevo»: que la próxima conversación use la detección nueva.

    Aquí ``config.yaml`` no cambia, así que la lista de herramientas ya calculada (sin
    caducidad) también hay que olvidarla. Eso solo lo ofrece una función privada del motor
    (la que usa al cambiar un servidor MCP, ``tools/mcp_tool_agent.py``); si una
    sincronización la quita o la renombra, la detección vale igual y se avisa. Devuelve el
    aviso, o None.
    """
    herramientas.olvidar_detecciones()
    _herramientas_al_dia()
    try:
        from model_tools import _clear_tool_defs_cache
    except ImportError:
        return AVISO_SIN_REFRESCAR
    _clear_tool_defs_cache()
    return None


def activar(perfil: str, home: Path, cuerpo: dict) -> dict:
    """Sin ``confirmar``: el aviso de activación, el tope y su ``vista``. Con ``confirmar`` y
    esa ``vista``: activa con ese tope, como ``janitor obreros activar``."""
    if set(cuerpo) - set(_CLAVES_ACTIVAR):
        raise ErrorDeObreros(400, "Activar los obreros solo admite: " + ", ".join(_CLAVES_ACTIVAR))
    tope = _tope_pedido(cuerpo.get("tope_tokens_dia"), _ajustes(home).tope_tokens_dia)
    vista = _vista(perfil, tope)
    if cuerpo.get("confirmar") is not True:
        return {"aviso": orden.AVISO_ACTIVAR, "tope_tokens_dia": tope, "vista": vista, "activado": False}
    if cuerpo.get("vista") != vista:
        raise ErrorDeObreros(409, "Lo que se iba a activar ya no es lo que se enseñó; vuelve a leer el aviso")
    try:
        trabajos.activar(tope, home)
    except Rechazo:
        raise ErrorDeObreros(409, NO_SE_GUARDA) from None
    _herramientas_al_dia()
    return {**estado(home), "activado": True}


def desactivar(home: Path) -> dict:
    """Como ``janitor obreros desactivar``: los trabajos en curso siguen hasta terminar."""
    _ajustes(home)  # un config.yaml con error de formato se explica en español, como al activar
    try:
        trabajos.desactivar(home)
    except Rechazo:
        raise ErrorDeObreros(409, NO_SE_GUARDA) from None
    _herramientas_al_dia()
    return estado(home)
