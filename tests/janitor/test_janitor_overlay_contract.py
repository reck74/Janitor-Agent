"""Contract for ``janitor/overlay.yaml``.

Each ``verify: test:<id>`` touchpoint has exactly one behavioral check in
``CHECKS`` below. After a ``chore(sync)`` merge these tell you which in-place
edit upstream overwrote, instead of a grep checklist in MERGE_GUIDE.md.
"""

from __future__ import annotations

import importlib.metadata
import re
import subprocess

import pytest

from janitor.home import REPO_ROOT
from janitor.overlay import glob_match, load_overlay, parse_overlay


def check_version():
    """A checkout with no install stamp reports the version pyproject.toml declares, not one
    derived from the fork's own release tags (upstream derives its version from git since v1.0)."""
    from unittest import mock

    from hermes_cli import version_info

    with (
        mock.patch.object(version_info, "_resolve_stamp_file", lambda: None),
        mock.patch.object(version_info, "_resolve_repo_dir", lambda: REPO_ROOT),
    ):
        version_info._reset_version_info_cache()
        try:
            info = version_info.get_version_info()
        finally:
            version_info._reset_version_info_cache()
    assert re.fullmatch(r"\d+\.\d+\.\d+\+janitor\.\d+", info.base_version), info.base_version
    assert info.derived_version == info.base_version


def check_packaging():
    scripts = {ep.name: ep.value for ep in importlib.metadata.entry_points(group="console_scripts")}
    assert scripts.get("janitor") == "janitor.cli:main"
    assert scripts.get("hermes") == "hermes_cli.main:main"
    plugins = {ep.name: ep.value for ep in importlib.metadata.entry_points(group="hermes_agent.plugins")}
    assert plugins.get("janitor") == "janitor.plugin"
    assert callable(importlib.import_module("janitor.plugin").register)
    # The banner touchpoints import the version helper by its root name.
    assert importlib.import_module("janitor_version") is importlib.import_module("janitor.version")


def check_banner(capsys=None):
    from hermes_cli import _startup_fast
    from hermes_cli.banner import format_banner_version_label
    from hermes_cli.version_info import get_version_info
    from janitor.version import display_version

    expected = f"THE JANITOR v{display_version(get_version_info().derived_version)}"
    assert format_banner_version_label().startswith(expected)
    if capsys is not None:
        _startup_fast.print_fast_version_info()
        assert capsys.readouterr().out.startswith(expected)


def check_install_sh(tmp_path):
    """The config stage the desktop runs leaves a seeded Janitor home and a clean JSON frame."""
    import hermes_yaml as yaml

    from tests.janitor.install_sh_harness import bootstrap_tools, engine_checkout, run_stage, stage_frame

    home = tmp_path / ".janitor"
    bootstrap_tools(tmp_path, home)  # offline: uv and the bootstrap Python are stand-ins
    result = run_stage(tmp_path, "config", engine_checkout(tmp_path), home)
    assert stage_frame(result.stdout) == {"ok": True, "stage": "config", "skipped": False}, (
        result.stdout + result.stderr
    )
    config = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert "janitor" in config["plugins"]["enabled"] and config["cli"]["expose_on_path"] is False
    assert (home / ".no-bundled-skills").is_file()


