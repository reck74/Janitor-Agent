"""``janitor.seed``: a fresh home gets Janitor's identity; a user's home keeps theirs.

Runs the real seed against temp homes and reads the result back through
Hermes' own config loader and skills resolver, the way the backend will.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import hermes_yaml as yaml

from janitor import catalog, migrations, seed
from janitor.home import ASSETS_ROOT, LAYOUT_VERSION, REPO_ROOT, SKILLS_ROOT, read_layout_version
from tests.janitor.legacy_home import launcher_env
from tests.janitor.skill_index import ESSENTIAL, skill_index


def _tree(home: Path) -> dict:
    return {
        p.relative_to(home).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(home.rglob("*"))
        if p.is_file()
    }


@pytest.fixture
def home(tmp_path):
    return tmp_path / ".janitor"


def _load(home: Path, monkeypatch) -> dict:
    from agent import skill_utils
    from hermes_cli.config import load_config

    monkeypatch.setenv("HERMES_HOME", str(home))
    skill_utils._external_dirs_cache_clear()
    return load_config()


def test_fresh_home_is_a_working_janitor_home(home, monkeypatch):
    from hermes_cli.config import DEFAULT_CONFIG

    changes = seed.ensure_home(home)
    assert changes

    raw = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert raw["_config_version"] == DEFAULT_CONFIG["_config_version"]

    monkeypatch.delenv("JANITOR_SKILLS_ROOT", raising=False)
    config = _load(home, monkeypatch)
    assert "janitor" in config["plugins"]["enabled"]
    assert config["display"]["language"] == "es"
    assert config["display"]["skin"] == "sentry-janitor"
    assert config["memory"].get("provider", "") != "honcho"

    assert (home / "skins" / "sentry-janitor.yaml").read_bytes() == (ASSETS_ROOT / "sentry-janitor.yaml").read_bytes()
    assert (home / "SOUL.md").read_bytes() == (ASSETS_ROOT / "SOUL.md").read_bytes()
    assert (home / seed.NO_BUNDLED_SKILLS_MARKER).is_file()
    assert not (home / "honcho.json").exists()
    assert not (home / ".env").exists()


def test_marker_name_matches_the_skills_sync_contract():
    from tools.skills_sync import NO_BUNDLED_SKILLS_MARKER

    assert seed.NO_BUNDLED_SKILLS_MARKER == NO_BUNDLED_SKILLS_MARKER


def test_seeded_home_is_stamped_with_the_current_layout(home):
    seed.ensure_home(home)
    assert read_layout_version(home) == LAYOUT_VERSION
    assert not migrations.pending(home)


def test_second_run_is_a_noop(home):
    seed.ensure_home(home)
    before = _tree(home)
    assert seed.ensure_home(home) == []
    assert _tree(home) == before


@pytest.mark.parametrize("variant", ["exact", "install_sh_heredoc"])
def test_upstream_default_soul_is_replaced(home, variant):
    from hermes_cli.default_soul import DEFAULT_SOUL_MD

    home.mkdir()
    text = DEFAULT_SOUL_MD if variant == "exact" else DEFAULT_SOUL_MD + "\n"
    (home / "SOUL.md").write_text(text, encoding="utf-8")
    # What install.sh's config stage leaves before janitor.seed runs.
    (home / "config.yaml").write_bytes((REPO_ROOT / "cli-config.yaml.example").read_bytes())

    seed.ensure_home(home)

    assert (home / "SOUL.md").read_bytes() == (ASSETS_ROOT / "SOUL.md").read_bytes()
    config = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert "janitor" in config["plugins"]["enabled"]


# ── F2-01: the main agent's skills come from the catalog ─────────────────


def test_fresh_home_index_is_exactly_the_main_template(home, monkeypatch):
    """Not the whole janitor/skills root: only ``main`` + the essential skill."""
    monkeypatch.delenv("JANITOR_SKILLS_ROOT", raising=False)
    seed.ensure_home(home)
    main = catalog.skills_for_template("main")

    index = skill_index(home, monkeypatch)

    assert index == set(main) | {ESSENTIAL}
    shipped = {catalog.read_skill_name(d) for d in SKILLS_ROOT.glob("*/*") if (d / "SKILL.md").is_file()}
    assert shipped - set(main), "the tree ships Janitor skills outside main"
    assert not (shipped - set(main)) & index  # none of them leaks in
    raw = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert raw["janitor"]["skills"] == main
    assert raw["janitor"]["catalog_seen"] == main
    assert all(Path(d).is_absolute() for d in raw["skills"]["external_dirs"])


def test_catalog_apply_on_a_seeded_home_is_a_noop(home):
    seed.ensure_home(home)
    before = (home / "config.yaml").read_bytes()
    result = catalog.apply(home)
    assert result.managed and not result.changed
    assert (home / "config.yaml").read_bytes() == before


def test_upstream_default_soul_is_replaced_in_an_existing_home(home):
    """Upstream's auto-seeded SOUL carries no user intent, even next to a user config."""
    from hermes_cli.default_soul import DEFAULT_SOUL_MD

    home.mkdir()
    (home / "config.yaml").write_text("model:\n  default: my-model\n", encoding="utf-8")
    (home / "SOUL.md").write_text(DEFAULT_SOUL_MD, encoding="utf-8")
    config_before = (home / "config.yaml").read_bytes()

    seed.ensure_home(home)

    assert (home / "SOUL.md").read_bytes() == (ASSETS_ROOT / "SOUL.md").read_bytes()
    assert (home / "config.yaml").read_bytes() == config_before


