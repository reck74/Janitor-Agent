"""The fork's ``scripts/install.sh`` (touchpoint ``install-sh``), run offline.

Upstream's v1.0 installer bootstraps uv and Python, installs with PM and ends with a
products stage; the fork's layer (one block plus a few marked lines) keeps the Janitor
contract on top: the fork on its ``stable`` channel, ``~/.janitor``, no browser and no
``cua-driver`` in the base, legacy homes refused, the Janitor seed, the ``janitor``
command and nothing of ``hermes`` on the PATH, Spanish output.

The desktop app drives it stage by stage (``--manifest``, then ``--stage <name>
--non-interactive --json``). These runs use a temp HOME and stand-ins: a checkout made
of links to this repository (``engine_checkout``), a uv in the store slot the installer
looks in, and a "bootstrap Python" that records every call and only runs the real
interpreter when the stage needs it. The repository stage runs real git against a
local origin. Nothing is downloaded and the real home is never touched.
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

from janitor.home import ASSETS_ROOT
from janitor.seed import COMMAND_MARKER
from janitor.release_channel import RELEASE_BRANCH
from tests.janitor.install_sh_harness import (
    INSTALL_SH,
    REPO_ROOT,
    bootstrap_tools,
    engine_checkout,
    run_install_sh as run_sh,
    run_stage as stage,
    stage_frame,
    tree_snapshot,
    write_fakes,
)

pytestmark = pytest.mark.platforms("linux")

def _ok(result, name: str) -> None:
    assert stage_frame(result.stdout) == {"ok": True, "stage": name, "skipped": False}, (
        result.stdout + result.stderr
    )


# ── manifest and channel ──────────────────────────────────────────────────


def test_manifest_is_json_in_spanish_and_installs_nothing(tmp_path):
    root = tmp_path / "home"
    root.mkdir()
    result = run_sh(root, "--manifest", "--dir", str(root / "install"), "--hermes-home", str(root / ".janitor"))

    assert result.returncode == 0, result.stderr
    stages = json.loads(result.stdout.strip().splitlines()[-1])["stages"]
    names = [s["name"] for s in stages]
    assert {"repository", "venv", "python-deps", "config", "products", "complete"} <= set(names)
    assert names.index("config") < names.index("products"), names
    assert not [s["title"] for s in stages if "hermes" in s["title"].lower()], stages
    assert list(root.iterdir()) == []


@pytest.mark.parametrize("args", [("--channel", "stable"), ("--channel", "main"), ("--include-desktop",)])
def test_upstream_channels_and_the_desktop_build_are_refused_before_any_write(tmp_path, args):
    """Upstream's ``stable`` channel is the latest vX.Y.Z of upstream: never Janitor's."""
    root = tmp_path / "home"
    root.mkdir()
    result = stage(root, "config", root / "install", root / ".janitor", *args)

    frame = stage_frame(result.stdout)
    assert result.returncode != 0 and frame["ok"] is False, result.stdout + result.stderr
    assert "no se admite" in frame["reason"], frame
    assert list(root.iterdir()) == []


def test_an_inherited_hermes_home_is_not_where_janitor_installs(tmp_path):
    """A Hermes user's exported HERMES_HOME never redirects the install (nor creates ~/.hermes)."""
    install = engine_checkout(tmp_path)
    bootstrap_tools(tmp_path, tmp_path / ".janitor")

    result = run_sh(tmp_path, "--stage", "config", "--non-interactive", "--json", "--dir", str(install),
                    env={"HERMES_HOME": str(tmp_path / ".hermes")})

    _ok(result, "config")
    assert (tmp_path / ".janitor" / "config.yaml").is_file()
    assert not (tmp_path / ".hermes").exists()


# ── repository: the fork, on stable, at the signed commit ─────────────────


