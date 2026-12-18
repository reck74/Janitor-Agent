"""Tests for Janitor CLI wrapper.

Verifies that the `janitor` command and JanitorCLI class exist and satisfy
the JANITOR FORK DIRECTIVES requirements.
"""

import os
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.janitor.legacy_home import launcher_env

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module", autouse=True)
def _launcher_import_uses_a_temp_home(tmp_path_factory):
    """Importing janitor.cli seeds and initializes ``~/.janitor``: keep the
    in-process import off the real home."""
    patch = pytest.MonkeyPatch()
    patch.setenv("HOME", str(tmp_path_factory.mktemp("home")))
    yield
    patch.undo()


class TestJanitorCLIExists:
    """Test that JanitorCLI is properly defined and importable."""

    def test_janitorcli_class_exists(self):
        """JanitorCLI must be importable from the janitor.cli module."""
        from janitor import cli as janitor_cli

        assert hasattr(janitor_cli, "JanitorCLI"), (
            "JanitorCLI class not found in janitor.cli"
        )

    def test_janitorcli_inherits_from_hermescli(self):
        """JanitorCLI must inherit from HermesCLI per CLI WRAPPER directive."""
        from janitor import cli as janitor_cli
        from cli import HermesCLI

        assert issubclass(janitor_cli.JanitorCLI, HermesCLI), (
            "JanitorCLI must inherit from HermesCLI"
        )

    def test_janitorcli_has_skin_force_property(self):
        """JanitorCLI must expose a mechanism to force the Janitor skin."""
        from janitor import cli as janitor_cli

        assert (
            hasattr(janitor_cli.JanitorCLI, "force_skin")
            or hasattr(janitor_cli.JanitorCLI, "get_skin_name")
            or "skin" in dir(janitor_cli.JanitorCLI)
        ), "JanitorCLI must have skin forcing capability"

    def test_janitor_module_has_main_function(self):
        """janitor.cli must expose a main() function for pyproject entry point."""
        from janitor import cli as janitor_cli

        assert hasattr(janitor_cli, "main"), "janitor.cli must expose a main() function"


