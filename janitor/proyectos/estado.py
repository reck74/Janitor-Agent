"""Estado local de Proyectos: ``<raíz>/proyectos.yaml``.

Vive en la raíz de Janitor y no en el home de un agente: la carpeta de proyectos es
una sola para toda la instalación, la lea el agente que la lea. La raíz se resuelve
en cada llamada, porque un mismo proceso puede servir a varios agentes.

Forma del archivo::

    version: 1
    carpeta: /ruta/absoluta          # resuelta; ausente hasta que el usuario elige una
    carpeta_elegida: /ruta/con/enlace # solo si el usuario llegó por un enlace
    proyectos:                       # solo los adoptados; la clave es la ruta resuelta
      /ruta/absoluta/mi-proyecto: {...}

El contenido de cada entrada de ``proyectos`` lo define la adopción; este módulo lo
conserva sin interpretarlo, igual que las claves que no conoce.
"""

from __future__ import annotations

import copy
import os
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import hermes_yaml as yaml

ARCHIVO = "proyectos.yaml"
VERSION = 1


class EstadoIlegible(ValueError):
    """``proyectos.yaml`` existe pero no se entiende; no se pisa."""


class EstadoOcupado(ValueError):
    """Otro proceso tiene el estado bloqueado y no lo suelta."""


class CarpetaInvalida(ValueError):
    """La ruta no sirve como carpeta de proyectos."""


@dataclass(frozen=True)
class Estado:
    carpeta: str | None = None
    proyectos: dict[str, dict] = field(default_factory=dict)
    # La misma carpeta tal como la eligió el usuario, si no coincide con la resuelta. El
    # motor guarda la carpeta de una sesión sin resolver enlaces: hace falta para encontrarlas.
    carpeta_elegida: str | None = None


def raiz_janitor() -> Path:
    from hermes_constants import get_default_hermes_root

    return Path(get_default_hermes_root())


def ruta_estado(raiz: Path | None = None) -> Path:
    return Path(raiz if raiz is not None else raiz_janitor()) / ARCHIVO


def _cargar(ruta: Path) -> dict:
    try:
        texto = ruta.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as exc:
        raise EstadoIlegible(f"No se puede leer {ruta}: {exc}") from exc
    try:
        datos = yaml.safe_load(texto)
    except (yaml.YAMLError, RecursionError) as exc:
        raise EstadoIlegible(f"{ruta} tiene un error de formato; corrígelo o bórralo") from exc
    if datos is None:
        return {}
    if not isinstance(datos, dict) or not isinstance(datos.get("proyectos"), (dict, type(None))):
        raise EstadoIlegible(f"{ruta} no tiene la forma esperada; corrígelo o bórralo")
    return datos


def desde_datos(datos: dict) -> Estado:
    """El ``Estado`` que corresponde al contenido que entrega ``modificar``."""
    return _estado(datos)


def _estado(datos: dict) -> Estado:
    carpeta = datos.get("carpeta")
    elegida = datos.get("carpeta_elegida")
    proyectos = datos.get("proyectos")
    return Estado(
        carpeta=carpeta if isinstance(carpeta, str) and carpeta else None,
        carpeta_elegida=elegida if isinstance(elegida, str) and elegida and isinstance(carpeta, str) else None,
        proyectos={
            ruta: copy.deepcopy(entrada)
            for ruta, entrada in (proyectos or {}).items()
            if isinstance(ruta, str) and isinstance(entrada, dict)
        },
    )


def leer(raiz: Path | None = None) -> Estado:
    return _estado(_cargar(ruta_estado(raiz)))


def contenido(raiz: Path | None = None) -> dict:
    """El archivo entero, sin bloqueo, también lo que ``Estado`` no interpreta (las tareas)."""
    return _cargar(ruta_estado(raiz))


def _escribir(ruta: Path, datos: dict) -> None:
    from utils import atomic_write_text

    ruta.parent.mkdir(parents=True, exist_ok=True)
    # Las claves son rutas de proyecto: con el ancho de fábrica (80) el emisor del motor parte una
    # clave larga con espacios en dos líneas, y eso ya no es YAML que se pueda volver a leer.
    texto = yaml.safe_dump(datos, sort_keys=True, width=yaml.ROUNDTRIP_YAML_WIDTH)
    atomic_write_text(ruta, texto, tmp_prefix=f".{ruta.stem}_", preserve_mode=True, create_mode=0o600)


# Lo que Windows espera por su cuenta antes de rendirse; en POSIX se imita.
_ESPERA_BLOQUEO = 10.0
_OCUPADO = "Otra ventana de Janitor está cambiando los proyectos; inténtalo de nuevo"


