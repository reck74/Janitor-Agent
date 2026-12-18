"""Regression tests for janitor/cli.py monkey-patch signature compatibility.

CONTEXT
    janitor/cli.py monkey-patches several upstream functions at import time.
    When upstream changes a function's signature (adds/removes parameters),
    the Janitor wrapper can silently diverge. The `-X theirs` merge strategy
    adopts upstream's caller AND callee changes, but never touches
    janitor/cli.py (fork-only file), so the wrapper keeps its old signature
    and crashes at runtime.

    This happened in the v2026.7.7.2 sync: upstream PR #47846 added a
    ``context_length`` parameter to ``prompt_builder.load_soul_md`` and
    changed the call site in ``system_prompt.py:186`` to pass it. The
    Janitor wrapper ``_janitor_load_soul_md`` still had zero args, causing
    ``TypeError: _janitor_load_soul_md() takes 0 positional arguments but
    1 was given``. Fixed in PR #44; these tests prevent recurrence.

INVARIANT
    Each patched wrapper MUST accept every parameter the upstream original
    accepts. We verify two ways:

    1. Structural — inspect.signature(wrapper) >= inspect.signature(original)
    2. Behavioral — call the wrapper with representative upstream args

Since Janitor 1.0 the ``load_soul_md`` patch is gone: upstream already reads
``$HERMES_HOME/SOUL.md`` and the launcher points HERMES_HOME at ~/.janitor,
so the wrapper only bypassed upstream's injection scan and truncation. The
remaining patches (``hermes_cli.main.cmd_update`` and
``hermes_cli.tips.get_random_tip``) are applied inside ``janitor.cli.main()``,
so the upstream originals are still intact in the test process and can be
compared directly.

Retired with Hermes v1.0 (upstream removed the patched names, so there is no
signature left to compare): ``hermes_cli.tips.TIPS`` (the tips moved to the
i18n catalogs; only the selector is replaced) and
``hermes_cli.banner._UPDATE_BRANCH`` (the passive update probe now follows the
checked-out branch; see ``janitor/release_channel.py`` and
``tests/janitor/test_janitor_release_channel.py``).

See AGENTS.md directive #14 (MONKEY-PATCH SIGNATURE INVARIANTS).
"""

import inspect
import types
from pathlib import Path

import pytest


@pytest.fixture(scope="module", autouse=True)
def _launcher_import_uses_a_temp_home(tmp_path_factory):
    """Importing janitor.cli seeds and initializes ``~/.janitor``: keep the
    in-process import off the real home."""
    patch = pytest.MonkeyPatch()
    patch.setenv("HOME", str(tmp_path_factory.mktemp("home")))
    yield
    patch.undo()


def _missing_params(original, wrapper) -> set:
    original_params = inspect.signature(original).parameters
    wrapper_params = inspect.signature(wrapper).parameters
    if any(p.kind is p.VAR_KEYWORD for p in wrapper_params.values()):
        return set()
    return set(original_params) - set(wrapper_params)


class TestSoulMdServedByUpstream:
    """SOUL.md must come from upstream's loader reading the Janitor home."""

    def test_load_soul_md_is_not_patched(self):
        import janitor.cli
        from agent import prompt_builder

        assert prompt_builder.load_soul_md.__module__ == "agent.prompt_builder"

    def test_upstream_reads_soul_from_hermes_home(self, tmp_path, monkeypatch):
        monkeypatch.setenv("HERMES_HOME", str(tmp_path))
        (tmp_path / "SOUL.md").write_text("Soy The Janitor.\n", encoding="utf-8")
        from agent import prompt_builder

        for ctx_len in (None, 200000):
            assert "Soy The Janitor." in prompt_builder.load_soul_md(ctx_len)


class TestCmdUpdateSignature:
    """hermes_cli.main.cmd_update — replaced by janitor.cli.main()."""

    def test_wrapper_signature_covers_original(self):
        import hermes_cli.main as hermes_main
        from janitor import cli as janitor_cli

        assert hermes_main.cmd_update is not janitor_cli._janitor_cmd_update
        missing = _missing_params(hermes_main.cmd_update, janitor_cli._janitor_cmd_update)
        assert not missing, (
            f"upstream cmd_update now accepts {sorted(missing)} which "
            f"_janitor_cmd_update in janitor/cli.py does not."
        )


