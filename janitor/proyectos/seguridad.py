"""Lo que el motor hará con los comandos peligrosos de un agente al que se asigna una tarea (F8-20).

El agente trabaja sin nadie delante (``janitor -p <agente> chat --query-file …``, una sesión
de una sola consulta). Así decide el motor un comando de terminal (``approval/gate.py``,
``check_all_command_guards``), en este orden:

1. Un backend aislado (docker sin carpetas del equipo, modal, singularity, daytona, vercel o
   uno de plugin que lo declare) se salta las guardias; ``ssh`` corre los comandos en otra
   máquina. Janitor exige ``local``: es el único en el que el agente trabaja de verdad en la copia.
2. Suelos que nada salta: órdenes catastróficas (``hardline``) y las reglas
   ``approvals.deny`` del usuario.
3. **Modo yolo** (``HERMES_YOLO_MODE`` verdadero al arrancar el proceso, o ``/yolo`` en una
   sesión del gateway) o ``approvals.mode: off``: todo se aprueba.
4. ``command_allowlist``: un comando que coincide (texto exacto o patrón) se aprueba.
5. Sin nadie que conteste, una sesión de una sola consulta aplica ``approvals.single_query_mode``:
   ``deny`` (lo de fábrica) bloquea todo comando que el detector marque como peligroso, y el
   escáner de contenido si está; ``approve``/``off``/``allow``/``yes`` lo aprueba. El modo
   ``smart`` **no** interviene aquí: ese paso va antes. ``execute_code`` se bloquea entero.

**Esto es un aviso temprano, no la garantía.** Al pedir el plan (y otra vez al confirmar) Janitor
lee archivos, sin lanzar nada, para decir pronto y con claridad qué impide asignar. La garantía
es la comprobación del estado efectivo en el arranque (:mod:`janitor.proyectos.arranque`), en el
proceso del agente, con los cargadores y las funciones del propio motor. Las vías que se miran
aquí (las enumera ``tests/janitor/test_janitor_proyectos_ejecucion.py``, tabla ``VIAS``):

- *Variables de un ``.env``.* En cualquier ``.env`` que el motor carga para el perfil (el del
  perfil, su ``.op.env``, el de la instalación del motor y el gestionado), leído con la misma
  decodificación que el motor (:func:`texto_como_el_motor`: UTF-16 con o sin BOM, NUL, latin-1),
  rechazan, sin distinguir mayúsculas, las variables de ``_RECHAZADAS`` (ubicación del home y de
  la configuración, aprobaciones, hooks, contexto e identidad de la sesión, carpeta de la
  terminal) y ``TERMINAL_ENV`` con un valor que no sea ``local``. Las demás ``TERMINAL_*`` (las
  del ``.env.example`` que copia el instalador, entre otras) solo cambian tiempos o ajustes de
  backends que no son el local, y pasan.
- *Backend de la terminal.* ``terminal.backend`` y su alias heredado ``terminal.env_type`` de
  ``config.yaml`` (``hermes_cli/cli_config_load.py``: ``backend`` gana; sin él, ``env_type``),
  ``TERMINAL_ENV`` y la capa gestionada. Falla cerrado: cada valor presente tiene que ser
  exactamente ``local``; cualquier otro, o una referencia ``${…}``, rechaza.
- *Carpeta de la terminal.* Con backend local el motor la fija a la carpeta del proceso (la
  copia). Se rechaza ``terminal.cwd`` con una ruta (solo valen ``.``, ``auto``, ``cwd`` o vacío).
- *Modo de aprobaciones.* ``approvals.mode`` (``off`` o ``false`` rechazan; un valor que el motor
  no conoce lo toma como ``manual``), ``approvals.single_query_mode`` (lo que el motor toma por
  «aprobar» rechaza), ``${…}`` en cualquier clave de ``approvals`` o ``terminal``, ``approvals`` que no es un
  bloque, la capa gestionada (``apply_managed_overlay``); fuentes externas de secretos
  (``secrets:`` con ``enabled: true``: pueden inyectar cualquier variable y Janitor no las consulta).
- *El entorno del backend.* No llega al agente: :func:`janitor.proyectos.ejecucion._entorno` solo
  deja pasar una lista cerrada de ``HERMES_*`` y ningún ``TERMINAL_*``. Por eso
  ``approvals.cron_mode`` y ``approvals.unattended_mode`` no aplican al trabajo y no se miran.
- *Lo que no se puede leer.* Un ``.env`` o ``config.yaml`` que existe y no se puede leer, un
  ``config.yaml`` que no es YAML válido o que falta, o un ámbito gestionado que no se puede
  resolver: rechaza («no se puede comprobar»). ``config.yaml`` no tiene claves que incluyan otro
  archivo ni que cambien el home (``include``/``extends`` no existen en el motor).

Lo que **no** garantiza: el detector solo mira la herramienta ``terminal``. Un comando que no
marca se ejecuta (``rm`` de un archivo, ``mv``, ``git push``, un guion que el propio agente
escriba y lance con ``python3``…); ``write_file``/``patch`` escriben donde el agente quiera
salvo en su configuración (el motor la protege; solo un guion propio podría cambiarla a mitad de
trabajo); las herramientas de servidores MCP y de plugins no pasan por el detector, y el código de
un plugin propio puede deshacer la denegación (se avisa si el perfil tiene); ``command_allowlist`` aprueba lo
que liste (se avisa). La copia es la carpeta de trabajo del agente, no una jaula.
"""

