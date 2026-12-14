"""Obreros en la vista de un proyecto (F8-19): ``GET /proyectos/{nombre}/obreros``.

Rutas reales (``TestClient`` sobre ``api.build_router``) contra una raíz de Janitor
temporal sembrada con ``ensure_home`` y una carpeta de proyectos temporal. Los trabajos
y las copias se fabrican en el formato de disco: nunca se lanza ``claude``, ``codex`` ni
``git``. Hasta F8-18 un trabajo es del proyecto por dónde trabajó el obrero.
"""

from __future__ import annotations

import dataclasses
import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote

import pytest
import hermes_yaml as yaml

from janitor import profile_templates as pt
from janitor.desktop_plugin import api
from janitor.desktop_plugin import obreros as pantalla
from janitor.obreros import ajustes, copias, procesos, registro, trabajos
from janitor.obreros.encargo import VARIABLE_PROFUNDIDAD
from janitor.plugin import obreros as herramientas
from janitor.seed import ensure_home
from tests.janitor.test_janitor_obreros_trabajos import ENCARGO, fabricar, resultado_ok

BASE = "/api/plugins/janitor"


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    home = tmp_path / ".janitor"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.delenv(VARIABLE_PROFUNDIDAD, raising=False)
    ensure_home(home)
    return home


@pytest.fixture
def cliente(raiz):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(api.build_router(), prefix=BASE)
    return TestClient(app)


@pytest.fixture
def carpeta(cliente, tmp_path) -> Path:
    c = tmp_path / "proyectos"
    c.mkdir()
    assert cliente.put(f"{BASE}/proyectos/carpeta", json={"carpeta": str(c)}).status_code == 200
    return Path(os.path.realpath(c))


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


def _url(nombre: str) -> str:
    # «%2e%2e» ya viene codificado: sin codificar, el cliente resuelve «..» antes de enviarlo.
    return f"{BASE}/proyectos/{nombre if nombre.startswith('%') else quote(nombre, safe='')}/obreros"


def _adoptado(cliente, carpeta: Path, nombre: str, equipo=None) -> Path:
    ruta = carpeta / nombre
    ruta.mkdir()
    huella = cliente.get(f"{BASE}/proyectos/{nombre}").json()["huella"]
    assert cliente.post(f"{BASE}/proyectos/{nombre}/adoptar", json={"huella": huella}).status_code == 200
    if equipo is not None:
        assert cliente.put(f"{BASE}/proyectos/{nombre}/equipo", json={"equipo": equipo}).status_code == 200
    return ruta


def _agente(raiz: Path, nombre: str) -> Path:
    return pt.create_from_template("investigador", name=nombre, home_root=raiz).path


def _revision(home: Path, carpeta, **extra) -> str:
    return fabricar(home, modo="revision", carpeta=str(carpeta), resultado=resultado_ok(), **extra)


def _en_copia(home: Path, copia: str) -> str:
    id_trabajo = fabricar(home, modo="construccion", carpeta=str(copias.raiz(home) / copia / copias.ARBOL),
                          resultado=resultado_ok())
    ruta = trabajos.raiz(home) / id_trabajo / registro.TRABAJO
    registro.escribir_json(ruta, {**registro.leer_json(ruta), "copia": copia})
    return id_trabajo


def _copia(home: Path, origen: Path) -> str:
    """Una copia de trabajo registrada a mano (sin Git): solo se lee su ``copia.json``."""
    id_copia = registro.nuevo_id()
    ruta = copias.raiz(home) / id_copia
    (ruta / copias.ARBOL).mkdir(parents=True)
    registro.escribir_json(ruta / copias.DATOS, {
        "id": id_copia, "origen": str(origen), "base": "a" * 40, "rama": copias.PREFIJO_RAMA + id_copia,
        "registro": str(ruta / "registro"), "programa": None, "creada": registro.ahora(),
    })
    return id_copia


def _por_agente(respuesta) -> dict:
    assert respuesta.status_code == 200, respuesta.text
    return {a["agente"]: a for a in respuesta.json()["agentes"]}