def test_repository_stage_clones_the_fork_on_the_release_channel(tmp_path):
    """A fake ``git`` records every clone and fails it; fake ``sleep`` skips the backoff."""
    log = tmp_path / "git.log"
    write_fakes(tmp_path / "fakebin", {
        "git": (
            "#!/bin/sh\n"
            f'echo "$@" >> "{log}"\n'
            'if [ "$1" = "--version" ]; then echo "git version 2.99.0"; fi\n'
            'if [ "$1" = "clone" ]; then exit 1; fi\n'
            "exit 0\n"
        ),
        "sleep": "#!/bin/sh\nexit 0\n",
    })

    result = stage(tmp_path, "repository", tmp_path / "install", tmp_path / ".janitor",
                   env={"PATH": f"{tmp_path / 'fakebin'}:/usr/bin:/bin"})

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and "clonado" in frame["reason"], frame
    clones = [line.split() for line in log.read_text(encoding="utf-8").splitlines() if line.startswith("clone")]
    assert clones, result.stdout + result.stderr
    assert {words[-2] for words in clones} == {"https://github.com/reck74/Janitor-Agent.git"}, clones
    assert {words[words.index("--branch") + 1] for words in clones} == {RELEASE_BRANCH}, clones


def _git(*args, cwd: Path) -> str:
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(cwd)}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True,
                          text=True).stdout.strip()


class Origin:
    """A local origin with a ``stable`` branch that can move forward."""

    def __init__(self, root: Path):
        self.bare = root / "origin.git"
        self.work = root / "work"
        self.work.mkdir()
        _git("init", "--bare", "-b", "main", str(self.bare), cwd=root)
        _git("init", "-b", "main", cwd=self.work)
        _git("remote", "add", "origin", str(self.bare), cwd=self.work)

    def release(self, name: str) -> str:
        (self.work / "VERSION").write_text(name, encoding="utf-8")
        _git("add", "VERSION", cwd=self.work)
        _git("commit", "-m", name, cwd=self.work)
        _git("push", "-q", "origin", "HEAD:main", f"HEAD:{RELEASE_BRANCH}", cwd=self.work)
        return _git("rev-parse", "HEAD", cwd=self.work)

    def unreleased(self, name: str) -> str:
        """A commit on main that stable never reached."""
        (self.work / "NEXT").write_text(name, encoding="utf-8")
        _git("add", "NEXT", cwd=self.work)
        _git("commit", "-m", name, cwd=self.work)
        _git("push", "-q", "origin", "HEAD:main", cwd=self.work)
        return _git("rev-parse", "HEAD", cwd=self.work)


def _repository(tmp_path, origin: Origin, *extra: str):
    return stage(tmp_path, "repository", tmp_path / ".janitor" / "hermes-agent", tmp_path / ".janitor",
                 *extra, env={"HERMES_REPO_URL": str(origin.bare)})


def _checkout_state(install: Path) -> tuple[str, str]:
    return _git("rev-parse", "HEAD", cwd=install), _git("symbolic-ref", "-q", "HEAD", cwd=install)


def test_fresh_install_lands_on_the_stable_branch_at_the_signed_commit(tmp_path):
    """stable moved past the app's commit before the install ran: HEAD is still the app's
    commit, on the local branch (the update probe follows it), never detached."""
    origin = Origin(tmp_path)
    signed = origin.release("1")
    origin.release("2")

    result = _repository(tmp_path, origin, "--branch", RELEASE_BRANCH, "--commit", signed)

    _ok(result, "repository")
    install = tmp_path / ".janitor" / "hermes-agent"
    assert _checkout_state(install) == (signed, f"refs/heads/{RELEASE_BRANCH}")
    assert _git("rev-parse", "--abbrev-ref", f"{RELEASE_BRANCH}@{{upstream}}", cwd=install) == f"origin/{RELEASE_BRANCH}"


def test_repairing_a_checkout_keeps_the_signed_commit_while_stable_moves(tmp_path):
    origin = Origin(tmp_path)
    first = origin.release("1")
    _ok(_repository(tmp_path, origin, "--commit", first), "repository")
    install = tmp_path / ".janitor" / "hermes-agent"
    second = origin.release("2")
    origin.release("3")

    # An app signed at `first` repairs after stable reached 3: back to `first`, on the branch.
    _ok(_repository(tmp_path, origin, "--commit", first), "repository")
    assert _checkout_state(install) == (first, f"refs/heads/{RELEASE_BRANCH}")
    # The app signed at `second` repairs it: exactly `second`, not stable's tip.
    _ok(_repository(tmp_path, origin, "--commit", second), "repository")
    assert _checkout_state(install) == (second, f"refs/heads/{RELEASE_BRANCH}")