class TestJanitorCommand:
    """Test that the `janitor` command is registered and executable."""

    def test_install_metadata_registers_janitor_command_and_plugin(self, tmp_path):
        """An install's metadata carries the `janitor` console script and the
        `janitor` plugin entry point, with the declared version.

        The test interpreter does not install the checkout (PM builds it with
        ``no_install_project``), so the metadata is written the way a
        source-layout install writes it (``scripts.build.agent.write_metadata``)
        and read back through ``importlib.metadata``, as plugin discovery does.
        scripts/install.sh publishes this console script; importing
        janitor.cli.main directly does not prove registration.
        """
        import tomllib
        from importlib.metadata import distributions

        from scripts.build.agent import write_metadata

        write_metadata(PROJECT_ROOT / "pyproject.toml", tmp_path)
        (dist,) = [d for d in distributions(path=[str(tmp_path)]) if d.metadata["Name"] == "hermes-agent"]
        groups = {(ep.group, ep.name): ep.value for ep in dist.entry_points}

        assert groups.get(("console_scripts", "janitor")) == "janitor.cli:main"
        assert groups.get(("console_scripts", "hermes")) == "hermes_cli.main:main"
        assert groups.get(("hermes_agent.plugins", "janitor")) == "janitor.plugin"
        declared = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        assert dist.version == declared

    def test_hermes_home_is_overridden_to_janitor(self, tmp_path):
        """HERMES_HOME must be set to ~/.janitor before any hermes imports.

        Uses subprocess to isolate from pytest fixture interference (monkeypatch,
        xdist worker cache). In-process import would hit the module singleton
        cache, making this test flaky in CI with pytest-xdist.
        """
        result = subprocess.run(
            [sys.executable, "-c",
             "import os; import janitor.cli; "
             "assert os.environ['HERMES_HOME'].endswith('.janitor'), "
             "f\"HERMES_HOME was not set to ~/.janitor: {os.environ['HERMES_HOME']}\""],
            capture_output=True,
            text=True,
            env={**os.environ, "HOME": str(tmp_path), "HERMES_HOME": str(tmp_path / ".hermes")}, check=False,
        )
        assert result.returncode == 0, (
            f"HERMES_HOME not set to ~/.janitor in subprocess. "
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )

    def test_janitor_command_available_in_path(self, tmp_path):
        """The `janitor` command must be available after installation."""
        python_exec = sys.executable
        result = subprocess.run(
            [python_exec, "-c",
             "import sys; sys.argv = ['janitor', '--version']; "
             "from janitor.cli import main; main()"],
            capture_output=True,
            text=True,
            env={
                **subprocess.os.environ.copy(),
                "HERMES_QUIET": "1",
                "OPENAI_API_KEY": "test-key",
                "HONCHO_API_KEY": "test-key",
                # Override HOME so the dotenv loader finds no .env to clobber
                # the HONCHO_API_KEY we just set with an empty value. The
                # production OWASP guard itself is unchanged — it sees a
                # non-empty HONCHO_API_KEY and returns early.
                "HOME": str(tmp_path),
            }, check=False,
        )
        assert result.returncode in (0, 2), (
            f"`janitor` command not found. Is the package installed? stderr: {result.stderr}"
        )

    def test_janitor_help_does_not_crash(self, tmp_path):
        """`janitor --help` must execute without errors (exit 0 or 2 for argparse)."""
        python_exec = sys.executable
        result = subprocess.run(
            [python_exec, "-c",
             "import sys; sys.argv = ['janitor', '--help']; "
             "from janitor.cli import main; main()"],
            capture_output=True,
            text=True,
            env={
                **subprocess.os.environ.copy(),
                "HERMES_QUIET": "1",
                "OPENAI_API_KEY": "test-key",
                "HONCHO_API_KEY": "test-key",
                # Override HOME so the dotenv loader finds no .env to clobber
                # the HONCHO_API_KEY we just set with an empty value. The
                # production OWASP guard itself is unchanged — it sees a
                # non-empty HONCHO_API_KEY and returns early.
                "HOME": str(tmp_path),
            }, check=False,
        )
        assert result.returncode in (0, 2), (
            f"janitor --help failed with code {result.returncode}. stderr: {result.stderr}"
        )


class TestJanitorCLIBranding:
    """Test that JanitorCLI forces Janitor visual identity."""

    def test_janitorcli_returns_janitor_skin_name(self):
        """JanitorCLI.get_skin_name() must return 'sentry-janitor'."""
        from janitor import cli as janitor_cli

        jcli = janitor_cli.JanitorCLI.__new__(janitor_cli.JanitorCLI)
        assert jcli.get_skin_name() == "sentry-janitor", (
            "JanitorCLI must return 'sentry-janitor' from get_skin_name()"
        )

    def test_janitorcli_force_skin_is_true(self):
        """JanitorCLI.force_skin property must be True."""
        from janitor import cli as janitor_cli

        jcli = janitor_cli.JanitorCLI.__new__(janitor_cli.JanitorCLI)
        assert jcli.force_skin is True, "JanitorCLI.force_skin must be True"


