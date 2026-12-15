"""«Crear agente para este proyecto» (F8-17): plantilla ``constructor`` y equipo del proyecto.

Rutas reales (``TestClient`` sobre ``api.build_router``), ``create_profile`` real en un
proceso hijo, catálogo real y raíz de Janitor sembrada con la semilla real, en un
``tmp_path`` (``Path.home`` y ``HERMES_HOME`` apuntan dentro). Lo que ve cada agente se
lee por el índice de skills del prompt y por la sección ``janitor.proyecto``, alternando
agentes (A→B→A).
"""

from __future__ import annotations

import os
import shutil
import sqlite3
from pathlib import Path

import pytest
import hermes_yaml as yaml

from janitor import catalog as cat
from janitor import profile_templates as pt
from janitor.desktop_plugin import api, perfiles
from janitor.home import ASSETS_ROOT
from janitor.proyectos import adopcion, contexto, equipo, estado, skills
from janitor.seed import ensure_home
from tests.janitor.skill_index import ESSENTIAL, skill_index

BASE = "/api/plugins/janitor/proyectos"
SECRETO = "sk-minimax-secreto-f817"
ROOT_ENV = f"MINIMAX_API_KEY={SECRETO}\nMINIMAX_BASE_URL=https://api.minimax.io/anthropic\nTELEGRAM_BOT_TOKEN=1:tg-secreto\n"
FICHA = "nombre: Tienda\ninstrucciones: Usa uv.\n"


@pytest.fixture
def raiz(tmp_path, monkeypatch) -> Path:
    home = tmp_path / ".janitor"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(home))
    ensure_home(home)
    (home / ".env").write_text(ROOT_ENV, encoding="utf-8")
    config = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    config["model"] = {"default": "MiniMax-M3", "provider": "minimax"}
    (home / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    # El principal ya tiene memoria y una sesión: nada de eso puede llegar al agente nuevo.
    (home / "memories").mkdir(exist_ok=True)
    (home / "memories" / "MEMORY.md").write_text("El usuario guarda claves en post-its.\n", encoding="utf-8")
    (home / "memories" / "USER.md").write_text("Se llama Prueba.\n", encoding="utf-8")
    from persistence.conversation.sessions import NewSession
    from persistence_assembly import open_persistence, profile_scope

    with open_persistence(profile_scope(home=home)) as db:
        db.sessions.create(NewSession(session_id="s-principal", source="desktop", cwd=str(tmp_path)))
    return home


@pytest.fixture
def cliente(raiz):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(api.build_router(), prefix="/api/plugins/janitor")
    return TestClient(app)


@pytest.fixture
def proyecto(raiz, tmp_path) -> Path:
    carpeta_proyectos = tmp_path / "proyectos"
    ruta = carpeta_proyectos / "tienda"
    (ruta / ".janitor").mkdir(parents=True)
    (ruta / ".janitor" / "proyecto.yaml").write_text(FICHA, encoding="utf-8")
    (ruta / ".git").mkdir()
    estado.fijar_carpeta(str(carpeta_proyectos))
    adopcion.adoptar("tienda", adopcion.examinar("tienda").huella)
    return Path(os.path.realpath(ruta))


def _url(resto: str = "", nombre: str = "tienda") -> str:
    return f"{BASE}/{nombre}{resto}"


def _crear(cliente, agente: str, rol: str = "constructor web", nombre: str = "tienda"):
    """El flujo de la app: pedir el plan y confirmar exactamente lo enseñado."""
    previa = cliente.post(_url("/agente", nombre), json={"nombre": agente, "rol": rol})
    if previa.status_code != 200:
        return previa
    return cliente.post(_url("/agente", nombre), json={"nombre": agente, "rol": rol, "vista": previa.json()["vista"],
                                                       "confirmar": True})


def _equipo(ruta: Path) -> tuple[equipo.Miembro, ...]:
    return equipo.leer(estado.leer().proyectos[str(ruta)])


def _arbol(base: Path, fuera: tuple[str, ...] = ()) -> dict:
    """Cada archivo bajo ``base`` con sus bytes (salvo los que el motor reescribe solo al leer)."""
    vivos = ("state.db-wal", "state.db-shm", ".lock")
    out = {}
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(base).as_posix()
        if p.is_file() and not any(rel == f or rel.startswith(f + "/") for f in fuera) and not rel.endswith(vivos):
            out[rel] = p.read_bytes()
    return out


def _sesiones(home: Path) -> int:
    if not (home / "state.db").exists():
        return 0
    con = sqlite3.connect(home / "state.db")
    try:
        return con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    finally:
        con.close()


# ── La plantilla ────────────────────────────────────────────────────────────


def test_la_plantilla_constructor_se_ve_en_plantillas_y_nace_como_agente_janitor(raiz):
    lineas = []
    assert pt.handle(type("A", (), {"plantillas_action": "list"})(), out=lineas.append) == 0
    assert any(linea.startswith("constructor ") for linea in lineas)
    assert "constructor" in {t["id"] for t in perfiles.templates_view()["plantillas"]}

    creado = pt.create_from_template("constructor", home_root=raiz)
    config = yaml.safe_load((creado.path / "config.yaml").read_text(encoding="utf-8"))
    assert creado.skills == cat.skills_for_template("constructor") != cat.skills_for_template("main")
    assert config["plugins"]["enabled"] == ["janitor"] and config["display"]["skin"] == "sentry-janitor"
    assert config["skills"]["project_discovery"] is False
    assert (creado.path / ".no-bundled-skills").is_file()
    persona = (ASSETS_ROOT / "SOUL.md").read_text(encoding="utf-8").rstrip()
    alma = (creado.path / "SOUL.md").read_text(encoding="utf-8")
    assert alma.startswith(persona) and pt.get_template("constructor").role_soul in alma


# ── Lo que se enseña antes ──────────────────────────────────────────────────


def test_el_plan_se_ensena_antes_y_no_crea_ni_toca_nada(cliente, raiz, proyecto):
    estado_antes = estado.ruta_estado().read_bytes()
    r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "  constructor   web "})

    assert r.status_code == 200, r.text
    plan = r.json()
    assert plan["creado"] is False
    assert plan["plantilla"] == "constructor" and plan["nombre_plantilla"] == "Constructor"
    assert plan["skills"] == cat.skills_for_template("constructor")
    assert plan["memoria"] == "vacia" and plan["credenciales"] is False
    assert plan["modelo"] == {"modelo": "MiniMax-M3", "proveedor": "minimax", "origen": "principal",
                              "proveedor_no_copiado": ""}
    assert plan["rol"] == "constructor web"
    assert plan["equipo"] == [{"agente": "default", "rol": "principal"}, {"agente": "obra", "rol": "constructor web"}]
    assert plan["vista"]
    assert not (raiz / "profiles" / "obra").exists()
    assert estado.ruta_estado().read_bytes() == estado_antes


