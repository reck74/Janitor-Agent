"""Specialist agents from templates: ``janitor plantillas list|crear``.

A Janitor agent is a Hermes profile (directive #19). A template
(``janitor/templates/<name>/template.yaml`` + a role-only ``SOUL.md``) creates
one with :func:`create_from_template`:

1. ``create_profile(name, no_skills=True)`` — a fresh profile, never a clone
   (``--clone`` copies ``memories/``: specialists share no memory).
2. Config = Janitor's base config (``assets/janitor/config.yaml``) < the model
   block ``create_profile`` copied from the main agent < ``template.config``;
   ``janitor.template`` / ``janitor.skills`` come from the catalog and
   ``janitor.catalog.apply`` generates ``skills.external_dirs``.
3. ``SOUL.md`` = the main persona verbatim + the template's role section
   (the persona is a product invariant, directive #18).
4. The ``sentry-janitor`` skin.
5. The credentials of the profile's model provider, copied from the main
   agent's ``.env`` (each profile resolves its own ``.env``). Only that
   provider's API-key and base-URL variables, never messaging tokens.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional

import hermes_yaml as yaml

from janitor.home import ASSETS_ROOT, PACKAGE_ROOT

TEMPLATES_ROOT = PACKAGE_ROOT / "templates"
SKIN_FILE = "sentry-janitor.yaml"
_SOUL_SEPARATOR = "\n\n---\n\n"
# Providers whose key variable is not in ``hermes_cli.auth.PROVIDER_REGISTRY``
# (upstream hardcodes the same names in ``hermes_cli.main``'s provider check).
_UNREGISTERED_PROVIDER_KEYS = {"openrouter": ("OPENROUTER_API_KEY",)}
# What a model id or provider name may look like to be copied without credentials (F8-17):
# a plain name, never a URL or something with spaces.
_PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}")
# Where the model of an agent created without credentials comes from (``model_for_new_agent``).
_USERINFO = re.compile(r"[^/@]*:[^/@]*@")
# A seed directory older than this is left over from a killed creation (the child's
# timeout is 120 s): the next creation removes it.
SEED_PREFIX = ".janitor-semilla-"
SEED_MAX_AGE = 3600.0
MODEL_FROM_MAIN = "principal"
MODEL_CUSTOM_PROVIDER = "personalizado"
MODEL_PRESET = "sin_modelo"


class TemplateError(ValueError):
    """A template is missing or malformed, or the profile cannot be created."""


@dataclass(frozen=True)
class Template:
    name: str
    display_name: str
    description: str
    config: dict
    role_soul: str
    inherit_soul: bool = True


@dataclass
class Created:
    name: str
    path: Path
    template: str
    skills: list[str] = field(default_factory=list)
    env_keys: list[str] = field(default_factory=list)


def _load(directory: Path) -> Template:
    meta_path = directory / "template.yaml"
    try:
        data = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise TemplateError(f"{meta_path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("name") != directory.name:
        raise TemplateError(f"{meta_path}: `name` must be {directory.name!r}")
    config = data.get("config") or {}
    if not isinstance(config, dict):
        raise TemplateError(f"{meta_path}: `config` must be a mapping")
    soul_path = directory / "SOUL.md"
    role = soul_path.read_text(encoding="utf-8").strip() if soul_path.is_file() else ""
    if not role:
        raise TemplateError(f"{soul_path}: the role section is missing")
    return Template(
        name=directory.name,
        display_name=str(data.get("display_name") or directory.name),
        description=str(data.get("description") or ""),
        config=config,
        role_soul=role,
        inherit_soul=bool(data.get("inherit_soul", True)),
    )


def list_templates(root: Path = TEMPLATES_ROOT) -> list[Template]:
    return [_load(d) for d in sorted(root.iterdir()) if (d / "template.yaml").is_file()] if root.is_dir() else []


def get_template(name: str, root: Path = TEMPLATES_ROOT) -> Template:
    directory = root / name
    if not (directory / "template.yaml").is_file():
        known = ", ".join(t.name for t in list_templates(root)) or "ninguna"
        raise TemplateError(f"no existe la plantilla {name!r} (disponibles: {known})")
    return _load(directory)


def compose_soul(template: Template) -> str:
    """Main persona (verbatim) + the template's role section."""
    if not template.inherit_soul:
        return template.role_soul + "\n"
    persona = (ASSETS_ROOT / "SOUL.md").read_text(encoding="utf-8").rstrip()
    return persona + _SOUL_SEPARATOR + template.role_soul + "\n"


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


