"""Formato en disco de una tarea asignada a un agente (F8-20).

Lo comparten la biblioteca (:mod:`janitor.proyectos.ejecucion`) y el ejecutor desligado
(:mod:`janitor.proyectos.ejecutor`). Cada asignación (un intento) vive en
``<raíz>/proyectos-trabajos/<id>/``; los nombres de estado son los de los obreros.

El agente corre con ``--format stream-json``: una línea JSON por evento en ``salida.jsonl``.
La primera (``system``/``init``) trae el id de la sesión y la última (``result``) el texto
final, el código y los tokens. El gasto bueno es el del ``state.db`` del agente: la sesión del
trabajo más las que cuelgan de ella (subagentes, continuaciones), con la caché, y también lo
gastado por un trabajo cortado a medias. El total del sobre ``result`` es la reserva.
"""

from __future__ import annotations

import errno
import json
import os
import re
import sqlite3
import stat
from dataclasses import dataclass
from pathlib import Path

from janitor.obreros.registro import ACTIVOS, ESTADOS, FINALES, ahora  # los comparten
from janitor.obreros.registro import ESPERAS_LEER, reintentar_si_ocupado

TRABAJO = "trabajo.json"
ENCARGO = "encargo.txt"
ESTADO = "estado.json"
SALIDA = "salida.jsonl"
ERRORES = "errores.log"
RESULTADO = "resultado.json"
EJECUTOR = "ejecutor.json"
REGISTRO_EJECUTOR = "ejecutor.log"
MARCA_CANCELAR = "cancelar.marca"
ARRANQUE = "arranque.json"  # por qué no se arrancó al agente (:mod:`janitor.proyectos.arranque`)

TOPE_RESPUESTA = 8000
_CABEZA = 64 * 1024
_COLA = 512 * 1024
TOPE_JSON = 1024 * 1024  # un json del registro (trabajo, estado, resultado, ejecutor) nunca llega a esto
_ID_SESION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


class _Reemplazado(OSError):
    """Entre mirarlo y abrirlo, otro archivo normal ocupó la ruta: lo que hace ``escribir_json``."""


# Un escritor del registro reemplaza el archivo entero (``os.replace``); un lector que cae justo en
# medio lo vuelve a mirar en vez de fallar. Lo que no es un archivo normal falla a la primera.
_VUELTAS_SI_REEMPLAZADO = 3


def abrir(ruta: Path):
    """Abre para leer un archivo del registro: solo un archivo normal, sin seguir enlaces y sin
    quedarse esperando.

    ``FileNotFoundError`` si falta; ``OSError`` si no es un archivo normal (un enlace, una FIFO,
    un dispositivo como ``/dev/zero``), no se puede leer o lo cambiaron entre mirarlo y abrirlo.
    Lo que hay en el registro lo puede tocar cualquiera que escriba en ``~/.janitor``: quien
    cuenta los topes lo lee bajo el cerrojo común y no puede colgarse. Una sola defensa, en tres
    pasos que se prueban por separado: ``lstat`` decide el tipo sin abrir ni seguir enlaces;
    ``O_NONBLOCK`` impide que abrir se cuelgue si entre medias pusieron una FIFO; y el archivo
    abierto ha de ser un archivo normal y el mismo que se miró (dispositivo e inodo), o no se lee.
    En Windows, el ``PermissionError`` de un archivo que se está reemplazando se repite un momento
    (:data:`janitor.obreros.registro.ESPERAS_LEER`).
    """
    return reintentar_si_ocupado(lambda: _abrir_una_vez(ruta), ESPERAS_LEER)


