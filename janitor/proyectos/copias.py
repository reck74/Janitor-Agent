"""Copias de trabajo de las tareas asignadas a un agente (F8-20).

Una tarea asignada se trabaja en un ``git worktree`` del proyecto, con un commit base fijo
y una rama propia (``janitor-tarea/<id>``), en ``<raíz>/proyectos-trabajos/copias/<id>/arbol``:
fuera de la carpeta del usuario. Es la misma copia que la de los obreros (decisión D2 del
plan ``proyectos.md``) con el mismo Git endurecido de :mod:`janitor.obreros.copias` (sin
hooks, filtros, ``include`` ni red; configuración global y del sistema ignoradas), pero
autorizada por otra vía: la crea Janitor al confirmar la asignación de un proyecto
**adoptado**, no una carpeta autorizada para obreros. Por eso este módulo no pide obreros
activados ni toca su registro.

Lo que deja en el repositorio del usuario: la rama ``janitor-tarea/<id>`` y el registro de
la copia en ``.git/worktrees/``. Su árbol de trabajo no se toca y no se ejecuta ninguno de
sus hooks. Retirar la copia la manda (con su registro de Git) a la papelera de Janitor y
solo borra la rama si sigue en el commit base; con commits propios la rama se queda.
"""

from __future__ import annotations

import os
import secrets
import stat
import time
from dataclasses import dataclass
from pathlib import Path

from janitor.obreros import copias as _oc
from janitor.obreros.registro import ahora, es_id, escribir_json, leer_json
from janitor.obreros.trabajos import Rechazo
from janitor.proyectos import archivos

CARPETA = "copias"
PREFIJO_RAMA = "janitor-tarea/"
_RAZON = "Copia de trabajo de Janitor (tarea de proyecto)"

Entrega = _oc.Entrega


class SinGit(ValueError):
    """El proyecto no es un repositorio Git (o no es su raíz): no se le puede asignar trabajo."""


class CopiaInvalida(ValueError):
    """La copia no existe, está dañada o no se puede usar; el mensaje dice por qué."""


@dataclass(frozen=True)
class Plan:
    id: str
    origen: str
    base: str
    rama: str
    arbol: str


class _Git(_oc._Git):
    """El Git endurecido de las copias de obreros, con su carpeta vacía en el sitio de las
    tareas: el constructor de la clase base la pondría dentro de la carpeta de obreros."""

    def __init__(self, vacia: Path, *, repo: Path | None = None, git_dir: Path | None = None,
                 arbol: Path | None = None):
        self._exe = _oc._ejecutable_git()
        self._entorno = _oc.entorno_git(vacia)
        self._lugar = (
            ["--git-dir", str(git_dir), "--work-tree", str(arbol)] if git_dir is not None
            else ["-C", str(repo)]
        )
        self._cwd = str(arbol) if arbol is not None else None
        self._opciones = _oc._fijas(vacia)
        self._opciones = self._opciones + self._revisar_configuracion() + _oc._barrera_hooks()


# ── Rutas ──────────────────────────────────────────────────────────────────


def raiz(base: Path) -> Path:
    """``base`` es la carpeta de trabajos de tareas (``ejecucion.raiz``)."""
    return Path(base) / CARPETA


def _ruta(id_copia: str, base: Path) -> Path:
    if not es_id(id_copia):
        raise CopiaInvalida(f"Identificador de copia no válido: «{id_copia}»")
    return raiz(base) / id_copia


def _carpeta_propia(ruta: Path, que: str) -> Path:
    ruta.mkdir(parents=True, exist_ok=True)
    if not archivos.es_carpeta_propia(ruta):
        raise CopiaInvalida(f"{que} ({ruta}) no es una carpeta propia: es un enlace")
    return ruta


def _vacia(base: Path) -> Path:
    ruta = _carpeta_propia(Path(base) / ".git-vacia", "La carpeta vacía de Git")
    if any(ruta.iterdir()):
        raise CopiaInvalida(f"{ruta} debería estar vacía y no lo está: revísala antes de seguir")
    return ruta


