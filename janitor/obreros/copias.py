"""Copias de trabajo de los obreros y el cambio que se entrega (F7-04).

Una copia es un ``git worktree`` del proyecto con un commit base fijo y una rama propia
(``janitor-obrero/<id>``). Vive en ``<home>/obreros/copias/<id>/arbol``, fuera de la
carpeta del usuario: en modo construcción el obrero escribe ahí y nunca en el proyecto.
Lo que hizo se recoge como un diff identificado por su huella (sha256), que es lo que se
revisa y lo que se entrega; integrarlo lo decide el usuario (plan de obreros, 4.5).

**La crea el usuario** (``janitor obreros copia crear``) después de ver el plan: proyecto,
commit base, rama y destino. Solo con los obreros activados, en una carpeta que el
usuario ya autorizó y que sea la raíz de un repositorio Git. **Retirarla** guarda el
cambio como parche y manda la copia y su registro de Git a la papelera de Janitor
(``<home>/obreros/copias/.papelera/``).

**Git sobre el repositorio del usuario.** Su configuración puede nombrar programas que Git
ejecutaría. Antes de cada uso, Janitor lee la configuración efectiva **en el contexto en
que va a correr** (el repositorio del usuario, o el registro de la copia con su rama) y:

- rechaza el repositorio si declara ``include``/``includeIf`` (podrían meter otra
  configuración según la rama o la carpeta, fuera de lo que se acaba de leer) o hooks por
  configuración (``hook.<nombre>.*``);
- anula cada filtro que declare (``smudge``, ``clean``, ``process``);
- apunta los hooks de carpeta a una carpeta vacía, apaga ``fsmonitor``, prohíbe todo
  transporte de red, submódulos y mantenimiento automático, y no lee configuración global
  ni del sistema; entorno mínimo (nada de ``GIT_*`` heredado) y tiempo límite.

La copia se crea sin checkout y se rellena después con la configuración ya leída en su
propio contexto. Las órdenes sobre la copia usan el registro de Git anotado al crearla,
nunca el archivo ``.git`` de la copia, que el obrero puede reescribir; y si ese archivo ya
no apunta al registro, no se lanza ningún obrero en ella.

**Exclusión.** Nunca hay dos trabajos a la vez en la misma copia (se comprueba con el
cerrojo de envío tomado) y la copia queda ligada al primer programa que construye en ella.
Las órdenes de Git de Janitor sobre una copia toman además su propio cerrojo. Los
cerrojos llevan la identidad de su dueño y no caducan mientras ese proceso viva.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from janitor.obreros import trabajos
from janitor.obreros.registro import ahora, es_id, escribir_json, leer_json, nuevo_id
from janitor.obreros.trabajos import Rechazo
from janitor.proyectos import archivos

CARPETA = "copias"
ARBOL = "arbol"
DATOS = "copia.json"
DIFFS = "diffs"
PAPELERA = ".papelera"
PREFIJO_RAMA = "janitor-obrero/"
_VACIA = ".git-vacia"
_CERROJO = ".cerrojo"
_INDICE = ".indice-entrega"

_TIEMPO_GIT = 120.0
_ESPERA_CERROJO = 30.0
# Lo que cabe de una vez en el encargo de una revisión cruzada.
TOPE_DIFF_REVISION = 256 * 1024
# Lo más grande que se recoge como cambio: por encima, el parche no se guarda.
TOPE_DIFF = 20 * 1024 * 1024

_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_REVISION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/^~@{}-]{0,199}")
_FILTRO = re.compile(r"filter\.(.+)\.(smudge|clean|process|required)")
# Claves que pueden traer otra configuración o programas que Git lanzaría como hooks.
_PROHIBIDAS = ("include.", "includeif.", "hook.")

# Eventos de hook de Git 2.56 (``git help githooks``). Segunda barrera tras el rechazo de
# ``hook.*``: si alguien añade uno entre la lectura de la configuración y su uso, no corre
# en estos eventos. Uno que Git añada en el futuro no está aquí.
_EVENTOS_HOOK = (
    "applypatch-msg", "pre-applypatch", "post-applypatch", "pre-commit", "pre-merge-commit",
    "prepare-commit-msg", "commit-msg", "post-commit", "pre-rebase", "post-checkout",
    "post-merge", "pre-push", "pre-receive", "update", "proc-receive", "post-receive",
    "post-update", "reference-transaction", "push-to-checkout", "pre-auto-gc", "post-rewrite",
    "sendemail-validate", "fsmonitor-watchman", "post-index-change",
)

# Lo justo para que Git arranque en los tres sistemas; nada de GIT_* heredado.
_ENTORNO_GIT = frozenset({
    "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR",
})


class ConfigNoAdmitida(Rechazo):
    """La configuración de Git del repositorio podría ejecutar programas: no se usa Git."""


@dataclass(frozen=True)
class Plan:
    id: str
    origen: str
    base: str
    rama: str
    arbol: str


@dataclass(frozen=True)
class Copia:
    id: str
    ruta: Path
    datos: dict

    @property
    def arbol(self) -> Path:
        return self.ruta / ARBOL

    @property
    def origen(self) -> str:
        return self.datos["origen"]

    @property
    def base(self) -> str:
        return self.datos["base"]

    @property
    def rama(self) -> str:
        return self.datos["rama"]

    @property
    def programa(self) -> str | None:
        return self.datos.get("programa")

    def a_dict(self) -> dict:
        return {
            "id": self.id,
            "origen": self.origen,
            "base": self.base,
            "rama": self.rama,
            "arbol": str(self.arbol),
            "programa": self.programa,
            "creada": self.datos.get("creada"),
        }


@dataclass(frozen=True)
class Entrega:
    """El cambio de una copia respecto a su base, tal como se revisa y se entrega."""
    copia: str
    base: str
    huella: str
    archivos: tuple[tuple[str, str], ...]  # (estado de Git: A/M/D/T, ruta)
    parche: bytes
    ruta: Path  # el parche guardado, con la huella en el nombre

    @property
    def vacia(self) -> bool:
        return not self.parche

    def a_dict(self, *, con_parche: bool = True) -> dict:
        datos = {
            "copia": self.copia,
            "base": self.base,
            "huella": self.huella,
            "archivos": [{"estado": e, "ruta": r} for e, r in self.archivos],
            "bytes": len(self.parche),
            "ruta": str(self.ruta),
        }
        if con_parche:
            datos["parche"] = self.parche.decode("utf-8", errors="replace")
        return datos


@dataclass(frozen=True)
class Retirada:
    copia: str
    papelera: Path
    parche: Path | None  # None si no había cambio o no se pudo calcular
    rama_borrada: bool
    avisos: tuple[str, ...]


# ── Rutas ──────────────────────────────────────────────────────────────────


def raiz(home=None) -> Path:
    return trabajos.raiz(home) / CARPETA


def _ruta(id_copia: str, home) -> Path:
    # El id acaba en una ruta: un solo tramo con la forma exacta, nunca «..» ni «/».
    if not es_id(id_copia):
        raise Rechazo(f"Identificador de copia no válido: «{id_copia}»")
    return raiz(home) / id_copia


def _carpeta_propia(ruta: Path, que: str) -> None:
    if not archivos.es_carpeta_propia(ruta):
        raise Rechazo(f"{que} ({ruta}) no es una carpeta propia: falta o es un enlace")


def _subcarpeta(base: Path, nombre: str, que: str) -> Path:
    """``base/nombre`` como carpeta real (nunca un enlace que lleve fuera de ``base``)."""
    ruta = base / nombre
    ruta.mkdir(exist_ok=True)
    _carpeta_propia(ruta, que)
    return ruta


def _preparar_raiz(home) -> Path:
    obreros = trabajos.raiz(home)
    obreros.mkdir(parents=True, exist_ok=True)
    _carpeta_propia(obreros, "La carpeta de los obreros")
    return _subcarpeta(obreros, CARPETA, "La carpeta de las copias")


# ── Git endurecido ─────────────────────────────────────────────────────────


def _ejecutable_git() -> str:
    from hermes_platform.resolver import locate_command

    resolucion = locate_command("git")
    if not resolucion.command:
        raise Rechazo("No se encontró Git en este equipo: las copias de trabajo lo necesitan")
    return resolucion.command[0]


def _vacia(home) -> Path:
    """Carpeta vacía que hace de hooks, HOME y configuración de usuario para Git."""
    ruta = _subcarpeta(_preparar_raiz(home), _VACIA, "La carpeta vacía de Git")
    if any(ruta.iterdir()):
        raise Rechazo(f"{ruta} debería estar vacía y no lo está: revísala antes de seguir")
    return ruta


def entorno_git(vacia: Path, base: dict[str, str] | None = None) -> dict[str, str]:
    """El entorno de cada Git de Janitor: solo lo imprescindible de ``base`` más lo fijo."""
    origen = os.environ if base is None else base
    entorno = {k: v for k, v in origen.items() if k.upper() in _ENTORNO_GIT}
    entorno.update({
        "HOME": str(vacia), "XDG_CONFIG_HOME": str(vacia), "USERPROFILE": str(vacia),
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ATTR_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0",
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_PAGER": "cat", "LC_ALL": "C", "LANG": "C",
    })
    return entorno


def _fijas(vacia: Path) -> list[str]:
    fijas = {
        "core.hooksPath": str(vacia),
        "core.fsmonitor": "false",
        "core.untrackedCache": "false",
        "core.attributesFile": os.devnull,
        "core.pager": "cat",
        "protocol.allow": "never",
        "submodule.recurse": "false",
        "gc.auto": "0",
        "maintenance.auto": "false",
        "credential.helper": "",
        "safe.bareRepository": "explicit",
    }
    return [x for clave, valor in fijas.items() for x in ("-c", f"{clave}={valor}")]


def _barrera_hooks() -> list[str]:
    """Segunda barrera: apaga los hooks por evento aunque alguien los añada a la configuración
    entre la revisión y la orden. Va después de revisar, para que la revisión no la vea."""
    return [x for evento in _EVENTOS_HOOK for x in ("-c", f"hook.{evento}.enabled=false")]


class _Git:
    """Git sin hooks, filtros, fsmonitor, red, includes ni configuración global.

    La configuración se lee al construirlo, en el mismo lugar (``-C repo`` o
    ``--git-dir`` + ``--work-tree``) en que correrán sus órdenes.
    """

    def __init__(self, home, *, repo: Path | None = None, git_dir: Path | None = None,
                 arbol: Path | None = None):
        self._exe = _ejecutable_git()
        vacia = _vacia(home)
        self._entorno = entorno_git(vacia)
        self._lugar = (
            ["--git-dir", str(git_dir), "--work-tree", str(arbol)] if git_dir is not None
            else ["-C", str(repo)]
        )
        self._cwd = str(arbol) if arbol is not None else None
        self._opciones = _fijas(vacia)
        self._opciones = self._opciones + self._revisar_configuracion() + _barrera_hooks()

    def _revisar_configuracion(self) -> list[str]:
        nombres = self._correr("config", "--list", "--name-only", "-z").split(b"\0")
        filtros = set()
        for crudo in nombres:
            nombre = crudo.decode("utf-8", errors="replace")
            if nombre.lower().startswith(_PROHIBIDAS):
                raise ConfigNoAdmitida(
                    f"La configuración de Git del proyecto declara «{nombre}». Janitor no ejecuta Git "
                    "en un repositorio con includes o hooks en su configuración, porque podrían "
                    "lanzar programas. Quítalo de la configuración o usa otra carpeta."
                )
            coincide = _FILTRO.fullmatch(nombre)
            if coincide is None:
                continue
            filtro = coincide.group(1)
            if "=" in filtro or not filtro.isprintable():
                raise ConfigNoAdmitida("La configuración de Git del proyecto declara un filtro con un nombre extraño: no se toca")
            filtros.add(filtro)
        opciones = []
        for filtro in sorted(filtros):
            for clave, valor in (("smudge", ""), ("clean", ""), ("process", ""), ("required", "false")):
                opciones += ["-c", f"filter.{filtro}.{clave}={valor}"]
        return opciones

    def _argv(self, args) -> list[str]:
        return [self._exe, *self._opciones, *self._lugar, *args]

    def _env(self, indice: Path | None) -> dict[str, str]:
        entorno = dict(self._entorno)
        if indice is not None:
            entorno["GIT_INDEX_FILE"] = str(indice)
        return entorno

    def _correr(self, *args: str, indice: Path | None = None, tolerar: bool = False) -> bytes:
        try:
            hecho = subprocess.run(
                self._argv(args), cwd=self._cwd, env=self._env(indice), stdin=subprocess.DEVNULL,
                capture_output=True, timeout=_TIEMPO_GIT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise Rechazo(f"Git no terminó en {_TIEMPO_GIT:g} segundos") from exc
        except OSError as exc:
            raise Rechazo(f"No se pudo ejecutar Git ({type(exc).__name__})") from exc
        if hecho.returncode != 0:
            if tolerar:
                raise _FalloGit(hecho.stderr)
            error = hecho.stderr.decode("utf-8", errors="replace").strip()[-300:]
            raise Rechazo(f"Git falló: {error or f'código {hecho.returncode}'}")
        return hecho.stdout

    def __call__(self, *args: str, indice: Path | None = None) -> bytes:
        return self._correr(*args, indice=indice)

    def intentar(self, *args: str) -> bytes | None:
        try:
            return self._correr(*args, tolerar=True)
        except _FalloGit:
            return None

    def a_archivo(self, destino: Path, tope: int, *args: str, indice: Path | None = None) -> None:
        """La salida de la orden en ``destino``, sin pasar por memoria y cortada en ``tope``."""
        limite = time.monotonic() + _TIEMPO_GIT
        with open(destino, "wb") as salida:
            try:
                proceso = subprocess.Popen(
                    self._argv(args), cwd=self._cwd, env=self._env(indice), stdin=subprocess.DEVNULL,
                    stdout=salida, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as exc:
                raise Rechazo(f"No se pudo ejecutar Git ({type(exc).__name__})") from exc
            motivo = None
            while True:
                try:
                    codigo = proceso.wait(timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    if os.fstat(salida.fileno()).st_size > tope:
                        motivo = f"El cambio supera el tope de {tope // (1024 * 1024)} MiB: no se recoge entero"
                    elif time.monotonic() > limite:
                        motivo = f"Git no terminó en {_TIEMPO_GIT:g} segundos"
                    if motivo:
                        proceso.kill()
                        proceso.wait()
                        break
        if motivo is None and destino.stat().st_size > tope:
            motivo = f"El cambio supera el tope de {tope // (1024 * 1024)} MiB: no se recoge entero"
        if motivo is None and codigo != 0:
            motivo = f"Git falló al sacar el cambio (código {codigo})"
        if motivo:
            destino.unlink(missing_ok=True)
            raise Rechazo(motivo)


class _FalloGit(Exception):
    pass


def _texto(salida: bytes) -> str:
    return salida.decode("utf-8", errors="replace").strip()


# ── Cerrojo por copia ──────────────────────────────────────────────────────


def _cerrojo(copia: Copia):
    return trabajos.cerrojo_archivo(
        copia.ruta / _CERROJO, _ESPERA_CERROJO,
        f"Otra operación sobre la copia {copia.id} está en marcha; inténtalo de nuevo",
    )


# ── Crear ──────────────────────────────────────────────────────────────────


def _comprobar_revision(base: str) -> str:
    # Viaja como argumento: una que empiece por «-» se leería como opción.
    if not isinstance(base, str) or not _REVISION.fullmatch(base) or ".." in base:
        raise Rechazo("Revisión base no válida: usa un commit, una rama o una etiqueta")
    return base


def _origen_autorizado(carpeta: str, home: Path) -> Path:
    trabajos.comprobar_activo(home)
    real = trabajos.comprobar_carpeta_revision(carpeta, home)
    trabajos._comprobar_autorizada(real, trabajos._leer_ajustes(home))
    return real


def _raiz_del_repo(git: _Git, real: Path) -> None:
    toplevel = git.intentar("rev-parse", "--show-toplevel")
    if toplevel is None:
        raise Rechazo(f"«{real}» no es un repositorio Git: una copia de trabajo necesita Git")
    if not trabajos._misma(Path(_texto(toplevel)), real):
        raise Rechazo(
            f"«{real}» está dentro de un repositorio Git pero no es su raíz: autoriza y usa la raíz del proyecto"
        )


def _resolver_base(git: _Git, base: str) -> str:
    sha = git.intentar("rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}")
    sha = _texto(sha) if sha is not None else ""
    if not _COMMIT.fullmatch(sha):
        raise Rechazo(f"«{base}» no es un commit de este repositorio")
    return sha


def planear(carpeta: str, base: str | None = None, home=None) -> Plan:
    """Qué se va a crear, sin crear nada: se le enseña al usuario antes de confirmar."""
    home = trabajos._home(home)
    real = _origen_autorizado(carpeta, home)
    git = _Git(home, repo=real)
    _raiz_del_repo(git, real)
    sha = _resolver_base(git, _comprobar_revision(base or "HEAD"))
    id_copia = nuevo_id()
    return Plan(
        id=id_copia, origen=str(real), base=sha, rama=PREFIJO_RAMA + id_copia,
        arbol=str(raiz(home) / id_copia / ARBOL),
    )


def _registro_de(arbol: Path, real: Path, git: _Git) -> Path:
    """La carpeta con que Git registra la copia, leída justo al crearla."""
    linea = (arbol / ".git").read_text(encoding="utf-8").strip()
    if not linea.startswith("gitdir:"):
        raise Rechazo("Git no dejó el registro esperado de la copia")
    registro = Path(linea[len("gitdir:"):].strip())
    comun = Path(_texto(git("rev-parse", "--git-common-dir")))
    if not comun.is_absolute():
        comun = real / comun
    if not trabajos._misma(registro.parent, comun / "worktrees"):
        raise Rechazo("Git registró la copia fuera de su sitio")
    return registro


def crear(plan: Plan, home=None) -> Copia:
    """Crea la copia del plan que el usuario confirmó; vuelve a comprobarlo todo antes.

    ``worktree add`` va sin checkout: los archivos se escriben después, con Git ya
    configurado según el contexto de la copia (su registro y su rama), que puede no ser
    el del repositorio del usuario.
    """
    home = trabajos._home(home)
    real = _origen_autorizado(plan.origen, home)
    if str(real) != plan.origen or plan.rama != PREFIJO_RAMA + plan.id:
        raise Rechazo("El plan de la copia no coincide con lo comprobado: vuelve a pedirlo")
    git = _Git(home, repo=real)
    _raiz_del_repo(git, real)
    if not _COMMIT.fullmatch(plan.base) or _resolver_base(git, plan.base) != plan.base:
        raise Rechazo("El commit base del plan ya no está en el repositorio")
    _preparar_raiz(home)
    with trabajos._cerrojo_envio(trabajos.raiz(home)):
        ruta = _ruta(plan.id, home)
        try:
            ruta.mkdir()
        except FileExistsError:
            raise Rechazo("Ya existe una copia con ese identificador: vuelve a pedir el plan") from None
        arbol = ruta / ARBOL
        try:
            git("worktree", "add", "--no-checkout", "--lock", "--reason",
                "Copia de trabajo de Janitor (obreros)", "-b", plan.rama, str(arbol), plan.base)
        except Rechazo:
            if not arbol.exists():
                ruta.rmdir()  # solo la carpeta vacía que se acaba de crear
            raise
        registro = _registro_de(arbol, real, git)
        escribir_json(ruta / DATOS, {
            "id": plan.id, "origen": plan.origen, "base": plan.base, "rama": plan.rama,
            "registro": str(registro), "programa": None, "creada": ahora(),
        })
        try:
            _Git(home, git_dir=registro, arbol=arbol)("read-tree", "--reset", "-u", "HEAD")
        except Rechazo as exc:
            raise Rechazo(
                f"{exc} La copia {plan.id} quedó sin archivos: retírala con "
                f"«janitor obreros copia retirar {plan.id}»."
            ) from exc
    return leer(plan.id, home)


# ── Leer ───────────────────────────────────────────────────────────────────


def _cargar(ruta: Path) -> Copia | None:
    if not archivos.es_carpeta_propia(ruta):
        return None
    datos = leer_json(ruta / DATOS)
    if (
        datos is None
        or datos.get("id") != ruta.name
        or not isinstance(datos.get("origen"), str)
        or not isinstance(datos.get("base"), str)
        or not _COMMIT.fullmatch(datos["base"])
        or datos.get("rama") != PREFIJO_RAMA + ruta.name
        or not isinstance(datos.get("registro"), str)
    ):
        return None
    return Copia(id=ruta.name, ruta=ruta, datos=datos)


def leer(id_copia: str, home=None) -> Copia:
    copia = _cargar(_ruta(id_copia, home))
    if copia is None:
        raise Rechazo(f"No existe la copia «{id_copia}» o su registro está dañado")
    return copia


def listar(home=None) -> list[Copia]:
    base = raiz(home)
    if not archivos.es_carpeta_propia(base):
        return []
    copias = (_cargar(r) for r in sorted(base.iterdir()) if es_id(r.name))
    return [c for c in copias if c is not None]


def ocupante(copia: Copia, home=None):
    """El trabajo activo que usa la copia, o None."""
    return next((t for t in trabajos.activos(home) if t.datos.get("copia") == copia.id), None)


def _registro_valido(copia: Copia) -> Path:
    """El registro de Git de la copia, si sigue apuntando a esta copia y a ninguna otra."""
    _carpeta_propia(copia.arbol, f"La copia {copia.id}")
    registro = Path(copia.datos["registro"])
    try:
        apunta = archivos.leer_acotado(registro / "gitdir", 4096).decode("utf-8").strip()
        # Con `--git-dir` del registro, Git saca configuración, objetos y ramas de la
        # carpeta que nombra `commondir`: un obrero que la reescriba llevaría el Git de
        # Janitor a otro repositorio. Tiene que seguir siendo el `.git` común en que se
        # registró la copia (`<común>/worktrees/<id>`, comprobado al crearla).
        comun = archivos.leer_acotado(registro / "commondir", 4096).decode("utf-8").strip()
    except (OSError, ValueError, UnicodeDecodeError):
        apunta = comun = ""
    if (
        not archivos.es_carpeta_propia(registro)
        or not apunta
        or not trabajos._misma(Path(apunta), copia.arbol / ".git")
        or not comun
        or not trabajos._misma(registro / comun, registro.parent.parent)
    ):
        raise Rechazo(
            f"La copia {copia.id} ya no está registrada en el repositorio del proyecto: "
            "no se ejecuta Git sobre ella"
        )
    return registro


def _enlace_intacto(copia: Copia, registro: Path) -> None:
    """El ``.git`` de la copia sigue siendo el que escribió Git al crearla.

    Un obrero con permiso de escritura puede reescribirlo hacia otro repositorio con su
    propia configuración; el siguiente obrero ejecutaría Git ahí por su cuenta.

    Se compara la ruta, no el texto: Git escribe ``C:/…`` en Windows y el registro se
    guardó con la grafía nativa (``C:\\…``), que nombra la misma carpeta.
    """
    marca = copia.arbol / ".git"
    apunta = None
    if archivos.es_archivo_normal(marca):
        try:
            contenido = archivos.leer_acotado(marca, 4096).decode("utf-8").strip()
        except (OSError, ValueError, UnicodeDecodeError):
            contenido = ""
        if contenido.startswith("gitdir: ") and contenido[len("gitdir: "):].strip():
            apunta = Path(contenido[len("gitdir: "):].strip())
    if apunta != registro:
        raise Rechazo(
            f"El archivo .git de la copia {copia.id} fue modificado: no se lanza ningún obrero en "
            f"ella. Revisa el cambio con «janitor obreros copia diff {copia.id}» y crea otra copia."
        )


# ── El cambio ──────────────────────────────────────────────────────────────


def _estados(salida: bytes) -> tuple[tuple[str, str], ...]:
    partes = salida.split(b"\0")
    pares = []
    for estado, ruta in zip(partes[0::2], partes[1::2]):
        if estado:
            pares.append((estado.decode("ascii", errors="replace"), ruta.decode("utf-8", errors="replace")))
    return tuple(pares)


def _huella(ruta: Path) -> str:
    resumen = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def _calcular(copia: Copia, home) -> Entrega:
    registro = _registro_valido(copia)
    git = _Git(home, git_dir=registro, arbol=copia.arbol)
    carpeta = _subcarpeta(copia.ruta, DIFFS, f"La carpeta de parches de la copia {copia.id}")
    indice = copia.ruta / _INDICE
    temporal = carpeta / f".parche-{secrets.token_hex(4)}"
    indice.unlink(missing_ok=True)
    try:
        # Un índice aparte: el de la copia no se toca y los archivos nuevos también cuentan.
        git("read-tree", copia.base, indice=indice)
        git("add", "--all", "--", ".", indice=indice)
        comunes = ("--cached", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames")
        git.a_archivo(temporal, TOPE_DIFF, "diff", *comunes, "--binary", "--full-index", copia.base,
                      "--", indice=indice)
        estados = git("diff", *comunes, "--name-status", "-z", copia.base, "--", indice=indice)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise
    finally:
        indice.unlink(missing_ok=True)
    huella = _huella(temporal)
    ruta = carpeta / f"{huella}.patch"
    if temporal.stat().st_size:
        os.replace(temporal, ruta)
        parche = ruta.read_bytes()
    else:
        temporal.unlink()
        parche = b""
    return Entrega(copia.id, copia.base, huella, _estados(estados), parche, ruta)


def diff(id_copia: str, home=None) -> Entrega:
    """El cambio de la copia respecto a su base, guardado como parche con su huella."""
    home = trabajos._home(home)
    copia = leer(id_copia, home)
    trabajos.reconciliar(home)
    if ocupante(copia, home) is not None:
        raise Rechazo(f"La copia {copia.id} tiene un trabajo en marcha: espera a que termine")
    with _cerrojo(copia):
        return _calcular(copia, home)


# ── Para un envío (lo llama trabajos con el cerrojo de envío tomado) ───────


def para_envio(id_copia: str, home: Path, ajustes) -> Copia:
    """La copia, si existe, está registrada, su ``.git`` intacto y su proyecto autorizado."""
    copia = leer(id_copia, home)
    _enlace_intacto(copia, _registro_valido(copia))
    trabajos._comprobar_autorizada(Path(copia.origen).resolve(), ajustes)
    return copia


def reservar(copia: Copia, programa: str, modo: str, home: Path) -> Entrega | None:
    """Comprueba que nadie trabaja en la copia y la deja preparada para el trabajo nuevo.

    En construcción la copia queda ligada al primer programa que escribe en ella. En
    revisión devuelve el cambio que se va a revisar, para que el encargo lo lleve.
    """
    ocupado = ocupante(copia, home)
    if ocupado is not None:
        raise Rechazo(f"La copia {copia.id} ya tiene un trabajo en marcha ({ocupado.id}): nunca hay dos a la vez")
    if modo == "construccion":
        if copia.programa not in (None, programa):
            raise Rechazo(
                f"En la copia {copia.id} ya construye {copia.programa}: dos obreros nunca escriben "
                "en la misma carpeta. Pide al usuario otra copia."
            )
        if copia.programa is None:
            escribir_json(copia.ruta / DATOS, {**copia.datos, "programa": programa})
        return None
    with _cerrojo(copia):
        entrega = _calcular(copia, home)
    if entrega.vacia:
        raise Rechazo(f"La copia {copia.id} no tiene cambios respecto a su base: no hay nada que revisar")
    if len(entrega.parche) > TOPE_DIFF_REVISION:
        raise Rechazo(
            f"El cambio de la copia ocupa {len(entrega.parche)} bytes y el tope para revisarlo de una "
            f"vez es {TOPE_DIFF_REVISION // 1024} KiB: divídelo en partes más pequeñas"
        )
    return entrega



def desligar(copia: Copia, programa: str, home: Path) -> None:
    """Deshace el ligado que acaba de escribir ``reservar`` en construcción, cuando el envío
    se rechaza después. Solo quita ``programa`` si la copia sigue ligada a ese programa y
    sin trabajo en marcha; quien llama solo lo pide si la copia no tenía programa antes."""
    with _cerrojo(copia):
        actual = _cargar(copia.ruta)
        if actual is None or actual.programa != programa or ocupante(actual, home) is not None:
            return
        datos = dict(actual.datos)
        datos.pop("programa", None)
        escribir_json(actual.ruta / DATOS, datos)

# ── Retirar ────────────────────────────────────────────────────────────────


class _OriginalAMedias(Exception):
    """El contenido ya está entero en ``destino``, pero el original quedó a medio quitar."""

    def __init__(self, origen: Path, destino: Path):
        super().__init__(str(origen))
        self.origen = origen
        self.destino = destino


def _mover(origen: Path, destino: Path) -> None:
    """Mueve una carpeta; entre sistemas de archivos, copia entera y después quita el original.

    Si la copia falla, se quita lo copiado a medias y el original sigue íntegro (OSError).
    Si quitar el original falla, la copia íntegra se queda en ``destino`` (_OriginalAMedias).
    """
    try:
        os.rename(origen, destino)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    try:
        shutil.copytree(origen, destino, symlinks=True)
    except OSError:
        shutil.rmtree(destino, ignore_errors=True)
        raise
    try:
        shutil.rmtree(origen)
    except OSError as exc:
        raise _OriginalAMedias(origen, destino) from exc


def _quitar_si_vacia(carpeta: Path) -> None:
    with contextlib.suppress(OSError):
        carpeta.rmdir()


def retirar(id_copia: str, home=None) -> Retirada:
    """Guarda el cambio como parche y manda la copia (y su registro de Git) a la papelera.

    Primero el registro de Git (que puede estar en otro disco: se copia y después se
    quita) y después la copia (en el mismo disco que la papelera). Si algo falla, lo
    movido vuelve a su sitio y no queda nada a medias. La rama solo se borra si sigue en
    el commit base, es decir, si no guarda nada propio.
    """
    home = trabajos._home(home)
    avisos = []
    with trabajos._cerrojo_envio(trabajos.raiz(home)):
        copia = leer(id_copia, home)
        trabajos.reconciliar(home)
        ocupado = ocupante(copia, home)
        if ocupado is not None:
            raise Rechazo(f"La copia {copia.id} tiene un trabajo en marcha ({ocupado.id}): cancélalo o espera")
        parche = None
        with _cerrojo(copia):
            try:
                registro = _registro_valido(copia)
            except Rechazo as exc:
                registro = None
                avisos.append(str(exc))
            if registro is not None:
                try:
                    entrega = _calcular(copia, home)
                    parche = None if entrega.vacia else entrega.ruta
                except ConfigNoAdmitida as exc:
                    avisos.append(f"{exc} No se guardó el parche: la copia entera va a la papelera.")
        papelera = _subcarpeta(_preparar_raiz(home), PAPELERA, "La papelera de las copias")
        destino = papelera / f"{copia.id}-{int(time.time())}-{secrets.token_hex(3)}"
        destino.mkdir()
        en_papelera = destino / "registro-git"
        try:
            if registro is not None:
                _mover(registro, en_papelera)
        except _OriginalAMedias as exc:
            raise Rechazo(
                f"El registro de Git de la copia se copió entero a {exc.destino}, pero el original "
                f"({exc.origen}) quedó a medio quitar. La copia sigue en su sitio; revisa ese registro."
            ) from exc
        except OSError as exc:
            _quitar_si_vacia(destino)
            raise Rechazo(
                f"No se pudo mover el registro de Git de la copia ({exc.strerror or type(exc).__name__}): "
                "no se cambió nada"
            ) from exc
        try:
            os.rename(copia.ruta, destino / "copia")
        except OSError as exc:
            motivo = exc.strerror or type(exc).__name__
            nota = ""
            if registro is not None:
                try:
                    _mover(en_papelera, registro)
                except _OriginalAMedias as error:
                    nota = f" Quedan restos del registro en {error.origen}."
                except OSError as error:
                    raise Rechazo(
                        f"No se pudo mover la copia a la papelera ({motivo}) ni devolver su registro de "
                        f"Git a su sitio. El registro íntegro está en {en_papelera}; la copia sigue en "
                        f"{copia.ruta}. Devuelve el registro a {registro} a mano."
                    ) from error
            _quitar_si_vacia(destino)
            raise Rechazo(
                f"No se pudo mover la copia a la papelera ({motivo}): no se cambió nada.{nota}"
            ) from exc
        if parche is not None:
            parche = destino / "copia" / DIFFS / parche.name
        rama_borrada = False
        if registro is not None:
            try:
                git = _Git(home, repo=Path(copia.origen))
                # Borrado condicionado: si la rama ya no está en la base, Git se niega y se queda.
                rama_borrada = git.intentar(
                    "update-ref", "-d", f"refs/heads/{copia.rama}", copia.base
                ) is not None
            except Rechazo as exc:
                avisos.append(str(exc))
            if not rama_borrada:
                avisos.append(f"La rama {copia.rama} no se tocó (tiene commits propios, ya no existe o Git no se pudo usar)")
    return Retirada(copia.id, destino, parche, rama_borrada, tuple(avisos))
