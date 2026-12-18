"""Fixtures shared by the ``janitor update`` tests (harness: ``update_harness.py``), and the
project's package metadata every Janitor test needs (``project_metadata.py``).

``env`` isolates git and the home, ``repo`` points the core at a temporary checkout and
``children`` replaces the core's child processes. A test file that defines a fixture of
the same name keeps its own.
"""

from __future__ import annotations

import pytest

import janitor.update_core as juc
from tests.janitor.project_metadata import ensure_project_metadata
from tests.janitor.update_harness import FakeChildren, Repo

# What an install's environment has and the test environment does not: the project's entry
# points (the Janitor plugin, the `janitor` script). See tests/janitor/project_metadata.py.
ensure_project_metadata()


@pytest.fixture
def env(tmp_path, monkeypatch):
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("", encoding="utf-8")
    for key, value in {
        "GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }.items():
        monkeypatch.setenv(key, value)
    home = tmp_path / "home" / ".janitor"
    home.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr(juc, "get_hermes_home", lambda: home)
    from hermes_cli import update_lock

    monkeypatch.setattr(update_lock, "CHECKOUT_CONTENTION_WAIT_SECONDS", 0.1)
    return tmp_path, home


@pytest.fixture
def repo(env, monkeypatch) -> Repo:
    base, _home = env
    made = Repo(base)
    monkeypatch.setattr(juc, "PROJECT_ROOT", made.root)
    return made


@pytest.fixture
def children(repo, env, monkeypatch) -> FakeChildren:
    fake = FakeChildren(repo, env[1])
    monkeypatch.setattr(juc, "_run_child", fake)
    return fake