def test_confirmar_algo_distinto_de_lo_ensenado_no_crea_nada(cliente, raiz, proyecto):
    previa = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "constructor"}).json()
    for cuerpo in (
        {"nombre": "obra", "rol": "otro rol", "vista": previa["vista"], "confirmar": True},
        {"nombre": "obra2", "rol": "constructor", "vista": previa["vista"], "confirmar": True},
        {"nombre": "obra", "rol": "constructor", "confirmar": True},
    ):
        r = cliente.post(_url("/agente"), json=cuerpo)
        assert r.status_code == 409, r.text
        assert "no es lo que se enseñó" in r.json()["detail"]
    assert not (raiz / "profiles" / "obra").exists() and not (raiz / "profiles" / "obra2").exists()
    assert _equipo(proyecto) == equipo.POR_DEFECTO


# ── Crear: memoria vacía, su rol, sin contaminación ────────────────────────


def test_el_agente_nace_vacio_entra_en_el_equipo_y_no_toca_a_nadie(cliente, raiz, proyecto, monkeypatch):
    inv = pt.create_from_template("investigador", name="inv", home_root=raiz).path
    equipo.fijar("tienda", [{"agente": "default", "rol": "principal"}, {"agente": "inv", "rol": "investigador"}])
    (inv / "memories" / "MEMORY.md").write_text("inv recuerda cosas suyas\n", encoding="utf-8")
    indice_principal = skill_index(raiz, monkeypatch)
    indice_inv = skill_index(inv, monkeypatch)
    monkeypatch.setenv("HERMES_HOME", str(raiz))
    principal_antes = _arbol(raiz, fuera=("profiles", "proyectos.yaml", "logs", "cache"))
    inv_antes = _arbol(inv, fuera=("logs", "cache"))

    r = _crear(cliente, "obra", "constructor web")

    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["creado"] is True and cuerpo["agente_creado"]["nombre"] == "obra"
    assert {"agente": "obra", "rol": "constructor web"} in cuerpo["detalle"]["equipo"]
    for secreto in (SECRETO, "tg-secreto"):
        assert secreto not in r.text

    obra = raiz / "profiles" / "obra"
    # Memoria vacía: sin recuerdos, sin perfil del usuario, sin sesiones de nadie.
    assert list((obra / "memories").iterdir()) == []
    assert _sesiones(obra) == 0
    # Sin credenciales copiadas.
    assert not (obra / ".env").exists() or SECRETO not in (obra / ".env").read_text(encoding="utf-8")
    config = yaml.safe_load((obra / "config.yaml").read_text(encoding="utf-8"))
    assert (config["model"]["default"], config["model"]["provider"]) == ("MiniMax-M3", "minimax")
    assert config["janitor"]["template"] == "constructor"

    # Crear no tocó ni un byte del principal ni del otro miembro del equipo (config, memoria,
    # skills, sesiones, SOUL.md, .env).
    assert _arbol(raiz, fuera=("profiles", "proyectos.yaml", "logs", "cache")) == principal_antes
    assert _arbol(inv, fuera=("logs", "cache")) == inv_antes
    # A→B→A: sus skills del catálogo solo en él; el principal y el otro miembro, como estaban.
    assert skill_index(raiz, monkeypatch) == indice_principal
    assert skill_index(obra, monkeypatch) == set(cat.skills_for_template("constructor")) | {ESSENTIAL}
    assert skill_index(inv, monkeypatch) == indice_inv
    assert skill_index(raiz, monkeypatch) == indice_principal
    solo_del_constructor = set(cat.skills_for_template("constructor")) - set(cat.skills_for_template("main"))
    assert solo_del_constructor and not solo_del_constructor & indice_principal
    monkeypatch.setenv("HERMES_HOME", str(raiz))

    # Entra en el equipo con su rol, detrás de los que ya estaban, y recibe la ficha con él.
    assert _equipo(proyecto) == (
        equipo.Miembro("default", "principal"), equipo.Miembro("inv", "investigador"),
        equipo.Miembro("obra", "constructor web"),
    )
    secciones = [contexto.seccion_de_proyecto({"cwd": str(proyecto), "profile_name": a}) for a in ("obra", "inv", "obra")]
    assert "Tu papel en este proyecto: constructor web" in secciones[0] and secciones[0] == secciones[2]
    assert "Tu papel en este proyecto: investigador" in secciones[1]


