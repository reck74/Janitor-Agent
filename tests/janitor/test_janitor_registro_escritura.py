"""Escribir y leer el registro de trabajos cuando otro lo tiene abierto (F8-24).

En Windows, ``os.replace`` falla con ``PermissionError`` mientras otro proceso tiene abierto el
destino sin compartir el borrado, y la app lee el registro a la vez que el ejecutor lo escribe.
El reintento acotado se prueba como función pura en todos los sistemas; el caso real, con un
lector que de verdad tiene abierto el archivo, solo en Windows (``windows_only``).

Plan ``docs/janitor/plans/proyectos.md``, tarea F8-24.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import pytest

from janitor.obreros import registro
from janitor.proyectos import registro_tareas as reg

ESPERA = 60.0  # tope de las esperas por evento


@pytest.fixture
def carpeta(tmp_path):
    """Una carpeta de trabajo vacía (``tmp_path`` también guarda el home de las pruebas)."""
    ruta = tmp_path / "trabajo"
    ruta.mkdir()
    return ruta


class _Accion:
    """Falla con los errores de ``fallos`` (uno por intento) y después devuelve ``"hecho"``."""

    def __init__(self, *fallos):
        self.fallos = list(fallos)
        self.intentos = 0

    def __call__(self):
        self.intentos += 1
        if self.fallos:
            raise self.fallos.pop(0)
        return "hecho"


def test_reintenta_ante_permission_error_y_acaba_bien():
    accion, esperas = _Accion(PermissionError("ocupado"), PermissionError("ocupado")), []
    assert registro.reintentar_si_ocupado(accion, (0.1, 0.2, 0.3), esperas.append) == "hecho"
    assert accion.intentos == 3 and esperas == [0.1, 0.2]


def test_agotadas_las_esperas_propaga_el_error_del_ultimo_intento():
    ultimo = PermissionError("sigue ocupado")
    accion, esperas = _Accion(PermissionError("1"), PermissionError("2"), ultimo), []
    with pytest.raises(PermissionError) as error:
        registro.reintentar_si_ocupado(accion, (0.1, 0.2), esperas.append)
    assert error.value is ultimo and accion.intentos == 3 and esperas == [0.1, 0.2]


@pytest.mark.parametrize("fallo", [FileNotFoundError("falta"), OSError("disco"), ValueError("otro")])
def test_otros_errores_no_se_reintentan(fallo):
    accion, esperas = _Accion(fallo), []
    with pytest.raises(type(fallo)):
        registro.reintentar_si_ocupado(accion, (0.1, 0.2), esperas.append)
    assert accion.intentos == 1 and esperas == []


def test_el_exito_a_la_primera_no_espera():
    accion, esperas = _Accion(), []
    assert registro.reintentar_si_ocupado(accion, (0.1, 0.2), esperas.append) == "hecho"
    assert accion.intentos == 1 and esperas == []


def test_una_escritura_que_agota_el_reintento_falla_sin_dejar_el_temporal(carpeta, monkeypatch):
    ruta = carpeta / registro.ESTADO
    registro.escribir_json(ruta, {"estado": "en_curso"})
    intentos = []

    def ocupado(origen, destino):
        intentos.append((origen, destino))
        raise PermissionError("el destino está abierto")

    monkeypatch.setattr(registro, "ESPERAS_ESCRIBIR", (0.0, 0.0))
    monkeypatch.setattr(os, "replace", ocupado)
    with pytest.raises(PermissionError):
        registro.escribir_json(ruta, {"estado": "terminado"})
    monkeypatch.undo()

    assert len(intentos) == 3
    assert sorted(p.name for p in carpeta.iterdir()) == [registro.ESTADO]
    assert json.loads(ruta.read_text(encoding="utf-8")) == {"estado": "en_curso"}


def _lectura_ocupada(monkeypatch, ruta, veces):
    """Leer ``ruta`` falla con ``PermissionError`` las ``veces`` primeras; devuelve la lista de intentos."""
    original, intentos = Path.read_text, []

    def ocupada(self, *args, **kwargs):
        if self == ruta:
            intentos.append(self)
            if len(intentos) <= veces:
                raise PermissionError("lo están reemplazando")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(registro, "ESPERAS_LEER", (0.0, 0.0))
    monkeypatch.setattr(Path, "read_text", ocupada)
    return intentos


def test_una_lectura_ocupada_un_momento_se_repite_y_devuelve_el_contenido(carpeta, monkeypatch):
    """F8-25: ``leer_json`` repite ante ``PermissionError`` con las esperas de lectura."""
    ruta = carpeta / registro.ESTADO
    registro.escribir_json(ruta, {"estado": "en_curso"})
    intentos = _lectura_ocupada(monkeypatch, ruta, 2)
    assert registro.leer_json(ruta) == {"estado": "en_curso"}
    assert len(intentos) == 3


def test_una_lectura_que_sigue_ocupada_al_agotar_las_esperas_cuenta_como_sin_leer(carpeta, monkeypatch):
    ruta = carpeta / registro.ESTADO
    registro.escribir_json(ruta, {"estado": "en_curso"})
    intentos = _lectura_ocupada(monkeypatch, ruta, 99)
    assert registro.leer_json(ruta) is None
    assert len(intentos) == 3


# ── Con un lector de verdad (solo Windows) ────────────────────────────────────


@pytest.mark.platforms("windows")
def test_escribir_con_el_destino_abierto_por_un_lector_acaba_con_el_contenido_nuevo(carpeta):
    ruta = carpeta / registro.ESTADO
    registro.escribir_json(ruta, {"estado": "en_curso"})
    abierto, soltar = threading.Event(), threading.Event()

    def lector():
        with open(ruta, "rb"):
            abierto.set()
            soltar.wait(ESPERA)

    hilo = threading.Thread(target=lector, name="lector del registro")
    hilo.start()
    try:
        assert abierto.wait(ESPERA)
        # La premisa: sin reintento, reemplazar un archivo abierto falla en Windows.
        suelto = carpeta / "suelto.json"
        suelto.write_text("{}", encoding="utf-8")
        with pytest.raises(PermissionError):
            os.replace(suelto, ruta)
        # El lector suelta el archivo mientras el escritor reintenta (lo tiene un rato, no siempre).
        temporizador = threading.Timer(0.3, soltar.set)
        temporizador.start()
        registro.escribir_json(ruta, {"estado": "terminado"})
    finally:
        soltar.set()
        hilo.join(ESPERA)
    assert not hilo.is_alive()
    temporizador.join(ESPERA)
    assert json.loads(ruta.read_text(encoding="utf-8")) == {"estado": "terminado"}
    assert sorted(p.name for p in carpeta.iterdir()) == sorted([registro.ESTADO, "suelto.json"])


@pytest.mark.platforms("windows")
def test_leer_mientras_otro_reemplaza_el_archivo_siempre_ve_un_estado_entero(carpeta):
    ruta = carpeta / registro.ESTADO
    registro.escribir_json(ruta, {"vuelta": 0})
    empezar, fin, fallos = threading.Event(), threading.Event(), []

    def escritor():
        empezar.wait(ESPERA)
        try:
            for vuelta in range(1, 101):
                registro.escribir_json(ruta, {"vuelta": vuelta})
        except BaseException as exc:  # se comprueba abajo, en el hilo de la prueba
            fallos.append(exc)
        finally:
            fin.set()

    hilo = threading.Thread(target=escritor, name="escritor del registro")
    hilo.start()
    leidos = []
    empezar.set()
    try:
        # Con un respiro entre lecturas, como la app al consultar: un lector sin pausa no es el caso.
        while not fin.wait(0.005):
            leidos.append((reg.leer_json_estricto(ruta), registro.leer_json(ruta)))
    finally:
        fin.wait(ESPERA)
        hilo.join(ESPERA)
    assert not hilo.is_alive() and fallos == []
    assert leidos and all(isinstance(a, dict) and isinstance(b, dict) for a, b in leidos)
    assert json.loads(ruta.read_text(encoding="utf-8")) == {"vuelta": 100}
