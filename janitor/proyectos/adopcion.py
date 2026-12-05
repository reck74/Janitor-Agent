"""Adoptar un proyecto: el usuario revisa su ficha y acepta que Janitor la use.

La ficha viaja con el repositorio, así que es texto ajeno hasta que el usuario la
acepta, y vuelve a serlo cuando cambia. Al adoptar se guarda la huella de lo que el
usuario vio; si un ``git pull`` cambia la ficha, el proyecto queda «por revisar» y la
ficha deja de aplicarse hasta que la acepte de nuevo.

Adoptar no escribe nada dentro del proyecto y retirar no borra nada del disco: lo
único que cambia es el estado local de Janitor.

Lo que la adopción no controla: el motor carga los archivos de instrucciones de la
carpeta (``AGENTS.md`` y similares) en cualquier chat que se abra en ella, adoptada o
no. Por eso el examen los enumera: el usuario los ve antes de aceptar.
"""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass
from pathlib import Path

from janitor.proyectos import carpeta as _carpeta
from janitor.proyectos import estado as _estado
from janitor.proyectos import ficha as _ficha
from janitor.proyectos import instrucciones as _instrucciones

SIN_ADOPTAR = "sin_adoptar"
ADOPTADO = "adoptado"
POR_REVISAR = "por_revisar"


class SinCarpeta(ValueError):
    """Todavía no se ha elegido la carpeta de proyectos."""


class NoSePuedeAdoptar(ValueError):
    """La ficha del proyecto no se puede usar tal como está."""


class FichaCambiada(ValueError):
    """Lo que hay en el disco ya no es lo que el usuario vio; tiene que revisarlo otra vez."""


@dataclass(frozen=True)
class Examen:
    nombre: str
    ruta: str
    situacion: str
    ficha: _ficha.Ficha | None
    error_ficha: str  # vacío si la ficha se puede usar o no hay ficha
    huella: str  # de lo que hay ahora en el disco; es lo que se pasa a ``adoptar``
    instrucciones: tuple[_instrucciones.Instruccion, ...]


@dataclass(frozen=True)
class Vigente:
    """Un proyecto adoptado cuya ficha sigue siendo la que el usuario aceptó."""

    nombre: str
    ruta: str
    ficha: _ficha.Ficha | None
    entrada: dict


def huella(ruta: str, crudo: bytes | None) -> str:
    """De la ficha **en esa ruta**: lo aceptado para un proyecto no vale para otra carpeta,
    tampoco cuando ninguno de los dos tiene ficha.

    Un fin de línea ``\\r\\n`` cuenta como ``\\n``: YAML los lee igual, así que el usuario vio lo
    mismo. Sin esto, en Windows (Git con ``autocrlf``, editores) una ficha aceptada con ``\\r\\n``
    quedaba «por revisar» al guardarla desde la app con idéntico contenido, que se escribe con ``\\n``."""
    marca = b"sin-ficha" if crudo is None else b"ficha\0" + crudo.replace(b"\r\n", b"\n")
    return hashlib.sha256(os.fsencode(ruta) + b"\0" + marca).hexdigest()


def _carpeta_de(estado: _estado.Estado) -> str:
    if not estado.carpeta:
        raise SinCarpeta("Elige primero la carpeta de proyectos")
    return estado.carpeta


def _leer_ficha(ruta: Path) -> tuple[_ficha.Ficha | None, str, str]:
    """``(ficha, error, huella)`` de una sola lectura. Una ficha inservible no tiene huella que aceptar."""
    try:
        crudo = _ficha.contenido(ruta)
        return (None if crudo is None else _ficha.interpretar(crudo)), "", huella(str(ruta), crudo)
    except _ficha.FichaInvalida as exc:
        return None, str(exc), ""


def _situacion(entrada: dict | None, huella_actual: str) -> str:
    if entrada is None:
        return SIN_ADOPTAR
    return ADOPTADO if huella_actual and entrada.get("huella") == huella_actual else POR_REVISAR


def examinar(nombre: str, raiz: Path | None = None) -> Examen:
    """Lo que el usuario tiene que ver antes de adoptar el proyecto ``nombre``."""
    estado = _estado.leer(raiz)
    ruta = _carpeta.resolver(_carpeta_de(estado), nombre)
    ficha, error, huella_actual = _leer_ficha(ruta)
    return Examen(
        nombre=nombre,
        ruta=str(ruta),
        situacion=_situacion(estado.proyectos.get(str(ruta)), huella_actual),
        ficha=ficha,
        error_ficha=error,
        huella=huella_actual,
        instrucciones=_instrucciones.enumerar(str(ruta)),
    )


def situaciones(raiz: Path | None = None, *, estado: _estado.Estado | None = None,
                listado: _carpeta.Listado | None = None) -> dict[str, str]:
    """La situación de cada proyecto de la carpeta, por nombre, leyendo el estado una vez.

    Quien ya leyó el estado y la carpeta los pasa: así su respuesta sale de una sola foto.
    """
    estado = estado if estado is not None else _estado.leer(raiz)
    listado = listado if listado is not None else _carpeta.listar(_carpeta_de(estado))
    resultado = {}
    for proyecto in listado.proyectos:
        entrada = estado.proyectos.get(proyecto.ruta)
        # Sin adoptar no hace falta leer la ficha.
        resultado[proyecto.nombre] = (
            SIN_ADOPTAR if entrada is None else _situacion(entrada, _leer_ficha(Path(proyecto.ruta))[2])
        )
    return resultado