from __future__ import annotations

import codecs
import copy
import io
from dataclasses import dataclass
from pathlib import Path

import hermes_yaml as yaml

# Lo que el motor toma como «aprobar» en ``approvals.single_query_mode``
# (``approval/context.py::_binary_approval_mode``).
_APRUEBA_SIN_USUARIO = frozenset({"approve", "off", "allow", "yes"})
_LOCAL = "local"
# Valores de ``terminal.cwd`` que no fijan carpeta (``hermes_cli/cli_config_load.py::_CWD_PLACEHOLDERS``).
_CWD_SIN_FIJAR = frozenset({"", ".", "auto", "cwd"})
# Aviso temprano: variables de un ``.env`` que cambian dónde está el home o la configuración, cómo
# se aprueban los comandos, los hooks, la terminal o la identidad de la sesión. Se comparan sin
# mayúsculas (en Windows ``os.environ`` no las distingue). No es la garantía: la garantía es la
# comprobación del estado efectivo en el arranque (:mod:`janitor.proyectos.arranque`).
_RECHAZADAS = frozenset({
    # Ubicación del home y de la configuración (``hermes_cli/config.py``, lista del escritor de .env).
    "HERMES_HOME", "HERMES_PROFILE", "HERMES_CONFIG", "HERMES_CONFIG_PATH", "HERMES_ENV", "HERMES_ENV_PATH",
    "HERMES_IGNORE_USER_CONFIG", "HERMES_MANAGED_DIR", "HERMES_MANAGED",
    # Aprobaciones, hooks y contexto de la sesión (``approval/*.py``, ``agent/shell_hooks.py``).
    "HERMES_YOLO_MODE", "HERMES_ACCEPT_HOOKS", "HERMES_EXEC_ASK", "HERMES_INTERACTIVE", "HERMES_GATEWAY_SESSION",
    "HERMES_CRON_SESSION", "HERMES_SINGLE_QUERY_SESSION", "HERMES_SESSION_KEY", "HERMES_SESSION_PLATFORM",
    "_HERMES_GATEWAY", "HERMES_ENABLE_PROJECT_PLUGINS",
    # Carpeta de la terminal (con backend local el motor la fija a la copia; esta la desviaría).
    "TERMINAL_CWD",
})
# Del grupo del motor de ubicación y política, las que no tocan nada de lo anterior y pasan:
# ``HERMES_REDACT_SECRETS`` (solo oculta secretos en registros), ``HERMES_OPTIONAL_MCPS`` (catálogo
# de MCP que se pueden instalar, no los que corren) y ``HERMES_COPILOT_ACP_*`` (el ejecutable de un
# proveedor concreto). ``HERMES_INSTALL_STATE_DIR`` y ``HERMES_POOL_CLAIM_SECRET`` son del arranque
# (``hermes_constants.LAUNCH_ONLY_ENV_KEYS``): el motor no las toma de ningún ``.env``. Una prueba
# compara esta división con la lista del propio motor.
INOCUAS_DEL_MOTOR = frozenset({"HERMES_REDACT_SECRETS", "HERMES_OPTIONAL_MCPS", "HERMES_COPILOT_ACP_COMMAND",
                               "HERMES_COPILOT_ACP_ARGS", "HERMES_INSTALL_STATE_DIR", "HERMES_POOL_CLAIM_SECRET"})
