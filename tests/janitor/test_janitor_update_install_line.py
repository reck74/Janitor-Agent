"""The cut release: ``janitor update`` never installs a release of a later line (F10-35).

Plan Fase 10, D3/D3b: the release after ``0.21.5-janitor.N`` changes the whole
engine (``pm``, no venv, layout v3) and the code that pulls a release is the
previous one's, which cannot install it. ``stable`` will carry that release, so
a ``0.21.5`` client must find out after the fetch and before anything changes:
it reads the published tree with git only (``install_line`` in
``janitor/desktop-compat.json``, or the ``pm/`` directory) and refuses with exit
2, a Spanish explanation and nothing changed on disk.

Real git throughout (a bare "origin" and a clone one commit behind it); every
other phase is stubbed by the same helper the other real-git update tests use.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import janitor.update_core as juc
from tests.janitor.desktop_update_harness import run_posix_handoff
from tests.janitor.test_janitor_desktop_update import (  # noqa: F401  (checkout is a fixture)
    _git,
    _stub_everything_but_git,
    checkout,
)
from tests.janitor.test_janitor_desktop_update_app import (  # noqa: F401  (install is a fixture)
    _delivery,
    _run,
    install,
)

RELEASES = "https://github.com/reck74/Janitor-Agent/releases/latest"
NEW_RELEASES = "https://github.com/reck74/Janitor-Agent/releases/tag/v1.0.4-janitor.1"


def _publish(tmp_path: Path, files: dict[str, str]) -> str:
    """One more commit on origin's ``main`` with ``files``; returns its sha."""
    seed = tmp_path / "seed"
    for name, content in files.items():
        path = seed / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "release")
    _git(seed, "push", str(tmp_path / "origin.git"), "main")
    return _git(seed, "rev-parse", "HEAD")


def _compat(**fields) -> str:
    return json.dumps({"contract": 2, "release_url": NEW_RELEASES, **fields})


# What the next release looks like today (origin/upstream-sync-v1.0.4): a pm/
# package, a contract 2 compat file without the explicit key.
LATER_LINE_STRUCTURAL = {"pm/__init__.py": "", "janitor/desktop-compat.json": _compat()}
# ...and once the sync branch declares it.
LATER_LINE_EXPLICIT = {"janitor/desktop-compat.json": _compat(install_line=2)}
SAME_LINE = {"janitor/desktop-compat.json": json.dumps({"contract": 1, "install_line": 1, "release_url": RELEASES})}


@pytest.fixture
def client(checkout, tmp_path, monkeypatch):
    """A 0.21.5 checkout with local edits, every non-git phase stubbed and recorded."""
    calls: list[str] = []
    _stub_everything_but_git(monkeypatch, checkout, tmp_path / "home", [])
    monkeypatch.setattr(juc, "_run_pre_update_backup", lambda args: calls.append("backup"))
    monkeypatch.setattr(juc, "_discard_lockfile_churn", lambda g, c: calls.append("churn"))
    monkeypatch.setattr(juc, "_normalize_managed_eol", lambda g, c: calls.append("eol"))
    monkeypatch.setattr(
        juc, "_stash_local_changes_if_needed", lambda g, c: calls.append("stash") or juc._local_stash(g, c)
    )
    monkeypatch.setattr(juc, "_write_gateway_update_exit_code", juc._local_write_gateway_exit_code)
    return {"root": checkout, "home": tmp_path / "home", "calls": calls}


def _snapshot(client) -> dict:
    root, home = client["root"], client["home"]
    return {
        "head": _git(root, "rev-parse", "HEAD"),
        "branch": _git(root, "rev-parse", "--abbrev-ref", "HEAD"),
        "status": _git(root, "status", "--porcelain", "--untracked-files=all"),
        "stash": _git(root, "stash", "list"),
        "tracked": (root / "tracked.txt").read_text(encoding="utf-8"),
        "git_markers": sorted(p.name for p in (root / ".git").iterdir() if p.is_file() and p.name != "FETCH_HEAD"),
        "home": sorted(str(p.relative_to(home)) for p in home.rglob("*")),
    }


def _update(*argv: str) -> int:
    return juc.run_janitor_update(juc.parse_update_args(["--yes", "--keep-stash", "--branch", "main", *argv]))


