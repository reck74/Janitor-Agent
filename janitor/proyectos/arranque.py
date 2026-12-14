"""Arranque del agente de una tarea asignada (F8-20): comprueba el estado efectivo y, si cuadra, lo lanza.

El ejecutor (:mod:`janitor.proyectos.ejecutor`) no lanza ``python -m janitor.cli …`` directo,
sino ``python -m janitor.proyectos.arranque <carpeta_del_trabajo> -p <agente> chat …``. En este
mismo proceso, y antes de crear el agente o de hacer ninguna petición al proveedor:

1. Se importa el lanzador de Janitor (``janitor.cli``) con la línea de órdenes del trabajo. Al
   importarse, el motor resuelve ``-p``, carga sus ``.env`` con sus propios cargadores
   (``hermes_cli/main.py`` y ``cli.py``: ``load_hermes_dotenv``) y su configuración (``cli.py``:
   ``load_cli_config``, que exporta la terminal a ``TERMINAL_*``). Después se importa
   ``run_agent``, que vuelve a cargar los ``.env`` con prioridad al importarse y, a través de
   ``model_tools``, carga los plugins del agente (``discover_plugins``, idempotente: el ``main`` de
   después no los vuelve a registrar). Así el ``register()`` de un plugin ya ha corrido cuando se comprueba.
2. Se comprueba el estado que el motor va a usar, con sus propias funciones: el home resuelto
   (``get_hermes_home``) es el del agente que Janitor comprobó; el yolo está apagado
   (``approval.gate._yolo_active``; el motor lo congela al importar ese módulo, aquí); la
   terminal efectiva (``tools.terminal_tool._get_env_config``) es local y trabaja en la copia; el
   modo de aprobaciones no es ``off``; en una sesión de una sola consulta no hay contexto de cron
   ni de gateway, rige ``approvals.single_query_mode`` y ese modo deniega; y, como prueba final, el
   guardián de la terminal (``tools.terminal_tool._check_all_guards``) deniega un borrado
   recursivo de muestra, que no se ejecuta: solo se pregunta al guardián. Si una de esas
   funciones internas ya no existe o cambió de firma (una actualización del motor), no se puede
   comprobar y se rechaza.
3. Si algo no cuadra, se deja el motivo en ``arranque.json`` del trabajo y se sale con
   :data:`CODIGO_RECHAZO` sin ejecutar nada; el ejecutor solo lo cree si el proceso salió con ese
   código y sin salida ni sesión del agente (el archivo lo puede escribir el agente). Si cuadra,
   se delega en ``janitor.cli.main()`` en este mismo proceso.

Lo que se comprueba es lo que se usa, leído por el motor y no por una copia de su lógica. No
cubre lo que pase después: el ``config.yaml`` se relee (el modo de aprobaciones, en cada
comando), al mirar el estado de MCP antes de crear el agente se vuelven a cargar los ``.env``
aunque el perfil no tenga ``mcp_servers`` (los mismos archivos: solo cambia algo si alguien los
edita en esos segundos; el yolo ya está congelado, otras variables no), y el código de un plugin propio sigue corriendo dentro del
trabajo (sus hooks y herramientas) y puede deshacer la denegación. Lo dice el plan (4.4).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from janitor.obreros.registro import escribir_json
from janitor.proyectos import registro_tareas as reg

CODIGO_RECHAZO = 78
# Un borrado recursivo dentro de la copia: el detector lo marca y no es de los suelos
# (``hardline``) que se deniegan aunque el yolo esté encendido.
SONDA = "rm -rf ./.janitor-sonda-del-arranque"


def _misma(a, b) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except (OSError, ValueError, TypeError):
        return False


def comprobar(home_esperado: str, copia: str) -> str | None:
    """Lo que no cuadra en el estado efectivo del motor, en español; None si todo cuadra.

    Se llama con el motor ya cargado (``janitor.cli`` importado) en el proceso del trabajo."""
    from hermes_constants import get_hermes_home

    home = get_hermes_home()
    if not _misma(home, home_esperado):
        return (f"el motor resolvió su home en {home} y no en el del agente ({home_esperado}): algún .env o variable "
                "lo cambió (por ejemplo HERMES_HOME)")
    from approval import context as contexto
    from approval import gate as approval
    from tools import terminal_tool

    if approval._yolo_active():
        return "el modo yolo está encendido (HERMES_YOLO_MODE en algún .env o en el entorno, o lo encendió un plugin del agente)"
    terminal = terminal_tool._get_env_config()
    if terminal.get("env_type") != "local":
        return f"la terminal efectiva no es local ({terminal.get('env_type')})"
    if not _misma(terminal.get("cwd"), copia):
        return f"la terminal trabajaría en {terminal.get('cwd')} y no en la copia ({copia})"
    if contexto._get_approval_mode() == "off":
        return "las aprobaciones efectivas están apagadas (approvals.mode off)"
    antes = os.environ.get("HERMES_SINGLE_QUERY_SESSION")
    # El motor pone esta marca al empezar la consulta única (``hermes_cli/cli_single_query.py``).
    os.environ["HERMES_SINGLE_QUERY_SESSION"] = "1"
    try:
        contextos = [c.name for c in approval._unattended_contexts()]
        if contextos != ["single_query"]:
            return (f"la sesión no sería solo de una consulta para el motor (contextos: {', '.join(contextos) or 'ninguno'}): "
                    "alguna variable la marca como de cron o de una plataforma")
        if approval._SINGLE_QUERY_CTX.mode() != "deny":
            return "approvals.single_query_mode efectivo aprueba los comandos peligrosos sin nadie delante"
        decision = terminal_tool._check_all_guards(
            SONDA, terminal["env_type"], has_host_access=terminal_tool._docker_has_host_access(terminal))
    finally:
        if antes is None:
            os.environ.pop("HERMES_SINGLE_QUERY_SESSION", None)
        else:
            os.environ["HERMES_SINGLE_QUERY_SESSION"] = antes
    if decision.get("approved") is not False:
        return "el guardián de la terminal del motor aprobaría un borrado recursivo sin preguntar"
    return None


def _rechazar(carpeta: Path, motivo: str) -> int:
    escribir_json(carpeta / reg.ARRANQUE, {"motivo": motivo})
    print(f"Janitor no arrancó al agente: {motivo}.", file=sys.stderr)
    return CODIGO_RECHAZO


def verificar(home_esperado: str, copia: str) -> str | None:
    """:func:`comprobar`, pero si una función interna del motor que usa ya no está o cambió de firma
    (una actualización), es un rechazo con su motivo, no un fallo sin explicar."""
    try:
        return comprobar(home_esperado, copia)
    except (ImportError, AttributeError, TypeError) as exc:
        return (f"Janitor no pudo comprobar el estado del motor ({type(exc).__name__}: {exc}); seguramente una "
                "actualización del motor cambió sus funciones internas y hay que actualizar Janitor")


def preparar(carpeta: Path, orden: list[str]) -> str | None:
    """Carga el motor con la orden del trabajo y comprueba su estado efectivo (None si cuadra)."""
    datos = reg.leer_json(carpeta / reg.TRABAJO)
    if not datos or not isinstance(datos.get("home_agente"), str) or not isinstance(datos.get("carpeta"), str):
        return "el registro del trabajo no se puede leer"
    sys.argv = ["janitor", *orden]
    import janitor.cli  # noqa: F401 — carga .env y configuración con los cargadores del motor

    try:
        # Vuelve a cargar los .env con prioridad al importarse, y su ``model_tools`` carga los plugins
        # del agente (``discover_plugins``, idempotente): el register() de cada uno corre antes de comprobar.
        import run_agent  # noqa: F401
    except (ImportError, AttributeError) as exc:
        return f"Janitor no pudo cargar el motor para comprobarlo ({type(exc).__name__}: {exc})"
    return verificar(datos["home_agente"], datos["carpeta"])


def main(argv: list[str] | None = None) -> int:
    """``arranque <carpeta> [--solo-comprobar] <orden de janitor.cli…>``."""
    # Un rechazo anterior a cargar el motor (que es quien arregla la consola) también se escribe en
    # UTF-8: en Windows una salida redirigida usa la página de códigos y quien la lee espera UTF-8.
    from janitor.stdio import ensure_utf8_stdio

    ensure_utf8_stdio()
    argumentos = list(sys.argv[1:] if argv is None else argv)
    if not argumentos:
        print("uso: python -m janitor.proyectos.arranque <carpeta_del_trabajo> <orden…>", file=sys.stderr)
        return 2
    carpeta = Path(argumentos.pop(0))
    solo = bool(argumentos) and argumentos[0] == "--solo-comprobar"
    if solo:
        argumentos.pop(0)
    motivo = preparar(carpeta, argumentos)
    if motivo is not None:
        return _rechazar(carpeta, motivo)
    if solo:
        print(json.dumps({"cuadra": True}))
        return 0
    import janitor.cli

    janitor.cli.main()  # sale con sys.exit
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
