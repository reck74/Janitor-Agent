"""janitor-holographic: guided install of the holographic memory plugin (preflight,
install-plugin, activate, verify, rollback).

Behaviour tests against temp homes with fake ``janitor``/``git``/``sudo`` binaries first on PATH.
Nothing is downloaded: the fake ``janitor plugins install`` places a stand-in memory provider
(no Python packages declared, so the engine's dependency step has nothing to sync) and the
install record the engine writes. ``activate`` / ``verify`` / ``rollback`` run the real engine
code (``hermes_cli.config``, ``hermes_cli.memory_setup``, ``plugins.memory``) on the temp home.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import hermes_yaml as yaml

from janitor import catalog as cat
from tests.janitor.legacy_home import REPO_ROOT

SKILL_DIR = REPO_ROOT / "janitor" / "skills" / "core" / "janitor-holographic"
SCRIPT = SKILL_DIR / "scripts" / "holographic_setup.py"

pytestmark = pytest.mark.platforms("linux")

# `janitor plugins install holographic --ref <sha> ...`: places the stand-in plugin and the
# install record the engine writes (plugins/.install-metadata.json).
FAKE_JANITOR = r'''
import json, os, shutil, sys
argv = sys.argv[1:]
with open(os.environ["FAKE_JANITOR_LOG"], "a") as fh:
    fh.write(json.dumps(argv) + "\n")
if argv[:3] != ["plugins", "install", "holographic"]:
    sys.exit(2)
if os.environ.get("FAKE_JANITOR_FAIL"):
    print("fatal: unable to access 'https://github.com/itpartypattaya/hermes-plugin-holographic/'", file=sys.stderr)
    sys.exit(1)
plugins = os.path.join(os.environ["HERMES_HOME"], "plugins")
shutil.copytree(os.environ["FAKE_PLUGIN"], os.path.join(plugins, "holographic"))
with open(os.path.join(plugins, ".install-metadata.json"), "w") as fh:
    json.dump({"holographic": {"revision": os.environ.get("FAKE_JANITOR_REVISION") or argv[argv.index("--ref") + 1],
                               "pinned": True}}, fh)
'''

FAKE_LOGGER = r'''
import json, os, sys
with open(os.environ["FAKE_LOG_DIR"] + "/" + os.path.basename(sys.argv[0]) + ".log", "a") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
sys.exit(0 if os.path.basename(sys.argv[0]) == "git" else 1)
'''

# Stand-in for hermes-plugin-holographic: what the engine's discovery needs to see a memory
# provider (a MemoryProvider subclass), with no pyproject (no packages to prepare).
FAKE_PLUGIN = {
    "__init__.py": (
        '"""Stand-in for hermes-plugin-holographic (tests only)."""\n'
        "from agent.memory_provider import MemoryProvider\n\n\n"
        "class HolographicMemoryProvider(MemoryProvider):\n"
        "    name = 'holographic'\n"
    ),
    "plugin.yaml": "name: holographic\nversion: 0.41.0\ndescription: stand-in\n",
}

USER_CONFIG = "model:\n  default: my-model\nplugins:\n  enabled:\n    - janitor\n"


class Env:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.home = tmp / ".janitor"
        self.home.mkdir()
        self.bin = tmp / "bin"
        self.bin.mkdir()
        self.log_dir = tmp / "logs"
        self.log_dir.mkdir()
        for name, body in (("janitor", FAKE_JANITOR), ("git", FAKE_LOGGER), ("sudo", FAKE_LOGGER)):
            path = self.bin / name
            path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
            path.chmod(0o755)
        self.plugin_src = tmp / "fake-holographic"
        self.plugin_src.mkdir()
        for name, body in FAKE_PLUGIN.items():
            (self.plugin_src / name).write_text(body, encoding="utf-8")
        self.extra_env: dict[str, str] = {}

    def env(self, *, path: str | None = None) -> dict:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("HERMES_HOME", "JANITOR_"))}
        env.update(HOME=str(self.tmp), HERMES_HOME=str(self.home), PATH=path if path is not None else str(self.bin),
                   FAKE_JANITOR_LOG=str(self.log_dir / "janitor.log"), FAKE_LOG_DIR=str(self.log_dir),
                   FAKE_PLUGIN=str(self.plugin_src), **self.extra_env)
        return env

    def calls(self, tool: str) -> list[list[str]]:
        path = self.log_dir / f"{tool}.log"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def run(self, *args: str, expect: int | None = 0, path: str | None = None):
        proc = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                              env=self.env(path=path), cwd=str(self.tmp), timeout=180, check=False)
        if expect is not None:
            assert proc.returncode == expect, proc.stdout + proc.stderr
        return json.loads(proc.stdout), proc

    def install_plugin(self) -> dict:
        doc, _ = self.run("install-plugin")
        assert doc["ok"] and doc["plugin"]["installed"], doc
        return doc

    def write_config(self, text: str = USER_CONFIG) -> None:
        (self.home / "config.yaml").write_text(text, encoding="utf-8")

    def config(self) -> dict:
        return yaml.safe_load((self.home / "config.yaml").read_text(encoding="utf-8")) or {}

    def provider(self):
        return (self.config().get("memory") or {}).get("provider", "<absent>")

    def snapshot(self) -> dict[str, bytes | None]:
        files = {}
        for name in ("config.yaml", ".env", "plugins/.install-metadata.json"):
            path = self.home / name
            files[name] = path.read_bytes() if path.exists() else None
        return files


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    e.write_config()
    yield e
    assert e.calls("sudo") == [], "the skill must never call sudo"


def _load_script():
    import importlib.util

    spec = importlib.util.spec_from_file_location("janitor_holographic_setup_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ── skill, catalog and pin contract ──────────────────────────────────────


def test_frontmatter_follows_the_authoring_standard_and_matches_the_catalog():
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    meta = yaml.safe_load(text.split("---", 2)[1])
    assert meta["name"] == "janitor-holographic"
    description = meta["description"]
    assert len(description) <= 60 and description.endswith(".")
    entry = next(e for e in cat.load_catalog().entries if e.id == "janitor-holographic")
    assert cat.check_entry(entry) is None
    assert set(meta["platforms"]) == set(entry.platforms)
    assert tuple(entry.templates) == (), "optional: never active for an agent just because it exists"
    for section in ("## When to Use", "## Prerequisites", "## How to Run", "## Quick Reference",
                    "## Procedure", "## Pitfalls", "## Verification"):
        assert section in text
    assert "${HERMES_SKILL_DIR}/scripts/holographic_setup.py" in text


def test_the_plugin_pin_is_the_reviewed_catalog_entry():
    """Janitor installs holographic through Hermes' catalog (owner decision, 2026-12-14): the commit
    it pins must be the one the catalog entry reviewed, from the same repository, or the install is
    a custom source outside the catalog's review. An upstream sync that moves the catalog pin fails
    here until the Janitor pin is reviewed and moved with it."""
    script = _load_script()
    entry = yaml.safe_load((REPO_ROOT / "plugin-catalog" / "holographic.yaml").read_text(encoding="utf-8"))
    assert re.fullmatch(r"[0-9a-f]{40}", script.PLUGIN_SHA)
    assert (entry["repo"], entry.get("subdir"), entry["sha"], str(entry["version"])) == (
        script.PLUGIN_REPO, None, script.PLUGIN_SHA, script.PLUGIN_VERSION)
    assert entry["category"] == "memory"


def test_without_hermes_home_it_refuses_with_exit_2(env):
    proc = subprocess.run([sys.executable, str(SCRIPT), "preflight"], capture_output=True, text=True,
                          env={k: v for k, v in env.env().items() if k != "HERMES_HOME"}, timeout=60, check=False)
    assert proc.returncode == 2
    assert json.loads(proc.stdout)["reason"] == "hermes_home_unset"


# ── preflight + install-plugin ───────────────────────────────────────────


def test_preflight_on_a_fresh_home_recommends_install_and_says_what_is_downloaded(env):
    before = env.snapshot()
    doc, _ = env.run("preflight")
    assert doc["recommendation"] == "install" and doc["blockers"] == []
    assert doc["plugin"]["installed"] is False and doc["plugin"]["at_pin"] is False
    assert doc["memory"]["built_in"] is True
    script = _load_script()
    assert (doc["download"]["repo"], doc["download"]["commit"]) == (script.PLUGIN_REPO, script.PLUGIN_SHA)
    assert set(doc["download"]["dependencies_present"]) == set(doc["download"]["dependencies"])
    assert doc["data"]["db_path"] == str(env.home / "memory_store.db") and doc["data"]["exists"] is False
    assert env.snapshot() == before and env.calls("janitor") == []


def test_preflight_without_git_is_blocked(env):
    no_git = env.tmp / "bin-nogit"
    no_git.mkdir()
    (no_git / "janitor").symlink_to(env.bin / "janitor")
    doc, _ = env.run("preflight", path=str(no_git))
    assert "git_missing" in doc["blockers"] and doc["recommendation"] == "blocked"


def test_install_plugin_downloads_the_pin_once_disabled_and_changes_no_setting(env):
    before = env.snapshot()
    first = env.install_plugin()
    second, _ = env.run("install-plugin")
    pin = _load_script().PLUGIN_SHA
    assert first["plugin_action"] == "installed" and second["plugin_action"] == "present"
    assert first["dependencies"] == "on_activate" and first["memory_provider_changed"] is False
    assert env.calls("janitor") == [["plugins", "install", "holographic", "--ref", pin, "--no-deps"]]
    assert (env.home / "config.yaml").read_bytes() == before["config.yaml"]
    pre, _ = env.run("preflight")
    assert pre["plugin"]["at_pin"] is True and pre["plugin"]["revision"] == pin
    assert pre["recommendation"] == "activate"
    assert pre["engine"]["resolves_here"] is True and pre["engine"]["dependencies"] == "ok"


def test_a_plugin_installed_at_another_commit_is_reported_kept_and_never_activated(env):
    """Plugins pinned to one commit (owner): code already there at another commit is reported and
    not activated unless the user accepts that exact commit."""
    env.install_plugin()
    meta = env.home / "plugins" / ".install-metadata.json"
    meta.write_text(json.dumps({"holographic": {"revision": "f" * 40}}), encoding="utf-8")
    doc, proc = env.run("preflight")
    assert doc["plugin"]["installed"] is True and doc["plugin"]["at_pin"] is False
    assert doc["recommendation"] == "not-at-pin" and "commit fijado" in proc.stderr
    again, _ = env.run("install-plugin", expect=1)
    assert again["reason"] == "plugin_not_at_pin" and again["plugin_action"] == "present"
    assert len(env.calls("janitor")) == 1, "never replaced"
    before = env.snapshot()
    for extra in ((), ("--accept-plugin-revision", "e" * 40)):
        refused, _ = env.run("activate", *extra, expect=1)
        assert refused["reason"] == "plugin_not_at_pin" and env.snapshot() == before
    accepted, _ = env.run("activate", "--accept-plugin-revision", "F" * 40)
    assert accepted["ok"] and env.provider() == "holographic"


@pytest.mark.parametrize("selected", [False, True])
def test_a_download_that_is_not_at_the_pin_fails_and_activates_nothing(env, selected):
    if selected:  # the repair: memory.provider already names it
        env.write_config(USER_CONFIG + "memory:\n  provider: holographic\n")
    env.extra_env["FAKE_JANITOR_REVISION"] = "d" * 40
    before = env.snapshot()
    doc, proc = env.run("install-plugin", expect=1)
    assert doc["reason"] == "plugin_not_at_pin" and doc["plugin_action"] == "installed"
    assert doc["plugin"]["revision"] == "d" * 40 and doc["memory_provider_selected"] is selected
    assert ("rollback" in proc.stderr) is selected
    assert env.snapshot()["config.yaml"] == before["config.yaml"]
    if not selected:
        refused, _ = env.run("activate", expect=1)
        assert refused["reason"] == "plugin_not_at_pin" and env.provider() == "<absent>"


def test_repair_of_a_selected_but_missing_provider_prepares_packages_without_touching_config(env):
    """The engine refuses ``--no-deps`` for the provider memory.provider already names (it joins PM's
    selection), so the repair asks for the packages in the same install and leaves the config alone."""
    env.write_config(USER_CONFIG + "memory:\n  provider: holographic\n")
    before = env.snapshot()
    pre, _ = env.run("preflight")
    assert pre["recommendation"] == "repair"
    doc = env.install_plugin()
    pin = _load_script().PLUGIN_SHA
    assert env.calls("janitor") == [["plugins", "install", "holographic", "--ref", pin, "--yes-deps", "--no-enable"]]
    assert doc["dependencies"] == "prepared"
    assert (env.home / "config.yaml").read_bytes() == before["config.yaml"]


def test_install_failure_is_reported_with_its_log(env):
    env.extra_env["FAKE_JANITOR_FAIL"] = "1"
    doc, _ = env.run("install-plugin", expect=1)
    assert doc["reason"] == "plugin_install_failed" and doc["plugin"]["installed"] is False
    assert any("unable to access" in line for line in doc["log"])


# ── activate / verify / rollback ─────────────────────────────────────────


def test_activation_without_the_plugin_is_refused_and_touches_nothing(env):
    before = env.snapshot()
    doc, _ = env.run("activate", expect=1)
    assert doc["reason"] == "plugin_not_installed"
    assert env.snapshot() == before
    assert not (env.home / "janitor" / "holographic" / "state.json").exists()


def test_activation_sets_the_provider_records_the_previous_one_and_verifies(env):
    env.write_config(USER_CONFIG + "memory:\n  provider: honcho\n  memory_enabled: true\n")
    env.install_plugin()
    doc, _ = env.run("activate")
    assert doc["ok"] and doc["already_active"] is False and doc["takes_effect"] == "next_session"
    assert doc["previous_provider"] == "honcho"
    assert doc["post_check"]["ok"] is True, doc["post_check"]
    config = env.config()
    assert config["memory"] == {"provider": "holographic", "memory_enabled": True}
    assert config["model"] == {"default": "my-model"} and config["plugins"]["enabled"] == ["janitor"]
    state = json.loads((env.home / "janitor" / "holographic" / "state.json").read_text(encoding="utf-8"))
    assert state["previous_provider"] == "honcho" and state["plugin_revision"] == _load_script().PLUGIN_SHA

    verify, _ = env.run("verify")
    assert verify["ok"] is True and verify["memory_provider"] == "holographic"
    assert verify["engine"]["resolves_here"] is True
    again, _ = env.run("activate")
    assert again["already_active"] is True and again["changed"] == []


def test_a_failed_dependency_step_leaves_the_config_as_it_was(env):
    env.install_plugin()
    # A manifest the engine cannot read stops its dependency preparation before anything is synced.
    (env.home / "plugins" / "holographic" / "plugin.yaml").write_text("name: [holographic\n", encoding="utf-8")
    before = env.snapshot()
    doc, _ = env.run("activate", expect=1)
    assert doc["reason"] == "plugin_dependencies_failed" and doc["error"]
    assert env.snapshot() == before
    assert env.provider() == "<absent>"
    assert not (env.home / "janitor" / "holographic" / "state.json").exists()


def test_a_plugin_the_user_turned_off_is_not_activated(env):
    env.write_config(USER_CONFIG + "  disabled:\n    - holographic\n")
    env.install_plugin()
    before = env.snapshot()
    doc, _ = env.run("activate", expect=1)
    assert doc["reason"] == "plugin_turned_off" and "plugins.disabled" in doc["notice"]
    assert env.snapshot() == before


def test_verify_reports_a_selected_provider_without_its_plugin(env):
    env.write_config(USER_CONFIG + "memory:\n  provider: holographic\n")
    doc, _ = env.run("verify", expect=1)
    assert doc["ok"] is False and doc["reason"] == "plugin_not_installed"


def test_rollback_returns_to_the_built_in_memory_and_keeps_every_fact(env):
    env.write_config(USER_CONFIG + "memory:\n  provider: honcho\n")
    env.install_plugin()
    env.run("activate")
    store = env.home / "memory_store.db"
    store.write_bytes(b"SQLite format 3\x00 facts")
    (env.home / "holographic-chats").mkdir()

    doc, _ = env.run("rollback")
    assert doc["ok"] and doc["was_active"] is True and doc["data_removed"] is False
    assert env.provider() == "<absent>", "built-in memory: no memory.provider"
    assert doc["provider_before_holographic"] == "honcho", "named, never switched back here"
    assert store.read_bytes() == b"SQLite format 3\x00 facts"
    assert str(store) in doc["kept_on_disk"] and str(env.home / "holographic-chats") in doc["kept_on_disk"]
    assert (env.home / "plugins" / "holographic" / "__init__.py").is_file(), "rollback keeps the plugin"
    assert env.config()["model"] == {"default": "my-model"}

    after, _ = env.run("verify", expect=1)
    assert after["reason"] == "not_active"
    again, _ = env.run("rollback")
    assert again["ok"] and again["changed"] == [] and again["was_active"] is False


def test_rollback_when_holographic_is_not_active_changes_nothing(env):
    env.write_config(USER_CONFIG + "memory:\n  provider: honcho\n")
    before = env.snapshot()
    doc, _ = env.run("rollback")
    assert doc["ok"] and doc["changed"] == [] and doc["memory_provider"] == "honcho"
    assert env.snapshot() == before