@pytest.mark.parametrize("release", [LATER_LINE_STRUCTURAL, LATER_LINE_EXPLICIT], ids=["pm", "install_line"])
def test_a_release_of_a_later_line_is_refused_and_nothing_changes(client, tmp_path, capsys, release):
    _publish(tmp_path, release)
    before = _snapshot(client)

    assert _update() == 2

    assert _snapshot(client) == before
    assert client["calls"] == []  # no backup, no churn cleanup, no stash
    out = capsys.readouterr().out
    assert "exige reinstalar" in out and "No se instala encima" in out
    # An app install: the new app goes on top of this one and keeps the home.
    assert "Instálala encima de esta" in out and "Desinstala" not in out
    assert f"siguen en {juc._home_display(tmp_path)}" in out
    assert "janitor-core" not in out
    assert NEW_RELEASES in out  # the new release's own download page
    assert "Hermes" not in out


def test_under_gateway_the_refusal_is_reported_as_not_updated(client, tmp_path, capsys, monkeypatch):
    """``/update`` from the chat: the watcher streams stdout and reads the exit-code file."""
    _publish(tmp_path, LATER_LINE_STRUCTURAL)
    before = _snapshot(client)
    # As a real install shows it (the test's tmp path is far longer than ~/.janitor).
    monkeypatch.setattr(juc, "_home_display", lambda home: "~/.janitor")

    assert _update("--gateway") == 2

    assert (client["home"] / ".update_exit_code").read_text(encoding="utf-8") != "0"
    after = _snapshot(client)
    after["home"].remove(".update_exit_code")
    assert after == before
    # The completion-only path of the gateway shows the last 800 characters.
    from gateway.run_notifications import _update_output_tail

    expected = juc._REINSTALL_MESSAGE.format(url=NEW_RELEASES, home="~/.janitor")
    assert expected in _update_output_tail(capsys.readouterr().out.strip(), 800)


@pytest.mark.parametrize(
    "template",
    ["_REINSTALL_MESSAGE", "_REINSTALL_TERMINAL_MESSAGE"],
)
def test_each_refusal_fits_the_chat_tail_with_a_real_home(template):
    """The gateway's completion-only path shows the last 800 characters of the output."""
    text = getattr(juc, template).format(
        url=NEW_RELEASES, home="~/.janitor", guide=juc._TERMINAL_UNINSTALL_GUIDE
    )
    assert len(text) <= 800, len(text)
    assert text.splitlines()[0].count("exige reinstalar") == 1


def test_a_terminal_install_is_told_to_set_its_home_aside(client, tmp_path, capsys):
    """The pre-app install (``janitor-core``): no app to install over, and its home is not reused."""
    (tmp_path / "janitor-core").mkdir()
    _publish(tmp_path, LATER_LINE_STRUCTURAL)
    before = _snapshot(client)

    assert _update() == 2

    assert _snapshot(client) == before
    out = capsys.readouterr().out
    home = juc._home_display(tmp_path)
    assert "janitor-core" in out and f"mv {home} {home}.antiguo" in out
    assert "NO pasan a la nueva" in out and "siguen en" not in out
    assert juc._TERMINAL_UNINSTALL_GUIDE in out
    assert "Instálala encima" not in out


def test_the_terminal_guide_the_message_names_exists_on_the_published_branches():
    """The guide is linked by URL: the file must be in the tree that URL serves (main)."""
    path = juc._TERMINAL_UNINSTALL_GUIDE.split("/blob/main/", 1)[1]
    assert (Path(__file__).resolve().parents[2] / path).is_file()


def test_the_channel_is_read_once_even_if_it_moves_during_the_backup(client, tmp_path, monkeypatch):
    """``stable`` moves to the next line after the check (review F10-35, ALTA 1): the update
    installs the commit it checked, never the tip of a later download."""
    checked = _publish(tmp_path, SAME_LINE)
    moved: dict = {}

    def backup(_args):
        moved["sha"] = _publish(tmp_path, LATER_LINE_STRUCTURAL)

    monkeypatch.setattr(juc, "_run_pre_update_backup", backup)
    assert _update() == 0

    assert _git(client["root"], "rev-parse", "HEAD") == checked != moved["sha"]
    assert not (client["root"] / "pm").exists()


