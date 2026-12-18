"""An agent created by an upstream path becomes a Janitor agent at the next start (task F10-52).

The app's «Agentes» page creates a profile through upstream's ``provision_profile`` (the
``profiles.create`` RPC and ``POST /api/profiles`` both end there). These tests create
profiles with that real function, then run what the launcher and ``janitor update`` run
(``janitor.migrations.migrate_and_apply_catalog``) and read the result back from disk and
from the real skill index.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import hermes_yaml as yaml

from janitor import catalog as cat
from janitor import migrations
from janitor.home import ASSETS_ROOT
from janitor.seed import ensure_home
from tests.janitor.skill_index import skill_index

DONE = ".janitor-agente"
_REGISTRAR_DE_VERDAD = getattr(__import__("hermes_cli.profile_provision", fromlist=["_"]),
                               "register_create_hook", None)
REFUSED = ["hermes-mobile-app-connector", "qqbot", "weixin"]


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    """A seeded Janitor root. No create hook registered: what a process that never loaded the
    Janitor plugin creates, the case the start-up pass is the safety net for."""
    from hermes_cli import profile_provision

    home = tmp_path / ".janitor"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr(profile_provision, "_CREATE_HOOKS", [], raising=False)
    # A plugin discovery later in the test (a clone reads the memory providers) must not register it.
    monkeypatch.setattr(profile_provision, "register_create_hook", lambda _hook: None, raising=False)
    ensure_home(home)
    return home


def _crear(nombre: str, **kwargs) -> Path:
    """What the «Agentes» page does: upstream's one way to create a profile."""
    from hermes_cli.profile_provision import ProfileCreateRequest, provision_profile

    return Path(provision_profile(ProfileCreateRequest(name=nombre, alias=False, quiet=True, **kwargs)).path)


def _pasada(root: Path, wait: float = 0.3) -> tuple[list[str], str]:
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        notes = migrations.migrate_and_apply_catalog([root], root, wait=wait)
    return notes, err.getvalue()


def _config(home: Path) -> dict:
    return yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8")) or {}


