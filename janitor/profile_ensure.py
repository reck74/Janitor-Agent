"""Every agent is a Janitor agent, whoever created it (task F10-52).

A Janitor agent is a Hermes profile (directive #19). Janitor's own ways of creating one
(the seed, ``janitor plantillas crear``, ``janitor profile create``) give it Janitor's
setup at once. Upstream's ways do not: the app's «Agentes» page (``profiles.create`` /
``POST /api/profiles`` → ``hermes_cli.profile_provision.provision_profile``), the bots
page and a clone made there write only what upstream writes. This pass brings such a
profile up to what a Janitor agent has, once per profile, at the next start of the
launcher (``janitor.cli``, which every start of the app's backend goes through) or at
``janitor update``'s finish, under the home's :class:`janitor.migrations.MigrationLock`.

What it adds, only where missing (a key that is present is the user's, whatever its
value, and is reported; nothing is ever removed):

* every profile: what the current layout step adds to an existing home
  (:func:`janitor.migrations.v3.plan_config`: ``nous.guest``, connectors, ``cli.expose_on_path``,
  the plugin settings, ``janitor`` in ``plugins.enabled``, the refused default plugins in
  ``plugins.disabled``, ``catalog`` in ``agent.disabled_toolsets``), the
  ``.no-bundled-skills`` marker and the ``sentry-janitor`` skin file;
* a profile Janitor never set up (its config has no ``janitor:`` section: only Janitor
  writes one): the rest of the seed (``assets/janitor/config.yaml`` provisioned from the
  catalog's ``main`` template: language, skin, persona settings, approvals,
  ``skills.project_discovery: false``, ``janitor.skills`` and ``skills.external_dirs``…),
  never its ``model`` block, and Janitor's ``SOUL.md`` when the profile still has
  upstream's default one (one the user wrote is kept and reported).

In a profile Janitor never set up, a default catalog plugin the engine turned on by itself
moves from ``plugins.enabled`` to ``plugins.disabled`` (still installed; owner, 2026-12-17).
Only the engine's own record says which: ``_default_plugins_installed`` in that profile's
``config.yaml``. A plugin without that record (one the user turned on, as in an agent made
with the pre-1.0 app, whose engine turned nothing on by itself) or one the left-core
migration installed because the profile used the feature (``_left_core_installed``) stays on, and so
does one whose feature the profile uses (``google`` with Gemini; owner, 2026-12-18). Upstream's skill pack, if a create copied it before Janitor reached the
profile, is only reported: ``janitor limpiar-skills`` (:mod:`janitor.limpiar_skills`) sends
it to the trash when the user confirms.

Two entry points: :func:`on_profile_created`, which upstream's ``provision_profile`` calls on
every profile it creates before seeding anything (touchpoint ``profile-create-hooks``,
registered by the Janitor plugin), and :func:`ensure_profiles`, the start-up pass that stays
as a safety net for a profile made where the hook was not registered.

``<profile>/.janitor-agente`` records that the pass is done for that profile, so a
later start costs one ``stat`` per profile and something the user changes afterwards
(a key removed, the opt-out marker deleted) is never put back. A profile whose
``config.yaml`` cannot be read is reported by name and left unmarked; the others go on.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

import hermes_yaml as yaml

from janitor.home import ASSETS_ROOT

DONE_MARKER = ".janitor-agente"
SKIN_FILE = "sentry-janitor.yaml"
_DONE_TEXT = (
    "Janitor preparó este agente (directiva 19). Mientras exista este archivo no lo vuelve a revisar:\n"
    "lo que cambies después en su config.yaml se queda como lo dejes.\n"
)
_NO_BUNDLED_TEXT = (
    "Janitor homes start without Hermes' bundled skills (essential skills only).\n"
    "Delete this file to re-enable bundled-skill sync on the next update.\n"
)
# Never taken from the seed: the model is the user's (upstream copies the main agent's into a new
# profile), the config version is upstream's migration, external_dirs is the catalog's (below).
_NOT_FROM_SEED = frozenset({("model",), ("_config_version",), ("skills", "external_dirs")})

@dataclass
class Report:
    """What :func:`ensure_profiles` did: lines for the user, and the profiles it could not finish."""

    lines: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)


def mark_done(profile: Path) -> None:
    """Record that ``profile`` has Janitor's setup (also written by Janitor's own ways of creating one)."""
    (profile / DONE_MARKER).write_text(_DONE_TEXT, encoding="utf-8")


def pending_profiles(root: Path) -> list[Path]:
    """Live named profiles of ``root`` the pass has not finished (a few ``stat`` each).

    Only what upstream lists as a profile: a valid id, an identity file, no deletion mark. A
    deleted profile's shell that something recreated is never filled in."""
    from hermes_constants import PROFILE_ID_RE, named_profile_is_live

    profiles = Path(root) / "profiles"
    if not profiles.is_dir():
        return []
    return sorted(p for p in profiles.iterdir()
                  if PROFILE_ID_RE.match(p.name) and not p.is_symlink() and not (p / DONE_MARKER).exists()
                  and named_profile_is_live(p))


