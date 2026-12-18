"""``janitor update --commit <sha>`` (plan F9-12, directive #13).

The app's signed manifest names the engine commit of a release. The update lands on
exactly that commit, accepted only when the channel published it, never goes back to
a commit HEAD is already past, and always leaves the checkout on the channel branch.
Real git; only the child processes are simulated (harness in update_harness, fixtures in conftest).
"""

from __future__ import annotations

from tests.janitor.update_harness import BRANCH, git, update

import janitor.update_core as juc


def test_the_engine_lands_on_the_pinned_commit_when_the_channel_moved_on(repo, children):
    pinned = repo.publish("two.txt", "2\n", "two")
    newer = repo.publish("three.txt", "3\n", "three")

    assert update("--commit", pinned) == 0

    assert repo.head() == pinned != newer
    assert not (repo.root / "three.txt").exists()
    assert repo.branch() == f"refs/heads/{BRANCH}"


def test_a_commit_the_channel_never_published_changes_nothing(repo, children, capsys):
    before = repo.head()
    foreign = repo.publish("elsewhere.txt", "x\n", "elsewhere", branch="other")

    assert update("--commit", foreign) == 2  # refused before anything changed (directive 13)

    assert repo.head() == before
    assert children.calls == []
    assert "no está publicada" in capsys.readouterr().out


def test_a_detached_head_lands_on_the_pin_attached_to_the_channel(repo, children):
    git(repo.root, "checkout", "-q", "--detach", "HEAD")
    pinned = repo.publish("two.txt", "2\n", "two")

    assert update("--commit", pinned) == 0

    assert repo.head() == pinned
    assert repo.branch() == f"refs/heads/{BRANCH}"


def test_a_pin_head_is_already_past_never_goes_back_and_still_attaches(repo, children, capsys):
    older = repo.publish("two.txt", "2\n", "two")
    newest = repo.publish("three.txt", "3\n", "three")
    git(repo.root, "fetch", "-q", "origin")
    git(repo.root, "checkout", "-q", "--detach", newest)

    assert update("--commit", older) == 0

    assert repo.head() == newest
    assert repo.branch() == f"refs/heads/{BRANCH}"
    assert "No se baja de versión" in capsys.readouterr().out
    assert "prepare" not in children.steps()  # nothing moves, so nothing is paused


def test_attaching_rescues_a_local_channel_tip_the_origin_never_had(repo, children):
    (repo.root / "mio.txt").write_text("mío\n", encoding="utf-8")
    git(repo.root, "add", ".")
    git(repo.root, "commit", "-q", "-m", "mío")
    local_tip = repo.head()
    git(repo.root, "checkout", "-q", "--detach", repo.first)
    pinned = repo.publish("two.txt", "2\n", "two")

    assert update("--commit", pinned) == 0

    assert repo.head() == pinned
    rescued = git(repo.root, "for-each-ref", "--format=%(objectname)", "refs/janitor/rescue/").split()
    assert local_tip in rescued


def test_the_pinned_commit_equal_to_head_is_already_current(repo, children, capsys):
    head = repo.head()

    assert update("--commit", head) == 0

    assert repo.head() == head
    assert juc._UP_TO_DATE_MESSAGE in capsys.readouterr().out
