"""Pantalla Obreros de la app (F7-09): su backend en el plugin de escritorio.

Rutas reales (``TestClient`` sobre ``api.build_router``) contra una raíz de Janitor
temporal sembrada con ``ensure_home``. La detección se sustituye y los trabajos se
fabrican en el formato de disco: nunca se lanza ``claude`` ni ``codex`` real.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import hermes_yaml as yaml

from janitor import profile_templates as pt
from janitor.desktop_plugin import api
from janitor.desktop_plugin import obreros as pantalla
from janitor.obreros import ajustes, orden, registro, trabajos
from janitor.obreros.encargo import VARIABLE_PROFUNDIDAD
from janitor.plugin import obreros as herramientas
from janitor.seed import ensure_home
from tests.janitor.test_janitor_obreros_trabajos import detector, fabricar, resultado_ok
from tests.janitor.test_janitor_plugin import install_checkout_metadata
from tools.registry import invalidate_check_fn_cache

BASE = "/api/plugins/janitor"


class Detecciones:
    """Detección falsa que cuenta sus llamadas."""

    def __init__(self):
        self.llamadas: list[str] = []
        self.con_sesion = {"claude"}

    def __call__(self, nombre):
        self.llamadas.append(nombre)
        return detector("/falso/" + nombre, sesion=nombre in self.con_sesion)(nombre)


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    home = tmp_path / ".janitor"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.delenv(VARIABLE_PROFUNDIDAD, raising=False)
    ensure_home(home)
    pantalla.olvidar_programas()
    herramientas.olvidar_detecciones()
    yield home
    pantalla.olvidar_programas()
    herramientas.olvidar_detecciones()


@pytest.fixture
def cliente(raiz):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(api.build_router(), prefix=BASE)
    return TestClient(app)


@pytest.fixture
def detecta(monkeypatch):
    falsa = Detecciones()
    monkeypatch.setattr("janitor.obreros.deteccion.detectar", falsa)
    monkeypatch.setattr(herramientas, "_detectar", falsa)
    return falsa


@pytest.fixture
def sin_procesos(monkeypatch):
    """Cualquier proceso que se intente lanzar hace fallar la prueba."""
    lanzados = []

    def prohibido(*args, **kwargs):
        lanzados.append(args)
        raise AssertionError(f"se intentó lanzar un proceso: {args!r}")

    monkeypatch.setattr(subprocess, "Popen", prohibido)
    monkeypatch.setattr(subprocess, "run", prohibido)
    return lanzados


def _obreros(raiz: Path) -> dict:
    datos = yaml.safe_load((raiz / "config.yaml").read_text(encoding="utf-8")) or {}
    return (datos.get("janitor") or {}).get("obreros") or {}


def _activar(cliente, perfil="default", **cuerpo):
    """El flujo de la app: pedir el aviso y confirmar exactamente lo que se vio."""
    previa = cliente.post(f"{BASE}/perfiles/{perfil}/obreros/activar", json=cuerpo)
    assert previa.status_code == 200, previa.text
    vista = previa.json()
    return cliente.post(f"{BASE}/perfiles/{perfil}/obreros/activar",
                        json={"tope_tokens_dia": vista["tope_tokens_dia"], "vista": vista["vista"], "confirmar": True})


# ── Activación ─────────────────────────────────────────────────────────────


def test_activar_sin_confirmar_solo_devuelve_el_aviso_de_la_orden(cliente, raiz):
    respuesta = cliente.post(f"{BASE}/perfiles/default/obreros/activar", json={"tope_tokens_dia": 5000})

    assert respuesta.status_code == 200
    previa = respuesta.json()
    assert previa["aviso"] == orden.AVISO_ACTIVAR and previa["tope_tokens_dia"] == 5000
    assert previa["activado"] is False and previa["vista"]
    assert ajustes.leer(raiz).activo is False


def test_activar_exige_la_vista_del_aviso_y_del_tope_que_se_enseno(cliente, raiz):
    url = f"{BASE}/perfiles/default/obreros/activar"
    vista = cliente.post(url, json={"tope_tokens_dia": 5000}).json()["vista"]

    rechazos = [
        {"tope_tokens_dia": 5000, "confirmar": True},                                   # sin vista
        {"tope_tokens_dia": 5000, "vista": "otra", "confirmar": True},                  # vista inventada
        {"tope_tokens_dia": 999999, "vista": vista, "confirmar": True},                 # otro tope
    ]
    for cuerpo in rechazos:
        respuesta = cliente.post(url, json=cuerpo)
        assert respuesta.status_code == 409, cuerpo
        assert ajustes.leer(raiz).activo is False

    # Con «confirmar» que no es exactamente true no se activa: solo se enseña.
    assert cliente.post(url, json={"tope_tokens_dia": 5000, "vista": vista, "confirmar": "si"}).json()["activado"] is False
    assert ajustes.leer(raiz).activo is False

    hecho = cliente.post(url, json={"tope_tokens_dia": 5000, "vista": vista, "confirmar": True})
    assert hecho.status_code == 200 and hecho.json()["activado"] is True and hecho.json()["activo"] is True
    assert _obreros(raiz) == {"activo": True, "tope_tokens_dia": 5000}


def test_el_aviso_es_del_agente_que_se_activa(cliente, raiz):
    pt.create_from_template("investigador", name="otro", home_root=raiz)
    vista_principal = cliente.post(f"{BASE}/perfiles/default/obreros/activar", json={"tope_tokens_dia": 5000}).json()["vista"]

    respuesta = cliente.post(f"{BASE}/perfiles/otro/obreros/activar",
                             json={"tope_tokens_dia": 5000, "vista": vista_principal, "confirmar": True})
    assert respuesta.status_code == 409
    assert ajustes.leer(raiz / "profiles" / "otro").activo is False


@pytest.mark.parametrize("cuerpo", [
    {"tope_tokens_dia": 0}, {"tope_tokens_dia": -1}, {"tope_tokens_dia": "5000"}, {"tope_tokens_dia": True},
    {"tope_tokens_dia": 1.5}, {},  # sin tope y sin uno guardado
])
def test_un_tope_que_no_sirve_no_llega_ni_al_aviso(cliente, raiz, cuerpo):
    respuesta = cliente.post(f"{BASE}/perfiles/default/obreros/activar", json=cuerpo)
    assert respuesta.status_code == 400
    assert ajustes.leer(raiz).activo is False


def test_activar_rechaza_claves_que_no_conoce_y_un_cuerpo_que_no_es_objeto(cliente, raiz):
    url = f"{BASE}/perfiles/default/obreros/activar"
    assert cliente.post(url, json={"tope_tokens_dia": 5000, "activo": True}).status_code == 400
    assert cliente.post(url, json=[1, 2]).status_code == 400
    assert ajustes.leer(raiz).activo is False


def test_con_un_tope_guardado_se_puede_activar_sin_escribirlo_otra_vez(cliente, raiz):
    ajustes.guardar(raiz, activo=False, tope_tokens_dia=7000)

    assert _activar(cliente).status_code == 200
    assert _obreros(raiz) == {"activo": True, "tope_tokens_dia": 7000}


def test_desactivar_y_activar_un_agente_no_toca_otro(cliente, raiz):
    otro = pt.create_from_template("investigador", name="otro", home_root=raiz).path

    assert _activar(cliente, "otro", tope_tokens_dia=3000).status_code == 200
    assert ajustes.leer(otro).activo is True and ajustes.leer(raiz).activo is False

    assert _activar(cliente, "default", tope_tokens_dia=4000).status_code == 200
    respuesta = cliente.post(f"{BASE}/perfiles/otro/obreros/desactivar")
    assert respuesta.status_code == 200 and respuesta.json()["activo"] is False
    assert ajustes.leer(otro).activo is False
    assert ajustes.leer(raiz).activo is True and ajustes.leer(raiz).tope_tokens_dia == 4000


@pytest.mark.parametrize("perfil", ["no-existe", "%2e%2e", "Default", "profiles"])
def test_un_agente_que_no_existe_es_404_y_no_escribe_nada(cliente, raiz, perfil):
    antes = (raiz / "config.yaml").read_bytes()
    for respuesta in (
        cliente.get(f"{BASE}/perfiles/{perfil}/obreros"),
        cliente.post(f"{BASE}/perfiles/{perfil}/obreros/activar", json={"tope_tokens_dia": 5}),
        cliente.post(f"{BASE}/perfiles/{perfil}/obreros/desactivar"),
    ):
        assert respuesta.status_code == 404, (perfil, respuesta.text)
    assert (raiz / "config.yaml").read_bytes() == antes


# ── Activación reciente (plan, 6.4) ────────────────────────────────────────


@pytest.fixture
def cargado(raiz, detecta, tmp_path, monkeypatch):
    from hermes_cli import plugins

    install_checkout_metadata(tmp_path / "site", monkeypatch)
    plugins._reset_plugin_managers_for_tests()
    invalidate_check_fn_cache()
    plugins.discover_plugins(force=True)
    yield raiz
    plugins._reset_plugin_managers_for_tests()
    invalidate_check_fn_cache()


def _visibles(quiet: bool) -> set[str]:
    from model_tools import get_tool_definitions

    return {t["function"]["name"] for t in get_tool_definitions(
        enabled_toolsets=[herramientas.TOOLSET], skip_tool_search_assembly=True, quiet_mode=quiet)}


@pytest.mark.parametrize("quiet", [False, True])
def test_activar_desde_la_app_llega_a_la_siguiente_conversacion_sin_esperar(cargado, cliente, quiet):
    nuevas = {"obreros_enviar", "obreros_ver"}
    # Una conversación abierta antes de activar: el motor guarda que no están disponibles.
    assert not (nuevas & _visibles(quiet))

    assert _activar(cliente, tope_tokens_dia=5000).status_code == 200
    # La siguiente, justo después y sin reiniciar nada, ya las ve.
    assert nuevas <= _visibles(quiet)

    assert cliente.post(f"{BASE}/perfiles/default/obreros/desactivar").status_code == 200
    assert not (nuevas & _visibles(quiet))


# ── Programas ──────────────────────────────────────────────────────────────


def test_los_programas_se_detectan_al_pedirlos_y_se_guardan_un_rato(cliente, detecta):
    primera = cliente.get(f"{BASE}/obreros/programas")
    assert primera.status_code == 200
    por_nombre = {p["nombre"]: p for p in primera.json()["programas"]}
    assert por_nombre["claude"] == {"nombre": "claude", "instalado": True, "version": "1.0", "sesion": True,
                                    "disponible": True, "detalle": "Instalado y con sesión iniciada."}
    assert por_nombre["codex"]["disponible"] is False and por_nombre["codex"]["sesion"] is False
    # Sin la ruta del ejecutable: la pantalla no la necesita.
    assert all("ruta" not in p for p in primera.json()["programas"])
    assert sorted(detecta.llamadas) == ["claude", "codex"]

    # Volver a la pantalla no vuelve a ejecutar los programas.
    assert cliente.get(f"{BASE}/obreros/programas").json() == primera.json()
    assert len(detecta.llamadas) == 2

    # «Comprobar de nuevo» sí.
    assert cliente.post(f"{BASE}/obreros/programas").status_code == 200
    assert len(detecta.llamadas) == 4


def test_lo_comprobado_de_nuevo_se_guarda_para_la_siguiente_visita(cliente, detecta):
    cliente.get(f"{BASE}/obreros/programas")
    detecta.con_sesion = {"claude", "codex"}
    forzado = cliente.post(f"{BASE}/obreros/programas").json()
    llamadas = len(detecta.llamadas)

    assert cliente.get(f"{BASE}/obreros/programas").json() == forzado
    assert len(detecta.llamadas) == llamadas
    assert all(p["disponible"] for p in forzado["programas"])


@pytest.mark.parametrize("quiet", [False, True])
def test_comprobar_de_nuevo_llega_a_la_siguiente_conversacion(cargado, cliente, detecta, quiet):
    """Activada, sin sesión; el usuario inicia sesión en su programa y pulsa «Comprobar de nuevo»."""
    nuevas = {"obreros_enviar", "obreros_ver"}
    ajustes.guardar(cargado, activo=True, tope_tokens_dia=5000)
    detecta.con_sesion = set()
    assert not (nuevas & _visibles(quiet))

    detecta.con_sesion = {"claude"}
    respuesta = cliente.post(f"{BASE}/obreros/programas")

    assert respuesta.status_code == 200 and "aviso" not in respuesta.json()
    assert nuevas <= _visibles(quiet)


def test_si_el_motor_ya_no_deja_olvidar_la_lista_se_avisa_sin_fallar(cliente, detecta, monkeypatch):
    from agent import tool_snapshot

    monkeypatch.delattr(tool_snapshot, "reprobe_tool_availability")
    respuesta = cliente.post(f"{BASE}/obreros/programas")

    assert respuesta.status_code == 200
    assert respuesta.json()["aviso"] == pantalla.AVISO_SIN_REFRESCAR
    assert {p["nombre"] for p in respuesta.json()["programas"]} == {"claude", "codex"}


def test_comprobar_de_nuevo_lo_ven_tambien_las_herramientas(cliente, detecta, raiz):
    ajustes.guardar(raiz, activo=True, tope_tokens_dia=5)
    assert herramientas.disponible() is True
    llamadas = len(detecta.llamadas)
    assert herramientas.disponible() is True and len(detecta.llamadas) == llamadas  # de su caché

    cliente.post(f"{BASE}/obreros/programas")
    despues = len(detecta.llamadas)
    assert herramientas.disponible() is True
    assert len(detecta.llamadas) > despues  # olvidó su caché y volvió a mirar


# ── Trabajos ───────────────────────────────────────────────────────────────


def test_la_lista_de_trabajos_no_ejecuta_nada_y_trae_lo_que_ensena_la_pantalla(cliente, raiz, detecta, sin_procesos):
    viejo = fabricar(raiz, resultado=resultado_ok(), creado="2026-01-01T10:00:00+00:00",
                     estado_extra={"inicio": "2026-01-01T10:00:01+00:00", "fin": "2026-01-01T10:04:06+00:00"})
    negado = fabricar(raiz, programa="codex", modo="revision", estado="bloqueado",
                      estado_extra={"detalle": "Se le negó un permiso"},
                      resultado={**resultado_ok(final="bloqueado"), "negadas": ["Bash"]})

    respuesta = cliente.get(f"{BASE}/perfiles/default/obreros")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["activo"] is False and datos["perfil"] == "default"
    assert [p["nombre"] for p in datos["perfiles"]] == ["default"]
    assert datos["total_trabajos"] == 2
    filas = {t["id"]: t for t in datos["trabajos"]}
    assert set(filas) == {negado, viejo}
    assert filas[negado]["negadas"] == ["Bash"] and filas[negado]["estado"] == "bloqueado"
    fila = filas[viejo]
    assert (fila["programa"], fila["modo"], fila["estado"]) == ("claude", "consulta", "terminado")
    assert (fila["inicio"], fila["fin"]) == ("2026-01-01T10:00:01+00:00", "2026-01-01T10:04:06+00:00")
    # La respuesta no viaja en la lista: se pide trabajo por trabajo.
    assert "respuesta" not in fila
    assert detecta.llamadas == [] and sin_procesos == []
    assert not (trabajos.raiz(raiz) / viejo / registro.MARCA_AVISADO).exists()


def test_la_pregunta_y_los_permisos_negados_de_un_trabajo(cliente, raiz):
    from janitor.obreros.encargo import MARCA_PREGUNTA

    id_trabajo = fabricar(raiz, resultado={**resultado_ok(), "respuesta": f"Hecho a medias.\n\n{MARCA_PREGUNTA} ¿Sigo?",
                                           "negadas": ["WebFetch", "no es un nombre!"]})

    fila = cliente.get(f"{BASE}/perfiles/default/obreros").json()["trabajos"][0]
    assert fila["id"] == id_trabajo
    assert fila["pregunta"] and "¿Sigo?" in fila["pregunta"]
    assert fila["negadas"] == ["WebFetch"]


def test_la_lista_recorta_detalle_y_pregunta_con_el_tope_de_obreros_ver(cliente, raiz):
    from janitor.obreros.encargo import MARCA_PREGUNTA

    largo = "y" * (herramientas._RECORTE_LISTA * 5)
    fabricar(raiz, estado="fallido", estado_extra={"detalle": "\x1b[2J" + largo},
             resultado={**resultado_ok(), "respuesta": f"Hecho.\n\n{MARCA_PREGUNTA} ¿{largo}?"})

    fila = cliente.get(f"{BASE}/perfiles/default/obreros").json()["trabajos"][0]
    for campo in ("detalle", "pregunta"):
        assert "recortado" in fila[campo], campo
        assert len(fila[campo]) <= herramientas._RECORTE_LISTA + 60, campo
    assert "\x1b" not in fila["detalle"] and fila["detalle"].startswith("\\x1b[2J")


def test_la_lista_va_del_mas_reciente_al_mas_antiguo_y_se_queda_en_los_ultimos(cliente, raiz, monkeypatch):
    monkeypatch.setattr(pantalla, "TOPE_LISTA", 3)
    ids = iter(f"20260101-10000{i}-0000000{i}" for i in range(5))
    monkeypatch.setattr(registro, "nuevo_id", lambda: next(ids))
    hechos = [fabricar(raiz, resultado=resultado_ok()) for _ in range(5)]

    datos = cliente.get(f"{BASE}/perfiles/default/obreros").json()
    assert datos["total_trabajos"] == 5
    assert [t["id"] for t in datos["trabajos"]] == hechos[:1:-1]


def test_ver_un_trabajo_trae_su_resultado_recortado_como_obreros_ver_y_sin_control(cliente, raiz, sin_procesos):
    respuesta_obrero = "\x1b[31mrojo\x1b[0m <script>alert(1)</script> **negrita** " + "x" * 30000
    id_trabajo = fabricar(raiz, resultado={**resultado_ok(), "respuesta": respuesta_obrero}, origen="conv-1")

    respuesta = cliente.get(f"{BASE}/perfiles/default/obreros/trabajos/{id_trabajo}")

    assert respuesta.status_code == 200
    vista = respuesta.json()
    texto = vista["respuesta"]
    # Mismo tope que obreros_ver, y sin secuencias de control.
    assert texto.startswith("\\x1b[31mrojo\\x1b[0m <script>alert(1)</script> **negrita** ")
    assert "\x1b" not in texto
    assert len(texto) <= herramientas._RECORTE_VER + 100 and "recortado" in texto
    assert vista["sesion"] == "ses-claude-1" and vista["tokens_entrada"] == 10
    # Verlo en la app no le quita el aviso a la conversación que lo encargó.
    assert not (trabajos.raiz(raiz) / id_trabajo / registro.MARCA_AVISADO).exists()
    assert sin_procesos == []


# «%2e%2e» va ya codificado: sin codificar, el cliente resuelve «..» antes de enviarlo.
@pytest.mark.parametrize("id_trabajo", ["%2e%2e", "..%2f..%2fconfig.yaml", "20260101-100000-ZZZZZZZZ",
                                        "20260101-100000-0000000", "x" * 40])
def test_un_id_de_trabajo_mal_formado_no_llega_al_disco(cliente, raiz, id_trabajo, monkeypatch):
    leidos = []
    monkeypatch.setattr(trabajos, "leer", lambda *a, **k: leidos.append(a))

    respuesta = cliente.get(f"{BASE}/perfiles/default/obreros/trabajos/{id_trabajo}")
    assert respuesta.status_code in (400, 404)
    assert leidos == []


def test_un_trabajo_que_no_existe_es_404(cliente, raiz):
    respuesta = cliente.get(f"{BASE}/perfiles/default/obreros/trabajos/{registro.nuevo_id()}")
    assert respuesta.status_code == 404


def test_los_trabajos_y_las_carpetas_son_de_cada_agente(cliente, raiz, tmp_path):
    otro = pt.create_from_template("investigador", name="otro", home_root=raiz).path
    proyecto = tmp_path / "proyecto"
    proyecto.mkdir()
    ajustes.guardar(otro, carpetas=[str(proyecto.resolve())])
    id_trabajo = fabricar(otro, resultado=resultado_ok())

    del_otro = cliente.get(f"{BASE}/perfiles/otro/obreros").json()
    del_principal = cliente.get(f"{BASE}/perfiles/default/obreros").json()

    assert [t["id"] for t in del_otro["trabajos"]] == [id_trabajo] and del_otro["carpetas"] == [str(proyecto.resolve())]
    assert del_principal["trabajos"] == [] and del_principal["carpetas"] == []
    assert cliente.get(f"{BASE}/perfiles/default/obreros/trabajos/{id_trabajo}").status_code == 404
    assert cliente.get(f"{BASE}/perfiles/otro/obreros/trabajos/{id_trabajo}").status_code == 200


def test_un_config_con_error_de_formato_se_explica_y_no_se_pisa(cliente, raiz):
    (raiz / "config.yaml").write_text("janitor: [roto\n", encoding="utf-8")
    roto = (raiz / "config.yaml").read_bytes()

    for respuesta in (cliente.get(f"{BASE}/perfiles/default/obreros"),
                      cliente.post(f"{BASE}/perfiles/default/obreros/activar", json={"tope_tokens_dia": 5}),
                      cliente.post(f"{BASE}/perfiles/default/obreros/desactivar")):
        detalle = respuesta.json()["detail"]
        assert respuesta.status_code == 409 and "formato" in detalle, detalle
        assert "config edit" not in detalle and "corrígelo" in detalle
    assert (raiz / "config.yaml").read_bytes() == roto


@pytest.mark.parametrize("orden_", ["activar", "desactivar"])
def test_un_guardado_que_el_motor_rechaza_se_explica_en_espanol(cliente, raiz, monkeypatch, orden_):
    # Lo que dice el motor cuando no puede leer config.yaml para no pisarlo: en inglés.
    def rechaza(*a, **k):
        raise trabajos.Rechazo("Refusing to write config.yaml: run `hermes config edit` to fix it")

    monkeypatch.setattr(trabajos, orden_, rechaza)
    url = f"{BASE}/perfiles/default/obreros/{orden_}"
    if orden_ == "activar":
        vista = cliente.post(url, json={"tope_tokens_dia": 5}).json()["vista"]
        respuesta = cliente.post(url, json={"tope_tokens_dia": 5, "vista": vista, "confirmar": True})
    else:
        respuesta = cliente.post(url)
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == pantalla.NO_SE_GUARDA
