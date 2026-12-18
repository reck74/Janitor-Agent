"""Skill ``janitor-obreros`` (F7-07) y su plantilla, Creador de proyectos (F7-08).

Todo pasa por el código real: el catálogo, ``create_from_template`` en un home
temporal, el índice de skills del prompt de sistema y ``skill_view``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from janitor import catalog as cat
from janitor import profile_templates as pt
from janitor.seed import ensure_home

SKILL = "janitor-obreros"
HERRAMIENTAS = {"obreros_enviar", "obreros_ver"}


@pytest.fixture
def root(tmp_path, monkeypatch):
    home = tmp_path / ".janitor"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.delenv("JANITOR_SKILLS_ROOT", raising=False)
    ensure_home(home)
    return home


def _indice(home: Path, monkeypatch, herramientas) -> set:
    """Skills del bloque ``<available_skills>`` que vería un agente con ``herramientas``."""
    from agent import skill_utils
    from agent.prompt_builder import build_skills_system_prompt, clear_skills_system_prompt_cache
    from tools.skills_sync import sync_skills

    monkeypatch.setenv("HERMES_HOME", str(home))
    skill_utils._external_dirs_cache_clear()
    clear_skills_system_prompt_cache()
    sync_skills(quiet=True)
    prompt = build_skills_system_prompt(available_tools=set(herramientas), available_toolsets={"terminal", "file"})
    block = prompt.split("<available_skills>", 1)[1].split("</available_skills>", 1)[0]
    return set(re.findall(r"^\s+- ([^:\s]+):", block, re.MULTILINE))


# ── Contrato entre el texto de la skill y el motor ──────────────────────────
#
# La skill le dice al agente qué parámetros, campos, modos y estados existen. Cada
# tabla de su «Referencia rápida» se compara con el esquema o los datos reales; las
# órdenes ``janitor obreros …`` que cita las comprueba ``test_janitor_proyectos_skills_doc``.

DOC = cat.resolve(cat.load_catalog().by_id()[SKILL]) / "SKILL.md"


def _filas(titulo: str) -> list[tuple[str, str]]:
    """(primera celda, segunda celda) de cada fila de datos de la tabla bajo ``### titulo``."""
    lineas = DOC.read_text(encoding="utf-8").splitlines()
    inicio = lineas.index(f"### {titulo}") + 1
    filas = []
    for linea in lineas[inicio:]:
        if linea.startswith("#"):
            break
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if linea.startswith("|") and len(celdas) >= 2 and not set(celdas[0]) <= {"-"}:
            filas.append((celdas[0], celdas[1]))
    assert filas[1:], f"la skill ya no tiene la tabla «{titulo}»: revisa esta prueba"
    return filas[1:]  # sin la cabecera


def _tabla(titulo: str) -> set[str]:
    """Los términos entre comillas invertidas de la primera celda de cada fila."""
    return {n for celda, _ in _filas(titulo) for n in re.findall(r"`([^`]+)`", celda)}


def _numero(texto: str) -> int:
    """El primer número de una celda; el punto es separador de miles («20.000»)."""
    return int(re.search(r"\d[\d.]*", texto).group().replace(".", ""))


def test_los_topes_que_cita_son_los_del_codigo():
    """Cada cifra de la tabla «Topes» sale de la constante que la aplica."""
    from janitor.obreros import ajustes, copias, encargo
    from janitor.plugin import obreros as plugin

    reales = {
        "trabajos a la vez": ajustes.POR_DEFECTO_A_LA_VEZ,
        "minutos por trabajo": ajustes.POR_DEFECTO_MINUTOS,
        "trabajos que lista": plugin._RECIENTES,
        "recorte de respuesta y pregunta en la lista": plugin._RECORTE_LISTA,
        "recorte de respuesta y pregunta con": plugin._RECORTE_VER,
        "encargo": encargo.LIMITE_ENCARGO_BYTES // 1024,
        "diff de una revisión de copia": copias.TOPE_DIFF_REVISION // 1024,
    }
    citados = {}
    for etiqueta, valor in _filas("Topes"):
        clave = next((k for k in reales if etiqueta.startswith(k)), None)
        assert clave is not None, f"tope sin constante conocida en la skill: {etiqueta!r}"
        citados[clave] = _numero(valor)
    assert citados == reales
    # Las dos que van en KiB lo dicen.
    assert all("KiB" in v for e, v in _filas("Topes") if e in ("encargo", "diff de una revisión de copia"))


