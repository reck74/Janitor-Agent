"""The desktop app's Windows update hand-off (touchpoint ``desktop-update-windows``, F6-06).

``scripts/desktop-update/windows.ps1`` (with the fork-only ``janitor-app.ps1`` it
dot-sources) must drive ``janitor update`` (directive 13), never upstream's
``hermes_cli.main update``. On the Windows lane of ``janitor-ci.yml``
(``os-compat``) the real script runs with Windows PowerShell 5.1 against a fake
PM install: ``.hermes\\bin\\hermes.exe`` answers ``--print-runtime-command``
with a compiled recorder standing in for Python, and the argv that recorder
receives is parsed by the REAL Janitor parser
(``janitor.update_core.parse_update_args``), so a flag that parser rejects
(exit 2) fails here. The recorder leaves the engine's result files the way
``janitor/update_core.py`` does with ``--gateway``. Nothing is pulled or
installed. The tests without a platform marker check, on every host, what can
be checked without PowerShell.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

import pytest

from janitor.home import REPO_ROOT
from janitor.update_core import parse_update_args

WINDOWS_PS1 = REPO_ROOT / "scripts" / "desktop-update" / "windows.ps1"
_SEP = "\x1f"

_FAKE_PYTHON = r'''
using System;
using System.IO;

public static class FakePython {
    public static int Main(string[] args) {
        if (args.Length >= 3 && args[0] == "--print-runtime-command") {
            // The PM launcher's answer (runtime.ps1): this recorder runs the module.
            string python = Environment.GetEnvironmentVariable("JANITOR_FAKE_PYTHON").Replace("\\", "\\\\");
            Console.WriteLine("[\"" + python + "\", \"-m\", \"" + args[2] + "\"]");
            return 0;
        }
        File.AppendAllText(Environment.GetEnvironmentVariable("JANITOR_FAKE_PY_LOG"),
            string.Join("\u001f", args) + Environment.NewLine);
        if (Array.IndexOf(args, "--help") >= 0) {
            Console.WriteLine("--keep-stash");
            return 0;
        }
        if (args.Length < 3 || args[2] != "update") return 0;
        string raw = Environment.GetEnvironmentVariable("JANITOR_FAKE_UPDATE_EXIT");
        int code = string.IsNullOrEmpty(raw) ? 0 : int.Parse(raw);
        string home = Environment.GetEnvironmentVariable("JANITOR_FAKE_HOME");
        bool gateway = Array.IndexOf(args, "--gateway") >= 0;
        if (gateway && Environment.GetEnvironmentVariable("JANITOR_FAKE_COMMITTED") == "1")
            File.WriteAllText(Path.Combine(home, ".update_engine_committed"), "{\"commit\": \"x\"}");
        if (Environment.GetEnvironmentVariable("JANITOR_FAKE_CRASH") == "1") return code;
        if (gateway && code != 2) File.WriteAllText(Path.Combine(home, ".update_exit_code"), code.ToString());
        return code;
    }
}
'''


# --- every host: data invariant ---------------------------------------------


def test_windows_ps1_parses_the_same_in_ps51():
    """No BOM, and non-ASCII only inside full-line comments (upstream's own
    comments): PS 5.1 reads the file in the ANSI code page, where a UTF-8 byte in
    code or a string can become a stray quote."""
    raw = WINDOWS_PS1.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    offenders = [
        number
        for number, line in enumerate(raw.split(b"\n"), 1)
        if any(byte >= 0x80 for byte in line) and not line.lstrip().startswith(b"#")
    ]
    assert not offenders, f"non-ASCII outside comments on line(s) {offenders}"


# --- Windows: the real hand-off under Windows PowerShell 5.1 ------------------


def _powershell() -> str:
    exe = shutil.which("powershell")
    assert exe, "Windows updater tests require Windows PowerShell (powershell.exe)."
    return exe


def _compile_fake_python(output: Path) -> None:
    source = output.with_suffix(".cs")
    source.write_text(_FAKE_PYTHON, encoding="utf-8")
    script = output.with_name("compile-fake-python.ps1")
    script.write_text(
        "param([string]$Source, [string]$Output)\n"
        "Add-Type -Path $Source -OutputAssembly $Output -OutputType ConsoleApplication\n",
        encoding="utf-8",
    )
    subprocess.run(
        [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
         "-Source", str(source), "-Output", str(output)],
        check=True, capture_output=True, timeout=120,
    )


def run_windows_handoff(
    tmp_path: Path, *extra: str, update_exit: int = 0, branch: Optional[str] = "stable", env_extra: Optional[dict] = None
) -> dict:
    """Run the hand-off on a fake Janitor PM checkout (``pm``, ``.hermes\\bin\\hermes.exe``,
    ``janitor\\cli.py``); return its exit, result file and the argv the engine saw.
    ``branch=None`` omits -Branch."""
    home = tmp_path / "home"
    checkout = home / "hermes-agent"
    bin_dir = checkout / ".hermes" / "bin"
    bin_dir.mkdir(parents=True)
    (checkout / "pm").mkdir()
    (checkout / "janitor").mkdir()
    (checkout / "janitor" / "cli.py").write_text("", encoding="utf-8")
    fake = tmp_path / "fake" / "python.exe"
    fake.parent.mkdir()
    _compile_fake_python(fake)
    shutil.copyfile(fake, bin_dir / "hermes.exe")
    log = tmp_path / "argv.log"

    env = {k: v for k, v in os.environ.items() if not k.startswith("HERMES_")}
    env.update({
        "JANITOR_FAKE_PY_LOG": str(log), "JANITOR_FAKE_UPDATE_EXIT": str(update_exit),
        "JANITOR_FAKE_PYTHON": str(fake), "JANITOR_FAKE_HOME": str(home), **(env_extra or {}),
    })
    proc = subprocess.run(
        [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(WINDOWS_PS1),
         "-InstallRoot", str(checkout), *(["-Branch", branch] if branch else []), "-NoUi", *extra],
        cwd=tmp_path, env=env, capture_output=True, timeout=180, check=False,
    )
    output = proc.stdout.decode("utf-8", errors="replace") + proc.stderr.decode("utf-8", errors="replace")
    result_file = home / ".hermes-update-result.json"
    assert result_file.is_file(), output
    calls = [line.split(_SEP) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    return {
        "code": proc.returncode,
        "output": output,
        "result": json.loads(result_file.read_text(encoding="utf-8")),
        "calls": calls,
    }


def update_calls(seen: dict) -> list:
    return [call for call in seen["calls"] if call[:3] == ["-m", "janitor.cli", "update"]]


@pytest.mark.platforms("windows")
def test_handoff_runs_janitor_update_with_flags_its_parser_accepts(tmp_path):
    seen = run_windows_handoff(tmp_path)
    assert seen["code"] == 0, seen["output"]
    assert not any("hermes_cli.main" in call for call in seen["calls"]), seen["calls"]
    assert not any("--force" in call or "-c" in call for call in seen["calls"]), seen["calls"]
    (update,) = update_calls(seen)
    args = parse_update_args(update[3:])
    assert args.yes and args.gateway and args.keep_stash and args.branch == "stable", update
    # Gateways come back through the launcher, after the update.
    assert seen["calls"][-1] == ["-m", "janitor.cli", "gateway", "start", "--all"], seen["calls"]
    assert seen["result"]["ok"] is True and seen["result"]["exit_code"] == 0, seen["result"]
    assert seen["result"]["message"] == "Actualización completa.", seen["result"]


@pytest.mark.platforms("windows")
def test_remote_served_desktop_updates_without_gateway(tmp_path):
    seen = run_windows_handoff(tmp_path, "-NoGateway")
    assert seen["code"] == 0, seen["output"]
    (update,) = update_calls(seen)
    args = parse_update_args(update[3:])
    # No --gateway, and the gateways already running are left alone too.
    assert args.gateway is False and args.no_gateway_restart is True, update
    assert not any("gateway" in call[2:3] for call in seen["calls"]), seen["calls"]


@pytest.mark.platforms("windows")
def test_lock_refusal_reads_as_another_update_in_progress(tmp_path):
    """Exit 2 from `janitor update` = another live update holds the lock: no retry, own message."""
    seen = run_windows_handoff(tmp_path, update_exit=2)
    assert seen["code"] == 2, seen["output"]
    assert len(update_calls(seen)) == 1, seen["calls"]
    result = seen["result"]
    assert result["ok"] is False and result["exit_code"] == 2, result
    assert "otra actualización de Janitor en curso" in result["message"], result


@pytest.mark.platforms("windows")
def test_a_branch_other_than_the_channel_is_never_forwarded(tmp_path):
    """Owner decision 2026-12-17 (twin of the POSIX test): -Branch main is not passed on."""
    seen = run_windows_handoff(tmp_path, branch="main")
    assert seen["code"] == 0, seen["output"]
    (update,) = update_calls(seen)
    assert "--branch" not in update, update


@pytest.mark.platforms("windows")
def test_without_branch_the_engine_follows_its_channel(tmp_path):
    """The parameter's "main" default is upstream's: without -Branch no --branch is passed."""
    seen = run_windows_handoff(tmp_path, branch=None)
    assert seen["code"] == 0, seen["output"]
    (update,) = update_calls(seen)
    args = parse_update_args(update[3:])
    assert "--branch" not in update and args.branch is None, update


@pytest.mark.platforms("windows")
def test_a_signed_delivery_pins_the_engine_commit(tmp_path):
    sha = "a" * 40
    seen = run_windows_handoff(tmp_path, "-TargetCommit", sha)
    assert seen["code"] == 0, seen["output"]
    (update,) = update_calls(seen)
    assert parse_update_args(update[3:]).commit == sha, update


@pytest.mark.platforms("windows")
def test_a_malformed_commit_is_refused_before_anything_runs(tmp_path):
    with pytest.raises(AssertionError):  # exits 64 before it owns a result file
        run_windows_handoff(tmp_path, "-TargetCommit", "main")


@pytest.mark.platforms("windows")
def test_upstream_channels_never_reach_janitor_update(tmp_path):
    seen = run_windows_handoff(tmp_path, "-Channel", "stable", branch=None)
    assert seen["code"] == 0, seen["output"]
    (update,) = update_calls(seen)
    assert "--channel" not in update and "--branch" not in update, update


@pytest.mark.platforms("windows")
def test_a_failure_after_the_commit_point_is_an_error_that_names_the_new_version(tmp_path):
    seen = run_windows_handoff(tmp_path, update_exit=1, env_extra={"JANITOR_FAKE_COMMITTED": "1"})
    result = seen["result"]
    assert seen["code"] == 1 and result["ok"] is False, result
    assert "ya está en la versión nueva" in result["message"] and "janitor update" in result["message"], result


@pytest.mark.platforms("windows")
def test_an_engine_that_dies_before_its_end_is_told_apart_from_a_failure(tmp_path):
    seen = run_windows_handoff(tmp_path, update_exit=137, env_extra={"JANITOR_FAKE_CRASH": "1"})
    assert "se cortó antes de terminar" in seen["result"]["message"], seen["result"]


# --- every host: what can be checked without PowerShell -----------------------

JANITOR_APP_PS1 = WINDOWS_PS1.with_name("janitor-app.ps1")


def test_janitor_app_ps1_is_ascii_crlf_without_bom():
    """PS 5.1 reads a BOM-less script in the ANSI code page: the fork's file is pure ASCII."""
    raw = JANITOR_APP_PS1.read_bytes()
    assert raw.isascii(), "non-ASCII byte in janitor-app.ps1"
    assert b"\n" not in raw.replace(b"\r\n", b""), "LF without CR in janitor-app.ps1"