# ── Qué trabajos son del proyecto ──────────────────────────────────────────


def test_cada_agente_del_equipo_ve_solo_sus_trabajos_de_este_proyecto(cliente, raiz, carpeta, sin_procesos):
    otro = _agente(raiz, "otro")
    fuera = _agente(raiz, "fuera")
    tienda = _adoptado(cliente, carpeta, "tienda",
                       equipo=[{"agente": "default", "rol": "principal"}, {"agente": "otro", "rol": "revisor"}])
    (tienda / "src").mkdir()
    vecino = carpeta / "tienda2"  # mismo prefijo de texto, otro proyecto
    vecino.mkdir()

    copia_tienda = _copia(raiz, tienda)
    copia_src = _copia(raiz, tienda / "src")  # sale de una subcarpeta: también es del proyecto
    copia_vecino = _copia(raiz, vecino)
    propios = {
        _revision(raiz, tienda),
        _revision(raiz, tienda / "src"),
        _revision(raiz, tienda),  # misma carpeta otra vez: la respuesta guardada no cambia
        _en_copia(raiz, copia_tienda),
    }
    ajenos = {
        _revision(raiz, vecino),
        _revision(raiz, vecino),  # misma carpeta otra vez, ajena
        _en_copia(raiz, copia_vecino),
        _en_copia(raiz, registro.nuevo_id()),  # su copia ya se retiró: no se puede atribuir
        fabricar(raiz, resultado=resultado_ok()),  # consulta: no ve ninguna carpeta
    }
    del_otro = _revision(otro, tienda)
    _revision(fuera, tienda)  # no está en el equipo
    sin_procesos.clear()  # crear los agentes sí lanza procesos; leer el bloque, ninguno

    agentes = _por_agente(cliente.get(_url("tienda")))

    assert list(agentes) == ["default", "otro"]  # el orden del equipo, y nadie más
    principal = agentes["default"]
    assert principal["rol"] == "principal" and principal["existe"] is True and principal["error"] is None
    assert {t["id"] for t in principal["trabajos"]} == propios and principal["total_trabajos"] == len(propios)
    assert not ({t["id"] for t in principal["trabajos"]} & ajenos)
    assert {c["id"] for c in principal["copias"]} == {copia_src, copia_tienda} and principal["total_copias"] == 2
    assert [t["id"] for t in agentes["otro"]["trabajos"]] == [del_otro]
    assert agentes["otro"]["copias"] == []
    assert sin_procesos == []


def test_el_proyecto_se_reconoce_por_la_ruta_que_guardo_el_motor(raiz, tmp_path):
    proyecto = tmp_path / "proyectos" / "tienda"
    (proyecto / "src").mkdir(parents=True)
    (tmp_path / "proyectos" / "tienda2").mkdir()
    real = proyecto.resolve()
    # El motor guarda la carpeta ya resuelta. Un enlace creado después dentro de otro
    # proyecto, apuntando a este, no cambia dónde trabajó el obrero.
    (tmp_path / "proyectos" / "tienda2" / "sub").symlink_to(proyecto, target_is_directory=True)

    def es_suyo(carpeta, modo="revision", copia=None, del_proyecto=frozenset()) -> bool:
        trabajo = trabajos.Trabajo(id="x", ruta=tmp_path, datos={"modo": modo, "carpeta": carpeta, "copia": copia},
                                   estado_datos={}, resultado=None, avisado=False)
        return pantalla.trabajo_del_proyecto(trabajo, real, del_proyecto)

    assert es_suyo(str(proyecto)) and es_suyo(str(proyecto / "src"))
    assert not es_suyo(str(tmp_path / "proyectos" / "tienda2" / "sub"))  # hoy es un enlace a este
    assert es_suyo(str(proyecto / "src" / ".." / "src"))
    assert es_suyo(str(proyecto / "ya-borrada"))                       # ya no existe, sigue dentro
    assert not es_suyo(str(tmp_path / "proyectos" / "tienda2"))        # prefijo de texto
    assert not es_suyo(str(proyecto / ".." / "tienda2"))               # «..» que sale del proyecto
    assert not es_suyo(str(tmp_path / "proyectos"))                    # la carpeta de encima
    for raro in (None, 7, ["x"], "", "tienda", "relativa/tienda", "/con\x00nulo"):
        assert not es_suyo(raro), raro
    assert not es_suyo(str(proyecto), modo="consulta")
    # Con copia manda la copia, no la carpeta guardada.
    assert es_suyo("/otra/parte", modo="construccion", copia="c1", del_proyecto=frozenset({"c1"}))
    assert not es_suyo(str(proyecto), modo="revision", copia="c2", del_proyecto=frozenset({"c1"}))
    assert not es_suyo(str(proyecto), modo="revision", copia=["c1"], del_proyecto=frozenset({"c1"}))