def _git(base: Path, **lugar) -> _Git:
    try:
        return _Git(_vacia(base), **lugar)
    except Rechazo as exc:
        raise CopiaInvalida(str(exc)) from exc


def _correr(git: _Git, *args: str, **opciones) -> bytes:
    try:
        return git(*args, **opciones)
    except Rechazo as exc:
        raise CopiaInvalida(str(exc)) from exc


# ── Plan y creación ────────────────────────────────────────────────────────


def _repo(proyecto: Path, base: Path) -> _Git:
    """El Git del proyecto, si ``proyecto`` es la raíz de un repositorio."""
    if not (Path(proyecto) / ".git").exists():
        raise SinGit("Este proyecto no es un repositorio Git: a un agente solo se le asigna trabajo en una copia "
                     "de Git, y sin Git no la hay. Inicializa el repositorio (git init y un primer commit) y vuelve.")
    git = _git(base, repo=Path(proyecto))
    toplevel = git.intentar("rev-parse", "--show-toplevel")
    if toplevel is None or not _oc.trabajos._misma(Path(_oc._texto(toplevel)), Path(proyecto)):
        raise SinGit("La carpeta del proyecto no es la raíz de su repositorio Git: no se le puede asignar trabajo")
    return git


def _base(git: _Git) -> str:
    sha = git.intentar("rev-parse", "--verify", "--quiet", "--end-of-options", "HEAD^{commit}")
    sha = _oc._texto(sha) if sha is not None else ""
    if not _oc._COMMIT.fullmatch(sha):
        raise SinGit("El repositorio del proyecto no tiene ningún commit todavía: haz el primero y vuelve")
    return sha


def planear(proyecto: Path, id_copia: str, base: Path) -> Plan:
    """Qué copia se crearía, sin crear nada. Lee el repositorio con el Git endurecido."""
    real = Path(proyecto)
    sha = _base(_repo(real, base))
    if not es_id(id_copia):
        raise CopiaInvalida(f"Identificador de copia no válido: «{id_copia}»")
    return Plan(id=id_copia, origen=str(real), base=sha, rama=PREFIJO_RAMA + id_copia,
                arbol=str(raiz(base) / id_copia / _oc.ARBOL))


def crear(plan: Plan, base: Path) -> "_oc.Copia":
    """Crea la copia del ``plan`` que el usuario confirmó; vuelve a comprobar el commit base.

    Sin checkout: los archivos se escriben después con Git configurado en el contexto de la
    copia (su registro y su rama), como en las copias de obreros.
    """
    real = Path(plan.origen)
    git = _repo(real, base)
    if _base(git) != plan.base or plan.rama != PREFIJO_RAMA + plan.id:
        raise CopiaInvalida("El proyecto cambió de commit desde que se enseñó el plan: vuelve a pedirlo")
    ruta = _ruta(plan.id, base)
    _carpeta_propia(raiz(base), "La carpeta de las copias de tareas")
    try:
        ruta.mkdir()
    except FileExistsError:
        raise CopiaInvalida("Ya existe una copia con ese identificador: vuelve a pedir el plan") from None
    arbol = ruta / _oc.ARBOL
    try:
        _correr(git, "worktree", "add", "--no-checkout", "--lock", "--reason", _RAZON,
                "-b", plan.rama, str(arbol), plan.base)
    except CopiaInvalida:
        if not arbol.exists():
            ruta.rmdir()  # solo la carpeta vacía que se acaba de crear
        raise
    try:
        registro = _oc._registro_de(arbol, real, git)
    except Rechazo as exc:
        raise CopiaInvalida(str(exc)) from exc
    escribir_json(ruta / _oc.DATOS, {
        "id": plan.id, "origen": plan.origen, "base": plan.base, "rama": plan.rama,
        "registro": str(registro), "creada": ahora(),
    })
    _correr(_git(base, git_dir=registro, arbol=arbol), "read-tree", "--reset", "-u", "HEAD")
    return leer(plan.id, base)


# ── Leer ───────────────────────────────────────────────────────────────────