class TestTipsSignature:
    """hermes_cli.tips.get_random_tip — replaced by janitor.cli.main() and by the
    Janitor plugin's register() (gateways and other processes the launcher did not start),
    both through ``janitor.tips_es.apply_to_engine``."""

    def test_wrapper_signature_covers_original(self):
        import hermes_cli.tips as hermes_tips
        from janitor.tips_es import get_janitor_tip

        missing = _missing_params(hermes_tips.get_random_tip, get_janitor_tip)
        assert not missing, (
            f"upstream get_random_tip now accepts {sorted(missing)} which "
            f"janitor.tips_es.get_janitor_tip does not."
        )

    def test_janitor_tip_matches_upstream_return_shape(self):
        """Upstream's callers format the result into a line: a ``str``, like upstream's."""
        import hermes_cli.tips as hermes_tips
        from janitor.tips_es import JANITOR_TIPS, get_janitor_tip

        assert isinstance(hermes_tips.get_random_tip(), str)
        assert JANITOR_TIPS and all(isinstance(t, str) and t for t in JANITOR_TIPS)
        assert get_janitor_tip(exclude_recent=1) in JANITOR_TIPS

    def test_upstream_callers_get_a_janitor_tip(self, monkeypatch):
        """Upstream's callers import ``get_random_tip`` when they use it
        (``hermes_cli/cli_info_mixin.py``, ``gateway/slash_commands_session.py``), so the
        patch reaches them; applying it twice changes nothing."""
        import hermes_cli.tips as hermes_tips
        from janitor import tips_es

        monkeypatch.setattr(hermes_tips, "get_random_tip", hermes_tips.get_random_tip)
        tips_es.apply_to_engine()
        tips_es.apply_to_engine()

        from hermes_cli.tips import get_random_tip

        assert get_random_tip is tips_es.get_janitor_tip
        assert get_random_tip(exclude_recent=0) in tips_es.JANITOR_TIPS


class TestArgparseInitSignature:
    """argparse.ArgumentParser.__init__ — patched globally."""

    def test_forwards_stdlib_args(self):
        """The wrapper uses ``*args, **kwargs`` so it forwards everything
        to the original. Verify stdlib's documented kwargs still work."""
        import argparse

        parser = argparse.ArgumentParser(
            prog="janitor-test",
            description="test",
            add_help=False,
        )
        assert parser.prog == "janitor-test"
        assert parser.description == "test"