# ── Autorización ───────────────────────────────────────────────────────────


def test_por_que_entrada_esta_autorizado_y_si_autoriza_todos_los_proyectos(cliente, raiz, carpeta, tmp_path):
    tienda = _adoptado(cliente, carpeta, "tienda")
    (tienda / "docs").mkdir()
    (carpeta / "tienda2").mkdir()
    enlace = tmp_path / "atajo"
    enlace.symlink_to(tienda, target_is_directory=True)

    def autorizacion(*entradas) -> dict:
        ajustes.guardar(raiz, carpetas=[str(e) for e in entradas])
        return _por_agente(cliente.get(_url("tienda")))["default"]["autorizacion"]

    sin = autorizacion()
    assert sin == {"autorizada": False, "en_la_lista": False, "rechazo": None, "entradas": [], "total_entradas": 0}

    propia = autorizacion(tienda, carpeta / "tienda2")
    assert propia["autorizada"] is True
    assert propia["entradas"] == [{"carpeta": str(tienda), "tipo": "proyecto", "todos_los_proyectos": False}]

    por_enlace = autorizacion(enlace)
    assert por_enlace["autorizada"] is True and por_enlace["entradas"][0]["tipo"] == "proyecto"

    toda = autorizacion(carpeta)
    assert toda["autorizada"] is True
    assert toda["entradas"] == [{"carpeta": str(carpeta), "tipo": "contiene", "todos_los_proyectos": True}]

    encima = autorizacion(carpeta.parent)  # por encima de la carpeta de proyectos: también todos
    assert encima["entradas"] == [{"carpeta": str(carpeta.parent), "tipo": "contiene", "todos_los_proyectos": True}]

    parte = autorizacion(tienda / "docs")
    assert parte["autorizada"] is False
    assert parte["entradas"] == [{"carpeta": str(tienda / "docs"), "tipo": "parte", "todos_los_proyectos": False}]


def test_muchas_entradas_se_recortan_y_se_cuentan(cliente, raiz, carpeta, monkeypatch):
    tienda = _adoptado(cliente, carpeta, "tienda")
    monkeypatch.setattr(pantalla, "TOPE_ENTRADAS", 1)
    ajustes.guardar(raiz, carpetas=[str(tienda), str(carpeta)])

    autorizacion = _por_agente(cliente.get(_url("tienda")))["default"]["autorizacion"]
    assert autorizacion["total_entradas"] == 2 and len(autorizacion["entradas"]) == 1


class _Detectado(Exception):
    """El motor llegó a buscar el programa: había pasado todas las comprobaciones de carpeta."""


def _detectar(programa):
    raise _Detectado(programa)


def _veredicto_del_motor(home: Path, proyecto: Path) -> tuple[bool, str | None]:
    """Lo que dice ``trabajos.enviar`` en revisión, sin lanzar nada: se para al buscar el programa."""
    try:
        # Un trabajo de proyecto lleva criterio de aceptación (F8-18); sin él se rechazaría antes.
        trabajos.enviar(programa="claude", modo="revision", carpeta=str(proyecto),
                        encargo={**ENCARGO, "aceptacion": "Cada hallazgo con su ruta"},
                        home=home, detectar=_detectar)
    except _Detectado:
        return True, None
    except trabajos.Rechazo as exc:
        return False, str(exc)
    raise AssertionError("el motor envió sin buscar el programa")