def _set_up_by_janitor(config: dict) -> bool:
    return isinstance(config.get("janitor"), dict)


def _missing(current: dict, wanted: dict, prefix: tuple[str, ...]) -> Iterator[tuple[str, tuple[str, ...], object]]:
    """``("set" | "kept" | "blocked", path, value)`` for each key of ``wanted`` against ``current``
    (a list that is present is left to the v3 planners, which add to it)."""
    for key, value in wanted.items():
        path = (*prefix, key)
        if path in _NOT_FROM_SEED:
            continue
        here = current.get(key)
        if here is None:
            yield "set", path, value
        elif isinstance(value, dict):
            if isinstance(here, dict):
                yield from _missing(here, value, path)
            else:
                yield "blocked", path, here
        elif not isinstance(value, list) and here != value:
            yield "kept", path, here


def _seed_planner(home: Path) -> Callable:
    """The v3 planner extension for a profile Janitor never set up: the seed's missing keys."""
    from janitor import catalog as cat
    from janitor.migrations import v3
    from janitor.migrations import yaml_edit
    from janitor.migrations.yaml_edit import ReplaceList, SetKey
    from janitor.seed import seed_config

    def plan(config: dict, plan_home, steps: list) -> None:
        if _set_up_by_janitor(config):
            return
        planned = yaml_edit.apply_plain(config, [action for action, _ in steps])
        for kind, path, value in _missing(planned, seed_config(home), ()):
            dotted = ".".join(path)
            if kind == "kept":
                kept = f"{dotted} ya vale {v3._show(value)}: lo decidiste tú, no lo toco"
                if kept not in plan_home.kept:  # v3 already reported its own settings
                    plan_home.kept.append(kept)
            elif kind == "blocked":
                plan_home.manual.append(f"{dotted}: no lo pongo ({dotted} vale {v3._show(value)}, no es una sección)")
            elif v3._blocked(planned, path):
                plan_home.manual.append(f"{dotted}: no lo pongo ({v3._blocked(planned, path)} no es una sección)")
            else:
                shown = "(sección de Janitor)" if isinstance(value, dict) else v3._show(value)
                steps.append((SetKey(path, value), [f"{dotted}: {shown}"]))
        _plan_engine_defaults_off(config, plan_home, steps, home)
        wanted = yaml_edit.apply_plain(config, [action for action, _ in steps])
        reconciled, _ = cat.reconcile_config(wanted, home)
        before = v3._get(wanted, ("skills", "external_dirs"))
        after = v3._get(reconciled, ("skills", "external_dirs"))
        if after is not v3._MISSING and after != before:
            action = SetKey(("skills", "external_dirs"), list(after)) if before in (v3._MISSING, None) \
                else ReplaceList(("skills", "external_dirs"), tuple(after))
            steps.append((action, ["skills.external_dirs: las skills del catálogo de Janitor"]))

    return plan