def _escribir(home: Path, config: dict) -> None:
    (home / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def _arbol(home: Path) -> dict:
    return {p.relative_to(home).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(home.rglob("*")) if p.is_file() and not p.name.endswith(".lock")}


def test_un_agente_creado_sin_clonar_desde_la_pagina_agentes_queda_como_janitor(root, monkeypatch):
    perfil = _crear("raso")
    modelo = _config(perfil).get("model")
    assert "janitor" not in ((_config(perfil).get("plugins") or {}).get("enabled") or [])  # lo que deja upstream

    notes, err = _pasada(root)

    assert notes == []
    config = _config(perfil)
    assert "janitor" in config["plugins"]["enabled"]
    assert config["nous"]["guest"] is False
    assert config["tools"]["connectors"]["enabled"] is False
    assert config["cli"]["expose_on_path"] is False
    assert config["plugins"]["install_defaults"] is False
    assert config["plugins"]["auto_apply"] is False and config["plugins"]["auto_update_check_hours"] == 0
    assert all(p in config["plugins"]["disabled"] for p in REFUSED)
    assert "catalog" in config["agent"]["disabled_toolsets"]
    assert config["skills"]["project_discovery"] is False
    assert config["display"]["language"] == "es" and config["display"]["skin"] == "sentry-janitor"
    assert config["janitor"][cat.TEMPLATE_KEY] == "main"
    assert config.get("model") == modelo  # el modelo es del usuario: nunca sale de la semilla
    assert (perfil / "SOUL.md").read_bytes() == (ASSETS_ROOT / "SOUL.md").read_bytes()
    assert (perfil / "skins" / "sentry-janitor.yaml").is_file()
    assert (perfil / ".no-bundled-skills").is_file()
    # Las skills del catálogo llegan a su prompt; las que upstream copió al crearlo siguen ahí y se informan.
    indice = skill_index(perfil, monkeypatch)
    assert set(cat.skills_for_template("main")) <= indice
    assert "skills del paquete de upstream" in err and "no borro ninguna" in err
    assert "janitor limpiar-skills raso" in err  # remite a la orden que las manda a la papelera
    assert (perfil / "skills" / ".bundled_manifest").is_file()


def test_lo_que_el_usuario_puso_se_respeta_y_se_informa(root):
    perfil = _crear("mio", soul="Soy el agente de Ana.\n")
    config = _config(perfil)
    config.update({"nous": {"guest": True}, "plugins": {"enabled": ["spotify"]}, "display": {"language": "en"}})
    _escribir(perfil, config)

    _notes, err = _pasada(root)

    config = _config(perfil)
    assert config["nous"]["guest"] is True
    assert config["plugins"]["enabled"] == ["spotify", "janitor"]
    assert "spotify" not in config["plugins"]["disabled"]
    assert config["display"]["language"] == "en" and config["display"]["skin"] == "sentry-janitor"
    assert (perfil / "SOUL.md").read_text(encoding="utf-8") == "Soy el agente de Ana.\n"
    for aviso in ("nous.guest ya vale true", "display.language ya vale en", "SOUL.md es tuyo"):
        assert aviso in err


def test_los_plugins_por_defecto_que_encendio_el_motor_se_apagan_sin_desinstalar(root):
    """Decisión del dueño (2026-12-17): en un agente que Janitor nunca preparó, un plugin por defecto
    encendido lo encendió el motor al crearlo; pasa a ``plugins.disabled`` y sigue en el disco."""
    perfil = _crear("raso")
    config = _config(perfil)
    config["plugins"] = {"enabled": ["google", "spotify", "un-default-nuevo"]}
    config["_default_plugins_installed"] = ["google", "un-default-nuevo"]  # el registro del instalador de upstream
    _escribir(perfil, config)
    for nombre in ("google", "un-default-nuevo"):
        (perfil / "plugins" / nombre).mkdir(parents=True)

    _notes, err = _pasada(root)

    config = _config(perfil)
    assert config["plugins"]["enabled"] == ["spotify", "janitor"]
    assert {"google", "un-default-nuevo"} <= set(config["plugins"]["disabled"])
    assert (perfil / "plugins" / "google").is_dir() and (perfil / "plugins" / "un-default-nuevo").is_dir()
    assert "Los encendió el motor por su cuenta" in err
    assert "janitor -p raso plugins enable" in err
    assert "encendiste tú" not in err


@pytest.mark.parametrize("registro", [
    {},  # un agente de la app anterior a 1.0: su motor no encendía nada por su cuenta y no dejó registro
    {"_left_core_installed": ["google"]},  # lo instaló la migración porque el agente usaba Gemini
    {"_left_core_installed": ["google"], "_default_plugins_installed": ["google"]},
    # Lo puso el pase por defecto del motor, pero el agente usa Gemini (dueño, 2026-12-18): apagarlo lo
    # dejaría sin proveedor, aunque la migración de upstream aún no lo haya registrado como suyo.
    {"_default_plugins_installed": ["google"]},
])
def test_sin_registro_del_motor_un_plugin_encendido_es_del_usuario_y_sigue_encendido(root, registro):
    """Solo se apaga lo que el registro de plugins por defecto del motor dice que encendió él, y nunca el
    plugin de una función que el agente usa: ``google`` de un agente con Gemini sigue encendido y no se
    anuncia apagado. ``google`` ya no es un plugin que la base rechace: no se informa de él."""
    perfil = root / "profiles" / "trabajo"
    perfil.mkdir(parents=True)
    _escribir(perfil, {"model": {"default": "gemini-2.5-pro", "provider": "gemini"},
                       "plugins": {"enabled": ["google"], "disabled": []}, **registro})
    (perfil / "SOUL.md").write_text("Eres mi asistente de trabajo.\n", encoding="utf-8")
    (perfil / "plugins" / "google").mkdir(parents=True)

    _notes, err = _pasada(root)

    config = _config(perfil)
    assert "google" in config["plugins"]["enabled"]
    assert "google" not in config["plugins"]["disabled"]
    assert {"hermes-mobile-app-connector", "qqbot", "weixin"} <= set(config["plugins"]["disabled"])
    assert "pasan a plugins.disabled" not in err and "Los encendió el motor" not in err
    assert "google está en plugins.enabled" not in err
    assert (perfil / DONE).is_file()


def test_en_un_agente_preparado_por_janitor_un_plugin_encendido_se_respeta_sin_atribuirlo(root):
    perfil = _crear("gemelo", clone_from="default", clone_config=True)
    config = _config(perfil)
    config["plugins"]["enabled"].append("qqbot")
    config["plugins"]["disabled"].remove("qqbot")
    _escribir(perfil, config)

    _notes, err = _pasada(root)

    assert "qqbot" in _config(perfil)["plugins"]["enabled"]
    assert "qqbot está en plugins.enabled y sigue encendido" in err
    assert "janitor -p gemelo plugins disable qqbot" in err
    assert "encendiste" not in err


def test_un_agente_creado_por_la_app_nace_janitor_antes_de_sembrar_skills_y_plugins(root, monkeypatch):
    """Touchpoint ``profile-create-hooks``: el plugin Janitor, cargado como lo carga el gateway de la
    app, prepara el perfil dentro de ``provision_profile``, antes del paquete de skills de upstream y
    del pase de plugins por defecto. No hace falta ningún arranque después."""
    from hermes_cli import default_plugins, plugins
    from tests.janitor.test_janitor_plugin import install_checkout_metadata

    from hermes_cli import profile_provision

    # The real thing: the plugin's own registration, as the gateway runs it.
    monkeypatch.setattr(profile_provision, "register_create_hook", _REGISTRAR_DE_VERDAD, raising=False)
    install_checkout_metadata(root.parent / "site", monkeypatch)
    plugins._reset_plugin_managers_for_tests()
    plugins.discover_plugins(force=True)  # lo que hace el gateway al cargar su config
    politica: list[str] = []

    def ensure_espia(*, homes, **_kwargs):
        politica.extend(default_plugins.fetch_policy(h) for h in homes)
        return 4, {}

    monkeypatch.delenv("HERMES_DISABLE_LAZY_INSTALLS", raising=False)
    monkeypatch.setattr(default_plugins, "ensure_defaults", ensure_espia)
    try:
        perfil = _crear("raso")
        clon = _crear("gemelo", clone_from="default", clone_config=True)
    finally:
        plugins._reset_plugin_managers_for_tests()

    assert politica == ["denied"]  # el pase de plugins por defecto no instala nada
    manifiesto = (perfil / "skills" / ".bundled_manifest").read_text(encoding="utf-8")
    assert [line.split(":")[0] for line in manifiesto.splitlines() if line.strip()] == ["hermes-agent"]
    config = _config(perfil)
    assert "janitor" in config["plugins"]["enabled"] and config["janitor"][cat.TEMPLATE_KEY] == "main"
    assert (perfil / "SOUL.md").read_bytes() == (ASSETS_ROOT / "SOUL.md").read_bytes()
    assert (perfil / DONE).is_file() and (clon / DONE).is_file()
    assert (clon / ".no-bundled-skills").is_file()


def test_la_pasada_es_idempotente_y_no_repone_lo_que_el_usuario_quita_despues(root):
    perfil = _crear("raso")
    _pasada(root)
    antes = _arbol(root)

    notes, err = _pasada(root)
    assert notes == [] and err == "" and _arbol(root) == antes

    config = _config(perfil)
    config["plugins"]["enabled"].remove("janitor")
    _escribir(perfil, config)
    (perfil / ".no-bundled-skills").unlink()
    _pasada(root)
    assert "janitor" not in _config(perfil)["plugins"]["enabled"]
    assert not (perfil / ".no-bundled-skills").exists()


def test_un_config_roto_se_nombra_y_los_demas_agentes_siguen(root):
    roto = _crear("roto")
    (roto / "config.yaml").write_text("a: [sin cerrar\n", encoding="utf-8")
    raso = _crear("raso")

    notes, _err = _pasada(root)

    assert any(str(roto / "config.yaml") in n for n in notes)
    assert (roto / "config.yaml").read_text(encoding="utf-8") == "a: [sin cerrar\n"
    assert not (roto / DONE).exists()
    assert "janitor" in _config(raso)["plugins"]["enabled"]
    assert any(str(roto / "config.yaml") in n for n in _pasada(root)[0])  # se reintenta en cada arranque


def test_un_clon_hecho_en_la_pagina_agentes_recibe_la_marca_sin_tocar_lo_copiado(root):
    perfil = _crear("gemelo", clone_from="default", clone_config=True)
    config = (perfil / "config.yaml").read_bytes()
    soul = (perfil / "SOUL.md").read_bytes()
    assert not (perfil / ".no-bundled-skills").exists()  # upstream no copia la marca

    _pasada(root)

    assert (perfil / ".no-bundled-skills").is_file()
    assert (perfil / "config.yaml").read_bytes() == config
    assert (perfil / "SOUL.md").read_bytes() == soul


def test_respeta_el_bloqueo_de_la_migracion(root):
    perfil = _crear("raso")
    antes = (perfil / "config.yaml").read_bytes()
    holder = subprocess.Popen(
        [sys.executable, "-c", textwrap.dedent(f"""
            import sys
            from pathlib import Path
            from janitor import migrations
            with migrations.MigrationLock(Path({str(root)!r})) as lock:
                print("held" if lock.acquired else "free", flush=True)
                sys.stdin.read()
        """)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=str(ASSETS_ROOT.parent.parent),
    )
    try:
        assert holder.stdout.readline().strip() == "held"
        notes, _err = _pasada(root)
        assert "otro proceso" in " ".join(notes)
        assert (perfil / "config.yaml").read_bytes() == antes and not (perfil / DONE).exists()
    finally:
        holder.communicate("", timeout=30)

    assert _pasada(root)[0] == []
    assert "janitor" in _config(perfil)["plugins"]["enabled"]
