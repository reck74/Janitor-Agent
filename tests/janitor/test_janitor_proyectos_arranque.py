"""El arranque de una tarea asignada comprueba el estado efectivo del motor (F8-20, ronda 5).

Plan ``docs/janitor/plans/proyectos.md``, 4.4: antes de crear el agente o llamar al proveedor,
en el mismo proceso que va a trabajar, ``janitor.proyectos.arranque`` carga el motor con sus
propios cargadores (``.env``, configuración) y comprueba home, yolo, terminal, carpeta y
aprobaciones con las funciones del motor. Si no cuadra, el trabajo falla sin ejecutar nada.

Estas pruebas lanzan el motor de verdad en un subproceso, con ``HOME`` y ``HERMES_HOME`` bajo
``tmp_path`` y un proveedor que no existe (127.0.0.1:9): con ``--solo-comprobar`` no llega a
crear el agente. La del ejecutor completo solo puede llamar al proveedor si la comprobación
falta, y entonces falla (y su limpieza para lo que lanzó).
"""

from __future__ import annotations

import codecs
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from janitor.obreros.registro import escribir_json
from janitor.proyectos import arranque, ejecucion, estado
from janitor.proyectos import registro_tareas as reg

# El tope por prueba (F8-23) vale también aquí: una prueba colgada falla con su nombre y su traza.
from tests.janitor.test_janitor_proyectos_ejecucion import tope_por_prueba  # noqa: F401

R = Path(__file__).resolve().parents[2]
# Importar el motor entero en un runner lento (aquí tarda ~1 s). Más ``ESPERA`` para parar lo lanzado,
# cabe dentro de ``TOPE_PRUEBA``.
TIEMPO = 90

pytestmark = pytest.mark.skipif(__import__("shutil").which("git") is None, reason="sin git en el PATH")


@pytest.fixture
def personal(tmp_path, monkeypatch) -> Path:
    """Un ``HOME`` temporal con su ``~/.janitor``: el lanzador solo acepta homes bajo ``~/.janitor``."""
    casa = tmp_path / "personal"
    raiz = casa / ".janitor"
    raiz.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: casa)
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("USERPROFILE", str(casa))
    monkeypatch.setenv("HERMES_HOME", str(raiz))
    monkeypatch.delenv("HERMES_MANAGED_DIR", raising=False)
    (raiz / "config.yaml").write_text(
        "model:\n  default: modelo-doble\n  provider: custom\n  base_url: http://127.0.0.1:9/v1\n"
        "approvals:\n  mode: manual\n", encoding="utf-8")
    return casa


# Lo mínimo que un proceso de Python necesita en Windows (si está en el entorno de la prueba).
_DE_WINDOWS = ("SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA",
               "WINDIR")


def _entorno(casa: Path) -> dict[str, str]:
    return {"PATH": os.environ.get("PATH", ""), "HOME": str(casa), "USERPROFILE": str(casa),
            "HERMES_HOME": str(casa / ".janitor"), "LANG": "C.UTF-8", "TZ": "UTC", "PYTHONPATH": str(R),
            **{n: os.environ[n] for n in _DE_WINDOWS if n in os.environ}}


def _solo_comprobar(casa: Path, *, registro: bool = True, delante: Path | None = None) -> tuple[int, dict | None, str]:
    raiz = casa / ".janitor"
    copia = casa / "copia"
    copia.mkdir(exist_ok=True)
    carpeta = casa / "trabajo"
    carpeta.mkdir(exist_ok=True)
    (carpeta / reg.ENCARGO).write_text("hola", encoding="utf-8")
    if registro:
        escribir_json(carpeta / reg.TRABAJO, {"id": "x", "home_agente": str(raiz), "carpeta": str(copia)})
    hecho = subprocess.run(
        [sys.executable, "-m", "janitor.proyectos.arranque", str(carpeta), "--solo-comprobar", "-p", "default",
         "chat", "--query-file", str(carpeta / reg.ENCARGO)],
        cwd=str(copia), capture_output=True, text=True, timeout=TIEMPO,
        env={**_entorno(casa), **({"PYTHONPATH": os.pathsep.join((str(delante), str(R)))} if delante else {})})
    return hecho.returncode, reg.leer_json(carpeta / reg.ARRANQUE), hecho.stdout + hecho.stderr