def test_user_files_are_never_touched(home):
    home.mkdir()
    (home / "skins").mkdir()
    files = {
        "config.yaml": b"model:\n  default: my-model\nmemory:\n  provider: holographic\n",
        "SOUL.md": b"Eres mi asistente, y punto.\n",
        ".env": b"MINIMAX_API_KEY=sk-user\n",
        "skins/sentry-janitor.yaml": b"name: sentry-janitor\n# my tweak\n",
    }
    for rel, data in files.items():
        (home / rel).write_bytes(data)

    assert seed.ensure_home(home) == []

    for rel, data in files.items():
        assert (home / rel).read_bytes() == data, rel
    assert not (home / seed.NO_BUNDLED_SKILLS_MARKER).exists()
    assert read_layout_version(home) == 0


def test_env_is_never_modified_on_a_fresh_home(home):
    home.mkdir()
    (home / ".env").write_bytes(b"MINIMAX_API_KEY=sk-test\n# keep me\n")
    seed.ensure_home(home)
    assert (home / ".env").read_bytes() == b"MINIMAX_API_KEY=sk-test\n# keep me\n"


# ── F8-09: one «Proyectos» (plan proyectos.md, decision 7.3) ───────────────


def _repo_scan_policy(config: dict) -> dict:
    """The repo-discovery policy the engine derives from a loaded config."""
    from tui_gateway.methods_projects import _repo_discovery_policy

    return _repo_discovery_policy(config.get("desktop") or {})


def test_fresh_home_does_not_scan_the_disk_for_repos(home, monkeypatch):
    from hermes_cli.config import DEFAULT_CONFIG

    seed.ensure_home(home)
    config = _load(home, monkeypatch)

    assert _repo_scan_policy(config)["enabled"] is False
    # Only the switch changes: the rest of upstream's desktop settings still merge in.
    assert set(DEFAULT_CONFIG["desktop"]) <= set(config["desktop"])


def test_existing_home_keeps_its_repo_scan_setting(home, monkeypatch):
    """The seed never rewrites a user's config, so an existing home keeps upstream's behaviour."""
    from hermes_cli.config import DEFAULT_CONFIG

    home.mkdir()
    user_config = b"model:\n  default: my-model\n"
    (home / "config.yaml").write_bytes(user_config)

    seed.ensure_home(home)

    assert (home / "config.yaml").read_bytes() == user_config
    expected = _repo_scan_policy({"desktop": DEFAULT_CONFIG["desktop"]})["enabled"]
    assert _repo_scan_policy(_load(home, monkeypatch))["enabled"] == expected


