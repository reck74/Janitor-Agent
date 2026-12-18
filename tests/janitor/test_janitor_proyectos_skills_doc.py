"""Las skills que orientan sobre Proyectos citan órdenes que existen (F8-15, F8-21).

``janitor-onboarding``, ``janitor-project-create`` y ``janitor-obreros`` le dicen al agente qué
orden dar o ejecutar. Contrato entre dos datos: cada orden ``janitor proyectos …``,
``janitor project …``, ``janitor plantillas …``, ``janitor obreros …`` o ``janitor model``
citada en sus ``SKILL.md``
(también con la raíz mal escrita: ``janitor proyecto …``) la acepta el parser real: el de
upstream (``build_top_level_parser`` + el árbol ``project`` de
``hermes_cli.projects_cmd.build_parser`` + ``model``) con ``janitor proyectos``,
``janitor plantillas`` y ``janitor obreros`` montados con el mismo ``setup_parser`` que les da
el plugin. Se comprueban raíz, suborden,
opciones y número de argumentos; y la plantilla que nombra ``janitor plantillas crear X``
existe. Una cita que el parser rechaza manda al usuario a un error.
"""

from __future__ import annotations

import difflib
import re
import shlex
from pathlib import Path

import pytest
import hermes_yaml as yaml

from hermes_cli import projects_cmd
from hermes_cli._parser import build_top_level_parser
from hermes_cli.subcommands.model import build_model_parser
from janitor import profile_templates
from janitor.obreros import orden as obreros_orden
from janitor.proyectos import orden

SKILLS = Path(__file__).resolve().parents[2] / "janitor" / "skills"
DOCS = (
    SKILLS / "core" / "janitor-onboarding" / "SKILL.md",
    SKILLS / "projects" / "janitor-project-create" / "SKILL.md",
    SKILLS / "projects" / "janitor-obreros" / "SKILL.md",
)
RAICES = ("proyectos", "project", "plantillas", "obreros", "model")
# Citas que nombran una suborden sin ser una orden para ejecutar («never run `…` yourself»,
# «created with `janitor plantillas crear` instead», «ejecutar tú `janitor obreros autorizar`»):
# solo se exige que la suborden exista.
MENCIONES = {
    "janitor-project-create": {"janitor proyectos adoptar"},
    "janitor-onboarding": {"janitor plantillas crear"},
    "janitor-obreros": {"janitor obreros autorizar"},
}
# Una cita entre comillas invertidas o una línea de bloque de código.
_CITA = re.compile(r"`(janitor [^`]*)`|^(janitor [^#\n]*)", re.MULTILINE)


def _parser():
    parser, sub, _chat = build_top_level_parser()
    projects_cmd.build_parser(sub)
    build_model_parser(sub, cmd_model=lambda _args: None)
    orden.setup_parser(sub.add_parser("proyectos"))
    profile_templates.setup_parser(sub.add_parser("plantillas"))
    obreros_orden.setup_parser(sub.add_parser("obreros"))
    return parser


def _palabras(cita: str) -> list[str]:
    """Las palabras tras ``janitor``, con los marcadores de la guía resueltos: ``[x]`` → ``x``,
    ``<x>`` → ``x``; y sin ``-p X``, que el lanzador quita antes de que el parser lo vea."""
    palabras = shlex.split(re.sub(r"[\[\]<>]", "", cita))[1:]
    while palabras[:1] and palabras[0] in ("-p", "--profile"):
        palabras = palabras[2:]
    return palabras


def _relevante(raiz: str) -> bool:
    return bool(difflib.get_close_matches(raiz, RAICES, n=1, cutoff=0.75))


def _citas(doc: Path) -> list[str]:
    citas = [(a or b).strip() for a, b in _CITA.findall(doc.read_text(encoding="utf-8"))]
    return [c for c in citas if _palabras(c) and _relevante(_palabras(c)[0])]


@pytest.mark.parametrize("doc", DOCS, ids=lambda d: d.parent.name)
def test_cada_orden_citada_la_acepta_el_parser(doc, capsys):
    parser = _parser()
    citas = _citas(doc)
    assert citas, f"{doc.parent.name} ya no cita ninguna orden de {', '.join(RAICES)}: revisa esta prueba"
    menciones = MENCIONES.get(doc.parent.name, set())
    for cita in citas:
        palabras = _palabras(cita)
        if cita in menciones:
            palabras = palabras[:2] + ["NOMBRE"]
        try:
            parser.parse_args(palabras)
        except SystemExit:
            pytest.fail(f"{doc.parent.name} cita una orden que el parser rechaza: {cita!r}\n"
                        f"{capsys.readouterr().err}")


@pytest.mark.parametrize("doc", DOCS, ids=lambda d: d.parent.name)
def test_cada_plantilla_citada_existe(doc):
    """``janitor plantillas crear X`` con un nombre concreto (no ``<plantilla>``) crea algo."""
    existentes = {t.name for t in profile_templates.list_templates()}
    menciones = MENCIONES.get(doc.parent.name, set())
    for cita in _citas(doc):
        crudas = shlex.split(re.sub(r"[\[\]]", "", cita))[1:]
        if cita in menciones or crudas[:2] != ["plantillas", "crear"] or len(crudas) < 3:
            continue
        if not crudas[2].startswith("<"):
            assert crudas[2] in existentes, f"{doc.parent.name} cita una plantilla que no existe: {cita!r}"


def test_la_descripcion_de_onboarding_cumple_las_normas():
    texto = DOCS[0].read_text(encoding="utf-8")
    fm = yaml.safe_load(texto.split("---", 2)[1])
    assert fm["name"] == "janitor-onboarding"
    assert len(fm["description"]) <= 60 and fm["description"].endswith(".")
