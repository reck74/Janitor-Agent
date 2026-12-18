"""``janitor profile create``: a profile made with upstream's command is a Janitor agent (F8-22).

The real launcher runs in a child process against a temp HOME; the result is
read back through the real plugin discovery, prompt sections and skill index,
next to the main agent the launcher seeded.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import hermes_yaml as yaml

from hermes_cli import plugins
from janitor import catalog as cat
from janitor.home import ASSETS_ROOT
from janitor.proyectos import adopcion, equipo, estado
from tests.janitor.legacy_home import launcher_env
from tests.janitor.skill_index import ESSENTIAL, skill_index


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    home = tmp_path / ".janitor"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(home))
    return home


def _janitor(tmp_path: Path, *argv: str, check: bool = True) -> subprocess.CompletedProcess:
    env = launcher_env(tmp_path)
    env["HERMES_HOME"] = str(tmp_path / ".janitor")
    result = subprocess.run(
        [sys.executable, "-m", "janitor.cli", *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=str(tmp_path), timeout=240, stdin=subprocess.DEVNULL, check=False,
    )
    if check:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


def _config(home: Path) -> dict:
    return yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))


def test_un_agente_creado_por_terminal_es_un_agente_janitor(root, tmp_path, monkeypatch):
    _janitor(tmp_path, "profile", "create", "raso", "--no-alias")
    perfil = root / "profiles" / "raso"

    config = _config(perfil)
    assert "janitor" in config["plugins"]["enabled"]
    assert config["display"]["skin"] == "sentry-janitor" and (perfil / "skins" / "sentry-janitor.yaml").is_file()
    assert config["janitor"][cat.TEMPLATE_KEY] == "main"
    assert (perfil / "SOUL.md").read_text(encoding="utf-8") == (ASSETS_ROOT / "SOUL.md").read_text(encoding="utf-8")
    assert (perfil / ".no-bundled-skills").is_file()
    # Lo mismo que ve el principal: el catálogo de `main`, sin el paquete de upstream (A→B→A).
    vistas = [skill_index(h, monkeypatch) for h in (root, perfil, root)]
    assert vistas[0] == vistas[1] == vistas[2] == set(cat.skills_for_template("main")) | {ESSENTIAL}

    # En el equipo de un proyecto adoptado, el plugin le da la ficha del proyecto.
    monkeypatch.setenv("HERMES_HOME", str(root))
    proyecto = tmp_path / "proyectos" / "tienda"
    (proyecto / ".janitor").mkdir(parents=True)
    (proyecto / ".janitor" / "proyecto.yaml").write_text("nombre: Tienda\n", encoding="utf-8")
    estado.fijar_carpeta(str(proyecto.parent))
    adopcion.adoptar("tienda", adopcion.examinar("tienda").huella)
    equipo.fijar("tienda", [{"agente": "default", "rol": "principal"}, {"agente": "raso", "rol": "revisor"}])

    monkeypatch.setenv("HERMES_HOME", str(perfil))
    plugins._reset_plugin_managers_for_tests()
    try:
        plugins.discover_plugins(force=True)
        secciones = {s.id: s.content for s in plugins.render_system_prompt_sections(
            {"cwd": os.path.realpath(proyecto), "profile_name": "raso", "session_id": "s1"})}
    finally:
        plugins._reset_plugin_managers_for_tests()
    assert "Tu papel en este proyecto: revisor" in secciones.get("janitor.proyecto", "")


def _es_agente_janitor(perfil: Path) -> bool:
    config = _config(perfil) if (perfil / "config.yaml").is_file() else {}
    return (
        "janitor" in ((config.get("plugins") or {}).get("enabled") or [])
        and (perfil / ".no-bundled-skills").is_file()
        and (perfil / "SOUL.md").read_text(encoding="utf-8") == (ASSETS_ROOT / "SOUL.md").read_text(encoding="utf-8")
    )


def test_sin_modelo_en_el_perfil_activo_tambien_nace_agente_janitor(root, tmp_path):
    from janitor.seed import ensure_home

    ensure_home(root)
    config = _config(root)
    del config["model"]  # upstream no escribe entonces ningún config.yaml en el perfil nuevo
    (root / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")

    _janitor(tmp_path, "profile", "create", "sinmodelo", "--no-alias")

    assert _es_agente_janitor(root / "profiles" / "sinmodelo")


def test_un_flag_global_con_valor_antes_del_subcomando_no_lo_esquiva(root, tmp_path):
    salida = _janitor(tmp_path, "-s", "pdf", "profile", "create", "Mayus", "--no-alias")

    assert _es_agente_janitor(root / "profiles" / "mayus")
    assert "'mayus'" in salida.stdout  # el nombre real del perfil, no el tecleado


def _sin_consulta_de_actualizaciones(home: Path) -> None:
    """``updates.check: false``: el interruptor de upstream para que ``--version`` no pregunte a GitHub."""
    config = _config(home)
    config["updates"] = {"check": False}
    (home / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")


def _version(tmp_path: Path, *argv: str) -> subprocess.CompletedProcess:
    """``--version profile create …``: upstream imprime la versión y vuelve con 0 sin despachar."""
    salida = _janitor(tmp_path, "--version", "profile", "create", *argv, "--no-alias")
    assert "THE JANITOR" in salida.stdout
    assert "agente" not in (salida.stdout + salida.stderr).lower()  # ni éxito ni aviso
    return salida


def test_un_perfil_que_ya_existia_no_se_toca_aunque_upstream_no_despache(root, tmp_path):
    """``--version`` hace que upstream vuelva sin crear nada: ni el perfil del usuario ni el anuncio cambian."""
    _janitor(tmp_path, "profile", "create", "mio", "--no-alias")
    _sin_consulta_de_actualizaciones(root)
    perfil = root / "profiles" / "mio"
    (perfil / "config.yaml").write_text("model:\n  default: mi-modelo\n", encoding="utf-8")
    (perfil / "SOUL.md").write_text("Mi alma, editada a mano.\n", encoding="utf-8")
    (perfil / ".no-bundled-skills").unlink()
    antes = {n: (perfil / n).read_bytes() for n in ("config.yaml", "SOUL.md")}

    _version(tmp_path, "mio")
    _version(tmp_path, "mio", "--clone")
    _version(tmp_path, "noexiste")

    assert {n: (perfil / n).read_bytes() for n in antes} == antes
    assert not (perfil / ".no-bundled-skills").exists()
    assert not (root / "profiles" / "noexiste").exists()


def _perfil_borrado_que_reaparece(root: Path, tmp_path: Path, nombre: str) -> Path:
    """``profile delete`` deja la marca de borrado; algo (logs, cron) vuelve a crear la carpeta vacía.

    Desde v1.0.4 un proceso que importa el motor no puede recrearla (``hermes_constants``, gancho de
    auditoría sobre ``os.mkdir``), pero uno que no lo importa, o una restauración de copia, sí; aquí se
    simula con la puerta de la restauración."""
    from hermes_constants import named_profile_is_deleted, restoring_profile_homes

    _janitor(tmp_path, "profile", "create", nombre, "--no-alias")
    _janitor(tmp_path, "profile", "delete", nombre, "--yes")
    perfil = root / "profiles" / nombre
    with restoring_profile_homes():
        (perfil / "logs").mkdir(parents=True)
    assert named_profile_is_deleted(perfil), "premisa: la carpeta reaparecida sigue marcada como borrada"
    return perfil


def test_un_perfil_borrado_cuya_carpeta_reaparece_nace_agente_janitor(root, tmp_path):
    perfil = _perfil_borrado_que_reaparece(root, tmp_path, "r3n")

    _janitor(tmp_path, "profile", "create", "r3n", "--no-alias")

    assert _es_agente_janitor(perfil)


def test_version_sobre_la_carpeta_reaparecida_no_la_toca(root, tmp_path):
    perfil = _perfil_borrado_que_reaparece(root, tmp_path, "r3n")
    _sin_consulta_de_actualizaciones(root)

    _version(tmp_path, "r3n")

    assert sorted(p.name for p in perfil.iterdir()) == ["logs"] and not any((perfil / "logs").iterdir())


@pytest.mark.parametrize("args,es_gateway", [
    (["-m", "x", "gateway", "run"], True),     # el valor de un flag global no es el subcomando
    (["-m", "gateway", "run"], False),          # «gateway» es el valor de -m; el subcomando es «run»
])
def test_un_flag_global_con_valor_no_cambia_que_subcomando_se_reconoce(tmp_path, monkeypatch, args, es_gateway):
    monkeypatch.setenv("HOME", str(tmp_path))
    import janitor.cli as jc

    entregado = jc._gateway_handoff_argv(["janitor", *args], "/venv/bin/python")
    assert (entregado is not None) is es_gateway


def test_un_clon_copia_su_origen_y_tampoco_recibe_el_paquete_de_upstream(root, tmp_path, monkeypatch):
    _janitor(tmp_path, "profile", "create", "gemelo", "--clone", "--no-alias")
    perfil = root / "profiles" / "gemelo"

    assert _config(perfil) == _config(root)
    assert (perfil / "SOUL.md").read_bytes() == (root / "SOUL.md").read_bytes()
    assert skill_index(perfil, monkeypatch) == skill_index(root, monkeypatch)