# ── F10-16: owner decisions D2, D6 and D8 on a fresh home ─────────────────


def test_fresh_home_has_nothing_of_a_nous_account(home, monkeypatch):
    """D6: no free tier on first use and no hosted connectors, read through the engine's own gates."""
    from hermes_cli.anon_auth import guest_allowed
    from tools.connectors.gateway.config import load_config as connector_config

    seed.ensure_home(home)
    _load(home, monkeypatch)

    assert guest_allowed() is False
    assert connector_config().enabled is False


def test_fresh_home_desktop_chat_cannot_install_from_upstreams_catalogs(home, monkeypatch, tmp_path):
    """Directive #19 (F10-52): a desktop session folds the ``catalog`` toolset in by itself
    (``manage_catalog``: search and install from upstream's Skills Hub and plugin catalog); the
    seed's ``agent.disabled_toolsets`` takes it out of that fold-in too, and nothing else."""
    from tui_gateway import agent_factory

    bare = tmp_path / "bare"
    bare.mkdir()
    _load(bare, monkeypatch)
    assert "catalog" in agent_factory._with_session_toolsets(["hermes-cli"], "desktop")  # upstream folds it in

    seed.ensure_home(home)
    _load(home, monkeypatch)

    toolsets = agent_factory._with_session_toolsets(["hermes-cli"], "desktop")
    assert "catalog" not in toolsets
    assert {"hermes-cli", "project", "desktop_ui"} <= set(toolsets)
    assert agent_factory._load_disabled_toolsets() == ["catalog"]


def _intree_default_plugins() -> list:
    from hermes_cli.plugin_catalog import DEFAULT_TIERS, load_catalog

    return [e for e in load_catalog() if e.default and e.tier in DEFAULT_TIERS]


def test_fresh_home_gets_no_refused_default_plugin_but_keeps_lazy_downloads(home, monkeypatch):
    """The base downloads no plugin (owner, 2026-12-14): no upstream default is installed into a fresh
    home, neither the four known today nor one the live catalog marks default later
    (``plugins.install_defaults: false``, touchpoint ``default-plugins-off``), and nothing checks the live
    catalog for updates, while on-demand downloads (the browser the first time the agent browses, plan
    decision 2.10; a platform plugin picked in setup) stay allowed."""
    import dataclasses

    from hermes_cli import default_plugins
    from pm import lazy_installs_allowed

    seed.ensure_home(home)
    config = _load(home, monkeypatch)
    monkeypatch.delenv("HERMES_DISABLE_LAZY_INSTALLS", raising=False)
    refused = set(config["plugins"].get("disabled") or [])
    defaults = _intree_default_plugins()
    # Every known default is refused but `google` (the Gemini provider; owner, 2026-12-18): it is not
    # downloaded either (the pass below), and the left-core migration installs it, on, for a Gemini user.
    assert refused and {e.name for e in defaults} - {"google"} <= refused
    assert "google" not in refused
    assert config["plugins"]["install_defaults"] is False
    assert config["plugins"]["auto_update_check_hours"] == 0
    nueva = dataclasses.replace(defaults[0], name="un-plugin-por-defecto-nuevo")
    assert nueva.name not in refused

    def _no_install(*_a, **_k):
        raise AssertionError("a default plugin was installed into a fresh Janitor home")

    monkeypatch.setattr(default_plugins, "_invoke_install", _no_install)
    monkeypatch.setattr(default_plugins, "_popen_detached", _no_install)  # no installer child either
    result = default_plugins.install_defaults(home, entries=[*defaults, nueva])

    assert result == {"installed": [], "owed": [], "skipped": "install-defaults-off"}
    assert default_plugins.spawn_install(home) is False
    assert default_plugins.fetch_policy(home) == "denied"  # the default pass only
    assert default_plugins.fetch_allowed(home) is True  # on-demand catalog installs
    assert lazy_installs_allowed() is True

    # Without the key, upstream's behaviour is unchanged: a default not listed as disabled installs.
    text = (home / "config.yaml").read_text(encoding="utf-8").replace("install_defaults: false", "")
    (home / "config.yaml").write_text(text, encoding="utf-8")
    assert default_plugins.fetch_policy(home) == "allowed"
    intentos: list[str] = []

    def _intento(_install, name, **_k):
        intentos.append(name)
        raise RuntimeError("sin red en la prueba")

    monkeypatch.setattr(default_plugins, "_invoke_install", _intento)
    default_plugins.install_defaults(home, entries=[nueva])
    assert intentos == [nueva.name]


