"""``janitor/update_child.py``: the update steps that run the engine's own code.

Each step is called with upstream's modules replaced by small fakes registered in
``sys.modules`` (the step imports them by name), so the contract with the parent is
checked without installing anything. One test launches the child as the parent
does (``-I -S`` from a checkout) to prove the request/result file protocol.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

import janitor.update_child as uc

REPO = Path(uc.__file__).resolve().parent.parent


def _module(monkeypatch, name: str, **attrs) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    monkeypatch.setitem(sys.modules, name, module)
    return module


@pytest.fixture(autouse=True)
def _no_lock_join(monkeypatch):
    monkeypatch.setattr(uc, "_join_checkout_lock", lambda root: None)


# -- config migration ------------------------------------------------------


def test_a_current_config_is_left_alone():
    calls = []
    assert uc.config_migration(lambda: (5, 5), lambda: calls.append(1)) == []
    assert calls == []


def test_a_config_newer_than_the_engine_is_left_alone():
    calls = []
    assert uc.config_migration(lambda: (9, 5), lambda: calls.append(1)) == []
    assert calls == []


def test_an_unreadable_version_is_never_migrated():
    calls = []

    def broken():
        raise ValueError("yaml roto")

    warnings = uc.config_migration(broken, lambda: calls.append(1))
    assert calls == [] and "yaml roto" in warnings[0]


def test_a_migration_that_reaches_the_latest_version_succeeds():
    state = {"v": 3}

    def migrate():
        state["v"] = 5
        return {"warnings": []}

    assert uc.config_migration(lambda: (state["v"], 5), migrate) == []


def test_a_migration_left_behind_without_a_known_reason_fails():
    with pytest.raises(uc.StepFailed) as exc:
        uc.config_migration(lambda: (3, 5), lambda: {"warnings": []})
    assert exc.value.failed_step == "config_migration"


def test_a_config_below_the_support_floor_is_reported_not_failed():
    warning = "Config version 1 predates version 2 and will no longer be auto-migrated"
    assert uc.config_migration(lambda: (1, 5), lambda: {"warnings": [warning]}) == [warning]


def test_a_migration_reporting_a_failed_step_fails():
    with pytest.raises(uc.StepFailed):
        uc.config_migration(lambda: (3, 5), lambda: {"failed_step": "v4", "warnings": []})


def test_upstreams_due_check_decides_whether_to_migrate():
    calls = []
    uc.config_migration(lambda: (5, 5), lambda: calls.append(1) or {}, due=lambda cur, lat: False)
    assert calls == []


# -- sync --------------------------------------------------------------------


def _fake_pm(monkeypatch, *, sync_error=None, current=True):
    seen = {}

    def sync_venv(extras=None, **kwargs):
        seen["sync"] = (extras, kwargs)
        if sync_error:
            raise sync_error

    _module(monkeypatch, "pm", sync_venv=sync_venv, venv_is_current=lambda **kw: current)
    _module(monkeypatch, "pm.client", ensure_tools_for_sync=lambda: seen.setdefault("tools", True))
    _module(monkeypatch, "pm.extras", first_generation_selection=lambda root: ["all"])
    _module(monkeypatch, "hermes_cli.venv_sync",
            record_failed_sync=lambda root: seen.setdefault("failed", root))
    monkeypatch.setattr(uc, "_launch_facts", lambda root: {"selection": "gen", "python": "py", "env": {}})
    return seen


def test_sync_never_evicts_plugins_and_reports_the_new_launch_facts(monkeypatch, tmp_path):
    seen = _fake_pm(monkeypatch)

    result = uc.step_sync(tmp_path, {})

    extras, kwargs = seen["sync"]
    assert extras == ["all"] and kwargs["explicit"] is True and kwargs["project_root"] == tmp_path
    assert kwargs["evict_incompatible_plugins"] is False
    assert seen["tools"] and result == {"ok": True, "selection": "gen", "python": "py", "env": {}}


def test_a_failed_sync_is_recorded_and_named(monkeypatch, tmp_path):
    seen = _fake_pm(monkeypatch, sync_error=RuntimeError("sin red"))

    with pytest.raises(uc.StepFailed) as exc:
        uc.step_sync(tmp_path, {})

    assert exc.value.failed_step == "python_deps" and seen["failed"] == tmp_path


def test_a_sync_that_leaves_stale_dependencies_fails(monkeypatch, tmp_path):
    _fake_pm(monkeypatch, current=False)

    with pytest.raises(uc.StepFailed):
        uc.step_sync(tmp_path, {})


# -- prepare -------------------------------------------------------------------


def _fake_pause(monkeypatch, *, refused=None, windows=None):
    seen = {}
    token = {"platform": "posix", "resume_needed": True,
             "posix_units": [{"pid": 9, "home": "/h", "unit": "hermes-gateway.service"}]}
    _module(monkeypatch, "hermes_cli.update_cmd_posix_pause",
            arm_pause=lambda **kw: seen.setdefault("arm", kw) and token,
            pause_at_commit_point=lambda: seen.setdefault("paused", True) and refused)
    _module(monkeypatch, "hermes_cli.update_cmd_windows", _pause_windows_gateways_for_update=lambda: windows)
    return seen


def test_prepare_pauses_and_returns_what_resume_needs(monkeypatch, tmp_path):
    seen = _fake_pause(monkeypatch)

    result = uc.step_prepare(tmp_path, {"pause": True, "backup_args": None})

    assert seen["arm"] == {"no_gateway_restart": False} and seen["paused"]
    assert result["token"]["platform"] == "posix"
    assert result["paused"] == [{"pid": 9, "home": "/h", "unit": "hermes-gateway.service", "scope": None}]


def test_a_refused_pause_stops_the_update_but_returns_the_token(monkeypatch, tmp_path):
    _fake_pause(monkeypatch, refused="no")

    result = uc.step_prepare(tmp_path, {"pause": True, "backup_args": None})

    assert result["ok"] is False and result["failed_step"] == "gateway_pause"
    assert result["token"]["platform"] == "posix" and result["paused"]


def test_a_pause_that_raises_after_arming_still_returns_the_token(monkeypatch, tmp_path):
    """Review F10-52 #8: a stop half done must reach the parent, which resumes it."""
    _fake_pause(monkeypatch)

    def stop_then_crash():
        token = sys.modules["hermes_cli.update_cmd_posix_pause"].arm_pause(no_gateway_restart=False)
        token["posix_units"].append({"pid": 10, "home": "/h2", "unit": "hermes-gateway-2.service"})
        raise RuntimeError("systemctl desapareció")

    sys.modules["hermes_cli.update_cmd_posix_pause"].pause_at_commit_point = stop_then_crash

    result = uc.step_prepare(tmp_path, {"pause": True, "backup_args": None})

    assert result["ok"] is False and result["failed_step"] != "gateway_pause"
    assert "systemctl desapareció" in result["error"]
    assert [entry["pid"] for entry in result["paused"]] == [9, 10]