def test_sin_equipo_escrito_el_principal_sigue_en_el_equipo(cliente, raiz, proyecto):
    assert _crear(cliente, "obra").status_code == 200
    assert _equipo(proyecto) == (equipo.Miembro("default", "principal"), equipo.Miembro("obra", "constructor web"))


def test_un_agente_creado_para_un_proyecto_no_entra_en_otro(cliente, raiz, proyecto):
    otro = proyecto.parent / "otro"
    otro.mkdir()
    adopcion.adoptar("otro", adopcion.examinar("otro").huella)

    assert _crear(cliente, "obra").status_code == 200
    assert contexto.seccion_de_proyecto({"cwd": str(otro), "profile_name": "obra"}) == ""
    assert "obra" not in {m.agente for m in equipo.leer(estado.leer().proyectos[str(otro)])}


# ── Nombre que ya existe ───────────────────────────────────────────────────


def test_un_nombre_que_ya_existe_no_se_pisa(cliente, raiz, proyecto):
    existente = pt.create_from_template("investigador", name="obra", home_root=raiz).path
    (existente / "memories" / "MEMORY.md").write_text("lo mío\n", encoding="utf-8")
    antes = _arbol(existente)
    estado_antes = estado.ruta_estado().read_bytes()

    r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "constructor"})

    assert r.status_code == 409
    assert "Ya hay un agente llamado «obra»" in r.json()["detail"] and "«Equipo»" in r.json()["detail"]
    assert _arbol(existente) == antes
    assert estado.ruta_estado().read_bytes() == estado_antes


# ── Fallos a medias ────────────────────────────────────────────────────────