def check_desktop_update_posix(tmp_path):
    """The desktop's update hand-off drives `janitor update` with flags its parser accepts."""
    from tests.janitor.desktop_update_harness import run_posix_handoff

    seen = run_posix_handoff(tmp_path)
    assert seen["hermes"] == [], seen
    assert len(seen["core"]) == 1, seen
    args = seen["core"][0]
    assert args["keep_stash"] is True and args["yes"] is True and args["gateway"] is True, args
    # No --branch from the app: the engine follows its own release channel (janitor/release_channel.py).
    assert args["branch"] is None, args
    # No delivery from the app: the engine follows the branch, unpinned (plan Fase 9).
    assert args["commit"] is None, args
    assert seen["result"]["ok"] is True, seen["result"]
    # The relaunch gate's message reaches the app verbatim (boot dialog / shim window): Spanish.
    import subprocess

    from tests.janitor.desktop_update_harness import handoff_env

    def gate(**env):
        out = subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "desktop-update" / "posix.sh"), "--self-test-gate",
             "--install-root", str(tmp_path / "hermes-agent"), "--relaunch-target", str(foreign)],
            capture_output=True, text=True, check=True, env=handoff_env(tmp_path, **env),
        ).stdout.strip()
        return out.partition(":")[::2]

    foreign = tmp_path / "opt" / "janitor"
    decision, message = gate()
    assert decision == "skew" and "no se puede actualizar sola" in message, (decision, message)
    assert "reck74/Janitor-Agent/releases" in message and "deb/rpm" not in message, message
    assert "Backend updated" not in message and "hermes" not in message.lower(), message
    # Run from an AppImage, the engine update reopens that AppImage; the app judges compatibility.
    appimage = tmp_path / "Janitor.AppImage"
    appimage.write_text("#!/bin/sh\n", encoding="utf-8")
    appimage.chmod(0o755)
    decision, message = gate(APPIMAGE=str(appimage))
    assert decision == "relaunch" and "Janitor" in message and "hermes" not in message.lower(), message


def check_install_ps1(tmp_path):
    """Windows installer: a legacy home is refused with the Spanish reason in the JSON
    frame, and the config stage leaves a seeded home without upstream's skills."""
    import hermes_yaml as yaml

    from tests.janitor.test_janitor_install_ps1 import (
        assert_legacy_refusal,
        legacy_home,
        run_config_stage,
        run_install_ps1,
    )

    legacy = tmp_path / "legacy"
    legacy.mkdir()
    refused = run_install_ps1(legacy, legacy_home(legacy), "-Stage", "repository", "-NonInteractive", "-Json",
                              "-InstallDir", str(legacy / "install"))
    assert_legacy_refusal(refused, "repository")

    fresh = tmp_path / "fresh"
    fresh.mkdir()
    result, home = run_config_stage(fresh)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (home / ".no-bundled-skills").is_file()
    config = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert "janitor" in config["plugins"]["enabled"] and config["cli"]["expose_on_path"] is False


def check_desktop_update_windows(tmp_path):
    """Windows update hand-off drives `janitor update` with flags the real parser accepts."""
    from janitor.update_core import parse_update_args
    from tests.janitor.test_janitor_desktop_update_windows import run_windows_handoff, update_calls

    seen = run_windows_handoff(tmp_path)
    assert seen["code"] == 0, seen["output"]
    assert not any("hermes_cli.main" in call for call in seen["calls"]), seen["calls"]
    (update,) = update_calls(seen)
    args = parse_update_args(update[3:])
    assert args.gateway and args.keep_stash and args.branch == "stable", update
    assert seen["result"]["ok"] is True, seen["result"]


def check_desktop_update_ui(tmp_path):
    """The update window the user sees is served in Spanish and never names Hermes."""
    import subprocess
    import sys
    import time
    from html.parser import HTMLParser
    from urllib.request import urlopen

    shim = REPO_ROOT / "scripts" / "desktop-update"

    class Visible(HTMLParser):
        def __init__(self):
            super().__init__()
            self.lang, self.stack, self.text, self.labels = None, [], [], []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            self.lang = attrs.get("lang", self.lang) if tag == "html" else self.lang
            self.labels += [attrs["aria-label"]] if "aria-label" in attrs else []
            self.stack.append(tag)

        def handle_endtag(self, tag):
            if self.stack and self.stack[-1] == tag:
                self.stack.pop()

        def handle_data(self, data):
            if data.strip() and not {"script", "style"} & set(self.stack):
                self.text.append(data.strip())

    proc = subprocess.Popen(
        [sys.executable, str(shim / "serve-ui.py"), str(shim / "ui.html"),
         str(tmp_path / "status"), str(time.time())],
        stdout=subprocess.PIPE, text=True,
    )
    try:
        port = int(proc.stdout.readline().strip())
        with urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
            page = response.read().decode("utf-8")
    finally:
        proc.kill()
        proc.wait(timeout=5)
    parsed = Visible()
    parsed.feed(page)
    visible = parsed.text + parsed.labels
    assert parsed.lang == "es", parsed.lang
    assert any("Janitor" in t for t in visible), visible
    assert not [t for t in visible if "hermes" in t.lower()], visible