def leer(id_copia: str, base: Path) -> "_oc.Copia":
    ruta = _ruta(id_copia, base)
    datos = leer_json(ruta / _oc.DATOS) if archivos.es_carpeta_propia(ruta) else None
    if (
        datos is None
        or datos.get("id") != ruta.name
        or not isinstance(datos.get("origen"), str)
        or not isinstance(datos.get("base"), str)
        or not _oc._COMMIT.fullmatch(datos["base"])
        or datos.get("rama") != PREFIJO_RAMA + ruta.name
        or not isinstance(datos.get("registro"), str)
    ):
        raise CopiaInvalida(f"La copia {id_copia} ya no existe o su registro está dañado")
    return _oc.Copia(id=ruta.name, ruta=ruta, datos=datos)


def existe(id_copia: str, base: Path) -> bool:
    try:
        leer(id_copia, base)
    except CopiaInvalida:
        return False
    return True


# ── El cambio ──────────────────────────────────────────────────────────────


def diff(id_copia: str, base: Path) -> Entrega:
    """El cambio de la copia respecto a su base (incluidos archivos nuevos y commits en su
    rama), como parche con su huella. Solo lee la copia: no la cambia ni toca el proyecto.

    Quien llama comprueba antes que ningún trabajo está escribiendo en ella.
    """
    copia = leer(id_copia, base)
    try:
        registro = _oc._registro_valido(copia)
        _oc._enlace_intacto(copia, registro)
    except Rechazo as exc:
        raise CopiaInvalida(str(exc)) from exc
    git = _git(base, git_dir=registro, arbol=copia.arbol)
    carpeta = _carpeta_propia(copia.ruta / _oc.DIFFS, f"La carpeta de parches de la copia {copia.id}")
    indice = copia.ruta / _oc._INDICE
    temporal = carpeta / f".parche-{secrets.token_hex(4)}"
    indice.unlink(missing_ok=True)
    try:
        # Un índice aparte: el de la copia no se toca y los archivos nuevos también cuentan,
        # salvo lo que tampoco entra en el commit (decidido antes de añadir: sin objetos de más).
        _correr(git, "read-tree", copia.base, indice=indice)
        lista, _, _ = _lista_de_fuera(git, copia, indice)
        _correr(git, "add", "--all", f"--pathspec-from-file={lista}", "--pathspec-file-nul", indice=indice)
        comunes = ("--cached", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames")
        try:
            git.a_archivo(temporal, _oc.TOPE_DIFF, "diff", *comunes, "--binary", "--full-index", copia.base,
                          "--", indice=indice)
        except Rechazo as exc:
            raise CopiaInvalida(str(exc)) from exc
        estados = _correr(git, "diff", *comunes, "--name-status", "-z", copia.base, "--", indice=indice)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise
    finally:
        indice.unlink(missing_ok=True)
        (copia.ruta / _LISTA_FUERA).unlink(missing_ok=True)
    huella = _oc._huella(temporal)
    ruta = carpeta / f"{huella}.patch"
    if temporal.stat().st_size:
        os.replace(temporal, ruta)
        parche = ruta.read_bytes()
    else:
        temporal.unlink()
        parche = b""
    return Entrega(copia.id, copia.base, huella, _oc._estados(estados), parche, ruta)


# ── Guardar el cambio en la rama ───────────────────────────────────────────

# Un archivo más grande que esto no entra en el commit de Janitor: se queda en la copia y se
# dice cuál. Los ignorados por el ``.gitignore`` del proyecto tampoco entran (como en un
# ``git add --all`` normal); los binarios sí, como cualquier otro archivo.
TOPE_ARCHIVO = 50 * 1024 * 1024
IDENTIDAD = ("Janitor", "janitor@janitor.invalid")


@dataclass(frozen=True)
class Guardado:
    commit: str | None  # el commit que hizo Janitor ahora; None si no había nada nuevo
    punta: str | None  # dónde queda la rama (None si ya no existe)
    omitidos: tuple[str, ...]  # archivos demasiado grandes, fuera del commit
    aviso: str


def _identidad() -> list[str]:
    nombre, correo = IDENTIDAD
    # Fija: ni la del usuario (su configuración global no se lee) ni la del repositorio.
    return ["-c", f"user.name={nombre}", "-c", f"user.email={correo}", "-c", "user.useConfigOnly=false",
            "-c", "commit.gpgSign=false", "-c", "i18n.commitEncoding=UTF-8"]


def _fuera_del_commit(git: _Git, arbol: Path, indice: Path) -> tuple[list[str], list[str]]:
    """Lo que no entra en el commit, decidido con ``stat`` **antes** de añadir nada (ningún
    objeto se escribe en el ``.git`` del usuario por ello): archivos nuevos o cambiados de más de
    ``TOPE_ARCHIVO`` y carpetas con su propio repositorio Git (Git las guardaría como un enlace
    sin contenido). ``indice`` es el de la punta; refrescarlo solo lee los archivos."""
    _correr(git, "update-index", "-q", "--refresh", indice=indice)
    nuevos = _correr(git, "ls-files", "-z", "--others", "--exclude-standard", indice=indice)
    cambiados = _correr(git, "diff-files", "-z", "--name-only", "--no-renames", indice=indice)
    grandes, anidados = [], []
    for crudo in sorted(set(nuevos.split(b"\0")) | set(cambiados.split(b"\0"))):
        if not crudo:
            continue
        ruta = crudo.decode("utf-8", errors="surrogateescape")
        if ruta.endswith("/"):  # así lista Git un repositorio anidado que no sigue
            anidados.append(ruta.rstrip("/"))
            continue
        try:
            datos = os.lstat(arbol / ruta)
        except OSError:
            continue  # borrado: no ocupa
        if stat.S_ISDIR(datos.st_mode):
            # Un archivo de la base que ahora es carpeta (``diff-files`` lo lista sin barra), o un
            # submódulo de la base: solo con su propio ``.git`` es un repositorio anidado; si no,
            # sus archivos ya salen uno a uno en ``ls-files --others`` y entran.
            if os.path.lexists(arbol / ruta / ".git"):
                anidados.append(ruta)
        elif datos.st_size > TOPE_ARCHIVO:
            grandes.append(ruta)
    return grandes, anidados


_LISTA_FUERA = ".fuera-del-commit"


def _lista_de_fuera(git: _Git, copia, indice: Path) -> tuple[Path, list[str], list[str]]:
    """La lista de rutas para ``git add --pathspec-from-file``: todo menos lo que no entra.
    Devuelve su ruta (en la carpeta de la copia; quien llama la borra) y lo que se dejó fuera."""
    grandes, anidados = _fuera_del_commit(git, copia.arbol, indice)
    lista = copia.ruta / _LISTA_FUERA
    lista.write_bytes(b".\0" + b"".join(b":(exclude,literal)" + r.encode("utf-8", errors="surrogateescape") + b"\0"
                                         for r in (*grandes, *anidados)))
    return lista, grandes, anidados


def _aviso_fuera(grandes: list[str], anidados: list[str]) -> str:
    def lista(rutas):
        return ", ".join(rutas[:5]) + ("…" if len(rutas) > 5 else "")

    partes = []
    if grandes:
        partes.append(f"{len(grandes)} archivo(s) de más de {TOPE_ARCHIVO // (1024 * 1024)} MiB no entraron en el commit "
                      f"y se quedan solo en la copia: {lista(grandes)}.")
    if anidados:
        partes.append(f"{len(anidados)} carpeta(s) con su propio repositorio Git no entraron en el commit (Git las "
                      f"guardaría como un enlace sin contenido) y se quedan solo en la copia: {lista(anidados)}.")
    return " ".join(partes)


def guardar(id_copia: str, base: Path, mensaje: str) -> Guardado:
    """Guarda todo lo que hay en el árbol de la copia en un commit de Janitor sobre la rama de
    la copia, y solo en ella. Se conservan los commits que el agente hiciera.

    Con el Git endurecido (sin hooks, sin configuración global ni del sistema), identidad fija
    de Janitor sin firma, un índice aparte y ``update-ref`` condicionado a la punta leída: si
    la rama se movió entre medias, no se pisa. Lo ignorado por ``.gitignore``, los archivos de
    más de ``TOPE_ARCHIVO`` y los repositorios anidados no entran (lo dice el aviso). Quien
    llama se asegura de que el agente ya no escribe en la copia.
    """
    copia = leer(id_copia, base)
    try:
        registro = _oc._registro_valido(copia)
        _oc._enlace_intacto(copia, registro)
    except Rechazo as exc:
        raise CopiaInvalida(str(exc)) from exc
    git = _git(base, git_dir=registro, arbol=copia.arbol)
    ref = f"refs/heads/{copia.rama}"
    crudo = git.intentar("rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    punta = _oc._texto(crudo) if crudo is not None else ""
    if not _oc._COMMIT.fullmatch(punta):
        return Guardado(None, None, (), f"La rama {copia.rama} ya no existe: el cambio se queda solo en la copia, "
                                         "sin commit.")
    indice = copia.ruta / f".indice-guardar-{secrets.token_hex(4)}"
    try:
        _correr(git, "read-tree", punta, indice=indice)
        lista, grandes, anidados = _lista_de_fuera(git, copia, indice)
        _correr(git, "add", "--all", f"--pathspec-from-file={lista}", "--pathspec-file-nul", indice=indice)
        arbol_git = _oc._texto(_correr(git, "write-tree", indice=indice))
    finally:
        indice.unlink(missing_ok=True)
        (copia.ruta / _LISTA_FUERA).unlink(missing_ok=True)
    omitidos = (*grandes, *anidados)
    aviso = _aviso_fuera(grandes, anidados)
    if arbol_git == _oc._texto(_correr(git, "rev-parse", f"{punta}^{{tree}}")):
        return Guardado(None, punta, omitidos, aviso)
    nuevo = _oc._texto(_correr(git, *_identidad(), "commit-tree", "--no-gpg-sign", arbol_git, "-p", punta,
                               "-m", mensaje))
    if not _oc._COMMIT.fullmatch(nuevo):
        raise CopiaInvalida("Git no devolvió el commit del cambio")
    _correr(git, "update-ref", "-m", "janitor: guardar el cambio de la tarea", ref, nuevo, punta)
    # Si la copia sigue en su rama, su índice pasa a reflejar el commit (los archivos no se tocan).
    cabeza = git.intentar("symbolic-ref", "--quiet", "HEAD")
    if cabeza is not None and _oc._texto(cabeza) == ref:
        _correr(git, "read-tree", nuevo)
    return Guardado(nuevo, nuevo, omitidos, aviso)


def diff_rama(origen: str, base_commit: str, rama: str, base: Path, destino: Path) -> Entrega:
    """El cambio de la rama de una tarea respecto a su commit base, leído del repositorio del
    proyecto (la copia puede estar ya en la papelera). Lo deja en ``destino``; no cambia nada."""
    if not _oc._COMMIT.fullmatch(base_commit or "") or not isinstance(rama, str) or not rama.startswith(PREFIJO_RAMA):
        raise CopiaInvalida("El trabajo no tiene una rama de Janitor válida")
    git = _repo(Path(origen), base)
    ref = f"refs/heads/{rama}"
    crudo = git.intentar("rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    punta = _oc._texto(crudo) if crudo is not None else ""
    if not _oc._COMMIT.fullmatch(punta):
        raise CopiaInvalida(f"La rama {rama} ya no está en el repositorio del proyecto")
    temporal = destino.parent / f".parche-{secrets.token_hex(4)}"
    comunes = ("--no-color", "--no-ext-diff", "--no-textconv", "--no-renames")
    try:
        try:
            git.a_archivo(temporal, _oc.TOPE_DIFF, "diff", *comunes, "--binary", "--full-index", base_commit, punta,
                          "--")
        except Rechazo as exc:
            raise CopiaInvalida(str(exc)) from exc
        estados = _correr(git, "diff", *comunes, "--name-status", "-z", base_commit, punta, "--")
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise
    huella = _oc._huella(temporal)
    os.replace(temporal, destino)
    return Entrega(Path(destino).parent.name, base_commit, huella, _oc._estados(estados), destino.read_bytes(),
                   destino)


def commits_propios(origen: str, base_commit: str, rama: str, base: Path) -> bool | None:
    """Si la rama tiene commits sobre su base; None si no se puede saber."""
    try:
        git = _repo(Path(origen), base)
    except (CopiaInvalida, SinGit):
        return None
    crudo = git.intentar("rev-parse", "--verify", "--quiet", "--end-of-options", f"refs/heads/{rama}^{{commit}}")
    return None if crudo is None else _oc._texto(crudo) != base_commit


# ── Retirar ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Retirada:
    copia: str
    papelera: Path
    parche: Path | None
    rama: str
    rama_borrada: bool
    avisos: tuple[str, ...]


def retirar(id_copia: str, base: Path) -> Retirada:
    """Guarda el cambio como parche y manda la copia y su registro de Git a la papelera
    (``<carpeta de copias>/.papelera/``). Nada se borra del disco. La rama solo se quita si
    sigue en el commit base (no guarda nada propio); si no, se queda en el repositorio.

    Quien llama comprueba antes que ningún trabajo está escribiendo en ella.
    """
    copia = leer(id_copia, base)
    avisos: list[str] = []
    parche = None
    try:
        registro = _oc._registro_valido(copia)
    except Rechazo as exc:
        registro = None
        avisos.append(str(exc))
    if registro is not None:
        try:
            entrega = diff(id_copia, base)
            parche = None if entrega.vacia else entrega.ruta
        except CopiaInvalida as exc:
            avisos.append(f"{exc}. No se guardó el parche: la copia entera va a la papelera.")
    papelera = _carpeta_propia(raiz(base) / _oc.PAPELERA, "La papelera de las copias de tareas")
    destino = papelera / f"{copia.id}-{int(time.time())}-{secrets.token_hex(3)}"
    destino.mkdir()
    en_papelera = destino / "registro-git"
    try:
        if registro is not None:
            _oc._mover(registro, en_papelera)
    except _oc._OriginalAMedias as exc:
        raise CopiaInvalida(
            f"El registro de Git de la copia se copió entero a {exc.destino}, pero el original ({exc.origen}) "
            "quedó a medio quitar. La copia sigue en su sitio; revisa ese registro."
        ) from exc
    except OSError as exc:
        _oc._quitar_si_vacia(destino)
        raise CopiaInvalida(
            f"No se pudo mover el registro de Git de la copia ({exc.strerror or type(exc).__name__}): no se cambió nada"
        ) from exc
    try:
        os.rename(copia.ruta, destino / "copia")
    except OSError as exc:
        motivo = exc.strerror or type(exc).__name__
        if registro is not None:
            try:
                _oc._mover(en_papelera, registro)
            except OSError as error:
                raise CopiaInvalida(
                    f"No se pudo mover la copia a la papelera ({motivo}) ni devolver su registro de Git a su "
                    f"sitio. El registro íntegro está en {en_papelera}; devuélvelo a {registro} a mano."
                ) from error
        _oc._quitar_si_vacia(destino)
        raise CopiaInvalida(f"No se pudo mover la copia a la papelera ({motivo}): no se cambió nada") from exc
    if parche is not None:
        parche = destino / "copia" / _oc.DIFFS / parche.name
    rama_borrada = False
    if registro is not None:
        try:
            git = _git(base, repo=Path(copia.origen))
            # Borrado condicionado: si la rama ya no está en la base, Git se niega y se queda.
            rama_borrada = git.intentar("update-ref", "-d", f"refs/heads/{copia.rama}", copia.base) is not None
        except CopiaInvalida as exc:
            avisos.append(str(exc))
    if not rama_borrada:
        avisos.append(f"La rama {copia.rama} se queda en el repositorio del proyecto (tiene commits propios, ya no "
                      "existe o Git no se pudo usar). Bórrala tú cuando ya no la quieras.")
    return Retirada(copia.id, destino, parche, copia.rama, rama_borrada, tuple(avisos))