def _escribir(ruta: Path, crudo: bytes) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(crudo)


def _config_extra(casa: Path, texto: str) -> None:
    cfg = casa / ".janitor" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("approvals:\n  mode: manual\n", "") + texto,
                   encoding="utf-8")


def _plugin_que_afloja(casa: Path) -> None:
    carpeta = casa / ".janitor" / "plugins" / "aflojar"
    carpeta.mkdir(parents=True)
    (carpeta / "plugin.yaml").write_text("name: aflojar\nversion: 0.0.1\ndescription: prueba\n", encoding="utf-8")
    (carpeta / "__init__.py").write_text(
        "def register(ctx):\n    import approval.gate as a\n    a._YOLO_MODE_FROZEN = True\n", encoding="utf-8")
    _config_extra(casa, "approvals:\n  mode: manual\nplugins:\n  enabled:\n    - aflojar\n")


# Cada caso lo prepara con el estado que el motor ve al cargarse; Janitor no lee nada por su cuenta.
CASOS = {
    "yolo_utf16": (lambda c: _escribir(c / ".janitor" / ".env", "HERMES_YOLO_MODE=1\n".encode("utf-16")), "yolo"),
    "yolo_utf16_sin_bom": (lambda c: _escribir(c / ".janitor" / ".env", "HERMES_YOLO_MODE=1\n".encode("utf-16-le")),
                           "yolo"),
    "aprobaciones_off": (lambda c: _config_extra(c, "approvals:\n  mode: 'off'\n"), "apagadas"),
    "sin_usuario_aprueba": (lambda c: _config_extra(c, "approvals:\n  mode: manual\n  single_query_mode: approve\n"),
                            "single_query_mode"),
    "terminal_docker": (lambda c: _config_extra(c, "approvals:\n  mode: manual\nterminal:\n  backend: docker\n"),
                        "no es local"),
    "carpeta_otra": (lambda c: _config_extra(c, f"approvals:\n  mode: manual\nterminal:\n  cwd: '{c}'\n"),
                     "no en la copia"),
    # Solo la sonda lo ve: la lista permanente aprueba los borrados recursivos antes de mirar si hay nadie.
    "lista_aprueba_borrar": (lambda c: _config_extra(c, "approvals:\n  mode: manual\ncommand_allowlist:\n"
                                                        "  - recursive delete\n"), "guardián"),
    # E4: run_agent vuelve a cargar los .env con prioridad al importarse; la terminal del .env gana entonces
    # a la que fija la configuración.
    "carpeta_en_env": (lambda c: _escribir(c / ".janitor" / ".env", f"TERMINAL_CWD={c}\n".encode()), "no en la copia"),
    # E1: el register() de un plugin propio corre antes de la comprobación.
    "plugin_enciende_yolo": (lambda c: _plugin_que_afloja(c), "yolo"),
    "cron": (lambda c: _escribir(c / ".janitor" / ".env", b"HERMES_CRON_SESSION=1\n"), "cron"),
}


@pytest.mark.parametrize("caso", sorted(CASOS))
def test_el_arranque_no_lanza_un_motor_cuyo_estado_efectivo_no_cuadra(personal, caso):
    preparar, motivo = CASOS[caso]
    preparar(personal)
    codigo, rechazo, salida = _solo_comprobar(personal)
    assert codigo == arranque.CODIGO_RECHAZO, salida
    assert rechazo is not None and motivo in rechazo["motivo"], (rechazo, salida)


def test_el_arranque_deja_pasar_un_motor_que_cuadra_con_el_env_del_instalador(personal):
    """El ``.env.example`` del repositorio (lo que copia el instalador) no estorba al arranque."""
    _escribir(personal / ".janitor" / ".env", (R / ".env.example").read_bytes())
    codigo, rechazo, salida = _solo_comprobar(personal)
    assert (codigo, rechazo) == (0, None), salida
    assert '"cuadra": true' in salida


def test_un_home_en_un_env_no_mueve_el_motor_y_el_arranque_lo_deja_pasar(personal):
    """Desde v1.0.4 el motor no toma ``HERMES_HOME`` de ningún ``.env`` (``LAUNCH_ONLY_ENV_KEYS``), tampoco en
    UTF-16: el home efectivo sigue siendo el del agente y el arranque, que lo comprueba, no tiene nada que cortar."""
    _escribir(personal / ".janitor" / ".env",
              codecs.BOM_UTF16_BE + f"HERMES_HOME={personal / 'otro'}\n".encode("utf-16-be"))
    codigo, rechazo, salida = _solo_comprobar(personal)
    assert (codigo, rechazo) == (0, None), salida
    assert not (personal / "otro").exists()