@pytest.mark.platforms("linux", "macos")
def test_fresh_home_puts_no_hermes_command_on_the_path(home, tmp_path, monkeypatch):
    """D2: upstream's PATH exposure stands down before touching any directory."""
    from hermes_cli._launchers import expose_cli

    seed.ensure_home(home)
    _load(home, monkeypatch)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    assert expose_cli(tmp_path / "install", create=True) == {"ok": True, "skipped": "config-disabled"}
    assert not (tmp_path / ".local").exists()


def test_seeding_never_creates_a_hermes_home(tmp_path, monkeypatch):
    """A Janitor home lives in ~/.janitor only: seeding never creates ~/.hermes."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / ".janitor"))

    seed.ensure_home(tmp_path / ".janitor")

    assert not (tmp_path / ".hermes").exists()


# ── janitor command on PATH ────────────────────────────────────────────────
# The helper the installer (products stage) and `janitor update` share. A stand-in checkout
# whose janitor.cli prints what it was started with shows what the published command runs.


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "checkout"
    (root / "janitor").mkdir(parents=True)
    (root / "janitor" / "__init__.py").write_text("", encoding="utf-8")
    (root / "janitor" / "cli.py").write_text(
        "import json, os, sys\n"
        "print(json.dumps({'argv': sys.argv[1:], 'home': os.environ.get('HERMES_HOME'),"
        " 'pythonpath': os.environ.get('PYTHONPATH')}))\n",
        encoding="utf-8",
    )
    return root.resolve()


def _run_command(command: Path, tmp_path: Path, *args: str, **env: str) -> dict:
    base = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONPATH": "/elsewhere", **env}
    result = subprocess.run([str(command), *args], capture_output=True, text=True, env=base, timeout=60, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.mark.platforms("linux")
def test_command_is_published_and_idempotent(tmp_path, checkout):
    link_dir = tmp_path / "bin"
    assert seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable)) == "created"
    assert seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable)) == "unchanged"

    seen = _run_command(link_dir / "janitor", tmp_path, "sessions", "--json")
    assert seen == {"argv": ["sessions", "--json"], "home": str(tmp_path / ".janitor"), "pythonpath": None}
    assert (checkout / ".hermes" / "bin" / "janitor").is_file()


@pytest.mark.platforms("linux")
def test_command_keeps_a_janitor_profile_and_drops_a_hermes_home(tmp_path, checkout):
    link_dir = tmp_path / "bin"
    seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable))
    profile = str(tmp_path / ".janitor" / "profiles" / "investigador")

    assert _run_command(link_dir / "janitor", tmp_path, HERMES_HOME=profile)["home"] == profile
    hermes = _run_command(link_dir / "janitor", tmp_path, HERMES_HOME=str(tmp_path / ".hermes"))
    assert hermes["home"] == str(tmp_path / ".janitor")


@pytest.mark.platforms("linux")
def test_command_follows_a_python_repin_and_survives_a_missing_python(tmp_path, checkout):
    """The PATH entry never changes; the checkout's launcher is rewritten for the new Python, and
    one left behind by a repin goes through upstream's launcher, which every update republishes."""
    link_dir = tmp_path / "bin"
    seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable))
    forwarder = (link_dir / "janitor").read_bytes()
    gone = tmp_path / "old-store" / "bin" / "python3"

    assert seed.ensure_command_link(link_dir, checkout, python=gone) == "unchanged"
    assert (link_dir / "janitor").read_bytes() == forwarder
    assert str(gone) in (checkout / ".hermes" / "bin" / "janitor").read_text(encoding="utf-8")

    log = tmp_path / "hermes.log"
    hermes = checkout / ".hermes" / "bin" / "hermes"
    hermes.write_text(f'#!/bin/sh\necho "$HERMES_HOME $*" > "{log}"\necho "{{}}"\n', encoding="utf-8")
    hermes.chmod(0o755)
    _run_command(link_dir / "janitor", tmp_path, "chat")
    assert log.read_text(encoding="utf-8").split() == [str(tmp_path / ".janitor"), "--run-module", "janitor.cli", "chat"]