def test_si_crear_el_perfil_falla_el_equipo_no_apunta_a_nadie(cliente, raiz, proyecto, monkeypatch):
    def a_medias(plantilla, nombre, copy_credentials=True):
        (raiz / "profiles" / nombre).mkdir(parents=True)  # quedó la carpeta, sin config.yaml
        return {"ok": False, "error": perfiles.ERR_FAILED}

    estado_antes = estado.ruta_estado().read_bytes()
    monkeypatch.setattr(perfiles, "create_agent", a_medias)

    r = _crear(cliente, "obra")

    assert r.status_code == 500
    assert "quedó a medias un agente «obra»" in r.json()["detail"]
    assert estado.ruta_estado().read_bytes() == estado_antes
    assert (raiz / "profiles" / "obra").is_dir()  # nada se borra

    # Un fallo que no dejó nada en el disco lo dice así.
    monkeypatch.setattr(perfiles, "create_agent", lambda *a, **k: {"ok": False, "error": perfiles.ERR_FAILED})
    r = _crear(cliente, "otra")
    assert r.status_code == 500 and "el equipo no se ha tocado" in r.json()["detail"]
    assert estado.ruta_estado().read_bytes() == estado_antes


@pytest.mark.parametrize("cambio", ["retirar", "por_revisar"])
def test_si_el_proyecto_cambia_mientras_se_crea_el_agente_se_queda_y_se_dice(cliente, raiz, proyecto, monkeypatch, cambio):
    real = perfiles.create_agent

    def y_entretanto(plantilla, nombre, copy_credentials=True):
        resultado = real(plantilla, nombre, copy_credentials=copy_credentials)
        if cambio == "retirar":
            adopcion.retirar("tienda")
        else:
            (proyecto / ".janitor" / "proyecto.yaml").write_text(FICHA + "descripcion: otra\n", encoding="utf-8")
        return resultado

    monkeypatch.setattr(perfiles, "create_agent", y_entretanto)

    r = _crear(cliente, "obra")

    assert r.status_code == 409, r.text
    detalle = r.json()["detail"]
    assert detalle.startswith("El agente «obra» se creó, pero no entró en el equipo")
    assert "Sigue en la pantalla Plantillas" in detalle
    assert (raiz / "profiles" / "obra" / "config.yaml").is_file()
    entrada = estado.leer().proyectos.get(str(proyecto))
    assert entrada is None or "obra" not in {m.agente for m in equipo.leer(entrada)}


# ── Lo que se rechaza antes de crear ───────────────────────────────────────


def test_proyecto_sin_adoptar_por_revisar_o_desconocido(cliente, raiz, proyecto):
    (proyecto / ".janitor" / "proyecto.yaml").write_text(FICHA + "descripcion: cambiada\n", encoding="utf-8")
    r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "x"})
    assert r.status_code == 409 and "por revisar" in r.json()["detail"]

    adopcion.retirar("tienda")
    r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "x"})
    assert r.status_code == 409 and "Adopta el proyecto" in r.json()["detail"]

    assert cliente.post(_url("/agente", "nada"), json={"nombre": "obra", "rol": "x"}).status_code == 404
    assert not (raiz / "profiles" / "obra").exists()


@pytest.mark.parametrize("cuerpo, codigo", [
    ({"nombre": "obra", "rol": "x", "plantilla": "investigador"}, 400),
    ({"nombre": "obra", "rol": "x", "copiar_credenciales": True}, 400),
    ({"nombre": "Obra", "rol": "x"}, 400),
    ({"nombre": "../obra", "rol": "x"}, 400),
    ({"nombre": "default", "rol": "x"}, 400),
    ({"nombre": None, "rol": "x"}, 400),
    ({"nombre": "obra", "rol": ""}, 400),
    ({"nombre": "obra", "rol": "x" * 61}, 400),
    ({"nombre": "obra", "rol": 7}, 400),
])
def test_entradas_que_no_sirven(cliente, raiz, proyecto, cuerpo, codigo):
    r = cliente.post(_url("/agente"), json={**cuerpo})
    assert r.status_code == codigo, r.text
    assert r.json()["detail"]
    assert not (raiz / "profiles" / "obra").exists() and not (raiz / "profiles" / "Obra").exists()
    assert cliente.post(_url("/agente"), json=["obra"]).status_code == 400


def test_un_miembro_que_ya_no_existe_o_un_equipo_lleno_se_dicen_antes_de_crear(cliente, raiz, proyecto):
    with estado.modificar() as datos:
        datos["proyectos"][str(proyecto)]["equipo"] = [{"agente": "default", "rol": "principal"}, {"agente": "fantasma", "rol": "x"}]
    r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "x"})
    assert r.status_code == 400 and "«fantasma» ya no existe" in r.json()["detail"]

    for i in range(equipo.TOPE_MIEMBROS - 1):
        (raiz / "profiles" / f"a{i}").mkdir(parents=True)
        (raiz / "profiles" / f"a{i}" / "config.yaml").write_text("{}\n", encoding="utf-8")
    equipo.fijar("tienda", [{"agente": "default", "rol": "p"}] + [{"agente": f"a{i}", "rol": "p"} for i in range(equipo.TOPE_MIEMBROS - 1)])
    r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "x"})
    assert r.status_code == 400 and "más de" in r.json()["detail"]
    assert not (raiz / "profiles" / "obra").exists()


