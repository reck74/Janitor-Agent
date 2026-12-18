"""The fork's ``scripts/install.ps1`` (touchpoint ``install-ps1``, tasks F6-05 and F10-31).

The desktop app on Windows downloads it and runs it with Windows PowerShell 5.1
stage by stage (``-Manifest``, then ``-Stage <name> -NonInteractive -Json``,
``apps/desktop/electron/bootstrap-runner.ts``). Since v1.0 it is a thin layer over
upstream's PM installer: the fork, ``%USERPROFILE%\\.janitor``, the ``stable`` branch
(a ``-Commit`` pin lands on it, never detached), no Chromium and no cua-driver, the
Janitor seed in the config stage, ``update_child.py finish`` plus ``janitor.exe`` in
``%USERPROFILE%\\.local\\bin`` in the products stage, and the home's ``bin`` (where
upstream keeps ``hermes.exe``) off the PATH.

The behavioural tests run the real script with ``powershell.exe`` on the Windows lane
(``os-compat``), in modes that download nothing, against temp homes with
``USERPROFILE`` pointed at the test directory: the real profile is never touched.
Two data invariants hold on every host: what PS 5.1 parses as code is ASCII (no BOM),
and the default ``-Branch`` is the release channel.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

import pytest
import hermes_yaml as yaml

from janitor.home import ASSETS_ROOT, REPO_ROOT
from janitor.release_channel import RELEASE_BRANCH

INSTALL_PS1 = REPO_ROOT / "scripts" / "install.ps1"
LEGACY_REASON = "instalación antigua de Janitor"
# Upstream's stage list (scripts/install.ps1 $Stages): the app drives these names.
STAGES = ["prerequisites", "repository", "venv", "python-deps", "config", "products", "setup", "gateway", "complete"]


def _ps_repair_fixture(tmp_path: Path):
    """A local origin on `stable`, an install of it, and the repository stage to rerun."""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    work.mkdir()

    def git(cwd: Path, *args: str) -> str:
        return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=cwd,
                              check=True, capture_output=True, text=True).stdout.strip()

    def publish(rel: str, content: str) -> str:
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(content, encoding="utf-8")
        git(work, "add", "-f", "--", rel)
        git(work, "commit", "-q", "-m", rel)
        git(work, "push", "-q", "origin", f"HEAD:{RELEASE_BRANCH}", "HEAD:main")
        return git(work, "rev-parse", "HEAD")

    git(tmp_path, "init", "-q", "--bare", "-b", RELEASE_BRANCH, str(origin))
    git(work, "init", "-q", "-b", RELEASE_BRANCH)
    git(work, "remote", "add", "origin", str(origin))
    home = tmp_path / ".janitor"
    install = home / "hermes-agent"
    env = {**_env(tmp_path, home), "HERMES_REPO_URL": str(origin)}

    def stage(*extra: str) -> subprocess.CompletedProcess:
        return _decode(subprocess.run(
            [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-Stage",
             "repository", "-NonInteractive", "-Json", "-InstallDir", str(install), "-HermesHome", str(home), *extra],
            cwd=tmp_path, env=env, capture_output=True, timeout=900, check=False,
        ))

    return git, publish, install, stage


@pytest.mark.platforms("windows")
def test_a_repair_sets_aside_an_ignored_file_the_new_version_starts_tracking(tmp_path):
    """Twin of the install.sh test (Codex F10-52 #1)."""
    git, publish, install, stage = _ps_repair_fixture(tmp_path)
    publish(".gitignore", "secreto.env\n")
    assert last_json(stage().stdout)["ok"] is True
    (install / "secreto.env").write_text("CLAVE=del-usuario\n", encoding="utf-8")
    tip = publish("secreto.env", "CLAVE=del-proyecto\n")

    result = stage()

    assert last_json(result.stdout)["ok"] is True, result.stdout + result.stderr
    assert git(install, "rev-parse", "HEAD") == tip
    assert (install / "secreto.env").read_text(encoding="utf-8") == "CLAVE=del-proyecto\n"
    rescued = [p for p in (install / ".git" / "janitor-rescue").rglob("*")
               if p.is_file() and "CLAVE=del-usuario" in p.read_text(encoding="utf-8")]
    assert rescued and "secreto.env" in result.stdout


@pytest.mark.platforms("windows")
def test_a_repair_without_a_commit_never_takes_an_engine_ahead_of_stable_back(tmp_path):
    """Twin of the install.sh test (Codex F10-52 #3): no -Commit, HEAD already past origin/stable."""
    git, publish, install, stage = _ps_repair_fixture(tmp_path)
    publish("VERSION", "1")
    assert last_json(stage().stdout)["ok"] is True
    (install / "local.txt").write_text("x", encoding="utf-8")
    git(install, "add", "local.txt")
    git(install, "commit", "-q", "-m", "local")
    ahead = git(install, "rev-parse", "HEAD")

    result = stage()

    assert last_json(result.stdout)["ok"] is True, result.stdout + result.stderr
    assert git(install, "rev-parse", "HEAD") == ahead
    assert "no se baja de versi" in result.stdout


# --- every host: data invariants -------------------------------------------


def test_install_ps1_code_is_ascii_without_bom():
    """PS 5.1 reads a BOM-less .ps1 in the ANSI code page: one UTF-8 byte can decode
    into a stray quote and desync the parser. Spanish goes in as \\uXXXX. Upstream
    (v1.0) itself writes em-dashes in a few full-line comments, which the parser
    skips whole; any other line must be ASCII."""
    raw = INSTALL_PS1.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    offenders = [
        number
        for number, line in enumerate(raw.split(b"\n"), start=1)
        if any(byte >= 0x80 for byte in line) and not line.lstrip().startswith(b"#")
    ]
    assert not offenders, f"non-ASCII bytes outside full-line comments on line(s) {offenders}"


def test_default_branch_is_the_release_channel():
    """The app passes -Branch, but a bare run must install tagged versions only (F1-28)."""
    text = INSTALL_PS1.read_bytes().decode("utf-8")
    defaults = re.findall(r'^\s*\[string\]\$Branch\s*=\s*"([^"]*)"', text, flags=re.MULTILINE)
    assert defaults == [RELEASE_BRANCH], defaults


# --- Windows: the real script under Windows PowerShell 5.1 -------------------


def _powershell() -> str:
    exe = shutil.which("powershell")
    assert exe, "Windows installer tests require Windows PowerShell (powershell.exe)."
    return exe


def _env(profile: Path, home: Optional[Path] = None) -> dict:
    """The app's env: USERPROFILE is the test directory (so every default lands there) and
    HERMES_HOME, when given, names the home the way spawnPowerShell passes it. No other
    HERMES_* is inherited, except the PM store (HERMES_RUNTIME_DIR) the CI lane provisions,
    so a stage that needs the pinned git finds it instead of downloading it."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("HERMES_") or k == "HERMES_RUNTIME_DIR"}
    env["USERPROFILE"] = str(profile)
    if home is not None:
        env["HERMES_HOME"] = str(home)
    return env


def _decode(result: subprocess.CompletedProcess) -> subprocess.CompletedProcess:
    result.stdout = result.stdout.decode("utf-8", errors="replace")
    result.stderr = result.stderr.decode("utf-8", errors="replace")
    return result


def run_install_ps1(cwd: Path, home: Optional[Path], *args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    """``install.ps1`` as the app runs it; ``home`` also goes in as ``-HermesHome``."""
    extra = ["-HermesHome", str(home)] if home is not None else []
    return _decode(subprocess.run(
        [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), *args, *extra],
        cwd=cwd, env=_env(cwd, home), capture_output=True, timeout=timeout, check=False,
    ))


def _q(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _dot_source_run(cwd: Path, script: str, env: dict, *args: str) -> subprocess.CompletedProcess:
    """Load the installer's functions (its dot-source early return; ``args`` bind its
    parameters) and run ``script`` in the same session."""
    params = " ".join(args)
    return _decode(subprocess.run(
        [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", f". {_q(INSTALL_PS1)} {params}\n{script}"],
        cwd=cwd, env=env, capture_output=True, timeout=300, check=False,
    ))


def _dot_source(cwd: Path, script: str, env: dict, *args: str) -> dict:
    """:func:`_dot_source_run` for a ``script`` that ends by writing one JSON line."""
    result = _dot_source_run(cwd, script, env, *args)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads([line for line in result.stdout.splitlines() if line.strip()][-1])


def last_json(stdout: str) -> Optional[dict]:
    for line in reversed([l for l in stdout.splitlines() if l.strip()]):
        try:
            parsed = json.loads(line)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def legacy_home(tmp_path: Path) -> Path:
    home = tmp_path / ".janitor"
    (home / "janitor-core").mkdir(parents=True)
    return home


def assert_legacy_refusal(result: subprocess.CompletedProcess, stage: Optional[str]) -> None:
    """The {ok:false} frame the app reads carries the Spanish reason."""
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    frame = last_json(result.stdout)
    assert frame is not None, output
    assert frame["ok"] is False and frame["stage"] == stage, frame
    assert "janitor-core" in frame["reason"] and LEGACY_REASON in frame["reason"], frame


def assert_stage_failed(result: subprocess.CompletedProcess, stage: str, *phrases: str) -> None:
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    frame = last_json(result.stdout)
    assert frame is not None and frame["stage"] == stage and frame["ok"] is False, output
    for phrase in phrases:
        assert phrase in frame["reason"], frame


def _frame_lines(stdout: str) -> list[str]:
    return [line for line in stdout.splitlines() if line.startswith("{")]


@pytest.mark.platforms("windows")
def test_manifest_lists_upstream_stages_in_spanish_and_writes_nothing(tmp_path):
    home = tmp_path / ".janitor"
    install = tmp_path / "install"
    result = run_install_ps1(tmp_path, home, "-Manifest", "-InstallDir", str(install))
    assert result.returncode == 0, result.stdout + result.stderr
    stages = last_json(result.stdout)["stages"]
    assert [stage["name"] for stage in stages] == STAGES
    for stage in stages:
        assert "Hermes" not in stage["title"] and stage["title"].isascii(), stage
    assert {stage["name"]: stage["title"] for stage in stages}["repository"] == "Descargar Janitor"
    assert not home.exists() and not install.exists()


@pytest.mark.platforms("windows")
@pytest.mark.parametrize("stage", ["prerequisites", "repository", "python-deps", "config", "products", "complete"])
def test_every_stage_refuses_a_legacy_home(tmp_path, stage):
    home = legacy_home(tmp_path)
    install = tmp_path / "install"
    result = run_install_ps1(tmp_path, home, "-Stage", stage, "-NonInteractive", "-Json", "-InstallDir", str(install))
    assert_legacy_refusal(result, stage)
    assert all(line.isascii() for line in _frame_lines(result.stdout)), result.stdout
    assert not install.exists()
    assert [p.name for p in home.iterdir()] == ["janitor-core"]


@pytest.mark.platforms("windows")
def test_full_run_refuses_a_legacy_home(tmp_path):
    home = legacy_home(tmp_path)
    install = tmp_path / "install"
    result = run_install_ps1(tmp_path, home, "-NonInteractive", "-Json", "-InstallDir", str(install))
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    frame = last_json(result.stdout)
    assert frame is not None and frame["ok"] is False and LEGACY_REASON in frame["reason"], output
    assert not install.exists()
    assert [p.name for p in home.iterdir()] == ["janitor-core"]


@pytest.mark.platforms("windows")
@pytest.mark.parametrize("args", [("-Channel", "stable"), ("-Channel", "main"), ("-IncludeDesktop",)])
def test_upstream_channels_and_the_desktop_build_are_refused_before_any_write(tmp_path, args):
    home = tmp_path / ".janitor"
    install = tmp_path / "install"
    result = run_install_ps1(tmp_path, home, "-Stage", "repository", "-NonInteractive", "-Json",
                             "-InstallDir", str(install), *args)
    assert_stage_failed(result, "repository")
    assert "Hermes" not in last_json(result.stdout)["reason"]
    assert not home.exists() and not install.exists()


@pytest.mark.platforms("windows")
def test_defaults_install_the_fork_into_dot_janitor_without_optional_tools(tmp_path):
    """No flags, and an inherited HERMES_HOME (a Hermes install's) that must not win."""
    env = _env(tmp_path, tmp_path / "AppData" / "Local" / "hermes")
    report = "@{ branch = $Branch; home = $HermesHome; install = $InstallDir; https = $RepoUrl;" \
             " skipBrowser = [bool]$SkipBrowser; skipComputerUse = [bool]$SkipComputerUse } | ConvertTo-Json -Compress"
    got = _dot_source(tmp_path, report, env)
    expected_home = str(tmp_path).rstrip("\\") + "\\.janitor"
    assert got["branch"] == RELEASE_BRANCH
    assert got["home"].lower() == expected_home.lower(), got
    assert got["install"].lower() == (expected_home + "\\hermes-agent").lower(), got
    assert got["https"] == "https://github.com/reck74/Janitor-Agent.git"
    assert got["skipBrowser"] is True and got["skipComputerUse"] is True
    opted = _dot_source(tmp_path, report, env, "-WithBrowser", "-WithComputerUse")
    assert opted["skipBrowser"] is False and opted["skipComputerUse"] is False


@pytest.mark.platforms("windows")
def test_resolved_paths_ignore_an_inherited_hermes_home(tmp_path):
    """The real entry (-ShowResolvedPaths: side-effect free) resolves ~/.janitor, never
    the HERMES_HOME a Hermes install left in the environment."""
    result = _decode(subprocess.run(
        [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-ShowResolvedPaths"],
        cwd=tmp_path, env=_env(tmp_path, tmp_path / "AppData" / "Local" / "hermes"),
        capture_output=True, timeout=120, check=False,
    ))
    assert result.returncode == 0, result.stdout + result.stderr
    report = last_json(result.stdout)
    assert report["hermes_home"].lower() == (str(tmp_path).rstrip("\\") + "\\.janitor").lower(), report
    assert report["install_dir"].lower().endswith("\\.janitor\\hermes-agent"), report


@pytest.mark.platforms("windows")
def test_frames_and_messages_are_spanish_ascii_and_never_say_hermes(tmp_path):
    script = (
        "$m = @("
        "(ConvertTo-JanitorText 'Hermes Agent cloned'),"
        "(ConvertTo-JanitorText 'C:\\x exists and is not a Hermes git checkout. Move it aside, or install elsewhere with -InstallDir <path>.'),"
        "(ConvertTo-JanitorText 'Checking out abc123 (attempt 1 of 2)'),"
        "(ConvertTo-JanitorText 'Hermes Agent install complete (pinned abc123). Run: hermes'),"
        "(ConvertTo-JanitorText 'Ya traducido: C:\\x'))\n"
        "$frame = Emit-Frame $false 'setup' $true 'needs user input'\n"
        "@{ messages = $m; frame = $frame } | ConvertTo-Json -Compress"
    )
    got = _dot_source(tmp_path, script, _env(tmp_path))
    cloned, occupied, checkout, complete, spanish = got["messages"]
    assert cloned == "Janitor descargado"
    assert "no es una copia de Janitor" in occupied and "Hermes" not in occupied
    assert checkout == "Sacando abc123 (intento 1 de 2)"
    assert complete.endswith("Ejecuta: janitor") and "Hermes" not in complete
    assert spanish == "Ya traducido: C:\\x"  # text the table does not list passes through untouched
    assert got["frame"].isascii(), got["frame"]
    assert json.loads(got["frame"]) == {"ok": False, "stage": "setup", "skipped": True,
                                        "reason": "necesita respuestas tuyas; se hace después"}


@pytest.mark.platforms("windows")
def test_origin_check_accepts_only_the_fork(tmp_path):
    urls = {
        "https://github.com/reck74/Janitor-Agent.git": True,
        "https://github.com/reck74/janitor-agent": True,
        "git@github.com:reck74/Janitor-Agent.git": True,
        "ssh://git@github.com/reck74/Janitor-Agent.git": True,
        "HTTPS://GITHUB.COM/RECK74/JANITOR-AGENT/": True,
        "https://github.com/NousResearch/hermes-agent.git": False,
        "https://github.com/someone/reck74-janitor-agent.git": False,
        "https://evil.example/github.com/reck74/janitor-agent": False,
        "": False,
    }
    script = "@(" + ", ".join(_q(u) for u in urls) + ") | ForEach-Object {"
    script += " if (Test-JanitorOrigin $_) { 'Y' } else { 'N' } } | Out-String | ForEach-Object {"
    script += " @{ got = ($_ -replace '\\s', '') } | ConvertTo-Json -Compress }"
    got = _dot_source(tmp_path, script, _env(tmp_path))
    assert got["got"] == "".join("Y" if ok else "N" for ok in urls.values()), got


@pytest.mark.platforms("windows")
def test_home_bin_is_dropped_from_a_path_value(tmp_path):
    """The home's bin (upstream's hermes.exe lives there) leaves the PATH in any spelling;
    every other entry stays, in order; a PATH without it is reported as unchanged."""
    home_bin = str(tmp_path / ".janitor" / "bin")
    cases = {
        f"C:\\a;{home_bin};C:\\b": "C:\\a;C:\\b",
        f"{home_bin.upper()}\\;C:\\a": "C:\\a",
        "%USERPROFILE%\\.janitor\\bin;C:\\a": "C:\\a",
        "C:\\a;C:\\b": None,
    }
    script = "@(" + ", ".join(f"(Get-JanitorPathWithout {_q(value)} {_q(home_bin)})" for value in cases) + ")"
    script += " | ForEach-Object { if ($null -eq $_) { '<none>' } else { $_ } } | ConvertTo-Json -Compress"
    got = _dot_source(tmp_path, script, _env(tmp_path))
    assert got == [expected if expected is not None else "<none>" for expected in cases.values()], got


def commit_engine_environment(home: Path) -> Path:
    """What the ``venv`` stage leaves for the later stages: pm's record, under ``home``, of a
    dependency environment for this checkout (``installs/<key>/facts.json`` naming a generation
    under ``environments/``). Here the generation is a bare venv on this interpreter's base
    Python that sees this test environment's packages through a ``.pth``: the stage then runs
    the real seed, offline, through ``pm.environments.project_python`` as it does for a user."""
    import sysconfig
    import venv

    from pm.environments import install_key

    state = home / "installs" / install_key(REPO_ROOT)
    generation = state / "environments" / "gen-test"
    venv.EnvBuilder(with_pip=False).create(generation)
    site = Path(sysconfig.get_path("purelib", vars={"base": str(generation), "platbase": str(generation)}))
    (site / "_janitor_test_environment.pth").write_text(sysconfig.get_path("purelib") + "\n", encoding="utf-8")
    (state / "facts.json").write_text(
        json.dumps({"packages": {"venv": {"environment": str(generation)}}}), encoding="utf-8")
    return generation


def run_config_stage(tmp_path: Path, home_setup=None) -> tuple[subprocess.CompletedProcess, Path]:
    """The config stage on a fresh home, offline: the installer's functions are loaded and
    the stage runs with this checkout as the engine and this interpreter as the bootstrap
    Python (what ``Get-BootstrapPython`` would have staged); the checkout is only read.
    ``home_setup(home)`` prepares the home first. The result frame is the app's."""
    home = tmp_path / ".janitor"
    if home_setup is not None:
        home_setup(home)
    commit_engine_environment(home)
    script = (
        f"$HermesHome = {_q(home)}; $InstallDir = {_q(REPO_ROOT)}; $env:HERMES_HOME = $HermesHome\n"
        f"$script:BootstrapPython = {_q(sys.executable)}\n"
        "try { Invoke-StageByName config; Emit-Frame $true 'config' $false; exit 0 }\n"
        "catch { Write-Err \"$_\"; Emit-Frame $false 'config' $false \"$_\"; exit 1 }"
    )
    return _dot_source_run(tmp_path, script, _env(tmp_path)), home


@pytest.mark.platforms("windows")
def test_config_stage_seeds_a_janitor_home_without_upstream_skills(tmp_path):
    result, home = run_config_stage(tmp_path)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert last_json(result.stdout) == {"ok": True, "stage": "config", "skipped": False}, output
    config = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert "janitor" in config["plugins"]["enabled"], config
    assert config["cli"]["expose_on_path"] is False, config
    soul = (home / "SOUL.md").read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    assert soul == (ASSETS_ROOT / "SOUL.md").read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    assert (home / ".no-bundled-skills").is_file()
    assert not any((home / "skills").iterdir()), "upstream's bundled skills must not be synced"


@pytest.mark.platforms("windows")
def test_config_stage_fails_without_the_engine_before_writing(tmp_path):
    """No checkout yet: the stage says so, downloads nothing and leaves no home behind."""
    home = tmp_path / ".janitor"
    result = run_install_ps1(tmp_path, home, "-Stage", "config", "-NonInteractive", "-Json",
                             "-InstallDir", str(tmp_path / "install"))
    assert_stage_failed(result, "config", "motor de Janitor", "lock.json")
    assert not home.exists()


@pytest.mark.platforms("windows")
def test_config_stage_fails_when_the_seed_fails(tmp_path):
    """A file where the seed needs the skins directory makes janitor.seed exit non-zero."""
    def block_skins(home: Path) -> None:
        home.mkdir(parents=True)
        (home / "skins").write_text("not a directory", encoding="utf-8")

    result, _home = run_config_stage(tmp_path, block_skins)
    assert_stage_failed(result, "config", "janitor.seed")


@pytest.mark.platforms("windows")
def test_products_stage_fails_without_the_engine_before_writing(tmp_path):
    home = tmp_path / ".janitor"
    result = run_install_ps1(tmp_path, home, "-Stage", "products", "-NonInteractive", "-Json",
                             "-InstallDir", str(tmp_path / "install"))
    assert_stage_failed(result, "products", "motor de Janitor")
    assert not home.exists() and not (tmp_path / ".local").exists()


@pytest.mark.platforms("windows")
def test_setup_stage_touches_nothing(tmp_path):
    """No upstream wizard: the provider is picked in the app."""
    home = tmp_path / ".janitor"
    setup = run_install_ps1(tmp_path, home, "-Stage", "setup", "-NonInteractive", "-Json")
    assert setup.returncode == 0 and last_json(setup.stdout)["skipped"] is True, setup.stdout + setup.stderr
    assert not home.exists()


# Gateway (D5, F10-49): the stage's only way out is Invoke-JanitorGatewayCommand, replaced
# here by a recorder, so no `janitor.exe` and no Task Scheduler call ever runs.
_PS_INSTALL = "install --if-missing --start-on-login --no-start-now"


def _ps_gateway_stage(tmp_path: Path, *params: str, status: str = "", install_code: int = 0) -> dict:
    script = (
        "$script:calls = @()\n"
        "function Invoke-JanitorGatewayCommand([string[]]$GatewayArgs) {\n"
        "    $script:calls += ($GatewayArgs -join ' ')\n"
        f"    if ($GatewayArgs[0] -eq 'service-status') {{ return @{{ Code = 0; Output = {_q(status)} }} }}\n"
        f"    return @{{ Code = {install_code}; Output = '' }}\n"
        "}\n"
        "$script:StageReason = ''\n"
        "Stage-Gateway *> $null\n"
        "$needs = ($Stages | Where-Object { $_.name -eq 'gateway' }).needs_user_input\n"
        "[pscustomobject]@{ calls = @($script:calls); reason = \"$script:StageReason\"; needs = [bool]$needs }"
        " | ConvertTo-Json -Compress\n"
    )
    return _dot_source(tmp_path, script, _env(tmp_path, tmp_path / ".janitor"), *params)


@pytest.mark.platforms("windows")
def test_gateway_stage_installs_the_login_service_by_default(tmp_path):
    out = _ps_gateway_stage(tmp_path, status='{"choice":"install","enabled":true,"installed":true}')
    assert out["calls"] == [_PS_INSTALL, "service-status --json"], out
    assert out["reason"] == "" and out["needs"] is False, out


@pytest.mark.platforms("windows")
def test_gateway_stage_records_a_refusal_and_installs_nothing(tmp_path):
    out = _ps_gateway_stage(tmp_path, "-NoGatewayService")
    assert out["calls"] == ["install --decline"], out


@pytest.mark.platforms("windows")
def test_gateway_stage_honours_a_refusal_saved_earlier(tmp_path):
    out = _ps_gateway_stage(tmp_path, status='{"choice":"decline","enabled":false,"installed":false}')
    assert out["calls"] == [_PS_INSTALL, "service-status --json"] and out["reason"] == "", out


@pytest.mark.platforms("windows")
@pytest.mark.parametrize("install_code", [0, 1])
def test_a_service_that_does_not_turn_on_is_a_warning_not_a_failed_install(tmp_path, install_code):
    out = _ps_gateway_stage(tmp_path, status='{"choice":null,"enabled":false}', install_code=install_code)
    assert out["reason"] == "servicio en segundo plano no activado", out
    assert out["calls"] == ([_PS_INSTALL, "service-status --json"] if install_code == 0 else [_PS_INSTALL]), out


@pytest.mark.platforms("windows")
def test_the_desktop_stage_is_refused(tmp_path):
    home = tmp_path / ".janitor"
    result = run_install_ps1(tmp_path, home, "-Stage", "desktop", "-NonInteractive", "-Json",
                             "-InstallDir", str(tmp_path / "install"))
    assert_stage_failed(result, "desktop", "se instala aparte")
    assert not home.exists()


@pytest.mark.platforms("windows")
def test_repository_stage_refuses_a_checkout_of_another_repo(tmp_path):
    """An existing checkout whose origin is not the fork is never stashed, fetched or reset."""
    install = tmp_path / "install"
    install.mkdir()

    def git(*args: str) -> str:
        return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=install,
                              check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q", "-b", "main")
    (install / "README.md").write_text("hermes\n", encoding="utf-8")
    git("add", "README.md")
    git("commit", "-q", "-m", "init")
    git("remote", "add", "origin", "https://github.com/NousResearch/hermes-agent.git")
    (install / "local-edit.txt").write_text("mine\n", encoding="utf-8")
    head = git("rev-parse", "HEAD")

    result = run_install_ps1(tmp_path, tmp_path / ".janitor", "-Stage", "repository", "-NonInteractive", "-Json",
                             "-InstallDir", str(install), timeout=900)
    assert_stage_failed(result, "repository", "reck74/Janitor-Agent", "NousResearch/hermes-agent")
    assert git("rev-parse", "HEAD") == head
    assert git("stash", "list") == ""
    assert (install / "local-edit.txt").is_file()


@pytest.mark.platforms("windows")
def test_a_repair_never_takes_an_engine_that_is_ahead_back_to_the_signed_commit(tmp_path):
    """Owner decision 2026-12-14 (twin of the install.sh test): the engine updated past the
    app's commit; a repair signed at the older commit keeps the newer engine, on the branch,
    with the user's uncommitted work in place, and the receipt names the commit it is at."""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    work.mkdir()

    def git(cwd: Path, *args: str) -> str:
        return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=cwd,
                              check=True, capture_output=True, text=True).stdout.strip()

    def release(name: str) -> str:
        (work / "VERSION").write_text(name, encoding="utf-8")
        git(work, "add", "VERSION")
        git(work, "commit", "-q", "-m", name)
        git(work, "push", "-q", "origin", f"HEAD:{RELEASE_BRANCH}")
        return git(work, "rev-parse", "HEAD")

    git(tmp_path, "init", "-q", "--bare", "-b", RELEASE_BRANCH, str(origin))
    git(work, "init", "-q", "-b", RELEASE_BRANCH)
    git(work, "remote", "add", "origin", str(origin))
    signed = release("1")
    home = tmp_path / ".janitor"
    install = home / "hermes-agent"
    env = {**_env(tmp_path, home), "HERMES_REPO_URL": str(origin)}

    def stage(name: str) -> subprocess.CompletedProcess:
        return _decode(subprocess.run(
            [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1), "-Stage", name,
             "-NonInteractive", "-Json", "-InstallDir", str(install), "-HermesHome", str(home), "-Commit", signed],
            cwd=tmp_path, env=env, capture_output=True, timeout=900, check=False,
        ))

    def ok(result: subprocess.CompletedProcess, name: str) -> None:
        assert result.returncode == 0, result.stdout + result.stderr
        assert last_json(result.stdout) == {"ok": True, "stage": name, "skipped": False}, result.stdout

    ok(stage("repository"), "repository")
    newer = release("2")
    release("3")
    git(install, "fetch", "-q", "origin")
    git(install, "merge", "-q", "--ff-only", newer)  # what `janitor update --commit <newer>` leaves
    (install / "VERSION").write_text("cambio local\n", encoding="utf-8")

    repaired = stage("repository")

    ok(repaired, "repository")
    assert git(install, "rev-parse", "HEAD") == newer
    assert git(install, "symbolic-ref", "-q", "HEAD") == f"refs/heads/{RELEASE_BRANCH}"
    assert (install / "VERSION").read_text(encoding="utf-8") == "cambio local\n"
    assert git(install, "stash", "list") == ""
    assert "no se baja de versi" in repaired.stdout
    ok(stage("complete"), "complete")
    receipt = json.loads((install / ".hermes-bootstrap-complete").read_text(encoding="utf-8-sig"))
    assert receipt["pinnedCommit"] == newer
