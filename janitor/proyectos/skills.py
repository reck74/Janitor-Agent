"""Skills de un proyecto adoptado, servidas desde una copia que el usuario aprueba (F8-16).

El motor sabe cargar skills de un repositorio (``<raíz>/.hermes/skills`` y
``<raíz>/.agents/skills``), pero confía por ruta: tras un ``git pull`` la sesión
siguiente ve el contenido nuevo sin que nadie lo haya revisado. Janitor no usa esa
vía (la semilla la apaga con ``skills.project_discovery: false``). En su lugar:

1. **Examinar** enumera las skills de las dos carpetas **del propio proyecto** (no de la
   raíz Git: un proyecto sin ``.git`` no hereda las de la carpeta que lo contiene),
   lista sus archivos y calcula una huella de todo lo que vio. Se lee sin ejecutar
   nada del repositorio, abriendo cada carpeta y archivo sin seguir enlaces.
2. **Aprobar** copia lo aprobable a ``<raíz>/proyectos-skills/<id>/<versión>/``, comprueba
   que la copia es byte a byte lo que el usuario vio, la pasa por el escáner de
   seguridad de upstream y solo entonces la anota en ``proyectos.yaml``.
3. El plugin registra cada skill copiada como ``janitor:<id>--<nombre>``; la sección de
   prompt la anuncia solo en sesiones cuya carpeta es ese proyecto, y una guardia de la
   herramienta ``skill_view`` impide que el agente la cargue desde el chat en otra carpeta.
   La guardia decide por la copia que serviría el motor, no por la forma del nombre, y
   también impide precargarlas en tareas del tablero y trabajos programados; no entran en el
   índice del prompt ni generan orden de barra. Solo se registra en los agentes del equipo.
   Un agente del equipo sí puede cargar la copia aprobada (nunca el repositorio) fuera del
   proyecto por dos vías del motor que no pasan por la guardia: las skills precargadas de una
   sesión y la skill automática de un canal (``janitor/plugin/proyectos_skills.py`` lo detalla).

Si el repositorio cambia, las skills quedan «por revisar» pero se sigue sirviendo la
copia aprobada, que no cambia hasta una nueva aprobación. Retirar la aprobación (o la
adopción) quita las skills de las sesiones nuevas y manda la copia a la papelera de
Janitor (``<raíz>/proyectos-skills/.papelera/``), de donde se puede recuperar a mano.

Reglas de lo que se aprueba:

- Una skill es una carpeta con ``SKILL.md`` en cualquiera de las dos carpetas, a
  cualquier profundidad (las carpetas sin ``SKILL.md`` son categorías). Su subárbol
  entero son sus archivos. Las carpetas ocultas y las que el motor ignora
  (``node_modules``, ``.git``…) no se recorren como categorías.
- Si el mismo nombre está en las dos carpetas gana ``.hermes/skills``, como en el
  motor; la otra se enseña como oculta y no se aprueba. Dos skills con el mismo
  nombre dentro de la misma carpeta se rechazan las dos.
- Un elemento rechazado **dentro de una skill** (un enlace, algo que no es un archivo
  normal, un archivo demasiado grande, otra ``SKILL.md`` anidada, demasiados
  archivos o niveles) rechaza **esa skill entera**: servir una skill a medias o con un
  archivo que apunta fuera es peor que no servirla. Pasar un tope **total** (bytes o
  número de archivos de todas las skills) bloquea la aprobación completa.
- El nombre servido es ``<id>--<carpeta>``, con ``<id>`` derivado del nombre del
  proyecto y de su ruta: no choca entre proyectos ni con el catálogo, que no usa el
  espacio ``janitor:``.

Lo que esto no congela: un script de una skill puede llamar a otros archivos del
repositorio, que siguen vivos. La app lo avisa antes de aprobar.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import re
import secrets
import shutil
import stat
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Iterator

import hermes_yaml as yaml

from janitor.proyectos import adopcion as _adopcion
from janitor.proyectos import archivos as _archivos
from janitor.proyectos import carpeta as _carpeta
from janitor.proyectos import equipo as _equipo
from janitor.proyectos import estado as _estado
from janitor.proyectos import texto

CLAVE = "skills"
CARPETAS = (".hermes/skills", ".agents/skills")  # en este orden: la primera gana, como en el motor
DIR_COPIAS = "proyectos-skills"
PAPELERA = ".papelera"
ESPACIO = "janitor"  # el nombre del plugin: el motor resuelve ``janitor:<nombre>``

# Topes: una skill es texto e instrucciones, no un repositorio entero.
TOPE_ARCHIVO = 256 * 1024
TOPE_TOTAL = 4 * 1024 * 1024
TOPE_ARCHIVOS_SKILL = 100
TOPE_ARCHIVOS_TOTAL = 400
TOPE_SKILLS = 40
TOPE_PROFUNDIDAD = 6
TOPE_NOMBRE = 36
_TOPE_ID = 16
_TOPE_DESCRIPCION = 200

SIN_SKILLS = "sin_skills"
SIN_APROBAR = "sin_aprobar"
APROBADAS = "aprobadas"
POR_REVISAR = "por_revisar"

_NOMBRE_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_COPIA_RE = re.compile(r"^[0-9a-f]{16}-[0-9a-f]{8}$")
_HUELLA_RE = re.compile(r"^[0-9a-f]{64}$")
# Lo que el motor tampoco recorre al buscar skills (``agent/skill_utils.py``, EXCLUDED_SKILL_DIRS).
_NO_RECORRER = frozenset((
    "node_modules", "venv", "site-packages", "__pycache__",
))


class SkillsCambiadas(ValueError):
    """Las skills del repositorio ya no son las que el usuario vio."""


class NoSePuedenAprobar(ValueError):
    """No hay nada que aprobar, o algo impide aprobarlo; el mensaje dice qué."""


class ViaNativaAbierta(ValueError):
    """Un agente del equipo cargaría las skills vivas del repositorio por su cuenta."""


class SinAdoptar(ValueError):
    """Solo un proyecto adoptado y sin cambios en la ficha por revisar tiene skills."""


@dataclass(frozen=True)
class Archivo:
    ruta: str  # relativa a la carpeta de la skill, con «/»
    tamano: int
    ejecutable: bool
    sha256: str


@dataclass(frozen=True)
class Skill:
    nombre: str  # el de su carpeta
    origen: str  # una de CARPETAS
    ruta: str  # relativa al proyecto, con «/»
    descripcion: str
    archivos: tuple[Archivo, ...]
    rechazos: tuple[str, ...]  # motivos; con alguno, la skill no se aprueba
    oculta_por: str = ""  # la ruta de la skill que gana con el mismo nombre

    @property
    def aprobable(self) -> bool:
        return not self.rechazos and not self.oculta_por


@dataclass(frozen=True)
class Rechazo:
    ruta: str  # relativa al proyecto
    motivo: str


@dataclass(frozen=True)
class Servida:
    nombre: str  # el de su carpeta
    servido: str  # sin el espacio: ``<id>--<nombre>``
    descripcion: str
    skill_md: str  # ruta absoluta de la copia


@dataclass(frozen=True)
class Examen:
    proyecto: str
    ruta: str
    id: str
    situacion: str  # SIN_SKILLS, SIN_APROBAR, APROBADAS, POR_REVISAR
    huella: str  # de lo que hay ahora en el repositorio; es lo que se pasa a ``aprobar``
    skills: tuple[Skill, ...]
    rechazos: tuple[Rechazo, ...]  # lo que no es de ninguna skill: enlaces en las carpetas
    bloqueo: str  # si no está vacío, no se puede aprobar nada
    aprobadas: tuple[Servida, ...]  # lo que se sirve ahora (la copia)
    aprobadas_el: float | None
    copia_perdida: bool  # hay aprobación, pero su copia ya no está: no se sirve nada
    copia_alterada: bool  # la comprobación de la copia falló (ver ``_copia``): no se anuncia ni se registra
    via_nativa: tuple[str, ...]  # motivos por los que no se puede aprobar ni servir


# ── Identificadores ─────────────────────────────────────────────────────────


def identificador(ruta: str) -> str:
    """``<nombre-legible>-<8 hex de la ruta>``: estable, sin «--» y válido como nombre de skill."""
    base = unicodedata.normalize("NFKD", os.path.basename(ruta)).encode("ascii", "ignore").decode()
    legible = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:_TOPE_ID].strip("-") or "p"
    return f"{legible}-{hashlib.sha256(os.fsencode(ruta)).hexdigest()[:8]}"


def servido(id_proyecto: str, nombre: str) -> str:
    return f"{id_proyecto}--{nombre}"


def nombre_valido(nombre: str) -> bool:
    return bool(_NOMBRE_RE.match(nombre)) and len(nombre) <= TOPE_NOMBRE


# ── Lectura sin seguir enlaces ──────────────────────────────────────────────

# Con descriptores de carpeta (POSIX), una carpeta cambiada por un enlace a mitad de la
# lectura no lleva fuera: cada tramo se abre con O_NOFOLLOW relativo al anterior. Windows
# no los tiene; allí se comprueba cada ruta antes de usarla.
_CON_FD = (
    hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
    and os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd and os.listdir in os.supports_fd
)
_ENLACE, _CARPETA, _ARCHIVO, _OTRO = "enlace", "carpeta", "archivo", "otro"


class _NoEsCarpeta(OSError):
    pass


def _tipo(modo: int) -> str:
    if stat.S_ISLNK(modo):
        return _ENLACE
    if stat.S_ISDIR(modo):
        return _CARPETA
    return _ARCHIVO if stat.S_ISREG(modo) else _OTRO


class _Dir:
    """Una carpeta abierta sin seguir enlaces."""

    def __init__(self, ruta: Path, fd: int | None):
        self.ruta = ruta
        self.fd = fd

    @classmethod
    def abrir(cls, ruta: Path) -> _Dir:
        if not _archivos.es_carpeta_propia(ruta):
            raise _NoEsCarpeta(f"{ruta} no es una carpeta")
        return cls(ruta, os.open(ruta, os.O_RDONLY | os.O_DIRECTORY) if _CON_FD else None)

    def sub(self, nombre: str) -> _Dir:
        ruta = self.ruta / nombre
        if self.fd is None:
            if not _archivos.es_carpeta_propia(ruta):
                raise _NoEsCarpeta(f"{ruta} no es una carpeta")
            return _Dir(ruta, None)
        try:
            fd = os.open(nombre, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.fd)
        except (NotADirectoryError, OSError) as exc:
            if isinstance(exc, FileNotFoundError):
                raise
            raise _NoEsCarpeta(f"{ruta} no es una carpeta") from exc
        return _Dir(ruta, fd)

    def tipo(self, nombre: str) -> tuple[str, os.stat_result]:
        if self.fd is None:
            info = os.lstat(self.ruta / nombre)
            if _archivos.es_enlace(self.ruta / nombre):  # una unión de Windows no la delata lstat
                return _ENLACE, info
            return _tipo(info.st_mode), info
        info = os.stat(nombre, dir_fd=self.fd, follow_symlinks=False)
        return _tipo(info.st_mode), info

    def nombres(self) -> list[str]:
        return sorted(os.listdir(self.fd if self.fd is not None else self.ruta))

    def leer(self, nombre: str, tope: int) -> bytes:
        if self.fd is None:
            return _archivos.leer_acotado(self.ruta / nombre, tope)
        fd = os.open(nombre, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=self.fd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise _archivos.NoEsArchivoNormal(f"{self.ruta / nombre} no es un archivo normal")
            trozos, falta = [], tope
            while falta > 0:
                trozo = os.read(fd, falta)
                if not trozo:
                    break
                trozos.append(trozo)
                falta -= len(trozo)
            return b"".join(trozos)
        finally:
            os.close(fd)

    def cerrar(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self) -> _Dir:
        return self

    def __exit__(self, *_exc) -> None:
        self.cerrar()


def _nombre_legible(nombre: str) -> bool:
    """UTF-8 de verdad (``listdir`` devuelve los bytes inválidos como sustitutos) y sin controles:
    un nombre así no se puede enseñar ni mandar como JSON, y un salto de línea engaña en pantalla."""
    try:
        nombre.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return texto.mostrable(nombre)


def _visible(ruta) -> str:
    """Una ruta con nombres ilegibles, enseñable: los bytes inválidos y los controles salen como «?»."""
    crudo = os.fsencode(str(ruta)).decode("utf-8", "replace").replace("\ufffd", "?")
    return texto.legible(crudo)


_ILEGIBLE = "su nombre no es texto legible (UTF-8 sin caracteres de control); renómbralo"


def _ejecutable(info: os.stat_result) -> bool:
    return bool(info.st_mode & stat.S_IXUSR)


def _kib(n: int) -> str:
    return f"{n // 1024} KiB" if n >= 1024 else f"{n} bytes"


@dataclass
class _Cuenta:
    """Lo leído entre todas las skills, para los topes totales."""

    archivos: int = 0
    bytes: int = 0
    bloqueo: str = ""


@dataclass
class _Lectura:
    archivos: list[Archivo] = field(default_factory=list)
    rechazos: list[str] = field(default_factory=list)
    skill_md: bytes = b""


def _leer_skill(carpeta: _Dir, cuenta: _Cuenta) -> _Lectura:
    """Los archivos de una skill y lo que la rechaza. No sigue enlaces ni para en el primer rechazo,
    salvo cuando se pasa un tope: el usuario ve todos los motivos de una vez."""
    lectura = _Lectura()
    demasiados = f"tiene más de {TOPE_ARCHIVOS_SKILL} archivos"

    def recorrer(d: _Dir, prefijo: PurePosixPath, nivel: int) -> None:
        for nombre in d.nombres():
            if cuenta.bloqueo or demasiados in lectura.rechazos:
                return
            rel = prefijo / nombre
            if not _nombre_legible(nombre):
                lectura.rechazos.append(f"{_visible(rel)}: {_ILEGIBLE}")
                continue
            try:
                tipo, info = d.tipo(nombre)
            except FileNotFoundError:
                continue  # desapareció mientras se leía: la huella lo delatará
            if tipo == _ENLACE:
                lectura.rechazos.append(f"{rel} es un enlace: Janitor no copia enlaces")
            elif tipo == _OTRO:
                lectura.rechazos.append(f"{rel} no es un archivo normal")
            elif tipo == _CARPETA:
                if nivel >= TOPE_PROFUNDIDAD:
                    lectura.rechazos.append(f"{rel} está a más de {TOPE_PROFUNDIDAD} niveles")
                    continue
                try:
                    with d.sub(nombre) as sub:
                        recorrer(sub, rel, nivel + 1)
                except _NoEsCarpeta:
                    lectura.rechazos.append(f"{rel} cambió mientras se leía")
            else:
                if nivel > 0 and nombre == "SKILL.md":
                    lectura.rechazos.append(f"{rel}: lleva otra skill dentro; sepáralas")
                if len(lectura.archivos) >= TOPE_ARCHIVOS_SKILL:
                    lectura.rechazos.append(demasiados)
                    return
                if cuenta.archivos >= TOPE_ARCHIVOS_TOTAL or cuenta.bytes + info.st_size > TOPE_TOTAL:
                    cuenta.bloqueo = (
                        f"Las skills del proyecto pasan de {TOPE_ARCHIVOS_TOTAL} archivos o de {_kib(TOPE_TOTAL)} "
                        "entre todas; eso no es una skill, es un repositorio. Recórtalas"
                    )
                    return
                try:
                    contenido = d.leer(nombre, TOPE_ARCHIVO + 1)
                except (_archivos.NoEsArchivoNormal, OSError):
                    lectura.rechazos.append(f"{rel} no se pudo leer como archivo normal")
                    continue
                if len(contenido) > TOPE_ARCHIVO:
                    lectura.rechazos.append(f"{rel} pesa más de {_kib(TOPE_ARCHIVO)}, el máximo por archivo")
                    continue
                cuenta.archivos += 1
                cuenta.bytes += len(contenido)
                lectura.archivos.append(Archivo(
                    ruta=str(rel), tamano=len(contenido), ejecutable=_ejecutable(info),
                    sha256=hashlib.sha256(contenido).hexdigest(),
                ))
                if nivel == 0 and nombre == "SKILL.md":
                    lectura.skill_md = contenido

    recorrer(carpeta, PurePosixPath(), 0)
    return lectura


def _descripcion(skill_md: bytes) -> str:
    """La descripción del frontmatter, en una línea limpia. Vacía si no hay o no se entiende."""
    try:
        textos = skill_md.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return ""
    if not textos.startswith("---\n"):
        return ""
    fin = textos.find("\n---", 4)
    try:
        datos = yaml.safe_load(textos[4:fin]) if fin > 0 else None
    except (yaml.YAMLError, RecursionError):
        return ""
    valor = datos.get("description") if isinstance(datos, dict) else None
    if not isinstance(valor, str):
        return ""
    limpio = texto.limpiar(" ".join(valor.split()))
    return limpio if len(limpio) <= _TOPE_DESCRIPCION else limpio[: _TOPE_DESCRIPCION - 1].rstrip() + "…"


def _oculta(nombre: str) -> bool:
    return nombre.startswith(".") or nombre in _NO_RECORRER


def _recorrer_origen(proyecto: _Dir, origen: str, cuenta: _Cuenta,
                     skills: list[Skill], rechazos: list[Rechazo]) -> None:
    tramos = origen.split("/")
    try:
        with proyecto.sub(tramos[0]) as primera, primera.sub(tramos[1]) as base:
            _categoria(base, PurePosixPath(origen), origen, 0, cuenta, skills, rechazos)
    except FileNotFoundError:
        return
    except _NoEsCarpeta:
        # Un enlace o un archivo donde va la carpeta: el motor lo seguiría; Janitor no.
        for i in range(len(tramos)):
            ruta = proyecto.ruta.joinpath(*tramos[: i + 1])
            if _archivos.es_enlace(ruta):
                rechazos.append(Rechazo("/".join(tramos[: i + 1]), "es un enlace: Janitor no lo sigue"))
                return


def _categoria(d: _Dir, rel: PurePosixPath, origen: str, nivel: int, cuenta: _Cuenta,
               skills: list[Skill], rechazos: list[Rechazo]) -> None:
    for nombre in d.nombres():
        if cuenta.bloqueo:
            return
        if not _nombre_legible(nombre):
            rechazos.append(Rechazo(_visible(rel / nombre), _ILEGIBLE))
            continue
        try:
            tipo, _ = d.tipo(nombre)
        except FileNotFoundError:
            continue
        if tipo == _ENLACE:
            rechazos.append(Rechazo(str(rel / nombre), "es un enlace: Janitor no lo sigue"))
            continue
        if tipo != _CARPETA or _oculta(nombre):
            continue  # un archivo suelto no es una skill
        try:
            sub = d.sub(nombre)
        except (_NoEsCarpeta, FileNotFoundError):
            continue
        with sub:
            try:
                es_skill = "SKILL.md" in sub.nombres()
            except OSError:
                continue
            if es_skill:
                if len(skills) >= TOPE_SKILLS:
                    cuenta.bloqueo = f"El proyecto tiene más de {TOPE_SKILLS} skills; Janitor no aprueba tantas de una vez"
                    return
                skills.append(_skill(sub, rel / nombre, origen, cuenta))
            elif nivel + 1 < TOPE_PROFUNDIDAD:
                _categoria(sub, rel / nombre, origen, nivel + 1, cuenta, skills, rechazos)


def _skill(d: _Dir, rel: PurePosixPath, origen: str, cuenta: _Cuenta) -> Skill:
    nombre = rel.name
    lectura = _leer_skill(d, cuenta)
    rechazos = list(lectura.rechazos)
    if not nombre_valido(nombre):
        rechazos.insert(0, f"el nombre de su carpeta solo puede llevar letras sin acento, cifras, «-» y «_», "
                           f"hasta {TOPE_NOMBRE}")
    if not lectura.skill_md and not any("SKILL.md" in r for r in rechazos):
        rechazos.insert(0, "su SKILL.md no se pudo leer")
    return Skill(
        nombre=nombre, origen=origen, ruta=str(rel), descripcion=_descripcion(lectura.skill_md),
        archivos=tuple(lectura.archivos), rechazos=tuple(rechazos),
    )


def _resolver_duplicados(skills: list[Skill]) -> list[Skill]:
    """Mismo nombre en las dos carpetas: gana ``.hermes/skills``. En la misma carpeta: ninguna."""
    resultado = []
    for skill in skills:
        iguales = [s for s in skills if s.nombre == skill.nombre and s is not skill]
        misma = [s for s in iguales if s.origen == skill.origen]
        if misma:
            skill = dataclasses.replace(skill, rechazos=skill.rechazos + (
                f"hay otra skill «{skill.nombre}» en {misma[0].ruta}; renombra una de las dos",))
        else:
            ganadora = next((s for s in iguales if CARPETAS.index(s.origen) < CARPETAS.index(skill.origen)), None)
            if ganadora is not None:
                skill = dataclasses.replace(skill, oculta_por=ganadora.ruta)
        resultado.append(skill)
    return resultado


def _leer_repo(ruta: Path) -> tuple[list[Skill], list[Rechazo], str]:
    skills: list[Skill] = []
    rechazos: list[Rechazo] = []
    cuenta = _Cuenta()
    with _Dir.abrir(ruta) as proyecto:
        for origen in CARPETAS:
            if not cuenta.bloqueo:
                _recorrer_origen(proyecto, origen, cuenta, skills, rechazos)
    return _resolver_duplicados(skills), rechazos, cuenta.bloqueo


def _registro(skill: Skill) -> list[str]:
    return [f"F\0{a.ruta}\0{int(a.ejecutable)}\0{a.tamano}\0{a.sha256}" for a in sorted(skill.archivos, key=lambda a: a.ruta)]


def huella(ruta: str, skills, rechazos, bloqueo: str) -> str:
    """De todo lo examinado **en esa ruta**: lo aprobado para un proyecto no vale para otro."""
    h = hashlib.sha256(os.fsencode(ruta) + b"\0skills-v1\0")
    for skill in sorted(skills, key=lambda s: (s.origen, s.ruta)):
        partes = [f"S\0{skill.origen}\0{skill.ruta}\0{skill.oculta_por}", *_registro(skill),
                  *(f"R\0{m}" for m in skill.rechazos)]
        h.update("\n".join(partes).encode("utf-8", "surrogateescape") + b"\n")
    for rechazo in sorted(rechazos, key=lambda r: r.ruta):
        h.update(f"X\0{rechazo.ruta}\0{rechazo.motivo}\n".encode("utf-8", "surrogateescape"))
    h.update(f"B\0{bloqueo}".encode())
    return h.hexdigest()


# ── Vía nativa del motor ────────────────────────────────────────────────────


def _config_de(agente: str) -> dict | None:
    from hermes_cli.profiles import get_profile_dir

    try:
        home = Path(get_profile_dir(agente))
        if not home.is_dir():
            return None  # un agente borrado no abre sesiones
        ruta = home / "config.yaml"
        if not ruta.exists():
            return {}  # sin configuración, el motor usa sus valores de fábrica: la carga encendida
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError, RecursionError, UnicodeDecodeError):
        return {"__ilegible__": True}
    return datos if isinstance(datos, dict) else {}


def _toca(a: str, b: str) -> bool:
    """Una ruta dentro de la otra (o la misma)."""
    try:
        return os.path.commonpath([a, b]) in (a, b)
    except ValueError:
        return False


def _resolver_entrada(entrada: str, home: Path) -> str | None:
    """Como la lee el motor: ``~`` y ``${VAR}`` expandidos, relativa al home del agente, resuelta."""
    try:
        ruta = Path(os.path.expanduser(os.path.expandvars(entrada)))
        return os.path.realpath(ruta if ruta.is_absolute() else home / ruta)
    except (OSError, ValueError):
        return None


def _lista(valor) -> list[str]:
    valores = valor if isinstance(valor, list) else ([valor] if isinstance(valor, str) else [])
    return [v for v in valores if isinstance(v, str) and v.strip()]


def _externas_vivas(agente: str, externas, ruta: str) -> list[str]:
    """``skills.external_dirs`` que cargaría skills vivas del proyecto: una que esté dentro de una de sus
    carpetas de skills, o que la contenga (el motor recorre la carpeta entera buscando ``SKILL.md``).
    Las del catálogo de Janitor apuntan a una skill concreta del árbol de instalación: no dan positivo."""
    from hermes_cli.profiles import get_profile_dir

    home = Path(get_profile_dir(agente))
    vivas = [os.path.join(ruta, *origen.split("/")) for origen in CARPETAS]
    motivos = []
    for entrada in _lista(externas):
        resuelta = _resolver_entrada(entrada, home)
        if resuelta and any(_toca(resuelta, viva) for viva in vivas):
            motivos.append(
                f"«{agente}» carga skills de {resuelta} (skills.external_dirs), que lee las del repositorio "
                "en vivo: quítala de su config.yaml"
            )
    return motivos


def via_nativa(ruta: str, miembros) -> tuple[str, ...]:
    """Por qué algún agente del equipo cargaría las skills **vivas** del repositorio.

    El motor las carga si ``skills.project_discovery`` no es ``false`` y la raíz Git del
    proyecto está en ``skills.trusted_project_dirs``. Janitor exige las dos puertas
    cerradas: la carga apagada en cada agente del equipo y ninguna confianza en una ruta
    que contenga el proyecto o esté dentro de él. Un agente sin carpeta no puede abrir
    sesiones; uno sin ``config.yaml`` tiene la carga encendida, que es lo de fábrica.
    """
    motivos = []
    for miembro in miembros:
        config = _config_de(miembro.agente)
        if config is None:
            continue
        if config.get("__ilegible__"):
            motivos.append(f"No se pudo leer la configuración de «{miembro.agente}»")
            continue
        ajustes = config.get("skills") if isinstance(config.get("skills"), dict) else {}
        if ajustes.get("project_discovery") is not False:
            motivos.append(
                f"«{miembro.agente}» tiene encendida la carga de skills de los repositorios: pon "
                "«skills.project_discovery: false» en su config.yaml"
            )
        motivos.extend(_externas_vivas(miembro.agente, ajustes.get("external_dirs"), ruta))
        confiadas = ajustes.get("trusted_project_dirs")
        for entrada in confiadas if isinstance(confiadas, list) else ([confiadas] if isinstance(confiadas, str) else []):
            if not isinstance(entrada, str) or not entrada.strip():
                continue
            try:
                resuelta = os.path.realpath(os.path.expanduser(os.path.expandvars(entrada)))
            except (OSError, ValueError):
                continue
            if _toca(resuelta, ruta):
                motivos.append(
                    f"«{miembro.agente}» confía en {resuelta} (skills.trusted_project_dirs): quítala de su config.yaml"
                )
    return tuple(motivos)


# ── Estado ──────────────────────────────────────────────────────────────────


def raiz_copias(raiz: Path | None = None) -> Path:
    return Path(raiz if raiz is not None else _estado.raiz_janitor()) / DIR_COPIAS


def _aprobacion(entrada) -> dict | None:
    """La aprobación guardada, si tiene la forma esperada (el estado se puede tocar a mano)."""
    guardada = entrada.get(CLAVE) if isinstance(entrada, dict) else None
    if not isinstance(guardada, dict):
        return None
    if not isinstance(guardada.get("huella"), str) or not _COPIA_RE.match(str(guardada.get("copia", ""))):
        return None
    if not _HUELLA_RE.match(str(guardada.get("huella_copia", ""))):
        return None
    servidas = guardada.get("servidas")
    if not isinstance(servidas, list):
        return None
    return guardada


def _huella_servida(skills_copiadas) -> str:
    """De lo que se sirve: cada skill por su nombre y sus archivos (ruta, bit de ejecución, tamaño, contenido)."""
    h = hashlib.sha256(b"servida-v1\0")
    for nombre, archivos in sorted(skills_copiadas, key=lambda par: par[0]):
        registro = [f"S\0{nombre}"] + [
            f"F\0{a.ruta}\0{int(a.ejecutable)}\0{a.tamano}\0{a.sha256}" for a in sorted(archivos, key=lambda a: a.ruta)
        ]
        h.update("\n".join(registro).encode("utf-8", "surrogateescape") + b"\n")
    return h.hexdigest()


def _firma(carpeta: Path) -> tuple:
    """Lo que delata un cambio en la copia sin leer su contenido: nombres, tamaños, fechas, nodos, permisos."""
    entradas = []
    for base, carpetas, archivos in os.walk(carpeta, followlinks=False):
        for nombre in sorted(carpetas + archivos):
            try:
                info = os.lstat(os.path.join(base, nombre))
            except OSError:
                continue
            entradas.append((os.path.relpath(os.path.join(base, nombre), carpeta), info.st_size,
                             info.st_mtime_ns, info.st_ino, info.st_mode))
    return tuple(sorted(entradas))


# Copia -> (firma, coincide). Se vuelve a leer y a calcular la huella solo si la firma cambió:
# la comprobación entera cuesta leer hasta TOPE_TOTAL bytes, y la guardia la pide en cada carga.
# Por eso una edición que conserve la firma pasa hasta reiniciar el proceso (ver ``_copia``).
_verificadas: dict[str, tuple[tuple, bool]] = {}

PERDIDA = "perdida"
ALTERADA = "alterada"


def _verificar(copia: Path, nombres: list[str], esperada: str) -> bool:
    """La copia en el disco es la que se aprobó: mismas skills, mismos archivos, mismo contenido."""
    firma = _firma(copia)
    clave = str(copia)
    guardado = _verificadas.get(clave)
    if guardado is not None and guardado[0] == (firma, esperada, tuple(nombres)):
        return guardado[1]
    leidas = []
    coincide = True
    for nombre in nombres:
        try:
            with _Dir.abrir(copia / nombre) as d:
                lectura = _leer_skill(d, _Cuenta())
        except (OSError, ValueError):
            coincide = False
            break
        if lectura.rechazos or not lectura.skill_md:
            coincide = False
            break
        leidas.append((nombre, lectura.archivos))
    coincide = coincide and _huella_servida(leidas) == esperada
    _verificadas[clave] = ((firma, esperada, tuple(nombres)), coincide)
    return coincide


def _copia(ruta: str, guardada: dict, raiz: Path | None) -> tuple[str, tuple[Servida, ...]]:
    """``("", servidas)`` si la copia aprobada está intacta; ``(PERDIDA | ALTERADA, ())`` si no.

    Se comprueba contra la huella guardada al aprobar cada vez que se registra, se anuncia o
    se carga desde el chat (con la firma de arriba para no releerla si nada cambió). Es una
    detección de **descuidos**, no una defensa contra quien escribe en el home de Janitor (ese
    ya puede todo): una edición que conserve tamaño, nodo y fecha (``os.utime``) no cambia la
    firma y el chat la sirve hasta que el proceso se reinicie; y las vías del motor sin guardia
    (precarga de una sesión, canal) leen la copia tal como esté en el disco,
    comprobada o no.
    """
    id_proyecto = identificador(ruta)
    copia = raiz_copias(raiz) / id_proyecto / guardada["copia"]
    if not _archivos.es_carpeta_propia(copia):
        return PERDIDA, ()
    entradas = [s for s in guardada["servidas"] if isinstance(s, dict)]
    nombres = [s.get("nombre") for s in entradas]
    if not nombres or not all(isinstance(n, str) and nombre_valido(n) for n in nombres) or len(set(nombres)) != len(nombres):
        return ALTERADA, ()
    if not _verificar(copia, nombres, guardada["huella_copia"]):
        return ALTERADA, ()
    return "", tuple(
        Servida(s["nombre"], servido(id_proyecto, s["nombre"]),
                texto.limpiar(s["descripcion"]) if isinstance(s.get("descripcion"), str) else "",
                str(copia / s["nombre"] / "SKILL.md"))
        for s in entradas
    )


def _situacion(guardada: dict | None, huella_actual: str, hay_algo: bool) -> str:
    if guardada is None:
        return SIN_APROBAR if hay_algo else SIN_SKILLS
    return APROBADAS if guardada["huella"] == huella_actual else POR_REVISAR


def _examen(nombre: str, ruta: Path, entrada, raiz: Path | None, miembros) -> Examen:
    skills, rechazos, bloqueo = _leer_repo(ruta)
    huella_actual = huella(str(ruta), skills, rechazos, bloqueo)
    guardada = _aprobacion(entrada)
    problema, servidas = _copia(str(ruta), guardada, raiz) if guardada else ("", ())
    fecha = guardada.get("aprobadas_el") if guardada else None
    return Examen(
        proyecto=nombre, ruta=str(ruta), id=identificador(str(ruta)),
        situacion=_situacion(guardada, huella_actual, bool(skills or rechazos or bloqueo)),
        huella=huella_actual, skills=tuple(skills), rechazos=tuple(rechazos), bloqueo=bloqueo,
        aprobadas=servidas, aprobadas_el=fecha if isinstance(fecha, (int, float)) else None,
        copia_perdida=problema == PERDIDA, copia_alterada=problema == ALTERADA,
        via_nativa=via_nativa(str(ruta), miembros) if miembros else (),
    )


def examinar(nombre: str, raiz: Path | None = None) -> Examen:
    """Lo que el usuario tiene que ver antes de aprobar las skills del proyecto ``nombre``."""
    ficha = _adopcion.examinar(nombre, raiz)  # nombre validado contra el disco
    entrada = _estado.leer(raiz).proyectos.get(ficha.ruta)
    miembros = _equipo.leer(entrada) if entrada is not None else ()
    return _examen(nombre, Path(ficha.ruta), entrada, raiz, miembros)


# ── Aprobar ─────────────────────────────────────────────────────────────────


def _escribir(destino: Path, contenido: bytes, ejecutable: bool) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    banderas = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(destino, banderas, 0o755 if ejecutable else 0o644)
    try:
        vista = memoryview(contenido)
        while vista:
            vista = vista[os.write(fd, vista):]
    finally:
        os.close(fd)
    if ejecutable:  # la umask puede haber quitado el bit
        os.chmod(destino, os.stat(destino).st_mode | stat.S_IXUSR)


def _copiar_skill(proyecto: _Dir, skill: Skill, destino: Path) -> None:
    """Copia cada archivo que se vio, comprobando su contenido: si cambió, la copia no sirve."""
    tramos = skill.ruta.split("/")
    pila = [proyecto]
    try:
        for tramo in tramos:
            pila.append(pila[-1].sub(tramo))
        for archivo in skill.archivos:
            partes = archivo.ruta.split("/")
            sub = [pila[-1]]
            try:
                for tramo in partes[:-1]:
                    sub.append(sub[-1].sub(tramo))
                contenido = sub[-1].leer(partes[-1], TOPE_ARCHIVO + 1)
            finally:
                for d in sub[1:]:
                    d.cerrar()
            if hashlib.sha256(contenido).hexdigest() != archivo.sha256:
                raise SkillsCambiadas("Las skills cambiaron mientras se copiaban; vuelve a revisarlas")
            _escribir(destino.joinpath(*partes), contenido, archivo.ejecutable)
    except (_NoEsCarpeta, _archivos.NoEsArchivoNormal, FileNotFoundError) as exc:
        raise SkillsCambiadas("Las skills cambiaron mientras se copiaban; vuelve a revisarlas") from exc
    finally:
        for d in pila[1:]:
            d.cerrar()


def _comprobar_copia(skill: Skill, carpeta: Path) -> None:
    """La copia, leída con el mismo lector, es exactamente lo que el usuario vio."""
    with _Dir.abrir(carpeta) as d:
        lectura = _leer_skill(d, _Cuenta())
    vistos = {(a.ruta, a.tamano, a.ejecutable, a.sha256) for a in skill.archivos}
    copiados = {(a.ruta, a.tamano, a.ejecutable, a.sha256) for a in lectura.archivos}
    if lectura.rechazos or vistos != copiados:
        raise SkillsCambiadas(f"La copia de «{skill.nombre}» no coincide con lo que revisaste; vuelve a revisarlas")


def _escanear(skill: Skill, carpeta: Path) -> None:
    """El escáner de upstream, el mismo que el motor pasa a las skills de un repositorio."""
    from tools.skills_guard import scan_skill

    resultado = scan_skill(carpeta, source="project-local")
    if resultado.verdict == "dangerous":
        raise NoSePuedenAprobar(
            f"El escáner de seguridad marca «{skill.nombre}» como peligrosa ({len(resultado.findings)} "
            "hallazgos). Revísala en el repositorio; mientras siga así no se aprueba nada"
        )


def _vigente(nombre: str, raiz: Path | None):
    examen = _adopcion.examinar(nombre, raiz)
    if examen.situacion != _adopcion.ADOPTADO:
        raise SinAdoptar("Solo se aprueban skills de un proyecto adoptado y con la ficha aceptada")
    return examen


def aprobar(nombre: str, huella_vista: str, raiz: Path | None = None) -> Examen:
    """Copia las skills aprobables tal como el usuario las vio (``huella_vista``) y las sirve.

    Todo ocurre bajo el bloqueo del estado: nadie retira la adopción ni aprueba otra
    versión a la vez. La copia se escribe en una carpeta temporal, se comprueba contra lo
    visto y contra el escáner, y solo entonces sustituye a la anterior con un ``rename``.
    """
    if not isinstance(huella_vista, str) or not huella_vista:
        raise SkillsCambiadas("Vuelve a revisar las skills antes de aprobarlas")
    with _estado.modificar(raiz) as datos:
        ruta = Path(_vigente(nombre, raiz).ruta)
        entrada = datos["proyectos"].get(str(ruta))
        if not isinstance(entrada, dict):
            raise SinAdoptar("Solo se aprueban skills de un proyecto adoptado y con la ficha aceptada")
        miembros = _equipo.leer(entrada)
        examen = _examen(nombre, ruta, entrada, raiz, miembros)
        if examen.via_nativa:
            raise ViaNativaAbierta("No se aprueba nada mientras un agente del equipo cargue las skills vivas del "
                                   "repositorio: " + "; ".join(examen.via_nativa))
        if examen.huella != huella_vista:
            raise SkillsCambiadas("Las skills del repositorio cambiaron mientras las revisabas; vuelve a mirarlas")
        if examen.bloqueo:
            raise NoSePuedenAprobar(examen.bloqueo)
        aprobables = [s for s in examen.skills if s.aprobable]
        if not aprobables:
            raise NoSePuedenAprobar("No hay ninguna skill que se pueda aprobar; mira los motivos de cada una")
        base = raiz_copias(raiz) / examen.id
        base.mkdir(parents=True, exist_ok=True)
        temporal = base / f".nueva-{secrets.token_hex(6)}"
        temporal.mkdir(mode=0o700)
        destino = None
        try:
            with _Dir.abrir(ruta) as proyecto:
                for skill in aprobables:
                    _copiar_skill(proyecto, skill, temporal / skill.nombre)
            for skill in aprobables:
                _comprobar_copia(skill, temporal / skill.nombre)
                _escanear(skill, temporal / skill.nombre)
            version = f"{huella_vista[:16]}-{secrets.token_hex(4)}"
            destino = base / version
            os.rename(temporal, destino)
            anterior = _aprobacion(entrada)
            entrada[CLAVE] = {
                "huella": huella_vista,
                "copia": version,
                "aprobadas_el": time.time(),
                "servidas": [{"nombre": s.nombre, "descripcion": s.descripcion} for s in aprobables],
                "huella_copia": _huella_servida([(s.nombre, s.archivos) for s in aprobables]),
            }
        except BaseException:
            shutil.rmtree(destino or temporal, ignore_errors=True)
            raise
    # Ya con el estado escrito: si la escritura falla, la aprobación anterior sigue entera.
    if anterior is not None and anterior["copia"] != version:
        _a_la_papelera(base / anterior["copia"], raiz)
    return examinar(nombre, raiz)


# ── Retirar ─────────────────────────────────────────────────────────────────


def _a_la_papelera(copia: Path, raiz: Path | None) -> None:
    """Fuera de la vista del motor pero recuperable: nada se borra sin más (directiva #19)."""
    if not _archivos.es_carpeta_propia(copia):
        return
    papelera = raiz_copias(raiz) / PAPELERA
    papelera.mkdir(parents=True, exist_ok=True)
    destino = papelera / f"{copia.parent.name}-{copia.name}-{int(time.time())}-{secrets.token_hex(3)}"
    try:
        os.rename(copia, destino)
    except OSError:
        pass  # sigue donde estaba: ya no la apunta ninguna aprobación, así que no se sirve


def tirar_copia(ruta: str, entrada, raiz: Path | None = None) -> None:
    """La copia de una entrada que ya no está en el estado (adopción retirada u olvidada)."""
    guardada = _aprobacion(entrada)
    if guardada is not None:
        _a_la_papelera(raiz_copias(raiz) / identificador(ruta) / guardada["copia"], raiz)


def retirar_aprobacion(nombre: str, raiz: Path | None = None) -> bool:
    """Quita las skills de las sesiones nuevas. ``False`` si no había aprobación."""
    with _estado.modificar(raiz) as datos:
        ruta = str(_carpeta.resolver(_adopcion._carpeta_de(_estado.desde_datos(datos)), nombre))
        entrada = datos["proyectos"].get(ruta)
        if not isinstance(entrada, dict) or CLAVE not in entrada:
            return False
        guardada = entrada.pop(CLAVE)
    tirar_copia(ruta, {CLAVE: guardada}, raiz)
    return True


# ── Lo que se sirve a una sesión ────────────────────────────────────────────


def agente_de_home(home: Path) -> str | None:
    """El agente al que pertenece ``home``: ``default`` en la raíz, el nombre en ``profiles/``.

    ``None`` para un home que no es ninguno de los dos: ese no recibe skills de proyecto.
    """
    from hermes_constants import get_default_hermes_root

    try:
        home = Path(home).resolve()
        raiz = Path(get_default_hermes_root()).resolve()
        if home == raiz:
            return _equipo.PRINCIPAL
        partes = home.relative_to(raiz / "profiles").parts
    except (OSError, ValueError):
        return None
    return partes[0] if len(partes) == 1 else None


def _servibles(ruta: str, entrada, agente: str, raiz: Path | None) -> tuple[Servida, ...]:
    if _equipo.rol_de(entrada, agente) is None:
        return ()
    guardada = _aprobacion(entrada)
    if guardada is None or via_nativa(ruta, _equipo.leer(entrada)):
        return ()
    return _copia(ruta, guardada, raiz)[1]


def servibles_en(cwd: str, agente: str, raiz: Path | None = None) -> tuple[Servida, ...]:
    """Las skills aprobadas que una sesión en ``cwd`` del agente ``agente`` puede usar.

    Vacío si ``cwd`` no cae en un proyecto adoptado con la ficha aceptada, si el agente no
    está en su equipo o si algún agente del equipo tiene abierta la vía nativa. Nunca lanza.
    """
    try:
        vigente = _adopcion.vigente_en(cwd, raiz) if isinstance(cwd, str) and cwd else None
        if vigente is None or not isinstance(agente, str):
            return ()
        return _servibles(vigente.ruta, vigente.entrada, agente, raiz)
    except (OSError, ValueError):
        return ()


def registrables(agente: str, raiz: Path | None = None) -> dict[str, str]:
    """``{nombre servido: SKILL.md}`` de todos los proyectos en los que ``agente`` podría usarlas.

    Es lo que el plugin registra en el motor; quién las carga lo decide la guardia por sesión.
    """
    try:
        est = _estado.leer(raiz)
    except (OSError, ValueError):
        return {}
    resultado: dict[str, str] = {}
    for ruta, entrada in est.proyectos.items():
        if _aprobacion(entrada) is None:
            continue
        if _adopcion.vigente_en(ruta, raiz) is None:  # ficha por revisar, otra carpeta o borrado
            continue
        for s in _servibles(ruta, entrada, agente, raiz):
            resultado[s.servido] = s.skill_md
    return resultado


def iterar_copias(raiz: Path | None = None) -> Iterator[Path]:
    """Las carpetas de copia que hay en el disco (para las pruebas y para quien limpie a mano)."""
    base = raiz_copias(raiz)
    if not base.is_dir():
        return
    for proyecto in sorted(base.iterdir()):
        if proyecto.name.startswith("."):
            continue
        yield from (v for v in sorted(proyecto.iterdir()) if _COPIA_RE.match(v.name))
