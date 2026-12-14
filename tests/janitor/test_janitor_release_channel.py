"""The release tag is derived from the version, never chosen freely (F1-21f)."""
from pathlib import Path

from janitor import release_channel
from janitor.version import display_version


def _pyproject(tmp_path: Path, version: str) -> Path:
    path = tmp_path / "pyproject.toml"
    path.write_text(f'[project]\nname = "x"\nversion = "{version}"\n', encoding="utf-8")
    return path


def test_only_the_tag_of_the_displayed_version_releases_a_tree(tmp_path):
    pyproject = _pyproject(tmp_path, "1.2.3+janitor.4")
    tag = "v" + display_version("1.2.3+janitor.4")

    assert release_channel.check_tag(tag, pyproject) is None
    for wrong in ("v1.2.3", "1.2.3-janitor.4", "v1.2.3+janitor.4", "v1.2.3-janitor.5"):
        problem = release_channel.check_tag(wrong, pyproject)
        assert problem and tag in problem, (wrong, problem)


def test_the_release_job_command_exits_nonzero_on_a_wrong_tag(capsys):
    """What the workflow runs, against this checkout's own pyproject.toml."""
    repo_pyproject = Path(release_channel.__file__).resolve().parent.parent / "pyproject.toml"
    good = release_channel.expected_tag(repo_pyproject)

    assert release_channel.main(["--check-tag", good]) == 0
    assert release_channel.main(["--check-tag", good + "-x"]) == 1
    assert "::error::" in capsys.readouterr().out


def test_expected_tag_command_prints_the_tag_check_tag_accepts(capsys):
    """``--expected-tag`` names exactly the tag ``--check-tag`` lets release this tree."""
    assert release_channel.main(["--expected-tag"]) == 0
    printed = capsys.readouterr().out.strip()

    assert release_channel.main(["--check-tag", printed]) == 0
    assert release_channel.main(["--expected-tag", "extra"]) == 2


def _git(cwd: Path, *args: str) -> str:
    import subprocess

    return subprocess.check_output(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, text=True,
    ).strip()


def test_the_engines_update_probe_follows_the_release_branch_the_checkout_is_on(tmp_path, monkeypatch):
    """Nothing tells the engine about ``stable`` (``apply_to_engine`` sets nothing): upstream's
    passive probe gives a fork the ``main`` channel and compares the checkout with the remote
    tip of the branch it has checked out. A Janitor engine on ``stable`` therefore announces a
    release when ``stable`` moves, never a merge to ``main``; detached, it would follow
    ``main``, which is why the installer and ``janitor update`` keep the branch."""
    from hermes_cli.source_check import check_for_updates

    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    home = tmp_path / ".janitor"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    origin, publisher, engine = tmp_path / "origin.git", tmp_path / "publisher", tmp_path / "engine"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(publisher))
    _git(publisher, "commit", "-q", "--allow-empty", "-m", "v1")
    _git(publisher, "push", "-q", "origin", "HEAD:main", "HEAD:refs/heads/" + release_channel.RELEASE_BRANCH)
    _git(tmp_path, "clone", "-q", "-b", release_channel.RELEASE_BRANCH, str(origin), str(engine))

    def probe() -> dict:
        release_channel.apply_to_engine()
        return check_for_updates(install_root=engine, home=home, force=True)

    _git(publisher, "commit", "-q", "--allow-empty", "-m", "merged to main, not released")
    _git(publisher, "push", "-q", "origin", "HEAD:main")
    quiet = probe()
    assert quiet["branch"] == release_channel.RELEASE_BRANCH and "channel" not in quiet
    assert quiet["updateAvailable"] is False, quiet

    _git(publisher, "push", "-q", "origin", "HEAD:refs/heads/" + release_channel.RELEASE_BRANCH)
    released = probe()
    assert released["branch"] == release_channel.RELEASE_BRANCH
    assert released["updateAvailable"] is True and released["targetSha"] == _git(publisher, "rev-parse", "HEAD")

    _git(engine, "checkout", "-q", "--detach")
    assert probe()["branch"] == "main"  # premise of the checkout contract