class TestGatewayUpdateSpawner:
    """gateway.slash_commands._spawn_detached_update — wrapped by the Janitor plugin so the
    messaging ``/update`` runs ``janitor update`` (directive #13), not upstream's flow."""

    @pytest.fixture
    def spawner(self, monkeypatch):
        import gateway.run  # install() only acts in a gateway process
        from gateway import slash_commands
        from janitor.plugin import gateway_update

        original = slash_commands._spawn_detached_update
        monkeypatch.setattr(slash_commands, "_spawn_detached_update", original)
        assert gateway_update.install() is True
        assert gateway_update.install() is True  # a plugin reload must not nest wrappers
        return slash_commands, original

    def test_wrapper_signature_covers_original(self, spawner):
        slash_commands, original = spawner
        wrapper = slash_commands._spawn_detached_update

        assert wrapper._janitor_original is original
        missing = _missing_params(original, wrapper)
        assert not missing, (
            f"upstream _spawn_detached_update now accepts {sorted(missing)} which the "
            f"wrapper in janitor/plugin/gateway_update.py does not."
        )

    def test_dispatch_hook_installs_the_wrapper_when_registration_came_too_early(self, monkeypatch):
        """Plugins can register before ``gateway.run`` exists; the first message fixes it."""
        import gateway.run
        from gateway import slash_commands
        from janitor.plugin import gateway_update

        original = getattr(
            slash_commands._spawn_detached_update, "_janitor_original", slash_commands._spawn_detached_update
        )
        monkeypatch.setattr(slash_commands, "_spawn_detached_update", original)

        assert gateway_update.pre_gateway_dispatch(event=None, gateway=None) is None
        assert slash_commands._spawn_detached_update._janitor_original is original

    @pytest.mark.platforms("linux")
    def test_update_command_runs_the_janitor_launcher(self, spawner, monkeypatch, tmp_path):
        import subprocess
        import sys

        from janitor.update_core import parse_update_args

        slash_commands, _original = spawner
        spawned = []

        def fake_popen(argv, **_kw):
            spawned.append(argv)
            return types.SimpleNamespace(pid=0, wait=lambda *_a, **_k: 0)  # upstream reaps the child

        monkeypatch.setattr(subprocess, "Popen", fake_popen)

        upstream_argv = [sys.executable, "-m", "hermes_cli.main"]
        slash_commands._spawn_detached_update(upstream_argv, tmp_path / "out.txt", tmp_path / "code")

        (argv,) = spawned
        shell_command = argv[-1]
        assert f"{sys.executable} -m janitor.cli update --gateway" in shell_command
        assert "hermes_cli.main" not in shell_command
        # The flags upstream appends are ones the Janitor update understands.
        assert parse_update_args(["--gateway"]).gateway is True

    def test_windows_spawn_runs_the_janitor_launcher_through_upstreams_helper(self, tmp_path):
        """Upstream's Windows branch ignores the argv it gets; the Janitor spawn keeps upstream's
        helper (output + exit-code files) but hands it ``janitor update``."""
        import sys

        from gateway import slash_commands
        from janitor.plugin.gateway_update import janitor_update_argv, windows_update_argv

        out, code = tmp_path / "out.txt", tmp_path / "code"
        argv = windows_update_argv(slash_commands._WINDOWS_UPDATE_HELPER, out, code)

        assert argv[:5] == [sys.executable, "-c", slash_commands._WINDOWS_UPDATE_HELPER, str(out), str(code)]
        assert argv[5:] == [*janitor_update_argv(), "update", "--gateway"]
        assert "hermes_cli.main" not in argv

    @pytest.mark.platforms("windows")
    def test_windows_update_command_runs_the_janitor_launcher(self, spawner, monkeypatch, tmp_path):
        import subprocess
        import sys

        slash_commands, _original = spawner
        spawned = []

        def fake_popen(argv, **kw):
            spawned.append((argv, kw))
            return types.SimpleNamespace(pid=0, wait=lambda *_a, **_k: 0)  # upstream reaps the child

        monkeypatch.setattr(subprocess, "Popen", fake_popen)

        upstream_argv = [sys.executable, "-m", "hermes_cli.main"]
        slash_commands._spawn_detached_update(upstream_argv, tmp_path / "out.txt", tmp_path / "code")

        ((argv, kwargs),) = spawned
        assert argv[-5:] == [sys.executable, "-m", "janitor.cli", "update", "--gateway"]
        assert "hermes_cli.main" not in argv
        assert kwargs.get("creationflags")  # detached: survives the gateway restart
        # The gateway decodes the output file as UTF-8 and the banner is not cp1252.
        assert kwargs["env"]["PYTHONIOENCODING"] == "utf-8"


