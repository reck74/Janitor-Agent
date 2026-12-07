"""Encargo para un obrero, su texto de entrada y el resultado común de los adaptadores.

Funciones puras: aquí no se lanza ningún proceso. Los adaptadores (`claude.py`,
`codex.py`) construyen la línea de comando y analizan la salida con estas piezas.
"""

from __future__ import annotations

import json
import ntpath
import posixpath
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

# Construcción (segunda entrega, F7-04) escribe solo en una copia de trabajo (``copias``).
MODOS = ("consulta", "revision", "construccion")

LIMITE_ENCARGO_BYTES = 64 * 1024
_CAMPOS = ("objetivo", "contexto", "entregables", "restricciones")

# Marcador anti-recursión: un obrero que vea esta variable no debe llamar a Janitor
# ni a otro obrero.
VARIABLE_PROFUNDIDAD = "JANITOR_OBRERO_PROFUNDIDAD"

# Lo mínimo para que el programa arranque y encuentre su propia sesión en los tres
# sistemas. Las claves de API quedan fuera a propósito: el obrero usa la sesión que
# el usuario inició en el programa, nunca credenciales que Janitor le pase.
_ENTORNO_COMUN = frozenset({
    # POSIX
    "HOME", "LANG", "LANGUAGE", "LOGNAME", "PATH", "SHELL", "TERM", "TMPDIR", "TZ",
    "USER", "DBUS_SESSION_BUS_ADDRESS", "XDG_CACHE_HOME", "XDG_CONFIG_HOME",
    "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "XDG_STATE_HOME",
    # Windows
    "APPDATA", "COMSPEC", "HOMEDRIVE", "HOMEPATH", "LOCALAPPDATA", "PATHEXT",
    "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "SYSTEMDRIVE", "SYSTEMROOT",
    "TEMP", "TMP", "USERNAME", "USERPROFILE", "WINDIR",
    # Redes con proxy o certificados propios
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_DIR", "SSL_CERT_FILE",
    "NODE_EXTRA_CA_CERTS",
})

_ID_SESION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_NOMBRE_MODELO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/\[\]-]{0,127}")


@dataclass(frozen=True)
class Encargo:
    objetivo: str
    contexto: str
    entregables: tuple[str, ...]
    restricciones: tuple[str, ...]


@dataclass(frozen=True)
class Cambio:
    """El diff de una copia de trabajo que se da a revisar, ya identificado."""
    huella: str
    base: str
    parche: str


@dataclass(frozen=True)
class Resultado:
    estado: str  # "ok" | "error" | "bloqueado" | "salida_invalida"
    respuesta: str
    sesion: str | None
    modelos: tuple[str, ...]
    tokens_entrada: int | None
    tokens_salida: int | None
    coste_usd: float | None
    detalle: str
    # Herramientas que el programa le negó durante el trabajo (``nombres_de_herramientas``).
    # Con estado "ok" son un aviso: el trabajo terminó igual.
    negadas: tuple[str, ...] = ()


_NOMBRE_HERRAMIENTA = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,63}")
_TOPE_NEGADAS = 10


def nombres_de_herramientas(valor) -> tuple[str, ...]:
    """Nombres de herramienta válidos de ``valor``, sin repetir, ordenados y con tope.

    Salen de la salida del obrero y llegan al agente director: solo pasa lo que tiene forma
    de nombre de herramienta (filtro por forma: sigue siendo dato ajeno, no instrucciones).
    Un texto suelto no es una lista y no se trocea.
    """
    if not isinstance(valor, (list, tuple)):
        return ()
    nombres = {v for v in valor if isinstance(v, str) and _NOMBRE_HERRAMIENTA.fullmatch(v)}
    return tuple(sorted(nombres)[:_TOPE_NEGADAS])


def _lista_de_textos(valor, campo: str) -> tuple[str, ...]:
    if not isinstance(valor, (list, tuple)) or any(
        not isinstance(v, str) or not v.strip() for v in valor
    ):
        raise ValueError(f"«{campo}» debe ser una lista de textos con contenido")
    return tuple(valor)