def test_prepare_without_pause_touches_no_gateway(monkeypatch, tmp_path):
    seen = _fake_pause(monkeypatch)
    backups = []
    _module(monkeypatch, "hermes_cli.update_cmd_maint", _run_pre_update_backup=lambda args: backups.append(args))

    uc.step_prepare(tmp_path, {"pause": False, "backup_args": {"backup": True, "no_backup": False}})

    assert seen == {}
    assert backups[0].backup is True and backups[0].no_backup is False


# -- finish ------------------------------------------------------------------


def _fake_finish(monkeypatch, *, products_error=None, command="unchanged"):
    seen = {"stamp": False}

    class ProductBuildError(Exception):
        def __init__(self, failures):
            super().__init__("x")
            self.failures = failures

    def build(root, *, desktop, after_dependencies=None):
        seen["desktop"] = desktop
        if products_error:
            raise ProductBuildError(products_error)

    _module(monkeypatch, "hermes_cli._launchers",
            ensure_install_launchers=lambda root, out: seen.setdefault("launchers", (root, out)))
    _module(monkeypatch, "hermes_cli.source_build", ProductBuildError=ProductBuildError,
            build_update_products=build)
    _module(monkeypatch, "hermes_cli.source_stamp",
            write_source_stamp=lambda root: seen.update(stamp=True) or {"commit": "x"})
    _module(monkeypatch, "hermes_cli.venv_sync",
            collect_superseded_generations=lambda root: None,
            clear_completion=lambda root: seen.setdefault("cleared", True))
    monkeypatch.setattr("janitor.seed.ensure_command_link",
                        lambda link_dir, root: seen.setdefault("command", (link_dir, root)) and command)
    monkeypatch.setattr(uc, "_migrate_configs", list)
    monkeypatch.setattr(uc, "_reapply_skill_catalog", list)
    return seen


def test_finish_keeps_launchers_inside_the_checkout_and_stamps_last(monkeypatch, tmp_path):
    seen = _fake_finish(monkeypatch)

    result = uc.step_finish(tmp_path, {})

    assert result["ok"] is True
    assert seen["launchers"] == (tmp_path, tmp_path / ".hermes" / "bin")  # nothing reaches the PATH
    assert seen["desktop"] is False and seen["stamp"] and seen["cleared"]
    # The janitor command, with the helper the installer uses: a Python repin reaches it.
    assert seen["command"] == (Path.home() / ".local" / "bin", tmp_path)


def test_a_janitor_command_left_alone_is_a_warning_not_a_failure(monkeypatch, tmp_path):
    _fake_finish(monkeypatch, command="kept: /x/janitor no lo publicó Janitor")

    result = uc.step_finish(tmp_path, {})

    assert result["ok"] is True
    assert result["warnings"] == ["no se publicó el comando janitor (/x/janitor no lo publicó Janitor)"]