def _abrir_una_vez(ruta: Path):
    visto = os.lstat(ruta)
    if not stat.S_ISREG(visto.st_mode):
        raise OSError(errno.EINVAL, "no es un archivo normal", str(ruta))
    fd = os.open(ruta, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    abierto = os.fstat(fd)
    # El tipo se mira también en lo abierto: una FIFO creada tras borrar el archivo puede heredar
    # su número de inodo, y entonces dispositivo e inodo coinciden.
    if not stat.S_ISREG(abierto.st_mode):
        os.close(fd)
        raise OSError(errno.EINVAL, "cambió entre mirarlo y abrirlo", str(ruta))
    if (abierto.st_dev, abierto.st_ino) != (visto.st_dev, visto.st_ino):
        os.close(fd)
        raise _Reemplazado(errno.EINVAL, "cambió entre mirarlo y abrirlo", str(ruta))
    return os.fdopen(fd, "rb")


def leer_json_estricto(ruta: Path) -> dict | None:
    """El objeto JSON de un archivo del registro; None si no es JSON de un objeto.

    ``FileNotFoundError`` si falta y ``OSError`` si no es un archivo normal, no se puede leer o
    pasa de ``TOPE_JSON`` (ver :func:`abrir`). Si un escritor lo reemplaza justo mientras se
    abre, se vuelve a mirar (unas pocas veces): se lee el estado anterior o el nuevo, entero."""
    for vuelta in range(_VUELTAS_SI_REEMPLAZADO):
        try:
            with abrir(ruta) as archivo:
                crudo = archivo.read(TOPE_JSON + 1)
            break
        except _Reemplazado:
            if vuelta == _VUELTAS_SI_REEMPLAZADO - 1:
                raise
    if len(crudo) > TOPE_JSON:
        raise OSError(errno.EFBIG, "pasa del tope de lectura", str(ruta))
    try:
        datos = json.loads(crudo.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    return datos if isinstance(datos, dict) else None


def leer_json(ruta: Path) -> dict | None:
    """Como :func:`leer_json_estricto`, pero lo que falte o no se pueda leer es None."""
    try:
        return leer_json_estricto(ruta)
    except OSError:
        return None


@dataclass(frozen=True)
class Salida:
    sesion: str | None  # la última (la que se abre desde la tarjeta)
    raiz: str | None  # la primera (``init``): de ella cuelgan subagentes y continuaciones
    texto: str
    tokens: int | None  # el total del sobre ``result`` (con la caché)
    error: str
    terminada: bool  # el motor cerró con su sobre ``result`` y sin error


def _lineas(crudo: bytes) -> list[dict]:
    eventos = []
    for linea in crudo.split(b"\n"):
        try:
            evento = json.loads(linea)
        except ValueError:
            continue  # una línea cortada por el tope de lectura o ajena al protocolo
        if isinstance(evento, dict):
            eventos.append(evento)
    return eventos


def _entero(valor) -> int | None:
    return valor if type(valor) is int and valor >= 0 else None


def _total(tokens: dict) -> int | None:
    """El gasto del sobre: su total o, si falta, la suma de sus partes (con la caché)."""
    partes = [_entero(tokens.get(k)) for k in ("input", "output", "cache_read", "cache_write")]
    conocidas = [p for p in partes if p is not None]
    suma = sum(conocidas) if conocidas else None
    total = _entero(tokens.get("total"))
    if total is None:
        return suma
    return max(total, suma or 0)


def sesion_valida(valor) -> str | None:
    return valor if isinstance(valor, str) and _ID_SESION.fullmatch(valor) else None


def leer_salida(carpeta: Path) -> Salida:
    """Lo que dejó el agente en ``salida.jsonl``, leído por partes acotadas."""
    ruta = Path(carpeta) / SALIDA
    try:
        with abrir(ruta) as archivo:
            cabeza = archivo.read(_CABEZA)
            archivo.seek(0, 2)
            largo = archivo.tell()
            archivo.seek(max(0, largo - _COLA))
            cola = archivo.read(_COLA)
    except OSError:
        return Salida(None, None, "", None, "", False)
    sesion = next(
        (sesion_valida(e.get("session_id")) for e in _lineas(cabeza)
         if e.get("type") == "system" and e.get("subtype") == "init"),
        None,
    )
    final = next((e for e in reversed(_lineas(cola)) if e.get("type") == "result"), None)
    if final is None:
        return Salida(sesion, sesion, "", None, "", False)
    tokens = final.get("tokens") if isinstance(final.get("tokens"), dict) else {}
    texto = final.get("text") if isinstance(final.get("text"), str) else ""
    error = final.get("error") if isinstance(final.get("error"), str) else ""
    return Salida(
        sesion=sesion_valida(final.get("session_id")) or sesion,
        raiz=sesion or sesion_valida(final.get("session_id")),
        texto=texto[:TOPE_RESPUESTA],
        tokens=_total(tokens),
        error=error[:500],
        terminada=not error and final.get("exit_code") == 0,
    )


# Una sesión y todas las que cuelgan de ella (subagentes de ``delegate_task`` y las
# continuaciones tras comprimir el contexto), sumando todo lo que el motor apunta como gasto.
# El razonamiento va dentro de la salida (``agent/usage_pricing.normalize_usage``).
_ARBOL_DE_SESIONES = """
WITH RECURSIVE arbol(id, nivel) AS (
    SELECT id, 0 FROM sessions WHERE id = ?
    UNION
    SELECT s.id, a.nivel + 1 FROM sessions AS s JOIN arbol AS a ON s.parent_session_id = a.id
    WHERE a.nivel < 64
)
SELECT COUNT(*),
       COALESCE(SUM(MAX(COALESCE(input_tokens, 0), 0) + MAX(COALESCE(output_tokens, 0), 0)
                    + MAX(COALESCE(cache_read_tokens, 0), 0) + MAX(COALESCE(cache_write_tokens, 0), 0)), 0)
FROM sessions WHERE id IN (SELECT id FROM arbol)
"""

QUE_CUENTA = (
    "El tope cuenta todo lo que el motor apunta en la sesión del trabajo y en las que cuelgan de ella "
    "(subagentes y continuaciones): entrada, salida (con el razonamiento), caché leída y caché escrita. "
    "No cuenta las llamadas auxiliares que el motor hace fuera de un turno ni lo que gasten los programas "
    "que el agente lance por su terminal."
)


@dataclass(frozen=True)
class Gasto:
    tokens: int
    sesiones: int  # cuántas sesiones sumó (1 + subagentes y continuaciones)


def tokens_de_trabajo(home_agente, sesion: str | None) -> Gasto | None:
    """El gasto de la sesión del trabajo y de todas las que cuelgan de ella, leído del
    ``state.db`` del agente en solo lectura; None si no se puede leer.

    La base se abre por su ruta: no depende del agente que atiende la llamada ni compite con
    el proceso que escribe en ella.
    """
    sesion = sesion_valida(sesion)
    if sesion is None or not isinstance(home_agente, str) or not home_agente:
        return None
    base = Path(home_agente) / "state.db"
    if not base.is_file():
        return None
    try:
        conexion = sqlite3.connect(f"{base.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0)
        try:
            cuantas, tokens = conexion.execute(_ARBOL_DE_SESIONES, (sesion,)).fetchone()
        finally:
            conexion.close()
    except sqlite3.Error:  # una base dañada, ocupada o de otra versión: se usa el sobre del motor
        return None
    if not cuantas or type(tokens) is not int:
        return None
    return Gasto(tokens, cuantas)


def motivo_de_fallo(codigo: int | None, salida: Salida) -> str:
    from janitor.obreros.encargo import una_linea

    if salida.error:
        return "El agente terminó con un error. Texto del motor, sin traducir: «" + una_linea(salida.error, 300) + "»"
    if codigo is not None and codigo != 0:
        return f"El agente terminó con el código {codigo}; mira su registro"
    return "El agente terminó sin dejar su resultado; mira su registro"


def resultado(datos: dict, salida: Salida, codigo: int | None, final: str, detalle: str,
              guardado: dict | None = None) -> dict:
    """El ``resultado.json`` de un trabajo que acaba: respuesta, sesión, gasto y rama."""
    gasto = tokens_de_trabajo(datos.get("home_agente"), salida.raiz)
    return {
        "final": final,
        "detalle": detalle,
        "codigo": codigo,
        "respuesta": salida.texto,
        "sesion": salida.sesion,
        "tokens": gasto.tokens if gasto is not None else salida.tokens,
        "sesiones": gasto.sesiones if gasto is not None else None,
        "tokens_de": "sesiones" if gasto is not None else ("motor" if salida.tokens is not None else None),
        "rama": guardado,
        "terminado": ahora(),
    }
