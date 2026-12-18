"""Janitor Hermes plugin.

Registered through the ``hermes_agent.plugins`` entry point (pyproject) and
activated by ``plugins.enabled: [janitor]`` in ``~/.janitor/config.yaml``.
Everything Janitor adds at runtime goes through the public plugin surface
here instead of edits to core files.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def _export_message_catalogs() -> None:
    """Janitor's backend catalogs for a process the launcher did not start.

    The machine's single gateway is started by upstream (``python -m hermes_cli.main
    ... gateway run``, a service unit) and never runs the launcher's export, so ``t()``
    would read upstream's catalogs unless the process that started it carried the
    variable. Runs at plugin discovery, which a gateway reaches while loading its config
    (``gateway.config_loader._load_yaml_layer``), before any message.
    """
    try:
        from janitor.locales import ensure_exported

        ensure_exported()
    except Exception as exc:  # health: allow BLE001 -- upstream's catalogs are a working fallback
        logger.warning("Janitor message catalogs unavailable, using upstream's: %s", exc)


def _use_janitor_tips() -> None:
    """Janitor's Spanish tip corpus in every process the plugin runs in, not only the
    launcher's: the machine's gateway (started by upstream as ``python -m hermes_cli.main
    ... gateway run``, never through the launcher) shows one on ``/reset``
    (``gateway/slash_commands_session.py``). Same call as ``janitor.cli.main()``;
    signature guarded by ``tests/janitor/test_janitor_monkeypatch_signatures.py``."""
    from janitor.tips_es import apply_to_engine

    apply_to_engine()


def _route_gateway_update() -> None:
    """``/update`` from a messaging platform runs ``janitor update`` (directive #13)."""
    try:
        from janitor.plugin import gateway_update

        gateway_update.install()
    except Exception as exc:  # health: allow BLE001 -- the gateway must still start; /update then runs upstream's flow
        logger.warning("Janitor could not route /update through `janitor update`: %s", exc)


def _finish_new_profiles() -> None:
    """Every profile this process creates is a Janitor agent before anything is seeded into it
    (task F10-52): upstream's ``provision_profile`` runs the hook right after the core create,
    before its skill pack and default plugins. The app creates agents in the machine's single
    gateway, which never runs the launcher, so the hook goes in from here."""
    try:
        from hermes_cli.profile_provision import register_create_hook

        from janitor.profile_ensure import on_profile_created

        register_create_hook(on_profile_created)
    except Exception as exc:  # health: allow BLE001 -- the gateway must still start; the start-up pass covers it
        logger.warning("Janitor could not hook profile creation: %s", exc)


def register(ctx: Any) -> None:
    _export_message_catalogs()
    _use_janitor_tips()
    _route_gateway_update()
    _finish_new_profiles()

    from janitor import profile_templates, services
    from janitor.language import language_prompt_section
    from janitor.plugin import gateway_update, telegram

    ctx.register_hook("pre_gateway_dispatch", telegram.pre_gateway_dispatch)
    ctx.register_hook("pre_gateway_dispatch", gateway_update.pre_gateway_dispatch)
    ctx.register_system_prompt_section("janitor.language", language_prompt_section)
    from janitor.proyectos.contexto import PRESUPUESTO, seccion_de_proyecto

    ctx.register_system_prompt_section("janitor.proyecto", seccion_de_proyecto, max_chars=PRESUPUESTO)
    from janitor.plugin import proyectos_skills

    proyectos_skills.registrar(ctx)
    ctx.register_cli_command(
        "services",
        "Manage Janitor self-hosted services (honcho, firecrawl, n8n, ...)",
        services.setup_parser,
        handler_fn=services.handle,
        description="Deploy, inspect, stop and remove Janitor Docker services. "
        "Volumes are never deleted.",
    )
    ctx.register_cli_command(
        "plantillas",
        "Crea agentes especialistas (perfiles) desde plantillas Janitor",
        profile_templates.setup_parser,
        handler_fn=profile_templates.handle,
        description="Lista las plantillas de agente especialista y crea un perfil "
        "nuevo desde una de ellas, sin memoria compartida.",
    )
    from janitor.obreros import orden as obreros_orden

    ctx.register_cli_command(
        "obreros",
        "Encarga trabajo a los programas de código que ya tienes instalados",
        obreros_orden.setup_parser,
        handler_fn=obreros_orden.handle,
        description="Activa la función, envía encargos en segundo plano, síguelos, "
        "reanúdalos o cancélalos. Desactivada hasta que la actives.",
    )
    from janitor.proyectos import orden as proyectos_orden

    ctx.register_cli_command(
        "proyectos",
        "Tus proyectos: la carpeta, la lista, la ficha y la adopción",
        proyectos_orden.setup_parser,
        handler_fn=proyectos_orden.handle,
        description="Elige la carpeta de proyectos, lista sus proyectos, revisa uno y "
        "adóptalo o retíralo. Retirar no borra nada del disco.",
    )
    from janitor import limpiar_skills

    ctx.register_cli_command(
        "limpiar-skills",
        "Manda a la papelera las skills de upstream que un agente recibió sin pedirlas",
        limpiar_skills.setup_parser,
        handler_fn=limpiar_skills.handle,
        description="Enseña las skills del paquete de upstream que tiene un agente y manda a la "
        "papelera las que no editaste, solo si lo confirmas. No borra nada.",
    )
    from janitor.plugin import obreros as obreros_plugin

    obreros_plugin.registrar(ctx)