@contextlib.contextmanager
def _serving(home_root: Path) -> Iterator[None]:
    """Run upstream profile code against ``home_root`` (its profiles root and model source)."""
    previous = os.environ.get("HERMES_HOME")
    os.environ["HERMES_HOME"] = str(home_root)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("HERMES_HOME", None)
        else:
            os.environ["HERMES_HOME"] = previous


def provider_env_keys(config: dict) -> list[str]:
    """The ``.env`` variables the model provider of ``config`` reads: its API keys and base URL."""
    model = config.get("model")
    provider = model.get("provider") if isinstance(model, dict) else None
    if not provider:
        return []
    from hermes_cli.auth import PROVIDER_REGISTRY
    from hermes_cli.providers import get_provider, normalize_provider

    canonical = normalize_provider(str(provider))
    keys: list[str] = list(_UNREGISTERED_PROVIDER_KEYS.get(canonical, ()))
    # A custom endpoint (``providers.<name>``) names its own key variable.
    custom = (config.get("providers") or {}).get(str(provider))
    if isinstance(custom, dict):
        keys += [str(custom[k]) for k in ("key_env", "api_key_env") if custom.get(k)]
    # The auth registry lists the key variables offline; the provider catalog adds
    # overlay extras (and a base-URL variable) without touching the network.
    for pdef in (PROVIDER_REGISTRY.get(canonical), get_provider(canonical, allow_network=False)):
        if pdef is None:
            continue
        for key in (*pdef.api_key_env_vars, pdef.base_url_env_var):
            if key and key not in keys:
                keys.append(key)
    return keys


def _env_values(path: Path) -> dict[str, str]:
    """The root ``.env`` as the engine reads it (``hermes_cli.dotenv_parser``: UTF-16 and a
    BOM decoded, latin-1 fallback, NULs dropped), ``${VAR}`` resolved as ``dotenv_values``
    did: earlier lines first, then this process's environment."""
    if not path.is_file():
        return {}
    from hermes_cli.dotenv_parser import load_dotenv_dict

    return {k: v for k, v in load_dotenv_dict(path, lookup_env=dict(os.environ)).items() if v.strip()}


def _copy_provider_env(root_env: Path, profile_env: Path, keys: list[str]) -> list[str]:
    values = _env_values(root_env)
    copied = [k for k in keys if k in values]
    if not copied:
        return []
    existing = profile_env.read_text(encoding="utf-8") if profile_env.is_file() else ""
    block = "".join(f"{k}={values[k]}\n" for k in copied)
    sep = "" if not existing or existing.endswith("\n") else "\n"
    profile_env.write_text(existing + sep + "# Copiado del agente principal por `janitor plantillas crear`.\n"
                           + block, encoding="utf-8")
    os.chmod(profile_env, 0o600)
    return copied


def _plain(value) -> bool:
    """A plain name: the allowed characters, no ``://`` and nothing shaped like ``user:password@``.

    ``anthropic/claude-x``, ``org/model:tag`` and ``model@version`` pass; ``user:pass@host/m``
    does not (a ``:`` before an ``@`` with no ``/`` in between is a URL's credentials).
    """
    return (isinstance(value, str) and bool(_PLAIN_NAME.fullmatch(value)) and "://" not in value
            and not _USERINFO.match(value))


def _known_provider(config: dict, provider: str) -> bool:
    """A built-in provider (its definition ships with the engine), not one the user defined."""
    if provider in (config.get("providers") or {}) or any(
        isinstance(c, dict) and c.get("name") == provider for c in config.get("custom_providers") or ()
    ):
        return False
    from hermes_cli.auth import PROVIDER_REGISTRY
    from hermes_cli.providers import get_provider, normalize_provider

    canonical = normalize_provider(provider)
    if canonical.startswith("custom"):
        return False
    return canonical in PROVIDER_REGISTRY or get_provider(canonical, allow_network=False) is not None


def read_root_config(root: Path) -> dict:
    try:
        data = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def model_for_new_agent(main_config: dict) -> tuple:
    """``(model block, origin, provider not copied)`` of an agent created without credentials.

    A whitelist, never a filtered copy: from the main agent only the model id
    (``model.default``) and the provider name (``model.provider``), both plain names, and
    only when the provider is a built-in one. Nothing else of the main config is read: no
    key, header, base URL or provider definition. A custom provider (``providers:``,
    ``custom_providers``, ``custom…``, or one the engine does not know) is not copied: the
    agent starts, like when the main agent has no usable model, with Janitor's preset
    model block (``assets/janitor/config.yaml``). The only thing added to a copied pair is
    that preset's public ``base_url`` when the provider is the preset's own: it is what any
    new Janitor home gets, not something of the main agent.
    """
    from janitor.seed import base_config

    preset = dict(base_config().get("model") or {})
    model = main_config.get("model")
    ident = model.get("default") if isinstance(model, dict) else None
    provider = model.get("provider") if isinstance(model, dict) else None
    if not (_plain(ident) and _plain(provider)):
        return preset, MODEL_PRESET, ""
    if not _known_provider(main_config, provider):
        return preset, MODEL_CUSTOM_PROVIDER, provider
    from hermes_cli.providers import normalize_provider

    provider = normalize_provider(provider)  # «MiniMax» is «minimax»: the name written is the engine's own
    block = {"default": ident, "provider": provider}
    if provider == preset.get("provider") and preset.get("base_url"):
        block["base_url"] = preset["base_url"]
    return block, MODEL_FROM_MAIN, ""


