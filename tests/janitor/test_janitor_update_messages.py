"""``janitor update``: what the user reads says what happened (real-install review, F10-46).

Real git and lock; the steps' children are simulated (``update_harness``). Each test reads
the output of a run and checks it neither claims something that did not happen nor leaves
out what the user has to do.
"""

from __future__ import annotations

import json

import janitor.update_core as juc
from tests.janitor.update_harness import git, update


def test_nothing_to_move_says_it_checked_the_install_not_that_it_updated(repo, children, capsys):
    head = repo.head()

    assert update() == 0

    out = capsys.readouterr().out
    assert "Ya estabas en la versión" in out and head[:10] in out
    assert "actualizado" not in out and "Reinicia" not in out and "gateway" not in out.lower()


def test_local_changes_that_clash_end_with_where_they_are_and_how_to_get_them_back(repo, children, capsys):
    (repo.root / "tracked.txt").write_text("mi versión\n", encoding="utf-8")
    (repo.root / "suelto.txt").write_text("sin seguimiento\n", encoding="utf-8")
    new = repo.publish("tracked.txt", "versión oficial\n", "two")

    assert update() == 1

    out = capsys.readouterr().out
    closing = out[out.rindex("✗ El motor ya está en la versión nueva"):]
    assert new[:10] in closing and "no se reaplicaron" in closing
    assert "tracked.txt" in closing  # what git says clashes
    saved = git(repo.root, "for-each-ref", "--format=%(objectname)", "refs/janitor/update-stash/").split()
    assert saved and all(f"git stash apply {sha}" in closing for sha in saved)


def test_a_commit_the_channel_never_published_is_a_refusal_with_its_reason(repo, children, tmp_path, monkeypatch):
    result = tmp_path / "result.json"
    monkeypatch.setenv(juc.RESULT_FILE_ENV, str(result))
    foreign = repo.publish("fuera.txt", "x\n", "elsewhere", branch="other")

    assert update("--commit", foreign) == 2

    assert json.loads(result.read_text(encoding="utf-8"))["reason"] == "not_published"


def test_an_engine_error_is_shown_without_its_cut_tail_and_with_janitors_commands(repo, children, monkeypatch, capsys):
    new = repo.publish("new.txt", "nuevo\n", "two")
    error = ("no se pudieron instalar las dependencias: venv: uv sync exited 2: /janitor-e2e/cortado/workspace\n"
             "error: Failed to download `idna==3.99`\n"
             "  cause: Request failed after 3 retries\n"
             "hint: `idna` was included because ... — retry, or run `hermes pm doctor`")
    real = children.__call__

    def child(step, root, payload, **kw):
        if step == "sync" and repo.head() == new:
            children.calls.append((step, new, payload))
            return {"ok": False, "failed_step": "python_deps", "error": error}
        return real(step, root, payload, **kw)

    monkeypatch.setattr(juc, "_run_child", child)

    assert update() == 1

    out = capsys.readouterr().out
    assert "`janitor pm doctor`" in out and "hermes pm doctor" not in out
    assert "/janitor-e2e/cortado" not in out and "uv sync exited 2" in out
    assert "Failed to download" in out


def test_gateways_resumed_are_only_announced_when_some_were_paused(repo, children, monkeypatch, capsys):
    new = repo.publish("new.txt", "nuevo\n", "two")
    children.fail["sync"] = lambda head: head == new
    real = children.__call__

    def child(step, root, payload, **kw):
        result = real(step, root, payload, **kw)
        if step == "prepare":
            result["paused"] = []  # armed, but no gateway was running
        return result

    monkeypatch.setattr(juc, "_run_child", child)

    assert update() == 1

    assert "Gateways reanudados" not in capsys.readouterr().out
