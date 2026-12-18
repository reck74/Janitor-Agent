"""``janitor limpiar-skills``: the upstream skill pack an agent got, to the trash, only when confirmed.

The agent is created with upstream's real ``provision_profile`` and no Janitor create hook, so
upstream's real skill sync fills it as it did before the touchpoint; the command then runs
against that profile and the result is read back from the disk and from upstream's own sync.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from janitor import limpiar_skills
from janitor.seed import ensure_home


@pytest.fixture
def agente(tmp_path, monkeypatch) -> Path:
    from hermes_cli import profile_provision

    root = tmp_path / ".janitor"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(root))
    monkeypatch.setattr(profile_provision, "_CREATE_HOOKS", [], raising=False)
    # A plugin discovery later in the test (a clone reads the memory providers) must not register it.
    monkeypatch.setattr(profile_provision, "register_create_hook", lambda _hook: None, raising=False)
    ensure_home(root)
    request = profile_provision.ProfileCreateRequest(name="raso", alias=False, quiet=True)
    return Path(profile_provision.provision_profile(request).path)


def _skills(agente: Path) -> dict[str, Path]:
    return {md.parent.name: md.parent for md in (agente / "skills").rglob("SKILL.md")
            if not any(p.startswith(".") for p in md.relative_to(agente / "skills").parts)}


def _orden(*argv: str, preguntar=None) -> tuple[int, str]:
    parser = argparse.ArgumentParser(prog="janitor limpiar-skills")
    limpiar_skills.setup_parser(parser)
    salida: list[str] = []
    rc = limpiar_skills.handle(parser.parse_args(list(argv)), out=salida.append, preguntar=preguntar)
    return rc, "\n".join(salida)


def _preparar(agente: Path) -> tuple[str, str]:
    """Una skill de upstream editada a mano y una que el usuario instaló por su cuenta."""
    antes = _skills(agente)
    editada = next(n for n in sorted(antes) if n != "hermes-agent")
    (antes[editada] / "SKILL.md").write_text(
        (antes[editada] / "SKILL.md").read_text(encoding="utf-8") + "\nMi nota.\n", encoding="utf-8")
    propia = agente / "skills" / "mias" / "mi-skill"
    propia.mkdir(parents=True)
    (propia / "SKILL.md").write_text("---\nname: mi-skill\ndescription: mía\n---\nHola\n", encoding="utf-8")
    return editada, "mi-skill"


def test_sin_confirmacion_no_mueve_nada(agente):
    antes = _skills(agente)
    assert len(antes) > 5  # premisa: upstream copió su paquete

    for argv, preguntar in ((("raso", "--dry-run"), None), (("raso",), None), (("raso",), lambda _q: "n")):
        rc, salida = _orden(*argv, preguntar=preguntar)
        assert rc == 0 and "→ papelera" in salida
        assert _skills(agente) == antes
    assert not (agente / ".papelera").exists()


def test_con_confirmacion_manda_a_la_papelera_solo_las_intactas(agente, monkeypatch):
    editada, propia_nombre = _preparar(agente)
    manifiesto = (agente / "skills" / ".bundled_manifest").read_bytes()

    rc, salida = _orden("raso", preguntar=lambda _q: "sí")

    assert rc == 0 and "papelera" in salida
    quedan = _skills(agente)
    assert set(quedan) == {"hermes-agent", editada, propia_nombre}
    assert f"se queda  {editada}" in salida and propia_nombre not in salida
    papelera = next((agente / ".papelera").iterdir())
    assert len([md for md in papelera.rglob("SKILL.md")]) > 5  # nada borrado: todo está ahí
    assert (agente / "skills" / ".bundled_manifest").read_bytes() == manifiesto

    # El sync de upstream las lee como retiradas por el usuario: no las devuelve, ni sin la marca.
    from tools.skills_sync import sync_skills

    monkeypatch.setenv("HERMES_HOME", str(agente))
    assert not (agente / ".no-bundled-skills").exists()
    sync_skills(quiet=True)
    assert set(_skills(agente)) == {"hermes-agent", editada, propia_nombre}


def test_yes_no_pregunta_y_un_agente_que_no_existe_es_un_error(agente):
    _preparar(agente)
    rc, _salida = _orden("raso", "--yes")
    assert rc == 0
    rc, salida = _orden("raso", "--yes")
    assert rc == 0 and "→ papelera" not in salida  # a la segunda no queda nada que mover

    rc, salida = _orden("no-existe")
    assert rc == 1 and "no hay ningún agente" in salida