def _engine_defaults(config: dict, home: Path) -> list[str]:
    """The plugins the engine installed and turned on by itself in this profile: those its default-plugin
    installer recorded, ``_default_plugins_installed``. Never one the left-core migration recorded,
    ``_left_core_installed``: that one was installed because the profile used the feature. Nor one, other
    than those the base refuses, whose left-core feature this profile uses (Gemini for ``google``; owner,
    2026-12-18), even before that migration has recorded it: turning it off would leave the agent without
    it. Without the record there is nothing to attribute to the engine."""
    def recorded(key: str) -> list[str]:
        names = config.get(key)
        return [str(n) for n in names] if isinstance(names, list) else []

    used = set(recorded("_left_core_installed"))
    names = [n for n in recorded("_default_plugins_installed") if n != "janitor" and n not in used]
    names = [n for i, n in enumerate(names) if n not in names[:i]]
    return [n for n in names if not _feature_used(n, home)]


def _feature_used(plugin: str, home: Path) -> bool:
    """``home`` uses the feature that left upstream's core into ``plugin`` (upstream's own read-only
    predicate, ``hermes_cli.left_core_migration``; the profile's files only, never this process'
    environment). Always false for a plugin the base refuses."""
    from janitor.migrations import v3

    if plugin in v3.REFUSED_PLUGINS:
        return False
    from hermes_cli.left_core_migration import LEFT_CORE, feature_in_use

    return any(f.plugin == plugin and feature_in_use(f, home, process_env=False) for f in LEFT_CORE)


def _plan_engine_defaults_off(config: dict, plan_home, steps: list, home: Path) -> None:
    """In a profile Janitor never set up, a plugin in ``plugins.enabled`` that the engine's record says
    it installed (:func:`_engine_defaults`) was turned on by the engine, not by the user: it moves to
    ``plugins.disabled`` (owner, 2026-12-17). Nothing is uninstalled."""
    from janitor.migrations import v3
    from janitor.migrations import yaml_edit
    from janitor.migrations.yaml_edit import ExtendList, ReplaceList

    planned = yaml_edit.apply_plain(config, [action for action, _ in steps])
    plugins = planned.get("plugins")
    enabled = plugins.get("enabled") if isinstance(plugins, dict) else None
    disabled = plugins.get("disabled") if isinstance(plugins, dict) else None
    if not isinstance(enabled, list) or not isinstance(disabled, (list, type(None))):
        return
    defaults = _engine_defaults(config, home)
    moving = [n for n in enabled if n in defaults]
    if not moving:
        return
    labels = [v3.PLUGIN_LABELS.get(n, n) for n in moving]
    plan_home.kept[:] = [k for k in plan_home.kept if not any(k.startswith(f"{label} {v3.KEPT_PLUGIN}")
                                                               for label in labels)]
    message = (f"plugins: {', '.join(moving)} pasan a plugins.disabled. Los encendió el motor por su cuenta "
               "(así consta en su registro de plugins por defecto), no tú; siguen instalados. Para reactivar uno: "
               f"janitor -p {home.name} plugins enable <nombre>")
    steps.append((ReplaceList(("plugins", "enabled"), tuple(n for n in enabled if n not in moving)), [message]))
    add = tuple(n for n in moving if n not in (disabled or []))
    if add:
        steps.append((ExtendList(("plugins", "disabled"), add), []))


def on_profile_created(path: Path, request: object = None) -> None:
    """``hermes_cli.profile_provision`` create hook (touchpoint ``profile-create-hooks``): the profile
    just created is a Janitor agent before upstream seeds its skill pack or default plugins.

    Registered by the Janitor plugin in every process that loads it (the app's gateway). Under the
    home's migration lock; if another process holds it past the wait, only the opt-out marker is
    written and the start-up pass finishes the rest (the step is reported as a warning)."""
    import logging

    from janitor.migrations import WAIT_SECONDS, MigrationLock
    from janitor.seed import NO_BUNDLED_SKILLS_MARKER

    profile = Path(path)
    root = profile.parent.parent
    log = logging.getLogger(__name__)
    with MigrationLock(root, wait=WAIT_SECONDS) as lock:
        if not lock.acquired:
            marker = profile / NO_BUNDLED_SKILLS_MARKER
            if not marker.exists():
                marker.write_text(_NO_BUNDLED_TEXT, encoding="utf-8")
            raise RuntimeError(f"otro proceso usaba {root}: el agente '{profile.name}' se termina de preparar "
                               "en el próximo arranque")
        for line in ensure_profile(root, profile):
            log.info("agente %s: %s", profile.name, line)


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".janitor", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _short(names: list[str], limit: int = 6) -> str:
    return ", ".join(names[:limit]) + (f" y {len(names) - limit} más" if len(names) > limit else "")