def test_the_relay_loads_the_janitor_half_and_never_names_upstreams_update():
    relay = WINDOWS_PS1.read_text(encoding="utf-8")
    assert ". (Join-Path $PSScriptRoot 'janitor-app.ps1')" in relay
    code = [line for line in JANITOR_APP_PS1.read_text(encoding="ascii").splitlines() if not line.lstrip().startswith("#")]
    assert not [line for line in code if "hermes_cli.main" in line or "hermes update" in line], code


def test_every_flag_the_janitor_half_can_pass_is_accepted_by_janitor_update():
    """The flags Get-JanitorUpdateArgs builds, all at once, through the real parser."""
    import re

    body = JANITOR_APP_PS1.read_text(encoding="ascii").split("function Get-JanitorUpdateArgs", 1)[1]
    body = body.split("\nfunction ", 1)[0]
    flags = re.findall(r"'(--[a-z-]+)'", body)
    assert set(flags) == {"--yes", "--gateway", "--keep-stash", "--branch", "--commit", "--no-gateway-restart"}, flags
    values = {"--branch": ["stable"], "--commit": ["b" * 40]}
    argv = [part for flag in flags for part in [flag, *values.get(flag, [])]]
    args = parse_update_args(argv)
    assert args.yes and args.gateway and args.keep_stash and args.no_gateway_restart, args
    assert args.branch == "stable" and args.commit == "b" * 40, args
