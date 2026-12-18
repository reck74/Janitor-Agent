"""Sesiones de un proyecto en todos los agentes (F8-02)."""

from __future__ import annotations

from pathlib import Path

import pytest

from janitor.proyectos import sesiones
from persistence.conversation.sessions import NewSession
from persistence_assembly import open_persistence, profile_scope


@pytest.fixture
def raiz(tmp_path, monkeypatch) -> Path:
    r = tmp_path / "raiz"
    r.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(r))
    return r


def _agente(raiz: Path, nombre: str) -> Path:
    home = raiz if nombre == "default" else raiz / "profiles" / nombre
    home.mkdir(parents=True, exist_ok=True)
    return home


def _sesion(home: Path, sid: str, cwd: str | None, titulo: str = "", oculta: bool = False, archivada: bool = False,
            origen: str = "desktop") -> None:
    with open_persistence(profile_scope(home=home)) as db:
        db.sessions.create(NewSession(session_id=sid, source=origen, cwd=cwd, model="modelo-x"))
        if titulo:
            db.sessions.set_title(sid, titulo)
        if oculta:
            db.sessions.set_hidden(sid, True)
        if archivada:
            db.sessions.set_archived(sid, True)


def _ids(resultado: sesiones.Sesiones) -> set[tuple[str, str]]:
    return {(s.agente, s.id) for s in resultado.sesiones}


def test_junta_las_sesiones_del_proyecto_de_todos_los_agentes(raiz, monkeypatch):
    a, b = _agente(raiz, "default"), _agente(raiz, "inv")
    _sesion(a, "a1", "/p/foo", titulo="Arreglo de foo")
    _sesion(a, "a2", "/p/otro")
    _sesion(b, "b1", "/p/foo/src/modulo")
    _sesion(b, "b2", None)

    esperado = {("default", "a1"), ("inv", "b1")}
    # El resultado no depende del agente que atiende la llamada (A→B→A).
    for activo in (a, b, a):
        monkeypatch.setenv("HERMES_HOME", str(activo))
        resultado = sesiones.listar("/p/foo")
        assert _ids(resultado) == esperado
        assert resultado.sin_leer == ()

    por_id = {s.id: s for s in sesiones.listar("/p/foo").sesiones}
    assert por_id["a1"].titulo == "Arreglo de foo"
    assert por_id["a1"].carpeta == "/p/foo"
    assert por_id["b1"].carpeta == "/p/foo/src/modulo"
    assert por_id["b1"].ultima_actividad >= por_id["b1"].iniciada > 0


def test_un_proyecto_no_atrapa_las_sesiones_de_otro_con_nombre_parecido(raiz):
    home = _agente(raiz, "default")
    _sesion(home, "s1", "/p/foo")
    _sesion(home, "s2", "/p/foobar")
    _sesion(home, "s3", "/p/foo_bar")
    _sesion(home, "s4", "/p/fo")
    _sesion(home, "s5", "/p/f%o")
    _sesion(home, "s6", "/p")

    assert _ids(sesiones.listar("/p/foo")) == {("default", "s1")}
    assert _ids(sesiones.listar("/p/foo/")) == {("default", "s1")}
    # ``%`` y ``_`` son caracteres normales en un nombre de carpeta, no comodines.
    assert _ids(sesiones.listar("/p/f%o")) == {("default", "s5")}
    assert _ids(sesiones.listar("/p/foo_bar")) == {("default", "s3")}


def test_las_sesiones_ocultas_y_archivadas_no_salen(raiz):
    home = _agente(raiz, "default")
    _sesion(home, "visible", "/p/foo")
    _sesion(home, "oculta", "/p/foo", oculta=True)
    _sesion(home, "archivada", "/p/foo", archivada=True)
    assert _ids(sesiones.listar("/p/foo")) == {("default", "visible")}


def test_una_base_que_no_abre_no_esconde_las_de_los_demas(raiz):
    _sesion(_agente(raiz, "default"), "a1", "/p/foo")
    roto = _agente(raiz, "roto")
    basura = b"esto no es sqlite" * 50
    (roto / "state.db").write_bytes(basura)
    _agente(raiz, "nuevo")  # sin base: aún no ha conversado

    resultado = sesiones.listar("/p/foo")

    assert _ids(resultado) == {("default", "a1")}
    assert resultado.sin_leer == ("roto",)
    # Leer la lista no repara, mueve ni reescribe la base de otro agente.
    assert (roto / "state.db").read_bytes() == basura
    assert sorted(p.name for p in roto.iterdir()) == ["state.db"]
    assert not (raiz / "profiles" / "nuevo" / "state.db").exists()


def test_devuelve_las_mas_recientes_hasta_el_limite(raiz):
    a, b = _agente(raiz, "default"), _agente(raiz, "inv")
    for i in range(4):
        _sesion(a, f"a{i}", "/p/foo")
        _sesion(b, f"b{i}", "/p/foo")

    todas = sesiones.listar("/p/foo").sesiones
    assert len(todas) == 8
    actividad = [s.ultima_actividad for s in todas]
    assert actividad == sorted(actividad, reverse=True)

    recortada = sesiones.listar("/p/foo", limite=3).sesiones
    assert recortada == todas[:3]


def test_sin_sesiones_devuelve_una_lista_vacia(raiz):
    _agente(raiz, "default")
    assert sesiones.listar("/p/foo") == sesiones.Sesiones(sesiones=())