def _remove_stale_seeds(profiles: Path) -> None:
    """Remove seed directories a killed creation left behind (they only hold the whitelist).

    Only real directories (not links) named with the exact prefix and untouched for
    ``SEED_MAX_AGE``: a creation running right now is never touched.
    """
    import time

    limit = time.time() - SEED_MAX_AGE
    for entry in profiles.iterdir():
        if not entry.name.startswith(SEED_PREFIX) or entry.is_symlink() or not entry.is_dir():
            continue
        with contextlib.suppress(OSError):
            if entry.lstat().st_mtime < limit:
                shutil.rmtree(entry)


@contextlib.contextmanager
def _clean_source(root: Path, model: dict) -> Iterator[None]:
    """Run upstream's ``create_profile`` with ``model`` as the only thing it can seed.

    ``create_profile`` copies the model block of ``HERMES_HOME/config.yaml`` into the new
    profile (and the engine keeps a backup of that write). Pointed at the main agent it
    would carry its inline keys, headers and URLs. Here ``HERMES_HOME`` is a throwaway
    hidden directory ``<root>/profiles/.janitor-semilla-*`` whose ``config.yaml`` holds only
    the whitelisted block: upstream resolves ``<root>/profiles/<name>`` to the root, so the
    profile is still created under ``root``; the hidden name is never listed as a profile.
    """
    from hermes_constants import get_default_hermes_root

    profiles = root / "profiles"
    profiles.mkdir(parents=True, exist_ok=True)
    _remove_stale_seeds(profiles)
    source = Path(tempfile.mkdtemp(prefix=SEED_PREFIX, dir=profiles))
    try:
        seed = yaml.safe_dump({"model": model}, sort_keys=False, width=yaml.ROUNDTRIP_YAML_WIDTH)
        (source / "config.yaml").write_text(seed, encoding="utf-8")
        with _serving(source):
            if Path(get_default_hermes_root()).resolve() != root.resolve():
                raise TemplateError("no se puede crear el agente sin credenciales en esta instalación")
            yield
    finally:
        shutil.rmtree(source, ignore_errors=True)


def create_from_template(template: str, name: Optional[str] = None, home_root: Optional[Path] = None,
                         copy_credentials: bool = True) -> Created:
    """Create profile ``name`` (default: the template name) under ``home_root`` from ``template``.

    ``home_root`` defaults to the root of the running home. Refuses an existing
    profile (upstream raises ``FileExistsError``); a failure after the profile
    directory was published leaves it in place for inspection.

    ``copy_credentials=False`` (the agent created from a project, F8-17): nothing of the
    main agent's configuration or secrets is ever written into the new profile but the
    whitelist of :func:`model_for_new_agent`; ``.env`` keeps upstream's empty template.
    """
    from hermes_constants import get_default_hermes_root

    from janitor import catalog as cat

    tmpl = get_template(template)
    root = Path(home_root or get_default_hermes_root()).expanduser()
    profile_name = name or tmpl.name
    model = None if copy_credentials else model_for_new_agent(read_root_config(root))[0]

    from hermes_cli.profiles import create_profile, seed_profile_skills

    with _serving(root) if copy_credentials else _clean_source(root, model):
        try:
            profile = create_profile(profile_name, no_skills=True, description=tmpl.description)
        except FileExistsError as exc:
            raise TemplateError(f"el perfil {profile_name!r} ya existe; no se sobrescribe") from exc
        except ValueError as exc:
            raise TemplateError(str(exc)) from exc
    with _serving(root):
        seed_profile_skills(profile, quiet=True)

    config = provision_profile(profile, root, tmpl.name, compose_soul(tmpl), tmpl.config, model=model)
    env_keys = (_copy_provider_env(root / ".env", profile / ".env", provider_env_keys(config))
                if copy_credentials else [])
    return Created(profile_name, profile, tmpl.name, list(config["janitor"][cat.SKILLS_KEY]), env_keys)