def test_a_repair_never_takes_an_engine_that_is_ahead_back_to_the_signed_commit(tmp_path):
    """Owner decision 2026-12-14: the engine updated past the app's commit (`janitor update`);
    a repair signed at the older commit keeps the newer engine, on the branch, with the user's
    uncommitted work in place, and the receipt names the commit the checkout is really at."""
    origin = Origin(tmp_path)
    signed = origin.release("1")
    _ok(_repository(tmp_path, origin, "--commit", signed), "repository")
    install = tmp_path / ".janitor" / "hermes-agent"
    newer = origin.release("2")
    origin.release("3")
    _git("fetch", "-q", "origin", cwd=install)
    _git("merge", "-q", "--ff-only", newer, cwd=install)  # what `janitor update --commit <newer>` leaves
    (install / "VERSION").write_text("cambio local\n", encoding="utf-8")

    result = _repository(tmp_path, origin, "--commit", signed)

    _ok(result, "repository")
    assert _checkout_state(install) == (newer, f"refs/heads/{RELEASE_BRANCH}")
    assert (install / "VERSION").read_text(encoding="utf-8") == "cambio local\n"
    assert _git("stash", "list", cwd=install) == ""
    assert "no se baja de versión" in result.stdout

    # Detached at the newer commit (an engine the branch never followed): same rule, back on the branch.
    _git("checkout", "-q", "--detach", newer, cwd=install)
    _ok(_repository(tmp_path, origin, "--commit", signed), "repository")
    assert _checkout_state(install) == (newer, f"refs/heads/{RELEASE_BRANCH}")

    complete = stage(tmp_path, "complete", install, tmp_path / ".janitor", "--commit", signed)
    _ok(complete, "complete")
    receipt = json.loads((install / ".hermes-bootstrap-complete").read_text(encoding="utf-8"))
    assert receipt["pinnedCommit"] == newer


def test_a_repair_refuses_a_commit_stable_never_reached_before_touching_the_checkout(tmp_path):
    origin = Origin(tmp_path)
    first = origin.release("1")
    _ok(_repository(tmp_path, origin, "--commit", first), "repository")
    install = tmp_path / ".janitor" / "hermes-agent"
    origin.release("2")
    loose = origin.unreleased("main only")
    (install / "VERSION").write_text("cambio local\n", encoding="utf-8")

    result = _repository(tmp_path, origin, "--commit", loose)

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and f"no está en la rama {RELEASE_BRANCH}" in frame["reason"], frame
    assert _checkout_state(install) == (first, f"refs/heads/{RELEASE_BRANCH}")
    assert (install / "VERSION").read_text(encoding="utf-8") == "cambio local\n"
    assert _git("stash", "list", cwd=install) == ""


def test_without_a_commit_the_install_follows_the_stable_tip(tmp_path):
    origin = Origin(tmp_path)
    tip = origin.release("1")
    origin.unreleased("main only")

    _ok(_repository(tmp_path, origin), "repository")

    assert _checkout_state(tmp_path / ".janitor" / "hermes-agent") == (tip, f"refs/heads/{RELEASE_BRANCH}")


def test_a_commit_stable_never_reached_is_refused(tmp_path):
    origin = Origin(tmp_path)
    origin.release("1")
    loose = origin.unreleased("main only")

    result = _repository(tmp_path, origin, "--commit", loose)

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and f"no está en la rama {RELEASE_BRANCH}" in frame["reason"], frame
    assert not (tmp_path / ".janitor" / "hermes-agent").exists()


def test_a_checkout_of_another_repository_is_refused_untouched(tmp_path):
    install = tmp_path / ".janitor" / "hermes-agent"
    install.mkdir(parents=True)
    _git("init", "-b", "main", cwd=install)
    _git("remote", "add", "origin", "https://github.com/NousResearch/hermes-agent.git", cwd=install)
    (install / "mine.txt").write_text("trabajo local\n", encoding="utf-8")
    before = tree_snapshot(install)

    result = stage(tmp_path, "repository", install, tmp_path / ".janitor")

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and "no toqué nada" in frame["reason"], frame
    assert tree_snapshot(install) == before


# ── config: the Janitor seed ──────────────────────────────────────────────