# El resto de ``TERMINAL_*`` (``TERMINAL_TIMEOUT``, ``TERMINAL_LIFETIME_SECONDS``, ``TERMINAL_MODAL_IMAGE``,
# ``TERMINAL_DOCKER_*``…, varias activas en el ``.env.example`` que copia el instalador) solo cambian
# tiempos o ajustes de backends que no son el local: con backend local no deciden nada de lo de arriba.


def rechazada(nombre: str, valor: str | None) -> bool:
    """Si una variable de un ``.env`` impide asignar (sin distinguir mayúsculas)."""
    clave = nombre.upper()
    if clave == "TERMINAL_ENV":
        return (valor or "") != _LOCAL
    return clave in _RECHAZADAS


class Inseguro(ValueError):
    """El agente no denegaría los comandos peligrosos en segundo plano, o no trabajaría en la copia."""


@dataclass(frozen=True)
class Aprobaciones:
    modo: str  # manual | smart (off se rechaza)
    permitidos: tuple[str, ...]  # command_allowlist: se ejecutan sin preguntar
    mcp: tuple[str, ...] = ()  # servidores MCP del perfil: sus herramientas no pasan por el detector
    plugins: tuple[str, ...] = ()  # plugins propios del perfil (además del de Janitor): ídem


def _orden_config(agente: str) -> str:
    return "janitor config set" if agente == "default" else f"janitor -p {agente} config set"


def _no_se_puede(ruta, exc: BaseException) -> Inseguro:
    motivo = getattr(exc, "strerror", None) or type(exc).__name__
    return Inseguro(f"No se puede comprobar {ruta} ({motivo}): sin leerlo no se sabe si el agente denegaría los "
                    "comandos peligrosos. Revisa ese archivo y sus permisos, y vuelve.")


def texto_como_el_motor(crudo: bytes, *, saneado: bool) -> str:
    """El texto que el motor analiza de un ``.env`` con estos bytes.

    ``saneado``: el motor lo pasa antes por ``hermes_cli/env_loader.py::_sanitize_env_file_if_needed``
    (el ``.env`` del perfil, el de la instalación y el gestionado; no ``.op.env``), que convierte
    UTF-16 con BOM a UTF-8, quita los NUL (así se lee también un UTF-16 sin BOM) y **reescribe el
    archivo**; por eso aquí se repite su decodificación sobre los bytes, sin escribir nada. Después,
    ``_load_dotenv_with_fallback`` decodifica UTF-8 (con BOM) y, si falla, latin-1. Una prueba
    compara esta función con el motor sobre UTF-8, UTF-8 con BOM, UTF-16 LE/BE con y sin BOM y NUL.
    """
    if saneado and not crudo.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        original = None
        forzar = False
        if crudo.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            try:
                with io.TextIOWrapper(io.BytesIO(crudo), encoding="utf-16", newline=None) as f:
                    original = f.readlines()
                forzar = True
            except UnicodeDecodeError:
                original = None
        else:
            with io.TextIOWrapper(io.BytesIO(crudo), encoding="utf-8-sig", errors="replace", newline=None) as f:
                original = f.readlines()
            if original and original[0].startswith("\ufffd"):
                original = None
        if original is not None:
            from hermes_cli.config import _sanitize_env_lines

            saneadas = _sanitize_env_lines([linea.replace("\x00", "") for linea in original])
            if saneadas != original or forzar:
                return "".join(saneadas)  # lo que el motor deja escrito y luego lee
    try:
        return crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return crudo.removeprefix(codecs.BOM_UTF8).decode("latin-1")


def _leer_env(ruta: Path, *, saneado: bool) -> dict[str, str | None]:
    """Las variables de un ``.env`` con la decodificación y el analizador del motor (sin reescribirlo)."""
    try:
        crudo = ruta.read_bytes()
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise _no_se_puede(ruta, exc) from exc
    from dotenv.main import DotEnv

    texto = texto_como_el_motor(crudo, saneado=saneado)
    return {nombre: valor for nombre, valor in DotEnv(dotenv_path=None, stream=io.StringIO(texto), interpolate=False).parse()}


