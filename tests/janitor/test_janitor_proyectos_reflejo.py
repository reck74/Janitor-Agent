"""Reflejo de un proyecto adoptado en la lista de proyectos de upstream del agente (F8-12).

Plan ``docs/janitor/plans/proyectos.md``, 3.1 C y riesgo 15: repetir no duplica, dos
aperturas a la vez no duplican, un proyecto de upstream que ya está sobre la carpeta se
reutiliza sin pisarlo, nunca se borra nada y la herramienta del agente lo nombra.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import pytest

from hermes_cli import projects_db as pdb
from janitor.desktop_plugin import api
from janitor.proyectos import adopcion, equipo, estado, reflejo

FICHA = "nombre: Tienda en línea\ninstrucciones: Usa uv.\n"


@pytest.fixture
def raiz(tmp_path, monkeypatch) -> Path:
    r = tmp_path / "raiz"
    r.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(r))
    for agente in ("inv", "fuera"):
        (r / "profiles" / agente).mkdir(parents=True)
        (r / "profiles" / agente / "config.yaml").write_text("{}\n", encoding="utf-8")
    return r


@pytest.fixture
def proyecto(raiz, tmp_path) -> Path:
    base = tmp_path / "proyectos"
    ruta = base / "tienda"
    (ruta / ".janitor").mkdir(parents=True)
    (ruta / ".janitor" / "proyecto.yaml").write_text(FICHA, encoding="utf-8")
    (base / "suelto").mkdir()
    estado.fijar_carpeta(str(base))
    adopcion.adoptar("tienda", adopcion.examinar("tienda").huella)
    equipo.fijar("tienda", [{"agente": "default", "rol": "principal"}, {"agente": "inv", "rol": "investigador"}])
    return Path(os.path.realpath(ruta))


@pytest.fixture
def cliente(raiz):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(api.build_router(), prefix="/api/plugins/janitor")
    return TestClient(app)


def _db(home: Path) -> Path:
    return home / "projects.db"


def _registros(home: Path) -> list:
    with pdb.connect_closing(_db(home)) as conn:
        return pdb.list_projects(conn, include_archived=True)


def _guardado_completo(ruta: Path) -> dict:
    return estado.leer().proyectos[str(ruta)].get("reflejo", {})


def _guardados(ruta: Path) -> dict:
    """Solo los identificadores, por agente."""
    return {agente: valor["id"] for agente, valor in _guardado_completo(ruta).items()}


def _herramienta(home: Path, monkeypatch) -> dict:
    """Lo que ve el agente con su herramienta ``desktop_project list``, en su propio home."""
    from tools import project_tools

    anterior = os.environ["HERMES_HOME"]
    monkeypatch.setenv("HERMES_HOME", str(home))
    try:
        return json.loads(project_tools._handle_project({"action": "list"}))
    finally:
        monkeypatch.setenv("HERMES_HOME", anterior)


def test_repetir_no_duplica_y_la_herramienta_del_agente_nombra_el_proyecto(raiz, proyecto, monkeypatch):
    primero = reflejo.reflejar("tienda", "default")
    segundo = reflejo.reflejar("tienda", "default")

    assert primero.creado and not segundo.creado
    assert primero.id == segundo.id == _guardados(proyecto)["default"]
    registros = _registros(raiz)
    assert [(r.id, r.name, r.primary_path) for r in registros] == [(primero.id, "Tienda en línea", str(proyecto))]

    listado = _herramienta(raiz, monkeypatch)
    assert [(p["name"], p["primary_path"]) for p in listado["projects"]] == [("Tienda en línea", str(proyecto))]
    # Anotar no mueve el proyecto activo del agente: lo comparten sus conversaciones abiertas.
    assert listado["active_id"] is None


def test_cada_agente_tiene_su_registro_en_su_propia_lista(raiz, proyecto, monkeypatch):
    inv = raiz / "profiles" / "inv"
    a1 = reflejo.reflejar("tienda", "default")  # A
    b = reflejo.reflejar("tienda", "inv")  # B
    a2 = reflejo.reflejar("tienda", "default")  # A

    assert a1.id == a2.id
    assert _guardados(proyecto) == {"default": a1.id, "inv": b.id}
    assert [r.id for r in _registros(raiz)] == [a1.id]
    assert [r.id for r in _registros(inv)] == [b.id]
    assert [p["name"] for p in _herramienta(inv, monkeypatch)["projects"]] == ["Tienda en línea"]


def test_dos_aperturas_a_la_vez_no_duplican(raiz, proyecto, monkeypatch):
    # Se ensancha la ventana entre buscar y crear: sin el bloqueo, las dos crearían.
    buscar = reflejo._buscar

    def lento(*args):
        encontrado = buscar(*args)
        time.sleep(0.3)
        return encontrado

    monkeypatch.setattr(reflejo, "_buscar", lento)
    salida = threading.Barrier(2)
    resultados, fallos = [], []

    def abrir():
        salida.wait()
        try:
            resultados.append(reflejo.reflejar("tienda", "default"))
        except Exception as exc:  # pragma: no cover - lo que falle se enseña abajo
            fallos.append(exc)

    hilos = [threading.Thread(target=abrir) for _ in range(2)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(30)

    assert fallos == []
    assert len(_registros(raiz)) == 1
    assert sorted(r.creado for r in resultados) == [False, True]
    assert len({r.id for r in resultados}) == 1


def test_un_proyecto_de_upstream_sobre_la_carpeta_se_reutiliza_sin_pisarlo(raiz, proyecto):
    with pdb.connect_closing(_db(raiz)) as conn:
        a_mano = pdb.create_project(conn, name="Mío", primary_path=str(proyecto), description="lo hice yo", color="red")
        antes = pdb.get_project(conn, a_mano).to_dict()

    hecho = reflejo.reflejar("tienda", "default")

    assert (hecho.id, hecho.nombre, hecho.creado) == (a_mano, "Mío", False)
    assert _guardados(proyecto) == {"default": a_mano}
    assert [r.to_dict() for r in _registros(raiz)] == [antes]


def test_tambien_cuando_la_carpeta_no_es_la_principal_de_ese_proyecto(raiz, proyecto, tmp_path):
    otra = tmp_path / "otra"
    otra.mkdir()
    with pdb.connect_closing(_db(raiz)) as conn:
        varias = pdb.create_project(conn, name="Varias", folders=[str(otra), str(proyecto)], primary_path=str(otra))
        antes = pdb.get_project(conn, varias).to_dict()

    assert reflejo.reflejar("tienda", "default").id == varias
    assert [r.to_dict() for r in _registros(raiz)] == [antes]


def test_uno_archivado_se_respeta_y_no_se_desarchiva(raiz, proyecto):
    with pdb.connect_closing(_db(raiz)) as conn:
        archivado = pdb.create_project(conn, name="Viejo", primary_path=str(proyecto))
        pdb.archive_project(conn, archivado)

    hecho = reflejo.reflejar("tienda", "default")

    assert (hecho.id, hecho.archivado, hecho.creado) == (archivado, True, False)
    assert [(r.id, r.archived) for r in _registros(raiz)] == [(archivado, True)]


def test_el_registro_guardado_manda_aunque_haya_otro_sobre_la_carpeta(raiz, proyecto, tmp_path):
    propio = reflejo.reflejar("tienda", "default").id
    otra = tmp_path / "otra"
    otra.mkdir()
    with pdb.connect_closing(_db(raiz)) as conn:
        # El usuario le dio otra carpeta principal al registro (la del proyecto sigue en él) y
        # después otro proyecto tomó la del proyecto como principal.
        pdb.add_folder(conn, propio, str(otra), is_primary=True)
        pdb.create_project(conn, name="Copia", primary_path=str(proyecto))

    assert reflejo.reflejar("tienda", "default").id == propio


def test_nunca_borra_ni_toca_un_registro_que_ya_no_esta_sobre_la_carpeta(raiz, proyecto, tmp_path):
    viejo = reflejo.reflejar("tienda", "default").id
    otra = tmp_path / "otra"
    otra.mkdir()
    with pdb.connect_closing(_db(raiz)) as conn:
        # El usuario lo llevó a otra carpeta: ya no es el reflejo de este proyecto.
        pdb.add_folder(conn, viejo, str(otra), is_primary=True)
        pdb.remove_folder(conn, viejo, str(proyecto))
        movido = pdb.get_project(conn, viejo).to_dict()

    nuevo = reflejo.reflejar("tienda", "default")

    assert nuevo.creado and nuevo.id != viejo
    assert _guardados(proyecto) == {"default": nuevo.id}
    assert next(r for r in _registros(raiz) if r.id == viejo).to_dict() == movido

    # Retirar la adopción no borra ningún registro de upstream.
    adopcion.retirar("tienda")
    assert {r.id for r in _registros(raiz)} == {viejo, nuevo.id}


@pytest.mark.parametrize("caso", ["sin_adoptar", "por_revisar", "fuera_del_equipo", "agente_borrado", "nombre_raro"])
def test_lo_que_no_se_anota_no_crea_nada(raiz, proyecto, caso):
    nombre, agente = "tienda", "default"
    if caso == "sin_adoptar":
        nombre = "suelto"
    elif caso == "por_revisar":
        (proyecto / ".janitor" / "proyecto.yaml").write_text(FICHA + "obrero: codex\n", encoding="utf-8")
    elif caso == "fuera_del_equipo":
        agente = "fuera"
    elif caso == "agente_borrado":
        agente = "inv"
        for archivo in (raiz / "profiles" / "inv").iterdir():
            archivo.unlink()
        (raiz / "profiles" / "inv").rmdir()
    else:
        agente = "../inv"
    antes = estado.ruta_estado().read_bytes()

    with pytest.raises(reflejo.NoSeRefleja):
        reflejo.reflejar(nombre, agente)

    assert estado.ruta_estado().read_bytes() == antes
    assert not _db(raiz).exists()
    assert not (raiz / "profiles" / "fuera" / "projects.db").exists()
    assert caso != "agente_borrado" or not (raiz / "profiles" / "inv").exists()


def test_la_ruta_de_la_app_anota_y_explica_en_espanol_lo_que_rechaza(cliente, raiz, proyecto):
    url = "/api/plugins/janitor/proyectos/{}/reflejo"

    bien = cliente.post(url.format("tienda"), json={"agente": "inv"})
    assert bien.status_code == 200
    assert bien.json() == {"id": _guardados(proyecto)["inv"], "nombre": "Tienda en línea", "creado": True,
                           "creado_por_janitor": True, "archivado": False}

    fuera = cliente.post(url.format("tienda"), json={"agente": "fuera"})
    assert (fuera.status_code, fuera.json()["detail"]) == (409, "Ese agente no está en el equipo de este proyecto")
    sin_adoptar = cliente.post(url.format("suelto"), json={"agente": "default"})
    assert sin_adoptar.status_code == 409 and "adoptado" in sin_adoptar.json()["detail"]
    assert cliente.post(url.format("no-existe"), json={"agente": "default"}).status_code == 404
    assert cliente.post(url.format("tienda"), json=["inv"]).status_code == 400


def test_una_lista_de_proyectos_del_agente_ilegible_se_explica_y_no_cambia_el_estado(cliente, raiz, proyecto):
    _db(raiz).write_bytes(b"esto no es una base de datos" * 100)
    antes = estado.ruta_estado().read_bytes()

    respuesta = cliente.post("/api/plugins/janitor/proyectos/tienda/reflejo", json={"agente": "default"})

    assert respuesta.status_code == 503
    assert respuesta.json()["detail"] == "No se pudo leer ni escribir la lista de proyectos del agente «default»"
    assert estado.ruta_estado().read_bytes() == antes


def test_se_guarda_si_el_registro_lo_creo_janitor_y_sobrevive_a_repetir(raiz, proyecto):
    inv = raiz / "profiles" / "inv"
    with pdb.connect_closing(_db(inv)) as conn:
        ajeno = pdb.create_project(conn, name="Del usuario", primary_path=str(proyecto))

    for _ in range(2):
        propio = reflejo.reflejar("tienda", "default")
        de_otro = reflejo.reflejar("tienda", "inv")
        assert (propio.creado_por_janitor, de_otro.creado_por_janitor, de_otro.id) == (True, False, ajeno)
        assert _guardado_completo(proyecto) == {
            "default": {"id": propio.id, "creado_por_janitor": True},
            "inv": {"id": ajeno, "creado_por_janitor": False},
        }


def test_un_identificador_guardado_con_el_formato_anterior_se_sigue_leyendo(raiz, proyecto):
    creado = reflejo.reflejar("tienda", "default").id
    with estado.modificar() as datos:
        datos["proyectos"][str(proyecto)]["reflejo"] = {"default": creado}  # id suelto: no se sabe quién lo creó

    otra_vez = reflejo.reflejar("tienda", "default")

    assert (otra_vez.id, otra_vez.creado, otra_vez.creado_por_janitor) == (creado, False, None)
    assert _guardado_completo(proyecto) == {"default": {"id": creado, "creado_por_janitor": None}}
    assert len(_registros(raiz)) == 1


@pytest.mark.parametrize("nombre, esperado", [
    ("Tienda\n\tde\r\n  barrio", "Tienda de barrio"),
    ("x" * 20014, "x" * 79 + "…"),
    ("\u202e\u200b", "tienda"),  # solo caracteres engañosos: queda vacío y vale el de la carpeta
], ids=["saltos", "largo", "vacio"])
def test_el_nombre_de_la_ficha_llega_en_una_linea_corta(raiz, proyecto, nombre, esperado):
    (proyecto / ".janitor" / "proyecto.yaml").write_text(
        "nombre: " + json.dumps(nombre) + "\n", encoding="utf-8")
    adopcion.adoptar("tienda", adopcion.examinar("tienda").huella)

    reflejo.reflejar("tienda", "default")

    [registro] = _registros(raiz)
    assert registro.name == esperado


def _antiguedad(home: Path, orden: list[str]) -> None:
    with pdb.connect_closing(_db(home)) as conn, pdb.write_txn(conn):
        for segundos, pid in enumerate(orden):
            conn.execute("UPDATE projects SET created_at = ? WHERE id = ?", (1000 + segundos, pid))


def test_entre_varios_sobre_la_carpeta_gana_el_que_la_tiene_como_principal(raiz, proyecto, tmp_path):
    otra = tmp_path / "otra"
    otra.mkdir()
    with pdb.connect_closing(_db(raiz)) as conn:
        secundaria = pdb.create_project(conn, name="Secundaria", folders=[str(otra), str(proyecto)], primary_path=str(otra))
        principal = pdb.create_project(conn, name="Principal", primary_path=str(proyecto))
    _antiguedad(raiz, [secundaria, principal])  # la de la carpeta secundaria es la más antigua

    assert reflejo.reflejar("tienda", "default").id == principal


def test_sin_ninguno_como_principal_gana_el_mas_antiguo(raiz, proyecto, tmp_path):
    for nombre in ("a", "b"):
        (tmp_path / nombre).mkdir()
    with pdb.connect_closing(_db(raiz)) as conn:
        nuevo = pdb.create_project(conn, name="Nuevo", folders=[str(tmp_path / "a"), str(proyecto)], primary_path=str(tmp_path / "a"))
        viejo = pdb.create_project(conn, name="Viejo", folders=[str(tmp_path / "b"), str(proyecto)], primary_path=str(tmp_path / "b"))
    _antiguedad(raiz, [viejo, nuevo])

    assert reflejo.reflejar("tienda", "default").id == viejo


def test_si_upstream_rechaza_crearlo_porque_otro_lo_anoto_se_reutiliza(raiz, proyecto, monkeypatch):
    crear = pdb.create_project
    ganador = []

    def otro_se_adelanto(conn, **kw):
        ganador.append(crear(conn, name="Del agente", primary_path=kw["primary_path"]))
        return crear(conn, **kw)  # upstream: «folder already belongs to project …»

    monkeypatch.setattr(pdb, "create_project", otro_se_adelanto)
    hecho = reflejo.reflejar("tienda", "default")

    assert (hecho.id, hecho.creado, hecho.creado_por_janitor) == (ganador[0], False, False)
    assert len(_registros(raiz)) == 1


def test_si_upstream_rechaza_crearlo_sin_motivo_conocido_se_explica_en_espanol(cliente, raiz, proyecto, monkeypatch):
    def rechaza(conn, **kw):
        raise ValueError("project name must not be empty")

    monkeypatch.setattr(pdb, "create_project", rechaza)
    antes = estado.ruta_estado().read_bytes()

    respuesta = cliente.post("/api/plugins/janitor/proyectos/tienda/reflejo", json={"agente": "default"})

    assert (respuesta.status_code, respuesta.json()["detail"]) == (409, "La lista de proyectos del agente no admitió este proyecto")
    assert estado.ruta_estado().read_bytes() == antes