def check_backend_user_copy(tmp_path):
    """user_messages reads the catalog: Janitor's overlay gives Spanish, upstream's keeps English."""
    import os

    from agent.i18n import reset_language_cache
    from janitor import locales
    from tui_gateway.user_messages import agent_init_failed_message, turn_error_text

    home = os.environ["HERMES_HOME"]
    os.makedirs(home, exist_ok=True)
    with open(os.path.join(home, "config.yaml"), "w", encoding="utf-8") as f:
        f.write("display:\n  language: es\n")
    saved = os.environ.pop(locales.ENV_VAR, None)
    exc = RuntimeError("No usable credentials found for provider 'minimax'. Set MINIMAX_API_KEY.")
    try:
        reset_language_cache()
        assert agent_init_failed_message(exc).startswith("Hermes could not start the assistant")
        os.environ[locales.ENV_VAR] = str(locales.build(tmp_path / "locales"))
        reset_language_cache()
        text = agent_init_failed_message(exc)
        assert text.startswith("Janitor no pudo iniciar el asistente") and "`janitor setup`" in text, text
        assert "Configura MINIMAX_API_KEY" in text, text
        assert turn_error_text("x").startswith("La petición falló."), turn_error_text("x")
    finally:
        os.environ.pop(locales.ENV_VAR, None)
        if saved is not None:
            os.environ[locales.ENV_VAR] = saved
        reset_language_cache()


def check_runtime_copy(tmp_path):
    """English literals with no upstream key ask the catalog: Janitor's gives Spanish, upstream's English."""
    import os

    from agent.i18n import reset_language_cache, t_default
    from hermes_cli.web_server_messaging import _telegram_onboarding_error_message as telegram_error
    from janitor import locales

    home = os.environ["HERMES_HOME"]
    os.makedirs(home, exist_ok=True)
    with open(os.path.join(home, "config.yaml"), "w", encoding="utf-8") as f:
        f.write("display:\n  language: es\n")
    saved = os.environ.pop(locales.ENV_VAR, None)
    try:
        reset_language_cache()
        assert telegram_error("unauthorized", "x") == "Telegram setup service rejected this request."
        assert t_default("runtime_copy.version.up_to_date", "Up {x}.", x=1) == "Up 1."
        os.environ[locales.ENV_VAR] = str(locales.build(tmp_path / "locales"))
        reset_language_cache()
        assert telegram_error("unauthorized", "x") == "El servicio de configuración de Telegram rechazó la petición."
        assert t_default("runtime_copy.version.up_to_date", "Up to date") == "Al día"
    finally:
        os.environ.pop(locales.ENV_VAR, None)
        if saved is not None:
            os.environ[locales.ENV_VAR] = saved
        reset_language_cache()



