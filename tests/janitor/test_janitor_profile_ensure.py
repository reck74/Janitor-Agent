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
REFUSED = ["hermes-mobile-app-connector", "google", "qqbot", "weixin"]


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    home = tmp_path / ".janitor"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(home))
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
    assert (perfil / "skills" / ".bundled_manifest").is_file()


def test_lo_que_el_usuario_puso_se_respeta_y_se_informa(root):
    perfil = _crear("mio", soul="Soy el agente de Ana.\n")
    config = _config(perfil)
    config.update({"nous": {"guest": True}, "plugins": {"enabled": ["google"]}, "display": {"language": "en"}})
    _escribir(perfil, config)

    _notes, err = _pasada(root)

    config = _config(perfil)
    assert config["nous"]["guest"] is True
    assert config["plugins"]["enabled"] == ["google", "janitor"]
    assert "google" not in config["plugins"]["disabled"]
    assert config["display"]["language"] == "en" and config["display"]["skin"] == "sentry-janitor"
    assert (perfil / "SOUL.md").read_text(encoding="utf-8") == "Soy el agente de Ana.\n"
    for aviso in ("nous.guest ya vale true", "google está en plugins.enabled", "display.language ya vale en",
                  "SOUL.md es tuyo"):
        assert aviso in err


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