def validar(datos: dict) -> Encargo:
    if not isinstance(datos, dict):
        raise ValueError("El encargo debe ser un objeto con objetivo, contexto, entregables y restricciones")
    if set(datos) != set(_CAMPOS):
        faltan = sorted(set(_CAMPOS) - set(datos))
        sobran = sorted(set(datos) - set(_CAMPOS))
        partes = []
        if faltan:
            partes.append("faltan: " + ", ".join(faltan))
        if sobran:
            partes.append("sobran: " + ", ".join(map(str, sobran)))
        raise ValueError("El encargo lleva exactamente objetivo, contexto, entregables y restricciones (" + "; ".join(partes) + ")")
    if not isinstance(datos["objetivo"], str) or not datos["objetivo"].strip():
        raise ValueError("«objetivo» debe ser un texto con contenido")
    if not isinstance(datos["contexto"], str):
        raise ValueError("«contexto» debe ser texto (puede ir vacío)")
    entregables = _lista_de_textos(datos["entregables"], "entregables")
    if not entregables:
        raise ValueError("«entregables» necesita al menos un elemento")
    restricciones = _lista_de_textos(datos["restricciones"], "restricciones")
    tamano = len(json.dumps(datos, ensure_ascii=False).encode("utf-8"))
    if tamano > LIMITE_ENCARGO_BYTES:
        raise ValueError(f"El encargo ocupa {tamano} bytes y el límite es 64 KiB")
    return Encargo(datos["objetivo"], datos["contexto"], entregables, restricciones)


def comprobar_modo(modo: str) -> str:
    if modo not in MODOS:
        raise ValueError(f"Modo desconocido «{modo}»: usa «consulta», «revision» o «construccion»")
    return modo


def comprobar_sesion(sesion: str) -> str:
    # El id viaja como argumento: uno que empiece por «-» se leería como opción.
    if not isinstance(sesion, str) or not _ID_SESION.fullmatch(sesion):
        raise ValueError("Identificador de sesión no válido")
    return sesion


def comprobar_modelo(modelo: str) -> str:
    if not isinstance(modelo, str) or not _NOMBRE_MODELO.fullmatch(modelo):
        raise ValueError("Nombre de modelo no válido")
    return modelo


def comprobar_carpeta(carpeta: str) -> str:
    # Relativa dependería del directorio del proceso que lanza, no del que eligió el usuario.
    if not isinstance(carpeta, str) or not carpeta or not _es_absoluta(carpeta):
        raise ValueError("La carpeta del proyecto debe ser una ruta absoluta")
    return carpeta


def _es_absoluta(ruta: str) -> bool:
    # Pura y sin depender del sistema en que corra: la ruta puede venir de cualquiera.
    return posixpath.isabs(ruta) or (ntpath.isabs(ruta) and bool(ntpath.splitdrive(ruta)[0]))


def entorno_comun(base: Mapping[str, str], extras: Iterable[str] = ()) -> dict[str, str]:
    permitidas = _ENTORNO_COMUN | {e.upper() for e in extras}
    # Windows no distingue mayúsculas en los nombres de variable.
    entorno = {
        clave: valor
        for clave, valor in base.items()
        if clave.upper() in permitidas or clave.upper().startswith("LC_")
    }
    entorno[VARIABLE_PROFUNDIDAD] = "1"
    return entorno


# Cómo pide el obrero una decisión humana: no tiene a quién preguntar mientras trabaja, así
# que termina con esta línea y Janitor la entrega aparte (``pregunta_de``).
MARCA_PREGUNTA = "PREGUNTA PARA EL USUARIO:"

_ALCANCE = {
    "consulta": (
        "Modo consulta: no tienes herramientas. No leas archivos ni ejecutes comandos; "
        "responde solo con lo que dice este encargo."
    ),
    "revision": (
        "Modo revisión: solo lectura. Puedes leer y buscar en los archivos del proyecto, "
        "pero no modifiques, crees ni borres nada, ni ejecutes comandos que cambien el "
        "equipo. Cita rutas y evidencia en cada hallazgo."
    ),
    "construccion": (
        "Modo construcción: tu carpeta actual es una copia de trabajo aparte del proyecto, y "
        "es ahí donde haces el trabajo. Tienes tus herramientas de siempre: ejecuta las "
        "pruebas, compila, instala las dependencias del proyecto y corrige lo que falle hasta "
        "que funcione, sin pedir permiso en cada paso. Fuera de esta carpeta escribe solo "
        "temporales y cachés de tus herramientas. No hagas push, no cambies ni borres ramas, "
        "no toques la configuración de Git ni el repositorio original: Janitor recoge el "
        "cambio de esta carpeta y el usuario decide si lo integra. Trabaja con autonomía y "
        "decide tú lo técnico. Pregunta solo si necesitas una decisión que únicamente puede "
        "tomar el usuario (qué comportamiento quiere, algo irreversible o fuera del "
        "encargo); en ese caso deja el trabajo en un punto estable y termina tu respuesta con "
        f"una línea que empiece exactamente por «{MARCA_PREGUNTA}» seguida de la pregunta y sus "
        "opciones: se te reanudará con la respuesta. Al terminar, resume qué cambiaste, qué "
        "pruebas ejecutaste y con qué resultado."
    ),
}



