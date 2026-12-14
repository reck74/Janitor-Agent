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
* En la vista de un proyecto (F8-19, :func:`de_proyecto`) se enseña lo mismo, solo
  lectura, por cada agente de su equipo y recortado a ese proyecto.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from janitor.obreros import ajustes as ajustes_mod
from janitor.obreros import copias, deteccion, orden, procesos, registro, trabajos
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


def _cadena(valor) -> str | None:
    # El registro es un archivo que se puede editar a mano: lo que no es texto no se enseña.
    return valor if isinstance(valor, str) else None


def _fila(t: trabajos.Trabajo) -> dict:
    d = t.a_dict()
    return {
        "id": d["id"],
        "programa": _cadena(d["programa"]),
        "modo": _cadena(d["modo"]),
        "estado": d["estado"],
        "creado": _cadena(d["creado"]),
        "inicio": _cadena(d["inicio"]),
        "fin": _cadena(d["fin"]),
        "copia": _cadena(d["copia"]),
        "anterior": _cadena(d["anterior"]),
        "proyecto": _cadena(d["proyecto"]),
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
    caducidad) también hay que olvidarla, además de los resultados de los ``check_fn``. Las
    dos cosas las hace la salida del motor para ``/reload mcp``
    (``agent.tool_snapshot.reprobe_tool_availability``); si una sincronización la quita o la
    renombra, la detección vale igual y se avisa. Devuelve el aviso, o None.
    """
    herramientas.olvidar_detecciones()
    try:
        from agent.tool_snapshot import reprobe_tool_availability
    except ImportError:
        _herramientas_al_dia()
        return AVISO_SIN_REFRESCAR
    reprobe_tool_availability()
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




# ── En la vista de un proyecto (F8-19) ─────────────────────────────────────
#
# Solo lectura y por cada agente del equipo del proyecto: si tiene la función activada,
# si el motor le dejaría revisar la carpeta del proyecto (y por qué entrada), las copias de
# trabajo que salen del proyecto y sus trabajos. Esta vista no escribe ni mata nada: no
# reconcilia (eso lo hace la pantalla Obreros). Un trabajo que figura activo pero cuyo
# ejecutor ya no vive se marca «sin confirmar», mirándolo solo con lecturas.

TOPE_TRABAJOS_PROYECTO = 20
TOPE_COPIAS_PROYECTO = 20
TOPE_ENTRADAS = 20

SIN_ADOPTAR = "Adopta el proyecto para ver aquí los obreros de su equipo"
NO_SE_LEE = ("No se pudieron leer los obreros de este agente: su configuración (config.yaml), o una carpeta "
             "que hay que comprobar (una autorizada o la de configuración de Claude o Codex), no se puede "
             "leer o tiene un error. Corrígelo; los demás agentes del equipo no se ven afectados.")
NO_SE_LEE_REGISTRO = ("No se pudo leer el registro de obreros de este agente (su carpeta obreros no se puede "
                      "leer). Revisa sus permisos; los demás agentes del equipo no se ven afectados.")
# Lo que puede lanzar leer de disco lo de un agente: permisos, rutas imposibles y un bucle de
# enlaces al resolver una ruta (OSError: ``trabajos._resuelta``; RuntimeError solo en un Python
# sin ``os.path.ALLOW_MISSING``) y formato, codificación o un NUL (ValueError, y
# UnicodeDecodeError, que lo es).
# Un error de programación (TypeError, KeyError, AttributeError…) no se tapa.
_FALLOS_DE_LECTURA = (OSError, ValueError, RuntimeError)


def trabajo_del_proyecto(trabajo: trabajos.Trabajo, proyecto: Path, copias_del_proyecto: frozenset[str],
                         vistos: dict | None = None, id_proyecto: str | None = None) -> bool:
    """Si ``trabajo`` es de ``proyecto`` (ruta resuelta, de id ``id_proyecto``).

    Un trabajo enviado desde F8-18 lleva el campo ``proyecto`` y manda su id: uno retirado y
    vuelto a adoptar con el mismo nombre es otro proyecto. Uno anterior se sigue deduciendo de
    dónde trabajó el obrero (``trabajos.es_del_proyecto``): una copia que sale del proyecto,
    o, en revisión, la carpeta del proyecto o una de dentro, por la ruta guardada y sin seguir
    enlaces de hoy. ``vistos`` guarda la respuesta por carpeta en una lectura.
    """
    return trabajos.es_del_proyecto(trabajo, id_proyecto, proyecto, copias_del_proyecto, vistos)


def sin_confirmar(trabajo: trabajos.Trabajo) -> bool:
    """Un trabajo que figura activo pero cuyo ejecutor ya no vive: la reconciliación lo
    cerraría. Se mira como ella (``trabajos._reconciliar_uno``), sin escribir ni matar nada."""
    if not trabajo.activo:
        return False
    ejecutor = trabajos._ejecutor_de(trabajo)
    if procesos.vive(ejecutor):
        return False
    if ejecutor is None:
        creado = registro.instante(trabajo.datos.get("creado"))
        if creado is not None and (datetime.now(timezone.utc) - creado).total_seconds() < trabajos.GRACIA_ARRANQUE:
            return False
    return True


def _real(valor) -> Path | None:
    """Una entrada autorizada, resuelta como la resuelve el motor al enviar, o None."""
    if not isinstance(valor, str) or not valor or "\x00" in valor or not os.path.isabs(valor):
        return None
    return trabajos._resuelta(Path(valor))


def _autorizacion(proyecto: Path, carpeta_proyectos: Path, conf: ajustes_mod.Ajustes, home: Path) -> dict:
    """Si el motor dejaría revisar la carpeta del proyecto y por qué entradas.

    El veredicto son las dos comprobaciones que hace el motor al enviar en revisión: que la
    carpeta se pueda dar a un obrero (``comprobar_carpeta_revision``: ni la raíz ni tu
    carpeta personal, nada con configuración o credenciales) y que esté en la lista
    (``_autorizada``). ``tipo`` de cada entrada: ``proyecto`` (la propia carpeta),
    ``contiene`` (una carpeta por encima, que autoriza también todo lo demás que haya
    dentro) o ``parte`` (una subcarpeta: el proyecto entero no está autorizado).
    """
    entradas = []
    for carpeta in conf.carpetas:
        real = _real(carpeta)
        if real is None:
            continue
        if trabajos._dentro(proyecto, real):
            tipo = "proyecto" if trabajos._dentro(real, proyecto) else "contiene"
        elif trabajos._dentro(real, proyecto):
            tipo = "parte"
        else:
            continue
        entradas.append({
            "carpeta": carpeta,
            "tipo": tipo,
            "todos_los_proyectos": tipo == "contiene" and trabajos._dentro(carpeta_proyectos, real),
        })
    en_la_lista = trabajos._autorizada(proyecto, conf)
    try:
        trabajos.comprobar_carpeta_revision(str(proyecto), home)
        rechazo = None
    except trabajos.Rechazo as exc:
        rechazo = str(exc)
    return {
        "autorizada": en_la_lista and rechazo is None,
        "en_la_lista": en_la_lista,
        "rechazo": rechazo,
        "entradas": entradas[:TOPE_ENTRADAS],
        "total_entradas": len(entradas),
    }


def _agente_en_proyecto(agente: str, rol: str, proyecto: Path, carpeta_proyectos: Path,
                        id_proyecto: str | None = None) -> dict:
    from janitor.desktop_plugin import perfiles

    base = {"agente": agente, "rol": rol}
    try:
        _nombre, home = perfiles.resolve_profile(agente)
    except perfiles.UnknownProfile:
        return {**base, "existe": False}
    # Cualquier fallo al leer lo de este agente se queda en su ficha, con un texto fijo (sin
    # mensajes del sistema); los demás agentes siguen.
    try:
        conf = ajustes_mod.leer(home)
        autorizacion = _autorizacion(proyecto, carpeta_proyectos, conf, home)
    except _FALLOS_DE_LECTURA:
        return {**base, "existe": True, "error": NO_SE_LEE}
    try:
        registro_del_agente = _obreros_de(home, proyecto, id_proyecto)
    except _FALLOS_DE_LECTURA:
        return {**base, "existe": True, "error": NO_SE_LEE_REGISTRO}
    return {
        **base,
        "existe": True,
        "error": None,
        "activo": conf.activo,
        "autorizacion": autorizacion,
        **registro_del_agente,
    }


def _obreros_de(home: Path, proyecto: Path, id_proyecto: str | None = None) -> dict:
    """Copias y trabajos de ``proyecto`` en el registro de un agente (los dañados se omiten)."""
    copias_suyas = [c for c in copias.listar(home) if trabajos.bajo(trabajos.ruta_guardada(c.origen), proyecto)]
    ids = frozenset(c.id for c in copias_suyas)
    vistos: dict = {}
    suyos = [t for t in trabajos.listar(home) if trabajo_del_proyecto(t, proyecto, ids, vistos, id_proyecto)]
    return {
        "copias": [c.a_dict() for c in reversed(copias_suyas[-TOPE_COPIAS_PROYECTO:])],
        "total_copias": len(copias_suyas),
        "trabajos": [{**_fila(t), "sin_confirmar": sin_confirmar(t)}
                     for t in reversed(suyos[-TOPE_TRABAJOS_PROYECTO:])],
        "total_trabajos": len(suyos),
    }


def de_proyecto(nombre: str) -> dict:
    """Los obreros de cada agente del equipo del proyecto ``nombre``, solo lectura.

    Solo de un proyecto adoptado o «por revisar»: los dos tienen equipo, el que enseña la
    sección Equipo. Uno sin adoptar no tiene equipo (``ProyectoSinAdoptar``, 409).
    """
    from janitor.proyectos import adopcion, equipo, estado, preferencias

    examen = adopcion.examinar(nombre)  # valida el nombre contra el disco
    est = estado.leer()
    entrada = est.proyectos.get(examen.ruta)
    # Sin entrada en el estado no está adoptado (o se retiró justo ahora): no hay equipo.
    if examen.situacion == adopcion.SIN_ADOPTAR or not isinstance(entrada, dict) or not est.carpeta:
        raise equipo.ProyectoSinAdoptar(SIN_ADOPTAR)
    proyecto = Path(examen.ruta).resolve()
    carpeta_proyectos = Path(est.carpeta).resolve()
    id_proyecto = preferencias.id_de(entrada)
    return {
        "proyecto": examen.nombre,
        "ruta": examen.ruta,
        "situacion": examen.situacion,
        "carpeta_proyectos": est.carpeta,
        "preferencias": preferencias.leer(entrada).a_dict(),
        "uso": _uso_del_proyecto(id_proyecto, entrada, estado.raiz_janitor()),
        "agentes": [
            _agente_en_proyecto(m.agente, m.rol, proyecto, carpeta_proyectos, id_proyecto)
            for m in equipo.leer(entrada)
        ],
    }


def _uso_del_proyecto(id_proyecto: str | None, entrada: dict, raiz: Path) -> dict:
    """Trabajos en marcha y tokens de 24 h del proyecto: obreros de los agentes del equipo y
    tareas asignadas (el mismo cálculo que el tope del proyecto al enviar y al asignar). Solo lee; un registro ilegible se cuenta
    aparte, sin romper la vista."""
    from janitor.proyectos import equipo

    if id_proyecto is None:  # ningún trabajo lo ha apuntado todavía
        return {"en_marcha": 0, "tokens_ultimas_24h": 0, "sin_leer": [], "tareas_sin_leer": []}
    homes = [raiz if m.agente == equipo.PRINCIPAL else raiz / "profiles" / m.agente for m in equipo.leer(entrada)]
    try:
        uso = trabajos.uso_del_proyecto(id_proyecto, homes, raiz=raiz)
    except _FALLOS_DE_LECTURA:
        return {"en_marcha": None, "tokens_ultimas_24h": None, "sin_leer": [m.agente for m in equipo.leer(entrada)],
                "tareas_sin_leer": []}
    return {"en_marcha": uso.en_marcha, "tokens_ultimas_24h": uso.tokens_ultimas_24h, "sin_leer": list(uso.sin_leer),
            "tareas_sin_leer": list(uso.tareas_sin_leer)}
