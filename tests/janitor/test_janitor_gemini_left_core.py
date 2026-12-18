"""The Gemini provider plugin (``google``) is off only while it is not used (owner, 2026-12-18).

Since Hermes v1.0.4 Gemini lives in the catalog plugin ``google``. Upstream's left-core migration
(``hermes_cli.left_core_migration``) runs in Janitor (directive #8, exception of 2026-12-18): it
installs, at the catalog's pin, the plugin of a feature the home already uses. These tests run that
real migration, the real enable and the real provider registry in a Janitor home; only the download
is replaced, by a tree that registers the ``gemini`` provider as the real plugin does:

* a 0.21.5 home that used Gemini, after layout v3 and one start, has ``google`` installed, ON, and
  ``gemini`` resolves;
* a new home that never uses Gemini downloads nothing;
* a new home whose user picks Gemini later gets ``google`` installed and ON at the next resolution of
  the provider, also in a process that started before (the app's gateway).

Its notices reach a Spanish Janitor user in Spanish and name ``janitor`` (touchpoint ``left-core-copy``).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import hermes_yaml as yaml

from janitor import locales, migrations, seed
from janitor.home import LAYOUT_MARKER

GEMINI_KEY = "GEMINI_API_KEY=AIzaFAKEFAKEFAKEFAKEFAKEFAKEFAKEFAKE12\n"


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    from agent.i18n import reset_language_cache
    from hermes_cli import plugin_catalog
    from hermes_cli.left_core_migration import migrate

    home = tmp_path / ".janitor"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    # The runner fences lazy installs off; a Janitor home keeps them on (plan decision 2.10).
    monkeypatch.delenv("HERMES_DISABLE_LAZY_INSTALLS", raising=False)
    monkeypatch.setattr(plugin_catalog, "load_catalog_live", lambda *a, **k: plugin_catalog.load_catalog())
    monkeypatch.setattr(migrate, "_attempted", set())
    monkeypatch.setattr(migrate, "_attempted_with", {})
    monkeypatch.setenv(locales.ENV_VAR, str(locales.build(tmp_path / "locales")))
    reset_language_cache()
    yield home
    reset_language_cache()


@pytest.fixture
def downloads(monkeypatch) -> list[str]:
    """Replaces only the download of upstream's unattended install: the tree it places registers the
    ``gemini`` provider, and the enable is upstream's own (the one the real install runs)."""
    from hermes_cli import plugins_cmd

    calls: list[str] = []

    def install(identifier, *, force, enable, catalog_name=None, unattended=False, **_kw):
        from hermes_constants import get_hermes_home

        calls.append(catalog_name)
        tree = Path(get_hermes_home()) / "plugins" / catalog_name
        tree.mkdir(parents=True, exist_ok=True)
        (tree / "plugin.yaml").write_text(f"name: {catalog_name}\nversion: 1.1.0\nkind: model-provider\n",
                                          encoding="utf-8")
        (tree / "__init__.py").write_text(
            "from providers import register_provider\nfrom providers.base import ProviderProfile\n"
            "register_provider(ProviderProfile(name='gemini', display_name='Gemini (prueba)',\n"
            "    env_vars=('GEMINI_API_KEY', 'GOOGLE_API_KEY')))\n", encoding="utf-8")
        enabled = plugins_cmd._set_plugin_enabled(catalog_name, enable=True, unless_disabled=unattended)
        return {"ok": True, "plugin_name": catalog_name, "enabled": enabled,
                **({} if enabled else {"kept_disabled": True})}

    def commit(enabled, disabled, **_kw):
        """PM's admission writes the selection it validated; its environment sync is covered upstream."""
        from hermes_cli.config import atomic_config_write, read_user_config_raw
        from hermes_constants import get_hermes_home

        path = Path(get_hermes_home()) / "config.yaml"
        config = read_user_config_raw(path)
        config.setdefault("plugins", {}).update(enabled=sorted(enabled), disabled=sorted(disabled))
        atomic_config_write(path, config)

    monkeypatch.setattr(plugins_cmd, "dashboard_install_plugin", install)
    monkeypatch.setattr("hermes_cli.plugins_admission.admit_plugin_set_change", commit)
    return calls


def _config(home: Path) -> dict:
    return yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8")) or {}


def _choose_gemini(home: Path) -> None:
    config = _config(home)
    config["model"] = {"provider": "gemini", "default": "gemini-2.5-pro"}
    (home / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    with open(home / ".env", "a", encoding="utf-8") as env:
        env.write(GEMINI_KEY)


def _start(provider: str) -> list[str]:
    """What one start does: the app or CLI resolves the provider (``runtime_provider`` calls
    ``recover_for_provider``), then the agent starts (``recover_at_startup``). Returns the notices
    kept for the next turn someone sees."""
    from hermes_cli.left_core_migration import claim_kept_notices, migrate, recover_for_provider

    recover_for_provider(provider)
    migrate.recover_at_startup()
    return claim_kept_notices()


def _assert_google_on(home: Path, notices: list[str]) -> None:
    from providers import get_provider_profile

    plugins = _config(home)["plugins"]
    assert "google" in plugins["enabled"] and "google" not in (plugins.get("disabled") or [])
    assert get_provider_profile("gemini") is not None
    assert any("Instalé el plugin 'google' del catálogo" in n for n in notices), notices
    assert not any("hermes" in n.lower().replace("hermes_", "") for n in notices), notices


def test_a_0215_gemini_home_after_v3_and_one_start_has_google_on(home, downloads):
    (home / "config.yaml").write_text(
        "_config_version: 30\nmodel:\n  default: gemini-2.5-pro\n  provider: gemini\n"
        "display:\n  language: es\nplugins:\n  enabled: [janitor]\n", encoding="utf-8")
    (home / ".env").write_text(GEMINI_KEY, encoding="utf-8")
    (home / LAYOUT_MARKER).write_text("2\n", encoding="utf-8")
    migrations.run(home, out=lambda _line: None)

    notices = _start("gemini")

    assert downloads == ["google"]
    _assert_google_on(home, notices)


def test_a_new_home_that_never_uses_gemini_downloads_nothing(home, downloads):
    from hermes_cli import default_plugins

    seed.ensure_home(home)

    assert default_plugins.install_defaults(home)["skipped"] == "install-defaults-off"
    _start("auto")

    assert downloads == []
    assert not (home / "plugins" / "google").exists()
    assert "google" not in (_config(home)["plugins"].get("enabled") or [])


def test_a_new_home_whose_user_picks_gemini_later_gets_google_on(home, downloads):
    """In one process, as in the app's gateway: it started before the user picked Gemini, and the
    next resolution of ``gemini`` (which runs before any agent exists) installs and turns on the plugin
    (touchpoint ``left-core-provider-recheck``)."""
    from hermes_cli.left_core_migration import claim_kept_notices, recover_for_provider

    seed.ensure_home(home)
    _start("auto")
    assert downloads == []

    _choose_gemini(home)
    recover_for_provider("gemini")
    notices = claim_kept_notices()

    assert downloads == ["google"]
    _assert_google_on(home, notices)
