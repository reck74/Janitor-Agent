"""Preferencias de obreros de un proyecto adoptado (F8-18).

Viven en el estado local de Janitor (``<raíz>/proyectos.yaml``), dentro de la entrada del
proyecto, bajo ``obreros``; nunca en la ficha del repositorio, que solo sugiere. Las escribe
el usuario (``janitor proyectos obreros NOMBRE``); el agente las lee.

- ``obrero``: el programa que se usa si el encargo no nombra ninguno. Es un valor por
  defecto, no una restricción: la revisión cruzada usa el otro.
- ``instrucciones``: texto del usuario que se antepone a cada encargo del proyecto.
- ``trabajos_a_la_vez``, ``minutos_por_trabajo``, ``tope_tokens_dia``: topes del proyecto.
  Se aplican **recortados** al tope del agente que envía (el menor de los dos), así que
  nunca lo superan aunque el del agente baje después. El gasto y los trabajos en marcha
  del proyecto se suman entre todos los agentes de su equipo (decisión 9 del plan).

Retirar el proyecto quita su entrada del estado y con ella estas preferencias, como su equipo.

La entrada del proyecto también guarda un ``id`` estable (``asegurar_id``): los trabajos de
obrero lo apuntan, y un proyecto retirado y vuelto a crear con el mismo nombre recibe otro,
así que no hereda los trabajos ni el gasto del anterior.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

from janitor.proyectos import adopcion as _adopcion
from janitor.proyectos import carpeta as _carpeta
from janitor.proyectos import equipo as _equipo
from janitor.proyectos import estado as _estado
from janitor.proyectos import texto

CLAVE = "obreros"
CLAVE_ID = "id"
PROGRAMAS = ("claude", "codex")
TOPE_INSTRUCCIONES = 2000
CAMPOS = ("obrero", "instrucciones", "trabajos_a_la_vez", "minutos_por_trabajo", "tope_tokens_dia")

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

# Márgenes de cada tope (mínimo, máximo). Fuera de ellos no se guarda, y uno escrito a mano
# no vale (queda solo el del agente). El del agente no tiene mínimo propio, pero un trabajo
# de menos de un minuto o un tope diario de menos de mil tokens no deja terminar nada: no
# es un tope, es un error de tecleo. Los máximos son holgados; el del agente sigue mandando.
LIMITES = {
    "trabajos_a_la_vez": (1, 50),
    "minutos_por_trabajo": (1, 24 * 60),
    "tope_tokens_dia": (1000, 10 ** 10),
}


class PreferenciaInvalida(ValueError):
    """Un valor que no se puede guardar; el mensaje dice por qué."""


@dataclass(frozen=True)
class Preferencias:
    obrero: str | None = None
    instrucciones: str = ""
    trabajos_a_la_vez: int | None = None
    minutos_por_trabajo: float | None = None
    tope_tokens_dia: int | None = None

    def a_dict(self) -> dict:
        return asdict(self)

    @property
    def vacias(self) -> bool:
        return self == Preferencias()


def _en_margen(campo: str, valor) -> bool:
    minimo, maximo = LIMITES[campo]
    return minimo <= valor <= maximo


def _entero(valor, campo: str) -> int | None:
    return valor if type(valor) is int and _en_margen(campo, valor) else None


def _minutos(valor) -> float | None:
    return valor if type(valor) in (int, float) and _en_margen("minutos_por_trabajo", valor) else None


def _margen(campo: str) -> str:
    minimo, maximo = LIMITES[campo]
    return f"entre {minimo} y {maximo}"


def _instrucciones(valor) -> str | None:
    """Limpias de secuencias de control (acaban en un prompt y en pantalla), o None si no sirven."""
    if not isinstance(valor, str):
        return None
    limpio = texto.limpiar(valor, conservar="\n\t").strip()
    return limpio if len(limpio) <= TOPE_INSTRUCCIONES else None


def leer(entrada: Mapping[str, Any] | None) -> Preferencias:
    """Las preferencias guardadas en la entrada de un proyecto.

    El estado se puede editar a mano: un valor mal escrito no existe (como en los ajustes
    del agente). Un tope ignorado deja solo el del agente, que sigue valiendo.
    """
    guardado = entrada.get(CLAVE) if isinstance(entrada, Mapping) else None
    if not isinstance(guardado, Mapping):
        return Preferencias()
    obrero = guardado.get("obrero")
    return Preferencias(
        obrero=obrero if obrero in PROGRAMAS else None,
        instrucciones=_instrucciones(guardado.get("instrucciones")) or "",
        trabajos_a_la_vez=_entero(guardado.get("trabajos_a_la_vez"), "trabajos_a_la_vez"),
        minutos_por_trabajo=_minutos(guardado.get("minutos_por_trabajo")),
        tope_tokens_dia=_entero(guardado.get("tope_tokens_dia"), "tope_tokens_dia"),
    )


def validar_cambios(cambios: Mapping[str, Any]) -> dict:
    """Cada cambio pedido, validado. ``None`` quita la preferencia."""
    desconocidas = set(cambios) - set(CAMPOS)
    if desconocidas:
        raise PreferenciaInvalida("Preferencias desconocidas: " + ", ".join(sorted(map(str, desconocidas))))
    limpios: dict = {}
    for campo, valor in cambios.items():
        if valor is None:
            limpios[campo] = None
        elif campo == "obrero":
            if valor not in PROGRAMAS:
                raise PreferenciaInvalida("El obrero preferido es «claude» o «codex»")
            limpios[campo] = valor
        elif campo == "instrucciones":
            limpio = _instrucciones(valor)
            if limpio is None:
                raise PreferenciaInvalida(
                    f"Las instrucciones son un texto de hasta {TOPE_INSTRUCCIONES} caracteres"
                )
            limpios[campo] = limpio or None
        elif campo == "minutos_por_trabajo":
            if _minutos(valor) is None:
                raise PreferenciaInvalida(f"Los minutos por trabajo son un número {_margen(campo)}")
            limpios[campo] = valor
        else:
            if _entero(valor, campo) is None:
                raise PreferenciaInvalida(f"«{campo}» es un número entero {_margen(campo)}")
            limpios[campo] = valor
    return limpios


def id_de(entrada: Mapping[str, Any] | None) -> str | None:
    valor = entrada.get(CLAVE_ID) if isinstance(entrada, Mapping) else None
    return valor if isinstance(valor, str) and _ID.fullmatch(valor) else None


def _con_id(entrada: dict) -> str:
    actual = id_de(entrada)
    if actual is None:
        actual = entrada[CLAVE_ID] = secrets.token_hex(8)
    return actual


def asegurar_id(ruta: str, raiz: Path | None = None) -> str | None:
    """El id estable del proyecto adoptado en ``ruta`` (lo crea la primera vez), o None si no
    está adoptado. Solo escribe el estado cuando el id todavía no existía."""
    entrada = _estado.leer(raiz).proyectos.get(ruta)
    if not isinstance(entrada, dict):
        return None
    if id_de(entrada) is not None:
        return id_de(entrada)
    with _estado.modificar(raiz) as datos:
        entrada = datos["proyectos"].get(ruta)
        if not isinstance(entrada, dict):
            return None
        return _con_id(entrada)


def _entrada_de(datos: dict, nombre: str) -> dict:
    base = _estado.desde_datos(datos).carpeta
    if not base:
        raise _adopcion.SinCarpeta("Elige primero la carpeta de proyectos")
    entrada = datos["proyectos"].get(str(_carpeta.resolver(base, nombre)))
    if not isinstance(entrada, dict):
        raise _equipo.ProyectoSinAdoptar("Adopta el proyecto antes de fijar sus preferencias de obreros")
    return entrada


def de_proyecto(nombre: str, raiz: Path | None = None) -> Preferencias:
    """Las preferencias del proyecto adoptado ``nombre`` (también «por revisar»)."""
    estado = _estado.leer(raiz)
    if not estado.carpeta:
        raise _adopcion.SinCarpeta("Elige primero la carpeta de proyectos")
    entrada = estado.proyectos.get(str(_carpeta.resolver(estado.carpeta, nombre)))
    if not isinstance(entrada, dict):
        raise _equipo.ProyectoSinAdoptar("Adopta el proyecto antes de fijar sus preferencias de obreros")
    return leer(entrada)


def fijar(nombre: str, cambios: Mapping[str, Any], raiz: Path | None = None) -> Preferencias:
    """Guarda los ``cambios`` (``None`` quita) en el proyecto adoptado ``nombre``.

    Vale también para un proyecto «por revisar»: nada de esto sale de la ficha. Los topes
    no se comparan aquí con los de ningún agente: se recortan al del agente al enviar.
    """
    limpios = validar_cambios(cambios)
    with _estado.modificar(raiz) as datos:
        entrada = _entrada_de(datos, nombre)
        guardado = entrada.get(CLAVE)
        guardado = dict(guardado) if isinstance(guardado, dict) else {}
        for campo, valor in limpios.items():
            if valor is None:
                guardado.pop(campo, None)
            else:
                guardado[campo] = valor
        if guardado:
            entrada[CLAVE] = guardado
        else:
            entrada.pop(CLAVE, None)
        _con_id(entrada)
        return leer(entrada)