def check_left_core_copy(tmp_path):
    """The left-core migration's hints name `janitor` and speak Spanish with Janitor's catalog (the
    command they print exists: the launcher passes `plugins install|enable` to upstream); upstream's
    catalog keeps every word, `hermes` included."""
    import os
    from pathlib import Path

    from agent.i18n import reset_language_cache
    from hermes_cli.left_core_migration import provider_install_hint
    from hermes_cli.memory_provider_migration import kept_off_sentence
    from janitor import locales

    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.yaml").write_text("display:\n  language: es\nplugins:\n  disabled: [google]\n",
                                      encoding="utf-8")
    saved = os.environ.pop(locales.ENV_VAR, None)
    try:
        reset_language_cache()
        hint = provider_install_hint("gemini")
        assert "moved out of core into the 'google' plugin: install it with `hermes " in hint, hint
        assert hint.endswith(" plugins install google`."), hint
        assert kept_off_sentence("google", home).startswith("plugins.disabled lists 'google', so it is installed")
        os.environ[locales.ENV_VAR] = str(locales.build(tmp_path / "locales"))
        reset_language_cache()
        hint = provider_install_hint("gemini")
        assert re.search(r"salió del núcleo al plugin 'google': instálalo con `janitor (-p \S+ )?plugins install "
                         r"google`\.$", hint), hint
        off = kept_off_sentence("google", home)
        assert re.fullmatch(r"plugins\.disabled incluye 'google', así que está instalado pero apagado: actívalo con "
                            r"`janitor (-p \S+ )?plugins enable google`\.", off), off
        (home / "plugins" / "google").mkdir(parents=True)
        (home / "plugins" / "google" / "plugin.yaml").write_text("name: google\nkind: model-provider\n")
        hint = provider_install_hint("gemini")
        assert "que está instalado pero apagado: actívalo con `janitor " in hint and "hermes" not in hint, hint
    finally:
        os.environ.pop(locales.ENV_VAR, None)
        if saved is not None:
            os.environ[locales.ENV_VAR] = saved
        reset_language_cache()


def check_left_core_provider_recheck(tmp_path, monkeypatch):
    """A process that already tried a home tries again on the next resolution of a left-core provider once
    the home's settings changed (the user picked Gemini while the gateway ran); unchanged, it does not."""
    import os
    from pathlib import Path

    from hermes_cli.left_core_migration import migrate

    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.yaml").write_text("model:\n  provider: minimax\n", encoding="utf-8")
    tries: list[str] = []
    monkeypatch.setattr(migrate, "_attempted", set())
    monkeypatch.setattr(migrate, "_attempted_with", {})
    real = migrate.recover_at_startup

    def counted(**kw):
        tries.append("try")
        return real(**kw)

    monkeypatch.setattr(migrate, "recover_at_startup", counted)
    monkeypatch.setattr(migrate, "_pending", lambda *_a, **_k: [])  # no install: only whether it tries
    migrate.recover_at_startup()
    assert tries == ["try"]
    (home / "config.yaml").write_text("model:\n  provider: gemini\n", encoding="utf-8")
    (home / ".env").write_text("GEMINI_API_KEY=AIzaFAKEFAKEFAKEFAKEFAKEFAKEFAKEFAKE12\n", encoding="utf-8")
    migrate.recover_for_provider("gemini")
    assert tries == ["try", "try"]
    migrate.recover_for_provider("gemini")  # same settings: no new attempt
    assert tries == ["try", "try"]


def check_dashboard_update_janitor():
    """The panel's update button never runs upstream's `hermes update` on a Janitor checkout."""
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        _dashboard_update_refused(Path(tmp))


def _dashboard_update_refused(tmp_path):
    import asyncio

    from starlette.requests import Request

    import hermes_cli.web_server as ws
    import hermes_cli.web_server_gateway as gw
    from hermes_cli.web_routers import actions

    root = tmp_path / "checkout"
    (root / "janitor").mkdir(parents=True)
    (root / "janitor" / "update_core.py").write_text("", encoding="utf-8")

    async def receive():
        return {"type": "http.request", "body": b"{}", "more_body": False}

    request = Request({"type": "http", "method": "POST", "path": "/api/hermes/update", "headers": []}, receive)
    saved = ws.PROJECT_ROOT, gw._ACTION_LOG_DIR
    ws.PROJECT_ROOT, gw._ACTION_LOG_DIR = root, tmp_path / "logs"
    try:
        reply = asyncio.run(actions.update_hermes(request))
    finally:
        ws.PROJECT_ROOT, gw._ACTION_LOG_DIR = saved
    assert reply["ok"] is False and reply["pid"] is None, reply
    assert reply["update_command"] == "janitor update" and "Janitor" in reply["message"], reply
    assert "hermes" not in reply["message"].lower(), reply

