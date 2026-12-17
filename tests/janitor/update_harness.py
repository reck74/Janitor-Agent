"""``janitor update`` test harness: real git, the real core and lock, simulated children.

``Repo`` is a local bare origin, a seed clone that publishes to it and the install
checkout; :class:`FakeChildren` stands in for ``janitor/update_child.py`` (``_run_child``,
the core's single seam) and models what each step does to the install: the selected
dependency generation follows the tree the last ``sync`` saw, a ``prepare`` with ``pause``
stops the gateway and a ``resume`` starts it. The fixtures ``env``, ``repo`` and
``children`` that wire them in live in ``tests/janitor/conftest.py``.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import janitor.update_core as juc
from janitor.release_channel import RELEASE_BRANCH

BRANCH = RELEASE_BRANCH


def git(cwd: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {result.stderr}")
    return result.stdout.strip()


class Repo:
    """Origin (bare), a seed clone that publishes, and the install checkout."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.origin = base / "origin.git"
        self.seed = base / "seed"
        self.root = base / "hermes-agent"
        git(base, "init", "--bare", "-b", BRANCH, str(self.origin))
        git(base, "init", "-b", BRANCH, str(self.seed))
        self.first = self.publish("tracked.txt", "v1\n", "one")
        git(base, "clone", "-b", BRANCH, str(self.origin), str(self.root))

    def publish(self, name: str, content: str, message: str, branch: str = BRANCH) -> str:
        git(self.seed, "checkout", "-q", "-B", branch)
        path = self.seed / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        git(self.seed, "add", "-f", "--", name)  # -f: a published path may be one users ignore
        git(self.seed, "commit", "-q", "-m", message)
        git(self.seed, "push", "-q", "-f", str(self.origin), f"{branch}:{branch}")
        return git(self.seed, "rev-parse", "HEAD")

    def head(self) -> str:
        return git(self.root, "rev-parse", "HEAD")

    def branch(self) -> str | None:
        out = git(self.root, "symbolic-ref", "-q", "HEAD", check=False)
        return out or None

    def transaction(self) -> dict | None:
        path = self.root / ".git" / "janitor-update-transaction.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


class FakeChildren:
    """Stand-in for ``janitor/update_child.py``: same result shapes, effects modelled.

    ``fail[step]`` is a predicate on the HEAD the step runs at; when true the step returns
    a failure as the real one does.
    """

    def __init__(self, repo: Repo, home: Path) -> None:
        self.repo = repo
        self.home = home
        self.selected = f"gen-{repo.head()}"
        self.gateway_running = True
        self.calls: list[tuple[str, str, dict]] = []
        self.fail: dict[str, object] = {}
        self.observed: dict[str, object] = {}
        self.interrupt_at: str | None = None

    def _failing(self, step: str, head: str) -> bool:
        rule = self.fail.get(step)
        return bool(rule(head) if callable(rule) else rule)

    def __call__(self, step, root, payload, *, python=None, env=None, timeout=None):
        head = self.repo.head()
        self.calls.append((step, head, dict(payload)))
        if step in ("prepare", "probe", "finish", "resume"):
            assert env, f"{step} must run with the dependency environment"
        if self.interrupt_at == step:
            self.interrupt_at = None  # once: the rollback runs the same step again
            raise KeyboardInterrupt
        launch = {"python": sys.executable, "env": {"FAKE_ENV": "1"}}
        if step == "state":
            return {"ok": True, "selection": self.selected, **launch}
        if step == "sync":
            if self._failing("sync", head):
                return {"ok": False, "failed_step": "python_deps", "error": "sin red"}
            self.selected = f"gen-{head}"
            return {"ok": True, "selection": self.selected, **launch}
        if step == "prepare":
            result = {"ok": True, "token": None, "backup": None}
            if payload.get("pause"):
                self.gateway_running = False
                result["token"] = {"platform": "posix", "resume_needed": True}
                result["paused"] = [{"pid": 41, "home": str(self.home), "unit": "hermes-gateway"}]
            if self._failing("prepare", head):
                return {**result, "ok": False, "failed_step": "gateway_pause", "error": "no se pudo"}
            return result
        if step == "probe":
            if self._failing("probe", head):
                return {"ok": False, "failed_step": "probe", "error": "ImportError: roto"}
            assert payload.get("selection") == self.selected
            return {"ok": True, "selection": self.selected}
        if step == "finish":
            if self._failing("finish", head):
                return {"ok": False, "failed_step": "node_deps", "error": "fallaron: tui", "warnings": []}
            return {"ok": True, "warnings": []}
        if step == "resume":
            self.observed["exit_code_before_resume"] = (self.home / ".update_exit_code").exists()
            self.observed["engine_signal_at_resume"] = (self.home / ".update_engine_committed").exists()
            if payload.get("token"):
                self.gateway_running = True
            if self._failing("resume", head):
                return {"ok": False, "failed_step": "gateway_restart", "error": "x",
                        "stale": [{"pid": 7, "profile": "coder"}], "down": [], "notices": []}
            return {"ok": True, "down": [], "stale": [], "notices": []}
        raise AssertionError(f"unknown step {step}")

    def steps(self) -> list[str]:
        return [call[0] for call in self.calls]


def update(*argv: str) -> int:
    return juc.run_janitor_update(juc.parse_update_args(list(argv)))
