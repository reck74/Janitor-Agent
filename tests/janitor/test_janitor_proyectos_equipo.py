"""Equipo de un proyecto: agentes existentes con rol (F8-08)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from janitor.desktop_plugin import api
from janitor.proyectos import adopcion, carpeta, contexto, equipo, estado

BASE = "/api/plugins/janitor/proyectos"
FICHA = "nombre: Tienda\ninstrucciones: Usa uv.\nroles: [principal, investigador]\n"


@pytest.fixture
def raiz(tmp_path, monkeypatch) -> Path:
    r = tmp_path / "raiz"
    r.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(r))
    for agente in ("inv", "constructor"):
        (r / "profiles" / agente).mkdir(parents=True)
        (r / "profiles" / agente / "config.yaml").write_text("{}\n", encoding="utf-8")  # lo que hace de una carpeta un agente
    return r


@pytest.fixture
def proyecto(raiz, tmp_path) -> Path:
    carpeta_proyectos = tmp_path / "proyectos"
    ruta = carpeta_proyectos / "tienda"
    (ruta / ".janitor").mkdir(parents=True)
    (ruta / ".janitor" / "proyecto.yaml").write_text(FICHA, encoding="utf-8")
    estado.fijar_carpeta(str(carpeta_proyectos))
    adopcion.adoptar("tienda", adopcion.examinar("tienda").huella)
    return Path(os.path.realpath(ruta))


@pytest.fixture
def cliente(raiz):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(api.build_router(), prefix="/api/plugins/janitor")
    return TestClient(app)


def _seccion(ruta: Path, agente: str) -> str:
    return contexto.seccion_de_proyecto({"cwd": str(ruta), "profile_name": agente})


def _equipo(ruta: Path) -> tuple[equipo.Miembro, ...]:
    return equipo.leer(estado.leer().proyectos[str(ruta)])


def test_sin_equipo_escrito_el_equipo_es_el_agente_principal(proyecto):
    assert _equipo(proyecto) == (equipo.Miembro("default", "principal"),)
    assert "Tu papel en este proyecto: principal" in _seccion(proyecto, "default")
    assert _seccion(proyecto, "inv") == ""


def test_dos_agentes_del_equipo_reciben_la_ficha_con_roles_distintos_y_uno_de_fuera_no(proyecto, raiz, monkeypatch):
    equipo.fijar("tienda", [{"agente": "default", "rol": "principal"}, {"agente": "inv", "rol": "investigador de fallos"}])

    vistas = {}
    for home, agente in ((raiz, "default"), (raiz / "profiles" / "inv", "inv"), (raiz, "default")):  # A→B→A
        monkeypatch.setenv("HERMES_HOME", str(home))
        vistas.setdefault(agente, []).append(_seccion(proyecto, agente))

    assert vistas["default"][0] == vistas["default"][1]
    assert "Tu papel en este proyecto: principal" in vistas["default"][0]
    assert "Tu papel en este proyecto: investigador de fallos" in vistas["inv"][0]
    for vista in (vistas["default"][0], vistas["inv"][0]):
        assert "> Usa uv." in vista
    assert _seccion(proyecto, "constructor") == ""


def test_quitar_a_un_agente_del_equipo_le_quita_la_ficha(proyecto):
    equipo.fijar("tienda", [{"agente": "inv", "rol": "investigador"}])

    assert _seccion(proyecto, "default") == ""  # el principal también puede quedar fuera
    assert "investigador" in _seccion(proyecto, "inv")


def test_el_equipo_sobrevive_a_volver_a_aceptar_la_ficha_y_no_cambia_la_adopcion(proyecto):
    equipo.fijar("tienda", [{"agente": "inv", "rol": "investigador"}])
    assert adopcion.examinar("tienda").situacion == adopcion.ADOPTADO

    (proyecto / ".janitor" / "proyecto.yaml").write_text(FICHA + "obrero: codex\n", encoding="utf-8")
    assert adopcion.examinar("tienda").situacion == adopcion.POR_REVISAR
    adopcion.adoptar("tienda", adopcion.examinar("tienda").huella)

    assert _equipo(proyecto) == (equipo.Miembro("inv", "investigador"),)


def test_la_ficha_sugiere_roles_pero_no_pone_a_nadie_en_el_equipo(proyecto):
    # La ficha del repo dice «roles: [principal, investigador]»: nadie más que el principal entra por eso.
    assert [m.agente for m in _equipo(proyecto)] == ["default"]
    assert _seccion(proyecto, "inv") == ""


@pytest.mark.parametrize("pedido, motivo", [
    ([], "al menos un agente"),
    (None, "al menos un agente"),
    ("inv", "al menos un agente"),
    ([{"agente": "no-existe", "rol": "x"}], "ya existen"),
    ([{"agente": "../raiz", "rol": "x"}], "ya existen"),
    ([{"agente": 5, "rol": "x"}], "ya existen"),
    (["inv"], "ya existen"),
    ([{"agente": "inv", "rol": "a"}, {"agente": "inv", "rol": "b"}], "dos veces"),
    ([{"agente": "inv", "rol": ""}], "rol"),
    ([{"agente": "inv", "rol": "   "}], "rol"),
    ([{"agente": "inv"}], "rol"),
    ([{"agente": "inv", "rol": "x" * 61}], "rol"),
    ([{"agente": "inv", "rol": ["lista"]}], "rol"),
    ([{"agente": "inv", "rol": "r"}] * 13, "más de"),
])
def test_un_equipo_que_no_sirve_se_rechaza_con_motivo_y_no_cambia_nada(proyecto, pedido, motivo):
    equipo.fijar("tienda", [{"agente": "default", "rol": "jefe"}])
    with pytest.raises(equipo.EquipoInvalido) as error:
        equipo.fijar("tienda", pedido)
    assert motivo in str(error.value)
    assert _equipo(proyecto) == (equipo.Miembro("default", "jefe"),)


def test_el_rol_se_guarda_como_una_linea_limpia(proyecto):
    equipo.fijar("tienda", [{"agente": "inv", "rol": "  investigador\n\x1b[31m de \u202efallos  "}])

    assert _equipo(proyecto) == (equipo.Miembro("inv", "investigador [31m de fallos"),)
    seccion = _seccion(proyecto, "inv")
    assert "Tu papel en este proyecto: investigador [31m de fallos\n" in seccion + "\n"


def test_solo_un_proyecto_adoptado_tiene_equipo(proyecto):
    (proyecto.parent / "otro").mkdir()
    with pytest.raises(equipo.ProyectoSinAdoptar):
        equipo.fijar("otro", [{"agente": "default", "rol": "principal"}])
    for nombre in ("..", "a/b", ""):
        with pytest.raises(carpeta.ProyectoDesconocido):
            equipo.fijar(nombre, [{"agente": "default", "rol": "principal"}])
    assert set(estado.leer().proyectos) == {str(proyecto)}


@pytest.mark.parametrize("guardado", [
    "no es una lista",
    [],
    [5, None, "x"],
    [{"agente": "../x", "rol": "r"}],
    [{"agente": "inv", "rol": ""}],
    [{"agente": "inv", "rol": 7}],
    [{"rol": "sin agente"}],
])
def test_un_equipo_mal_escrito_a_mano_vuelve_a_ser_el_principal(proyecto, guardado):
    with estado.modificar() as datos:
        datos["proyectos"][str(proyecto)]["equipo"] = guardado

    assert _equipo(proyecto) == equipo.POR_DEFECTO
    assert "Tu papel en este proyecto: principal" in _seccion(proyecto, "default")


def test_de_un_equipo_escrito_a_mano_se_conserva_lo_que_si_sirve(proyecto):
    with estado.modificar() as datos:
        datos["proyectos"][str(proyecto)]["equipo"] = [
            {"agente": "inv", "rol": "investigador"}, {"agente": "inv", "rol": "repetido"}, {"agente": "mal/o", "rol": "x"},
        ]
    assert _equipo(proyecto) == (equipo.Miembro("inv", "investigador"),)


def test_la_api_ensena_el_equipo_y_lo_guarda(cliente, proyecto):
    detalle = cliente.get(f"{BASE}/tienda").json()
    assert detalle["equipo"] == [{"agente": "default", "rol": "principal"}]

    pedido = [{"agente": "default", "rol": "principal"}, {"agente": "inv", "rol": "investigador"}]
    guardado = cliente.put(f"{BASE}/tienda/equipo", json={"equipo": pedido})

    assert guardado.status_code == 200 and guardado.json()["equipo"] == pedido
    assert guardado.json()["situacion"] == adopcion.ADOPTADO
    assert cliente.get(f"{BASE}/tienda").json()["equipo"] == pedido


def test_la_api_rechaza_en_espanol_un_equipo_invalido_o_un_proyecto_sin_adoptar(cliente, proyecto):
    (proyecto.parent / "otro").mkdir()

    malo = cliente.put(f"{BASE}/tienda/equipo", json={"equipo": [{"agente": "fantasma", "rol": "x"}]})
    sin_adoptar = cliente.put(f"{BASE}/otro/equipo", json={"equipo": [{"agente": "default", "rol": "x"}]})
    desconocido = cliente.put(f"{BASE}/no-existe/equipo", json={"equipo": [{"agente": "default", "rol": "x"}]})
    sin_cuerpo = cliente.put(f"{BASE}/tienda/equipo", json=[1])

    assert (malo.status_code, sin_adoptar.status_code, sin_cuerpo.status_code) == (400, 409, 400)
    assert "ya existen" in malo.json()["detail"] and "Adopta el proyecto" in sin_adoptar.json()["detail"]
    assert desconocido.status_code == 404 and "no-existe" in desconocido.json()["detail"]
    # Un proyecto que no existe es eso antes que cualquier otra cosa, también con un equipo inválido.
    assert cliente.put(f"{BASE}/no-existe/equipo", json={"equipo": []}).status_code == 404
    assert cliente.get(f"{BASE}/otro").json()["equipo"] == []  # sin adoptar no hay equipo que enseñar
    assert cliente.get(f"{BASE}/tienda").json()["equipo"] == [{"agente": "default", "rol": "principal"}]


def test_un_proyecto_cuya_carpeta_ya_no_existe_no_guarda_equipo(cliente, proyecto):
    antes = estado.ruta_estado().read_bytes()
    for hijo in sorted(proyecto.rglob("*"), reverse=True):
        hijo.rmdir() if hijo.is_dir() else hijo.unlink()
    proyecto.rmdir()

    respuesta = cliente.put(f"{BASE}/tienda/equipo", json={"equipo": [{"agente": "default", "rol": "x"}]})

    assert respuesta.status_code == 404
    assert estado.ruta_estado().read_bytes() == antes  # no dice que falló habiendo guardado


def test_sin_carpeta_de_proyectos_no_hay_equipo_que_guardar(raiz, cliente):
    with pytest.raises(adopcion.SinCarpeta):
        equipo.fijar("tienda", [{"agente": "default", "rol": "principal"}])
    respuesta = cliente.put(f"{BASE}/tienda/equipo", json={"equipo": [{"agente": "default", "rol": "principal"}]})
    assert respuesta.status_code == 409 and "carpeta de proyectos" in respuesta.json()["detail"]


def test_una_carpeta_de_perfil_a_medio_crear_no_es_un_agente_para_el_equipo(proyecto, raiz):
    # Lo que deja una creación que falló: la carpeta y un .env, sin config.yaml. La pantalla
    # Agentes no lo enseña, así que tampoco puede entrar en un equipo.
    resto = raiz / "profiles" / "a-medias"
    resto.mkdir()
    (resto / ".env").write_text("", encoding="utf-8")

    with pytest.raises(equipo.EquipoInvalido):
        equipo.fijar("tienda", [{"agente": "a-medias", "rol": "x"}])
    assert _equipo(proyecto) == equipo.POR_DEFECTO