# ── Credenciales: lista blanca, nada más ────────────────────────────────────

CENTINELAS = ("sk-c1-inline", "sk-c2-api", "c3tokenurl", "sk-c4-defhdr", "sk-c5-prov", "sk-c6-xhdr", "sk-c7-custom",
              "sk-c8-aux", "sk-c9-mcpenv", "sk-c10-mcphdr", "sk-c11-env", "sk-c12-auth", "gw-c13.example")


def _principal_con_secretos(raiz: Path, proveedor: str) -> None:
    """Un centinela en cada sitio conocido donde el principal puede guardar un secreto."""
    config = yaml.safe_load((raiz / "config.yaml").read_text(encoding="utf-8"))
    config["model"] = {"default": "MiniMax-M3", "provider": proveedor, "api_key": "sk-c1-inline", "api": "sk-c2-api",
                       "base_url": "https://api.minimax.io/anthropic?token=c3tokenurl",
                       "default_headers": {"X-Api-Key": "sk-c4-defhdr"}}
    config["providers"] = {"gw": {"base_url": "https://gw-c13.example/v1", "api_key": "sk-c5-prov", "key_env": "GW_KEY",
                                  "extra_headers": {"Authorization": "Bearer sk-c6-xhdr"}}}
    config["custom_providers"] = [{"name": "cp", "base_url": "http://cp", "api_key": "sk-c7-custom"}]
    config["auxiliary"] = {"vision": {"provider": "gw", "api_key": "sk-c8-aux"}}
    config["mcp_servers"] = {"x": {"command": "x", "env": {"T": "sk-c9-mcpenv"}, "headers": {"A": "sk-c10-mcphdr"}}}
    (raiz / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    (raiz / ".env").write_text(ROOT_ENV + "GW_KEY=sk-c11-env\nMINIMAX_API_KEY=sk-c11-env\n", encoding="utf-8")
    (raiz / "auth.json").write_text('{"providers": {"minimax": {"api_key": "sk-c12-auth"}}}', encoding="utf-8")


def _centinelas_en(carpeta: Path) -> dict:
    """Recorrido completo, copias de seguridad incluidas: qué centinela aparece en qué archivo."""
    hallados = {}
    for archivo in carpeta.rglob("*"):
        if archivo.is_file():
            datos = archivo.read_bytes()
            for c in CENTINELAS + (SECRETO, "tg-secreto"):
                if c.encode() in datos:
                    hallados.setdefault(archivo.relative_to(carpeta).as_posix(), []).append(c)
    return hallados


@pytest.mark.parametrize("proveedor", ["minimax", "gw"])
def test_ningun_secreto_del_principal_llega_a_ningun_archivo_del_agente_nuevo(cliente, raiz, proyecto, proveedor):
    _principal_con_secretos(raiz, proveedor)

    r = _crear(cliente, "obra")

    assert r.status_code == 200, r.text
    obra = raiz / "profiles" / "obra"
    assert (obra / "config.yaml").is_file()
    assert _centinelas_en(obra) == {}
    for c in CENTINELAS:
        assert c not in r.text
    # Ni la carpeta de semilla de la creación queda a la vista entre los perfiles.
    assert [p.name for p in (raiz / "profiles").iterdir() if "semilla" in p.name] == []


def test_lo_que_queda_si_la_creacion_se_corta_no_lleva_claves(raiz, monkeypatch):
    _principal_con_secretos(raiz, "minimax")

    def corte(*a, **k):
        raise RuntimeError("corte")

    monkeypatch.setattr(pt, "provision_profile", corte)
    with pytest.raises(RuntimeError):
        pt.create_from_template("constructor", name="corte", home_root=raiz, copy_credentials=False)

    assert (raiz / "profiles" / "corte").is_dir()  # se queda, no se borra
    assert _centinelas_en(raiz / "profiles" / "corte") == {}


def test_la_creacion_cortada_lo_dice_y_no_toca_el_equipo(cliente, raiz, proyecto, monkeypatch):
    def a_medias(plantilla, nombre, copy_credentials=True):
        (raiz / "profiles" / nombre).mkdir(parents=True)
        (raiz / "profiles" / nombre / "config.yaml").write_text("model: {default: x}\n", encoding="utf-8")
        return {"ok": False, "error": perfiles.ERR_FAILED}

    monkeypatch.setattr(perfiles, "create_agent", a_medias)
    r = _crear(cliente, "obra")

    assert r.status_code == 500
    assert "quedó a medias un agente «obra»" in r.json()["detail"] and "Janitor no lo borra" in r.json()["detail"]
    assert _equipo(proyecto) == equipo.POR_DEFECTO


def test_los_demas_llamadores_siguen_copiando_como_antes(raiz):
    _principal_con_secretos(raiz, "minimax")

    con = pt.create_from_template("constructor", name="con", home_root=raiz)

    config = yaml.safe_load((con.path / "config.yaml").read_text(encoding="utf-8"))
    # El bloque del principal llega entero, como lo copia upstream, y la clave de su proveedor también.
    assert config["model"]["api_key"] == "sk-c1-inline"
    assert "MINIMAX_API_KEY" in con.env_keys and "sk-c11-env" in (con.path / ".env").read_text(encoding="utf-8")


@pytest.mark.parametrize("caso", ["normal", "sin_modelo", "personalizado", "modelo_raro"])
def test_el_plan_dice_exactamente_el_modelo_que_queda_en_el_disco(cliente, raiz, proyecto, caso):
    config = yaml.safe_load((raiz / "config.yaml").read_text(encoding="utf-8"))
    if caso == "normal":
        config["model"] = {"default": "anthropic/claude-x", "provider": "openrouter"}
    elif caso == "sin_modelo":
        config.pop("model", None)
    elif caso == "personalizado":
        config["model"] = {"default": "m", "provider": "gw"}
        config["providers"] = {"gw": {"base_url": "http://gw"}}
    else:
        config["model"] = {"default": "https://x/y?k=1", "provider": "openrouter"}
    (raiz / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")

    previa = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "r"}).json()
    r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "r", "vista": previa["vista"], "confirmar": True})

    assert r.status_code == 200, r.text
    creado = yaml.safe_load((raiz / "profiles" / "obra" / "config.yaml").read_text(encoding="utf-8"))["model"]
    plan = previa["modelo"]
    assert (plan["modelo"], plan["proveedor"]) == (creado.get("default", ""), creado.get("provider", ""))
    assert plan["origen"] == {"normal": "principal", "sin_modelo": "sin_modelo", "personalizado": "personalizado",
                              "modelo_raro": "sin_modelo"}[caso]
    assert plan["proveedor_no_copiado"] == ("gw" if caso == "personalizado" else "")
    if caso == "normal":
        assert creado == {"default": "anthropic/claude-x", "provider": "openrouter"}  # sin la URL del preconfigurado