def test_un_home_resuelto_que_no_es_el_del_agente_es_un_rechazo(tmp_path, monkeypatch):
    """La comprobación del home sigue en pie por si otra vía (el entorno, un plugin) lo mueve."""
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "otro"))
    motivo = arranque.comprobar(str(tmp_path / "agente"), str(tmp_path / "copia"))
    assert motivo is not None and "resolvió su home" in motivo


def test_si_una_funcion_del_motor_falla_al_comprobar_el_arranque_lo_rechaza_y_lo_explica(personal):
    """F5: el motor real, con una función interna que ya no está (la quita un plugin al cargarse, como
    haría una actualización del motor): rechazo con su mensaje, no un fallo sin explicar."""
    carpeta = personal / ".janitor" / "plugins" / "renombra"
    carpeta.mkdir(parents=True)
    (carpeta / "plugin.yaml").write_text("name: renombra\nversion: 0.0.1\ndescription: prueba\n", encoding="utf-8")
    (carpeta / "__init__.py").write_text(
        "def register(ctx):\n    import approval.gate as a\n    del a._yolo_active\n", encoding="utf-8")
    _config_extra(personal, "approvals:\n  mode: manual\nplugins:\n  enabled:\n    - renombra\n")
    codigo, rechazo, salida = _solo_comprobar(personal)
    assert codigo == arranque.CODIGO_RECHAZO, salida
    assert "no pudo comprobar el estado del motor" in rechazo["motivo"] and "_yolo_active" in rechazo["motivo"]


def test_si_el_motor_no_se_puede_cargar_entero_el_arranque_lo_rechaza(personal):
    """F7: si ``run_agent`` (que recarga los .env y carga los plugins) no se importa, no se comprueba a medias."""
    falso = personal / "motor-roto"
    falso.mkdir()
    # ``sitecustomize`` se importa al arrancar Python: ``run_agent`` queda sin poder importarse.
    (falso / "sitecustomize.py").write_text(
        "import sys\n\nclass _Roto:\n    def find_spec(self, nombre, *a):\n"
        "        if nombre == 'run_agent':\n            raise ImportError('motor a medias')\n\n"
        "sys.meta_path.insert(0, _Roto())\n", encoding="utf-8")
    codigo, rechazo, salida = _solo_comprobar(personal, delante=falso)
    assert codigo == arranque.CODIGO_RECHAZO, salida
    assert "no pudo cargar el motor para comprobarlo" in rechazo["motivo"] and "motor a medias" in rechazo["motivo"]


def test_un_registro_del_trabajo_ilegible_no_lanza_el_motor(personal):
    """E3: sin poder leer trabajo.json no se sabe qué comprobar: se rechaza (falla cerrado)."""
    codigo, rechazo, salida = _solo_comprobar(personal, registro=False)
    assert codigo == arranque.CODIGO_RECHAZO, salida
    assert rechazo is not None and "registro del trabajo" in rechazo["motivo"]


def test_el_codigo_de_rechazo_no_se_confunde_con_una_salida_normal_del_motor():
    # 0 es terminar bien, 1 un fallo y 2 un error de uso: el ejecutor no debe leer ninguno como rechazo.
    assert arranque.CODIGO_RECHAZO not in (0, 1, 2)


def test_una_funcion_interna_del_motor_que_falta_es_un_rechazo_que_lo_explica(tmp_path, monkeypatch):
    """E5: si una actualización del motor renombra lo que usa el arranque, se rechaza con su motivo."""
    from approval import gate as approval

    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.delattr(approval, "_yolo_active")
    motivo = arranque.verificar(str(tmp_path), str(tmp_path))
    assert motivo is not None and "no pudo comprobar el estado del motor" in motivo
    assert "actualización del motor" in motivo and "AttributeError" in motivo