def test_a_failed_product_is_named_and_the_version_is_not_stamped(monkeypatch, tmp_path):
    seen = _fake_finish(monkeypatch, products_error=[("tui", RuntimeError("npm"))])

    result = uc.step_finish(tmp_path, {})

    assert result["ok"] is False and result["failed_step"] == "node_deps"
    assert "tui" in result["error"] and seen["stamp"] is False


def test_every_finish_part_is_attempted_even_after_one_fails(monkeypatch, tmp_path):
    _fake_finish(monkeypatch, products_error=[("web", RuntimeError("x"))])
    ran = []
    monkeypatch.setattr(uc, "_migrate_configs", lambda: ran.append("config") or [])

    result = uc.step_finish(tmp_path, {})

    assert ran == ["config"] and result["failed_step"] == "node_deps"


# -- resume ------------------------------------------------------------------


def test_resume_reports_a_paused_gateway_that_did_not_come_back(monkeypatch, tmp_path):
    resumed = []
    _module(monkeypatch, "hermes_cli.update_cmd_windows",
            _resume_windows_gateways_after_update=lambda token: resumed.append(token))
    _module(monkeypatch, "gateway.status",
            live_gateway_pid_for_home=lambda home: None if home.name == "caido" else 77)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    paused = [{"pid": 1, "home": str(tmp_path / "vivo")}, {"pid": 2, "home": str(tmp_path / "caido")}]

    result = uc.step_resume(tmp_path, {"token": {"platform": "posix"}, "paused": paused,
                                       "restart_fleet": False, "check_stale": False})

    assert resumed == [{"platform": "posix"}]
    assert result["ok"] is False and result["failed_step"] == "gateway_restart"
    assert [entry["pid"] for entry in result["down"]] == [2]


def test_restart_never_touches_a_gateway_running_from_another_checkout(monkeypatch, tmp_path):
    restarted = []
    _module(monkeypatch, "hermes_cli.update_cmd_fleet",
            _restart_gateway_fleet_after_update=lambda plan, mode: restarted.append(mode))
    _module(monkeypatch, "hermes_cli.update_cmd_fleet_verify", _collect_fleet_snapshot=lambda r, e: [])
    monkeypatch.setattr(uc, "_gateways_in_update_scope", lambda home: [(5, tmp_path / "otra")])

    stale, notices = uc.restart_fleet(tmp_path / "esta", tmp_path, False)

    assert restarted == [] and stale == [] and "PID 5" in notices[0]


# -- the process protocol ----------------------------------------------------


def _stub_checkout(tmp_path: Path) -> Path:
    """A checkout with the child and just enough of ``pm``/``hermes_cli`` for ``state``."""
    root = tmp_path / "checkout"
    (root / "janitor").mkdir(parents=True)
    shutil.copy(uc.__file__, root / "janitor" / "update_child.py")
    files = {
        "pm/__init__.py": "",
        "pm/environments.py": (
            "from pathlib import Path\n"
            "def committed_venv(root): return Path(root) / 'venvs' / 'g1'\n"
            "def project_python(root): return Path('/nonexistent/python')\n"
            "def activation_environment(root): return {'PATH': '/bin'}\n"
        ),
        "hermes_cli/__init__.py": "",
        "hermes_cli/venv_sync.py": "def refuse_foreign_owned_venv(root): return None\n",
        "hermes_cli/_launchers.py": "def resolve_store_python(root): return None\n",
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _launch(root: Path, step: str, request: dict, tmp_path: Path):
    req, res = tmp_path / "req.json", tmp_path / "res.json"
    req.write_text(json.dumps(request), encoding="utf-8")
    proc = subprocess.run([sys.executable, "-I", "-S", "-u", "-X", "utf8",
                           str(root / "janitor" / "update_child.py"), step, str(req), str(res)],
                          capture_output=True, text=True, timeout=60, check=False)
    return proc.returncode, json.loads(res.read_text(encoding="utf-8"))


def test_a_child_launched_isolated_from_the_checkout_reports_through_its_result_file(tmp_path):
    root = _stub_checkout(tmp_path)

    code, result = _launch(root, "state", {"schema": 1, "root": str(root)}, tmp_path)

    assert code == 0
    assert result["ok"] is True and result["step"] == "state" and result["schema"] == 1
    assert result["selection"] == str(root / "venvs" / "g1") and result["env"] == {"PATH": "/bin"}


def test_a_child_refuses_a_request_for_another_checkout(tmp_path):
    root = _stub_checkout(tmp_path)

    code, result = _launch(root, "state", {"schema": 1, "root": str(tmp_path / "otra")}, tmp_path)

    assert code == 2 and result["ok"] is False


def test_a_step_that_crashes_still_writes_a_failure_result(tmp_path):
    root = _stub_checkout(tmp_path)
    (root / "hermes_cli" / "venv_sync.py").write_text("raise ImportError('roto')\n", encoding="utf-8")

    code, result = _launch(root, "state", {"schema": 1, "root": str(root)}, tmp_path)

    assert code == 1 and result["ok"] is False and "roto" in result["error"]