def test_config_stage_leaves_a_seeded_janitor_home(tmp_path):
    install = engine_checkout(tmp_path)
    home = tmp_path / ".janitor"
    bootstrap_tools(tmp_path, home)

    result = stage(tmp_path, "config", install, home)

    _ok(result, "config")
    config = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert "janitor" in config["plugins"]["enabled"]
    # Written before products, the first stage that publishes commands (D2).
    assert config["cli"]["expose_on_path"] is False
    assert (home / "SOUL.md").read_bytes() == (ASSETS_ROOT / "SOUL.md").read_bytes()
    assert (home / "skins" / "sentry-janitor.yaml").is_file()
    assert (home / ".no-bundled-skills").is_file()
    assert not list((home / "skills").rglob("SKILL.md"))
    assert not (tmp_path / ".hermes").exists()


def test_config_stage_rerun_keeps_user_files(tmp_path):
    install = engine_checkout(tmp_path)
    home = tmp_path / ".janitor"
    bootstrap_tools(tmp_path, home)
    user = {
        "config.yaml": b"model:\n  default: mine\n",
        "SOUL.md": b"Mi alma.\n",
        ".env": b"MINIMAX_API_KEY=sk-user\n",
    }
    for name, data in user.items():
        (home / name).write_bytes(data)

    _ok(stage(tmp_path, "config", install, home), "config")

    for name, data in user.items():
        assert (home / name).read_bytes() == data, name


def test_a_seed_that_cannot_run_fails_the_config_stage(tmp_path):
    install = engine_checkout(tmp_path)
    home = tmp_path / ".janitor"
    bootstrap_tools(tmp_path, home)
    (install / "venv" / "bin" / "python").write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")

    result = stage(tmp_path, "config", install, home)

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and "home de Janitor" in frame["reason"], frame


# ── legacy terminal installs (F1-22) ──────────────────────────────────────


def _legacy_home(root):
    """A home holding the pre-app terminal install, with `janitor` linked into it."""
    home = root / ".janitor"
    legacy_bin = home / "janitor-core" / ".venv" / "bin"
    legacy_bin.mkdir(parents=True)
    (legacy_bin / "janitor").write_bytes(b"#!/bin/sh\necho janitor viejo\n")
    (home / "config.yaml").write_bytes(b"model:\n  default: mine\n")
    link_dir = root / ".local" / "bin"
    link_dir.mkdir(parents=True)
    (link_dir / "janitor").symlink_to(legacy_bin / "janitor")
    return home


@pytest.mark.parametrize("name", ["prerequisites", "repository", "python-deps", "config", "products", "complete"])
def test_stage_refuses_a_home_with_the_terminal_install(tmp_path, name):
    """A home with janitor-core is left byte for byte as it was, the checkout too."""
    install = engine_checkout(tmp_path)
    home = _legacy_home(tmp_path)
    before = tree_snapshot(tmp_path)

    result = stage(tmp_path, name, install, home)

    assert result.returncode != 0
    frame = stage_frame(result.stdout)
    assert frame is not None and frame["ok"] is False and frame["stage"] == name, result.stdout
    reason = frame["reason"]
    assert str(home) in reason and "janitor-core" in reason and "no toqué nada" in reason, reason
    assert reason in result.stderr
    assert tree_snapshot(tmp_path) == before


def test_the_whole_run_refuses_a_home_with_the_terminal_install(tmp_path):
    """The ladder stops before its banner, its first stage and its install receipt."""
    home = _legacy_home(tmp_path)
    before = tree_snapshot(tmp_path)

    result = run_sh(tmp_path, "--non-interactive", "--dir", str(home / "hermes-agent"), "--hermes-home", str(home))

    assert result.returncode != 0
    assert "janitor-core" in result.stderr and "no toqué nada" in result.stderr
    assert "THE JANITOR" not in result.stdout
    assert tree_snapshot(tmp_path) == before


def test_the_retired_ensure_mode_writes_nothing(tmp_path):
    """Upstream v1.0 dropped ``--ensure``: the option is refused before anything happens."""
    home = _legacy_home(tmp_path)
    before = tree_snapshot(tmp_path)

    result = run_sh(tmp_path, "--ensure", "node", "--hermes-home", str(home))

    assert result.returncode != 0
    assert tree_snapshot(tmp_path) == before


def test_stage_without_the_terminal_install_is_not_refused(tmp_path):
    install = engine_checkout(tmp_path)
    home = tmp_path / ".janitor"
    bootstrap_tools(tmp_path, home)

    result = stage(tmp_path, "config", install, home)

    _ok(result, "config")
    assert "janitor-core" not in result.stdout + result.stderr