def leer_config(home: Path) -> dict:
    """``config.yaml`` del agente, sin tragarse errores: lo que no se lee no se da por bueno."""
    ruta = home / "config.yaml"
    try:
        texto = ruta.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _no_se_puede(ruta, exc) from exc
    try:
        datos = yaml.safe_load(texto)
    except yaml.YAMLError as exc:
        raise Inseguro(f"No se puede comprobar {ruta}: no es YAML válido. Corrígelo y vuelve.") from exc
    if datos is None:
        return {}
    if not isinstance(datos, dict):
        raise Inseguro(f"No se puede comprobar {ruta}: no es un bloque de claves. Corrígelo y vuelve.")
    return datos


def archivos_env(home: Path) -> list[tuple[Path, bool]]:
    """Los ``.env`` que el motor carga al arrancar el proceso del agente, en su orden, y si los
    sanea antes (``hermes_cli/env_loader.py::load_hermes_dotenv``: todos menos ``.op.env``)."""
    rutas = [(home / ".env", True), (home / ".op.env", False)]
    from hermes_cli import _startup_fast

    rutas.append((Path(_startup_fast.project_root_str()) / ".env", True))
    from hermes_cli import managed_scope

    try:
        gestionada = managed_scope.get_managed_dir()
    except Exception as exc:  # health: allow BLE001 -- sin saber cuál es, no se puede leer
        raise _no_se_puede("el ámbito gestionado (HERMES_MANAGED_DIR)", exc) from exc
    if gestionada is not None:
        rutas.append((gestionada / ".env", True))
    return rutas


def _rechazadas_en_los_env(home: Path) -> list[tuple[Path, str, str]]:
    """Las variables de los ``.env`` que se cargan que impiden asignar (:func:`rechazada`)."""
    vistas = []
    for ruta, saneado in archivos_env(home):
        for nombre, valor in _leer_env(ruta, saneado=saneado).items():
            if rechazada(nombre, valor):
                vistas.append((ruta, nombre, str(valor or "")))
    return vistas


def _bloque(cfg: dict, nombre: str, agente: str, orden: str, ejemplo: str) -> dict:
    valor = cfg.get(nombre)
    if valor is None:
        return {}
    if not isinstance(valor, dict):
        raise Inseguro(f"La sección {nombre} de «{agente}» no es un bloque con claves. Déjala, por ejemplo, con "
                       f"«{orden} {ejemplo}» y vuelve.")
    return valor


def _no_local(agente: str, valor, orden: str) -> Inseguro:
    return Inseguro(
        f"La terminal de «{agente}» no es local ({valor}): sus comandos correrían en otra máquina o en un "
        "contenedor, no en la copia de trabajo, y las aprobaciones cambian. Asigna la tarea a un agente con "
        f"terminal local («{orden} terminal.backend local»)."
    )


def _nombres(valor) -> list[str]:
    if isinstance(valor, dict):
        return [str(k) for k in valor]
    if isinstance(valor, list):
        return [str(v) for v in valor if isinstance(v, (str, int, float))]
    return []