def check_agents_md_fork_block():
    """Upstream's AGENTS.md size check passes on this tree, keeps capping the fork's summary and
    still measures upstream's own guide (a guide grown past its cap fails)."""
    import importlib.util
    import shutil
    import tempfile
    from pathlib import Path

    script = REPO_ROOT / "scripts" / "ci" / "check_agents_md_size.py"
    spec = importlib.util.spec_from_file_location("check_agents_md_size", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(REPO_ROOT) == 0

    text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert module.JANITOR_GUIDE_MARKER in text
    head, guide = text.split(module.JANITOR_GUIDE_MARKER, 1)
    guide = module.JANITOR_GUIDE_MARKER + guide

    def verdict(root_text: str) -> int:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / "AGENTS.md").write_text(root_text, encoding="utf-8")
            hints = module.tree_moves(REPO_ROOT).current("agent/subdirectory_hints.py")
            (repo / hints).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO_ROOT / hints, repo / hints)
            subprocess.run(["git", "-C", str(repo), "add", "AGENTS.md"], check=True)
            return module.main(repo)

    assert verdict(head + guide) == 0
    assert verdict(head + "x" * module.JANITOR_BLOCK_MAX_CHARS + guide) == 1
    assert verdict(head + guide + "x" * module.ROOT_MAX_CHARS) == 1


def check_plugin_skill_offer_gate(tmp_path):
    """A plugin skill registered out of offer (``requires_apps`` naming no declared app, as Janitor's
    project skills are) gets no slash command; a plain plugin skill keeps its one."""
    from agent.skill_commands import _scan_plugin_skill_commands

    paths = {}
    for name in ("oculta", "normal"):
        (tmp_path / name).mkdir()
        paths[f"probe:{name}"] = tmp_path / name / "SKILL.md"
        paths[f"probe:{name}"].write_text(f"---\nname: {name}\ndescription: d\n---\nx\n", encoding="utf-8")

    class Manager:
        def find_plugin_skill(self, qualified):
            return paths.get(qualified)

    metadata = [
        {"name": "probe:oculta", "description": "", "frontmatter": {"requires_apps": ["janitor-no-such-app"]}},
        {"name": "probe:normal", "description": "", "frontmatter": {}},
    ]
    commands = _scan_plugin_skill_commands(Manager(), metadata, (str(tmp_path), ("probe:oculta", "probe:normal")))
    assert set(commands) == {"/probe:normal"}, commands


def check_default_plugins_off(tmp_path):
    """``plugins.install_defaults: false`` turns the default-plugin pass off for that home (skipped, no
    child); on-demand fetches stay allowed. Without the key, upstream's policy is unchanged."""
    import os

    from hermes_cli import default_plugins

    saved = os.environ.pop("HERMES_DISABLE_LAZY_INSTALLS", None)
    try:
        home = tmp_path / "home"
        home.mkdir()
        (home / "config.yaml").write_text("plugins:\n  install_defaults: false\n", encoding="utf-8")
        assert default_plugins.install_defaults(home, entries=[]) == {
            "installed": [], "owed": [], "skipped": "install-defaults-off"}
        assert default_plugins.fetch_policy(home) == "denied"
        assert default_plugins.spawn_install(home) is False
        assert default_plugins.fetch_allowed(home) is True
        (home / "config.yaml").write_text("plugins:\n  enabled: [x]\n", encoding="utf-8")
        assert default_plugins.fetch_policy(home) == "allowed"
        assert default_plugins.install_defaults(home, entries=[]) == {"installed": [], "owed": []}
    finally:
        if saved is not None:
            os.environ["HERMES_DISABLE_LAZY_INSTALLS"] = saved