class TestUpdateChildUpstreamCalls:
    """The update steps (``janitor/update_child.py``) and the parent (``janitor/update_core.py``)
    call upstream functions by name with these argument shapes. A sync that renames a
    parameter breaks the update at run time only; binding the call here catches it.
    When this fails, adapt the call in the fork module to the new signature."""

    CALLS = [
        ("pm", "sync_venv", (["all"],), {"explicit": True, "project_root": Path("r"),
                                          "evict_incompatible_plugins": False}),
        ("pm", "venv_is_current", (), {"project_root": Path("r")}),
        ("pm.client", "ensure_tools_for_sync", (), {}),
        ("pm.extras", "first_generation_selection", (Path("r"),), {}),
        ("pm.environments", "committed_venv", (Path("r"),), {}),
        ("pm.environments", "project_python", (Path("r"),), {}),
        ("pm.environments", "activation_environment", (Path("r"),), {}),
        ("pm.environments", "activate_dependencies", (Path("r"),), {}),
        ("pm.environments", "site_packages", (Path("v"),), {}),
        ("hermes_cli.venv_sync", "refuse_foreign_owned_venv", (Path("r"),), {}),
        ("hermes_cli.venv_sync", "record_failed_sync", (Path("r"),), {}),
        ("hermes_cli.venv_sync", "collect_superseded_generations", (Path("r"),), {}),
        ("hermes_cli.venv_sync", "clear_completion", (Path("r"),), {}),
        ("hermes_cli._launchers", "resolve_store_python", (Path("r"),), {}),
        ("hermes_cli._launchers", "ensure_install_launchers", (Path("r"), Path("o")), {}),
        # janitor.seed._upstream_exe_tools: the private helpers janitor.exe is published with.
        ("hermes_cli._launchers", "_load_script_maker", (), {}),
        ("hermes_cli._launchers", "_store_script_maker", (Path("p"),), {}),
        ("hermes_cli._launchers", "_install_staged_exe", (Path("c"), Path("t")), {}),
        ("hermes_cli._launchers", "_collect_retired", (Path("t"),), {}),
        ("hermes_cli.source_build", "build_update_products", (Path("r"),), {"desktop": False}),
        ("hermes_cli.source_stamp", "write_source_stamp", (Path("r"),), {}),
        ("hermes_cli.config", "check_config_version", (), {"raise_on_parse_error": True}),
        ("hermes_cli.config", "migrate_config", (), {"interactive": False, "quiet": True}),
        ("hermes_cli.config_migrations", "migration_due", (1, 2), {}),
        ("hermes_cli.update_cmd_config", "_migrate_sibling_profile_configs", (), {"stopped": {}}),
        ("hermes_cli.update_cmd_maint", "_run_pre_update_backup", (object(),), {}),
        ("hermes_cli.update_cmd_posix_pause", "arm_pause", (), {"no_gateway_restart": False}),
        ("hermes_cli.update_cmd_posix_pause", "pause_at_commit_point", (), {}),
        ("hermes_cli.update_cmd_windows", "_pause_windows_gateways_for_update", (), {}),
        ("hermes_cli.update_cmd_windows", "_resume_windows_gateways_after_update", ({},), {}),
        ("hermes_cli.update_cmd_fleet", "_restart_gateway_fleet_after_update", (None, False), {}),
        ("hermes_cli.update_cmd_fleet_verify", "_collect_fleet_snapshot", (object(), True), {}),
        ("hermes_cli.update_receipt", "collect_fleet_versions", (), {}),
        ("hermes_cli.update_receipt", "_gateway_code_root", (1, Path("h")), {}),
        ("hermes_cli.gateway", "find_gateway_pids", (), {"all_profiles": True}),
        ("hermes_cli.gateway", "find_profile_gateway_processes", (), {}),
        ("hermes_cli.update_fleet_scope", "partition_gateway_pids_by_scope", ([1],), {}),
        ("hermes_cli.dashboard_procs", "_hermes_home_for_pid", (1,), {}),
        ("gateway.status", "live_gateway_pid_for_home", (Path("h"),), {}),
        ("hermes_cli.update_lock", "UpdateLock", (), {"install_root": Path("r")}),
        ("hermes_cli.update_lock", "_acquire_checkout", (Path("r"),), {}),
        ("hermes_cli.update_custody", "run", (["git"],), {"inherit_lock": True, "cwd": Path("r")}),
        ("hermes_cli.update_custody", "run_git", (["git"], ["status"]), {"cwd": Path("r")}),
    ]

    @pytest.mark.parametrize("module,name,args,kwargs", CALLS, ids=[f"{m}.{n}" for m, n, _a, _k in CALLS])
    def test_upstream_accepts_the_update_call(self, module, name, args, kwargs):
        import importlib

        target = getattr(importlib.import_module(module), name)
        inspect.signature(target).bind(*args, **kwargs)

    def test_janitor_exe_tools_keep_their_shapes(self, tmp_path):
        """``janitor.seed`` reads ``_install_staged_exe``'s result as ``(path or None, ...)``
        and subclasses the maker with distlib's ``_get_script_text`` hook."""
        from janitor.seed import _upstream_exe_tools

        maker, install_staged, collect_retired = _upstream_exe_tools(tmp_path / "python.exe")
        assert maker is None or callable(getattr(maker, "_get_script_text", None))
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        candidate, target = bin_dir / "new.exe", bin_dir / "janitor.exe"
        candidate.write_bytes(b"new")
        target.write_bytes(b"old")
        (bin_dir / "janitor.exe.1.deleteme").write_bytes(b"older")
        assert install_staged(candidate, target)[0] == target and target.read_bytes() == b"new"
        collect_retired(target)
        assert sorted(p.name for p in bin_dir.iterdir()) == ["janitor.exe"]

    def test_product_build_error_still_lists_failures(self):
        from hermes_cli.source_build import ProductBuildError

        failure = ("tui", RuntimeError("x"))
        assert [name for name, _exc in ProductBuildError([failure]).failures] == ["tui"]