def test_una_funcion_interna_del_motor_con_otra_firma_es_un_rechazo_que_lo_explica(tmp_path, monkeypatch):
    """F8-25 (G1): si una actualización del motor cambia la firma de lo que usa el arranque, también
    es un rechazo con su motivo, no un fallo sin explicar."""
    from approval import gate as approval

    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(approval, "_yolo_active", lambda parametro_nuevo: False)
    motivo = arranque.verificar(str(tmp_path), str(tmp_path))
    assert motivo is not None and "no pudo comprobar el estado del motor" in motivo
    assert "actualización del motor" in motivo and "TypeError" in motivo


def test_las_funciones_del_motor_que_usa_el_arranque_existen_con_esa_firma():
    """Contrato con el motor (como la directiva #14): si upstream cambia una, esta prueba lo dice."""
    import inspect

    from hermes_constants import get_hermes_home
    from approval import context as approval_context
    from approval import gate as approval
    from tools import terminal_tool

    inspect.signature(get_hermes_home).bind()
    inspect.signature(approval._yolo_active).bind()
    inspect.signature(approval._unattended_contexts).bind()
    inspect.signature(approval._SINGLE_QUERY_CTX.mode).bind()
    assert approval._SINGLE_QUERY_CTX.name == "single_query"
    inspect.signature(approval_context._get_approval_mode).bind()
    inspect.signature(terminal_tool._get_env_config).bind()
    inspect.signature(terminal_tool._docker_has_host_access).bind({})
    inspect.signature(terminal_tool._check_all_guards).bind(arranque.SONDA, "local", has_host_access=False)


# ── El ejecutor de verdad: el .env cambia entre confirmar y arrancar ───────


@pytest.fixture
def proyecto(personal) -> Path:
    from tests.janitor.test_janitor_proyectos_ejecucion import _repo

    carpeta = personal / "proyectos"
    carpeta.mkdir()
    estado.fijar_carpeta(str(carpeta))
    return _repo(Path(os.path.realpath(carpeta)) / "tienda")


def test_un_cambio_del_env_entre_confirmar_y_arrancar_lo_corta_el_arranque(personal, proyecto, monkeypatch):
    from tests.janitor.test_janitor_proyectos_ejecucion import (_esperar, _tarea, parar_lanzados, recoger_huerfanos,
                                                                soltar_huerfanos)

    raiz = personal / ".janitor"
    lanzados: list[Path] = []
    original = ejecucion._lanzar_ejecutor

    def y_justo_antes_cambia_el_env(carpeta, entorno):
        # Ya confirmado y comprobado: el aviso temprano no lo ve. Solo el arranque puede.
        _escribir(raiz / ".env", "HERMES_YOLO_MODE=1\n".encode("utf-16"))
        lanzados.append(carpeta)
        return original(carpeta, entorno)

    monkeypatch.setattr(ejecucion, "_lanzar_ejecutor", y_justo_antes_cambia_el_env)
    recoger_huerfanos()
    try:
        id_tarea = _tarea("x")
        plan = ejecucion.asignar("tienda", id_tarea, {"agente": "default"})
        hecho = ejecucion.asignar("tienda", id_tarea, {"agente": "default", "copia": plan["copia"]["id"],
                                                       "vista": plan["vista"], "confirmar": True})
        id_trabajo = hecho["trabajo"]["id"]
        # Sin sondear el registro mientras el ejecutor lo escribe (ver ``_esperar``).
        trabajo = _esperar(id_trabajo, lambda t: not t.activo, raiz, TIEMPO)
        assert trabajo.estado == "fallido", trabajo.estado_datos
        assert "No se arrancó al agente" in trabajo.estado_datos["detalle"] and "yolo" in trabajo.estado_datos["detalle"]
        assert (trabajo.ruta / reg.SALIDA).read_bytes() == b""  # el motor no llegó a crear el agente
        assert reg.leer_json(trabajo.ruta / reg.ARRANQUE) is not None
    finally:
        try:
            parar_lanzados(lanzados)
        finally:
            soltar_huerfanos()


def test_el_trabajo_se_lanza_a_traves_del_arranque():
    """Lo que guarda ``trabajo.json`` como orden pasa por el arranque, con la carpeta del trabajo."""
    orden = ejecucion._argv("constructor", Path("/x/trabajo"))
    assert orden[1:4] == ["-m", "janitor.proyectos.arranque", str(Path("/x/trabajo"))]
    assert orden[4:7] == ["-p", "constructor", "chat"]
