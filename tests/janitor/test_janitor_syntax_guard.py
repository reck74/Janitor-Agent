"""Task 16 A.7 fix: the post-move syntax guard covers the Janitor fork's files.

The Janitor entry chain (janitor.cli -> janitor.update_bootstrap ->
janitor.update_core / janitor.update_child, plus janitor.version,
janitor.tips_es and the root ``janitor_version`` module the banner touchpoints
import) is as boot-critical for the ``janitor`` command as
``hermes_cli/main.py``: a syntax error there bricks the CLI. Since the v1.0.4
update flow (F10-13) the parent checks every critical file itself with
``py_compile`` right after the checkout moves (``_validate_janitor_files_syntax``)
and rolls back on a failure, without importing anything the pull brought.
"""
from pathlib import Path

import janitor.update_core as juc


def _write_clean_fork_files(root: Path) -> None:
    for rel in juc._JANITOR_CRITICAL_FILES:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x = 1\n", encoding="utf-8")


def test_janitor_critical_files_cover_the_entry_chain():
    """Every fork module on the `janitor` boot path is in the guard list."""
    required = {
        "janitor/cli.py",
        "janitor/update_core.py",
        "janitor/update_child.py",
        "janitor/update_bootstrap.py",
        "janitor/version.py",
        "janitor/tips_es.py",
        "janitor_version.py",
    }
    assert required.issubset(set(juc._JANITOR_CRITICAL_FILES))


def test_fork_validator_catches_syntax_error_in_janitor_cli(tmp_path):
    """A.7 regression: a broken janitor/cli.py fails the guard."""
    (tmp_path / "janitor").mkdir()
    (tmp_path / "janitor" / "cli.py").write_text("def broken(: pass\n", encoding="utf-8")

    ok, failing_path, error = juc._validate_janitor_files_syntax(tmp_path)

    assert ok is False
    assert failing_path == str(tmp_path / "janitor" / "cli.py")
    assert "SyntaxError" in (error or "")


def test_a_broken_engine_entry_file_fails_the_guard_too(tmp_path):
    """The guard never masks a break in the engine's own entry chain."""
    _write_clean_fork_files(tmp_path)
    (tmp_path / "hermes_cli" / "main.py").write_text("def broken(: pass\n", encoding="utf-8")

    ok, failing_path, _error = juc._validate_janitor_files_syntax(tmp_path)

    assert ok is False
    assert failing_path == str(tmp_path / "hermes_cli" / "main.py")


def test_fork_validator_checks_the_root_version_module(tmp_path):
    (tmp_path / "janitor_version.py").write_text("def broken(: pass\n", encoding="utf-8")

    ok, failing_path, _error = juc._validate_janitor_files_syntax(tmp_path)

    assert ok is False
    assert failing_path == str(tmp_path / "janitor_version.py")


def test_fork_validator_passes_clean_tree(tmp_path):
    _write_clean_fork_files(tmp_path)

    assert juc._validate_janitor_files_syntax(tmp_path) == (True, None, None)


def test_fork_validator_skips_missing_files(tmp_path):
    """Empty tree (no fork files present) validates OK, so foreign checkouts
    don't false-positive."""
    assert juc._validate_janitor_files_syntax(tmp_path) == (True, None, None)