def ensure_profile(root: Path, profile: Path) -> list[str]:
    """Give ``profile`` Janitor's setup (see the module docstring); returns what to tell the user.

    Raises when its ``config.yaml`` cannot be read or written: nothing is marked done then."""
    from janitor.migrations import v3
    from janitor.seed import NO_BUNDLED_SKILLS_MARKER, _soul_is_replaceable

    config_path = profile / "config.yaml"
    # Raises, naming the file, when it cannot be read or is not a mapping.
    plan = v3.plan_config(root, config_path, extra=_seed_planner(profile))
    fresh = not _set_up_by_janitor(yaml.safe_load(plan.original.decode("utf-8")) or {})

    lines: list[str] = []
    if plan.changed:
        # A create still under way (upstream writes the model and logins after publishing the
        # profile) may have written it since: never replace what was not read; next start retries.
        if (config_path.read_bytes() if config_path.is_file() else b"") != plan.original:
            raise RuntimeError(f"{config_path} cambió mientras lo revisaba; lo reviso en el próximo arranque")
        _atomic_write(config_path, plan.new)
        lines += [f"+ {c}" for c in plan.changes]
    lines += [f"= {k}" for k in plan.kept] + [f"! a mano: {m}" for m in plan.manual]
    lines += [f"! {n}" for n in plan.notices]

    soul = profile / "SOUL.md"
    if fresh:
        if _soul_is_replaceable(soul):
            if soul.is_symlink():
                soul.unlink()
            _atomic_write(soul, (ASSETS_ROOT / "SOUL.md").read_bytes(), mode=0o644)
            lines.append("+ SOUL.md: la identidad de Janitor (tenía la de upstream)")
        else:
            lines.append("= SOUL.md es tuyo: no lo toco")
    skin = profile / "skins" / SKIN_FILE
    if not skin.exists():
        source = root / "skins" / SKIN_FILE
        skin.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source if source.is_file() else ASSETS_ROOT / SKIN_FILE, skin)
        lines.append(f"+ skins/{SKIN_FILE}")
    marker = profile / NO_BUNDLED_SKILLS_MARKER
    if not marker.exists() and not marker.is_symlink():
        marker.write_text(_NO_BUNDLED_TEXT, encoding="utf-8")
        lines.append(f"+ {NO_BUNDLED_SKILLS_MARKER}: no recibe más skills del paquete de upstream")

    from janitor import limpiar_skills

    bundled = limpiar_skills.skills_de_upstream(profile).nombres
    if bundled:
        lines.append(f"! ya tenía {len(bundled)} skills del paquete de upstream ({_short(bundled)}): no borro "
                     f"ninguna. Para mandar a la papelera las que no editaste: {limpiar_skills.ORDEN} {profile.name}")
    mark_done(profile)
    return lines


def ensure_profiles(root: Path) -> Report:
    """:func:`ensure_profile` for every profile of ``root`` not done yet; one failure never stops the rest.

    The caller holds ``root``'s :class:`~janitor.migrations.MigrationLock`."""
    report = Report()
    for profile in pending_profiles(root):
        try:
            lines = ensure_profile(root, profile)
        except Exception as exc:  # health: allow BLE001 -- one broken profile must not stop the others; reported by name
            report.failed.append(f"no pude preparar el agente '{profile.name}' como Janitor: {exc}")
            continue
        if lines:
            report.lines.append(f"Agente '{profile.name}' preparado como Janitor:")
            report.lines += [f"    {line}" for line in lines]
    return report
