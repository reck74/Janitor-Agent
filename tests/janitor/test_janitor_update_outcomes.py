"""``janitor update``: what a run leaves for the next one (transaction record, markers).

The parent writes ``<git dir>/janitor-update-transaction.json`` before each mutation;
the next run settles it before anything else. Real git; the children are simulated
(harness in test_janitor_update_core).
"""

from __future__ import annotations

import json

from tests.janitor.test_janitor_update_core import (
    BRANCH,
    children,
    env,
    git,
    repo,
    update,
)

import janitor.update_core as juc


def _write_tx(repo, **fields) -> None:
    tx = {"schema": 1, "run_id": "dead", "phase": "prepared", "root": str(repo.root), "branch": BRANCH,
          "pre": repo.head(), "target": repo.head(), "selection": f"gen-{repo.head()}", "stashes": [],
          "rescue_refs": [], "gateway": None, "paused": [], "committed": None, "pending": None}
    tx.update(fields)
    (repo.root / ".git" / "janitor-update-transaction.json").write_text(json.dumps(tx), encoding="utf-8")


def test_the_record_is_written_before_the_checkout_moves(repo, children):
    pre = repo.head()
    new = repo.publish("new.txt", "nuevo\n", "two")
    seen = {}
    original = children.__call__

    def spy(step, root, payload, **kw):
        if step == "sync" and "tx" not in seen:
            seen["tx"] = repo.transaction()
        return original(step, root, payload, **kw)

    juc._run_child = spy  # restored by the children fixture's monkeypatch
    assert update() == 0

    tx = seen["tx"]
    assert tx["pre"] == pre and tx["target"] == new and tx["selection"] == f"gen-{pre}"
    assert tx["phase"] == "syncing" and tx["gateway"]["platform"] == "posix"


def test_a_committed_run_carries_its_paused_gateways_and_stash_into_the_retry(repo, children):
    new = repo.publish("new.txt", "nuevo\n", "two")
    git(repo.root, "fetch", "-q", "origin")
    git(repo.root, "reset", "-q", "--hard", new)
    (repo.root / "tracked.txt").write_text("mi cambio\n", encoding="utf-8")
    git(repo.root, "stash", "push", "-q", "-m", "autostash")
    stash = git(repo.root, "rev-parse", "refs/stash")
    children.gateway_running = False
    _write_tx(repo, phase="committed", committed=new, pending="config_migration", target=new,
              stashes=[stash], gateway={"platform": "posix", "resume_needed": True},
              paused=[{"pid": 1, "home": "x"}])

    assert update() == 0

    assert repo.head() == new
    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "mi cambio\n"
    assert children.gateway_running
    assert "finish" in children.steps()
    assert repo.transaction() is None


def test_a_rollback_pending_before_the_move_only_reverifies(repo, children, capsys):
    pre = repo.head()
    _write_tx(repo, phase="paused", gateway={"platform": "posix", "resume_needed": True},
              paused=[{"pid": 1, "home": "x"}])
    children.gateway_running = False

    assert update() == 0

    assert repo.head() == pre
    assert children.gateway_running  # what the dead run paused is resumed
    assert children.steps()[:2] == ["state", "probe"]
    assert repo.transaction() is None
    assert "quedó a medias" in capsys.readouterr().out


def test_an_unreadable_record_stops_before_touching_anything(repo, children, capsys):
    (repo.root / ".git" / "janitor-update-transaction.json").write_text("{roto", encoding="utf-8")
    before = repo.head()
    repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 1

    assert repo.head() == before and children.calls == []
    assert "dañado" in capsys.readouterr().out


def test_a_stash_named_by_an_older_incomplete_marker_is_restored(repo, children, env):
    _base, home = env
    (repo.root / "tracked.txt").write_text("de antes\n", encoding="utf-8")
    git(repo.root, "stash", "push", "-q", "-m", "viejo")
    stash = git(repo.root, "rev-parse", "refs/stash")
    (home / "update-incomplete.json").write_text(json.dumps({"stash_ref": stash, "failed_step": "x"}),
                                                 encoding="utf-8")
    repo.publish("new.txt", "nuevo\n", "two")

    assert update() == 0

    assert (repo.root / "tracked.txt").read_text(encoding="utf-8") == "de antes\n"
    assert not (home / "update-incomplete.json").exists()


def test_success_clears_a_leftover_incomplete_marker(repo, children, env):
    _base, home = env
    (home / "update-incomplete.json").write_text(json.dumps({"stash_ref": None, "failed_step": "x"}),
                                                 encoding="utf-8")

    assert update() == 0

    assert not (home / "update-incomplete.json").exists()


def test_result_never_mentions_hermes(repo, children, capsys):
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["sync"] = lambda head: head == new

    update()

    out = capsys.readouterr().out.replace(str(repo.base), "<tmp>")  # paths are not product text
    assert "hermes" not in out.lower()