@pytest.mark.platforms("linux")
def test_command_replaces_what_this_install_left_and_nothing_else(tmp_path, checkout):
    """A dangling link, or one into this checkout (the pre-PM ``venv/bin/janitor``), is replaced."""
    old_venv = checkout / "venv" / "bin" / "janitor"
    old_venv.parent.mkdir(parents=True)
    old_venv.write_text("#!/bin/sh\n", encoding="utf-8")
    for name, target in (("into-checkout", old_venv), ("dangling", tmp_path / "gone" / "janitor")):
        link_dir = tmp_path / name
        link_dir.mkdir()
        (link_dir / "janitor").symlink_to(target)
        assert seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable)) == "updated", name
        assert not (link_dir / "janitor").is_symlink()
        assert _run_command(link_dir / "janitor", tmp_path, "x")["argv"] == ["x"]


@pytest.mark.platforms("linux")
def test_command_leaves_a_foreign_janitor_alone(tmp_path, checkout):
    link_dir = tmp_path / "bin"
    link_dir.mkdir()
    other = tmp_path / "elsewhere" / "janitor"
    other.parent.mkdir()
    other.write_text("#!/bin/sh\n", encoding="utf-8")
    (link_dir / "janitor").symlink_to(other)
    (tmp_path / "bin2").mkdir()
    (tmp_path / "bin2" / "janitor").write_bytes(b"#!/bin/sh\necho mine\n")

    assert seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable)).startswith("kept")
    assert os.readlink(link_dir / "janitor") == str(other)
    assert seed.ensure_command_link(tmp_path / "bin2", checkout, python=Path(sys.executable)).startswith("kept")
    assert (tmp_path / "bin2" / "janitor").read_bytes() == b"#!/bin/sh\necho mine\n"


@pytest.mark.platforms("linux")
def test_command_waits_for_the_managed_python(tmp_path, checkout):
    """A checkout PM has not provisioned yet publishes nothing."""
    link_dir = tmp_path / "bin"
    assert seed.ensure_command_link(link_dir, checkout).startswith("kept")
    assert not link_dir.exists() and not (checkout / ".hermes").exists()


# ── janitor.exe (Windows) ──────────────────────────────────────────────────
# distlib only builds exe launchers on Windows. Elsewhere the publication runs with a stand-in
# maker that writes the same layout (loader bytes + shebang + a ZIP holding __main__.py), and
# the published file runs the way t64.exe runs it: ``python -I janitor.exe <args>``.

_PROBE_CLI = (
    "import json, os, sys\n"
    "print(json.dumps({'argv': sys.argv[1:], 'pythonpath': os.environ.get('PYTHONPATH'),"
    " 'exe_on_path': [p for p in sys.path if p.lower().endswith('.exe')],"
    " 'bootstrap': 'hermes_bootstrap' in sys.modules}))\n"
)


class _StandInMaker:
    """distlib's ``ScriptMaker`` surface ``_ensure_windows_command`` uses, minus the real loader."""

    stamp = 0

    def __init__(self, source_dir, target_dir, add_launchers=True):
        self.target_dir = Path(target_dir)

    def _get_script_text(self, entry):
        raise NotImplementedError

    def make(self, specification, options=None):
        import io
        import zipfile

        _StandInMaker.stamp += 1  # distlib's ZIP records the current time: never byte-equal
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            info = zipfile.ZipInfo("__main__.py", date_time=(2020, 1, 1, 0, 0, _StandInMaker.stamp % 60))
            archive.writestr(info, self._get_script_text(None))
        shebang = f'#!{self.executable} {" ".join(options["interpreter_args"])}\r\n'.encode()
        name = specification.split("=")[0].strip()
        out = self.target_dir / f"{name}.exe"
        out.write_bytes(b"MZ stand-in loader\0" + shebang + buffer.getvalue())
        return [str(out)]