@pytest.mark.parametrize("caso", ["propia", "sin_autorizar", "por_encima", "solo_una_parte", "por_un_enlace",
                                  "protegida_dentro"])
def test_la_vista_dice_lo_mismo_que_el_motor_al_enviar(cliente, raiz, carpeta, tmp_path, monkeypatch, caso):
    for variable in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(variable, raising=False)
    tienda = _adoptado(cliente, carpeta, "tienda")
    (tienda / "docs").mkdir()
    atajo = tmp_path / "atajo"
    atajo.symlink_to(tienda, target_is_directory=True)
    entradas = {
        "propia": [tienda], "sin_autorizar": [], "por_encima": [carpeta], "solo_una_parte": [tienda / "docs"],
        "por_un_enlace": [atajo], "protegida_dentro": [tienda],
    }[caso]
    if caso == "protegida_dentro":
        (tienda / "cfg").mkdir()
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tienda / "cfg"))  # la configuración del programa, dentro
    ajustes.guardar(raiz, activo=True, tope_tokens_dia=10, carpetas=[str(e) for e in entradas])

    vista = _por_agente(cliente.get(_url("tienda")))["default"]["autorizacion"]
    acepta, motivo = _veredicto_del_motor(raiz, tienda)

    assert vista["autorizada"] is acepta
    assert vista["en_la_lista"] is (caso not in ("sin_autorizar", "solo_una_parte"))
    if caso == "protegida_dentro":
        # En la lista, pero el motor la rechaza: la vista lo dice con el mismo motivo.
        assert vista["en_la_lista"] is True and vista["rechazo"] == motivo
    else:
        assert vista["rechazo"] is None
    assert not trabajos.listar(raiz)


# ── Estados ────────────────────────────────────────────────────────────────


def test_activacion_por_agente(cliente, raiz, carpeta):
    otro = _agente(raiz, "otro")
    _adoptado(cliente, carpeta, "tienda", equipo=[{"agente": "default", "rol": "a"}, {"agente": "otro", "rol": "b"}])
    ajustes.guardar(otro, activo=True, tope_tokens_dia=10)

    agentes = _por_agente(cliente.get(_url("tienda")))
    assert agentes["default"]["activo"] is False and agentes["otro"]["activo"] is True


def test_un_agente_del_equipo_que_ya_no_existe_no_rompe_a_los_demas(cliente, raiz, carpeta):
    otro = _agente(raiz, "otro")
    _adoptado(cliente, carpeta, "tienda", equipo=[{"agente": "default", "rol": "a"}, {"agente": "otro", "rol": "b"}])
    shutil.rmtree(otro)

    agentes = _por_agente(cliente.get(_url("tienda")))
    assert agentes["otro"] == {"agente": "otro", "rol": "b", "existe": False}
    assert agentes["default"]["existe"] is True and agentes["default"]["error"] is None


def _romper(config: Path, como: str) -> None:
    if como == "formato":
        config.write_text("janitor: [roto\n", encoding="utf-8")
    elif como == "nulo":
        config.write_text(config.read_text(encoding="utf-8") + '\njanitor:\n  obreros:\n    carpetas: ["/tmp/a\\0b"]\n',
                          encoding="utf-8")
    elif como == "no_utf8":
        config.write_bytes(config.read_bytes() + b"\n# \xff\xfe\n")
    elif como == "sin_permiso":
        _salvo_root()
        config.chmod(0)
    elif como == "bucle":
        bucle = config.parent / "bucle"
        bucle.symlink_to(bucle)  # un enlace que se apunta a sí mismo
        ajustes.guardar(config.parent, carpetas=[str(bucle)])


def _salvo_root() -> None:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("como root se lee cualquier archivo")


