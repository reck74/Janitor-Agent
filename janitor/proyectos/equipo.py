"""El equipo de un proyecto: los agentes que trabajan en él, cada uno con su rol.

Un agente es un perfil que ya existe (directiva #19): el equipo no crea agentes ni
sistemas nuevos, solo dice cuáles de los que hay trabajan en este proyecto y de qué.
Se guarda en el estado local de Janitor, dentro de la entrada del proyecto adoptado;
la ficha del repositorio puede sugerir roles, pero no elige a nadie.

Sin equipo escrito, el equipo es el agente principal. Un agente que no está en el
equipo no recibe la ficha del proyecto en sus instrucciones.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from janitor.proyectos import adopcion as _adopcion
from janitor.proyectos import carpeta as _carpeta
from janitor.proyectos import estado as _estado
from janitor.proyectos import texto

PRINCIPAL = "default"
ROL_POR_DEFECTO = "principal"
TOPE_ROL = 60
TOPE_MIEMBROS = 12


class EquipoInvalido(ValueError):
    """El equipo pedido no se puede guardar; el mensaje dice por qué."""


class ProyectoSinAdoptar(ValueError):
    """Solo un proyecto adoptado tiene equipo."""


@dataclass(frozen=True)
class Miembro:
    agente: str
    rol: str


POR_DEFECTO = (Miembro(PRINCIPAL, ROL_POR_DEFECTO),)


def agentes() -> list[str]:
    """Los agentes que se pueden poner en un equipo: los mismos que enseña la pantalla Agentes.

    Una carpeta de perfil sin ``config.yaml`` (el resto de una creación que falló) no es
    un agente con el que se pueda abrir una sesión.
    """
    from hermes_cli.profiles import get_profile_dir, list_profile_names

    return [
        nombre for nombre in list_profile_names()
        if nombre == PRINCIPAL or (Path(get_profile_dir(nombre)) / "config.yaml").is_file()
    ]


def _nombre_de_agente(valor) -> bool:
    from hermes_constants import PROFILE_ID_RE

    return isinstance(valor, str) and bool(PROFILE_ID_RE.fullmatch(valor))


def _rol(valor) -> str:
    """Una línea corta y limpia; vacía si no sirve."""
    if not isinstance(valor, str):
        return ""
    limpio = texto.limpiar(" ".join(valor.split()))
    return limpio if len(limpio) <= TOPE_ROL else ""


def leer(entrada: Mapping[str, Any] | None) -> tuple[Miembro, ...]:
    """El equipo guardado en la entrada de un proyecto; lo que no se entiende se ignora.

    El estado lo puede haber tocado el usuario a mano: un miembro mal escrito no existe,
    y un equipo que se queda sin nadie vuelve a ser el agente principal.
    """
    guardado = entrada.get("equipo") if isinstance(entrada, Mapping) else None
    miembros: dict[str, Miembro] = {}
    for miembro in guardado if isinstance(guardado, list) else ():
        if not isinstance(miembro, Mapping) or not _nombre_de_agente(miembro.get("agente")):
            continue
        rol = _rol(miembro.get("rol"))
        if rol and miembro["agente"] not in miembros:
            miembros[miembro["agente"]] = Miembro(miembro["agente"], rol)
    return tuple(miembros.values()) or POR_DEFECTO


def rol_de(entrada: Mapping[str, Any] | None, agente: str) -> str | None:
    """El rol de ``agente`` en el proyecto, o ``None`` si no está en su equipo."""
    return next((m.rol for m in leer(entrada) if m.agente == agente), None)


def _validar(pedido) -> tuple[Miembro, ...]:
    if not isinstance(pedido, list) or not pedido:
        raise EquipoInvalido("El equipo necesita al menos un agente")
    if len(pedido) > TOPE_MIEMBROS:
        raise EquipoInvalido(f"Un equipo no puede tener más de {TOPE_MIEMBROS} agentes")
    existentes = set(agentes())
    miembros: list[Miembro] = []
    for miembro in pedido:
        agente = miembro.get("agente") if isinstance(miembro, Mapping) else None
        if not _nombre_de_agente(agente) or agente not in existentes:
            raise EquipoInvalido("En el equipo solo pueden estar agentes que ya existen")
        if any(m.agente == agente for m in miembros):
            raise EquipoInvalido(f"El agente «{agente}» está dos veces en el equipo")
        rol = _rol(miembro.get("rol"))
        if not rol:
            raise EquipoInvalido(f"El rol de «{agente}» debe ser un texto corto, de hasta {TOPE_ROL} caracteres")
        miembros.append(Miembro(agente, rol))
    return tuple(miembros)


def con_uno_mas(entrada: Mapping[str, Any] | None, agente: str, rol) -> tuple[Miembro, ...]:
    """El equipo guardado en ``entrada`` más ``agente`` con ``rol``, sin escribir nada.

    Para un agente que todavía no existe (F8-17: se comprueba antes de crearlo y otra vez
    después). Lanza :class:`EquipoInvalido` por las mismas razones que :func:`fijar`, salvo
    la existencia del agente nuevo: un rol que no sirve, un equipo lleno o un miembro que
    ya no existe (no se quita en silencio: lo quita el usuario).
    """
    actuales = leer(entrada)
    if any(m.agente == agente for m in actuales):
        raise EquipoInvalido(f"El agente «{agente}» ya está en el equipo")
    existentes = set(agentes())
    perdido = next((m.agente for m in actuales if m.agente not in existentes), None)
    if perdido:
        raise EquipoInvalido(f"«{perdido}» ya no existe: quítalo del equipo antes de añadir otro agente")
    if len(actuales) >= TOPE_MIEMBROS:
        raise EquipoInvalido(f"Un equipo no puede tener más de {TOPE_MIEMBROS} agentes")
    limpio = _rol(rol)
    if not limpio:
        raise EquipoInvalido(f"El rol debe ser un texto corto, de hasta {TOPE_ROL} caracteres")
    return (*actuales, Miembro(agente, limpio))


def fijar(nombre: str, pedido, raiz: Path | None = None) -> tuple[Miembro, ...]:
    """Guarda el equipo del proyecto adoptado ``nombre``. No cambia su adopción ni su ficha."""
    with _estado.modificar(raiz) as datos:
        base = _estado.desde_datos(datos).carpeta
        if not base:
            raise _adopcion.SinCarpeta("Elige primero la carpeta de proyectos")
        # Contra el disco, como al adoptar, y antes que nada: un proyecto que no existe no
        # tiene equipo que guardar, sea cual sea el equipo que se pida.
        entrada = datos["proyectos"].get(str(_carpeta.resolver(base, nombre)))
        if not isinstance(entrada, dict):
            raise ProyectoSinAdoptar("Adopta el proyecto antes de darle un equipo")
        miembros = _validar(pedido)
        entrada["equipo"] = [{"agente": m.agente, "rol": m.rol} for m in miembros]
    return miembros