def check_profile_create_hooks(tmp_path, monkeypatch):
    """A registered hook runs once on each profile ``provision_profile`` creates, before upstream seeds
    its skill pack: a hook that opts the profile out leaves only the essential skill. A hook that raises
    is a warning and the profile exists. With no hook, a fresh profile gets the pack as before."""
    from pathlib import Path

    from hermes_cli import profile_provision as pp

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / ".hermes"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(pp, "_CREATE_HOOKS", [])
    seen: list[tuple[str, bool]] = []

    def opt_out(path, request):
        seen.append((request.name, (path / "skills" / ".bundled_manifest").exists()))
        (path / ".no-bundled-skills").write_text("", encoding="utf-8")

    def broken(_path, _request):
        raise RuntimeError("hook roto")

    def seeded(path) -> list[str]:
        text = (path / "skills" / ".bundled_manifest").read_text(encoding="utf-8")
        return [line.split(":")[0] for line in text.splitlines() if line.strip()]

    plain = pp.provision_profile(pp.ProfileCreateRequest(name="plain", alias=False, quiet=True)).path
    assert len(seeded(plain)) > 1
    pp.register_create_hook(opt_out)
    pp.register_create_hook(opt_out)  # idempotent
    pp.register_create_hook(broken)
    made = pp.provision_profile(pp.ProfileCreateRequest(name="hooked", alias=False, quiet=True))
    assert seen == [("hooked", False)]
    assert seeded(made.path) == ["hermes-agent"]
    assert made.path.is_dir() and any("hook roto" in w for w in made.warnings)


CHECKS = {
    "profile-create-hooks": check_profile_create_hooks,
    "default-plugins-off": check_default_plugins_off,
    "plugin-skill-offer-gate": check_plugin_skill_offer_gate,
    "agents-md-fork-block": check_agents_md_fork_block,
    "backend-user-copy": check_backend_user_copy,
    "runtime-copy": check_runtime_copy,
    "left-core-copy": check_left_core_copy,
    "left-core-provider-recheck": check_left_core_provider_recheck,
    "version": check_version,
    "packaging": check_packaging,
    "banner": check_banner,
    "install-sh": check_install_sh,
    "desktop-update-posix": check_desktop_update_posix,
    "desktop-update-ui": check_desktop_update_ui,
    "install-ps1": check_install_ps1,
    "desktop-update-windows": check_desktop_update_windows,
    "dashboard-update-janitor": check_dashboard_update_janitor,
}

# Checks that drive a POSIX shell script run on Linux only (directive #11 lanes).
_LINUX_ONLY_CHECKS = {"install-sh", "desktop-update-posix"}
# Checks that drive Windows PowerShell 5.1 scripts run on Windows only (os-compat lane).
_WINDOWS_ONLY_CHECKS = {"install-ps1", "desktop-update-windows"}


@pytest.fixture(scope="module")
def overlay():
    return load_overlay()


def test_every_test_touchpoint_has_a_check_and_vice_versa(overlay):
    assert overlay.test_check_ids() == set(CHECKS)


@pytest.mark.parametrize(
    "check_id",
    [
        pytest.param(cid, marks=pytest.mark.platforms("linux")) if cid in _LINUX_ONLY_CHECKS
        else pytest.param(cid, marks=pytest.mark.platforms("windows")) if cid in _WINDOWS_ONLY_CHECKS
        else cid
        for cid in sorted(CHECKS)
    ],
)
def test_touchpoint_contract(check_id, capsys, tmp_path, monkeypatch):
    check = CHECKS[check_id]
    if check is check_banner:
        check(capsys)
    elif check in (check_install_sh, check_desktop_update_posix, check_desktop_update_ui, check_backend_user_copy,
                   check_runtime_copy, check_left_core_copy, check_install_ps1,
                   check_desktop_update_windows, check_plugin_skill_offer_gate, check_default_plugins_off):
        check(tmp_path)
    elif check in (check_profile_create_hooks, check_left_core_provider_recheck):
        check(tmp_path, monkeypatch)
    else:
        check()