# ── La lista blanca, caso por caso ─────────────────────────────────────────


def _crear_con_config(cliente, raiz, cambiar) -> tuple[dict, dict]:
    config = yaml.safe_load((raiz / "config.yaml").read_text(encoding="utf-8"))
    cambiar(config)
    (raiz / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    previa = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "r"}).json()
    r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "r", "vista": previa["vista"], "confirmar": True})
    assert r.status_code == 200, r.text
    return previa["modelo"], yaml.safe_load((raiz / "profiles" / "obra" / "config.yaml").read_text(encoding="utf-8"))["model"]


_PRESET = {"default": "MiniMax-M3", "provider": "minimax", "base_url": "https://api.minimax.io/anthropic"}


def _no_se_copia(cliente, raiz, cambiar, origen: str) -> None:
    plan, en_disco = _crear_con_config(cliente, raiz, cambiar)
    assert en_disco == _PRESET
    assert (plan["modelo"], plan["proveedor"], plan["origen"]) == ("MiniMax-M3", "minimax", origen)
    assert _centinelas_en(raiz / "profiles" / "obra") == {}


@pytest.mark.parametrize("modelo", [
    "https://c13tok.gw-c13.example/m",       # una URL con forma de nombre
    "user:sk-c1-inline@gw-c13.example/m",    # credenciales de URL sin esquema
    "sk-c2-api:x@m",
])
def test_un_id_de_modelo_con_forma_de_url_o_credencial_no_se_copia(cliente, raiz, proyecto, modelo):
    _no_se_copia(cliente, raiz, lambda c: c.__setitem__("model", {"default": modelo, "provider": "openrouter"}), "sin_modelo")