class TestOWASPFailSafe:
    """The launcher refuses to open a session on Honcho without anything to connect with,
    accepts every credential form upstream's Honcho client accepts, and leaves the way out
    (``janitor memory off``) runnable while it is tripped."""

    @pytest.fixture
    def home(self, tmp_path, monkeypatch):
        home = tmp_path / ".janitor"
        home.mkdir()
        monkeypatch.setenv("HERMES_HOME", str(home))
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        for name in ("HONCHO_API_KEY", "HONCHO_BASE_URL", "HONCHO_URL"):
            monkeypatch.delenv(name, raising=False)
        return home

    HONCHO = {"memory": {"provider": "honcho"}}

    @staticmethod
    def _refusal(cfg):
        from janitor import cli as janitor_cli

        return janitor_cli._honcho_failsafe_refusal(cfg)

    def test_blocks_without_any_credential_and_names_the_way_back(self, home):
        msg = self._refusal(self.HONCHO)
        assert msg and msg.startswith("FATAL")
        assert "janitor memory off" in msg
        assert "fail-safe OWASP" in msg

    def test_profile_refusal_names_the_profile(self, tmp_path, monkeypatch, home):
        profile = home / "profiles" / "coder"
        profile.mkdir(parents=True)
        monkeypatch.setenv("HERMES_HOME", str(profile))
        assert "janitor -p coder memory off" in self._refusal(self.HONCHO)

    @pytest.mark.parametrize("name,value", [
        ("HONCHO_API_KEY", "test-key-from-env"),
        ("HONCHO_BASE_URL", "http://localhost:1973"),
    ])
    def test_allows_a_credential_in_the_environment(self, home, monkeypatch, name, value):
        monkeypatch.setenv(name, value)
        assert self._refusal(self.HONCHO) is None

    @pytest.mark.parametrize("honcho_json", [
        {"hosts": {"hermes": {"apiKey": "hch-key"}}},
        {"apiKey": "hch-key"},
        {"baseUrl": "http://127.0.0.1:1973"},
        # What the Honcho wizard / desktop "Connect" store after an OAuth login.
        {"hosts": {"hermes": {"apiKey": "hch-at-access", "oauth": {
            "refreshToken": "hch-rt-refresh", "expiresAt": 4102444800, "clientId": "hermes",
            "tokenEndpoint": "https://auth.example/token"}}}},
    ])
    def test_allows_a_credential_only_in_honcho_json(self, home, honcho_json):
        import json

        (home / "honcho.json").write_text(json.dumps(honcho_json), encoding="utf-8")
        assert self._refusal(self.HONCHO) is None

    @pytest.mark.parametrize("honcho_json,ok", [
        ({"hosts": {"hermes": {"oauth": {"refreshToken": "rt"}}}}, True),
        ({"endpoint": {"baseUrl": "http://127.0.0.1:1973"}}, True),
        ({"hosts": {"hermes": {"workspace": "w"}}}, False),
    ])
    def test_reads_honcho_json_without_the_honcho_plugin(self, home, monkeypatch, honcho_json, ok):
        """Honcho left the engine (a catalog plugin since Hermes v1.0): the launcher reads the
        file itself, so the verdict never depends on the plugin being importable."""
        import json

        monkeypatch.setitem(sys.modules, "plugins.memory.honcho.client", None)  # import would fail
        (home / "honcho.json").write_text(json.dumps(honcho_json), encoding="utf-8")
        assert (self._refusal(self.HONCHO) is None) is ok

    @pytest.mark.parametrize("files,ok", [
        ({"root": {"apiKey": "k"}}, True),  # a profile uses the root home's honcho.json
        ({"global": {"apiKey": "k"}}, True),  # then ~/.honcho/config.json
        ({"profile": {"hosts": {"hermes": {"workspace": "w"}}}, "root": {"apiKey": "k"}}, False),
        ({"root": {"hosts": {"hermes": {"workspace": "w"}}}, "global": {"apiKey": "k"}}, False),
    ])
    def test_profile_resolves_the_config_file_in_honchos_order(self, tmp_path, monkeypatch, home, files, ok):
        """``$HERMES_HOME/honcho.json`` > root home's ``honcho.json`` > ``~/.honcho/config.json``:
        the first file that exists decides, as Honcho's client resolves it."""
        import json

        (home / "config.yaml").write_text("{}\n", encoding="utf-8")  # a real Janitor root
        profile = home / "profiles" / "coder"
        profile.mkdir(parents=True)
        monkeypatch.setenv("HERMES_HOME", str(profile))
        paths = {"profile": profile / "honcho.json", "root": home / "honcho.json",
                 "global": tmp_path / ".honcho" / "config.json"}
        for where, content in files.items():
            paths[where].parent.mkdir(parents=True, exist_ok=True)
            paths[where].write_text(json.dumps(content), encoding="utf-8")
        assert (self._refusal(self.HONCHO) is None) is ok

    def test_allows_when_memory_provider_not_honcho(self, home):
        assert self._refusal({"memory": {"provider": "mem0"}}) is None
        assert self._refusal({}) is None

    @pytest.mark.parametrize("args,applies", [
        ([], True), (["chat", "-q", "hola"], True), (["serve"], True), (["gateway", "run"], True),
        (["memory", "off"], False), (["-p", "coder", "memory", "off"], False),
        (["config", "set", "memory.provider", ""], False), (["setup"], False), (["doctor"], False),
        (["--version"], False), (["-h"], False),
    ])
    def test_recovery_commands_are_exempt(self, args, applies):
        from janitor import cli as janitor_cli

        assert janitor_cli._failsafe_applies(["janitor", *args]) is applies

    def test_recovery_command_runs_while_blocked(self, tmp_path):
        """Real launcher: a session is refused, `janitor memory off` runs and clears the block."""
        import hermes_yaml as yaml
        from janitor.seed import ensure_home

        root = tmp_path / ".janitor"
        ensure_home(root)
        cfg = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8")) or {}
        cfg.setdefault("memory", {})["provider"] = "honcho"
        (root / "config.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
        env = {k: v for k, v in launcher_env(tmp_path).items() if not k.startswith("HONCHO_")}

        def launch(*args):
            return subprocess.run([sys.executable, "-m", "janitor.cli", *args], env=env, cwd=str(tmp_path),
                                  capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL, check=False)

        blocked = launch("chat", "-q", "hola")
        assert blocked.returncode == 1 and "janitor memory off" in blocked.stderr, blocked.stderr[-2000:]

        recovered = launch("memory", "off")
        assert recovered.returncode == 0, recovered.stderr[-2000:]
        assert (yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))["memory"]["provider"] or "") == ""

    def test_freshly_seeded_home_never_trips_it(self, tmp_path, monkeypatch):
        import hermes_yaml as yaml
        from janitor.seed import ensure_home

        root = tmp_path / ".janitor"
        ensure_home(root)
        monkeypatch.setenv("HERMES_HOME", str(root))
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        for name in ("HONCHO_API_KEY", "HONCHO_BASE_URL", "HONCHO_URL"):
            monkeypatch.delenv(name, raising=False)
        cfg = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8")) or {}
        assert self._refusal(cfg) is None


