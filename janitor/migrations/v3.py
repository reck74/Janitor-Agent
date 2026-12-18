"""Layout v3: the settings the v1.0.4 seed gives a new home, brought to existing homes.

``janitor/seed.py`` writes ``assets/janitor/config.yaml`` only into a NEW home, so a
home seeded before the Hermes v1.0.4 sync lacks what that seed added (plan
``plan-fase10.md`` §3.1, tasks F10-16 / F10-34). This step adds it to the root's
``config.yaml`` and to every profile's (``profiles/<name>/config.yaml``):

* ``nous.guest: false``, ``tools.connectors.enabled: false``, ``cli.expose_on_path: false``,
  ``plugins.auto_apply: false``, ``plugins.auto_update_check_hours: 0``,
  ``plugins.install_defaults: false`` (no default catalog plugin is installed, touchpoint
  ``default-plugins-off``) — only where the key is absent; a key that is present is the
  user's, whatever its value, and is reported;
* ``plugins.enabled`` gains ``janitor`` when it lacks it (the app's Janitor screens need the
  plugin; an agent made from upstream's «Agentes» page is born without it), unless the user
  put it in ``plugins.disabled`` (reported);
* ``plugins.disabled`` gains the default catalog plugins the base refuses (nothing is
  removed from it); one the user lists in ``plugins.enabled`` is kept on and reported.
  ``google`` (the Gemini provider) is not refused (owner, 2026-12-18): upstream's
  left-core migration installs it, at the catalog's pin, only into a home that uses
  Gemini, and a ``plugins.disabled`` entry would leave that user without a provider;
  a home that does not use Gemini never downloads it (``plugins.install_defaults: false``);
* ``agent.disabled_toolsets`` gains ``catalog`` (the desktop chat's ``manage_catalog``, which
  searches and installs from upstream's Skills Hub and plugin catalog; directive #19, task
  F10-52) when it lacks it; nothing is removed from the list, and a value that is not a list
  is reported instead of rewritten;
* ``janitor.skills`` / ``janitor.catalog_seen``: ``docx``, ``xlsx`` and ``powerpoint`` become
  ``microsoft-office`` and ``notion`` leaves; when that happens the catalog is re-applied
  to that home (``janitor.catalog.reconcile_config``, written in place, so a later
  ``janitor.catalog.apply`` is a no-op).

Reported, never changed: ``skills.project_discovery`` still on (directive #19: switched
off by hand; app button = task F8-27) and a ``honcho.json`` (its old schema is migrated
by the Honcho plugin when it activates). Untouched on purpose (owner, §3.1):
``auth.adopt_external_logins``, ``web.keyless_fallback``, ``model_catalog.enabled``.
Upstream's own ``_config_version`` migration is not this step's: ``janitor update``
runs it for every home in its finish phase (``janitor/update_child.py``) and the engine
offers it on start.

The values are frozen here on purpose: a later seed may change, a migration may not.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import hermes_yaml as yaml

from janitor.migrations import yaml_edit
from janitor.migrations.yaml_edit import Action, ExtendList, ReplaceList, SetKey, Unsupported

VERSION = 3

Out = Callable[[str], None]

SETTINGS: tuple[tuple[tuple[str, ...], object], ...] = (
    (("nous", "guest"), False),
    (("tools", "connectors", "enabled"), False),
    (("cli", "expose_on_path"), False),
    (("plugins", "auto_apply"), False),
    (("plugins", "auto_update_check_hours"), 0),
    (("plugins", "install_defaults"), False),
)
OWN_PLUGIN = "janitor"
REFUSED_PLUGINS: tuple[str, ...] = ("hermes-mobile-app-connector", "qqbot", "weixin")
PLUGIN_LABELS = {
    "hermes-mobile-app-connector": "el conector de la app móvil",
    "qqbot": "qqbot",
    "weixin": "weixin",
}
DISABLED_TOOLSETS: tuple[str, ...] = ("catalog",)
SKILL_REPLACED = {"docx": "microsoft-office", "xlsx": "microsoft-office", "powerpoint": "microsoft-office"}
SKILL_RETIRED = frozenset({"notion"})

_MISSING = object()

# An action and what it means for the user (shown only if it is written).
Step = tuple[Action, list[str]]


@dataclass
class HomePlan:
    """What v3 does to one ``config.yaml`` (root or profile)."""

    root: Path
    path: Path
    original: bytes
    new: Optional[bytes] = None
    changes: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    manual: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.path.relative_to(self.root).as_posix()

    @property
    def changed(self) -> bool:
        return self.new is not None and self.new != self.original


@dataclass
class Plan:
    root: Path
    homes: list[HomePlan] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)

    @property
    def to_write(self) -> list[HomePlan]:
        return [h for h in self.homes if h.changed]


def _get(config: dict, path: tuple[str, ...]):
    node: object = config
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return _MISSING
        node = node[key]
    return node


def _blocked(config: dict, path: tuple[str, ...]) -> Optional[str]:
    """The dotted prefix of ``path`` that holds something other than a section, if any."""
    node: object = config
    for i, key in enumerate(path[:-1]):
        node = node.get(key) if isinstance(node, dict) else None
        if node is not None and not isinstance(node, dict):
            return ".".join(path[: i + 1])
        if node is None:
            return None
    return None


def _show(value) -> str:
    return yaml.safe_dump(value, default_flow_style=True, width=yaml.ROUNDTRIP_YAML_WIDTH).strip().removesuffix("...").strip()


def _plan_settings(config: dict, home: HomePlan, actions: list[Step]) -> None:
    for path, value in SETTINGS:
        dotted = ".".join(path)
        current = _get(config, path)
        if current is not _MISSING:
            if current != value:
                home.kept.append(f"{dotted} ya vale {_show(current)}: lo decidiste tú, no lo toco")
            continue
        blocked = _blocked(config, path)
        if blocked:
            home.manual.append(f"{dotted}: {_show(value)} (no lo pongo: {blocked} no es una sección)")
            continue
        actions.append((SetKey(path, value), [f"{dotted}: {_show(value)}"]))


def _name_list(value) -> Optional[list]:
    if value is None or value is _MISSING:
        return []
    return list(value) if isinstance(value, list) else None


def _plan_own_plugin(config: dict, home: HomePlan, actions: list[Step]) -> None:
    """Every agent loads Janitor's plugin: without it the app's Janitor screens fail
    (an agent created from upstream's «Agentes» page is born without it)."""
    enabled = _name_list(_get(config, ("plugins", "enabled")))
    disabled = _name_list(_get(config, ("plugins", "disabled"))) or []
    if enabled is not None and OWN_PLUGIN in enabled:
        return
    if OWN_PLUGIN in disabled:
        home.manual.append(f"plugins.disabled lleva {OWN_PLUGIN}: lo apagaste tú y no lo enciendo, "
                           "pero sin él las pantallas de Janitor de la app no funcionan con este agente")
        return
    if enabled is None or _blocked(config, ("plugins", "enabled")):
        home.manual.append(f"plugins.enabled: añade {OWN_PLUGIN} (no lo toco: no es una lista)")
        return
    actions.append((ExtendList(("plugins", "enabled"), (OWN_PLUGIN,)),
                    [f"plugins.enabled: + {OWN_PLUGIN} (sin él las pantallas de Janitor de la app fallan)"]))


#: Said of a refused default plugin found in ``plugins.enabled``: who turned it on is not known.
KEPT_PLUGIN = "está en plugins.enabled y sigue encendido"


def _command(home: HomePlan) -> str:
    """``janitor`` or ``janitor -p <name>``: the command that reaches the agent of ``home``."""
    folder = home.path.parent
    return f"janitor -p {folder.name}" if folder.parent.name == "profiles" else "janitor"


def _plan_plugins(config: dict, home: HomePlan, actions: list[Step]) -> None:
    enabled = _name_list(_get(config, ("plugins", "enabled"))) or []
    disabled = _name_list(_get(config, ("plugins", "disabled")))
    wanted = [p for p in REFUSED_PLUGINS if p not in enabled and (disabled is None or p not in disabled)]
    for name in REFUSED_PLUGINS:
        if name in enabled:
            home.kept.append(f"{PLUGIN_LABELS[name]} {KEPT_PLUGIN}; para apagarlo: "
                             f"{_command(home)} plugins disable {name}")
    if not wanted:
        return
    labels = ", ".join(PLUGIN_LABELS[p] for p in wanted)
    blocked = _blocked(config, ("plugins", "disabled"))
    if disabled is None or blocked:
        home.manual.append(f"plugins.disabled: añade {labels} (no lo toco: no es una lista)")
        return
    actions.append((ExtendList(("plugins", "disabled"), tuple(wanted)), [f"plugins.disabled: + {labels} (no se descargan)"]))


def _plan_toolsets(config: dict, home: HomePlan, actions: list[Step]) -> None:
    """The desktop chat never installs from upstream's catalogs (directive #19): ``catalog`` is
    added to the user's own list, never replacing it."""
    current = _get(config, ("agent", "disabled_toolsets"))
    listed = _name_list(current)
    wanted = [t for t in DISABLED_TOOLSETS if listed is None or t not in listed]
    if not wanted:
        return
    blocked = _blocked(config, ("agent", "disabled_toolsets"))
    if blocked:
        home.manual.append(f"agent.disabled_toolsets: añade {', '.join(wanted)} (no lo toco: {blocked} no es una sección)")
        return
    if listed is None:
        home.manual.append(
            f"agent.disabled_toolsets: añade {', '.join(wanted)} (no lo toco: vale {_show(current)}, no es una lista)"
        )
        return
    actions.append(
        (
            ExtendList(("agent", "disabled_toolsets"), tuple(wanted)),
            [f"agent.disabled_toolsets: + {', '.join(wanted)} (el agente no instala desde el catálogo externo por el chat)"],
        )
    )


def _renamed(ids: list) -> list:
    out: list = []
    for sid in ids:
        key = sid.strip() if isinstance(sid, str) else sid
        if key in SKILL_RETIRED:
            continue
        new = SKILL_REPLACED.get(key, sid)
        if new not in out:
            out.append(new)
    return out


def _plan_catalog(config: dict, home: HomePlan, actions: list[Step]) -> None:
    from janitor import catalog as cat

    janitor_cfg = config.get("janitor")
    if not isinstance(janitor_cfg, dict):
        return
    touched = False
    wanted = copy.deepcopy(config)
    for key in (cat.SKILLS_KEY, cat.SEEN_KEY):
        ids = janitor_cfg.get(key)
        if not isinstance(ids, list):
            continue
        new = _renamed(ids)
        if new != ids:
            wanted["janitor"][key] = new
            touched = True
    if not touched:
        return
    messages = []
    listed = [s for s in janitor_cfg.get(cat.SKILLS_KEY) or [] if isinstance(s, str)]
    replaced = [s for s in listed if s.strip() in SKILL_REPLACED]
    if replaced:
        messages.append(f"janitor.skills: {', '.join(replaced)} → microsoft-office (upstream las fusionó en una)")
    if any(s.strip() in SKILL_RETIRED for s in listed):
        messages.append("janitor.skills: fuera notion (salió del catálogo)")
    reconciled, result = cat.reconcile_config(wanted, home.path.parent)
    messages.append("catálogo de skills reaplicado a este agente (skills.external_dirs al día)")
    if result.added:
        messages.append(f"janitor.skills: su plantilla trae además {', '.join(result.added)}")
    if result.dropped:
        messages.append(f"janitor.skills: fuera {', '.join(result.dropped)} (salieron del catálogo)")
    for path in (("janitor", cat.SKILLS_KEY), ("janitor", cat.SEEN_KEY), ("skills", "external_dirs")):
        before, after = _get(config, path), _get(reconciled, path)
        if after is not _MISSING and after != before:
            actions.append((ReplaceList(path, tuple(after)), messages))
            messages = []


def _notices(config: dict, home: HomePlan) -> None:
    if _get(config, ("skills", "project_discovery")) is not False:
        home.notices.append(
            "skills.project_discovery sigue encendida: el motor cargaría skills de cualquier repo que abras. "
            "No la apago yo (la apagas a mano con skills.project_discovery: false; la app tendrá un botón)."
        )


def _render(home: HomePlan, text: str, config: dict, steps: list[Step]) -> None:
    actions = [action for action, _ in steps]
    expected = yaml_edit.apply_plain(config, actions)
    try:
        new_text = yaml_edit.edit_text(text, actions)
        if yaml.safe_load(new_text) != expected:
            raise Unsupported("no queda como debía al editarlo")
    except Unsupported as why:
        try:
            new_text, left = yaml_edit.append_text(text, actions, config)
        except Unsupported:
            new_text, left = text, list(actions)
        applied = [a for a in actions if a not in left]
        if yaml.safe_load(new_text) != yaml_edit.apply_plain(config, applied):
            raise RuntimeError(f"{home.path}: no consigo añadir las claves sin romper el archivo") from None
        home.manual.extend(f"{'.'.join(a.path)} (no lo escribo: el archivo {why})" for a in left)
        actions = applied
    home.changes.extend(m for action, messages in steps if action in actions for m in messages)
    home.new = new_text.encode("utf-8")


#: Planner run after this step's own by :func:`plan_config` (``janitor.profile_ensure`` adds
#: the seed's settings to an agent upstream created): it sees the config and the steps so far.
Planner = Callable[[dict, HomePlan, list[Step]], None]


def plan_config(root: Path, path: Path, *, extra: Optional[Planner] = None) -> HomePlan:
    """What v3 does to ``path`` (a missing file reads as an empty config), plus ``extra``."""
    original = path.read_bytes() if path.is_file() else b""
    home = HomePlan(root=root, path=path, original=original)
    try:
        text = original.decode("utf-8")
        config = yaml.safe_load(text)
    except Exception as exc:  # health: allow BLE001 -- any parse error stops the migration
        raise RuntimeError(f"{path} no se puede leer ({exc}); arréglalo y vuelve a intentarlo") from exc
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise RuntimeError(f"{path} no es un mapa YAML; arréglalo y vuelve a intentarlo")
    steps: list[Step] = []
    _plan_settings(config, home, steps)
    _plan_own_plugin(config, home, steps)
    _plan_plugins(config, home, steps)
    _plan_toolsets(config, home, steps)
    _plan_catalog(config, home, steps)
    if extra is not None:
        extra(config, home, steps)
    _notices(yaml_edit.apply_plain(config, [action for action, _ in steps]), home)
    if steps:
        _render(home, text, config, steps)
    return home


def build_plan(root: Path) -> Plan:
    from janitor.catalog import janitor_homes

    plan = Plan(root=root)
    for home in janitor_homes(root):
        path = home / "config.yaml"
        if path.is_file():
            plan.homes.append(plan_config(root, path))
    if (root / "honcho.json").is_file():
        plan.notices.append(
            "honcho.json existe y no lo toco: si está en el formato viejo, el plugin de Honcho lo "
            "convierte cuando lo actives."
        )
    return plan


def databases(plan: Plan) -> list[Path]:
    """``state.db`` of every home whose config this step changes (backed up first)."""
    dbs = [h.path.parent / "state.db" for h in plan.to_write]
    return [db for db in dbs if db.is_file()]


def describe(plan: Plan, out: Out) -> None:
    for home in plan.homes:
        lines = (
            [f"    + {c}" for c in home.changes if home.changed]
            + [f"    = {k}" for k in home.kept]
            + [f"    ! a mano: {m}" for m in home.manual]
            + [f"    ! {n}" for n in home.notices]
        )
        if lines:
            out(f"  {home.label}:")
            for line in lines:
                out(line)
    for notice in plan.notices:
        out(f"  ! {notice}")