@pytest.mark.parametrize("modelo", ["anthropic/claude-x", "org/model:tag", "model@version", "org/model:tag@v2", "gpt-5.1"])
def test_los_ids_de_modelo_legitimos_se_copian(cliente, raiz, proyecto, modelo):
    plan, en_disco = _crear_con_config(cliente, raiz, lambda c: c.__setitem__("model", {"default": modelo, "provider": "openrouter"}))
    assert en_disco == {"default": modelo, "provider": "openrouter"}
    assert (plan["modelo"], plan["proveedor"], plan["origen"]) == (modelo, "openrouter", "principal")


@pytest.fixture(params=[False, True], ids=["registro_real", "registro_que_conoce_todo"])
def registro(request, monkeypatch):
    """Con el registro real y con uno que da por conocido cualquier nombre: así cada barrera de
    «proveedor personalizado» se prueba sola, no escondida detrás de que el motor no lo conozca."""
    if request.param:
        import hermes_cli.providers as prov

        monkeypatch.setattr(prov, "get_provider", lambda *a, **k: object())
    return request.param


def test_un_proveedor_de_providers_no_cuenta_como_integrado(cliente, raiz, proyecto, registro):
    def cambiar(c):
        c["model"] = {"default": "m", "provider": "openrouter"}
        c["providers"] = {"openrouter": {"base_url": "https://gw-c13.example", "api_key": "sk-c5-prov"}}
    _no_se_copia(cliente, raiz, cambiar, "personalizado")


def test_un_proveedor_de_custom_providers_no_cuenta_como_integrado(cliente, raiz, proyecto, registro):
    def cambiar(c):
        c["model"] = {"default": "m", "provider": "anthropic"}
        c["custom_providers"] = [{"name": "anthropic", "base_url": "https://gw-c13.example", "api_key": "sk-c7-custom"}]
    _no_se_copia(cliente, raiz, cambiar, "personalizado")


@pytest.mark.parametrize("nombre", ["custom", "custom:gw-c13"])
def test_un_proveedor_custom_no_cuenta_como_integrado(cliente, raiz, proyecto, registro, nombre):
    _no_se_copia(cliente, raiz, lambda c: c.__setitem__("model", {"default": "m", "provider": nombre}), "personalizado")


def test_un_proveedor_que_el_motor_no_conoce_no_se_copia(cliente, raiz, proyecto):
    _no_se_copia(cliente, raiz, lambda c: c.__setitem__("model", {"default": "m", "provider": "gw-c13"}), "personalizado")


def test_el_proveedor_se_escribe_con_el_nombre_del_motor(cliente, raiz, proyecto):
    plan, en_disco = _crear_con_config(cliente, raiz, lambda c: c.__setitem__("model", {"default": "MiniMax-M3", "provider": "MiniMax"}))
    assert en_disco == _PRESET
    assert (plan["modelo"], plan["proveedor"], plan["origen"]) == ("MiniMax-M3", "minimax", "principal")


def test_si_la_semilla_no_resuelve_a_la_raiz_no_se_crea_nada(raiz, tmp_path, monkeypatch):
    import hermes_constants

    otra = tmp_path / "otra-raiz"
    monkeypatch.setattr(hermes_constants, "get_default_hermes_root", lambda: otra)
    with pytest.raises(pt.TemplateError):
        pt.create_from_template("constructor", name="obra", home_root=raiz, copy_credentials=False)
    assert not (raiz / "profiles" / "obra").exists() and not otra.exists()
    assert [p.name for p in (raiz / "profiles").iterdir()] == []


@pytest.mark.platforms("linux")
def test_las_semillas_huerfanas_viejas_se_limpian_y_nada_mas(raiz, tmp_path):
    perfiles_dir = raiz / "profiles"
    perfiles_dir.mkdir(exist_ok=True)
    vieja = perfiles_dir / f"{pt.SEED_PREFIX}vieja"
    reciente = perfiles_dir / f"{pt.SEED_PREFIX}reciente"
    for d in (vieja, reciente):
        d.mkdir()
        (d / "config.yaml").write_text("model: {}\n", encoding="utf-8")
    ajena = tmp_path / "ajena"
    ajena.mkdir()
    (ajena / "dato").write_text("no se toca\n", encoding="utf-8")
    enlace = perfiles_dir / f"{pt.SEED_PREFIX}enlace"
    os.symlink(ajena, enlace)
    parecida = perfiles_dir / ".janitor-semillas-vieja"
    parecida.mkdir()
    hace_dos_horas = __import__("time").time() - 7200
    for d in (vieja, enlace, parecida):
        os.utime(d, (hace_dos_horas, hace_dos_horas), follow_symlinks=False)

    pt.create_from_template("constructor", name="obra", home_root=raiz, copy_credentials=False)

    assert not vieja.exists()
    assert reciente.is_dir() and parecida.is_dir() and enlace.is_symlink()
    assert (ajena / "dato").read_text(encoding="utf-8") == "no se toca\n"
    assert (perfiles_dir / "obra" / "config.yaml").is_file()


