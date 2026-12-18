"""Layout v3 (directive #10, task F10-34): an existing home gets what the v1.0.4 seed gives a new one.

Runs the real migration against temp homes: the keys arrive where they are missing,
whatever the user wrote stays byte for byte, a present key is the user's, a failure
half-way leaves the home as it was, and a second run changes nothing.
"""

from __future__ import annotations

import difflib
import hashlib
import io
import sqlite3
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import hermes_yaml as yaml

from janitor import catalog, migrations
from janitor.home import ASSETS_ROOT, LAYOUT_MARKER, LAYOUT_VERSION, read_layout_version
from janitor.migrations import backup, v3

# A config a user edited by hand: comments everywhere, a key longer than any fold width,
# an EOL comment on a list item, a comment block between sections and one at the end.
HAND_EDITED = (
    "# Mi config. No la toques.\n"
    "\n"
    "model:\n"
    "  default: MiniMax-M3   # el bueno\n"
    "  provider: minimax\n"
    "janitor:\n"
    "  language_instruction: 'CRITICAL OUTPUT ENCODING RESTRICTION: Use exclusively English or Spanish."
    " All text and punctuation MUST strictly be in the ASCII or Latin-1 supplement character set,"
    " y esta línea no se parte nunca.'\n"
    "plugins:\n"
    "  enabled:\n"
    "    - janitor  # el nuestro\n"
    "  # lo que no quiero\n"
    "  disabled:\n"
    "    - spotify\n"
    "# ---- escritorio ----\n"
    "desktop:\n"
    "  repo_scan_enabled: false\n"
    "\"una clave larga con espacios y: dos puntos que no debe partirse jamás en dos líneas\": 1\n"
    "_config_version: 46\n"
    "# nota final\n"
)


def _tree(home: Path) -> dict:
    """Every file of the home, except the empty lock file a migration leaves (it holds nothing)."""
    return {
        p.relative_to(home).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(home.rglob("*"))
        if p.is_file() and p.name != migrations.LOCK_NAME
    }


def _only_insertions(before: str, after: str) -> None:
    """Every original line is still there, unchanged and in order; lines were only added."""
    a, b = before.splitlines(keepends=True), after.splitlines(keepends=True)
    ops = [op for op in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes() if op[0] != "equal"]
    assert ops and all(op[0] == "insert" for op in ops), "".join(difflib.unified_diff(a, b))