def test_the_refusal_records_the_refused_commit_for_the_app(client, tmp_path):
    published = _publish(tmp_path, LATER_LINE_EXPLICIT)
    verdict = tmp_path / "desktop-update" / "reinstalar.json"

    assert _update("--check", "--verdict-file", str(verdict)) == 2
    assert json.loads(verdict.read_text(encoding="utf-8")) == {"reinstall_required": True, "commit": published}

    verdict.unlink()
    assert _update("--verdict-file", str(verdict)) == 2
    assert verdict.exists()


@pytest.mark.parametrize("release", [SAME_LINE, {"janitor/desktop-compat.json": "{not json"}], ids=["same", "unreadable"])
def test_no_verdict_is_written_unless_a_reinstall_is_needed(client, tmp_path, release):
    _publish(tmp_path, release)
    verdict = tmp_path / "reinstalar.json"

    _update("--check", "--verdict-file", str(verdict))

    assert not verdict.exists()


@pytest.mark.parametrize(
    "files, line",
    [
        ({"janitor/desktop-compat.json": "﻿" + json.dumps({"install_line": 1})}, None),  # BOM: unreadable
        ({"janitor/desktop-compat.json": json.dumps({"install_line": 2.0})}, None),  # not an integer
        ({"janitor/desktop-compat.json": json.dumps({"install_line": 10**30})}, 10**30),  # far later: refused
        ({"pm": "not a dir"}, 1),  # a file called pm is not the package manager
        ({"sub/pm/x.py": ""}, 1),  # only a top-level pm/ counts
    ],
    ids=["bom", "float", "huge", "pm-file", "nested-pm"],
)
def test_odd_marks_are_read_conservatively(client, tmp_path, files, line):
    """Reviewer's probes (F10-35): each odd mark has a definite reading."""
    sha = _publish(tmp_path, files)
    _git(client["root"], "fetch", "origin")

    assert juc._published_install_line(juc._git_cmd(), client["root"], sha)[0] == line


def test_a_pinned_commit_of_a_later_line_is_refused(client, tmp_path):
    pinned = _publish(tmp_path, LATER_LINE_EXPLICIT)
    before = _snapshot(client)

    assert _update("--commit", pinned) == 2

    assert _snapshot(client) == before


def test_a_stale_explicit_line_never_hides_the_structure(client, tmp_path):
    _publish(tmp_path, {"pm/__init__.py": "", "janitor/desktop-compat.json": _compat(install_line=1)})

    assert _update() == 2


def test_a_release_of_the_same_line_updates_as_before(client, tmp_path):
    published = _publish(tmp_path, SAME_LINE)

    assert _update() == 0

    assert _git(client["root"], "rev-parse", "HEAD") == published
    assert client["calls"] == ["backup", "churn", "eol", "stash"]


@pytest.mark.parametrize(
    "compat",
    ["{not json", "[1]", "null", _compat(install_line="2"), _compat(install_line=0), _compat(install_line=True)],
)
def test_an_unreadable_mark_changes_nothing(client, tmp_path, capsys, compat):
    _publish(tmp_path, {"janitor/desktop-compat.json": compat})
    before = _snapshot(client)

    assert _update() == 1

    assert _snapshot(client) == before
    assert client["calls"] == []
    assert "No se pudo comprobar" in capsys.readouterr().out


def test_an_unreadable_mark_on_a_tree_with_pm_still_says_reinstall(client, tmp_path):
    _publish(tmp_path, {"pm/__init__.py": "", "janitor/desktop-compat.json": "{not json"})

    assert _update() == 2


def test_without_network_nothing_changes(client, tmp_path, capsys):
    _publish(tmp_path, LATER_LINE_STRUCTURAL)
    (tmp_path / "origin.git").rename(tmp_path / "gone.git")
    before = _snapshot(client)

    assert _update() == 1

    assert _snapshot(client) == before
    assert client["calls"] == []
    assert "No se pudo descargar" in capsys.readouterr().out


def test_without_a_published_channel_nothing_changes(client, tmp_path, capsys):
    before = _snapshot(client)

    assert juc.run_janitor_update(juc.parse_update_args(["--branch", "stable"])) == 0

    assert _snapshot(client) == before
    assert "Todavía no hay ninguna versión publicada" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# --check