def _extensiones(cfg: dict, home: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Servidores MCP y plugins propios del perfil, para avisar en el plan: sus herramientas
    corren sin pasar por el detector de comandos peligrosos, que solo mira la terminal."""
    mcp = _nombres(cfg.get("mcp_servers"))
    bloque = cfg.get("plugins") if isinstance(cfg.get("plugins"), dict) else {}
    plugins = {n for n in _nombres(bloque.get("enabled")) if n != "janitor"}
    try:
        plugins |= {r.name for r in (home / "plugins").iterdir()
                    if r.is_dir() and not r.name.startswith(".") and r.name != "janitor"}
    except OSError:
        pass  # sin carpeta de plugins (lo normal): no hay nada que avisar
    return tuple(sorted(set(mcp))), tuple(sorted(plugins))


def comprobar(agente: str, home: Path) -> Aprobaciones:
    """Lo que hará el motor con los comandos peligrosos del agente. ``Inseguro`` si no los
    denegaría sin nadie delante, si no trabajaría en la copia o si algo no se puede comprobar.
    Solo lee."""
    orden = _orden_config(agente)
    en_los_env = _rechazadas_en_los_env(home)
    from hermes_cli.managed_scope import apply_managed_overlay

    cfg = apply_managed_overlay(copy.deepcopy(leer_config(home)))
    for ruta, nombre, valor in en_los_env:
        if nombre.upper() == "TERMINAL_ENV":
            raise _no_local(agente, f"{nombre}={valor} en {ruta}", orden)
        raise Inseguro(
            f"«{agente}» pone {nombre} en {ruta}: esa variable cambia dónde están su home o su configuración, cómo "
            "decide los comandos peligrosos, sus hooks, su terminal o la identidad de su sesión, y en segundo plano no "
            "se podría asegurar que se denieguen. Quita esa línea de ese archivo (o asigna la tarea a otro agente del "
            "equipo) y vuelve."
        )
    secretos = cfg.get("secrets")
    if isinstance(secretos, dict) and any(isinstance(v, dict) and v.get("enabled") is True for v in secretos.values()):
        raise Inseguro(
            f"«{agente}» carga secretos de una fuente externa (secrets en su config.yaml). Esa fuente puede encender el "
            "modo yolo y Janitor no la consulta, así que no puede asegurar que los comandos peligrosos se denieguen. "
            "Asigna la tarea a otro agente del equipo."
        )
    aprobaciones = _bloque(cfg, "approvals", agente, orden, "approvals.mode manual")
    terminal = _bloque(cfg, "terminal", agente, orden, "terminal.backend local")
    for nombre, bloque in (("approvals", aprobaciones), ("terminal", terminal)):
        for clave, valor in bloque.items():
            if isinstance(valor, str) and "${" in valor:
                raise Inseguro(f"«{agente}» toma {nombre}.{clave} de una variable ({valor}): Janitor no puede saber qué "
                               f"valdrá. Pon un valor fijo con «{orden} {nombre}.{clave} …» y vuelve.")
    from approval.context import _normalize_approval_mode

    from hermes_cli.config import DEFAULT_CONFIG

    fabrica = DEFAULT_CONFIG.get("approvals", {})
    modo = _normalize_approval_mode(aprobaciones.get("mode", fabrica.get("mode", "manual")))
    if modo == "off":
        raise Inseguro(f"«{agente}» tiene las aprobaciones apagadas: en segundo plano ejecutaría cualquier comando "
                       f"peligroso sin preguntar. Enciéndelas con «{orden} approvals.mode manual» y vuelve.")
    sin_usuario = str(aprobaciones.get("single_query_mode", fabrica.get("single_query_mode", "deny"))).strip().lower()
    if sin_usuario in _APRUEBA_SIN_USUARIO:
        raise Inseguro(f"«{agente}» aprueba solo los comandos peligrosos cuando nadie mira. Cámbialo con "
                       f"«{orden} approvals.single_query_mode deny» y vuelve.")
    # Falla cerrado: cada vía presente (backend, su alias env_type, TERMINAL_ENV de un .env) ha de
    # ser exactamente «local», aunque el motor solo usaría una de ellas.
    for clave in ("backend", "env_type"):
        if clave in terminal and terminal[clave] != _LOCAL:
            raise _no_local(agente, f"terminal.{clave}: {terminal[clave]}", orden)
    if "cwd" in terminal and str(terminal["cwd"] if terminal["cwd"] is not None else "").strip() not in _CWD_SIN_FIJAR:
        raise Inseguro(f"«{agente}» tiene fijada la carpeta de su terminal (terminal.cwd: {terminal['cwd']}): "
                       f"trabajaría allí y no en la copia. Quítala con «{orden} terminal.cwd .» y vuelve.")
    permitidos = cfg.get("command_allowlist")
    if isinstance(permitidos, str):
        permitidos = [permitidos]
    if permitidos is None:
        permitidos = []
    if not isinstance(permitidos, list) or not all(isinstance(p, str) for p in permitidos):
        raise Inseguro(f"La lista command_allowlist de «{agente}» no es una lista de textos: no se sabe qué comandos "
                       "dejaría pasar. Corrígela y vuelve.")
    mcp, plugins = _extensiones(cfg, home)
    return Aprobaciones(modo=modo, permitidos=tuple(sorted({p.strip() for p in permitidos if p.strip()})),
                        mcp=mcp, plugins=plugins)


__all__ = ["INOCUAS_DEL_MOTOR", "Aprobaciones", "Inseguro", "archivos_env", "comprobar", "leer_config", "rechazada",
           "texto_como_el_motor"]