# La marca tal cual o en negrita (`**MARCA** …` o toda la línea `**MARCA …**`), que es como
# la escriben a menudo los modelos; sin sangría ni texto delante.
_LINEA_PREGUNTA = re.compile(
    r"(?P<n>\*\*|__)?" + re.escape(MARCA_PREGUNTA) + r"(?P<cierre>(?(n)(?P=n)|))?(?P<resto>.*)\Z",
    re.DOTALL,
)
_VALLA = re.compile(r" {0,3}(?P<valla>`{3,}|~{3,})")


def _lineas_fuera_de_bloques(texto: str) -> list[tuple[int, str]]:
    """(índice, línea) de las líneas que no están dentro de un bloque de código cercado.

    Solo «\n» abre línea: los separadores que `str.splitlines` también acepta (U+2028,
    \x1c…) no son saltos en Markdown y no deben poder colar una marca al inicio de línea.
    """
    lineas = [l[:-1] if l.endswith("\r") else l for l in texto.split("\n")]
    fuera, abierta = [], None
    for i, linea in enumerate(lineas):
        valla = _VALLA.match(linea)
        if abierta is None:
            if valla:
                abierta = valla["valla"]
            else:
                fuera.append((i, linea))
        elif (valla and valla["valla"][0] == abierta[0] and len(valla["valla"]) >= len(abierta)
              and not linea[valla.end():].strip()):
            abierta = None
    return fuera


def pregunta_de(respuesta) -> str | None:
    """La pregunta con que un obrero cerró su respuesta, o None.

    Cuenta la **última** línea que empieza por la marca (también en negrita) fuera de un
    bloque de código cercado, y todo lo que la sigue. Una marca a mitad de línea, sangrada,
    citada en un bloque de código o sin texto detrás no cuenta.
    """
    if not isinstance(respuesta, str):
        return None
    lineas = [l[:-1] if l.endswith("\r") else l for l in respuesta.split("\n")]
    for i, linea in reversed(_lineas_fuera_de_bloques(respuesta)):
        marca = _LINEA_PREGUNTA.match(linea)
        if marca:
            resto = marca["resto"]
            if marca["n"] and not marca["cierre"] and resto.rstrip().endswith(marca["n"]):
                resto = resto.rstrip()[: -len(marca["n"])]
            return "\n".join([resto, *lineas[i + 1:]]).strip() or None
    return None


def _viñetas(elementos: tuple[str, ...]) -> str:
    return "\n".join(f"- {e}" for e in elementos) if elementos else "- (ninguna)"


def _cambio(diff: Cambio | None) -> str:
    if diff is None:
        return ""
    # Una valla más larga que cualquier racha de acentos graves del parche: el diff no
    # puede cerrar el bloque y colar texto fuera de él.
    rachas = re.findall(r"`+", diff.parche)
    valla = "`" * max(3, 1 + max((len(r) for r in rachas), default=0))
    return (
        "\n## Cambio a revisar\n"
        f"Diff identificado {diff.huella} sobre el commit {diff.base}. Tu carpeta actual "
        "ya contiene este cambio aplicado; revisa este diff y no otro.\n\n"
        f"{valla}diff\n{diff.parche}\n{valla}\n"
    )


def a_prompt(encargo: Encargo, modo: str, diff: Cambio | None = None) -> str:
    comprobar_modo(modo)
    if diff is not None and modo != "revision":
        raise ValueError("Solo una revisión lleva un cambio que revisar")
    return (
        "Eres un obrero que recibe un encargo de Janitor.\n"
        f"{_ALCANCE[modo]}\n"
        "No llames a Janitor, a Claude, a Codex ni a ningún otro agente o subagente, "
        "y no delegues el trabajo. No leas credenciales ni archivos de configuración "
        "personales. Responde una sola vez, en español, con los entregables pedidos; si "
        "algo te lo impide, dilo y explica qué falta.\n\n"
        f"## Objetivo\n{encargo.objetivo}\n\n"
        f"## Contexto\n{encargo.contexto or '(sin contexto adicional)'}\n\n"
        f"## Entregables\n{_viñetas(encargo.entregables)}\n\n"
        f"## Restricciones\n{_viñetas(encargo.restricciones)}\n"
        f"{_cambio(diff)}"
    )