def test_las_mayusculas_distinguen_proyectos(raiz):
    home = _agente(raiz, "default")
    _sesion(home, "minus", "/p/foo/src")
    _sesion(home, "mayus", "/p/Foo/src")
    _sesion(home, "todas", "/p/FOO")

    assert _ids(sesiones.listar("/p/foo")) == {("default", "minus")}
    assert _ids(sesiones.listar("/p/Foo")) == {("default", "mayus")}
    assert set(sesiones.resumir("/p").por_proyecto) == {"foo", "Foo", "FOO"}


def test_solo_salen_las_conversaciones_del_usuario(raiz):
    home = _agente(raiz, "default")
    _sesion(home, "app", "/p/foo")
    _sesion(home, "telegram", "/p/foo", origen="telegram")
    for interno in ("kanban", "tool", "oneshot", "cron"):
        _sesion(home, interno, "/p/foo", origen=interno)

    resultado = sesiones.listar("/p/foo")

    assert {s.id: s.origen for s in resultado.sesiones} == {"app": "desktop", "telegram": "telegram"}
    assert {s.modelo for s in resultado.sesiones} == {"modelo-x"}
    assert sesiones.resumir("/p").por_proyecto["foo"].sesiones == 2


@pytest.mark.parametrize("carpeta", ["", "/", "   ", None])
def test_una_carpeta_vacia_no_devuelve_las_sesiones_de_todo_el_mundo(raiz, carpeta):
    _sesion(_agente(raiz, "default"), "s1", "/p/foo")
    with pytest.raises(ValueError):
        sesiones.listar(carpeta)
    with pytest.raises(ValueError):
        sesiones.resumir(carpeta)
    with pytest.raises(ValueError):
        sesiones.listar("/p/foo", otras_formas=[carpeta])


def test_un_limite_que_no_es_positivo_no_devuelve_nada(raiz):
    home = _agente(raiz, "default")
    for i in range(3):
        _sesion(home, f"s{i}", "/p/foo")
    assert sesiones.listar("/p/foo", limite=0).sesiones == ()
    assert sesiones.listar("/p/foo", limite=-1).sesiones == ()


def test_la_misma_carpeta_escrita_de_otra_forma_junta_sus_sesiones_sin_repetir(raiz):
    home = _agente(raiz, "default")
    _sesion(home, "resuelta", "/var/home/yo/p/foo")
    _sesion(home, "por-enlace", "/home/yo/p/foo/src")
    _sesion(home, "ajena", "/home/yo/p/bar")

    solo = sesiones.listar("/var/home/yo/p/foo")
    juntas = sesiones.listar("/var/home/yo/p/foo", otras_formas=["/home/yo/p/foo"])
    repetida = sesiones.listar("/var/home/yo/p/foo", otras_formas=["/var/home/yo/p/foo/", "/home/yo/p/foo"])

    assert _ids(solo) == {("default", "resuelta")}
    assert _ids(juntas) == {("default", "resuelta"), ("default", "por-enlace")}
    assert repetida == juntas

    resumen = sesiones.resumir("/var/home/yo/p", otras_formas=["/home/yo/p"]).por_proyecto
    assert {nombre: r.sesiones for nombre, r in resumen.items()} == {"foo": 2, "bar": 1}


def test_el_resumen_cuenta_por_proyecto_leyendo_todos_los_agentes(raiz):
    a, b, roto = _agente(raiz, "default"), _agente(raiz, "inv"), _agente(raiz, "roto")
    (roto / "state.db").write_bytes(b"no es sqlite" * 50)
    _sesion(a, "a1", "/p/foo")
    _sesion(a, "a2", "/p/foo/src")
    _sesion(a, "a3", "/p")  # en la carpeta de proyectos: de ningún proyecto
    _sesion(a, "a4", "/otra/foo")
    _sesion(b, "b1", "/p/foo")
    _sesion(b, "b2", "/p/bar/docs")
    _sesion(b, "b3", "/p/bar", oculta=True)

    resultado = sesiones.resumir("/p")

    assert {nombre: r.sesiones for nombre, r in resultado.por_proyecto.items()} == {"foo": 3, "bar": 1}
    assert resultado.sin_leer == ("roto",)
    # El resumen y la lista de cada proyecto hablan de las mismas sesiones.
    for nombre, resumen in resultado.por_proyecto.items():
        lista = sesiones.listar(f"/p/{nombre}").sesiones
        assert len(lista) == resumen.sesiones
        assert resumen.ultima_actividad == max(s.ultima_actividad for s in lista)


def test_las_del_proyecto_salen_aunque_haya_paginas_enteras_de_otro_parecido(raiz, monkeypatch):
    monkeypatch.setattr(sesiones, "_PAGINA", 2)
    home = _agente(raiz, "default")
    for i in range(3):
        _sesion(home, f"propia{i}", "/p/foo")
    for i in range(7):  # más recientes, y la base no las distingue de las de /p/foo
        _sesion(home, f"ajena{i}", "/p/Foo/src")

    assert _ids(sesiones.listar("/p/foo")) == {("default", f"propia{i}") for i in range(3)}
    assert len(sesiones.listar("/p/foo", limite=2).sesiones) == 2
    assert sesiones.resumir("/p").por_proyecto["foo"].sesiones == 3