class TestJanitorVersionDisplay:
    """Behavior: Janitor shows ``<hermes>-janitor.N`` in banner and --version."""

    def test_canonical_version_is_pep440_local(self, monkeypatch):
        """The running identity is pyproject's ``<hermes>+janitor.N``.

        Upstream keeps ``version = "0.0.0"`` in pyproject and derives its own
        version from git; Janitor declares it there and the engine reports it."""
        import re
        import tomllib

        from hermes_cli.version_info import _reset_version_info_cache, get_version_info

        declared = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        assert re.fullmatch(r"\d+\.\d+\.\d+\+janitor\.\d+", declared), declared
        monkeypatch.setattr("hermes_cli.version_info._resolve_stamp_file", lambda: None)
        monkeypatch.setattr("hermes_cli.version_info._resolve_repo_dir", lambda: PROJECT_ROOT)
        _reset_version_info_cache()
        try:
            info = get_version_info()
        finally:
            _reset_version_info_cache()
        assert info.base_version == info.derived_version == declared

    def test_fork_release_tags_do_not_become_the_hermes_version(self, tmp_path, monkeypatch):
        """A reachable ``vX.Y.Z`` tag in a Janitor checkout must not read as that Hermes release."""
        from hermes_cli.version_info import _reset_version_info_cache, get_version_info

        def git(*args):
            subprocess.run(
                ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", *args],
                cwd=tmp_path, check=True, capture_output=True,
            )

        git("init", "-q")
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "hermes-agent"\nversion = "1.0.4+janitor.3"\n', encoding="utf-8"
        )
        git("add", "pyproject.toml")
        git("commit", "-qm", "release")
        git("tag", "v2.0.0")
        git("tag", "v1.0.4")
        # A dirty working tree (a dev checkout) still reports the declared version.
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "hermes-agent"\nversion = "1.0.4+janitor.3"\n\n', encoding="utf-8"
        )
        monkeypatch.setattr("hermes_cli.version_info._resolve_stamp_file", lambda: None)
        monkeypatch.setattr("hermes_cli.version_info._resolve_repo_dir", lambda: tmp_path)
        _reset_version_info_cache()
        try:
            info = get_version_info()
        finally:
            _reset_version_info_cache()

        assert info.base_version == info.derived_version == "1.0.4+janitor.3"

    def test_display_version_replaces_plus_with_hyphen(self):
        """janitor_version.display_version converts + to - in the local segment."""
        from janitor_version import display_version

        assert display_version("0.20.1+janitor.1") == "0.20.1-janitor.1"

    def test_display_version_is_pure(self):
        """display_version depends only on its argument."""
        from janitor_version import display_version

        assert display_version("1.2.3+local.5") == "1.2.3-local.5"
        assert display_version("1.2.3") == "1.2.3"

    def test_module_canonical_matches_helper_output(self):
        """The running version round-trips through display_version to the display form."""
        from hermes_cli.version_info import get_version_info
        from janitor_version import display_version

        version = get_version_info().derived_version
        assert display_version(version) == version.replace("+janitor.", "-janitor.")

    def test_subprocess_janitor_version_uses_display_form(self, tmp_path):
        """The real module entry point honors --version without entering chat."""
        import subprocess
        import sys

        result = subprocess.run(
            [sys.executable, "-m", "janitor.cli", "--version"],
            capture_output=True,
            text=True,
            env={
                **subprocess.os.environ.copy(),
                "HERMES_QUIET": "1",
                "OPENAI_API_KEY": "test-key",
                "HONCHO_API_KEY": "test-key",
                # Override HOME so the dotenv loader finds no .env to clobber
                # the HONCHO_API_KEY we just set with an empty value. The
                # production OWASP guard itself is unchanged — it sees a
                # non-empty HONCHO_API_KEY and returns early.
                "HOME": str(tmp_path),
            }, check=False,
        )
        from hermes_cli.version_info import _reset_version_info_cache, get_version_info
        from janitor_version import display_version

        # tests/conftest.py seeds a placeholder identity; the child resolved the real one.
        _reset_version_info_cache()
        try:
            version = get_version_info().derived_version
        finally:
            _reset_version_info_cache()
        combined = result.stdout + result.stderr
        assert f"THE JANITOR v{display_version(version)}" in combined
        assert version not in combined