# ── optional installs: the base installs nothing it was not asked for (F1-26, F1-29) ──


def _pm_install_args(tmp_path, *extra) -> tuple[subprocess.CompletedProcess, list[str]]:
    install = engine_checkout(tmp_path)
    home = tmp_path / ".janitor"
    calls = bootstrap_tools(tmp_path, home)
    result = stage(tmp_path, "python-deps", install, home, *extra)
    _ok(result, "python-deps")
    runs = [line.split() for line in calls.read_text(encoding="utf-8").splitlines() if " pm.cli " in f" {line} "]
    assert len(runs) == 1, runs
    return result, runs[0][runs[0].index("pm.cli") + 1:]


def _declined(args: list[str]) -> set[str]:
    return {args[i + 1] for i, word in enumerate(args) if word == "--without"}


def test_python_deps_declines_the_browser_and_computer_use_by_default(tmp_path):
    """PM records the refusal, so later installs and updates keep both off."""
    _, args = _pm_install_args(tmp_path)

    assert args[0] == "install"
    assert _declined(args) == {"agent-browser", "cua-driver"}


@pytest.mark.parametrize(("flag", "kept"), [("--with-browser", "cua-driver"), ("--with-computer-use", "agent-browser")])
def test_each_optional_tool_is_installed_only_on_request(tmp_path, flag, kept):
    _, args = _pm_install_args(tmp_path, flag)

    assert _declined(args) == {kept}


# ── products and setup: only `janitor`, nothing of upstream's tail ────────


def test_setup_stage_touches_nothing(tmp_path):
    """No upstream wizard: the provider is picked in the app."""
    install = engine_checkout(tmp_path)
    home = tmp_path / ".janitor"
    before = tree_snapshot(tmp_path)

    skipped = stage(tmp_path, "setup", install, home)

    assert stage_frame(skipped.stdout)["skipped"] is True
    assert tree_snapshot(tmp_path) == before


# ── gateway: the login service on by default (D5, F10-49) ─────────────────
#
# Only stand-ins run: a fake `janitor` in ~/.local/bin records its arguments and answers
# `service-status --json` from a file; fake service managers on the PATH record any call
# (none may happen), and the user bus points nowhere.

_SERVICE_MANAGERS = ("systemctl", "loginctl", "launchctl", "journalctl", "hermes")
_INSTALL = "gateway install --if-missing --start-on-login --no-start-now"
_STATUS = "gateway service-status --json"


def _status(enabled: bool, choice) -> str:
    return json.dumps({"available": True, "backend": "systemd", "choice": choice, "enabled": enabled,
                       "installed": enabled, "managed": False, "reason": None},
                      separators=(",", ":"), sort_keys=True)


def _gateway_stage(tmp_path, *extra, status: str = "", install_code: int = 0, launcher: bool = True):
    install = engine_checkout(tmp_path)
    calls = tmp_path / "janitor-calls.log"
    managers = tmp_path / "service-managers.log"
    answer = tmp_path / "status.json"
    answer.write_text(status, encoding="utf-8")
    if launcher:
        write_fakes(tmp_path / ".local" / "bin", {"janitor": (
            "#!/bin/sh\n"
            f"{COMMAND_MARKER}\n"  # the command this install published (janitor.seed)
            f'echo "$*" >> "{calls}"\n'
            f'if [ "$2" = service-status ]; then cat "{answer}"; exit 0; fi\n'
            'if [ "$2" = install ] && [ "$3" = --if-missing ]; then echo "Gateway service installed"; '
            f'exit {install_code}; fi\n'
            "exit 0\n"
        )})
    write_fakes(tmp_path / "fakebin", {
        name: f'#!/bin/sh\necho "{name} $*" >> "{managers}"\nexit 1\n' for name in _SERVICE_MANAGERS
    })
    result = stage(tmp_path, "gateway", install, tmp_path / ".janitor", *extra, env={
        "PATH": f"{tmp_path / 'fakebin'}:/usr/bin:/bin",
        "XDG_RUNTIME_DIR": str(tmp_path / "no-runtime-dir"),
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={tmp_path / 'no-bus'}",
    })
    assert not managers.exists(), managers.read_text(encoding="utf-8")
    lines = calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []
    return result, stage_frame(result.stdout), lines