def _repo_files() -> list:
    return [
        p.relative_to(REPO_ROOT).as_posix()
        for p in REPO_ROOT.rglob("*")
        if p.is_file() and ".git" not in p.parts and "node_modules" not in p.parts
    ]


def test_every_declared_pattern_matches_a_real_file(overlay):
    """Stale declarations hide nothing but rot; drop them when a touchpoint goes away."""
    files = _repo_files()
    patterns = list(overlay.fork_paths) + [f for t in overlay.touchpoints for f in t.files]
    stale = [p for p in patterns if not any(glob_match(f, p) for f in files)]
    assert not stale, stale


def test_touchpoints_never_claim_fork_owned_paths(overlay):
    for touchpoint in overlay.touchpoints:
        for pattern in touchpoint.files:
            assert not any(glob_match(pattern, fp) for fp in overlay.fork_paths), (
                touchpoint.id,
                pattern,
            )


@pytest.mark.parametrize(
    ("path", "pattern", "expected"),
    [
        ("janitor/cli.py", "janitor/**", True),
        ("janitor/plugin/telegram.py", "janitor/**", True),
        ("janitorx/cli.py", "janitor/**", False),
        ("scripts/janitor-sync-verify.sh", "scripts/*janitor*", True),
        ("scripts/sub/janitor.sh", "scripts/*janitor*", False),
        (".github/workflows/tests.yml", ".github/workflows/*.yml", True),
        ("skills/janitor-core/SKILL.md", "skills/janitor-*/**", True),
        ("skills/devops/janitor-n8n/SKILL.md", "skills/janitor-*/**", False),
    ],
)
def test_glob_semantics(path, pattern, expected):
    assert glob_match(path, pattern) is expected


def test_undeclared_reports_only_unowned_paths():
    overlay = parse_overlay(
        {
            "schema": 1,
            "upstream": {"repo": "r", "base": "b"},
            "fork_paths": ["janitor/**"],
            "touchpoints": [
                {"id": "x", "files": ["cli.py"], "why": "w", "verify": "test:x", "merge": "reapply"}
            ],
        }
    )
    assert overlay.undeclared(["janitor/a.py", "cli.py", "agent/zombie.py"]) == ["agent/zombie.py"]
    assert overlay.owner_of("cli.py") == "x"
    assert overlay.owner_of("janitor/a.py") == "fork"


@pytest.mark.parametrize(
    "bad",
    [
        {"merge": "theirs"},
        {"verify": "grep:foo"},
        {"files": []},
    ],
)
def test_parse_rejects_invalid_touchpoints(bad):
    tp = {"id": "x", "files": ["a"], "why": "w", "verify": "test:x", "merge": "ours", **bad}
    with pytest.raises(ValueError):
        parse_overlay({"schema": 1, "upstream": {"repo": "r", "base": "b"}, "touchpoints": [tp]})


def test_a_declared_touchpoint_identical_to_upstream_is_reported(overlay):
    """A merge that takes upstream's side of a `reapply` touchpoint and never re-applies the
    fork's edit leaves the file identical to upstream while the inventory still declares it
    (it happened to desktop-update-windows in the v1.0.4 sync): the check names it."""
    every_file = [pattern for touchpoint in overlay.touchpoints for pattern in touchpoint.files]
    assert overlay.lost_touchpoints(every_file) == []
    gone = overlay.touchpoints[0].files[0]
    lost = overlay.lost_touchpoints([path for path in every_file if path != gone])
    assert lost == [(t.id, gone) for t in overlay.touchpoints if gone in t.files]


def test_overlay_check_cli_passes_on_this_tree():
    """The committed tree has no undeclared divergence from the declared base."""
    import subprocess
    import sys

    overlay = load_overlay()
    has_base = subprocess.run(
        ["git", "cat-file", "-e", f"{overlay.upstream_base}^{{commit}}"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
    ).returncode == 0
    if not has_base:
        pytest.skip("upstream base commit not in this clone (shallow checkout)")
    result = subprocess.run(
        [sys.executable, "-m", "janitor.overlay", "check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