# ---------------------------------------------------------------------------


def test_check_says_a_later_line_needs_a_reinstall(client, tmp_path, capsys):
    _publish(tmp_path, LATER_LINE_EXPLICIT)
    before = _snapshot(client)

    assert _update("--check") == 2

    assert _snapshot(client) == before
    assert "exige reinstalar" in capsys.readouterr().out


def test_check_on_the_same_line_reports_the_new_version_as_before(client, tmp_path, capsys):
    _publish(tmp_path, SAME_LINE)

    assert _update("--check") == 0

    assert "Hay una versión nueva" in capsys.readouterr().out


def test_check_with_an_unreadable_mark_fails(client, tmp_path):
    _publish(tmp_path, {"janitor/desktop-compat.json": "{not json"})

    assert _update("--check") == 1


# ---------------------------------------------------------------------------
# The desktop hand-off (scripts/desktop-update/posix.sh)
# ---------------------------------------------------------------------------

# What the engine prints, in shape: the hand-off keeps it from the line that says so to the end.
_REFUSAL = (
    "✗ Alto ahí: la versión publicada de Janitor exige reinstalar.\n"
    f"    2. Descarga e instala la app nueva: {NEW_RELEASES}"
)


@pytest.mark.linux_only
def test_the_handoff_asks_first_and_installs_neither_app_nor_engine(install):
    """The new app is due, but the release needs a reinstall: the old app stays."""
    old_app = install["running"].read_bytes()

    seen = _run(
        install, *_delivery(install["downloaded"]),
        env={
            "JANITOR_TEST_CHECK_EXIT": "2", "JANITOR_TEST_CHECK_VERDICT": "1",
            "JANITOR_TEST_CHECK_OUTPUT": f"→ Buscando la versión nueva...\n{_REFUSAL}",
        },
    )

    assert [call["commit"] for call in seen["checks"]] == ["a" * 40]
    assert seen["checks"][0]["verdict_file"] == str(install["root"] / "desktop-update" / "reinstalar.json")
    assert seen["core"] == []
    assert install["running"].read_bytes() == old_app
    result = seen["result"]
    assert result["ok"] is False and result["exit_code"] == 2, result
    assert result["message"] == _REFUSAL, result
    # The verdict stays for the app: it stops offering that target on its own.
    assert (install["root"] / "desktop-update" / "reinstalar.json").is_file()


@pytest.mark.linux_only
def test_a_check_exit_2_without_the_verdict_is_not_a_reinstall(install):
    """Exit 2 alone (an argparse error, say) is not the signal (review F10-35, BAJA a)."""
    seen = _run(
        install, *_delivery(install["downloaded"]),
        env={"JANITOR_TEST_CHECK_EXIT": "2", "JANITOR_TEST_CHECK_OUTPUT": f"→ Buscando...\n{_REFUSAL}"},
    )

    result = seen["result"]
    assert result["message"].startswith("No se instaló nada"), result
    assert seen["core"] == []


@pytest.mark.linux_only
def test_an_update_refused_for_a_reinstall_shows_the_engine_message(tmp_path):
    """The channel moved between the check and the update."""
    seen = run_posix_handoff(
        tmp_path,
        env={"JANITOR_TEST_CORE_EXIT": "2", "JANITOR_TEST_CORE_VERDICT": "1", "JANITOR_TEST_CORE_OUTPUT": _REFUSAL},
        with_python=True,
    )

    assert len(seen["checks"]) == 1 and len(seen["core"]) == 1
    assert seen["core"][0]["verdict_file"]
    assert seen["result"]["message"] == _REFUSAL


@pytest.mark.linux_only
def test_an_update_exit_2_with_reinstall_text_but_no_verdict_keeps_the_lock_message(tmp_path):
    seen = run_posix_handoff(
        tmp_path, env={"JANITOR_TEST_CORE_EXIT": "2", "JANITOR_TEST_CORE_OUTPUT": _REFUSAL}, with_python=True
    )

    assert "otra actualización de Janitor en curso" in seen["result"]["message"]


@pytest.mark.linux_only
def test_an_update_refused_by_the_lock_keeps_its_own_message(tmp_path):
    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CORE_EXIT": "2"}, with_python=True)

    assert "otra actualización de Janitor en curso" in seen["result"]["message"]