def test_gateway_stage_installs_the_login_service_by_default_even_for_the_app(tmp_path):
    """The app runs every stage with --non-interactive and no service flag (bootstrap-runner.ts)."""
    result, frame, calls = _gateway_stage(tmp_path, status=_status(True, "install"))

    assert frame == {"ok": True, "stage": "gateway", "skipped": False}, result.stdout + result.stderr
    assert calls == [_INSTALL, _STATUS]
    assert "al iniciar sesión" in result.stdout
    _assert_spanish(result)


def test_gateway_stage_records_a_refusal_and_installs_nothing(tmp_path):
    result, frame, calls = _gateway_stage(tmp_path, "--no-gateway-service")

    assert frame == {"ok": True, "stage": "gateway", "skipped": False}, result.stdout + result.stderr
    assert calls == ["gateway install --decline"]
    _assert_spanish(result)


def test_gateway_stage_honours_a_refusal_saved_earlier(tmp_path):
    """`--if-missing` installs nothing after a saved decline (the Settings switch turned off)."""
    result, frame, calls = _gateway_stage(tmp_path, status=_status(False, "decline"))

    assert frame == {"ok": True, "stage": "gateway", "skipped": False}, result.stdout + result.stderr
    assert calls == [_INSTALL, _STATUS]
    assert "rechazado" in result.stdout


@pytest.mark.parametrize("install_code", [0, 1])
def test_a_service_that_does_not_turn_on_is_a_warning_not_a_failed_install(tmp_path, install_code):
    result, frame, calls = _gateway_stage(tmp_path, status=_status(False, None), install_code=install_code)

    assert result.returncode == 0 and frame["ok"] is True, result.stdout + result.stderr
    assert frame["reason"] == "servicio en segundo plano no activado", frame
    assert calls == ([_INSTALL, _STATUS] if install_code == 0 else [_INSTALL])
    _assert_spanish(result)


def test_gateway_stage_without_the_janitor_command_warns_and_runs_nothing(tmp_path):
    result, frame, calls = _gateway_stage(tmp_path, launcher=False)

    assert result.returncode == 0 and frame["ok"] is True, result.stdout + result.stderr
    assert "falta el comando janitor" in frame["reason"], frame
    assert calls == []


def test_manifest_does_not_mark_the_gateway_stage_as_needing_input(tmp_path):
    result = run_sh(tmp_path, "--manifest", "--dir", str(tmp_path / "install"),
                    "--hermes-home", str(tmp_path / ".janitor"))

    stages = {s["name"]: s for s in json.loads(result.stdout.strip().splitlines()[-1])["stages"]}
    assert stages["gateway"]["needs_user_input"] is False, stages["gateway"]


def test_the_desktop_stage_is_refused(tmp_path):
    result = stage(tmp_path, "desktop", engine_checkout(tmp_path), tmp_path / ".janitor")

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and "se instala aparte" in frame["reason"], frame


# ── what the app shows under «Mostrar salida del instalador» ──────────────

# Words of upstream's English messages; none may survive in a stage the app runs.
# Paths are removed first (they may legitimately say anything).
_ENGLISH = re.compile(
    r"\b(ready|installed|complete|prepared|failed|Downloading|Cloning|Fetching|Checking|Pinning|"
    r"Installing|cloned|Run:|Reload|stage)\b"
)
_PATHISH = re.compile(r"(~|/)[^\s:]*")


def _visible(text: str) -> list[str]:
    """Lines the installer prints: everything except the JSON frame."""
    return [line for line in text.splitlines() if line.strip() and not line.startswith("{")]


def _assert_spanish(result) -> None:
    lines = _visible(result.stdout + result.stderr)
    assert lines, result.stdout
    words = [_PATHISH.sub("", line) for line in lines]
    leaks = [w for w in words if "hermes" in w.lower() or _ENGLISH.search(w)]
    assert not leaks, leaks


def test_stage_output_is_spanish_and_never_says_hermes(tmp_path):
    install = engine_checkout(tmp_path)
    home = tmp_path / ".janitor"
    bootstrap_tools(tmp_path, home)

    for name in ("venv", "python-deps", "config", "complete"):
        result = stage(tmp_path, name, install, home)
        _ok(result, name)
        _assert_spanish(result)