class TestLauncherProfiles:
    """The desktop runs ``python -m janitor.cli [--profile P] serve`` with
    HERMES_HOME set to the root home; gateway services pin HERMES_HOME to a
    profile dir. Both must land on the profile, with only its own secrets."""

    @staticmethod
    def _homes(tmp_path):
        from janitor.seed import ensure_home

        root = tmp_path / ".janitor"
        ensure_home(root)
        (root / ".env").write_text("JANITOR_TEST_ROOT_SECRET=root\n", encoding="utf-8")
        profile = root / "profiles" / "coder"
        profile.mkdir(parents=True)
        (profile / "config.yaml").write_text("display:\n  language: en\n", encoding="utf-8")
        (profile / ".env").write_text("JANITOR_TEST_PROFILE_SECRET=coder\n", encoding="utf-8")
        return root, profile

    @staticmethod
    def _resolved(tmp_path, hermes_home, *argv):
        code = (
            "import os, sys; sys.argv = ['janitor', *sys.argv[1:]]; import janitor.cli; "
            "print(os.environ['HERMES_HOME']); "
            "print(os.environ.get('JANITOR_TEST_ROOT_SECRET', '-')); "
            "print(os.environ.get('JANITOR_TEST_PROFILE_SECRET', '-'))"
        )
        env = launcher_env(tmp_path)
        env["HERMES_HOME"] = str(hermes_home)
        result = subprocess.run(
            [sys.executable, "-c", code, *argv],
            capture_output=True, text=True, env=env, cwd=str(tmp_path), timeout=180, check=False,
        )
        assert result.returncode == 0, result.stderr
        return result.stdout.strip().splitlines()[-3:]

    def test_desktop_profile_flag_gets_the_profile_home_and_no_root_secrets(self, tmp_path):
        root, profile = self._homes(tmp_path)
        assert self._resolved(tmp_path, root, "--profile", "coder", "serve") == [str(profile), "-", "coder"]

    def test_profile_pinned_hermes_home_is_kept(self, tmp_path):
        _root, profile = self._homes(tmp_path)
        assert self._resolved(tmp_path, profile, "serve") == [str(profile), "-", "coder"]

    def test_root_home_without_profile_stays_on_the_root(self, tmp_path):
        root, _ = self._homes(tmp_path)
        assert self._resolved(tmp_path, root, "serve") == [str(root), "root", "-"]

    def test_foreign_hermes_home_is_replaced_by_the_janitor_home(self, tmp_path):
        root, _ = self._homes(tmp_path)
        assert self._resolved(tmp_path, tmp_path / ".hermes", "serve")[0] == str(root)