# `chmod(0)` no quita la lectura en Windows (allí los permisos son ACL): el caso sin permiso se
# prueba donde el sistema lo hace cumplir.
_SIN_PERMISO = pytest.param("sin_permiso", marks=pytest.mark.platforms("linux"))


@pytest.mark.parametrize("como", ["formato", "nulo", "no_utf8", _SIN_PERMISO, "bucle"])
def test_un_config_roto_se_queda_en_ese_agente_con_un_texto_fijo(cliente, raiz, carpeta, como):
    otro = _agente(raiz, "otro")
    tienda = _adoptado(cliente, carpeta, "tienda",
                       equipo=[{"agente": "default", "rol": "a"}, {"agente": "otro", "rol": "b"}])
    propio = _revision(raiz, tienda)
    config = otro / "config.yaml"
    _romper(config, como)
    try:
        roto = config.read_bytes() if como != "sin_permiso" else None
        respuesta = cliente.get(_url("tienda"))
    finally:
        config.chmod(0o600)

    agentes = _por_agente(respuesta)
    assert agentes["otro"] == {"agente": "otro", "rol": "b", "existe": True, "error": pantalla.NO_SE_LEE}
    assert [t["id"] for t in agentes["default"]["trabajos"]] == [propio]
    assert agentes["default"]["error"] is None
    if roto is not None:
        assert config.read_bytes() == roto  # no se pisa


def test_un_bucle_de_enlaces_en_la_configuracion_del_programa_no_tumba_la_vista(cliente, raiz, carpeta, tmp_path,
                                                                                monkeypatch):
    _agente(raiz, "otro")
    _adoptado(cliente, carpeta, "tienda", equipo=[{"agente": "default", "rol": "a"}, {"agente": "otro", "rol": "b"}])
    bucle = tmp_path / "bucle"
    bucle.symlink_to(bucle)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(bucle))  # vale para todo el proceso: todos los agentes

    agentes = _por_agente(cliente.get(_url("tienda")))
    assert {a["error"] for a in agentes.values()} == {pantalla.NO_SE_LEE}


@pytest.mark.platforms("linux")  # `chmod(0)` no quita la lectura en Windows
def test_un_registro_de_obreros_ilegible_se_queda_en_ese_agente(cliente, raiz, carpeta):
    _salvo_root()
    otro = _agente(raiz, "otro")
    tienda = _adoptado(cliente, carpeta, "tienda",
                       equipo=[{"agente": "default", "rol": "a"}, {"agente": "otro", "rol": "b"}])
    propio = _revision(raiz, tienda)
    _revision(otro, tienda)
    registro_otro = trabajos.raiz(otro)
    registro_otro.chmod(0)
    try:
        respuesta = cliente.get(_url("tienda"))
    finally:
        registro_otro.chmod(0o700)

    agentes = _por_agente(respuesta)
    assert agentes["otro"] == {"agente": "otro", "rol": "b", "existe": True, "error": pantalla.NO_SE_LEE_REGISTRO}
    assert [t["id"] for t in agentes["default"]["trabajos"]] == [propio]


def test_sin_trabajos_ni_copias(cliente, raiz, carpeta):
    _adoptado(cliente, carpeta, "tienda")
    principal = _por_agente(cliente.get(_url("tienda")))["default"]
    assert (principal["trabajos"], principal["total_trabajos"], principal["copias"]) == ([], 0, [])


def test_muchos_trabajos_del_mas_reciente_al_mas_antiguo_y_recortados(cliente, raiz, carpeta, monkeypatch):
    tienda = _adoptado(cliente, carpeta, "tienda")
    monkeypatch.setattr(pantalla, "TOPE_TRABAJOS_PROYECTO", 3)
    ids = iter(f"20260101-10000{i}-0000000{i}" for i in range(5))
    monkeypatch.setattr(registro, "nuevo_id", lambda: next(ids))
    largo = "y" * (herramientas._RECORTE_LISTA * 5)
    hechos = [_revision(raiz, tienda, estado="fallido", estado_extra={"detalle": "\x1b[2J" + largo}) for _ in range(5)]

    principal = _por_agente(cliente.get(_url("tienda")))["default"]
    assert principal["total_trabajos"] == 5
    assert [t["id"] for t in principal["trabajos"]] == hechos[:1:-1]
    fila = principal["trabajos"][0]
    assert "recortado" in fila["detalle"] and len(fila["detalle"]) <= herramientas._RECORTE_LISTA + 60
    assert "\x1b" not in fila["detalle"] and "respuesta" not in fila