@pytest.fixture
def stand_in_maker(monkeypatch):
    from hermes_cli import _launchers

    tools = (_StandInMaker, _launchers._install_staged_exe, _launchers._collect_retired)
    monkeypatch.setattr(seed, "_upstream_exe_tools", lambda python: tools)


def _run_exe(exe: Path, tmp_path: Path, *args: str) -> dict:
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONPATH": "/elsewhere"}
    result = subprocess.run([sys.executable, "-I", str(exe), *args], capture_output=True, text=True,
                            env=env, cwd=tmp_path, timeout=60, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_windows_command_is_one_exe_running_janitor_cli_first(tmp_path, checkout, stand_in_maker):
    (checkout / "janitor" / "cli.py").write_text(_PROBE_CLI, encoding="utf-8")
    link_dir = tmp_path / "bin"
    python = Path(sys.executable)

    assert seed.ensure_command_link(link_dir, checkout, python=python, platform="win32") == "created"
    assert seed.ensure_command_link(link_dir, checkout, python=python, platform="win32") == "unchanged"

    assert sorted(p.name for p in link_dir.iterdir()) == ["janitor.exe"]
    assert not (checkout / ".hermes").exists()
    assert f'#!{python} -I'.encode() in (link_dir / "janitor.exe").read_bytes()
    seen = _run_exe(link_dir / "janitor.exe", tmp_path, "sessions", "--json")
    assert seen == {"argv": ["sessions", "--json"], "pythonpath": None, "exe_on_path": [], "bootstrap": False}


def test_windows_command_follows_a_python_repin_and_sweeps_what_it_retired(tmp_path, checkout, stand_in_maker):
    link_dir = tmp_path / "bin"
    seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable), platform="win32")
    retired = link_dir / "janitor.exe.4242.deleteme"  # a running exe an earlier update renamed aside
    retired.write_bytes(b"old")
    repinned = tmp_path / "Ana Pérez" / "python-3.15" / "python.exe"  # a profile folder with a space

    assert seed.ensure_command_link(link_dir, checkout, python=repinned, platform="win32") == "updated"
    assert f'#!"{repinned}" -I'.encode() in (link_dir / "janitor.exe").read_bytes()
    assert not retired.exists()


def test_windows_command_leaves_a_foreign_janitor_exe_alone(tmp_path, checkout, stand_in_maker):
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("__main__.py", "print('mine')\n")
    for name, body in (("plain", b"MZ not ours"), ("zipapp", b"MZ" + buffer.getvalue())):
        link_dir = tmp_path / name
        link_dir.mkdir()
        (link_dir / "janitor.exe").write_bytes(body)
        result = seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable), platform="win32")
        assert result.startswith("kept"), name
        assert (link_dir / "janitor.exe").read_bytes() == body


def test_windows_command_without_distlib_writes_nothing(tmp_path, checkout, monkeypatch):
    monkeypatch.setattr(seed, "_upstream_exe_tools", lambda python: (None, None, None))
    link_dir = tmp_path / "bin"
    assert seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable), platform="win32").startswith("kept")
    assert not link_dir.exists() and not (checkout / ".hermes").exists()