def _stamp_current_layout(home: Path) -> None:
    from janitor.home import LAYOUT_MARKER, LAYOUT_VERSION

    (home / LAYOUT_MARKER).write_text(f"{LAYOUT_VERSION}\n", encoding="utf-8")


class TestLauncherCatalog:
    """Every start reconciles the served home's skills with the catalog (F2-01)."""

    @staticmethod
    def _run(tmp_path, *argv):
        env = launcher_env(tmp_path)
        env["HERMES_HOME"] = str(tmp_path / ".janitor")
        result = subprocess.run(
            [sys.executable, "-c", "import sys; sys.argv = ['janitor', *sys.argv[1:]]; import janitor.cli", *argv],
            capture_output=True, text=True, env=env, cwd=str(tmp_path), timeout=180, check=False,
        )
        assert result.returncode == 0, result.stderr
        return result

    @staticmethod
    def _blank_dirs(home):
        import hermes_yaml as yaml

        path = home / "config.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        config["skills"]["external_dirs"] = []
        path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
        return path.read_bytes()

    @staticmethod
    def _dirs(home):
        import hermes_yaml as yaml

        return yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))["skills"]["external_dirs"]

    def test_profile_flag_applies_the_catalog_to_the_profile_home_only(self, tmp_path, monkeypatch):
        from janitor.profile_templates import create_from_template
        from janitor.seed import ensure_home

        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        root = tmp_path / ".janitor"
        monkeypatch.setenv("HERMES_HOME", str(root))
        ensure_home(root)
        profile = create_from_template("investigador", home_root=root).path
        expected = self._dirs(profile)
        root_before = self._blank_dirs(root)
        self._blank_dirs(profile)

        self._run(tmp_path, "--profile", "investigador", "serve")

        assert self._dirs(profile) == expected
        assert (root / "config.yaml").read_bytes() == root_before

    def test_existing_style_home_is_untouched(self, tmp_path):
        root = tmp_path / ".janitor"
        root.mkdir()
        legacy = ("# mine\nplugins:\n  enabled: [janitor]\nskills:\n"
                  "  external_dirs:\n  - ${JANITOR_SKILLS_ROOT}\n")
        (root / "config.yaml").write_text(legacy, encoding="utf-8")
        _stamp_current_layout(root)  # the layout migration is another test's subject

        self._run(tmp_path, "serve")

        assert (root / "config.yaml").read_text(encoding="utf-8") == legacy

    def test_broken_catalog_input_never_stops_the_launcher(self, tmp_path):
        root = tmp_path / ".janitor"
        root.mkdir()
        broken = "janitor:\n  template: main\n  skills: {not: a-list}\n"
        (root / "config.yaml").write_text(broken, encoding="utf-8")
        _stamp_current_layout(root)  # the layout migration is another test's subject

        self._run(tmp_path, "serve")  # returncode 0 asserted inside

        assert (root / "config.yaml").read_text(encoding="utf-8") == broken