def test_los_parametros_que_cita_son_los_del_esquema_real():
    from janitor.plugin import obreros as plugin

    assert _tabla("Parámetros de `obreros_enviar`") == set(plugin.ESQUEMA_ENVIAR["parameters"]["properties"])
    assert _tabla("Parámetros de `obreros_ver`") == set(plugin.ESQUEMA_VER["parameters"]["properties"])


def test_los_modos_y_estados_que_cita_son_los_del_motor():
    from janitor.obreros.encargo import MODOS
    from janitor.obreros.registro import ESTADOS

    assert _tabla("Modos") == set(MODOS)
    assert _tabla("Estados") == set(ESTADOS)


def test_los_campos_de_salida_que_cita_existen(tmp_path):
    from janitor.obreros import copias, trabajos

    trabajo = trabajos.Trabajo(id="t", ruta=tmp_path, datos={}, estado_datos={}, resultado=None, avisado=False)
    entrega = copias.Entrega("c", "b", "h", (), b"", tmp_path / "p.patch")
    assert _tabla("Campos del trabajo") <= set(trabajo.a_dict())
    assert _tabla("Salida de `janitor obreros copia diff ID --json`") <= set(entrega.a_dict())


def test_el_encargo_de_ejemplo_lo_acepta_el_validador_real():
    from janitor.obreros.encargo import validar

    bloques = re.findall(r"^```json\n(.*?)^```", DOC.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL)
    assert bloques, "la skill ya no trae un encargo de ejemplo: revisa esta prueba"
    for bloque in bloques:
        validar(json.loads(bloque))


def test_la_descripcion_cumple_las_normas():
    import hermes_yaml as yaml

    fm = yaml.safe_load(DOC.read_text(encoding="utf-8").split("---", 2)[1])
    assert fm["name"] == SKILL
    assert len(fm["description"]) <= 60 and fm["description"].endswith(".")


def test_la_entrada_del_catalogo_resuelve_y_va_en_creador_de_proyectos():
    catalog = cat.load_catalog()
    entrada = catalog.by_id()[SKILL]
    assert cat.check_entry(entrada) is None
    for plataforma in cat.PLATFORMS:
        assert SKILL in cat.skills_for_template("creador-proyectos", catalog=catalog, platform=plataforma)
    assert SKILL not in cat.skills_for_template("main", catalog=catalog)


def test_el_creador_de_proyectos_la_ve_aunque_las_herramientas_vayan_tras_el_buscador(root, monkeypatch):
    creado = pt.create_from_template("creador-proyectos", home_root=root)
    assert SKILL in creado.skills

    # El core difiere las herramientas de plugin tras tool_search: el agente no las
    # tiene en su lista directa, y la skill debe seguir a la vista.
    con_buscador = _indice(creado.path, monkeypatch, {"terminal", "tool_search", "tool_call"})
    directas = _indice(creado.path, monkeypatch, HERRAMIENTAS | {"terminal"})
    principal = _indice(root, monkeypatch, HERRAMIENTAS | {"terminal"})

    assert SKILL in con_buscador
    assert con_buscador == directas
    assert SKILL not in principal


def test_el_cargador_real_de_skills_la_sirve_en_el_perfil(root, monkeypatch):
    from agent import skill_utils
    from tools.skills_tool import skill_view

    creado = pt.create_from_template("creador-proyectos", name="obra", home_root=root)
    monkeypatch.setenv("HERMES_HOME", str(creado.path))
    skill_utils._external_dirs_cache_clear()

    vista = json.loads(skill_view(SKILL))

    assert vista["success"] is True, vista
    assert vista["name"] == SKILL
    assert vista["content"].strip()
    assert Path(vista["skill_dir"]).resolve() == cat.resolve(cat.load_catalog().by_id()[SKILL]).resolve()