def provision_profile(profile: Path, root: Path, template: str, soul: str, overrides: Optional[dict] = None,
                      model: Optional[dict] = None) -> dict:
    """Make the profile ``create_profile(no_skills=True)`` just published a Janitor agent.

    Config = Janitor's base config < what ``create_profile`` wrote (the model
    block of the main agent) < ``overrides``, provisioned from catalog
    ``template``; ``SOUL.md`` = ``soul``; the ``sentry-janitor`` skin of the
    root (or the shipped one); ``model``, when given, is the whole model block.
    Returns the config written. Only for a profile
    that was just created: it replaces those files.
    """
    from janitor import catalog as cat
    from janitor.seed import CONFIG_FILE, _CONFIG_HEADER, base_config, with_template

    config_path = profile / CONFIG_FILE
    seeded = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    config = _merge(_merge(base_config(), seeded or {}), overrides or {})
    if model is not None:
        config["model"] = dict(model)  # replaced, not merged: no preset field under another provider
    config = with_template(config, template, profile)
    config_path.write_text(_CONFIG_HEADER + cat.dump_config(config), encoding="utf-8")
    cat.apply(profile)

    (profile / "SOUL.md").write_text(soul, encoding="utf-8")

    skin_src = root / "skins" / SKIN_FILE
    skin_dst = profile / "skins" / SKIN_FILE
    skin_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(skin_src if skin_src.is_file() else ASSETS_ROOT / SKIN_FILE, skin_dst)
    from janitor.profile_ensure import mark_done

    mark_done(profile)  # born with Janitor's setup: the start-up pass never revisits it
    return config


def carry_skill_opt_out(profile: Path, source: Path) -> bool:
    """Copy ``source``'s ``.no-bundled-skills`` into its clone ``profile``; True when written.

    ``profile create --clone`` copies the skills a Janitor agent has but not
    the marker, so the next skill sync would add upstream's whole pack to the
    clone (directive #19). Nothing is written when the source has no marker or
    the clone already has one.
    """
    from janitor.seed import NO_BUNDLED_SKILLS_MARKER

    marker = source / NO_BUNDLED_SKILLS_MARKER
    target = profile / NO_BUNDLED_SKILLS_MARKER
    if not marker.is_file() or target.exists() or target.is_symlink():
        return False
    shutil.copyfile(marker, target)
    return True


def complete_created_profile(profile: Path, root: Path) -> None:
    """Give a profile ``janitor profile create`` just made the main agent's setup (F8-22).

    The same provisioning as a template, from the catalog's ``main`` template
    with the main persona, so it is the agent the seed makes for a new home.
    Only for the profile upstream has just published (the launcher calls it
    right after a successful create, which refuses an existing name): it
    replaces ``config.yaml`` and ``SOUL.md``. ``.env`` is never touched: the
    provider credentials stay where ``profile create`` left them.
    """
    from janitor.seed import MAIN_TEMPLATE

    provision_profile(profile, root, MAIN_TEMPLATE, (ASSETS_ROOT / "SOUL.md").read_text(encoding="utf-8"))


# --- CLI (registered by the Janitor plugin as `janitor plantillas`) ----------


def setup_parser(parser) -> None:
    sub = parser.add_subparsers(dest="plantillas_action")
    sub.add_parser("list", help="Lista las plantillas de agente especialista")
    crear = sub.add_parser("crear", help="Crea un agente especialista (perfil) desde una plantilla")
    crear.add_argument("plantilla", help="Nombre de la plantilla (ver `janitor plantillas list`)")
    crear.add_argument("--nombre", default=None, help="Nombre del perfil (por defecto, el de la plantilla)")


def handle(args, out=print) -> int:
    action = getattr(args, "plantillas_action", None) or "list"
    try:
        if action == "list":
            from janitor import catalog as cat

            catalog = cat.load_catalog()
            for t in list_templates():
                skills = cat.skills_for_template(t.name, catalog=catalog)
                out(f"{t.name:<20} {t.display_name:<22} {t.description}")
                out(f"{'':<20} skills: {', '.join(skills) or '-'}")
            return 0
        if action == "crear":
            created = create_from_template(args.plantilla, name=args.nombre)
            out(f"Agente '{created.name}' creado desde la plantilla '{created.template}': {created.path}")
            out(f"  skills: {', '.join(created.skills) or '-'}")
            if created.env_keys:
                out(f"  credenciales copiadas del agente principal: {', '.join(created.env_keys)}")
            else:
                out("  sin credenciales que copiar: configura el proveedor con "
                    f"`janitor -p {created.name} model`.")
            out(f"  memoria vacía. Úsalo con: janitor -p {created.name}")
            return 0
    except (TemplateError, KeyError) as exc:
        out(f"error: {exc}")
        return 1
    out(f"error: acción desconocida {action!r}")
    return 2