def adoptar(nombre: str, huella_vista: str, raiz: Path | None = None) -> None:
    """Acepta el proyecto tal como el usuario lo vio en ``examinar`` (``huella_vista``).

    Sirve también para volver a aceptar un proyecto «por revisar»: conserva lo demás
    que el estado guarde de él.
    """
    with _estado.modificar(raiz) as datos:
        ruta = _carpeta.resolver(_carpeta_de(_estado.desde_datos(datos)), nombre)
        _, error, huella_actual = _leer_ficha(ruta)
        if error:
            raise NoSePuedeAdoptar(error)
        if huella_vista != huella_actual:
            raise FichaCambiada("El proyecto cambió mientras lo revisabas; vuelve a mirarlo")
        entrada = datos["proyectos"].get(str(ruta))
        entrada = dict(entrada) if isinstance(entrada, dict) else {}
        entrada["huella"] = huella_actual
        entrada["adoptado_el"] = time.time()
        datos["proyectos"][str(ruta)] = entrada


def retirar(nombre: str, raiz: Path | None = None) -> bool:
    """Deshace la adopción. ``False`` si no estaba adoptado. No toca el disco del proyecto.

    Funciona aunque la carpeta del proyecto ya no exista: si no, un proyecto borrado
    quedaría adoptado para siempre.
    """
    if not _carpeta.nombre_valido(nombre):
        raise _carpeta.ProyectoDesconocido("Ese nombre de proyecto no es válido")
    with _estado.modificar(raiz) as datos:
        ruta = os.path.join(_carpeta_de(_estado.desde_datos(datos)), nombre)
        entrada = datos["proyectos"].pop(ruta, None)
    _tirar_skills(ruta, entrada, raiz)
    return entrada is not None


def _tirar_skills(ruta: str, entrada, raiz: Path | None) -> None:
    """Sin adopción no hay skills aprobadas: su copia va a la papelera de Janitor (F8-16)."""
    from janitor.proyectos import skills

    skills.tirar_copia(ruta, entrada, raiz)


def _fuera(ruta: str, estado: _estado.Estado) -> bool:
    """Adoptado, pero ya no es un proyecto de la carpeta actual: otra carpeta, o borrado."""
    if not estado.carpeta or os.path.dirname(ruta) != estado.carpeta:
        return True
    return not os.path.isdir(ruta)


def huerfanas(raiz: Path | None = None, *, estado: _estado.Estado | None = None) -> tuple[str, ...]:
    """Rutas adoptadas que ya no salen en la lista: de una carpeta de proyectos anterior o borradas.

    No se aplican a ninguna sesión, pero siguen guardadas: si el usuario vuelve a esa
    carpeta, sus proyectos siguen adoptados.
    """
    estado = estado if estado is not None else _estado.leer(raiz)
    return tuple(sorted(ruta for ruta in estado.proyectos if _fuera(ruta, estado)))


def olvidar(ruta: str, raiz: Path | None = None) -> bool:
    """Quita del estado una adopción huérfana. Las de la carpeta actual se quitan con ``retirar``."""
    with _estado.modificar(raiz) as datos:
        if ruta not in datos["proyectos"] or not _fuera(ruta, _estado.desde_datos(datos)):
            return False
        entrada = datos["proyectos"].pop(ruta)
    _tirar_skills(ruta, entrada, raiz)
    return True


def vigente_en(cwd: str, raiz: Path | None = None) -> Vigente | None:
    """El proyecto adoptado al que pertenece la carpeta ``cwd``, si su ficha sigue vigente.

    ``None`` si ``cwd`` no cae en un proyecto, si no está adoptado o si su ficha cambió
    desde que se aceptó. Nunca lanza: decide si la ficha entra en el prompt de una sesión.
    """
    try:
        estado = _estado.leer(raiz)
        if not estado.carpeta or not isinstance(cwd, str) or not cwd:
            return None
        # Resuelta, como hace el motor al buscar las instrucciones de la carpeta: «foo/../bar»
        # o un enlace dentro de foo que lleva a bar son bar.
        real = os.path.realpath(cwd)
        if os.path.commonpath([real, estado.carpeta]) != estado.carpeta or real == estado.carpeta:
            return None
        nombre = Path(real).relative_to(estado.carpeta).parts[0]
        ruta = _carpeta.resolver(estado.carpeta, nombre)
    except (OSError, ValueError):  # ValueError: estado ilegible, proyecto desconocido, byte nulo, otra unidad
        return None
    entrada = estado.proyectos.get(str(ruta))
    ficha, _, huella_actual = _leer_ficha(ruta)
    if _situacion(entrada, huella_actual) != ADOPTADO:
        return None
    return Vigente(nombre=nombre, ruta=str(ruta), ficha=ficha, entrada=entrada)