@pytest.mark.linux_only
def test_a_new_app_is_not_installed_when_the_release_cannot_be_checked(install):
    old_app = install["running"].read_bytes()

    seen = _run(
        install, *_delivery(install["downloaded"]),
        env={"JANITOR_TEST_CHECK_EXIT": "1", "JANITOR_TEST_CHECK_OUTPUT": "✗ No se pudo comprobar si la versión publicada se puede instalar encima de esta."},
    )

    assert seen["core"] == []
    assert install["running"].read_bytes() == old_app
    result = seen["result"]
    assert result["exit_code"] == 1 and result["message"].startswith("No se instaló nada"), result
    assert "No se pudo comprobar" in result["message"], result


@pytest.mark.linux_only
def test_an_engine_only_update_goes_on_when_the_check_fails(tmp_path):
    """Without a new app at stake the update itself decides (and says why it failed)."""
    seen = run_posix_handoff(tmp_path, env={"JANITOR_TEST_CHECK_EXIT": "1"})

    assert len(seen["core"]) == 1


# ---------------------------------------------------------------------------
# Second review pass (F10-35)
# ---------------------------------------------------------------------------


def test_a_pin_of_this_line_without_a_local_branch_never_lands_on_the_later_tip(client, tmp_path):
    """MEDIA 1: no local branch, detached HEAD. `git checkout <branch>` alone would create
    the branch from origin/<branch> (the later line) and the merge of the pin would be a no-op."""
    root = client["root"]
    pinned = _publish(tmp_path, SAME_LINE)
    _publish(tmp_path, LATER_LINE_STRUCTURAL)
    _git(root, "checkout", "--detach", _git(root, "rev-parse", "HEAD"))
    _git(root, "branch", "-D", "main")

    assert _update("--commit", pinned) == 0

    assert _git(root, "rev-parse", "HEAD") == pinned
    assert _git(root, "rev-parse", "main") == pinned
    assert not (root / "pm").exists()


def test_the_safety_net_puts_the_checkout_back_if_a_later_tree_got_in(client, tmp_path, monkeypatch, capsys):
    """Whatever path moved HEAD to a later line, nothing is installed and HEAD goes back."""
    root = client["root"]
    later = _publish(tmp_path, LATER_LINE_STRUCTURAL)
    _git(root, "fetch", "origin")
    # The channel goes back to a commit of this line: only the rogue pull below reaches `later`.
    seed = tmp_path / "seed"
    _git(seed, "reset", "--hard", "HEAD~1")
    (seed / "janitor").mkdir(exist_ok=True)
    (seed / "janitor" / "desktop-compat.json").write_text(SAME_LINE["janitor/desktop-compat.json"], encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "same line")
    _git(seed, "push", "-f", str(tmp_path / "origin.git"), "main")
    start = _git(root, "rev-parse", "HEAD")
    installed: list = []
    monkeypatch.setattr(juc, "_install_python_dependencies", lambda r: installed.append(r))

    def rogue_pull(git_cmd, cwd, branch, *, commit=None):
        _git(cwd, "reset", "--hard", later)
        return True

    monkeypatch.setattr(juc, "_pull_with_fallback", rogue_pull)

    assert _update() == 1

    assert _git(root, "rev-parse", "HEAD") == start
    assert not (root / "pm").exists()
    assert installed == []
    assert "exige reinstalar" in capsys.readouterr().out


def test_on_a_mac_intel_the_refusal_promises_no_new_app(client, tmp_path, monkeypatch, capsys):
    """BAJA 6: v1 publishes no app for Mac Intel (owner decision): no download, no promise."""
    monkeypatch.setattr(juc, "_is_mac_intel", lambda: True)
    _publish(tmp_path, LATER_LINE_EXPLICIT)

    assert _update() == 2

    out = capsys.readouterr().out
    refusal = out[out.index("✗"):]
    assert refusal == juc._REINSTALL_MAC_INTEL_MESSAGE + "\n"
    assert "no existe para Mac Intel" in refusal and "Te quedas en esta versión" in refusal
    assert "releases" not in refusal and "Descarga" not in refusal
    # The desktop hand-off keeps the engine's text from the line that says "exige reinstalar".
    assert "exige reinstalar" in refusal.splitlines()[0]
