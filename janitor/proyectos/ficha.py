"""La ficha de un proyecto: ``<proyecto>/.janitor/proyecto.yaml``.

Viaja con el repositorio, así que es texto ajeno: describe el proyecto y **sugiere**
roles, skills y obrero. No elige agentes, no autoriza obreros y no cambia topes; lo que
hace falta para que se aplique (la adopción) vive en otro módulo.

Forma del archivo (todas las claves son opcionales; las desconocidas se ignoran)::

    nombre: Mi proyecto
    descripcion: Qué es, en una o dos frases.
    instrucciones: Cómo se trabaja aquí.
    roles: [principal, investigador]
    skills: [janitor-repo-research]
    obrero: codex
"""

from __future__ import annotations

import contextlib
import inspect
import os
import secrets
import stat
from dataclasses import dataclass
from pathlib import Path

import hermes_yaml as yaml

from janitor.proyectos import archivos, texto as _texto

CARPETA = ".janitor"
ARCHIVO = "proyecto.yaml"
TOPE_BYTES = 64 * 1024

_TEXTOS = ("nombre", "descripcion", "instrucciones", "obrero")
_LISTAS = ("roles", "skills")


class FichaInvalida(ValueError):
    """La ficha existe pero no se puede usar; el mensaje dice por qué."""


@dataclass(frozen=True)
class Ficha:
    nombre: str = ""
    descripcion: str = ""
    instrucciones: str = ""
    roles: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    obrero: str = ""


def ruta_ficha(proyecto: Path) -> Path:
    return Path(proyecto) / CARPETA / ARCHIVO


def existe(proyecto: Path) -> bool:
    """Si hay una ficha que ``contenido`` aceptaría leer. Nunca lanza."""
    carpeta = Path(proyecto) / CARPETA
    return archivos.es_carpeta_propia(carpeta) and archivos.es_archivo_normal(carpeta / ARCHIVO)


def contenido(proyecto: Path) -> bytes | None:
    """Los bytes de la ficha, o ``None`` si el proyecto no tiene.

    No se siguen enlaces: una ficha que apunta fuera del proyecto podría hacer leer
    cualquier archivo del usuario y enseñarlo como «descripción».
    """
    carpeta = Path(proyecto) / CARPETA
    if archivos.es_enlace(carpeta):
        raise FichaInvalida("La ficha es un enlace a otro sitio; Janitor no lo sigue")
    try:
        crudo = archivos.leer_acotado(carpeta / ARCHIVO, TOPE_BYTES + 1)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except archivos.NoEsArchivoNormal as exc:
        raise FichaInvalida("La ficha no es un archivo normal; Janitor no la lee") from exc
    except OSError as exc:
        raise FichaInvalida(f"No se puede leer la ficha: {exc.strerror or exc}") from exc
    if len(crudo) > TOPE_BYTES:
        raise FichaInvalida(f"La ficha pasa de {TOPE_BYTES // 1024} KB; lo largo va en el AGENTS.md del proyecto")
    return crudo


def _limpio(texto: str) -> str:
    # La ficha acaba en el prompt y en pantalla: fuera secuencias de terminal y marcas de
    # dirección del texto, que harían ver una cosa y decir otra.
    return _texto.limpiar(texto, conservar="\n\t").strip()