def test_repository_output_is_spanish_and_never_says_hermes(tmp_path):
    origin = Origin(tmp_path)
    signed = origin.release("1")

    first = _repository(tmp_path, origin, "--commit", signed)
    origin.release("2")
    rerun = _repository(tmp_path, origin, "--commit", signed)

    for result in (first, rerun):
        _ok(result, "repository")
        # git's own lines pass through (third-party output); the installer's own start with its glyphs.
        own = [line for line in (result.stdout + result.stderr).splitlines() if line[:1] in "→✓⚠✗"]
        _assert_spanish(subprocess.CompletedProcess(result.args, 0, "\n".join(own), ""))


def test_complete_stage_suggests_janitor_commands(tmp_path):
    result = stage(tmp_path, "complete", engine_checkout(tmp_path), tmp_path / ".janitor")

    _ok(result, "complete")
    text = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
    commands = re.findall(r"^\s+(janitor|hermes)\b", text, re.MULTILINE)
    assert commands and set(commands) == {"janitor"}, text
    assert "source ~/" not in text


def test_failed_stage_reasons_are_spanish(tmp_path):
    """The app shows the frame's reason under a failed stage."""
    unknown = stage(tmp_path, "no-such-stage", tmp_path / "install", tmp_path / ".janitor")
    assert stage_frame(unknown.stdout)["reason"] == "Etapa desconocida: no-such-stage"

    # A stage that dies without a reason of its own gets upstream's generic one. The script is
    # sourced (its documented test entry: functions defined, main skipped) to emit that frame.
    sourced = subprocess.run(
        ["bash", "-c", f'source "{INSTALL_SH}" --manifest; JSON=true; STAGE=venv; INSTALL_LADDER=false; stage_result 3'],
        capture_output=True, text=True, timeout=60, check=False, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)},
    )
    frame = stage_frame(sourced.stdout)
    assert frame == {"ok": False, "stage": "venv", "skipped": False,
                     "reason": "la etapa falló (código de salida 3)"}, sourced.stdout + sourced.stderr


# ── review F10-52: never someone else's janitor, never ~/.hermes, never backwards ──


def test_gateway_stage_never_runs_a_janitor_this_install_did_not_publish(tmp_path):
    """#10: a foreign ~/.local/bin/janitor fails the stage, in Spanish, and is not executed."""
    install = engine_checkout(tmp_path)
    ran = tmp_path / "foreign-ran"
    write_fakes(tmp_path / ".local" / "bin", {"janitor": f'#!/bin/sh\ntouch "{ran}"\nexit 0\n'})

    result = stage(tmp_path, "gateway", install, tmp_path / ".janitor")

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and "no es el comando janitor de esta instalación" in frame["reason"], frame
    assert not ran.exists()


def test_an_inherited_install_dir_is_ignored(tmp_path):
    """#11: HERMES_INSTALL_DIR (a Hermes user's) never chooses where Janitor installs."""
    origin = Origin(tmp_path)
    tip = origin.release("1")

    result = run_sh(tmp_path, "--stage", "repository", "--non-interactive", "--json",
                    "--hermes-home", str(tmp_path / ".janitor"),
                    env={"HERMES_REPO_URL": str(origin.bare),
                         "HERMES_INSTALL_DIR": str(tmp_path / ".hermes" / "hermes-agent")})

    _ok(result, "repository")
    assert _checkout_state(tmp_path / ".janitor" / "hermes-agent")[0] == tip
    assert not (tmp_path / ".hermes").exists()


@pytest.mark.parametrize("where", ["dir", "home"])
def test_nothing_is_installed_inside_dot_hermes(tmp_path, where):
    """#11: neither the engine nor the Janitor home may live in ~/.hermes."""
    hermes = tmp_path / ".hermes"
    args = (["--dir", str(hermes / "hermes-agent"), "--hermes-home", str(tmp_path / ".janitor")] if where == "dir"
            else ["--dir", str(tmp_path / "engine"), "--hermes-home", str(hermes / "janitor")])

    result = run_sh(tmp_path, "--stage", "repository", "--non-interactive", "--json", *args)

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and "dentro de ~/.hermes" in frame["reason"], frame
    assert not hermes.exists()


