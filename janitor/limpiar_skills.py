"""``janitor limpiar-skills``: the upstream skill pack out of an agent, to the trash.

A Janitor agent is born without Hermes' bundled skills (directive #19). One that got them
anyway (created by an upstream path before Janitor could stop it, or before the
``.no-bundled-skills`` marker existed) keeps them until the user decides: this command
is that decision.

Upstream records what its skill sync copied into a profile in
``<profile>/skills/.bundled_manifest`` (``name:origin_hash``, ``tools.skills_sync``). For
each listed skill still on disk (essentials aside) the command compares the copy with
that hash (``tools.skills_sync.dir_hash``, the check upstream uses to protect a user's
edits): an intact copy can go, an edited one stays. A skill the manifest does not list
was installed by the user and is never looked at. Nothing is deleted: the intact copies
move to ``<profile>/.papelera/skills-upstream-<fecha>/`` keeping their category folders,
and the manifest is left as it is, so upstream's sync reads them as removed by the user
and never puts them back. Without ``--yes`` (or a "sí" at the prompt) it only shows the
plan.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

PAPELERA = ".papelera"
MANIFEST = ".bundled_manifest"
ORDEN = "janitor limpiar-skills"


@dataclass
class SkillsDeUpstream:
    """The upstream skills of one agent, as they are on disk."""

    intactas: list[tuple[str, Path]] = field(default_factory=list)
    modificadas: list[tuple[str, Path]] = field(default_factory=list)

    @property
    def nombres(self) -> list[str]:
        return [n for n, _ in self.intactas + self.modificadas]


def _manifest(skills: Path) -> dict[str, str]:
    path = skills / MANIFEST
    if not path.is_file():
        return {}
    entries: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        name, _, origin = line.strip().partition(":")
        if name.strip():
            entries[name.strip()] = origin.strip()
    return entries


def _on_disk(skills: Path) -> dict[str, Path]:
    """``{skill name: its folder}`` of the skills in ``skills/`` (hidden folders, the curator's
    archive and support folders aside), as upstream's scanners see them."""
    from agent.skill_utils import is_excluded_skill_path
    from tools.skill_usage import read_skill_name

    found: dict[str, Path] = {}
    for md in sorted(skills.rglob("SKILL.md")):
        rel = md.relative_to(skills)
        if any(part.startswith(".") for part in rel.parts) or is_excluded_skill_path(rel, root=skills):
            continue
        found.setdefault(read_skill_name(md, md.parent.name), md.parent)
    return found


def skills_de_upstream(agente: Path) -> SkillsDeUpstream:
    """The skills upstream's sync copied into ``agente`` that are still there, intact or edited."""
    skills = Path(agente) / "skills"
    manifest = _manifest(skills)
    if not manifest:
        return SkillsDeUpstream()
    from agent.skill_utils import ESSENTIAL_SKILLS
    from tools.skills_sync import dir_hash

    result = SkillsDeUpstream()
    for name, folder in _on_disk(skills).items():
        if name not in manifest or name in ESSENTIAL_SKILLS:
            continue
        origin = manifest[name]
        intact = bool(origin) and origin in (dir_hash(folder), dir_hash(folder, include_runtime_cache=True))
        (result.intactas if intact else result.modificadas).append((name, folder))
    return result


def a_la_papelera(agente: Path, intactas: list[tuple[str, Path]]) -> Path:
    """Move ``intactas`` to ``<agente>/.papelera/skills-upstream-<fecha>/<category>/<skill>``."""
    skills = Path(agente) / "skills"
    base = Path(agente) / PAPELERA / f"skills-upstream-{time.strftime('%Y%m%d-%H%M%S')}"
    destino, n = base, 1
    while destino.exists():
        n += 1
        destino = base.with_name(f"{base.name}-{n}")
    for _name, folder in intactas:
        target = destino / folder.relative_to(skills)
        target.parent.mkdir(parents=True, exist_ok=True)
        folder.rename(target)
    return destino


# --- CLI (registered by the Janitor plugin as `janitor limpiar-skills`) -------


def setup_parser(parser) -> None:
    parser.add_argument("agente", help="Nombre del agente (perfil); «default» es el principal")
    parser.add_argument("--dry-run", action="store_true", help="Solo enseña el plan; no mueve nada")
    parser.add_argument("--yes", action="store_true", help="Las manda a la papelera sin preguntar")


def _resolver(nombre: str) -> Path:
    from hermes_constants import PROFILE_ID_RE, get_default_hermes_root, named_profile_is_live

    root = Path(get_default_hermes_root())
    if nombre in ("default", "principal"):
        return root
    agente = root / "profiles" / nombre
    if not PROFILE_ID_RE.match(nombre) or agente.is_symlink() or not named_profile_is_live(agente):
        raise ValueError(f"no hay ningún agente llamado «{nombre}». Mira la lista con `janitor profile list`.")
    return agente


def _preguntar_por_defecto() -> Optional[Callable[[str], str]]:
    return input if sys.stdin is not None and sys.stdin.isatty() else None


def _limpiar(args, out, preguntar) -> int:
    agente = _resolver(args.agente)
    encontradas = skills_de_upstream(agente)
    if not encontradas.nombres:
        out(f"El agente «{args.agente}» no tiene skills del paquete de upstream. Nada que barrer.")
        return 0
    out(f"Skills del paquete de upstream en «{args.agente}» ({agente / 'skills'}):")
    for name, folder in encontradas.intactas:
        out(f"  → papelera  {name}  ({folder.relative_to(agente)})")
    for name, folder in encontradas.modificadas:
        out(f"  = se queda  {name}  ({folder.relative_to(agente)}): la editaste, no la toco")
    out("Las que instalaste tú por tu cuenta ni las miro.")
    if not encontradas.intactas:
        out("Todas las que quedan las tocaste tú: no muevo nada.")
        return 0
    if args.dry_run:
        out(f"Simulación: no muevo nada. Para hacerlo de verdad: {ORDEN} {args.agente} --yes")
        return 0
    if not args.yes:
        if preguntar is None:
            out(f"No muevo nada sin tu confirmación. Repite con: {ORDEN} {args.agente} --yes")
            return 0
        respuesta = preguntar(f"¿Mando {len(encontradas.intactas)} skills a la papelera? [s/N] ")
        if respuesta.strip().lower() not in ("s", "si", "sí", "y", "yes"):
            out("Vale, se quedan. Tu desorden, tus reglas.")
            return 0
    destino = a_la_papelera(agente, encontradas.intactas)
    out(f"Hecho: {len(encontradas.intactas)} skills en la papelera ({destino}). No he borrado nada; "
        "si echas alguna de menos, devuélvela a su carpeta de skills.")
    out("Se aplica en la próxima conversación de ese agente.")
    return 0


def handle(args, out=print, preguntar="terminal") -> int:
    try:
        return _limpiar(args, out, _preguntar_por_defecto() if preguntar == "terminal" else preguntar)
    except ValueError as exc:
        out(f"error: {exc}")
        return 1