def interpretar(crudo: bytes) -> Ficha:
    try:
        datos = yaml.safe_load(crudo.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise FichaInvalida("La ficha no está en UTF-8") from exc
    except yaml.YAMLError as exc:
        raise FichaInvalida("La ficha tiene un error de formato YAML") from exc
    except RecursionError as exc:  # miles de listas anidadas caben en el tope de tamaño
        raise FichaInvalida("La ficha tiene demasiados niveles anidados") from exc
    if datos is None:
        return Ficha()
    if not isinstance(datos, dict):
        raise FichaInvalida("La ficha debe ser una lista de claves y valores")
    campos: dict = {}
    for clave in _TEXTOS:
        valor = datos.get(clave)
        if valor is None:
            continue
        if not isinstance(valor, str):
            raise FichaInvalida(f"«{clave}» debe ser un texto")
        campos[clave] = _limpio(valor)
    for clave in _LISTAS:
        valor = datos.get(clave)
        if valor is None:
            continue
        if not isinstance(valor, list) or not all(isinstance(v, str) and _limpio(v) for v in valor):
            raise FichaInvalida(f"«{clave}» debe ser una lista de textos")
        campos[clave] = tuple(dict.fromkeys(_limpio(v) for v in valor))
    return Ficha(**campos)


def leer(proyecto: Path) -> Ficha | None:
    """La ficha del proyecto, ``None`` si no tiene, o ``FichaInvalida``."""
    crudo = contenido(proyecto)
    return None if crudo is None else interpretar(crudo)


def serializar(ficha: Ficha) -> bytes:
    """El archivo que representa ``ficha``; solo las claves con valor."""
    datos: dict = {}
    for clave in _TEXTOS:
        if getattr(ficha, clave):
            datos[clave] = getattr(ficha, clave)
    for clave in _LISTAS:
        if getattr(ficha, clave):
            datos[clave] = list(getattr(ficha, clave))
    crudo = yaml.safe_dump(datos, allow_unicode=True, sort_keys=False, default_flow_style=False).encode("utf-8") if datos else b""
    if len(crudo) > TOPE_BYTES:
        raise FichaInvalida(f"La ficha pasa de {TOPE_BYTES // 1024} KB; lo largo va en el AGENTS.md del proyecto")
    return crudo


def _escribir_todo(fd: int, crudo: bytes) -> None:
    vista = memoryview(crudo)
    while vista:
        vista = vista[os.write(fd, vista):]
    os.fsync(fd)


def _temporal() -> str:
    return f".{ARCHIVO}.{os.getpid()}.{secrets.token_hex(4)}.tmp"


def _escribir_con_descriptores(proyecto: Path, crudo: bytes) -> None:
    """Todo relativo a descriptores de carpeta abiertos sin seguir enlaces: si ``.janitor`` o
    la ficha pasan a ser un enlace mientras se escribe (un ``git checkout`` a la vez), no se
    sale del proyecto. El reemplazo final sustituye lo que haya con ese nombre, sin seguirlo."""
    carpeta_ro = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    raiz = os.open(proyecto, carpeta_ro)
    creada = False
    try:
        try:
            os.mkdir(CARPETA, dir_fd=raiz)
            creada = True
        except FileExistsError:
            pass
        try:
            dentro = os.open(CARPETA, carpeta_ro, dir_fd=raiz)
        except OSError as exc:
            raise FichaInvalida("En el proyecto hay un «.janitor» que no es una carpeta suya; Janitor no escribe ahí") from exc
        try:
            try:
                previo = os.stat(ARCHIVO, dir_fd=dentro, follow_symlinks=False)
            except FileNotFoundError:
                previo = None
            if previo is not None and not stat.S_ISREG(previo.st_mode):
                raise FichaInvalida("La ficha no es un archivo normal; Janitor no la sobrescribe")
            temporal = _temporal()
            # Nuevo: los permisos que el usuario tenga por defecto. Existente: los que ya tenía.
            fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666, dir_fd=dentro)
            try:
                try:
                    if previo is not None:
                        os.fchmod(fd, stat.S_IMODE(previo.st_mode))
                    _escribir_todo(fd, crudo)
                finally:
                    os.close(fd)
                os.replace(temporal, ARCHIVO, src_dir_fd=dentro, dst_dir_fd=dentro)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(temporal, dir_fd=dentro)
                raise
        finally:
            os.close(dentro)
    except BaseException:
        if creada:
            with contextlib.suppress(OSError):
                os.rmdir(CARPETA, dir_fd=raiz)  # solo si quedó vacía
        raise
    finally:
        os.close(raiz)


def _escribir_por_ruta(proyecto: Path, crudo: bytes) -> None:
    """Donde no hay descriptores de carpeta (Windows): comprobar, y reemplazar sin seguir enlaces."""
    carpeta = proyecto / CARPETA
    if os.path.lexists(carpeta) and not archivos.es_carpeta_propia(carpeta):
        raise FichaInvalida("En el proyecto hay un «.janitor» que no es una carpeta suya; Janitor no escribe ahí")
    ruta = carpeta / ARCHIVO
    if os.path.lexists(ruta) and not archivos.es_archivo_normal(ruta):
        raise FichaInvalida("La ficha no es un archivo normal; Janitor no la sobrescribe")
    creada = not carpeta.exists()
    carpeta.mkdir(exist_ok=True)
    temporal = carpeta / _temporal()
    try:
        fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o666)
        try:
            _escribir_todo(fd, crudo)
        finally:
            os.close(fd)
        os.replace(temporal, ruta)
    except BaseException:
        with contextlib.suppress(OSError):
            temporal.unlink()
        if creada:
            with contextlib.suppress(OSError):
                carpeta.rmdir()
        raise


def escribir(proyecto: Path, crudo: bytes) -> None:
    """Guarda la ficha dentro del proyecto. Quien llama ya enseñó al usuario lo que se va a escribir.

    No escribe a través de enlaces: ``.janitor`` tiene que ser una carpeta del proyecto
    (se crea si falta) y la ficha, un archivo normal o no existir.
    """
    # ``unwrap``: una función de ``os`` envuelta (con ``functools.wraps``) sigue admitiendo ``dir_fd``.
    funciones = {inspect.unwrap(f) for f in (os.open, os.mkdir, os.stat, os.unlink, os.rmdir, os.rename)}
    con_descriptores = os.name != "nt" and funciones <= os.supports_dir_fd
    try:
        (_escribir_con_descriptores if con_descriptores else _escribir_por_ruta)(Path(proyecto), crudo)
    except OSError as exc:
        raise FichaInvalida(f"No se pudo guardar la ficha: {exc.strerror or exc}") from exc