def test_a_rerun_without_a_commit_never_takes_an_engine_ahead_of_stable_back(tmp_path):
    """#12: a checkout on another branch already past origin/stable keeps its version."""
    origin = Origin(tmp_path)
    origin.release("1")
    _ok(_repository(tmp_path, origin), "repository")
    install = tmp_path / ".janitor" / "hermes-agent"
    ahead = origin.unreleased("main only")
    _git("fetch", "-q", "origin", cwd=install)
    _git("checkout", "-q", "-b", "main", ahead, cwd=install)

    result = _repository(tmp_path, origin)

    _ok(result, "repository")
    assert _checkout_state(install) == (ahead, f"refs/heads/{RELEASE_BRANCH}")
    assert "no se baja de versión" in result.stdout


@pytest.mark.parametrize("route", ["dotdot", "dangling-link", "link"])
def test_dot_hermes_cannot_be_reached_through_dotdot_or_links(tmp_path, route):
    """#5 (round 2): `..` over folders that do not exist and links (dangling ones included)
    are resolved before the check, so the clone never lands in ~/.hermes."""
    hermes = tmp_path / ".hermes"
    if route == "dotdot":
        target = f"{tmp_path}/nada/../.hermes/x"
    else:
        (tmp_path / "enlace").symlink_to(hermes)  # dangling: ~/.hermes does not exist yet
        if route == "link":
            hermes.mkdir()
        target = str(tmp_path / "enlace" / "x")

    result = run_sh(tmp_path, "--stage", "repository", "--non-interactive", "--json",
                    "--dir", target, "--hermes-home", str(tmp_path / ".janitor"))

    frame = stage_frame(result.stdout)
    assert frame["ok"] is False and "dentro de ~/.hermes" in frame["reason"], frame
    assert not (hermes / "x").exists()
    if route != "link":
        assert not hermes.exists()


# ── Codex review F10-52 #1: a repair never overwrites an ignored file unsaved ──


def _publish_tracked(origin: Origin, rel: str, content: str) -> str:
    path = origin.work / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    _git("add", "-f", "--", rel, cwd=origin.work)
    _git("commit", "-m", f"track {rel}", cwd=origin.work)
    _git("push", "-q", "origin", "HEAD:main", f"HEAD:{RELEASE_BRANCH}", cwd=origin.work)
    return _git("rev-parse", "HEAD", cwd=origin.work)


def _rescued(install: Path, text: str) -> list:
    rescue = install / ".git" / "janitor-rescue"
    return [p for p in rescue.rglob("*") if p.is_file() and text in p.read_text(encoding="utf-8")] \
        if rescue.is_dir() else []


def test_a_repair_sets_aside_an_ignored_file_the_new_version_starts_tracking(tmp_path):
    origin = Origin(tmp_path)
    (origin.work / ".gitignore").write_text("secreto.env\ncache/\n", encoding="utf-8")
    _git("add", ".gitignore", cwd=origin.work)
    origin.release("1")
    _ok(_repository(tmp_path, origin), "repository")
    install = tmp_path / ".janitor" / "hermes-agent"
    (install / "secreto.env").write_text("CLAVE=del-usuario\n", encoding="utf-8")
    (install / "cache").mkdir()
    (install / "cache" / "datos.bin").write_text("datos-del-usuario\n", encoding="utf-8")
    _publish_tracked(origin, "secreto.env", "CLAVE=del-proyecto\n")
    tip = _publish_tracked(origin, "cache", "ahora es un archivo\n")

    result = _repository(tmp_path, origin)

    _ok(result, "repository")
    assert _checkout_state(install) == (tip, f"refs/heads/{RELEASE_BRANCH}")
    assert (install / "secreto.env").read_text(encoding="utf-8") == "CLAVE=del-proyecto\n"
    assert _rescued(install, "CLAVE=del-usuario") and _rescued(install, "datos-del-usuario")
    assert "secreto.env" in result.stdout and "janitor-rescue" in result.stdout


def test_a_repair_leaves_an_ignored_file_the_target_does_not_touch_in_place(tmp_path):
    origin = Origin(tmp_path)
    (origin.work / ".gitignore").write_text(".envrc\n", encoding="utf-8")
    _git("add", ".gitignore", cwd=origin.work)
    origin.release("1")
    _ok(_repository(tmp_path, origin), "repository")
    install = tmp_path / ".janitor" / "hermes-agent"
    (install / ".envrc").write_text("export X=1\n", encoding="utf-8")
    origin.release("2")

    _ok(_repository(tmp_path, origin), "repository")

    assert (install / ".envrc").read_text(encoding="utf-8") == "export X=1\n"
    assert not (install / ".git" / "janitor-rescue").exists()