# ── La vista cubre lo que se enseña ────────────────────────────────────────


def test_confirmar_solo_con_true_y_la_vista_cubre_modelo_equipo_y_plantilla(cliente, raiz, proyecto, monkeypatch):
    previa = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "r"}).json()
    for valor in ("true", 1, "sí", [1]):
        r = cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "r", "vista": previa["vista"], "confirmar": valor})
        assert r.status_code == 200 and r.json()["creado"] is False
    assert not (raiz / "profiles" / "obra").exists()

    def confirmar_tras(cambio, deshacer) -> int:
        cambio()
        try:
            return cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "r", "vista": previa["vista"],
                                                       "confirmar": True}).status_code
        finally:
            deshacer()

    ruta = raiz / "config.yaml"
    original = ruta.read_bytes()
    otro = yaml.safe_load(original)
    otro["model"]["default"] = "otro-modelo"
    assert confirmar_tras(lambda: ruta.write_text(yaml.safe_dump(otro), encoding="utf-8"),
                          lambda: ruta.write_bytes(original)) == 409
    (raiz / "profiles" / "inv").mkdir(parents=True)
    (raiz / "profiles" / "inv" / "config.yaml").write_text("{}\n", encoding="utf-8")
    assert confirmar_tras(lambda: equipo.fijar("tienda", [{"agente": "inv", "rol": "x"}]),
                          lambda: equipo.fijar("tienda", [{"agente": "default", "rol": "principal"}])) == 409
    copia = raiz.parent / "plantillas"
    shutil.copytree(pt.TEMPLATES_ROOT, copia)
    (copia / "constructor" / "SOUL.md").write_text("## 4. Rol: otro\n\nOtro rol.\n", encoding="utf-8")
    assert confirmar_tras(lambda: monkeypatch.setattr(pt, "TEMPLATES_ROOT", copia),
                          lambda: monkeypatch.setattr(pt, "TEMPLATES_ROOT", pt.PACKAGE_ROOT / "templates")) == 409
    assert not (raiz / "profiles" / "obra").exists()
    # Con todo como estaba, la misma vista vale.
    assert cliente.post(_url("/agente"), json={"nombre": "obra", "rol": "r", "vista": previa["vista"],
                                               "confirmar": True}).status_code == 200


def test_tiempo_agotado_dice_que_el_equipo_no_se_toco(cliente, raiz, proyecto, monkeypatch):
    monkeypatch.setattr(perfiles, "create_agent", lambda *a, **k: {"ok": False, "error": perfiles.ERR_TIMEOUT})
    r = _crear(cliente, "obra")
    assert r.status_code == 504 and "tardó demasiado" in r.json()["detail"]
    assert _equipo(proyecto) == equipo.POR_DEFECTO


@pytest.mark.parametrize("argv", [["constructor", "x", "--copiar"], ["constructor", "x", ""], ["constructor", "x", "--sin-credenciales", "y"], ["constructor"]])
def test_el_proceso_hijo_no_acepta_argumentos_de_mas(raiz, argv, capsys):
    assert perfiles._main(argv) == 2
    assert not (raiz / "profiles" / "x").exists()


# ── Con skills del proyecto aprobadas (F8-16) ─────────────────────────────


def test_el_agente_nuevo_recibe_las_skills_aprobadas_sin_romper_la_aprobacion(cliente, raiz, proyecto):
    skill = proyecto / ".hermes" / "skills" / "alfa"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: alfa\ndescription: Skill alfa\n---\nALFA\n", encoding="utf-8")
    skills.aprobar("tienda", skills.examinar("tienda").huella)
    pt.create_from_template("investigador", name="ajeno", home_root=raiz)

    assert _crear(cliente, "obra").status_code == 200

    examen = skills.examinar("tienda")
    assert examen.situacion == skills.APROBADAS and examen.via_nativa == ()
    servida = skills.servido(skills.identificador(str(proyecto)), "alfa")
    assert servida in skills.registrables("obra")
    assert [s.servido for s in skills.servibles_en(str(proyecto), "obra")] == [servida]
    assert skills.registrables("ajeno") == {}
    assert servida in skills.registrables("default")
