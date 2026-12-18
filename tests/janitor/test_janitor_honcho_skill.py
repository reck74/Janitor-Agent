"""janitor-honcho: guided Honcho install (preflight, deploy, install-plugin, verify, activate,
rollback).

Behaviour tests against temp homes with fake ``docker``/``git``/``sudo``/``janitor`` binaries
first on PATH and a fake Honcho HTTP API on a random loopback port. No real container, volume
or home is touched, and nothing is downloaded: the fake ``janitor plugins install`` places a
stand-in for the catalog plugin with only the helpers the script loads from it (its
``honcho.json`` writer and host lookup), so these tests cover the script's orchestration,
not the plugin's own migration rules.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import hermes_yaml as yaml

from janitor import services
from tests.janitor.legacy_home import REPO_ROOT, launcher_env

SKILL_DIR = REPO_ROOT / "janitor" / "skills" / "services" / "janitor-honcho"
SCRIPT = SKILL_DIR / "scripts" / "honcho_setup.py"
DEPLOY_SH = SKILL_DIR / "scripts" / "deploy.sh"
COMPOSE = SKILL_DIR / "scripts" / "honcho-compose.yml"
CONTAINERS = ("janitor-honcho-api", "janitor-honcho-deriver", "janitor-honcho-database", "janitor-honcho-redis")
SECRETS = {
    "OPENAI_API_KEY": "sk-openai-SEEDED-0001",
    "MINIMAX_API_KEY": "mm-minimax-SEEDED-0002",
    "TELEGRAM_BOT_TOKEN": "tg-bot-SEEDED-0003",
}
HONCHO_JSON_SECRET = "hch-apikey-SEEDED-0004"

pytestmark = pytest.mark.platforms("linux")

FAKE_DOCKER = r'''
import json, os, sys
state_path, log_path = os.environ["FAKE_DOCKER_STATE"], os.environ["FAKE_DOCKER_LOG"]
state = json.load(open(state_path))
argv = sys.argv[1:]
with open(log_path, "a") as fh:
    fh.write(json.dumps(argv) + "\n")
def save():
    json.dump(state, open(state_path, "w"))
cmd = argv[0] if argv else ""
if cmd == "info":
    if not state.get("daemon", True):
        print("Cannot connect to the Docker daemon at unix:///var/run/docker.sock", file=sys.stderr); sys.exit(1)
    print(state.get("root_dir", "/")); sys.exit(0)
if cmd == "compose":
    if state.get("compose") is None:
        print("docker: 'compose' is not a docker command.", file=sys.stderr); sys.exit(1)
    if argv[1:2] == ["version"]:
        print(state["compose"]); sys.exit(0)
    if "stop" in argv:
        for service in argv[argv.index("stop") + 1:]:
            name = "janitor-" + service
            if name in state.get("containers", {}):
                state["containers"][name]["status"] = "exited"
        save(); sys.exit(0)
    if "build" in argv:
        sys.exit(state.get("build_rc", 0))
    if "up" in argv and argv[-1] != "-d":
        # `up -d <service>`: only that service (the database before the backup).
        for service in argv[argv.index("-d") + 1:]:
            state.setdefault("containers", {})["janitor-" + service] = {"status": "running", "health": "healthy"}
        save(); sys.exit(0)
    if "up" in argv:
        if not os.path.isfile(argv[argv.index("-f") + 1]):
            sys.exit(14)
        state["up_env_port"] = os.environ.get("JANITOR_HONCHO_PORT")
        if state.get("up_sequence"):
            # One entry per full `up -d`: the containers it leaves, whether /health answers, and the
            # schema revision the API leaves in the database (the new server migrates at start).
            step = state["up_sequence"].pop(0)
            state["containers"] = step["containers"]
            state["serve_health"] = step.get("serve", False)
            state["db_revision"] = step.get("db_revision", state.get("db_revision"))
        if state.get("after_up"):
            state["containers"] = state["after_up"]
        if state.get("serve_health") and not state.get("server_pid"):
            import subprocess
            # Stands in for the published container port; exits by itself after 60 s.
            server = ("import http.server, sys, time\n"
                      "class H(http.server.BaseHTTPRequestHandler):\n"
                      "    def log_message(self, *a): pass\n"
                      "    def do_GET(self):\n"
                      "        self.send_response(200); self.end_headers(); self.wfile.write(b'{}')\n"
                      "srv = http.server.HTTPServer(('127.0.0.1', int(sys.argv[1])), H)\n"
                      "srv.timeout = 0.5\n"
                      "end = time.time() + 60\n"
                      "while time.time() < end: srv.handle_request()\n")
            proc = subprocess.Popen([sys.executable, "-c", server, os.environ["JANITOR_HONCHO_PORT"]],
                                    start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            state["server_pid"] = proc.pid
        state["volumes"] = sorted(set(state.get("volumes", [])) | {"janitor-honcho-pgdata", "janitor-honcho-redis-data", "janitor-honcho-api-data"})
        state["networks"] = ["janitor-honcho-network"]
        save(); sys.exit(state.get("up_rc", 0))
    sys.exit(0)
if cmd == "image" and argv[1:2] == ["tag"]:
    state.setdefault("tags", []).append(argv[2:4])
    save(); sys.exit(state.get("tag_rc", 0))
joined = " ".join(argv)
if cmd == "exec" and "pg_dump" in joined:
    sys.stdout.write(state.get("dump", "PGDMP fake dump of honcho")); sys.exit(state.get("dump_rc", 0))
if cmd == "exec" and "pg_restore" in argv and "--list" in argv:
    sys.stdin.buffer.read()
    print(state.get("restore_list", "123; 0 16400 TABLE DATA public messages honcho")); sys.exit(0)
if cmd == "exec" and "pg_restore" in joined:
    state["restored_bytes"] = len(sys.stdin.buffer.read())
    state["db_revision"] = state.get("dump_revision", "e4eba9cfaa6f")
    save(); sys.exit(state.get("restore_rc", 0))
if cmd == "exec" and "psql" in joined and "-d honcho" in joined:
    sys.stdin.read()
    if state.get("db_down"):
        sys.exit(2)
    print("|".join([state.get("db_revision", "e4eba9cfaa6f"), *map(str, state.get("db_counts", [1, 2, 2, 7]))]))
    sys.exit(0)
if cmd == "exec":
    state.setdefault("exec_stdin", []).append(sys.stdin.read())
    save(); sys.exit(state.get("exec_rc", 0))
if cmd == "inspect" and "{{.Config.Image}}" in argv:
    c = state.get("containers", {}).get(argv[-1])
    if not c or c["status"] == "absent":
        sys.exit(1)
    print(c.get("image", "janitor-honcho:local")); sys.exit(0)
if cmd == "inspect":
    c = state.get("containers", {}).get(argv[-1])
    if not c or c["status"] == "absent":
        sys.exit(1)
    print(f"{c['status']}|{c.get('health') or ''}"); sys.exit(0)
if cmd in ("volume", "network") and argv[1:2] == ["inspect"]:
    sys.exit(0 if argv[2] in state.get(cmd + "s", []) else 1)
if cmd == "logs":
    print(state.get("logs", "")); sys.exit(0)
if cmd == "stop":
    for name in argv[1:]:
        if name in state.get("containers", {}):
            state["containers"][name]["status"] = "exited"
    save(); sys.exit(0)
sys.exit(0)
'''

FAKE_GIT = r'''
import json, os, sys
argv = sys.argv[1:]
with open(os.environ["FAKE_GIT_LOG"], "a") as fh:
    fh.write(json.dumps(argv) + "\n")
if argv and argv[0] == "clone":
    dest = argv[-1]
    os.makedirs(os.path.join(dest, "database"), exist_ok=True)
    os.makedirs(os.path.join(dest, ".git"), exist_ok=True)
    open(os.path.join(dest, ".git", "HEAD"), "w").write("ref: refs/heads/main\n")
    open(os.path.join(dest, "Dockerfile"), "w").write("FROM scratch\n")
    open(os.path.join(dest, "database", "init.sql"), "w").write("")
if argv[:1] == ["-C"] and argv[2:4] == ["checkout", "--quiet"]:
    # A detached HEAD at the commit asked for, or the one FAKE_GIT_HEAD names (a checkout that
    # did not land where it was told).
    open(os.path.join(argv[1], ".git", "HEAD"), "w").write((os.environ.get("FAKE_GIT_HEAD") or argv[4]) + "\n")
sys.exit(0)
'''

FAKE_SUDO = r'''
import json, os, sys
with open(os.environ["FAKE_SUDO_LOG"], "a") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
sys.exit(1)
'''

# `janitor plugins install honcho --ref <sha> ...`: places the stand-in plugin and the install
# record the engine writes (plugins/.install-metadata.json).
FAKE_JANITOR = r'''
import json, os, shutil, sys
argv = sys.argv[1:]
with open(os.environ["FAKE_JANITOR_LOG"], "a") as fh:
    fh.write(json.dumps(argv) + "\n")
if argv[:3] != ["plugins", "install", "honcho"]:
    sys.exit(2)
if os.environ.get("FAKE_JANITOR_FAIL"):
    print("fatal: unable to access 'https://github.com/plastic-labs/honcho/'", file=sys.stderr)
    sys.exit(1)
plugins = os.path.join(os.environ["HERMES_HOME"], "plugins")
shutil.copytree(os.environ["FAKE_HONCHO_PLUGIN"], os.path.join(plugins, "honcho"))
with open(os.path.join(plugins, ".install-metadata.json"), "w") as fh:
    json.dump({"honcho": {"revision": os.environ.get("FAKE_JANITOR_REVISION") or argv[argv.index("--ref") + 1],
                          "pinned": True}}, fh)
'''

# Stand-in for hermes-plugin-honcho's helpers (client.resolve_active_host, host_config's
# schema-2 reader/writer). The real migration keeps more rules; the contract the script relies
# on is the same: one marked block per host, settings carried from the old layout, patch applied.
FAKE_PLUGIN = {
    "__init__.py": '"""Stand-in for hermes-plugin-honcho (tests only)."""\n',
    "client.py": (
        "import os\n"
        "def resolve_active_host():\n"
        "    return os.environ.get('HERMES_HONCHO_HOST') or 'hermes'\n"
    ),
    "host_config.py": r'''
import copy, json
from pathlib import Path
SCHEMA_VERSION = 2
DEAD_KEYS = ("recallMode", "observationMode", "writeFrequency", "sessionStrategy", "saveMessages")

def _read(path):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

def migrate_block(file, host, source):
    hosts = file.setdefault("hosts", {})
    if (hosts.get(host) or {}).get("schemaVersion") == SCHEMA_VERSION:
        return []
    block = dict((source.get("hosts") or {}).get(host) or {})
    for key, value in source.items():
        if key != "hosts":
            block.setdefault(key, value)
    if block.get("recallMode") == "tools":
        block.setdefault("autoRecall", False)
    for key in DEAD_KEYS:
        block.pop(key, None)
    if source is file:
        for key in [k for k in file if k != "hosts"]:
            del file[key]
    block["schemaVersion"] = SCHEMA_VERSION
    file["hosts"][host] = block
    return []

def effective_block(path, host, file=None):
    view = copy.deepcopy(_read(path) if file is None else file)
    migrate_block(view, host, view)
    return view["hosts"][host]

def save_host(path, host, patch):
    file = _read(path)
    migrate_block(file, host, file)
    block = file["hosts"][host]
    for key, value in patch.items():
        if value is None:
            block.pop(key, None)
        else:
            block[key] = value
    Path(path).write_text(json.dumps(file, indent=2), encoding="utf-8")
''',
}


# ── fixtures ─────────────────────────────────────────────────────────────


class FakeHoncho:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        calls = self.calls

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, body):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                calls.append(("GET", self.path))
                self._send({"status": "ok"})

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                calls.append(("POST", self.path, body))
                self._send({"id": body.get("id", "x"), "workspace_id": "w", "metadata": {},
                            "configuration": {}, "created_at": "2026-01-01T00:00:00Z"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def honcho_api():
    api = FakeHoncho()
    yield api
    api.close()


class Env:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.home = tmp / ".janitor"
        self.home.mkdir(exist_ok=True)
        self.bin = tmp / "bin"
        self.bin.mkdir()
        self.docker_state = tmp / "docker-state.json"
        self.logs = {name: tmp / f"{name}.log" for name in ("docker", "git", "sudo", "janitor")}
        for name, body in (("docker", FAKE_DOCKER), ("git", FAKE_GIT), ("sudo", FAKE_SUDO),
                           ("janitor", FAKE_JANITOR)):
            path = self.bin / name
            path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
            path.chmod(0o755)
        self.plugin_src = tmp / "fake-honcho-plugin"
        self.plugin_src.mkdir()
        for name, body in FAKE_PLUGIN.items():
            (self.plugin_src / name).write_text(body, encoding="utf-8")
        self.extra_env: dict[str, str] = {}
        self.set_docker(daemon=True, compose="2.29.1", root_dir=str(tmp), containers={}, volumes=[], networks=[])

    def set_docker(self, **state) -> None:
        self.docker_state.write_text(json.dumps(state), encoding="utf-8")

    def docker(self) -> dict:
        return json.loads(self.docker_state.read_text(encoding="utf-8"))

    def calls(self, tool: str) -> list[list[str]]:
        path = self.logs[tool]
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def env(self, *, docker: bool = True) -> dict:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("HERMES_", "HONCHO_", "JANITOR_"))}
        bin_dir = self.bin
        if not docker:
            bin_dir = self.tmp / "bin-nodocker"
            bin_dir.mkdir(exist_ok=True)
            for name in ("git", "sudo", "janitor"):
                link = bin_dir / name
                if not link.exists():
                    link.symlink_to(self.bin / name)
        env.update(HOME=str(self.tmp), HERMES_HOME=str(self.home), PATH=str(bin_dir), USER="tester",
                   FAKE_DOCKER_STATE=str(self.docker_state), FAKE_DOCKER_LOG=str(self.logs["docker"]),
                   FAKE_GIT_LOG=str(self.logs["git"]), FAKE_SUDO_LOG=str(self.logs["sudo"]),
                   FAKE_JANITOR_LOG=str(self.logs["janitor"]), FAKE_HONCHO_PLUGIN=str(self.plugin_src),
                   **self.extra_env)
        return env

    def install_plugin(self) -> dict:
        doc, _ = self.run("install-plugin")
        assert doc["ok"] and doc["plugin"]["installed"], doc
        return doc

    def run(self, *args: str, docker: bool = True, expect: int | None = 0):
        proc = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                              env=self.env(docker=docker), timeout=120, check=False)
        if expect is not None:
            assert proc.returncode == expect, proc.stdout + proc.stderr
        for value in [*SECRETS.values(), HONCHO_JSON_SECRET]:
            assert value not in proc.stdout and value not in proc.stderr, f"secret leaked by {args}"
        return json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else proc.stdout, proc

    def write_env(self, **extra: str) -> None:
        values = {**SECRETS, **extra}
        (self.home / ".env").write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    e.write_env()
    yield e
    assert e.calls("sudo") == [], "the skill must never call sudo"


def _running(health: str = "healthy") -> dict:
    return {c: {"status": "running", "health": health if c != "janitor-honcho-deriver" else None} for c in CONTAINERS}


def _snapshot(env: Env) -> dict[str, bytes | None]:
    files = {}
    for name in ("config.yaml", ".env", "honcho.json"):
        path = env.home / name
        files[name] = path.read_bytes() if path.exists() else None
    return files


def _provider(env: Env):
    cfg = yaml.safe_load((env.home / "config.yaml").read_text(encoding="utf-8")) or {}
    return (cfg.get("memory") or {}).get("provider", "<absent>")


def _free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# ── skill + manifest contract ────────────────────────────────────────────


def test_frontmatter_follows_the_authoring_standard():
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    meta = yaml.safe_load(text.split("---", 2)[1])
    assert meta["name"] == "janitor-honcho"
    description = meta["description"]
    assert len(description) <= 60 and description.endswith(".")
    assert meta["platforms"] and set(meta["platforms"]) <= {"linux", "macos"}
    assert meta["metadata"]["hermes"]["config"]["janitor.honcho_port"]["default"] == 1973
    for section in ("## When to Use", "## Prerequisites", "## How to Run", "## Quick Reference",
                    "## Procedure", "## Pitfalls", "## Verification"):
        assert section in text


def test_manifest_and_compose_are_consistent_and_prefixed():
    service = services.get_service("honcho")
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    names = {spec["container_name"] for spec in compose["services"].values()}
    assert set(service.containers) == names
    assert all(n.startswith("janitor-") for n in names)
    assert all(v["name"].startswith("janitor-") for v in compose["volumes"].values())
    assert all(n["name"].startswith("janitor-") for n in compose["networks"].values())
    images = {spec.get("image") for spec in compose["services"].values() if spec.get("build")}
    assert images and all(i.startswith("janitor-") for i in images)
    ports = [p for spec in compose["services"].values() for p in spec.get("ports", [])]
    assert ports and all(p.startswith("127.0.0.1:") for p in ports)
    env_files = [e for spec in compose["services"].values() for e in spec.get("env_file", [])]
    assert env_files and {Path(e["path"] if isinstance(e, dict) else e).name for e in env_files} == {
        "honcho-llm.env", "honcho-db.env"}
    assert service.url.startswith("http://127.0.0.1:")


def test_scripts_parse():
    assert subprocess.run(["bash", "-n", str(DEPLOY_SH)], capture_output=True, check=False).returncode == 0
    compile(SCRIPT.read_text(encoding="utf-8"), str(SCRIPT), "exec")


# ── preflight ────────────────────────────────────────────────────────────


def test_preflight_without_docker_suggests_an_install_and_falls_back_to_cloud(env):
    doc, _ = env.run("preflight", docker=False)
    assert doc["docker"]["cli"] is False
    assert "docker_missing" in doc["modes"]["local"]["blockers"]
    assert doc["docker"]["install_hint"]["command"]
    assert doc["recommendation"] == "cloud"
    assert env.calls("docker") == []


def test_preflight_daemon_down(env):
    env.set_docker(daemon=False, compose="2.29.1", containers={})
    doc, _ = env.run("preflight")
    assert doc["docker"]["error"] == "docker_daemon_down"
    assert "docker_daemon_down" in doc["modes"]["local"]["blockers"]
    assert doc["docker"]["fix_hint"]


def test_preflight_port_busy_by_another_process(env):
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        port = sock.getsockname()[1]
        doc, _ = env.run("preflight", "--port", str(port))
    assert doc["port"] == {"number": port, "free": False, "owner": "other"}
    assert "port_busy" in doc["modes"]["local"]["blockers"]


def test_preflight_fresh_machine_with_credentials_recommends_local(env):
    doc, _ = env.run("preflight", "--port", str(_free_port()))
    assert doc["service"]["state"] == "not deployed"
    assert doc["modes"]["local"] == {"feasible": True, "blockers": []}
    assert doc["deriver"]["profile"] == "minimax" and doc["deriver"]["embeddings"] is True
    assert doc["credentials"]["OPENAI_API_KEY"] is True and doc["credentials"]["HONCHO_API_KEY"] is False
    assert doc["memory"]["built_in"] is True
    assert doc["recommendation"] == "local"


def test_preflight_without_llm_key_blocks_local(env):
    (env.home / ".env").write_text("TELEGRAM_BOT_TOKEN=tg-bot-SEEDED-0003\n", encoding="utf-8")
    doc, _ = env.run("preflight", "--port", str(_free_port()))
    assert "llm_credential_missing" in doc["modes"]["local"]["blockers"]
    (env.home / ".env").write_text("MINIMAX_API_KEY=mm-minimax-SEEDED-0002\n", encoding="utf-8")
    doc, _ = env.run("preflight", "--port", str(_free_port()))
    assert "embeddings_credential_missing" in doc["modes"]["local"]["blockers"]


def test_preflight_reports_an_installed_running_service(env, honcho_api):
    env.set_docker(daemon=True, compose="2.29.1", root_dir=str(env.tmp), containers=_running(),
                   volumes=["janitor-honcho-pgdata"], networks=["janitor-honcho-network"])
    doc, _ = env.run("preflight", "--port", str(honcho_api.port))
    assert doc["service"]["state"] == "running"
    assert doc["service"]["api_healthy"] is True
    assert doc["port"]["owner"] == "janitor-honcho-api"
    assert doc["service"]["volumes"]["janitor-honcho-pgdata"] is True
    assert doc["modes"]["local"]["feasible"] is True


def test_preflight_reports_an_existing_activation_without_leaking_secrets(env):
    (env.home / "config.yaml").write_text("memory:\n  provider: honcho\n", encoding="utf-8")
    (env.home / "honcho.json").write_text(json.dumps({"apiKey": HONCHO_JSON_SECRET, "hosts": {}}), encoding="utf-8")
    doc, _ = env.run("preflight", "--port", str(_free_port()))
    assert doc["memory"]["provider"] == "honcho"
    assert doc["recommendation"] == "already-active"
    assert doc["honcho_json"]["profile_file_exists"] is True and doc["honcho_json"]["has_api_key"] is True


# ── deploy ───────────────────────────────────────────────────────────────


def _forbidden(call: list[str]) -> bool:
    joined = " ".join(call)
    return (call[:1] in (["rm"], ["rmi"]) or "down" in call or "-v" in call or "--volumes" in call
            or "prune" in call or re.search(r"\bvolume (rm|prune)\b", joined) is not None
            or "--remove-orphans" in call or "--force-recreate" in call)


def test_deploy_is_idempotent_loopback_only_and_never_removes_volumes(env):
    env.set_docker(daemon=True, compose="2.29.1", root_dir=str(env.tmp), containers={}, volumes=[],
                   networks=[], after_up=_running(), serve_health=True)
    port = str(_free_port())
    first, _ = env.run("deploy", "--port", port, "--timeout", "10", "--interval", "0.2")
    second, _ = env.run("deploy", "--port", port, "--timeout", "10", "--interval", "0.2")
    assert first["ok"] and second["ok"]
    assert first["compose"] == "installed" and second["compose"] == "unchanged"
    assert first["llm_env"] == "generated" and second["llm_env"] == "unchanged"
    assert first["source"] == "cloned" and second["source"] == "present"
    assert len([c for c in env.calls("git") if c[0] == "clone"]) == 1
    calls = env.calls("docker")
    ups = [c for c in calls if "up" in c]
    assert len(ups) == 2 and all(c[-2:] == ["up", "-d"] for c in ups)
    assert not [c for c in calls if _forbidden(c)]
    assert env.docker()["up_env_port"] == port

    deployed = env.home / "docker" / "honcho-compose.yml"
    compose = yaml.safe_load(deployed.read_text(encoding="utf-8"))
    for spec in compose["services"].values():
        assert spec["container_name"].startswith("janitor-")
        assert all(p.startswith("127.0.0.1:") for p in spec.get("ports", []))
    llm_env = env.home / "docker" / "honcho-llm.env"
    assert oct(llm_env.stat().st_mode & 0o777) == "0o600"
    body = llm_env.read_text(encoding="utf-8")
    assert SECRETS["MINIMAX_API_KEY"] in body and SECRETS["OPENAI_API_KEY"] in body
    assert SECRETS["TELEGRAM_BOT_TOKEN"] not in body, "containers get only the LLM credentials"


def _db_env(env: Env) -> dict[str, str]:
    path = env.home / "docker" / "honcho-db.env"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    pairs = [line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines()
             if line and not line.startswith("#")]
    return {k: v for k, v in pairs}


def test_postgres_credentials_are_generated_per_install_and_never_shipped(tmp_path):
    """The repo is public: a credential in the shipped compose is shared by every install.
    Each install must get its own, and the containers must receive it only from that file."""
    shipped = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    for name, spec in shipped["services"].items():
        inline = spec.get("environment") or {}
        keys = {str(item).split("=", 1)[0] for item in inline} if isinstance(inline, list) else set(inline)
        assert not keys & {"POSTGRES_USER", "POSTGRES_PASSWORD", "DB_CONNECTION_URI"}, name

    creds = []
    for label in ("a", "b"):
        (tmp_path / label).mkdir()
        e = Env(tmp_path / label)
        e.write_env()
        e.set_docker(daemon=True, compose="2.29.1", root_dir=str(e.tmp), containers={}, volumes=[],
                     networks=[], after_up=_running(), serve_health=True)
        port = str(_free_port())
        first, proc = e.run("deploy", "--port", port, "--timeout", "10", "--interval", "0.2")
        before = (e.home / "docker" / "honcho-db.env").read_bytes()
        second, _ = e.run("deploy", "--port", port, "--timeout", "10", "--interval", "0.2")
        assert (first["db_credentials"], second["db_credentials"]) == ("generated", "unchanged")
        assert (e.home / "docker" / "honcho-db.env").read_bytes() == before, "a re-deploy keeps the credential"
        values = _db_env(e)
        user, password = values["POSTGRES_USER"], values["POSTGRES_PASSWORD"]
        assert f"//{user}:{password}@" in values["DB_CONNECTION_URI"], "API and database must agree"
        assert password not in proc.stdout + proc.stderr
        assert not [c for c in e.calls("docker") if password in " ".join(c)], "never in a process argv"
        assert password not in (e.home / "docker" / "honcho-compose.yml").read_text(encoding="utf-8")
        creds.append((user, password))
    assert creds[0][0] != creds[1][0] and creds[0][1] != creds[1][1]
    assert COMPOSE.read_text(encoding="utf-8").find(creds[0][1]) == -1


def test_an_existing_database_gets_its_shared_password_rotated_in_place(env):
    """Postgres ignores POSTGRES_PASSWORD once the volume is initialised, so an install made with
    the old shared credential keeps it until the deploy changes it inside the database. A failed
    rotation is reported, removes nothing, and the next deploy finishes it with the same password."""
    state = dict(daemon=True, compose="2.29.1", root_dir=str(env.tmp), containers={},
                 volumes=["janitor-honcho-pgdata"], networks=[], after_up=_running(), serve_health=True)
    env.set_docker(**state)
    port = str(_free_port())
    pre, _ = env.run("preflight", "--port", port)
    assert pre["service"]["db_credentials"] == "legacy-shared"

    env.set_docker(**state, exec_rc=1)
    failed, _ = env.run("deploy", "--port", port, "--timeout", "1", "--interval", "0.2", expect=1)
    assert failed["reason"] == "db_credential_sync_failed" and failed["db_credentials"] == "rotated"
    values = _db_env(env)
    assert values["POSTGRES_USER"] == _load_script().LEGACY_DB_USER, "the role that owns the data is kept"

    env.set_docker(**{**env.docker(), "exec_rc": 0})
    done, proc = env.run("deploy", "--port", port, "--timeout", "10", "--interval", "0.2")
    assert done["ok"] and done["db_credentials"] == "unchanged"
    assert _db_env(env) == values
    sql = env.docker()["exec_stdin"][-1]
    assert sql.strip() == f"ALTER ROLE \"{values['POSTGRES_USER']}\" WITH PASSWORD '{values['POSTGRES_PASSWORD']}';"
    assert values["POSTGRES_PASSWORD"] not in proc.stdout + proc.stderr
    calls = env.calls("docker")
    assert not [c for c in calls if _forbidden(c) or values["POSTGRES_PASSWORD"] in " ".join(c)]
    assert "janitor-honcho-pgdata" in env.docker()["volumes"]
    post, _ = env.run("preflight", "--port", port)
    assert post["service"]["db_credentials"] == "per-install"


def test_deploy_keeps_user_customised_files(env, honcho_api):
    docker_dir = env.home / "docker"
    docker_dir.mkdir()
    custom_compose = COMPOSE.read_text(encoding="utf-8") + "\n# my ollama tweak\n"
    (docker_dir / "honcho-compose.yml").write_text(custom_compose, encoding="utf-8")
    (docker_dir / "honcho-llm.env").write_text("LLM_OPENAI_API_KEY=mine\n", encoding="utf-8")
    _source_at(env, _load_script().HONCHO_GIT_SHA)
    env.set_docker(daemon=True, compose="2.29.1", root_dir=str(env.tmp), containers=_running(),
                   volumes=["janitor-honcho-pgdata"], networks=["janitor-honcho-network"])
    doc, _ = env.run("deploy", "--port", str(honcho_api.port), "--timeout", "10", "--interval", "0.2")
    assert doc["compose"] == "kept-user-file" and doc["llm_env"] == "kept-user-file"
    assert doc["db_credentials"] == "rotated", "the volume already exists: its role is kept"
    assert (docker_dir / "honcho-compose.yml").read_text(encoding="utf-8") == custom_compose
    assert (docker_dir / "honcho-llm.env").read_text(encoding="utf-8") == "LLM_OPENAI_API_KEY=mine\n"
    assert env.calls("git") == []


def _source_at(env: Env, head: str | None) -> Path:
    """Server code already in ``<root>/src/honcho``, with ``.git/HEAD`` = *head* (None: no .git)."""
    source = env.home / "src" / "honcho"
    source.mkdir(parents=True)
    (source / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    if head is not None:
        (source / ".git").mkdir()
        (source / ".git" / "HEAD").write_text(head + "\n", encoding="utf-8")
    return source


def _ups(env: Env) -> list[list[str]]:
    return [c for c in env.calls("docker") if "up" in c]


@pytest.mark.parametrize("head", ["legacy", "f" * 40, "ref: refs/heads/main", None])
def test_deploy_never_builds_server_code_at_another_commit_without_the_users_decision(env, head):
    """Plugins and server pinned to one commit (owner): code already there at another commit (an
    earlier clone of this skill, the user's own, unreadable) is reported, kept and not built."""
    script = _load_script()
    head = next(iter(script.LEGACY_SOURCE_SHAS)) if head == "legacy" else head
    _source_at(env, head)
    env.set_docker(daemon=True, compose="2.29.1", root_dir=str(env.tmp), containers={}, volumes=[],
                   networks=[], after_up=_running(), serve_health=True)
    port = str(_free_port())
    doc, proc = env.run("deploy", "--port", port, "--timeout", "10", "--interval", "0.2", expect=1)
    assert doc["reason"] == "source_not_at_pin" and doc["pin"] == script.HONCHO_GIT_SHA
    commit = head if head and len(head) == 40 else None
    assert doc["source_commit"] == commit and doc["earlier_skill_clone"] is (head in script.LEGACY_SOURCE_SHAS)
    assert "commit fijado" in proc.stderr
    assert _ups(env) == [] and env.calls("git") == [] and not (env.home / "docker").exists()
    pre, _ = env.run("preflight", "--port", port)
    assert pre["service"]["source_at_pin"] is False and pre["service"]["source_commit"] == commit
    # Accepting another commit than the one there does nothing either.
    env.run("deploy", "--port", port, "--accept-source", "a" * 40, "--timeout", "10", "--interval", "0.2", expect=1)
    assert _ups(env) == []
    if commit is None:
        return
    doc, _ = env.run("deploy", "--port", port, "--accept-source", commit.upper(), "--timeout", "10", "--interval", "0.2")
    assert doc["ok"] and doc["source"] == "present-accepted" and len(_ups(env)) == 1
    assert env.calls("git") == [], "the folder is never replaced"


def test_a_clone_that_does_not_land_on_the_pin_is_not_built(env):
    env.extra_env["FAKE_GIT_HEAD"] = "e" * 40
    env.set_docker(daemon=True, compose="2.29.1", root_dir=str(env.tmp), containers={}, volumes=[],
                   networks=[], after_up=_running(), serve_health=True)
    doc, _ = env.run("deploy", "--port", str(_free_port()), "--timeout", "10", "--interval", "0.2", expect=1)
    assert doc["reason"] == "source_not_at_pin" and doc["source_commit"] == "e" * 40
    assert _ups(env) == []


def test_local_activation_refuses_a_server_built_from_another_commit(env, honcho_api):
    env.install_plugin()
    _source_at(env, "f" * 40)
    (env.home / "config.yaml").write_text("memory:\n  provider: holographic\n", encoding="utf-8")
    before = _snapshot(env)
    doc, _ = env.run("activate", "--mode", "local", "--port", str(honcho_api.port), expect=1)
    assert doc["reason"] == "source_not_at_pin" and _snapshot(env) == before and honcho_api.calls == []
    doc, _ = env.run("activate", "--mode", "local", "--port", str(honcho_api.port), "--accept-source", "f" * 40)
    assert doc["ok"] and _provider(env) == "honcho"


def test_deploy_reports_the_failing_container_with_redacted_logs(env):
    broken = _running()
    broken["janitor-honcho-api"] = {"status": "exited", "health": None}
    env.set_docker(daemon=True, compose="2.29.1", root_dir=str(env.tmp), containers={}, volumes=[],
                   networks=[], after_up=broken,
                   logs=f"boot\nauth failed for key {SECRETS['OPENAI_API_KEY']}\nTraceback: boom")
    doc, _ = env.run("deploy", "--port", str(_free_port()), "--timeout", "1", "--interval", "0.2", expect=1)
    assert doc["reason"] == "health_timeout"
    failing = {f["container"]: f for f in doc["failing"]}
    assert "janitor-honcho-api" in failing
    assert any("Traceback: boom" in line for line in failing["janitor-honcho-api"]["log_tail"])
    assert not [c for c in env.calls("docker") if _forbidden(c)]


def test_deploy_refuses_without_docker_and_never_escalates(env):
    doc, _ = env.run("deploy", docker=False, expect=1)
    assert doc["reason"] == "docker_missing"
    assert not (env.home / "docker").exists()


# ── rebuild (the server an earlier release built -> the pinned one, data kept) ─


DB_PASSWORD = "c0ffee" * 8


def _old_install(env: Env, *, head: str | None = None, **docker) -> str:
    """What an earlier release of the skill left: its server clone, its deployed files and four
    running containers on the data volumes. Returns the old commit."""
    script = _load_script()
    head = head or next(iter(script.LEGACY_SOURCE_SHAS))
    _source_at(env, head)
    deploy_dir = env.home / "docker"
    deploy_dir.mkdir()
    (deploy_dir / "honcho-compose.yml").write_bytes(COMPOSE.read_bytes())
    (deploy_dir / "honcho-llm.env").write_text(f"{script.LLM_ENV_MARKER}\nAUTH_USE_AUTH=false\n", encoding="utf-8")
    (deploy_dir / "honcho-db.env").write_text(
        f"{script.DB_ENV_MARKER}\nPOSTGRES_USER=janitor_0a1b2c3d\nPOSTGRES_PASSWORD={DB_PASSWORD}\n"
        f"DB_CONNECTION_URI=postgresql+psycopg://janitor_0a1b2c3d:{DB_PASSWORD}@honcho-database:5432/honcho\n",
        encoding="utf-8")
    env.set_docker(**{"daemon": True, "compose": "2.29.1", "root_dir": str(env.tmp), "containers": _running(),
                      "volumes": ["janitor-honcho-pgdata", "janitor-honcho-redis-data", "janitor-honcho-api-data"],
                      "networks": ["janitor-honcho-network"], "db_revision": "e4eba9cfaa6f", **docker})
    return head


def _rebuild(env: Env, *args: str, expect: int | None = 0):
    return env.run("rebuild", "--port", str(_free_port()), "--timeout", "4", "--interval", "0.2", *args,
                   expect=expect)


def _changes(env: Env) -> list[list[str]]:
    """Docker calls that change something (everything but the read-only probes)."""
    return [c for c in env.calls("docker") if c[:1] not in (["info"], ["inspect"], ["logs"])
            and c[:2] not in (["volume", "inspect"], ["network", "inspect"], ["compose", "version"])]


def test_rebuild_without_the_users_confirmation_only_shows_the_plan(env):
    """Owner decision (2026-12-14): the old server is rebuilt only after the user saw the plan:
    what is rebuilt, the volumes kept, where the backup goes, how long, and that it is one way."""
    old = _old_install(env)
    pre, proc = env.run("preflight")
    assert pre["service"]["rebuild_available"] is True and "rebuild" in proc.stderr
    for confirm in ((), ("--confirm", _load_script().HONCHO_GIT_SHA), ("--confirm", "a" * 40)):
        doc, _ = _rebuild(env, *confirm)
        assert doc["ok"] and doc["confirmed"] is False
        plan = doc["plan"]
        assert plan["from_commit"] == old and plan["to_commit"] == _load_script().HONCHO_GIT_SHA
        assert plan["one_way"] is True and plan["volumes_removed"] is False
        assert set(plan["volumes_kept"]) == {"janitor-honcho-pgdata", "janitor-honcho-redis-data", "janitor-honcho-api-data"}
        assert plan["backup"].startswith(str(env.home / ".backup" / "honcho-")) and plan["estimate"]
    assert _changes(env) == [] and env.calls("git") == []
    assert (env.home / "src" / "honcho" / ".git" / "HEAD").read_text(encoding="utf-8").strip() == old


def test_rebuild_backs_up_the_database_first_and_builds_the_pin_keeping_the_volumes(env):
    old = _old_install(env, up_sequence=[{"containers": _running(), "serve": True, "db_revision": "b8c2e4f1a9d3"}])
    doc, _ = _rebuild(env, "--confirm", old.upper())
    pin = _load_script().HONCHO_GIT_SHA
    assert doc["ok"] and doc["confirmed"] and doc["volumes_removed"] is False
    assert doc["before"] == doc["after"] | {"revision": "e4eba9cfaa6f"} and doc["after"]["revision"] == "b8c2e4f1a9d3"
    dump = Path(doc["backup"])
    assert dump.parent.parent == env.home / ".backup" and dump.read_text(encoding="utf-8").startswith("PGDMP")
    assert oct(dump.stat().st_mode & 0o777) == "0o600"
    # The old code and image are kept aside, never deleted; the new clone is at the pin.
    src = env.home / "src"
    previous = [p for p in src.iterdir() if p.name.startswith("honcho.anterior-")]
    assert len(previous) == 1 and (previous[0] / ".git" / "HEAD").read_text(encoding="utf-8").strip() == old
    assert (src / "honcho" / ".git" / "HEAD").read_text(encoding="utf-8").strip() == pin
    assert env.docker()["tags"] == [["janitor-honcho:local", "janitor-honcho:anterior"]]
    assert {str(previous[0]), str(dump)} <= set(doc["kept"])
    # Order: old image kept, API and deriver stopped, backup, build, start. Nothing removed.
    calls = _changes(env)

    def step(pred) -> int:
        return next(i for i, c in enumerate(calls) if pred(c))

    tag = step(lambda c: c[:2] == ["image", "tag"])
    stop = step(lambda c: "stop" in c)
    dump_at = step(lambda c: "pg_dump" in " ".join(c))
    build = step(lambda c: "build" in c)
    up = step(lambda c: c[-2:] == ["up", "-d"])
    assert tag < stop < dump_at < build < up
    assert calls[stop][-2:] == ["honcho-api", "honcho-deriver"]
    assert not [c for c in env.calls("docker") if _forbidden(c)]
    assert set(env.docker()["volumes"]) >= {"janitor-honcho-pgdata", "janitor-honcho-redis-data", "janitor-honcho-api-data"}
    assert not [c for c in env.calls("docker") if DB_PASSWORD in " ".join(c)], "never in a process argv"


def test_a_rebuild_that_fails_after_migrating_puts_back_the_backup_and_the_old_server(env):
    """The migration is one way (the old server refuses the migrated schema): a failed rebuild
    restores the dump into a new ``honcho`` database, keeps the migrated one renamed, and starts
    the old image from the old code. An early compose had no ``image:``: its API image is
    ``docker-honcho-api``, and that is the one kept and put back."""
    early_api = {"status": "running", "health": "healthy", "image": "docker-honcho-api"}
    old = _old_install(env, containers={**_running(), "janitor-honcho-api": early_api}, up_sequence=[
        {"containers": {**_running(), "janitor-honcho-api": {"status": "exited", "health": None}},
         "db_revision": "b8c2e4f1a9d3"},
        {"containers": _running(), "serve": True}])
    doc, _ = _rebuild(env, "--confirm", old, expect=1)
    assert doc["reason"] == "rebuild_failed" and doc["step"] == "health"
    assert doc["restored_database"] is True and doc["restarted_previous"] is True
    assert doc["previous_probe"]["revision"] == "e4eba9cfaa6f" and doc["volumes_removed"] is False
    state = env.docker()
    assert state["restored_bytes"] == len("PGDMP fake dump of honcho")
    sql = "".join(state.get("exec_stdin", []))
    assert f"ALTER DATABASE honcho RENAME TO {doc['failed_database']};" in sql and "CREATE DATABASE honcho;" in sql
    assert "DROP" not in sql.upper(), "the database the new server touched is kept, renamed"
    src = env.home / "src"
    assert (src / "honcho" / ".git" / "HEAD").read_text(encoding="utf-8").strip() == old
    assert [p.name.split("-")[0] for p in src.iterdir() if p.name != "honcho"] == ["honcho.fallida"]
    assert state["tags"] == [["docker-honcho-api", "janitor-honcho:anterior"],
                             ["janitor-honcho:anterior", "janitor-honcho:local"]]
    assert not [c for c in env.calls("docker") if _forbidden(c)]


def test_a_rebuild_whose_backup_fails_changes_nothing_and_restarts_the_old_server(env):
    old = _old_install(env, dump_rc=1)
    doc, _ = _rebuild(env, "--confirm", old, expect=1)
    assert doc["reason"] == "backup_failed" and doc["restarted_previous"] is True
    assert (env.home / "src" / "honcho" / ".git" / "HEAD").read_text(encoding="utf-8").strip() == old
    assert [p.name for p in (env.home / "src").iterdir()] == ["honcho"] and env.calls("git") == []
    calls = _changes(env)
    assert not [c for c in calls if "build" in c] and calls[-1][-2:] == ["up", "-d"]


@pytest.mark.parametrize("case,reason", [("pin", "already_at_pin"), ("other", "source_not_ours"),
                                         ("user_compose", "compose_not_ours")])
def test_rebuild_is_only_for_the_server_an_earlier_release_of_the_skill_built(env, case, reason):
    head = {"pin": _load_script().HONCHO_GIT_SHA, "other": "f" * 40}.get(case)
    old = _old_install(env, head=head)
    if case == "user_compose":
        with (env.home / "docker" / "honcho-compose.yml").open("a", encoding="utf-8") as fh:
            fh.write("# mío\n")
    doc, _ = _rebuild(env, "--confirm", old, expect=1)
    assert doc["reason"] == reason and _changes(env) == []
    pre, _ = env.run("preflight")
    assert pre["service"]["rebuild_available"] is (case == "user_compose")


# ── plugin (catalog entry, pinned commit) ────────────────────────────────


def test_the_plugin_pin_is_the_reviewed_catalog_entry():
    """Janitor installs Honcho through Hermes' catalog (decision D8): the commit it pins must
    be the one the catalog entry reviewed, from the same repository and subdirectory, or the
    install is a custom source outside the catalog's review. An upstream sync that moves the
    catalog pin fails here until the Janitor pin is reviewed and moved with it."""
    script = _load_script()
    entry = yaml.safe_load((REPO_ROOT / "plugin-catalog" / "honcho.yaml").read_text(encoding="utf-8"))
    assert re.fullmatch(r"[0-9a-f]{40}", script.PLUGIN_SHA)
    assert (entry["repo"], entry.get("subdir"), entry["sha"]) == (
        script.PLUGIN_REPO, script.PLUGIN_SUBDIR, script.PLUGIN_SHA)
    assert entry["category"] == "memory"


def test_install_plugin_runs_the_engine_install_at_the_pin_once(env):
    before = _snapshot(env)
    pre, _ = env.run("preflight", "--port", str(_free_port()))
    assert pre["plugin"]["installed"] is False and pre["plugin"]["blockers"] == []
    first = env.install_plugin()
    second, _ = env.run("install-plugin")
    pin = _load_script().PLUGIN_SHA
    assert first["plugin_action"] == "installed" and second["plugin_action"] == "present"
    assert first["enabled"] is False and first["dependencies"] == "on_activate"
    assert second["plugin"]["at_pin"] is True and second["plugin"]["revision"] == pin
    # One download, at the pinned commit, disabled and without dependencies (activation does those).
    assert env.calls("janitor") == [["plugins", "install", "honcho", "--ref", pin, "--no-deps"]]
    assert _snapshot(env) == before, "downloading the plugin changes no setting"


def test_a_plugin_that_is_not_at_the_pin_is_reported_and_never_activated(env, honcho_api):
    pin = _load_script().PLUGIN_SHA
    env.extra_env["FAKE_JANITOR_REVISION"] = "d" * 40
    (env.home / "config.yaml").write_text("memory:\n  provider: holographic\n", encoding="utf-8")
    before = _snapshot(env)
    doc, _ = env.run("install-plugin", expect=1)
    assert doc["reason"] == "plugin_not_at_pin" and doc["plugin_action"] == "installed"
    assert doc["plugin"]["revision"] == "d" * 40 and doc["plugin"]["pin"] == pin and doc["enabled"] is False
    again, _ = env.run("install-plugin", expect=1)
    assert again["reason"] == "plugin_not_at_pin" and again["plugin_action"] == "present"
    assert len(env.calls("janitor")) == 1, "never replaced"
    doc, _ = env.run("activate", "--mode", "local", "--port", str(honcho_api.port), expect=1)
    assert doc["reason"] == "plugin_not_at_pin" and _snapshot(env) == before and honcho_api.calls == []
    doc, _ = env.run("activate", "--mode", "local", "--port", str(honcho_api.port),
                     "--accept-plugin-revision", "c" * 40, expect=1)
    assert doc["reason"] == "plugin_not_at_pin" and _snapshot(env) == before
    doc, _ = env.run("activate", "--mode", "local", "--port", str(honcho_api.port), "--accept-plugin-revision", "d" * 40)
    assert doc["ok"] and _provider(env) == "honcho"


def test_install_plugin_failure_is_reported_with_its_log(env):
    env.extra_env["FAKE_JANITOR_FAIL"] = "1"
    doc, _ = env.run("install-plugin", expect=1)
    assert doc["reason"] == "plugin_install_failed" and doc["plugin"]["installed"] is False
    assert any("unable to access" in line for line in doc["log"])


# ── activate / verify / rollback ─────────────────────────────────────────


def test_activation_without_the_plugin_is_refused_and_touches_nothing(env, honcho_api):
    (env.home / "config.yaml").write_text("memory:\n  provider: holographic\n", encoding="utf-8")
    before = _snapshot(env)
    doc, _ = env.run("activate", "--mode", "local", "--port", str(honcho_api.port), expect=1)
    assert doc["reason"] == "plugin_not_installed"
    assert _snapshot(env) == before
    assert honcho_api.calls == []


def test_activation_is_refused_when_verification_fails_and_touches_nothing(env):
    env.install_plugin()
    (env.home / "config.yaml").write_text("memory:\n  provider: holographic\n", encoding="utf-8")
    (env.home / "honcho.json").write_text('{"peerName": "me", "hosts": {"hermes": {"aiPeer": "x"}}}\n',
                                          encoding="utf-8")
    before = _snapshot(env)
    doc, _ = env.run("activate", "--mode", "local", "--port", str(_free_port()), expect=1)
    assert doc["reason"] == "verification_failed"
    assert _snapshot(env) == before
    assert not (env.home / "janitor" / "honcho" / "state.json").exists()


def test_cloud_activation_without_a_launcher_credential_is_refused(env):
    # No HONCHO_API_KEY and no apiKey / OAuth grant in honcho.json: refuse, write nothing.
    env.install_plugin()
    (env.home / "honcho.json").write_text(json.dumps({"hosts": {"hermes": {"aiPeer": "x"}}}), encoding="utf-8")
    before = _snapshot(env)
    doc, _ = env.run("activate", "--mode", "cloud", expect=1)
    assert doc["reason"] == "failsafe_would_block"
    assert _snapshot(env) == before


def _load_script():
    import importlib.util

    spec = importlib.util.spec_from_file_location("janitor_honcho_setup_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("honcho_json,gate", [
    # What `cloud-login` stores: an OAuth grant (access token as apiKey + refresh block).
    ({"hosts": {"hermes": {"apiKey": HONCHO_JSON_SECRET, "oauth": {"refreshToken": "rt-SEEDED-77777"}}}}, True),
    ({"hosts": {"hermes": {"oauth": {"refreshToken": "rt-SEEDED-77777"}}}}, True),
    ({"apiKey": HONCHO_JSON_SECRET}, True),
    ({"hosts": {"hermes": {"aiPeer": "x"}}}, False),
])
def test_cloud_gate_agrees_with_the_launcher_fail_safe(env, monkeypatch, honcho_json, gate):
    """An OAuth-only cloud setup passes the gate exactly when the launcher would start with it."""
    script = _load_script()
    (env.home / "honcho.json").write_text(json.dumps(honcho_json), encoding="utf-8")
    for name, value in env.env().items():
        monkeypatch.setenv(name, value)
    for name in ("HONCHO_API_KEY", "HONCHO_BASE_URL", "HONCHO_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(Path, "home", lambda: env.tmp)
    assert script.launcher_gate(script.resolve_homes(), "cloud") is gate

    result = _launcher_fail_safe(env.tmp, config="memory:\n  provider: honcho\n")
    assert (result.returncode == 0) is gate, result.stderr[-2000:]


def test_local_activation_backs_up_a_user_edited_honcho_json(env, honcho_api):
    env.install_plugin()
    (env.home / "config.yaml").write_text("memory:\n  provider: holographic\n", encoding="utf-8")
    user_json = {"peerName": "reck", "dialecticCadence": 7,
                 "hosts": {"hermes": {"aiPeer": "Janitor", "workspace": "mine", "recallMode": "tools"}}}
    original = json.dumps(user_json, indent=4).encode()
    (env.home / "honcho.json").write_bytes(original)

    doc, _ = env.run("activate", "--mode", "local", "--port", str(honcho_api.port))
    assert doc["ok"] and doc["takes_effect"] == "next_session"
    assert doc["post_check"]["ok"] is True
    assert Path(doc["honcho_json_backup"]).read_bytes() == original
    # Written through the plugin's own writer: the user's settings land in this profile's
    # block (schema 2), next to the local server's URL.
    written = json.loads((env.home / "honcho.json").read_text(encoding="utf-8"))
    block = written["hosts"]["hermes"]
    assert block["schemaVersion"] == 2
    assert block["baseUrl"] == f"http://127.0.0.1:{honcho_api.port}"
    assert block["dialecticCadence"] == 7 and block["peerName"] == "reck"
    assert block["workspace"] == "mine" and block["aiPeer"] == "Janitor"
    assert _provider(env) == "honcho"
    env_text = (env.home / ".env").read_text(encoding="utf-8")
    assert f"HONCHO_BASE_URL=http://127.0.0.1:{honcho_api.port}" in env_text
    assert all(f"{k}={v}" in env_text for k, v in SECRETS.items())
    posts = [c for c in honcho_api.calls if c[0] == "POST"]
    assert ("POST", "/v3/workspaces", {"id": "mine"}) in posts
    assert ("POST", "/v3/workspaces/mine/peers", {"id": "Janitor"}) in posts


def test_rollback_restores_the_previous_provider_and_keeps_data(env, honcho_api):
    env.install_plugin()
    (env.home / "config.yaml").write_text("memory:\n  provider: holographic\n", encoding="utf-8")
    env.set_docker(daemon=True, compose="2.29.1", root_dir=str(env.tmp), containers=_running(),
                   volumes=["janitor-honcho-pgdata"], networks=["janitor-honcho-network"])
    env.run("activate", "--mode", "local", "--port", str(honcho_api.port))
    assert _provider(env) == "honcho"

    doc, _ = env.run("rollback", "--stop-containers")
    assert doc["ok"] and doc["volumes_removed"] is False
    assert _provider(env) == "holographic"
    assert "HONCHO_BASE_URL" not in (env.home / ".env").read_text(encoding="utf-8")
    assert (env.home / "honcho.json").exists()
    assert (env.home / "plugins" / "honcho" / "__init__.py").is_file(), "rollback keeps the plugin"
    assert any("plugins/honcho" in item for item in doc["kept_on_disk"])
    calls = env.calls("docker")
    assert ["stop", *CONTAINERS] in calls
    assert not [c for c in calls if _forbidden(c)]
    assert "janitor-honcho-pgdata" in env.docker()["volumes"]


def test_rollback_without_an_activation_record_changes_nothing(env):
    (env.home / "config.yaml").write_text("memory:\n  provider: honcho\n", encoding="utf-8")
    before = _snapshot(env)
    doc, _ = env.run("rollback", expect=1)
    assert doc["reason"] == "no_activation_record"
    assert _snapshot(env) == before


def _launcher_fail_safe(root: Path, config: str | None = None) -> subprocess.CompletedProcess:
    if config is not None:
        (root / ".janitor" / "config.yaml").write_text(config, encoding="utf-8")
    code = "import janitor.cli as launcher; launcher._owasp_honcho_fail_safe(); print('PASSED')"
    env = launcher_env(root)
    env = {k: v for k, v in env.items() if not k.startswith("HONCHO_")}
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env,
                          cwd=str(root), timeout=180, check=False)


