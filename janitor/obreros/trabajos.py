"""Registro y ciclo de vida de los trabajos de obrero (F7-03, F7-13).

Cada trabajo es un intento: se crea en ``<home>/obreros/<id>/`` y lo ejecuta un proceso
desligado (``janitor.obreros.ejecutor``) que no depende de que Janitor siga abierto.
Aquí está todo lo demás: autorización (activación y carpetas que el usuario eligió) y
topes en cada envío, reanudar con una sesión explícita, cancelar, reconciliar lo que
quedó a medias y el aviso de fin, una sola vez.

El home se resuelve en cada llamada (``get_hermes_home()``) y toda función acepta uno
explícito: un mismo proceso puede servir a varios perfiles.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import os
import shlex
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from janitor.obreros import ajustes as ajustes_mod
from janitor.obreros import procesos
from janitor.obreros.encargo import (
    TOPE_ACEPTACION,
    VARIABLE_PROFUNDIDAD,
    Alcance,
    Cambio,
    Encargo,
    a_prompt,
    comprobar_carpeta,
    comprobar_modelo,
    comprobar_modo,
    comprobar_sesion,
    nombres_de_herramientas,
    pregunta_de,
    una_linea,
    validar,
)
from janitor.obreros.ejecutor import ADAPTADORES
from janitor.obreros.registro import (
    ACTIVOS,
    CARPETA_CONSULTA,
    EJECUTOR,
    ENTRADA,
    ESTADO,
    ESTADOS,
    FINALES,
    MARCA_AVISADO,
    MARCA_CANCELAR,
    REGISTRO_EJECUTOR,
    RESULTADO,
    TRABAJO,
    actualizar_estado,
    ahora,
    es_id,
    escribir_json,
    instante,
    leer_json,
    nuevo_id,
)

CARPETA_RAIZ = "obreros"

# Un trabajo en cola sin ejecutor conocido pasado este tiempo es que su lanzamiento falló.
GRACIA_ARRANQUE = 60.0
_ESPERA_CERROJO = 10.0
_ESPERA_ARRANQUE = 5.0
_CERROJO_VIEJO = 60.0
_ROMPE_VIEJO = 10.0
_CERROJO = ".envio.cerrojo"
_LIMITE_ORIGEN = 200

# Carpetas con credenciales o configuración personal que un obrero nunca debe ver.
_PERSONALES_PROTEGIDAS = (
    ".claude", ".codex", ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker",
    ".password-store", ".config/gcloud", ".local/share/keyrings",
)

Detectar = Callable[[str], object]


class Rechazo(Exception):
    """Un envío u orden que no se puede hacer; el mensaje va en español para el usuario."""


@dataclass(frozen=True)
class Trabajo:
    id: str
    ruta: Path
    datos: dict
    estado_datos: dict
    resultado: dict | None
    avisado: bool

    @property
    def estado(self) -> str:
        nombre = self.estado_datos.get("estado")
        return nombre if nombre in ESTADOS else "en_cola"

    @property
    def activo(self) -> bool:
        return self.estado in ACTIVOS

    @property
    def tokens(self) -> int:
        if not self.resultado:
            return 0
        return sum(
            v for v in (self.resultado.get("tokens_entrada"), self.resultado.get("tokens_salida"))
            if type(v) is int and v >= 0
        )

    def a_dict(self) -> dict:
        resultado = self.resultado or {}
        return {
            "id": self.id,
            "programa": self.datos.get("programa"),
            "modo": self.datos.get("modo"),
            "carpeta": self.datos.get("carpeta"),
            "copia": self.datos.get("copia"),
            "diff": self.datos.get("diff"),
            "modelo": self.datos.get("modelo"),
            "origen": self.datos.get("origen"),
            "anterior": self.datos.get("anterior"),
            # El proyecto adoptado en que trabajó (F8-18); None en una consulta, fuera de todo
            # proyecto o en un trabajo anterior a F8-18.
            "proyecto": nombre_de_proyecto(self),
            "creado": self.datos.get("creado"),
            "inicio": self.estado_datos.get("inicio"),
            "fin": self.estado_datos.get("fin"),
            "estado": self.estado,
            "detalle": self.estado_datos.get("detalle", ""),
            "respuesta": resultado.get("respuesta"),
            # La decisión que el obrero pide al usuario, si cerró con ella (``encargo.MARCA_PREGUNTA``).
            "pregunta": pregunta_de(resultado.get("respuesta")),
            # Herramientas que el programa le negó; en un trabajo terminado, un aviso.
            "negadas": list(nombres_de_herramientas(resultado.get("negadas"))),
            "sesion": resultado.get("sesion"),
            "modelos": resultado.get("modelos"),
            "tokens_entrada": resultado.get("tokens_entrada"),
            "tokens_salida": resultado.get("tokens_salida"),
            "coste_usd": resultado.get("coste_usd"),
            "avisado": self.avisado,
        }


# ── Rutas ──────────────────────────────────────────────────────────────────


def _home(home) -> Path:
    if home is not None:
        return Path(home)
    from hermes_constants import get_hermes_home

    return get_hermes_home()


def raiz(home=None) -> Path:
    return _home(home) / CARPETA_RAIZ


def _ruta(id_trabajo: str, home) -> Path:
    # El id acaba en una ruta: nada que no tenga la forma exacta llega a construirla.
    if not es_id(id_trabajo):
        raise Rechazo(f"Identificador de trabajo no válido: «{id_trabajo}»")
    return raiz(home) / id_trabajo


# ── Lectura ────────────────────────────────────────────────────────────────


def _cargar(ruta: Path) -> Trabajo | None:
    datos = leer_json(ruta / TRABAJO)
    if datos is None or datos.get("id") != ruta.name:
        return None
    return Trabajo(
        id=ruta.name,
        ruta=ruta,
        datos=datos,
        estado_datos=leer_json(ruta / ESTADO) or {},
        resultado=leer_json(ruta / RESULTADO),
        avisado=(ruta / MARCA_AVISADO).exists(),
    )


def leer(id_trabajo: str, home=None) -> Trabajo:
    trabajo = _cargar(_ruta(id_trabajo, home))
    if trabajo is None:
        raise Rechazo(f"No existe el trabajo «{id_trabajo}» o su registro está dañado")
    return trabajo


def listar(home=None) -> list[Trabajo]:
    """Todos los trabajos legibles, del más antiguo al más reciente; los dañados se omiten."""
    base = raiz(home)
    if not base.is_dir():
        return []
    trabajos = (_cargar(r) for r in sorted(base.iterdir()) if es_id(r.name) and r.is_dir())
    return [t for t in trabajos if t is not None]


def activos(home=None) -> list[Trabajo]:
    return [t for t in listar(home) if t.activo]


def tokens_ultimas_24h(home=None) -> int:
    desde = datetime.now(timezone.utc) - timedelta(hours=24)
    total = 0
    for trabajo in listar(home):
        creado = instante(trabajo.datos.get("creado"))
        if creado is not None and creado >= desde:
            total += trabajo.tokens
    return total


# ── Reconciliación ─────────────────────────────────────────────────────────


def _ejecutor_de(trabajo: Trabajo) -> dict | None:
    return trabajo.estado_datos.get("proceso_ejecutor") or leer_json(trabajo.ruta / EJECUTOR)


def _reconciliar_uno(trabajo: Trabajo) -> str | None:
    """Cierra un trabajo activo cuyo ejecutor ya no vive; devuelve el estado nuevo o None."""
    if not trabajo.activo:
        return None
    ejecutor = _ejecutor_de(trabajo)
    if procesos.vive(ejecutor):
        return None
    if ejecutor is None:
        creado = instante(trabajo.datos.get("creado"))
        edad = (datetime.now(timezone.utc) - creado).total_seconds() if creado else GRACIA_ARRANQUE
        if edad < GRACIA_ARRANQUE:
            return None
    # Entre la lectura y la comprobación el ejecutor pudo publicar su resultado y salir:
    # con él ya muerto nadie más escribe, así que lo que se lea ahora es definitivo.
    trabajo = _cargar(trabajo.ruta) or trabajo
    if not trabajo.activo:
        return None
    # El programa pudo quedar huérfano si mataron al ejecutor desde fuera.
    procesos.matar_arbol(trabajo.estado_datos.get("proceso_programa"))

    resultado = trabajo.resultado
    if (trabajo.ruta / MARCA_CANCELAR).exists():
        final, detalle = "cancelado", "Cancelado por el usuario"
    elif resultado is not None and resultado.get("final") in FINALES:
        final = resultado["final"]
        detalle = resultado.get("detalle") if isinstance(resultado.get("detalle"), str) else ""
    else:
        final, detalle = "perdido", "El ejecutor terminó sin dejar resultado"
    actualizar_estado(trabajo.ruta, estado=final, fin=trabajo.estado_datos.get("fin") or ahora(), detalle=detalle)
    return final


def reconciliar(home=None) -> dict[str, str]:
    """Cierra los trabajos activos cuyo ejecutor ya no vive: con su resultado si lo dejó
    guardado, o como ``perdido``. Nunca relanza nada; repetirla no cambia nada más."""
    cerrados = {}
    for trabajo in listar(home):
        final = _reconciliar_uno(trabajo)
        if final is not None:
            cerrados[trabajo.id] = final
    return cerrados


# ── Autorización ───────────────────────────────────────────────────────────


def _misma(a: Path, b: Path) -> bool:
    # Por identidad en disco: en un volumen que no distingue mayúsculas, «.SSH» y «.ssh»
    # son la misma carpeta con dos grafías.
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _dentro(ruta: Path, base: Path) -> bool:
    if ruta == base or ruta.is_relative_to(base):
        return True
    return any(_misma(tramo, base) for tramo in (ruta, *ruta.parents))


def _resuelta(ruta: Path) -> Path:
    """``ruta`` con sus enlaces seguidos; una ruta que no existe se acepta tal cual.

    Un bucle de enlaces es un error (``OSError``, ELOOP): desde Python 3.13, ``Path.resolve()``
    sin ``strict`` ya no lo detecta y devolvería la propia ruta del bucle como si fuera una
    carpeta cualquiera. ``ALLOW_MISSING`` no existe en las versiones de Python anteriores a esa
    corrección, donde ``resolve()`` sí falla ante el bucle (``RuntimeError``).
    """
    permitir_ausentes = getattr(os.path, "ALLOW_MISSING", None)
    if permitir_ausentes is None:
        return ruta.resolve()
    return Path(os.path.realpath(ruta, strict=permitir_ausentes))


def _protegidas(home: Path) -> list[Path]:
    personal = Path.home()
    rutas = [personal / p for p in _PERSONALES_PROTEGIDAS]
    rutas.append(home)
    # Un perfil vive en <raíz>/profiles/<nombre>; la raíz guarda el .env de todos.
    if home.parent.name == "profiles":
        rutas.append(home.parent.parent)
    for variable in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        if os.environ.get(variable):
            rutas.append(Path(os.environ[variable]))
    return [_resuelta(r) for r in rutas]


def comprobar_carpeta_revision(carpeta: str | None, home=None) -> Path:
    if not carpeta:
        raise Rechazo("En modo revisión hace falta --carpeta con la carpeta del proyecto")
    try:
        comprobar_carpeta(carpeta)
    except ValueError as exc:
        raise Rechazo(str(exc)) from exc
    ruta = Path(carpeta)
    if not ruta.is_dir():
        raise Rechazo(f"La carpeta «{carpeta}» no existe o no es una carpeta")
    real = ruta.resolve()
    if real == Path(real.anchor) or _dentro(Path.home().resolve(), real):
        raise Rechazo(
            "No se le da al obrero la raíz, tu carpeta personal entera ni una que la "
            "contenga: elige la carpeta del proyecto"
        )
    for protegida in _protegidas(_home(home).resolve()):
        if _dentro(real, protegida) or _dentro(protegida, real):
            raise Rechazo(
                f"La carpeta «{carpeta}» es o contiene configuración personal o de Janitor "
                "(credenciales incluidas): el obrero no puede verla"
            )
    return real


def _autorizada(real: Path, ajustes: ajustes_mod.Ajustes) -> bool:
    # Por ruta resuelta y por identidad en disco, como las carpetas protegidas.
    return any(_dentro(real, _resuelta(Path(base))) for base in ajustes.carpetas)


def _comprobar_autorizada(real: Path, ajustes: ajustes_mod.Ajustes) -> None:
    if not _autorizada(real, ajustes):
        raise Rechazo(
            f"La carpeta «{real}» no está autorizada para los obreros. Solo el usuario puede "
            f'autorizarla, ejecutando en su terminal: janitor obreros autorizar "{real}"'
        )


def _comprobar_origen(origen) -> str | None:
    if origen is None:
        return None
    if (
        not isinstance(origen, str)
        or not origen.strip()
        or len(origen) > _LIMITE_ORIGEN
        or any(not c.isprintable() for c in origen)
    ):
        raise Rechazo("El origen debe ser un texto corto de una línea")
    return origen


DESACTIVADOS = "Los obreros están desactivados en este perfil. Actívalos con «janitor obreros activar»."


def _leer_ajustes(home: Path) -> ajustes_mod.Ajustes:
    try:
        return ajustes_mod.leer(home)
    except ValueError as exc:
        raise Rechazo(str(exc)) from exc


def comprobar_activo(home=None) -> None:
    """Rechaza con el mismo mensaje que un envío si la función está desactivada."""
    if not _leer_ajustes(_home(home)).activo:
        raise Rechazo(DESACTIVADOS)


def _comprobar_activado(ajustes: ajustes_mod.Ajustes) -> None:
    if not ajustes.activo:
        raise Rechazo(DESACTIVADOS)
    if ajustes.tope_tokens_dia is None:
        raise Rechazo(
            "Falta el tope de tokens por día. Fíjalo con «janitor obreros activar --tope-tokens-dia N»."
        )


def _comprobar_topes(ajustes: ajustes_mod.Ajustes, home: Path) -> None:
    en_marcha = len(activos(home))
    if en_marcha >= ajustes.trabajos_a_la_vez:
        raise Rechazo(
            f"Ya hay {en_marcha} trabajos en marcha y el tope es {ajustes.trabajos_a_la_vez} a la vez: "
            "espera a que termine alguno o cancélalo"
        )
    gastados = tokens_ultimas_24h(home)
    if gastados >= ajustes.tope_tokens_dia:
        raise Rechazo(
            f"Se alcanzó el tope de tokens del día ({gastados} de {ajustes.tope_tokens_dia} en las "
            "últimas 24 horas). Súbelo con «janitor obreros activar --tope-tokens-dia N» o espera."
        )


# ── Proyectos (F8-18) ──────────────────────────────────────────────────────
#
# Un trabajo es de un proyecto si su carpeta (la de revisión, o el origen de su copia) cae
# dentro de un proyecto **adoptado** de la carpeta de proyectos. Lo decide Janitor al
# enviar y lo apunta en ``trabajo.json`` (``proyecto``: id, nombre y ruta); ni el agente ni
# la ficha lo eligen. El estado de proyectos vive en la raíz de Janitor: se deduce del home
# del agente, nunca de ``HERMES_HOME`` del proceso (uno puede servir a varios agentes).
#
# «Por revisar» (la ficha cambió tras adoptarlo) sigue siendo del proyecto: las preferencias
# y los topes son del usuario y no salen de la ficha, y un ``git pull`` ajeno no puede
# aflojar un tope ni quitar sus instrucciones. Lo único que no entra es la ficha.

_CERROJO_PROYECTOS = ".obreros-proyectos.cerrojo"
_TOPE_FICHA = 1500
_PRINCIPAL = "default"


def raiz_de(home) -> Path:
    """La raíz de Janitor de un home de agente: ``<raíz>/profiles/<agente>`` o la propia raíz."""
    home = _home(home)
    return home.parent.parent if home.parent.name == "profiles" else home


def _agente_de(home: Path) -> str:
    return home.name if home.parent.name == "profiles" else _PRINCIPAL


def _home_de_agente(raiz: Path, agente: str) -> Path:
    return raiz if agente == _PRINCIPAL else raiz / "profiles" / agente


@dataclass(frozen=True)
class EnProyecto:
    id: str | None  # None hasta que el primer envío que sale adelante lo apunta
    nombre: str
    ruta: Path
    raiz: Path
    entrada: dict
    preferencias: object  # janitor.proyectos.preferencias.Preferencias
    ficha: object | None  # la ficha, solo si el proyecto está adoptado y vigente

    def a_dict(self) -> dict:
        return {"id": self.id, "nombre": self.nombre, "ruta": str(self.ruta)}

    def homes_del_equipo(self) -> list[Path]:
        from janitor.proyectos import equipo

        return [_home_de_agente(self.raiz, m.agente) for m in equipo.leer(self.entrada)]


_SIN_ENVIOS = "Hasta entonces no se envían trabajos con carpeta a los obreros."


def _leer_estado_proyectos(raiz: Path, consecuencia: str = _SIN_ENVIOS):
    from janitor.proyectos import estado

    try:
        return estado.leer(raiz)
    except estado.EstadoIlegible as exc:
        # Sin poder leerlo no se sabe si hay topes de proyecto: no se envía nada a una carpeta.
        raise Rechazo(f"{exc}. {consecuencia}") from exc


def orden_preferencias(nombre: str) -> str:
    """La orden que cambia las preferencias de un proyecto, lista para pegar en un shell."""
    return f"janitor proyectos obreros {shlex.quote(nombre)}"


def proyecto_en(real: Path, home) -> EnProyecto | None:
    """El proyecto adoptado (también «por revisar») que contiene la carpeta resuelta ``real``.

    None si no hay carpeta de proyectos, si ``real`` no cae dentro de un proyecto (la propia
    carpeta de proyectos o una de encima no son de ninguno) o si ese proyecto no está
    adoptado. Solo lee: el id estable lo apunta ``_con_id_apuntado`` cuando el envío ya no
    se puede rechazar, así que un envío rechazado no deja rastro en ``proyectos.yaml``.
    """
    from janitor.proyectos import adopcion, carpeta, preferencias

    raiz = raiz_de(home)
    est = _leer_estado_proyectos(raiz)
    if not est.carpeta:
        return None
    base = Path(est.carpeta)
    if real == base or not real.is_relative_to(base):
        return None
    nombre = real.relative_to(base).parts[0]
    try:
        ruta = carpeta.resolver(str(base), nombre)
    except carpeta.ProyectoDesconocido:
        return None
    entrada = est.proyectos.get(str(ruta))
    if not isinstance(entrada, dict):
        return None
    vigente = adopcion.vigente_en(str(ruta), raiz)
    return EnProyecto(
        id=preferencias.id_de(entrada), nombre=nombre, ruta=ruta, raiz=raiz, entrada=entrada,
        preferencias=preferencias.leer(entrada), ficha=None if vigente is None else vigente.ficha,
    )


def _con_id_apuntado(p: EnProyecto) -> EnProyecto:
    """``p`` con su id estable, que se apunta en ``proyectos.yaml`` si aún no lo tenía."""
    from janitor.proyectos import preferencias

    if p.id is not None:
        return p
    try:
        id_proyecto = preferencias.asegurar_id(str(p.ruta), p.raiz)
    except ValueError as exc:  # estado ilegible u ocupado entre medias
        raise Rechazo(str(exc)) from exc
    if id_proyecto is None:
        raise Rechazo(f"El proyecto «{p.nombre}» se retiró mientras se enviaba el trabajo; no se envió nada")
    return dataclasses.replace(p, id=id_proyecto)


def _proyecto_guardado(trabajo: Trabajo) -> dict | None:
    valor = trabajo.datos.get("proyecto")
    return valor if isinstance(valor, dict) else None


def nombre_de_proyecto(trabajo: Trabajo) -> str | None:
    """El nombre apuntado en ``trabajo.json``, en una línea y sin controles: se edita a mano y
    acaba en pantalla y en lo que lee el agente."""
    guardado = _proyecto_guardado(trabajo)
    nombre = None if guardado is None else guardado.get("nombre")
    return una_linea(nombre, 200) if isinstance(nombre, str) else None


def es_del_proyecto(trabajo: Trabajo, id_proyecto: str | None, ruta: Path,
                    copias_del_proyecto: frozenset[str] = frozenset(), vistos: dict | None = None) -> bool:
    """Si ``trabajo`` es del proyecto ``id_proyecto`` (ruta resuelta ``ruta``).

    Con el campo ``proyecto`` (F8-18), por su id: un proyecto retirado y vuelto a adoptar con
    el mismo nombre tiene otro id y no hereda trabajos. Con ``proyecto: null`` no es de
    ninguno. Un trabajo anterior a F8-18 (sin el campo) se deduce de dónde trabajó el obrero:
    en una copia que sale del proyecto (``copias_del_proyecto``) o, en revisión, en la carpeta
    del proyecto o dentro, comparando la ruta guardada sin seguir enlaces de hoy.
    """
    if "proyecto" in trabajo.datos:
        guardado = _proyecto_guardado(trabajo)
        return guardado is not None and id_proyecto is not None and guardado.get("id") == id_proyecto
    copia = trabajo.datos.get("copia")
    if copia is not None:
        return isinstance(copia, str) and copia in copias_del_proyecto
    if trabajo.datos.get("modo") != "revision":
        return False
    carpeta = trabajo.datos.get("carpeta")
    if not isinstance(carpeta, str):
        return False
    if vistos is not None and carpeta in vistos:
        return vistos[carpeta]
    suyo = bajo(ruta_guardada(carpeta), ruta)
    if vistos is not None:
        vistos[carpeta] = suyo
    return suyo


def en_marcha(trabajo: Trabajo) -> bool:
    """Activo y con su ejecutor vivo (o aún en la gracia de arranque), mirado sin escribir:
    así se cuentan los trabajos de otro agente sin reconciliar su registro."""
    if not trabajo.activo:
        return False
    ejecutor = _ejecutor_de(trabajo)
    if procesos.vive(ejecutor):
        return True
    if ejecutor is not None:
        return False
    creado = instante(trabajo.datos.get("creado"))
    return creado is not None and (datetime.now(timezone.utc) - creado).total_seconds() < GRACIA_ARRANQUE


@dataclass(frozen=True)
class UsoDeProyecto:
    en_marcha: int
    tokens_ultimas_24h: int
    sin_leer: tuple[str, ...]  # agentes cuyo registro no se pudo leer
    tareas_sin_leer: tuple[str, ...] = ()  # registros de tareas asignadas (F8-20) que no se pudieron leer


def uso_del_proyecto(id_proyecto: str, homes, *, raiz: Path) -> UsoDeProyecto:
    """La cuenta única del proyecto: trabajos en marcha y tokens de 24 h de los obreros de
    ``homes`` más las tareas asignadas del proyecto (F8-20, en la raíz de Janitor ``raiz``).

    Solo cuentan los trabajos que apuntan ese id: los anteriores a F8-18 no tenían topes de
    proyecto. Un home se lee una vez aunque se repita.
    """
    from janitor.proyectos import ejecucion

    de_tareas = ejecucion.uso_de_tareas(id_proyecto, Path(raiz))
    desde = datetime.now(timezone.utc) - timedelta(hours=24)
    vistos, sin_leer = set(), []
    marcha = tokens = 0
    for home in homes:
        home = Path(home)
        clave = os.path.normcase(os.path.abspath(home))
        if clave in vistos:
            continue
        vistos.add(clave)
        try:
            lista = listar(home)
        except OSError:
            sin_leer.append(_agente_de(home))
            continue
        for t in lista:
            guardado = _proyecto_guardado(t)
            if guardado is None or guardado.get("id") != id_proyecto:
                continue
            marcha += en_marcha(t)
            creado = instante(t.datos.get("creado"))
            if creado is not None and creado >= desde:
                tokens += t.tokens
    marcha += de_tareas.en_marcha
    tokens += de_tareas.tokens_ultimas_24h
    return UsoDeProyecto(marcha, tokens, tuple(sin_leer), de_tareas.sin_leer)


def _tope(proyecto, agente):
    return agente if proyecto is None else min(proyecto, agente)


def topes_efectivos(p: EnProyecto, ajustes: ajustes_mod.Ajustes) -> dict:
    """Los topes del proyecto recortados a los del agente: nunca los superan, aunque el del
    agente baje después de fijar los del proyecto. ``None``: el proyecto no fija ese tope."""
    pref = p.preferencias
    return {
        "trabajos_a_la_vez": None if pref.trabajos_a_la_vez is None
        else _tope(pref.trabajos_a_la_vez, ajustes.trabajos_a_la_vez),
        "tope_tokens_dia": None if pref.tope_tokens_dia is None or ajustes.tope_tokens_dia is None
        else _tope(pref.tope_tokens_dia, ajustes.tope_tokens_dia),
        "minutos_por_trabajo": _tope(pref.minutos_por_trabajo, ajustes.minutos_por_trabajo),
    }


def _comprobar_topes_proyecto(p: EnProyecto, ajustes: ajustes_mod.Ajustes, home: Path) -> None:
    topes = topes_efectivos(p, ajustes)
    if p.id is None or (topes["trabajos_a_la_vez"] is None and topes["tope_tokens_dia"] is None):
        return  # sin id todavía, ningún trabajo lo apunta: nada que sumar
    # Los agentes del equipo y el que envía (aunque no esté en el equipo): ningún otro.
    uso = uso_del_proyecto(p.id, [home, *p.homes_del_equipo()], raiz=p.raiz)
    if uso.sin_leer:
        raise Rechazo(
            f"No se pudo leer el registro de obreros de {', '.join(uso.sin_leer)}, del equipo del proyecto "
            f"«{p.nombre}»: sin él no se puede sumar su gasto. Revisa los permisos de su carpeta obreros."
        )
    if uso.tareas_sin_leer:
        from janitor.proyectos import ejecucion

        raise Rechazo(ejecucion.sin_leer_texto(uso.tareas_sin_leer))
    orden_cambio = orden_preferencias(p.nombre)
    if topes["trabajos_a_la_vez"] is not None and uso.en_marcha >= topes["trabajos_a_la_vez"]:
        raise Rechazo(
            f"El proyecto «{p.nombre}» ya tiene {uso.en_marcha} trabajos en marcha (sumando los agentes de su "
            f"equipo, con sus tareas asignadas) y su tope es {topes['trabajos_a_la_vez']} a la vez: espera a que termine alguno. "
            f"El tope lo cambia el usuario con «{orden_cambio}»."
        )
    if topes["tope_tokens_dia"] is not None and uso.tokens_ultimas_24h >= topes["tope_tokens_dia"]:
        raise Rechazo(
            f"Se alcanzó el tope de tokens del día del proyecto «{p.nombre}» ({uso.tokens_ultimas_24h} de "
            f"{topes['tope_tokens_dia']} en las últimas 24 horas, sumando los agentes de su equipo, con sus "
            "tareas asignadas). Lo cambia el "
            f"usuario con «{orden_cambio}», o espera."
        )


def _cerrojo_proyectos(raiz: Path):
    """Un solo cerrojo en la raíz para los envíos a proyectos de todos los agentes: dos agentes
    que envían a la vez al mismo proyecto no se saltan su tope. Se toma siempre antes que el
    cerrojo de envío del agente (nunca al revés), así que no se esperan el uno al otro."""
    return cerrojo_archivo(
        raiz / _CERROJO_PROYECTOS, _ESPERA_CERROJO, "Otro envío de obreros a un proyecto está en marcha; inténtalo de nuevo",
    )


def _referencia(p: EnProyecto, la_copia) -> str:
    if la_copia is not None:
        return f"el commit {la_copia.base}, base de la copia de trabajo"
    from janitor.proyectos import git

    info = git.leer(p.ruta)
    actual = "tal como está ahora en la carpeta (sin commit fijado: lo no confirmado también cuenta)"
    if info is None:
        return "sin Git: el contenido actual de la carpeta"
    if info.rama:
        return f"la rama {info.rama}, {actual}"
    if info.commit:
        return f"el commit {info.commit} (sin rama), {actual}"
    return f"el repositorio {actual}"


def _contexto_de_ficha(ficha) -> str:
    if ficha is None:
        return ""
    texto = "\n\n".join(x for x in (getattr(ficha, "descripcion", ""), getattr(ficha, "instrucciones", "")) if x)
    if len(texto) > _TOPE_FICHA:
        texto = texto[:_TOPE_FICHA] + "\n[…recortado: lo largo va en el AGENTS.md del proyecto]"
    return texto


def _alcance(p: EnProyecto, la_copia, carpeta: Path, home: Path, minutos: float, anterior: str | None,
             aceptacion_anterior: str | None) -> Alcance:
    lugar = str(carpeta) if la_copia is None else f"{carpeta} (copia de trabajo de {la_copia.origen})"
    return Alcance(
        proyecto=p.nombre, carpeta=lugar, referencia=_referencia(p, la_copia), agente=_agente_de(home),
        minutos=minutos, instrucciones=p.preferencias.instrucciones,
        contexto_ficha=_contexto_de_ficha(p.ficha), reanuda=anterior,
        aceptacion_anterior=aceptacion_anterior,
    )


def filtrar_por_proyecto(lista: list[Trabajo], nombre: str, home=None) -> list[Trabajo]:
    """Los trabajos de ``lista`` que son del proyecto ``nombre`` de la carpeta de proyectos.

    El nombre se valida contra el disco (un solo tramo, sin enlaces). Solo lee: no apunta id.
    """
    from janitor.obreros import copias
    from janitor.proyectos import carpeta, preferencias

    home = _home(home)
    est = _leer_estado_proyectos(raiz_de(home), "Hasta entonces no se puede filtrar por proyecto.")
    if not est.carpeta:
        raise Rechazo("Todavía no hay carpeta de proyectos: elígela con «janitor proyectos carpeta RUTA»")
    try:
        ruta = carpeta.resolver(est.carpeta, nombre)
    except carpeta.ProyectoDesconocido as exc:
        raise Rechazo(str(exc)) from exc
    id_proyecto = preferencias.id_de(est.proyectos.get(str(ruta)))
    del_proyecto = frozenset(c.id for c in copias.listar(home) if bajo(ruta_guardada(c.origen), ruta))
    vistos: dict = {}
    return [t for t in lista if es_del_proyecto(t, id_proyecto, ruta, del_proyecto, vistos)]


def ruta_guardada(valor) -> Path | None:
    """Una ruta que guardó el motor, tal cual: sin seguir enlaces que hoy apunten a otro sitio.
    El motor ya la guardó resuelta; aquí solo se quitan «.» y «..» por escrito."""
    if not isinstance(valor, str) or not valor or "\x00" in valor or not os.path.isabs(valor):
        return None
    return Path(os.path.normpath(valor))


def bajo(ruta: Path | None, base: Path) -> bool:
    return ruta is not None and (ruta == base or ruta.is_relative_to(base))


@dataclass(frozen=True)
class RiesgoAlAutorizar:
    """Por qué autorizar una carpeta pide confirmación: ``proyectos`` es la carpeta de proyectos
    que quedaría autorizada entera; ``ilegible``, el motivo por el que no se sabe."""
    proyectos: str | None = None
    ilegible: str | None = None


def riesgo_al_autorizar(carpeta: str, home=None) -> RiesgoAlAutorizar | None:
    """None si autorizar ``carpeta`` no autoriza todos los proyectos de una vez.

    Si es la carpeta de proyectos o una de encima (autoriza todos, también los que lleguen),
    lo dice. Si ``proyectos.yaml`` no se puede leer, no se sabe: también pide confirmación,
    pero no bloquea. Una carpeta que no se podría autorizar se rechaza aquí con el mismo
    motivo que al autorizar."""
    from janitor.proyectos import estado

    real = comprobar_carpeta_revision(carpeta, home)
    try:
        est = estado.leer(raiz_de(home))
    except estado.EstadoIlegible as exc:
        return RiesgoAlAutorizar(ilegible=str(exc))
    if not est.carpeta or not _dentro(Path(est.carpeta), real):
        return None
    return RiesgoAlAutorizar(proyectos=est.carpeta)


def _detectar_por_defecto(nombre: str):
    from janitor.obreros.deteccion import detectar

    return detectar(nombre)


def _cerrojo_abandonado(ruta: Path) -> bool:
    """El cerrojo lleva la identidad de su dueño: solo se rompe si ese proceso ya no vive.

    Uno sin identidad legible (su dueño murió entre crearlo y anotarse) se da por
    abandonado pasado ``_CERROJO_VIEJO``. Nunca caduca por tiempo con el dueño vivo: una
    orden de Git lenta dentro del cerrojo no deja entrar a otro.
    """
    try:
        edad = time.time() - ruta.stat().st_mtime
    except FileNotFoundError:
        return False
    dueño = leer_json(ruta)
    if dueño is not None and "pid" in dueño:
        return not procesos.vive(dueño)
    return edad > _CERROJO_VIEJO


def _romper(ruta: Path, visto: os.stat_result) -> None:
    """Quita un cerrojo abandonado sin pisar el que otro acaba de crear en su lugar.

    Romper va bajo un segundo cerrojo (``.rompe``) y vuelve a comprobar, ya dentro, que el
    archivo es el mismo que se vio abandonado y que sigue abandonado. Dos que esperan y lo
    ven abandonado a la vez: el primero lo quita y crea el suyo (con su identidad viva); el
    segundo, al volver a mirar, ve ese cerrojo nuevo y no lo toca.
    """
    rompe = ruta.with_name(ruta.name + ".rompe")
    try:
        os.close(os.open(rompe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        # Romper dura milisegundos: uno tan viejo es de quien murió rompiendo.
        with contextlib.suppress(FileNotFoundError):
            if time.time() - rompe.stat().st_mtime > _ROMPE_VIEJO:
                rompe.unlink(missing_ok=True)
        return
    try:
        try:
            actual = os.stat(ruta)
        except FileNotFoundError:
            return
        mismo = (actual.st_dev, actual.st_ino, actual.st_mtime_ns) == (visto.st_dev, visto.st_ino, visto.st_mtime_ns)
        if mismo and _cerrojo_abandonado(ruta):
            ruta.unlink(missing_ok=True)
    finally:
        rompe.unlink(missing_ok=True)


@contextlib.contextmanager
def cerrojo_archivo(ruta: Path, espera: float, ocupado: str):
    """Exclusión entre procesos con un archivo creado de forma exclusiva."""
    limite = time.monotonic() + espera
    while True:
        try:
            fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError:
            try:
                visto = os.stat(ruta)
            except FileNotFoundError:
                continue
            if _cerrojo_abandonado(ruta):
                _romper(ruta, visto)
                continue
            if time.monotonic() > limite:
                raise Rechazo(ocupado) from None
            time.sleep(0.1)
    with os.fdopen(fd, "w", encoding="utf-8") as archivo:
        archivo.write(json.dumps(procesos.identidad_propia()))
    try:
        yield
    finally:
        ruta.unlink(missing_ok=True)


def _cerrojo_envio(base: Path):
    """Exclusión entre envíos simultáneos, para que el tope de trabajos a la vez se cumpla."""
    base.mkdir(parents=True, exist_ok=True)
    return cerrojo_archivo(base / _CERROJO, _ESPERA_CERROJO, "Otro envío de obreros está en marcha; inténtalo de nuevo")


# ── Envío ──────────────────────────────────────────────────────────────────


def _entorno_ejecutor(adaptador) -> dict[str, str]:
    import janitor

    entorno = adaptador.entorno(os.environ)
    # El ejecutor importa janitor aunque el paquete no esté instalado en el entorno.
    raiz_paquete = str(Path(janitor.__file__).resolve().parent.parent)
    entorno["PYTHONPATH"] = raiz_paquete
    return entorno


def _lanzar_ejecutor(ruta: Path, adaptador) -> None:
    with open(ruta / REGISTRO_EJECUTOR, "wb") as registro:
        # Salida a un archivo, nunca a una tubería: si Janitor se cierra, el ejecutor sigue.
        proceso = subprocess.Popen(
            [sys.executable, "-m", "janitor.obreros.ejecutor", str(ruta)],
            cwd=str(ruta),
            stdin=subprocess.DEVNULL,
            stdout=registro,
            stderr=registro,
            env=_entorno_ejecutor(adaptador),
            **procesos.opciones_desligado(),
        )
    ident = procesos.identidad(proceso.pid)
    if ident is not None:
        escribir_json(ruta / EJECUTOR, ident)
    # Recoge al hijo cuando termine, para que un proceso largo (pasarela, app) no acumule zombis.
    threading.Thread(target=proceso.wait, name=f"obrero-{ruta.name}", daemon=True).start()


def _a_encargo(encargo) -> Encargo:
    if isinstance(encargo, Encargo):
        return encargo
    try:
        return validar(encargo)
    except ValueError as exc:
        raise Rechazo(str(exc)) from exc


def _enviar(
    *,
    programa: str | None,
    modo: str,
    encargo,
    carpeta: str | None,
    modelo: str | None,
    origen: str | None,
    home,
    detectar: Detectar | None,
    sesion: str | None = None,
    anterior: str | None = None,
    carpeta_reanudada: Path | None = None,
    copia: str | None = None,
    aceptacion_anterior: str | None = None,
) -> Trabajo:
    if os.environ.get(VARIABLE_PROFUNDIDAD):
        raise Rechazo("Un obrero no puede encargar trabajo a otro obrero")
    if programa is not None and programa not in ADAPTADORES:
        raise Rechazo(f"Programa desconocido «{programa}»: usa «claude» o «codex»")
    try:
        comprobar_modo(modo)
        if modelo is not None:
            comprobar_modelo(modelo)
        if sesion is not None:
            comprobar_sesion(sesion)
    except ValueError as exc:
        raise Rechazo(str(exc)) from exc
    origen = _comprobar_origen(origen)
    encargo = _a_encargo(encargo)
    home = _home(home)
    ajustes = _leer_ajustes(home)
    _comprobar_activado(ajustes)

    from janitor.obreros import copias

    la_copia = None
    revision = carpeta_reanudada is None and copia is None and modo == "revision"
    if carpeta_reanudada is not None:
        carpeta_proyecto = carpeta_reanudada
    elif copia is not None:
        if carpeta:
            raise Rechazo("Con una copia de trabajo no se da --carpeta: el obrero trabaja en la copia")
        if modo == "consulta":
            raise Rechazo("En modo consulta el obrero no ve ninguna carpeta: quita --copia o usa otro modo")
        la_copia = copias.para_envio(copia, home, ajustes)
        carpeta_proyecto = la_copia.arbol
    elif modo == "construccion":
        raise Rechazo(
            "En modo construcción hace falta --copia con una copia de trabajo que haya creado el "
            "usuario (janitor obreros copia crear CARPETA): el obrero nunca escribe en el proyecto"
        )
    elif revision:
        carpeta_proyecto = comprobar_carpeta_revision(carpeta, home)
        _comprobar_autorizada(carpeta_proyecto, ajustes)
    elif carpeta:
        raise Rechazo("En modo consulta el obrero no ve ninguna carpeta: quita --carpeta o usa el modo revisión")
    else:
        carpeta_proyecto = None

    # Dónde trabaja de verdad: la carpeta revisada o el proyecto del que sale la copia.
    def donde() -> Path | None:
        if la_copia is not None:
            return Path(la_copia.origen).resolve()
        return carpeta_proyecto if revision else None

    proyecto = None if donde() is None else proyecto_en(donde(), home)
    if programa is None:
        programa = None if proyecto is None else proyecto.preferencias.obrero
        if programa is None:
            raise Rechazo("Falta el programa: «claude» o «codex» (o un obrero preferido en el proyecto)")
    if proyecto is not None and anterior is None and not encargo.aceptacion:
        raise Rechazo(
            f"Es un trabajo del proyecto «{proyecto.nombre}»: el encargo lleva «aceptacion», cómo se "
            "comprobará que está hecho (y, si hace falta, «archivos», a qué se ciñe)"
        )

    detectado = (detectar or _detectar_por_defecto)(programa)
    if not getattr(detectado, "disponible", False):
        raise Rechazo(f"«{programa}» no se puede usar: {detectado.detalle}")

    base = raiz(home)
    cerrojo_proyectos = contextlib.nullcontext() if proyecto is None else _cerrojo_proyectos(proyecto.raiz)
    with cerrojo_proyectos, _cerrojo_envio(base):
        # Releídos con el cerrojo tomado: una desactivación, una carpeta retirada o un
        # tope más bajo que llegaron mientras se esperaba también cuentan.
        ajustes = _leer_ajustes(home)
        _comprobar_activado(ajustes)
        if revision:
            _comprobar_autorizada(carpeta_proyecto, ajustes)
        reconciliar(home)
        _comprobar_topes(ajustes, home)
        if la_copia is not None:
            # Releída con el cerrojo tomado: pudo retirarse o perder la autorización.
            la_copia = copias.para_envio(la_copia.id, home, ajustes)
        minutos = ajustes.minutos_por_trabajo
        if proyecto is not None:
            # También releído: preferencias y equipo pudieron cambiar, o el proyecto retirarse.
            proyecto = proyecto_en(donde(), home)
        if proyecto is not None:
            _comprobar_topes_proyecto(proyecto, ajustes, home)
            minutos = topes_efectivos(proyecto, ajustes)["minutos_por_trabajo"]
        id_trabajo = nuevo_id()
        ruta = base / id_trabajo
        consulta = carpeta_proyecto is None
        if consulta:
            carpeta_proyecto = ruta / CARPETA_CONSULTA
        adaptador = ADAPTADORES[programa]
        argv = adaptador.construir_argv(
            detectado.ruta, modo=modo, carpeta=str(carpeta_proyecto), modelo=modelo, sesion=sesion,
            **adaptador.preparar(detectado.ruta),
        )
        # Antes de reservar la copia y de crear nada: un lanzador por lotes de Windows con un
        # argumento que cmd.exe interpretaría se rechaza aquí, sin trabajo ni copia ligada.
        try:
            procesos.comprobar_lanzador(argv)
        except ValueError as exc:
            raise Rechazo(str(exc)) from exc
        ligaba = la_copia is not None and modo == "construccion" and la_copia.programa is None
        cambio = None if la_copia is None else copias.reservar(la_copia, programa, modo, home)
        if proyecto is not None:
            # Tras el último rechazo (también los de la copia): ahora sí se apunta su id si faltaba.
            # Si eso falla (cerrojo de proyectos.yaml ocupado, archivo ilegible, proyecto retirado),
            # se deshace el ligado que esta reserva acaba de escribir: la copia queda como estaba.
            try:
                proyecto = _con_id_apuntado(proyecto)
            except Rechazo:
                if ligaba:
                    copias.desligar(la_copia, programa, home)
                raise
        ruta.mkdir()
        if consulta:
            carpeta_proyecto.mkdir()
        diff = None if cambio is None else Cambio(
            cambio.huella, cambio.base, cambio.parche.decode("utf-8", errors="replace"),
        )
        alcance = None if proyecto is None else _alcance(
            proyecto, la_copia, carpeta_proyecto, home, minutos, anterior, aceptacion_anterior,
        )
        (ruta / ENTRADA).write_text(a_prompt(encargo, modo, diff, alcance), encoding="utf-8", newline="\n")
        escribir_json(ruta / TRABAJO, {
            "id": id_trabajo,
            "programa": programa,
            "modo": modo,
            "carpeta": str(carpeta_proyecto),
            "copia": None if la_copia is None else la_copia.id,
            "diff": None if cambio is None else cambio.huella,
            "modelo": modelo,
            "sesion": sesion,
            "anterior": anterior,
            "origen": origen,
            "proyecto": None if proyecto is None else proyecto.a_dict(),
            # El criterio con que se comprobará; al reanudar, el prompt dice el de aquí.
            "aceptacion": encargo.aceptacion or None,
            "creado": ahora(),
            "tope_segundos": minutos * 60,
            "argv": argv,
        })
        actualizar_estado(ruta, estado="en_cola", detalle="")
        try:
            _lanzar_ejecutor(ruta, adaptador)
        except OSError as exc:
            actualizar_estado(
                ruta, estado="fallido", fin=ahora(),
                detalle=f"No se pudo lanzar el ejecutor ({type(exc).__name__})",
            )
            raise Rechazo("No se pudo lanzar el trabajo en segundo plano") from exc
    return leer(id_trabajo, home)


def enviar(
    *,
    programa: str | None = None,
    modo: str,
    encargo,
    carpeta: str | None = None,
    modelo: str | None = None,
    origen: str | None = None,
    home=None,
    detectar: Detectar | None = None,
    copia: str | None = None,
) -> Trabajo:
    """Comprueba autorización y topes, crea el trabajo y lo lanza en segundo plano.

    ``encargo`` es un :class:`Encargo` o el dict que valida ``encargo.validar``.
    ``copia`` es el id de una copia de trabajo (``janitor.obreros.copias``): obligatoria
    en construcción; en revisión, el obrero revisa el cambio de esa copia.
    Sin ``programa``, el obrero preferido del proyecto en que cae el trabajo, si lo hay.
    Lanza :class:`Rechazo` con el motivo en español si no se puede enviar.
    """
    return _enviar(
        programa=programa, modo=modo, encargo=encargo, carpeta=carpeta, modelo=modelo,
        origen=origen, home=home, detectar=detectar, copia=copia,
    )


def reanudar(
    id_anterior: str,
    *,
    encargo,
    modelo: str | None = None,
    origen: str | None = None,
    home=None,
    detectar: Detectar | None = None,
) -> Trabajo:
    """Otro turno de la conversación de ``id_anterior``: un trabajo nuevo con la sesión que
    ese trabajo devolvió (nunca «la última»), el mismo programa, modo y carpeta."""
    anterior = leer(id_anterior, home)
    if anterior.activo:
        raise Rechazo(f"El trabajo {id_anterior} sigue en marcha; espera a que termine")
    sesion = (anterior.resultado or {}).get("sesion")
    if not isinstance(sesion, str):
        raise Rechazo(f"El trabajo {id_anterior} no dejó una sesión que se pueda reanudar")
    modo = anterior.datos.get("modo")
    carpeta_reanudada = None
    carpeta = anterior.datos.get("carpeta")
    copia = anterior.datos.get("copia")
    if copia is not None:
        # En su copia, nunca en la ruta guardada: la copia se vuelve a comprobar entera.
        carpeta = None
    elif modo == "consulta":
        # La sesión de Claude va ligada a la carpeta: se reanuda en la carpeta vacía de
        # aquel trabajo, recalculada aquí en vez de fiarse de lo guardado.
        carpeta_reanudada = anterior.ruta / CARPETA_CONSULTA
        if not carpeta_reanudada.is_dir():
            raise Rechazo(f"Falta la carpeta de consulta del trabajo {id_anterior}")
        carpeta = None
    return _enviar(
        programa=anterior.datos.get("programa"), modo=modo, encargo=encargo, carpeta=carpeta,
        modelo=modelo if modelo is not None else anterior.datos.get("modelo"),
        origen=origen if origen is not None else anterior.datos.get("origen"),
        home=home, detectar=detectar, sesion=sesion, anterior=id_anterior,
        carpeta_reanudada=carpeta_reanudada, copia=copia,
        aceptacion_anterior=_aceptacion_guardada(anterior),
    )


def _aceptacion_guardada(trabajo: Trabajo) -> str | None:
    """El criterio que apuntó ``trabajo`` al enviarse (los anteriores a F8-18 no apuntaban);
    leído de disco: se valida como si llegara en un encargo."""
    valor = trabajo.datos.get("aceptacion")
    if not isinstance(valor, str) or not valor.strip() or len(valor) > TOPE_ACEPTACION:
        return None
    return valor.strip()


# ── Cancelar, esperar, avisar ──────────────────────────────────────────────


def _esperar_arranque(trabajo: Trabajo) -> Trabajo:
    """Da tiempo al ejecutor a publicar el PID del programa o a cerrar el trabajo.

    El programa corre en su propio grupo: si se matara al ejecutor justo entre lanzarlo y
    anotarlo, quedaría vivo y sin dueño. Con la marca ya puesta, el ejecutor lo mata él
    mismo en cuanto lo anota; aquí solo se espera a que eso sea visible.
    """
    limite = time.monotonic() + _ESPERA_ARRANQUE
    while (
        trabajo.activo
        and not trabajo.estado_datos.get("proceso_programa")
        and procesos.vive(_ejecutor_de(trabajo))
        and time.monotonic() < limite
    ):
        time.sleep(0.05)
        trabajo = _cargar(trabajo.ruta) or trabajo
    return trabajo


def cancelar(id_trabajo: str, home=None) -> Trabajo:
    """Mata el árbol de procesos del trabajo (ejecutor, programa e hijos) y lo deja ``cancelado``."""
    trabajo = leer(id_trabajo, home)
    if not trabajo.activo:
        raise Rechazo(f"El trabajo {id_trabajo} ya terminó ({trabajo.estado})")
    # La marca va primero: un ejecutor que aún no lanzó el programa ya no lo lanzará.
    (trabajo.ruta / MARCA_CANCELAR).touch()
    trabajo = _esperar_arranque(trabajo)
    procesos.matar_arbol(_ejecutor_de(trabajo), trabajo.estado_datos.get("proceso_programa"))
    actual = leer(id_trabajo, home)
    # Si el ejecutor cerró el trabajo justo antes, su estado es el bueno.
    if actual.activo or actual.estado == "cancelado":
        actualizar_estado(trabajo.ruta, estado="cancelado", fin=ahora(), detalle="Cancelado por el usuario")
    # Lo canceló el propio usuario: no hace falta avisarle.
    marcar_avisado(id_trabajo, home)
    return leer(id_trabajo, home)


def esperar(id_trabajo: str, home=None, *, tope_segundos: float | None = None,
            intervalo: float = 1.0) -> Trabajo:
    """Espera a que el trabajo termine (o a ``tope_segundos``) y lo devuelve."""
    limite = None if tope_segundos is None else time.monotonic() + tope_segundos
    while True:
        trabajo = leer(id_trabajo, home)
        if _reconciliar_uno(trabajo) is not None:
            trabajo = leer(id_trabajo, home)
        if not trabajo.activo or (limite is not None and time.monotonic() >= limite):
            return trabajo
        time.sleep(intervalo)


def pendientes_de_aviso(origen: str | None = None, home=None) -> list[Trabajo]:
    """Trabajos terminados cuyo resultado todavía no se entregó (de ``origen``, si se da)."""
    reconciliar(home)
    return [
        t for t in listar(home)
        if not t.activo
        and t.estado != "cancelado"
        and not t.avisado
        and (origen is None or t.datos.get("origen") == origen)
    ]


def marcar_avisado(id_trabajo: str, home=None) -> bool:
    """Reserva la entrega del aviso. Solo un llamador recibe True: la marca se crea de forma
    exclusiva, así que dos lectores a la vez no entregan el mismo resultado dos veces."""
    ruta = leer(id_trabajo, home).ruta
    try:
        os.close(os.open(ruta / MARCA_AVISADO, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        return False
    return True


# ── Activación ─────────────────────────────────────────────────────────────


def activar(tope_tokens_dia: int | None = None, home=None) -> ajustes_mod.Ajustes:
    home = _home(home)
    actuales = _leer_ajustes(home)
    tope = tope_tokens_dia if tope_tokens_dia is not None else actuales.tope_tokens_dia
    if type(tope) is not int or tope <= 0:
        raise Rechazo("Hace falta un tope de tokens por día (un entero mayor que 0)")
    _guardar(home, activo=True, tope_tokens_dia=tope)
    return ajustes_mod.leer(home)


def desactivar(home=None) -> ajustes_mod.Ajustes:
    home = _home(home)
    _guardar(home, activo=False)
    return ajustes_mod.leer(home)


# ── Carpetas autorizadas (modo revisión) ───────────────────────────────────


def carpetas(home=None) -> tuple[str, ...]:
    return _leer_ajustes(_home(home)).carpetas


def autorizar(carpeta: str, home=None) -> tuple[str, ...]:
    """Añade ``carpeta`` (resuelta) a las autorizadas. Se rechaza con el mismo criterio que
    un envío en revisión: ni la raíz, ni la carpeta personal, ni configuración o credenciales."""
    home = _home(home)
    real = str(comprobar_carpeta_revision(carpeta, home))
    actuales = _leer_ajustes(home).carpetas
    if real not in actuales:
        _guardar(home, carpetas=[*actuales, real])
    return carpetas(home)


def retirar(carpeta: str, home=None) -> tuple[str, ...]:
    """Quita ``carpeta`` de las autorizadas (por ruta resuelta o por identidad en disco)."""
    try:
        comprobar_carpeta(carpeta)
    except ValueError as exc:
        raise Rechazo(str(exc)) from exc
    home = _home(home)
    buscada = Path(carpeta).resolve()
    actuales = _leer_ajustes(home).carpetas
    quedan = [c for c in actuales if not (Path(c).resolve() == buscada or _misma(Path(c), buscada))]
    if len(quedan) == len(actuales):
        raise Rechazo(f"La carpeta «{carpeta}» no estaba autorizada")
    _guardar(home, carpetas=quedan)
    return carpetas(home)


def _guardar(home: Path, **cambios) -> None:
    try:
        ajustes_mod.guardar(home, **cambios)
    except RuntimeError as exc:
        # config.yaml ilegible: el guardado se niega a pisarlo y explica cómo arreglarlo.
        raise Rechazo(str(exc)) from exc
