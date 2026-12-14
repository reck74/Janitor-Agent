"""Tareas de un proyecto: una lista por proyecto que nadie ejecuta (F8-13).

Plan ``docs/janitor/plans/proyectos.md``, 4.4 y F8-13: crear y mover tarjetas desde la app;
ninguna se ejecuta con el dispatcher activo y un agente por defecto configurado; ninguna
copia de trabajo ni rama creada; un proyecto con acentos tiene su lista. La lista se guarda
fuera del kanban de upstream (``janitor/proyectos/tareas.py`` explica por qué).
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import quote

import pytest

from janitor.desktop_plugin import api
from janitor.proyectos import adopcion, estado, tareas

BASE = "/api/plugins/janitor/proyectos"
FICHA = "nombre: Tienda en línea\n"


@pytest.fixture
def raiz(tmp_path, monkeypatch) -> Path:
    r = tmp_path / "raiz"
    r.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(r))
    return r


@pytest.fixture
def cliente(raiz):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(api.build_router(), prefix="/api/plugins/janitor")
    return TestClient(app)


@pytest.fixture
def proyectos(raiz, tmp_path) -> Path:
    base = tmp_path / "proyectos"
    base.mkdir()
    estado.fijar_carpeta(str(base))
    return Path(os.path.realpath(base))


def _proyecto(proyectos: Path, nombre: str, *, adoptar: bool = True) -> Path:
    ruta = proyectos / nombre
    (ruta / ".janitor").mkdir(parents=True)
    (ruta / ".janitor" / "proyecto.yaml").write_text(FICHA, encoding="utf-8")
    if adoptar:
        adopcion.adoptar(nombre, adopcion.examinar(nombre).huella)
    return ruta


def _url(nombre: str, resto: str = "") -> str:
    return f"{BASE}/{nombre if nombre.startswith('%') else quote(nombre, safe='')}/tareas{resto}"


def _crear(cliente, nombre: str, titulo: str) -> dict:
    respuesta = cliente.post(_url(nombre), json={"titulo": titulo})
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["tarjetas"][-1]


def _mover(cliente, nombre: str, tarea: str, **cambios):
    return cliente.put(_url(nombre, f"/{tarea}"), json=cambios)


def _por_columna(respuesta) -> dict:
    vista = {}
    for t in respuesta.json()["tarjetas"]:
        if not t["archivada"]:
            vista.setdefault(t["columna"], []).append(t["titulo"])
    return vista


def _archivo(raiz: Path) -> bytes:
    return (raiz / estado.ARCHIVO).read_bytes()


def test_se_crean_y_se_mueven_tarjetas_entre_columnas(cliente, proyectos):
    _proyecto(proyectos, "tienda")
    vacia = cliente.get(_url("tienda"))
    assert vacia.status_code == 200
    assert vacia.json()["tarjetas"] == []
    assert [c["titulo"] for c in vacia.json()["columnas"]] == ["Por hacer", "En curso", "Hecha"]

    carrito = _crear(cliente, "tienda", "Arreglar el carrito")
    pagos = _crear(cliente, "tienda", "Revisar pagos")
    _crear(cliente, "tienda", "Probar en móvil")
    assert carrito["columna"] == pagos["columna"] == "por_hacer"

    assert _mover(cliente, "tienda", carrito["id"], columna="en_curso").status_code == 200
    assert _mover(cliente, "tienda", pagos["id"], columna="hecha").status_code == 200
    # Mover al final de la columna: el último movido queda debajo.
    assert _mover(cliente, "tienda", carrito["id"], columna="por_hacer").status_code == 200
    assert _por_columna(cliente.get(_url("tienda"))) == {
        "por_hacer": ["Probar en móvil", "Arreglar el carrito"],
        "hecha": ["Revisar pagos"],
    }

    assert _mover(cliente, "tienda", pagos["id"], titulo="Revisar pagos con tarjeta").status_code == 200
    archivar = _mover(cliente, "tienda", carrito["id"], archivada=True)
    assert archivar.status_code == 200
    assert _por_columna(archivar) == {"por_hacer": ["Probar en móvil"], "hecha": ["Revisar pagos con tarjeta"]}
    # Archivar no borra: sigue en la lista, marcada, y se puede deshacer.
    assert [t["titulo"] for t in archivar.json()["tarjetas"] if t["archivada"]] == ["Arreglar el carrito"]
    assert _mover(cliente, "tienda", carrito["id"], archivada=False).status_code == 200
    assert "Arreglar el carrito" in _por_columna(cliente.get(_url("tienda")))["por_hacer"]


def test_el_titulo_es_texto_del_usuario_limpio_y_en_una_linea(cliente, proyectos):
    _proyecto(proyectos, "tienda")
    hecha = _crear(cliente, "tienda", "  Tarea\x1b[31m roja\n con‮ salto  ")
    assert hecha["titulo"] == "Tarea[31m roja con salto"

    # Lo que alguien escribió a mano en el estado tampoco llega sin limpiar.
    with estado.modificar() as datos:
        datos["tareas"][str(proyectos / "tienda")]["tarjetas"].append(
            {"id": "t_00000000abcd", "titulo": "a mano​\x07", "columna": "inventada"})
        datos["tareas"][str(proyectos / "tienda")]["tarjetas"].append({"id": "../x", "titulo": "rara"})
    tarjetas = cliente.get(_url("tienda")).json()["tarjetas"]
    assert [(t["titulo"], t["columna"]) for t in tarjetas] == [(hecha["titulo"], "por_hacer"), ("a mano", "por_hacer")]


def test_abrir_la_lista_no_escribe_nada(cliente, raiz, proyectos):
    _proyecto(proyectos, "tienda")
    antes = _archivo(raiz)
    assert cliente.get(_url("tienda")).json()["tarjetas"] == []
    assert _archivo(raiz) == antes


def test_solo_un_proyecto_adoptado_y_sin_cambios_por_revisar_tiene_tareas(cliente, raiz, proyectos):
    _proyecto(proyectos, "suelto", adoptar=False)
    tienda = _proyecto(proyectos, "tienda")
    tarea = _crear(cliente, "tienda", "Algo")
    (tienda / ".janitor" / "proyecto.yaml").write_text("nombre: Otra cosa\n", encoding="utf-8")  # «por revisar»
    antes = _archivo(raiz)

    for nombre in ("suelto", "tienda"):
        for respuesta in (cliente.get(_url(nombre)), cliente.post(_url(nombre), json={"titulo": "x"}),
                          _mover(cliente, nombre, tarea["id"], columna="hecha")):
            assert respuesta.status_code == 409, (nombre, respuesta.text)
            assert respuesta.json()["detail"] == "Solo un proyecto adoptado y sin cambios por revisar tiene tareas"
    for nombre in ("noexiste", "%2e%2e", "a%2Fb", ".oculto"):
        assert cliente.get(_url(nombre)).status_code == 404, nombre
        assert cliente.post(_url(nombre), json={"titulo": "x"}).status_code == 404, nombre
    assert _archivo(raiz) == antes


def test_retirar_la_adopcion_conserva_la_lista_y_vuelve_al_adoptar(cliente, raiz, proyectos):
    _proyecto(proyectos, "tienda")
    _crear(cliente, "tienda", "Arreglar el carrito")
    antes = cliente.get(_url("tienda")).json()

    assert adopcion.retirar("tienda")
    assert cliente.get(_url("tienda")).status_code == 409
    assert str(proyectos / "tienda") in estado.contenido()["tareas"]

    adopcion.adoptar("tienda", adopcion.examinar("tienda").huella)
    assert cliente.get(_url("tienda")).json() == antes


def test_un_proyecto_con_acentos_tiene_su_lista_sin_mezclarse_con_uno_parecido(cliente, proyectos):
    # Nombres que difieren en algo más que mayúsculas: valen en cualquier sistema de archivos.
    for nombre in ("Diseño Web", "diseno-web", "Diseño Móvil"):
        _proyecto(proyectos, nombre)
    _crear(cliente, "Diseño Web", "Logo")
    _crear(cliente, "diseno-web", "Menú")

    assert _por_columna(cliente.get(_url("Diseño Web"))) == {"por_hacer": ["Logo"]}
    assert _por_columna(cliente.get(_url("diseno-web"))) == {"por_hacer": ["Menú"]}
    assert cliente.get(_url("Diseño Móvil")).json()["tarjetas"] == []
    assert cliente.get(_url("Diseño Web")).json()["proyecto"] == "Diseño Web"


@pytest.mark.platforms("linux")  # dos carpetas que solo difieren en mayúsculas no caben en macOS ni Windows
def test_dos_proyectos_que_solo_difieren_en_mayusculas_tienen_listas_separadas(cliente, proyectos):
    for nombre in ("Diseño Web", "Diseño web"):
        _proyecto(proyectos, nombre)
    _crear(cliente, "Diseño Web", "Logo")

    assert _por_columna(cliente.get(_url("Diseño Web"))) == {"por_hacer": ["Logo"]}
    assert cliente.get(_url("Diseño web")).json()["tarjetas"] == []


def test_el_titulo_cambiado_se_guarda_limpio_y_sin_espacios_dobles(cliente, raiz, proyectos):
    _proyecto(proyectos, "tienda")
    tarea = _crear(cliente, "tienda", "a \x07 b")
    assert tarea["titulo"] == "a b"
    assert _mover(cliente, "tienda", tarea["id"], titulo="  nuevo\x1b \u2028 título\u202e ").status_code == 200
    # Lo guardado, no solo lo enseñado, va limpio.
    guardada = estado.contenido()["tareas"][str(proyectos / "tienda")]["tarjetas"][0]
    assert guardada["titulo"] == "nuevo título"
    otra = _crear(cliente, "tienda", "c \x07 d")
    assert [t["titulo"] for t in estado.contenido()["tareas"][str(proyectos / "tienda")]["tarjetas"]] == ["nuevo título", "c d"]
    assert otra["titulo"] == "c d"


def test_el_tope_cuenta_las_tareas_sin_archivar_y_nunca_deja_el_proyecto_atascado(cliente, raiz, proyectos, monkeypatch):
    monkeypatch.setattr(tareas, "TOPE_TARJETAS", 3)
    _proyecto(proyectos, "tienda")
    hechas = [_crear(cliente, "tienda", f"T{i}") for i in range(3)]
    antes = _archivo(raiz)
    lleno = cliente.post(_url("tienda"), json={"titulo": "una más"})
    assert lleno.status_code == 400
    assert lleno.json()["detail"] == "Este proyecto ya tiene 3 tareas sin archivar, el máximo; archiva alguna antes"
    assert _archivo(raiz) == antes

    # Archivar libera sitio: se puede seguir añadiendo, sin borrar nada.
    assert _mover(cliente, "tienda", hechas[0]["id"], archivada=True).status_code == 200
    assert cliente.post(_url("tienda"), json={"titulo": "una más"}).status_code == 200
    # Recuperar la archivada respeta el mismo tope.
    antes = _archivo(raiz)
    recuperar = _mover(cliente, "tienda", hechas[0]["id"], archivada=False)
    assert recuperar.status_code == 400
    assert recuperar.json()["detail"].startswith("Este proyecto ya tiene 3 tareas sin archivar")
    assert _archivo(raiz) == antes
    # Muchas archivadas no bloquean nunca: 3 activas, 3 archivadas, y se añade tras archivar otra.
    for t in hechas[1:]:
        assert _mover(cliente, "tienda", t["id"], archivada=True).status_code == 200
    assert cliente.post(_url("tienda"), json={"titulo": "otra"}).status_code == 200
    vista = cliente.get(_url("tienda")).json()["tarjetas"]
    assert len(vista) == 5 and sum(t["archivada"] for t in vista) == 3


def test_una_tarjeta_ilegible_no_se_puede_cambiar(cliente, raiz, proyectos):
    _proyecto(proyectos, "tienda")
    _crear(cliente, "tienda", "Buena")
    with estado.modificar() as datos:
        datos["tareas"][str(proyectos / "tienda")]["tarjetas"].append({"id": "t_000000000abc", "titulo": ""})
    antes = _archivo(raiz)
    respuesta = _mover(cliente, "tienda", "t_000000000abc", columna="hecha")
    assert respuesta.status_code == 404
    assert _archivo(raiz) == antes


def test_la_adopcion_se_comprueba_bajo_el_bloqueo(cliente, raiz, proyectos):
    """Si otra ventana retira la adopción mientras se crea una tarea, la tarea no se guarda."""
    _proyecto(proyectos, "tienda")
    resultado = {}

    def crear():
        try:
            tareas.crear("tienda", "llega tarde")
            resultado["ok"] = True
        except tareas.SinTareas:
            resultado["rechazada"] = True

    with estado.modificar():  # la otra ventana tiene el estado
        hilo = threading.Thread(target=crear)
        hilo.start()
        time.sleep(0.3)  # el hilo ya ha llamado a crear y espera el bloqueo
        assert adopcion.retirar("tienda")
    hilo.join()
    assert resultado == {"rechazada": True}
    assert str(proyectos / "tienda") not in (estado.contenido().get("tareas") or {})


@pytest.mark.parametrize(("pedido", "codigo"), [
    ({"titulo": ""}, 400),
    ({"titulo": "   \n "}, 400),
    ({"titulo": "x" * (tareas.TOPE_TITULO + 1)}, 400),
    ({"titulo": 3}, 400),
    ({}, 400),
])
def test_una_tarea_sin_titulo_valido_se_rechaza_en_espanol(cliente, raiz, proyectos, pedido, codigo):
    _proyecto(proyectos, "tienda")
    antes = _archivo(raiz)
    respuesta = cliente.post(_url("tienda"), json=pedido)
    assert respuesta.status_code == codigo
    assert respuesta.json()["detail"].startswith("La tarea necesita un título")
    assert _archivo(raiz) == antes


@pytest.mark.parametrize("cambios", [
    {"columna": "lista"}, {"columna": None}, {"archivada": "si"}, {"titulo": ""},
    {"asignado": "default"}, {"columna": "hecha", "agente": "default"}, {},
])
def test_un_cambio_que_no_se_puede_guardar_se_rechaza_sin_tocar_nada(cliente, raiz, proyectos, cambios):
    _proyecto(proyectos, "tienda")
    tarea = _crear(cliente, "tienda", "Algo")
    antes = _archivo(raiz)
    respuesta = _mover(cliente, "tienda", tarea["id"], **cambios)
    assert respuesta.status_code == 400
    assert _archivo(raiz) == antes


def test_una_tarea_que_no_existe_o_un_cuerpo_raro_se_explican_en_espanol(cliente, proyectos):
    _proyecto(proyectos, "tienda")
    _proyecto(proyectos, "otro")
    ajena = _crear(cliente, "otro", "De otro proyecto")
    for tarea in ("t_000000000000", ajena["id"], "T_" + ajena["id"][2:], "x"):
        respuesta = _mover(cliente, "tienda", tarea, columna="hecha")
        assert respuesta.status_code == 404, tarea
        assert respuesta.json()["detail"] == "Esa tarea ya no existe en este proyecto"
    for cuerpo in ([1], "texto", None):
        assert cliente.post(_url("tienda"), json=cuerpo).status_code == 400
        assert cliente.put(_url("tienda", f"/{ajena['id']}"), json=cuerpo).status_code == 400


def test_una_lista_ilegible_se_explica_y_no_se_pisa(cliente, raiz, proyectos):
    _proyecto(proyectos, "tienda")
    with estado.modificar() as datos:
        datos["tareas"] = ["esto no es"]
    antes = _archivo(raiz)
    for respuesta in (cliente.get(_url("tienda")), cliente.post(_url("tienda"), json={"titulo": "x"})):
        assert respuesta.status_code == 500
        assert "tareas" in respuesta.json()["detail"]
    assert _archivo(raiz) == antes


def test_la_lista_sale_de_la_raiz_aunque_la_peticion_llegue_con_otro_agente(cliente, raiz, proyectos, monkeypatch):
    _proyecto(proyectos, "tienda")
    otro = raiz / "profiles" / "inv"
    otro.mkdir(parents=True)
    vistas = []
    for i, home in enumerate((raiz, otro, raiz)):  # A→B→A
        monkeypatch.setenv("HERMES_HOME", str(home))
        _crear(cliente, "tienda", f"Desde {i}")
        vistas.append(cliente.get(_url("tienda")).json())
    assert [t["titulo"] for t in vistas[2]["tarjetas"]] == ["Desde 0", "Desde 1", "Desde 2"]
    assert vistas[1]["tarjetas"] == vistas[2]["tarjetas"][:2]
    assert not (otro / estado.ARCHIVO).exists()


def test_dos_ventanas_que_crean_a_la_vez_no_pierden_tareas(cliente, proyectos, monkeypatch):
    _proyecto(proyectos, "tienda")
    # Se ensancha la ventana entre leer y guardar: sin el bloqueo, una pisaría a la otra.
    comprobar = tareas._ruta_vigente

    def lento(*args):
        ruta = comprobar(*args)
        time.sleep(0.005)
        return ruta

    monkeypatch.setattr(tareas, "_ruta_vigente", lento)
    errores = []

    def crear(prefijo):
        try:
            for i in range(8):
                tareas.crear("tienda", f"{prefijo} {i}")
        except Exception as exc:  # pragma: no cover - se informa abajo
            errores.append(exc)

    hilos = [threading.Thread(target=crear, args=(p,)) for p in ("A", "B")]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert not errores
    titulos = [t.titulo for t in tareas.leer("tienda").tarjetas]
    assert sorted(titulos) == sorted([f"{p} {i}" for p in "AB" for i in range(8)])


# --- La aceptación central: el dispatcher de upstream, de verdad, no las toca -----------


def _git(repo: Path, *args: str) -> str:
    # Sin ganchos del usuario: una carpeta vacía propia (``/dev/null`` no existe en Windows).
    ganchos = repo.parent / ".sin-ganchos"
    ganchos.mkdir(exist_ok=True)
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", f"core.hooksPath={ganchos}", *args],
        check=True, capture_output=True, text=True,
    ).stdout


def _tarjetas_del_kanban(kb, kbc) -> dict:
    todas = {}
    for tablero in kb.list_boards():
        with kbc.connect_closing(board=tablero["slug"]) as conn:
            for t in kb.list_tasks(conn, include_archived=True):
                todas[t.id] = (tablero["slug"], t.title, t.status, t.assignee)
    return todas


def test_un_ciclo_real_del_dispatcher_con_agente_por_defecto_no_ejecuta_ninguna_tarea(cliente, raiz, proyectos, monkeypatch):
    from hermes_cli import kanban_db as kb
    from hermes_cli import kanban_db_connect as kbc
    from hermes_cli import kanban_db_dispatch as kbd
    from hermes_cli.config import load_config

    # Lo que hace el usuario que configuró el kanban: un agente por defecto para lo que llegue sin asignar.
    (raiz / "config.yaml").write_text("kanban:\n  default_assignee: default\n  dispatch_in_gateway: true\n", encoding="utf-8")
    por_defecto = load_config()["kanban"]["default_assignee"]
    assert por_defecto == "default"
    # Sin presión de memoria inventada por la máquina que corre la prueba (la costura de upstream).
    monkeypatch.setattr(kbd, "_system_memory_sample", lambda: {})

    tienda = _proyecto(proyectos, "Tienda Ñandú")
    _git(tienda, "init", "-q", "-b", "main")
    _git(tienda, "commit", "-q", "--allow-empty", "-m", "inicio")
    ramas = _git(tienda, "for-each-ref", "--format=%(refname)")
    copias = _git(tienda, "worktree", "list", "--porcelain")

    # Una tarjeta de control, sin asignar, en el kanban: demuestra que el dispatcher está vivo.
    with kbc.connect_closing() as conn:
        control = kb.create_task(conn, title="control sin asignar")
    tableros = [b["slug"] for b in kb.list_boards()]
    kanban_antes = _tarjetas_del_kanban(kb, kbc)

    # Tarjetas de Janitor en las tres columnas, desde la API de la app.
    for titulo in ("Por hacer", "En curso", "Hecha"):
        _crear(cliente, "Tienda Ñandú", titulo)
    lista = cliente.get(_url("Tienda Ñandú")).json()["tarjetas"]
    _mover(cliente, "Tienda Ñandú", lista[1]["id"], columna="en_curso")
    _mover(cliente, "Tienda Ñandú", lista[2]["id"], columna="hecha")
    tareas_antes = cliente.get(_url("Tienda Ñandú")).json()
    estado_antes = _archivo(raiz)
    # Janitor no ha creado ni tableros ni tarjetas de kanban.
    assert [b["slug"] for b in kb.list_boards()] == tableros
    assert _tarjetas_del_kanban(kb, kbc) == kanban_antes

    lanzadas = []

    def lanzar(task, workspace, board=None):  # el lanzamiento del proceso se intercepta
        lanzadas.append((task.id, task.title, task.assignee, workspace))
        return None

    for tablero in kb.list_boards():
        with kbc.connect_closing(board=tablero["slug"]) as conn:
            for _ in range(2):  # dos ciclos: lo que uno promueve, el siguiente lo lanzaría
                kbd.dispatch_once(conn, board=tablero["slug"], spawn_fn=lanzar, default_assignee=por_defecto)

    # El dispatcher estaba activo: la tarjeta de control recibió el agente por defecto y se lanzó.
    assert [(i, a) for i, _, a, _ in lanzadas] == [(control, "default")]
    # Las de Janitor: ni asignadas, ni movidas, ni lanzadas.
    assert _archivo(raiz) == estado_antes
    assert cliente.get(_url("Tienda Ñandú")).json() == tareas_antes
    assert {i for i in _tarjetas_del_kanban(kb, kbc)} == {control}
    # Ninguna copia de trabajo ni rama en el proyecto.
    assert _git(tienda, "for-each-ref", "--format=%(refname)") == ramas
    assert _git(tienda, "worktree", "list", "--porcelain") == copias
    assert not (tienda / ".worktrees").exists()