def test_seeded_home_activation_passes_the_launcher_fail_safe(env, honcho_api):
    from janitor.seed import ensure_home

    ensure_home(env.home)
    env.write_env()
    env.install_plugin()
    doc, _ = env.run("activate", "--mode", "local", "--port", str(honcho_api.port))
    assert doc["ok"] and _provider(env) == "honcho"
    # Built from the shipped template: one schema-2 block for this profile, with the user's
    # peer name and the template's identity; no placeholder, no foreign host, no top-level keys.
    written = json.loads((env.home / "honcho.json").read_text(encoding="utf-8"))
    template = json.loads((REPO_ROOT / "assets" / "janitor" / "honcho.json").read_text(encoding="utf-8"))
    assert list(written) == ["hosts"] and list(written["hosts"]) == ["hermes"]
    block = written["hosts"]["hermes"]
    assert block["peerName"] == "tester" and block["schemaVersion"] == 2
    assert {k: block[k] for k in ("aiPeer", "workspace")} == {
        k: template["hosts"]["hermes"][k] for k in ("aiPeer", "workspace")}

    result = _launcher_fail_safe(env.tmp)
    assert result.returncode == 0 and "PASSED" in result.stdout, result.stderr[-2000:]

    # Control: the same home without the URL activation wrote (.env and honcho.json) trips it.
    env_file = env.home / ".env"
    env_file.write_text("".join(l for l in env_file.read_text(encoding="utf-8").splitlines(True)
                                if not l.startswith("HONCHO_BASE_URL=")), encoding="utf-8")
    written = json.loads((env.home / "honcho.json").read_text(encoding="utf-8"))
    written.pop("baseUrl", None)
    for block in written.get("hosts", {}).values():
        block.pop("baseUrl", None)
    (env.home / "honcho.json").write_text(json.dumps(written), encoding="utf-8")
    blocked = _launcher_fail_safe(env.tmp)
    assert blocked.returncode == 1 and "janitor memory off" in blocked.stderr


def _honcho_setup_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("janitor_honcho_setup_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_port_published_on_every_address_is_busy():
    """Docker publishes the API port on 0.0.0.0. With SO_REUSEADDR a bind to 127.0.0.1 alone
    shares that port on macOS and takes it over on Windows, so the bind said "free" there."""
    import socket

    port_free = _honcho_setup_module().port_free
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("0.0.0.0", 0))
        listener.listen()
        assert port_free(listener.getsockname()[1]) is False


def test_a_port_left_in_time_wait_by_a_stopped_api_is_free():
    import socket

    port_free = _honcho_setup_module().port_free
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # as a real server (uvicorn) sets it
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    client = socket.create_connection(("127.0.0.1", port))
    served, _ = listener.accept()
    served.close()  # the API closes first: its side of the connection stays in TIME_WAIT
    listener.close()
    client.close()

    assert port_free(port) is True