def test_muchas_copias_de_la_mas_reciente_y_recortadas(cliente, raiz, carpeta, monkeypatch):
    tienda = _adoptado(cliente, carpeta, "tienda")
    monkeypatch.setattr(pantalla, "TOPE_COPIAS_PROYECTO", 2)
    ids = iter(f"20260101-10000{i}-0000000{i}" for i in range(3))
    monkeypatch.setattr(registro, "nuevo_id", lambda: next(ids))
    hechas = [_copia(raiz, tienda) for _ in range(3)]

    principal = _por_agente(cliente.get(_url("tienda")))["default"]
    assert principal["total_copias"] == 3
    assert [c["id"] for c in principal["copias"]] == hechas[:0:-1]


def test_por_revisar_sigue_ensenando_el_equipo_y_sin_adoptar_no(cliente, raiz, carpeta):
    tienda = _adoptado(cliente, carpeta, "tienda")
    (tienda / ".janitor").mkdir()
    (tienda / ".janitor" / "proyecto.yaml").write_text("nombre: Otra\n", encoding="utf-8")
    (carpeta / "suelto").mkdir()

    revisar = cliente.get(_url("tienda"))
    assert revisar.status_code == 200 and revisar.json()["situacion"] == "por_revisar"
    assert [a["agente"] for a in revisar.json()["agentes"]] == ["default"]

    suelto = cliente.get(_url("suelto"))
    assert suelto.status_code == 409 and "Adopta el proyecto" in suelto.json()["detail"]


def test_sin_carpeta_de_proyectos(cliente, raiz):
    respuesta = cliente.get(_url("tienda"))
    assert respuesta.status_code == 409 and "carpeta de proyectos" in respuesta.json()["detail"]


@pytest.mark.parametrize("nombre", ["%2e%2e", "..%2f..", "a%2Fb", ".oculto", "no-existe", "tienda%00", "enlace"])
def test_un_nombre_raro_no_llega_a_los_obreros(cliente, raiz, carpeta, tmp_path, monkeypatch, nombre):
    _adoptado(cliente, carpeta, "tienda")
    (carpeta / ".oculto").mkdir()
    (carpeta / "enlace").symlink_to(carpeta / "tienda", target_is_directory=True)
    leidos = []
    monkeypatch.setattr(trabajos, "listar", lambda *a, **k: leidos.append(a) or [])

    respuesta = cliente.get(_url(nombre))
    assert respuesta.status_code in (400, 404), respuesta.text
    assert leidos == []