@pytest.mark.parametrize(
    ("current", "expected"),
    [
        (None, ".janitor"),
        ("", ".janitor"),
        ("~/.hermes", ".janitor"),
        ("~/.hermes/profiles/coder", ".janitor"),
        ("~/.janitor", ".janitor"),
        ("~/.janitor/profiles/coder", ".janitor/profiles/coder"),
        ("~/elsewhere/profiles/coder", ".janitor"),
    ],
)
def test_resolve_hermes_home(tmp_path, monkeypatch, current, expected):
    from janitor.home import resolve_hermes_home

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # what ``~`` expands to on Windows
    assert resolve_hermes_home(current) == tmp_path / expected


class TestUnfinishedUpdateNotice:
    """A ``janitor update`` cut before it ended leaves its transaction record in the git
    directory; every other start says so (on stderr) and still starts."""

    @staticmethod
    def _checkout(tmp_path, *, record: bool) -> Path:
        root = tmp_path / "hermes-agent"
        (root / ".git").mkdir(parents=True)
        if record:
            (root / ".git" / "janitor-update-transaction.json").write_text(
                '{"schema": 1, "phase": "committed", "pre": "a"}', encoding="utf-8")
        return root

    @staticmethod
    def _no_child_processes(monkeypatch):
        def refuse(*_args, **_kwargs):
            raise AssertionError("the notice must not start a process")

        monkeypatch.setattr(subprocess, "run", refuse)
        monkeypatch.setattr(subprocess, "Popen", refuse)

    @pytest.mark.parametrize("argv", [["janitor"], ["janitor", "chat"], ["janitor", "-p", "coder", "serve"]])
    def test_a_pending_transaction_is_announced_without_blocking(self, tmp_path, monkeypatch, capsys, argv):
        from janitor import cli as janitor_cli

        self._no_child_processes(monkeypatch)
        janitor_cli._warn_unfinished_update(argv, self._checkout(tmp_path, record=True))

        captured = capsys.readouterr()
        assert captured.out == ""
        assert "quedó a medias" in captured.err and "`janitor update`" in captured.err
        assert "Hermes" not in captured.err

    @pytest.mark.parametrize("argv", [["janitor", "update"], ["janitor", "-p", "coder", "update", "--check"]])
    def test_janitor_update_itself_is_not_told(self, tmp_path, capsys, argv):
        from janitor import cli as janitor_cli

        janitor_cli._warn_unfinished_update(argv, self._checkout(tmp_path, record=True))

        assert capsys.readouterr().err == ""

    def test_nothing_pending_says_nothing_and_runs_nothing(self, tmp_path, monkeypatch, capsys):
        from janitor import cli as janitor_cli

        self._no_child_processes(monkeypatch)
        janitor_cli._warn_unfinished_update(["janitor", "chat"], self._checkout(tmp_path, record=False))
        janitor_cli._warn_unfinished_update(["janitor", "chat"], tmp_path / "no-checkout")

        assert capsys.readouterr() == ("", "")

    def test_the_record_is_found_where_janitor_update_writes_it(self, tmp_path, monkeypatch, capsys):
        """Same locator as the updater: a worktree's ``.git`` file points at its git dir."""
        import janitor.update_core as juc
        from janitor import cli as janitor_cli

        git_dir = tmp_path / "git-dir"
        git_dir.mkdir()
        root = tmp_path / "hermes-agent"
        root.mkdir()
        (root / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
        juc._write_transaction(root, {"schema": 1, "phase": "moving", "pre": "a"})

        janitor_cli._warn_unfinished_update(["janitor"], root)

        assert (git_dir / "janitor-update-transaction.json").is_file()
        assert "quedó a medias" in capsys.readouterr().err


class TestStartDuringAnUpdate:
    """Owner decision 2026-12-17: a start while a live ``janitor update`` has the new code on
    disk and is still installing its dependencies waits for it (with a limit), never loading
    one with the other. A real update lock held by another process."""

    @staticmethod
    def _checkout(tmp_path, phase: str) -> Path:
        root = tmp_path / "hermes-agent"
        root.mkdir()
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / ".git" / "janitor-update-transaction.json").write_text(
            json.dumps({"schema": 1, "phase": phase, "pre": "a"}), encoding="utf-8")
        return root

    @staticmethod
    def _holder(root: Path) -> subprocess.Popen:
        import sys
        import textwrap

        holder = subprocess.Popen(
            [sys.executable, "-c", textwrap.dedent(f"""
                import sys
                from pathlib import Path
                from hermes_cli.update_lock import UpdateLock
                lock = UpdateLock(install_root=Path({str(root)!r}))
                print("held" if lock.acquire() else "free", flush=True)
                sys.stdin.readline()
                lock.release()
                print("released", flush=True)
                sys.stdin.read()
            """)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=str(Path(__file__).resolve().parents[2]),
        )
        assert holder.stdout.readline().strip() == "held"
        return holder

    def test_a_start_waits_then_exits_75_while_the_update_goes_on(self, tmp_path, capsys):
        from janitor import cli as janitor_cli

        root = self._checkout(tmp_path, "syncing")
        holder = self._holder(root)
        try:
            with pytest.raises(SystemExit) as exc:
                janitor_cli._warn_unfinished_update(["janitor", "serve"], root, limit=1.0)
        finally:
            holder.communicate("\n\n", timeout=30)

        assert exc.value.code == 75
        err = capsys.readouterr().err
        assert "instalando la versión nueva" in err and "sigue en marcha" in err and "Hermes" not in err

    def test_a_start_goes_on_once_the_update_lets_go(self, tmp_path, capsys):
        import threading

        from janitor import cli as janitor_cli

        root = self._checkout(tmp_path, "moving")
        holder = self._holder(root)
        release = threading.Timer(1.0, lambda: (holder.stdin.write("\n"), holder.stdin.flush()))
        release.start()
        try:
            janitor_cli._warn_unfinished_update(["janitor"], root, limit=30.0)
        finally:
            release.cancel()
            holder.communicate("", timeout=30)

        assert "instalando la versión nueva" in capsys.readouterr().err

    def test_janitor_update_and_settled_phases_never_wait(self, tmp_path, capsys):
        from janitor import cli as janitor_cli

        root = self._checkout(tmp_path, "committed")
        holder = self._holder(root)
        try:
            janitor_cli._warn_unfinished_update(["janitor"], root, limit=0.1)  # committed: code and deps agree
            (root / ".git" / "janitor-update-transaction.json").write_text(
                '{"schema": 1, "phase": "syncing", "pre": "a"}', encoding="utf-8")
            janitor_cli._warn_unfinished_update(["janitor", "update"], root, limit=0.1)
        finally:
            holder.communicate("\n\n", timeout=30)

        assert "instalando" not in capsys.readouterr().err

    def test_an_unimportable_lock_module_never_blocks_a_start(self, tmp_path, monkeypatch, capsys):
        import sys

        from janitor import cli as janitor_cli

        root = self._checkout(tmp_path, "syncing")
        monkeypatch.setitem(sys.modules, "hermes_cli.update_lock", None)

        janitor_cli._warn_unfinished_update(["janitor"], root, limit=0.1)

        assert "quedó a medias" in capsys.readouterr().err


class TestVersionLabel:
    """`janitor --version` on v1.0.4 never shows the upstream release date (upstream's, not
    this build's) nor `upstream <origin/main>` (the fork's main as of the clone)."""

    def test_the_label_shows_neither_upstreams_date_nor_an_upstream_sha(self):
        from hermes_cli import __release_date__
        from hermes_cli.banner import format_banner_version_label

        label = format_banner_version_label()

        assert label.startswith("THE JANITOR v")
        assert __release_date__ not in label and "upstream" not in label

    def test_the_fallback_label_has_no_upstream_date_either(self, monkeypatch, capsys):
        from hermes_cli import __release_date__, _startup_fast, banner

        def broken():
            raise RuntimeError("roto")

        monkeypatch.setattr(banner, "format_banner_version_label", broken)
        _startup_fast.print_fast_version_info(check_updates=False)

        first = capsys.readouterr().out.splitlines()[0]
        assert first.startswith("THE JANITOR v") and __release_date__ not in first