def _config(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _run(home: Path, **kw) -> str:
    out: list[str] = []
    migrations.run(home, out=out.append, **kw)
    return "\n".join(out)


@pytest.fixture
def home(tmp_path):
    root = tmp_path / ".janitor"
    root.mkdir()
    (root / LAYOUT_MARKER).write_text("2\n", encoding="utf-8")
    return root


def test_the_migration_carries_exactly_what_the_seed_gives_a_new_home():
    seed = yaml.safe_load((ASSETS_ROOT / "config.yaml").read_text(encoding="utf-8"))
    for path, value in v3.SETTINGS:
        node = seed
        for key in path:
            node = node[key]
        assert node == value, path
    assert list(v3.REFUSED_PLUGINS) == seed["plugins"]["disabled"]
    assert list(v3.DISABLED_TOOLSETS) == seed["agent"]["disabled_toolsets"]
    assert seed["skills"]["project_discovery"] is False  # the seed's; v3 only reports it
    assert LAYOUT_VERSION == v3.VERSION


def test_hand_edited_config_gets_the_keys_and_keeps_every_other_byte(home):
    path = home / "config.yaml"
    path.write_text(HAND_EDITED, encoding="utf-8")
    (home / ".env").write_bytes(b"MINIMAX_API_KEY=sk-user\n")

    report = _run(home)

    after = path.read_text(encoding="utf-8")
    _only_insertions(HAND_EDITED, after)
    config = _config(path)
    assert config["nous"] == {"guest": False}
    assert config["tools"] == {"connectors": {"enabled": False}}
    assert config["cli"] == {"expose_on_path": False}
    assert config["plugins"]["auto_apply"] is False
    assert config["plugins"]["auto_update_check_hours"] == 0
    assert config["plugins"]["install_defaults"] is False  # no default plugin, also a future one
    assert config["plugins"]["disabled"] == ["spotify", *v3.REFUSED_PLUGINS]
    assert config["agent"] == {"disabled_toolsets": ["catalog"]}  # no manage_catalog in the desktop chat
    # Comments stay next to what they describe: the escritorio block still opens desktop:,
    # and the closing note is still the last line.
    assert "# ---- escritorio ----\ndesktop:\n" in after
    assert after.endswith("# nota final\n")
    # Decided by the owner to stay as upstream; reported, not changed.
    for untouched in ("auth", "web", "model_catalog"):
        assert untouched not in config
    assert "project_discovery" not in config.get("skills", {})
    assert "skills.project_discovery sigue encendida" in report
    assert (home / ".env").read_bytes() == b"MINIMAX_API_KEY=sk-user\n"
    assert read_layout_version(home) == LAYOUT_VERSION
    assert "hermes" not in report.replace(str(home), "").lower()


@pytest.mark.parametrize(
    "variant",
    [
        pytest.param(lambda t: t.replace("\n", "\r\n"), id="crlf"),
        pytest.param(lambda t: "﻿" + t, id="bom"),
        pytest.param(lambda t: t.rstrip("\n"), id="no-final-newline"),
        pytest.param(
            lambda t: t.replace("\n  ", "\n    ").replace("\n    - ", "\n        - "), id="four-space-indent"
        ),
    ],
)
def test_line_endings_bom_and_indentation_survive(home, variant):
    original = variant(HAND_EDITED)
    path = home / "config.yaml"
    path.write_bytes(original.encode("utf-8"))

    _run(home)

    after = path.read_bytes().decode("utf-8")
    assert after.startswith("﻿") == original.startswith("﻿")
    assert after.endswith("\n") == original.endswith("\n")
    if "\r\n" in original:
        assert after.count("\n") == after.count("\r\n")
    _only_insertions(original, after)
    assert _config(path)["nous"]["guest"] is False


def test_a_key_the_user_set_is_respected_whatever_its_value(home):
    path = home / "config.yaml"
    path.write_text(
        "nous:\n  guest: true\n"
        "tools:\n  connectors:\n    enabled: 'a ratos'\n"
        "cli:\n  expose_on_path: false\n"
        "plugins:\n  enabled:\n  - janitor\n  - google\n  - qqbot\n  auto_apply: true\n"
        "  auto_update_check_hours: 6\n  install_defaults: true\n  disabled:\n  - weixin\n",
        encoding="utf-8",
    )
    report = _run(home)
    config = _config(path)
    assert config["nous"]["guest"] is True
    assert config["tools"]["connectors"]["enabled"] == "a ratos"
    assert config["plugins"]["auto_apply"] is True
    assert config["plugins"]["auto_update_check_hours"] == 6
    assert config["plugins"]["install_defaults"] is True
    assert "plugins.install_defaults ya vale true" in report
    # Plugins the user turned on stay on; the rest of the refused ones are added once.
    assert config["plugins"]["enabled"] == ["janitor", "google", "qqbot"]
    assert config["plugins"]["disabled"] == ["weixin", "hermes-mobile-app-connector"]
    assert "nous.guest ya vale true" in report
    assert "qqbot está en plugins.enabled" in report
    assert "google está" not in report  # not refused by the base (owner, 2026-12-18): nothing to report


@pytest.mark.parametrize("model", ["  provider: gemini\n  default: gemini-2.5-pro\n", "  provider: minimax\n"])
def test_google_is_never_refused_so_a_gemini_home_keeps_its_provider(home, model):
    """Owner, 2026-12-18: the Gemini provider plugin (``google``) is off only while it is not used. v3
    never lists it in ``plugins.disabled``: upstream's left-core migration installs it only into a home
    that uses Gemini (and turns it on there), and ``plugins.install_defaults: false`` keeps it off every
    other home's disk, so an entry would only leave a Gemini user, today or later, without a provider."""
    path = home / "config.yaml"
    path.write_text(f"_config_version: 30\nmodel:\n{model}plugins:\n  enabled:\n  - janitor\n", encoding="utf-8")
    (home / ".env").write_text("GEMINI_API_KEY=AIzaFAKEFAKEFAKEFAKEFAKEFAKEFAKEFAKE12\n", encoding="utf-8")

    report = _run(home)

    plugins = _config(path)["plugins"]
    assert "google" not in plugins["disabled"] and "google" not in plugins["enabled"]
    assert plugins["disabled"] == ["hermes-mobile-app-connector", "qqbot", "weixin"]  # (d): still refused
    assert plugins["install_defaults"] is False
    assert "google" not in report.replace(str(home), "")


def test_a_spelled_out_null_survives_and_counts_as_set(home):
    path = home / "config.yaml"
    original = "nous:\n  guest: null\nplugins:\n  enabled:\n    - janitor\n"
    path.write_text(original, encoding="utf-8")
    _run(home)
    after = path.read_text(encoding="utf-8")
    _only_insertions(original, after)
    config = _config(path)
    assert config["nous"] == {"guest": None}
    assert config["plugins"]["auto_apply"] is False
    # Only this edit spells null out: every other round-trip writer in the process is unchanged.
    out = io.StringIO()
    yaml.roundtrip_yaml().dump({"a": None}, out)
    assert out.getvalue() == "a:\n"


def test_a_null_section_is_filled_in_place(home):
    path = home / "config.yaml"
    original = "nous:\n# sigue\nmodel:\n  default: x\n"
    path.write_text(original, encoding="utf-8")
    _run(home)
    config = _config(path)
    assert config["nous"] == {"guest": False}
    assert config["model"] == {"default": "x"}
    assert "# sigue\nmodel:" in path.read_text(encoding="utf-8")


def test_every_profile_is_migrated_too(home):
    (home / "config.yaml").write_text("model:\n  default: x\n", encoding="utf-8")
    for name in ("investigador", "constructor"):
        profile = home / "profiles" / name
        profile.mkdir(parents=True)
        (profile / "config.yaml").write_text(f"# {name}\nmodel:\n  default: y\n", encoding="utf-8")
    (home / "profiles" / ".oculto").mkdir()
    (home / "profiles" / ".oculto" / "config.yaml").write_text("model: {}\n", encoding="utf-8")

    _run(home)

    for rel in ("config.yaml", "profiles/investigador/config.yaml", "profiles/constructor/config.yaml"):
        assert _config(home / rel)["nous"]["guest"] is False, rel
    assert (home / "profiles" / ".oculto" / "config.yaml").read_text(encoding="utf-8") == "model: {}\n"


def test_retired_catalog_skills_are_replaced_and_the_catalog_reapplied(home):
    selection = catalog.skills_for_template("main")
    old = [s if s != "microsoft-office" else "docx" for s in selection] + ["xlsx", "notion"]
    config = {
        "janitor": {"template": "main", "skills": old, "catalog_seen": list(old)},
        "skills": {"external_dirs": ["/opt/mis-skills"]},
    }
    path = home / "config.yaml"
    path.write_text("# cabecera\n" + catalog.dump_config(config), encoding="utf-8")

    report = _run(home)

    janitor_cfg = _config(path)["janitor"]
    assert "microsoft-office" in janitor_cfg["skills"]
    assert not {"docx", "xlsx", "notion"} & set(janitor_cfg["skills"] + janitor_cfg["catalog_seen"])
    assert janitor_cfg["skills"].count("microsoft-office") == 1
    dirs = _config(path)["skills"]["external_dirs"]
    assert dirs[0] == "/opt/mis-skills"  # an entry the catalog does not own stays
    assert any(Path(d).name == "microsoft-office" for d in dirs)  # a native path on each system
    assert "docx → microsoft-office" in report.replace(", xlsx", "")
    assert "notion" in report
    # The catalog would write nothing more: what the launcher runs next is a no-op.
    before = path.read_bytes()
    assert not catalog.apply(home).changed
    assert path.read_bytes() == before


def test_a_removed_retired_skill_does_not_come_back_as_microsoft_office(home):
    selection = [s for s in catalog.skills_for_template("main") if s != "microsoft-office"]
    seen = [*selection, "docx"]
    path = home / "config.yaml"
    path.write_text(catalog.dump_config({"janitor": {"template": "main", "skills": selection,
                                                     "catalog_seen": seen}}), encoding="utf-8")
    _run(home)
    janitor_cfg = _config(path)["janitor"]
    assert "microsoft-office" not in janitor_cfg["skills"]
    assert "microsoft-office" in janitor_cfg["catalog_seen"]


def test_dry_run_writes_nothing_and_says_what_it_would_do(home):
    (home / "config.yaml").write_text(HAND_EDITED, encoding="utf-8")
    (home / "honcho.json").write_text("{}", encoding="utf-8")
    before = _tree(home)

    report = _run(home, dry_run=True)

    assert _tree(home) == before
    assert "Simulación" in report and "nous.guest: false" in report
    assert "honcho.json existe" in report
    assert read_layout_version(home) == 2


def test_backup_first_with_a_consistent_state_db_and_a_second_run_changes_nothing(home):
    (home / "config.yaml").write_text(HAND_EDITED, encoding="utf-8")
    db = sqlite3.connect(str(home / "state.db"))
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE s (v TEXT)")
    db.execute("INSERT INTO s VALUES ('sesión')")
    db.commit()
    try:
        saved = migrations.run(home, out=lambda _line: None)
    finally:
        db.close()

    assert saved is not None and saved.parent == home / ".backup" and saved.name.startswith("v3-")
    assert (saved / "config.yaml").read_text(encoding="utf-8") == HAND_EDITED
    copy = sqlite3.connect(str(saved / "state.db"))
    try:
        assert copy.execute("SELECT v FROM s").fetchall() == [("sesión",)]
    finally:
        copy.close()

    state = _tree(home)
    assert migrations.run(home, out=lambda _line: None) is None
    assert _tree(home) == state
    assert len(list((home / ".backup").iterdir())) == 1


def test_a_failure_half_way_restores_the_home_and_keeps_the_marker(home, monkeypatch, capsys):
    (home / "config.yaml").write_text("model:\n  default: x\n", encoding="utf-8")
    profile = home / "profiles" / "zeta"
    profile.mkdir(parents=True)
    (profile / "config.yaml").write_text("model:\n  default: y\n", encoding="utf-8")
    before = _tree(home)
    real = backup.atomic_write
    calls = []

    def flaky(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("disco lleno")
        real(path, data)

    monkeypatch.setattr(backup, "atomic_write", flaky)
    with pytest.raises(OSError):
        migrations.run(home, out=lambda _line: None)
    monkeypatch.setattr(backup, "atomic_write", real)

    after = _tree(home)
    assert {k: v for k, v in after.items() if not k.startswith(".backup/")} == before
    assert read_layout_version(home) == 2

    # The launcher hook reports and never raises; the marker stays down until it works.
    monkeypatch.setattr(backup, "atomic_write", flaky)
    calls.clear()
    migrations.auto_migrate(home)
    assert read_layout_version(home) == 2
    assert "No pude poner al día" in capsys.readouterr().err


def test_an_unreadable_config_stops_everything_before_writing(home):
    (home / "config.yaml").write_text("model:\n  default: x\n", encoding="utf-8")
    broken = home / "profiles" / "roto"
    broken.mkdir(parents=True)
    (broken / "config.yaml").write_text("model: [sin cerrar\n", encoding="utf-8")
    before = _tree(home)
    with pytest.raises(RuntimeError):
        migrations.run(home, out=lambda _line: None)
    assert _tree(home) == before


def test_a_file_that_cannot_round_trip_only_gets_new_sections_appended(home):
    # Mixed indentation: a rewrite would normalise it, so only whole sections are appended.
    original = "plugins:\n  enabled:\n  - janitor\nmodel:\n    default: x\n    provider: y\n"
    path = home / "config.yaml"
    path.write_text(original, encoding="utf-8")

    report = _run(home)

    after = path.read_text(encoding="utf-8")
    assert after.startswith(original)
    config = _config(path)
    assert config["nous"]["guest"] is False and config["cli"]["expose_on_path"] is False
    assert "auto_apply" not in config["plugins"]
    assert "a mano: plugins.auto_apply" in report


def test_an_unstamped_home_is_treated_as_v2_and_a_missing_home_is_not_created(tmp_path):
    home = tmp_path / ".janitor"
    home.mkdir()
    (home / "config.yaml").write_text("model:\n  default: x\n", encoding="utf-8")
    migrations.auto_migrate(home)
    assert read_layout_version(home) == LAYOUT_VERSION
    assert _config(home / "config.yaml")["nous"]["guest"] is False

    missing = tmp_path / "nada" / ".janitor"
    migrations.auto_migrate(missing)
    assert not missing.exists()


def test_main_is_spanish_and_honours_dry_run(home):
    (home / "config.yaml").write_text("model:\n  default: x\n", encoding="utf-8")
    before = _tree(home)
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert migrations.main(["--home", str(home), "--dry-run"]) == 0
    assert _tree(home) == before
    assert "no escribo nada" in buf.getvalue().lower()


def test_a_home_seeded_by_this_release_has_nothing_to_migrate(tmp_path):
    from janitor import seed

    home = tmp_path / ".janitor"
    seed.ensure_home(home)
    (home / LAYOUT_MARKER).write_text("2\n", encoding="utf-8")
    before = (home / "config.yaml").read_bytes()

    assert migrations.run(home, out=lambda _line: None) is None
    assert (home / "config.yaml").read_bytes() == before
    assert not (home / ".backup").exists()


def test_an_agent_without_janitors_plugin_gets_it(home):
    seed = yaml.safe_load((ASSETS_ROOT / "config.yaml").read_text(encoding="utf-8"))
    assert v3.OWN_PLUGIN in seed["plugins"]["enabled"]
    (home / "config.yaml").write_text("plugins:\n  enabled:\n    - janitor\n", encoding="utf-8")
    born_upstream = home / "profiles" / "ayudante"
    born_upstream.mkdir(parents=True)
    original = "# creado desde Agentes\nplugins:\n  enabled:\n    - spotify  # mío\nmodel:\n  default: otro\n"
    (born_upstream / "config.yaml").write_text(original, encoding="utf-8")
    bare = home / "profiles" / "pelado"
    bare.mkdir()
    (bare / "config.yaml").write_text("model:\n  default: z\n", encoding="utf-8")

    report = _run(home)

    after = (born_upstream / "config.yaml").read_text(encoding="utf-8")
    _only_insertions(original, after)
    assert _config(born_upstream / "config.yaml")["plugins"]["enabled"] == ["spotify", "janitor"]
    assert _config(bare / "config.yaml")["plugins"]["enabled"] == ["janitor"]
    assert _config(home / "config.yaml")["plugins"]["enabled"] == ["janitor"]
    assert "plugins.enabled: + janitor" in report


def test_janitors_plugin_switched_off_by_the_user_stays_off_and_is_reported(home):
    path = home / "config.yaml"
    path.write_text("plugins:\n  enabled: []\n  disabled:\n    - janitor\n", encoding="utf-8")
    report = _run(home)
    plugins = _config(path)["plugins"]
    assert "janitor" not in plugins["enabled"] and "janitor" in plugins["disabled"]
    assert "lo apagaste tú y no lo enciendo" in report


# ── review F10-52 #13: one migration at a time per home ──


def test_a_process_that_cannot_take_the_migration_lock_neither_writes_nor_stamps(home):
    import subprocess
    import sys
    import textwrap

    (home / "config.yaml").write_text("model:\n  default: x\n", encoding="utf-8")
    before = (home / "config.yaml").read_bytes()
    holder = subprocess.Popen(
        [sys.executable, "-c", textwrap.dedent(f"""
            import sys
            from pathlib import Path
            from janitor import migrations
            with migrations.MigrationLock(Path({str(home)!r})) as lock:
                print("held" if lock.acquired else "free", flush=True)
                sys.stdin.read()
        """)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=str(ASSETS_ROOT.parent.parent),
    )
    try:
        assert holder.stdout.readline().strip() == "held"
        out = _run(home)
        assert migrations.auto_migrate(home, wait=0.2) is False
    finally:
        holder.communicate("", timeout=30)

    assert "Otro proceso" in out
    assert (home / "config.yaml").read_bytes() == before
    assert read_layout_version(home) == 2

    _run(home)  # free again: this time it migrates
    assert read_layout_version(home) == LAYOUT_VERSION


def test_a_start_that_loses_the_lock_never_rewrites_the_catalog_under_it(home, monkeypatch):
    """#3: another process holds the home's lock (migrating, or rewriting the catalog): this
    start neither migrates nor applies the catalog; once it is free, both happen."""
    import subprocess
    import sys
    import textwrap

    from janitor import catalog as janitor_catalog

    applied: list = []
    monkeypatch.setattr(janitor_catalog, "apply_quietly", lambda h: applied.append(h))
    (home / "config.yaml").write_text("model:\n  default: x\n", encoding="utf-8")
    before = (home / "config.yaml").read_bytes()
    holder = subprocess.Popen(
        [sys.executable, "-c", textwrap.dedent(f"""
            import sys
            from pathlib import Path
            from janitor import migrations
            with migrations.MigrationLock(Path({str(home)!r})) as lock:
                print("held" if lock.acquired else "free", flush=True)
                sys.stdin.read()
        """)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=str(ASSETS_ROOT.parent.parent),
    )
    try:
        assert holder.stdout.readline().strip() == "held"
        assert "otro proceso" in " ".join(migrations.migrate_and_apply_catalog([home], home, wait=0.3))
        (home / LAYOUT_MARKER).write_text(f"{LAYOUT_VERSION}\n", encoding="utf-8")  # the holder "finished" the layout
        assert "otro proceso" in " ".join(migrations.migrate_and_apply_catalog([home], home, wait=0.3))  # still rewriting the catalog
    finally:
        holder.communicate("", timeout=30)

    assert applied == [] and (home / "config.yaml").read_bytes() == before
    assert migrations.migrate_and_apply_catalog([home], home, wait=0.3) == []
    assert applied == [home]


def test_a_broken_profile_never_leaves_the_other_homes_without_their_catalog(home, monkeypatch):
    """Review F10-52 (round 3): the migration fails on one profile's unreadable config. The
    catalog still reaches the root (readable, nothing to rename), the broken profile is named,
    and nobody is told that "another process" was migrating."""
    from janitor import catalog as janitor_catalog

    applied: list = []
    monkeypatch.setattr(janitor_catalog, "apply_quietly", lambda h: applied.append(h))
    (home / "config.yaml").write_text("janitor:\n  skills: [janitor-onboarding]\n", encoding="utf-8")
    broken = home / "profiles" / "roto"
    broken.mkdir(parents=True)
    (broken / "config.yaml").write_text("a: [unclosed\n", encoding="utf-8")
    renamed = home / "profiles" / "pendiente"
    renamed.mkdir()
    (renamed / "config.yaml").write_text("janitor:\n  skills: [docx]\n", encoding="utf-8")

    notes = migrations.migrate_and_apply_catalog([home, broken, renamed], home, wait=0.3)

    text = " ".join(notes)
    assert applied == [home]
    assert str(broken / "config.yaml") in text and "otro proceso" not in text
    assert str(renamed) in text  # waits for the migration: the catalog would drop `docx`
    assert read_layout_version(home) == 2


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        pytest.param("agent:\n  disabled_toolsets:\n    - browser  # mío\n", ["browser", "catalog"], id="user-list-kept"),
        pytest.param("agent:\n  disabled_toolsets: []\n", ["catalog"], id="empty-list"),
        pytest.param("agent:\n  max_turns: 60\n", ["catalog"], id="agent-without-the-key"),
    ],
)
def test_catalog_toolset_is_added_to_the_users_list_without_removing_anything(home, written, expected):
    """Directive #19 (F10-52): the desktop chat's ``manage_catalog`` (upstream's Skills Hub and plugin
    catalog) is switched off in existing homes too; whatever the user disabled stays disabled."""
    path = home / "config.yaml"
    path.write_text(written, encoding="utf-8")

    report = _run(home)

    if "[]" not in written:  # an empty flow list is rewritten as a block list; anything else only grows
        _only_insertions(written, path.read_text(encoding="utf-8"))
    assert _config(path)["agent"]["disabled_toolsets"] == expected
    assert "agent.disabled_toolsets: + catalog" in report
    assert "agent.disabled_toolsets" not in _run(home)  # a second run has nothing left to add


def test_catalog_toolset_already_disabled_is_left_alone(home):
    written = "agent:\n  disabled_toolsets: [catalog, browser]\n"
    path = home / "config.yaml"
    path.write_text(written, encoding="utf-8")

    report = _run(home)

    assert _config(path)["agent"]["disabled_toolsets"] == ["catalog", "browser"]
    assert "disabled_toolsets" not in report


def test_a_disabled_toolsets_that_is_not_a_list_is_reported_not_rewritten(home):
    written = "agent:\n  disabled_toolsets: browser\n"
    path = home / "config.yaml"
    path.write_text(written, encoding="utf-8")

    report = _run(home)

    assert _config(path)["agent"]["disabled_toolsets"] == "browser"
    assert "a mano: agent.disabled_toolsets: añade catalog" in report