@contextmanager
def _bloqueo(ruta: Path) -> Iterator[None]:
    """Exclusivo entre procesos durante todo el ciclo leer-cambiar-escribir."""
    cerrojo = ruta.with_name(ruta.name + ".lock")
    cerrojo.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(cerrojo, os.O_RDWR | os.O_CREAT, 0o600)
    windows = os.name == "nt"
    try:
        if windows:
            import msvcrt

            # Se bloquea el byte 0 sin escribirlo: `_locking`/`LockFile` admiten bloquear más
            # allá del final. Escribirlo antes era una carrera: si otro ya lo tenía bloqueado,
            # Windows niega la escritura (PermissionError) en vez de esperar (CI Windows, F7-12).
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)  # reintenta unos 10 s y lanza
            except OSError as exc:
                raise EstadoOcupado(_OCUPADO) from exc
        else:
            import fcntl

            limite = time.monotonic() + _ESPERA_BLOQUEO
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError as exc:
                    if time.monotonic() >= limite:
                        raise EstadoOcupado(_OCUPADO) from exc
                    time.sleep(0.05)
        try:
            yield
        finally:
            if windows:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


# El bloqueo es por descriptor: un ``modificar`` dentro de otro, en el mismo hilo, se
# esperaría a sí mismo para siempre. El interior recibe el contenido del exterior.
_en_curso = threading.local()


@contextmanager
def modificar(raiz: Path | None = None) -> Iterator[dict]:
    """Entrega el contenido del archivo para cambiarlo y lo guarda al salir sin error.

    El diccionario trae siempre ``proyectos`` (un dict). Un archivo ilegible lanza
    ``EstadoIlegible`` antes de entregar nada: nunca se sobrescribe. Anidado en el mismo
    hilo entrega el mismo diccionario y solo guarda el más exterior: lo que un interior
    cambió antes de fallar se descarta solo si el fallo sale también del exterior.
    """
    ruta = ruta_estado(raiz)
    # Resuelta: la misma raíz escrita de dos formas tiene que ser la misma entrada.
    clave = os.path.normcase(os.path.realpath(ruta))
    abiertos = _en_curso.__dict__.setdefault("abiertos", {})
    if clave in abiertos:
        yield abiertos[clave]
        return
    with _bloqueo(ruta):
        datos = _cargar(ruta)
        if datos.get("proyectos") is None:
            datos["proyectos"] = {}
        abiertos[clave] = datos
        try:
            yield datos
        finally:
            del abiertos[clave]
        # Un archivo escrito por un Janitor más nuevo conserva su número.
        anterior = datos.get("version")
        datos["version"] = max(VERSION, anterior) if type(anterior) is int else VERSION
        _escribir(ruta, datos)


def _dentro(ruta: str, base: str) -> bool:
    try:
        return os.path.commonpath([ruta, base]) == base
    except ValueError:  # unidades distintas en Windows
        return False


def comprobar_carpeta(carpeta: str, raiz: Path | None = None) -> str:
    """La ruta resuelta, o ``CarpetaInvalida`` con el motivo en español."""
    if not isinstance(carpeta, str) or not carpeta.strip() or "\x00" in carpeta or not os.path.isabs(carpeta):
        raise CarpetaInvalida("La carpeta de proyectos debe ser una ruta absoluta")
    resuelta = os.path.realpath(carpeta)
    if not os.path.isdir(resuelta):
        raise CarpetaInvalida(f"{carpeta} no existe o no es una carpeta")
    if not os.access(resuelta, os.R_OK | os.X_OK):
        raise CarpetaInvalida(f"No hay permiso para leer {carpeta}")
    if os.path.dirname(resuelta) == resuelta:
        raise CarpetaInvalida("La carpeta de proyectos no puede ser la raíz del disco")
    base = os.path.realpath(str(raiz if raiz is not None else raiz_janitor()))
    if _dentro(resuelta, base):
        raise CarpetaInvalida("La carpeta de proyectos no puede estar dentro de la carpeta de Janitor")
    return resuelta


def fijar_carpeta(carpeta: str, raiz: Path | None = None) -> str:
    """Guarda la carpeta de proyectos. Los proyectos adoptados no se tocan."""
    resuelta = comprobar_carpeta(carpeta, raiz)
    elegida = os.path.abspath(carpeta)
    with modificar(raiz) as datos:
        datos["carpeta"] = resuelta
        if elegida != resuelta:
            datos["carpeta_elegida"] = elegida
        else:
            datos.pop("carpeta_elegida", None)
    return resuelta
