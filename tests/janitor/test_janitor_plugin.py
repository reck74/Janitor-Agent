"""The Janitor plugin, loaded through the real entry-point discovery path.

PM's test environment never installs the checkout (``no_install_project``), so the
``janitor`` entry point is not in any installed metadata. :func:`install_checkout_metadata`
writes it the way a source-layout install does (``scripts.build.agent.write_metadata``)
and puts it first on ``sys.path``, where ``importlib.metadata`` finds it.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import hermes_yaml as yaml

from hermes_cli import plugins
from hermes_constants import get_hermes_home

REPO_ROOT = Path(__file__).resolve().parents[2]

INSTRUCTION = "Responde solo en español o inglés."


def _write_config(cfg: dict) -> None:
    home = get_hermes_home()
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")


def install_checkout_metadata(site: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The checkout's distribution metadata (entry points included) under ``site``, first on ``sys.path``."""
    from scripts.build.agent import write_metadata

    write_metadata(REPO_ROOT / "pyproject.toml", site)
    monkeypatch.syspath_prepend(str(site))


@pytest.fixture
def discover(tmp_path, monkeypatch):
    install_checkout_metadata(tmp_path / "site", monkeypatch)

    def _discover():
        plugins._reset_plugin_managers_for_tests()
        plugins.discover_plugins(force=True)
        return plugins.get_plugin_manager()

    yield _discover
    plugins._reset_plugin_managers_for_tests()


def test_language_instruction_lands_in_new_session_prompt(discover):
    _write_config({"plugins": {"enabled": ["janitor"]}, "janitor": {"language_instruction": INSTRUCTION}})
    discover()

    from agent.system_prompt import _frozen_plugin_prompt_sections

    agent = SimpleNamespace(session_id="s1", model="m", provider="p", platform="cli")
    sections = _frozen_plugin_prompt_sections(agent)

    assert [(s.id, s.content) for s in sections] == [("janitor.language", INSTRUCTION)]


def test_empty_instruction_adds_no_section(discover):
    _write_config({"plugins": {"enabled": ["janitor"]}})
    discover()

    assert plugins.render_system_prompt_sections({}) == []


def test_plugin_is_opt_in(discover):
    _write_config({"plugins": {"enabled": []}, "janitor": {"language_instruction": INSTRUCTION}})
    manager = discover()

    assert plugins.render_system_prompt_sections({}) == []
    loaded = manager._plugins.get("janitor")
    assert loaded is not None and loaded.enabled is False


def test_enabled_plugin_registers_its_hooks(discover):
    _write_config({"plugins": {"enabled": ["janitor"]}})
    manager = discover()

    loaded = manager._plugins["janitor"]
    assert loaded.enabled and not loaded.error
    assert plugins.has_hook("pre_gateway_dispatch")
    assert "services" in manager._cli_commands
    assert "plantillas" in manager._cli_commands
    assert "limpiar-skills" in manager._cli_commands
    # A Janitor agent is a Hermes profile (directive 19): no parallel agent command.
    assert "agents" not in manager._cli_commands


def test_enabled_plugin_gives_gateways_the_janitor_tips(discover, monkeypatch):
    """The machine's gateway, which upstream starts without the launcher, shows Janitor's tip on /reset."""
    from hermes_cli import tips
    from janitor.tips_es import JANITOR_TIPS, get_janitor_tip

    monkeypatch.setattr(tips, "get_random_tip", lambda exclude_recent=0: "upstream tip")
    _write_config({"plugins": {"enabled": ["janitor"]}})
    discover()

    from hermes_cli.tips import get_random_tip  # how gateway/slash_commands_session.py reads it

    assert get_random_tip is get_janitor_tip and get_random_tip() in JANITOR_TIPS