def test_la_respuesta_no_cambia_nada_en_el_disco_ni_mata_nada(cliente, raiz, carpeta, monkeypatch):
    tienda = _adoptado(cliente, carpeta, "tienda")
    id_trabajo = _revision(raiz, tienda)
    # Figura en curso, pero su ejecutor ya no es el proceso que dice ser.
    huerfano = _revision(raiz, tienda, estado="en_curso", creado="2020-01-01T00:00:00+00:00",
                         estado_extra={"proceso_ejecutor": {"pid": os.getpid(), "arranque": 1.0}})
    vivo = _revision(raiz, tienda, estado="en_curso", estado_extra={"proceso_ejecutor": procesos.identidad_propia()})
    arrancando = _revision(raiz, tienda, estado="en_cola")  # sin ejecutor aún, recién creado
    sin_ejecutor = _revision(raiz, tienda, estado="en_cola", creado="2020-01-01T00:00:00+00:00")
    # Terminado, antiguo y con un ejecutor que ya no existe: no hay nada que confirmar.
    acabado = _revision(raiz, tienda, estado="terminado", creado="2020-01-01T00:00:00+00:00",
                        estado_extra={"proceso_ejecutor": {"pid": os.getpid(), "arranque": 1.0}})
    llamadas = []
    monkeypatch.setattr(procesos, "matar_arbol", lambda *a: llamadas.append(("matar", a)))
    monkeypatch.setattr(trabajos, "reconciliar", lambda *a, **k: llamadas.append(("reconciliar", a)))
    antes = {r: r.read_bytes() for r in sorted(raiz.rglob("*")) if r.is_file()}

    filas = {t["id"]: t for t in _por_agente(cliente.get(_url("tienda")))["default"]["trabajos"]}

    assert {r: r.read_bytes() for r in sorted(raiz.rglob("*")) if r.is_file()} == antes
    assert llamadas == []
    assert filas[huerfano]["estado"] == "en_curso" and filas[huerfano]["sin_confirmar"] is True
    assert filas[sin_ejecutor]["sin_confirmar"] is True
    assert filas[vivo]["sin_confirmar"] is False and filas[arrancando]["sin_confirmar"] is False
    assert filas[id_trabajo]["sin_confirmar"] is False  # terminado
    assert filas[acabado]["estado"] == "terminado" and filas[acabado]["sin_confirmar"] is False
    assert yaml.safe_load(antes[raiz / "config.yaml"]) is not None


def test_un_registro_con_tipos_raros_no_rompe_la_vista(cliente, raiz, carpeta):
    tienda = _adoptado(cliente, carpeta, "tienda")
    copia_lista = _revision(raiz, tienda)
    raro = _revision(raiz, tienda, estado="en_curso")
    for id_trabajo, archivo, campos in [
        (copia_lista, registro.TRABAJO, {"copia": ["x"]}),
        (raro, registro.TRABAJO, {"creado": 7, "programa": {"a": 1}, "anterior": ["y"]}),
        (raro, registro.ESTADO, {"proceso_ejecutor": 7, "inicio": [1], "detalle": {"b": 2}}),
        (raro, registro.RESULTADO, {"negadas": {"a": 1}, "respuesta": ["z"]}),
    ]:
        ruta = trabajos.raiz(raiz) / id_trabajo / archivo
        registro.escribir_json(ruta, {**(registro.leer_json(ruta) or {}), **campos})

    principal = _por_agente(cliente.get(_url("tienda")))["default"]
    assert principal["error"] is None
    assert [t["id"] for t in principal["trabajos"]] == [raro]  # con la copia dañada no se atribuye
    fila = principal["trabajos"][0]
    assert (fila["creado"], fila["programa"], fila["anterior"], fila["inicio"]) == (None, None, None, None)
    assert fila["sin_confirmar"] is True


def test_si_la_adopcion_se_retira_mientras_se_lee_no_se_inventa_el_equipo(cliente, raiz, carpeta, monkeypatch):
    from janitor.proyectos import adopcion, estado

    tienda = _adoptado(cliente, carpeta, "tienda")
    _revision(raiz, tienda)
    examinar, leer = adopcion.examinar, estado.leer
    examinado = []

    def examinar_y_retirar(*args, **kwargs):
        resultado = examinar(*args, **kwargs)  # aún adoptado al examinarlo
        assert resultado.situacion == adopcion.ADOPTADO
        examinado.append(True)
        return resultado

    def leer_despues(*args, **kwargs):
        actual = leer(*args, **kwargs)
        if not examinado:
            return actual
        return dataclasses.replace(actual, proyectos={k: v for k, v in actual.proyectos.items() if k != str(tienda)})

    monkeypatch.setattr(adopcion, "examinar", examinar_y_retirar)
    monkeypatch.setattr(estado, "leer", leer_despues)
    respuesta = cliente.get(_url("tienda"))
    assert examinado == [True]
    assert respuesta.status_code == 409 and "Adopta el proyecto" in respuesta.json()["detail"]