@pytest.mark.platforms("windows")
def test_windows_command_is_a_real_exe_replaced_while_it_runs(tmp_path, checkout):
    """Real distlib: the published ``janitor.exe`` runs ``janitor.cli`` and, while it runs (what
    ``janitor update`` does from it), a repin republishes it by renaming the running one aside."""
    link_dir = tmp_path / "bin"
    exe = link_dir / "janitor.exe"
    repinned = tmp_path / "store" / "python.exe"
    (checkout / "janitor" / "cli.py").write_text(
        "import json, subprocess, sys\n"
        "code = ('import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); '\n"
        "        'from janitor import seed; '\n"
        "        'print(seed.ensure_command_link(Path(sys.argv[2]), Path(sys.argv[3]), python=Path(sys.argv[4])))')\n"
        f"done = subprocess.run([sys.executable, '-I', '-c', code, {str(REPO_ROOT)!r}, {str(link_dir)!r},"
        f" {str(checkout)!r}, {str(repinned)!r}], capture_output=True, text=True)\n"
        "print(json.dumps({'argv': sys.argv[1:], 'republished': done.stdout.strip(), 'err': done.stderr[-400:]}))\n",
        encoding="utf-8",
    )
    assert seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable)) == "created"
    assert seed.ensure_command_link(link_dir, checkout, python=Path(sys.executable)) == "unchanged"

    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    result = subprocess.run([str(exe), "chat"], capture_output=True, text=True, env=env, timeout=120, check=False)
    assert result.returncode == 0, result.stderr
    seen = json.loads(result.stdout.strip().splitlines()[-1])
    assert seen["argv"] == ["chat"] and seen["republished"] == "updated", seen
    assert str(repinned).encode() in exe.read_bytes()


# ── the launcher, end to end ───────────────────────────────────────────────


def test_launcher_version_seeds_a_fresh_home(tmp_path):
    """No Honcho credentials anywhere: a fresh seeded home must not trip the
    launcher's Honcho fail-safe (it runs before ``--version`` is handled)."""
    env = launcher_env(tmp_path)
    for key in ("HONCHO_API_KEY", "HONCHO_BASE_URL"):
        env.pop(key, None)
    result = subprocess.run(
        [sys.executable, "-m", "janitor.cli", "--version"],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(tmp_path),
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "THE JANITOR v" in result.stdout
    home = tmp_path / ".janitor"
    assert (home / "SOUL.md").read_bytes() == (ASSETS_ROOT / "SOUL.md").read_bytes()
    assert "janitor" in yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))["plugins"]["enabled"]
    assert read_layout_version(home) == LAYOUT_VERSION
    assert not (home / ".backup").exists()


# ── review F10-52: an existing home is not stamped past its profiles; a foreign command fails ──


def test_an_existing_home_without_root_config_still_migrates_its_profiles(home):
    """#9: seeding a home whose root config.yaml is missing must not stamp the current layout
    over profiles the v3 step never saw."""
    profile = home / "profiles" / "investigador"
    profile.mkdir(parents=True)
    (profile / "config.yaml").write_text("model:\n  default: y\n", encoding="utf-8")

    seed.ensure_home(home)
    migrations.auto_migrate(home)

    config = yaml.safe_load((profile / "config.yaml").read_text(encoding="utf-8"))
    assert config["nous"]["guest"] is False
    assert read_layout_version(home) == LAYOUT_VERSION


def test_link_command_fails_when_it_keeps_someone_elses_janitor(tmp_path, monkeypatch, capsys):
    """#10: the installer must not go on as if a `janitor` it did not publish were this install's."""
    monkeypatch.setattr(seed, "ensure_command_link", lambda link_dir: f"kept: {link_dir}/janitor no lo publicó Janitor")

    assert seed.main(["--link-command", str(tmp_path / "bin")]) == 1

    err = capsys.readouterr().err
    assert "No se publicó el comando janitor" in err and "no se tocó" in err


@pytest.mark.platforms("posix")
def test_check_command_tells_this_installs_janitor_from_anyone_elses(tmp_path, checkout):
    ours, foreign, empty = tmp_path / "ours", tmp_path / "foreign", tmp_path / "empty"
    seed.ensure_command_link(ours, checkout, python=Path(sys.executable))
    foreign.mkdir()
    (foreign / "janitor").write_text("#!/bin/sh\necho ajeno\n", encoding="utf-8")
    empty.mkdir()

    assert seed.main(["--check-command", str(ours)]) == 0
    assert seed.main(["--check-command", str(foreign)]) == 1
    assert seed.main(["--check-command", str(empty)]) == 2
