"""Backend of the Janitor desktop plugin: the "Servicios" screen, plus the
"Skills" and "Agentes" routes of :mod:`janitor.desktop_plugin.perfiles`, the
"Proyectos" routes of :mod:`janitor.desktop_plugin.proyectos` and the "Obreros"
routes of :mod:`janitor.desktop_plugin.obreros` (also the read-only obreros block of
a project's view, ``/proyectos/{nombre}/obreros``).

Mounted by Hermes at ``/api/plugins/janitor/`` through the shim
``assets/plugins/janitor/dashboard/plugin_api.py`` (seeded into the home by
:mod:`janitor.desktop_plugin`), so it rides the dashboard plugin mount: the
session-token / OAuth middlewares and the ``plugins.enabled`` runtime gate
apply exactly as for any user plugin.

Read/act surface over :mod:`janitor.services`, safe by construction:

* a service is addressed only by a name that matches ``NAME_RE`` AND is one
  of the names discovered from ``service.yaml``; nothing else is accepted —
  no paths, commands, flags or container names;
* the only lifecycle verbs are ``start`` and ``stop`` (``janitor.services``
  runs ``docker inspect|start|stop`` on the declared ``janitor-*``
  containers). Deploy goes through the agent's guided skill; uninstall stays
  CLI-only;
* Docker missing / down / slow is a state in the payload, never a 500;
* every Docker call runs under a deadline; one action per service at a time;
* a ``running`` service also carries ``health`` (``janitor.services.HEALTH_*``):
  whether its loopback ``url`` answers, so a container that is up while the
  application inside is down or still booting does not read as ready. The
  probes of one listing run in parallel under ``HEALTH_BUDGET``.
"""

from __future__ import annotations

import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from janitor import services

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
APPS_PURPOSE = "aplicativos"

PROBE_TIMEOUT = 10.0    # docker version
LIST_TIMEOUT = 30.0     # every inspect of one listing
ACTION_TIMEOUT = 120.0  # inspect + start/stop of one service
HEALTH_BUDGET = 3.0     # every HTTP probe of one listing or action, in parallel

STATE_RUNNING = "running"
STATE_PARTIAL = "partial"
STATE_STOPPED = "stopped"
STATE_NOT_INSTALLED = "not_installed"
STATE_DOCKER_UNAVAILABLE = "docker_unavailable"

_SUMMARY_STATE = {
    "running": STATE_RUNNING,
    "degraded": STATE_PARTIAL,
    "stopped": STATE_STOPPED,
    "not deployed": STATE_NOT_INSTALLED,
}

Runner = Callable[..., subprocess.CompletedProcess]

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


class UnknownService(LookupError):
    """The name is not a discovered service (or not a valid name at all)."""


def _deadline_runner(runner: Runner, deadline: float) -> Runner:
    """``runner`` with every call's timeout capped by the time left until ``deadline``."""

    def run(argv, **kwargs):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(argv, 0)
        kwargs["timeout"] = min(kwargs.get("timeout") or remaining, remaining)
        return runner(argv, **kwargs)

    return run


def resolve_service(name: str, root: Path = services.SERVICES_ROOT) -> services.Service:
    """The discovered service called exactly ``name``; :class:`UnknownService` otherwise.

    Stricter than :func:`janitor.services.get_service`: no prefix stripping,
    no case folding — the screen only ever sends back names it received.
    """
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise UnknownService(name)
    for service in services.discover_services(root):
        if service.name == name:
            return service
    raise UnknownService(name)


def _service_view(service: services.Service, docker: str, states: Optional[dict],
                  health: Optional[str] = None) -> dict:
    if states is not None:
        state = _SUMMARY_STATE[services.summarize(states)]
    elif docker == services.DOCKER_MISSING:
        # No Docker CLI: nothing of this service can exist on the machine.
        state = STATE_NOT_INSTALLED
    else:
        state = STATE_DOCKER_UNAVAILABLE
    container_state = states or {}
    return {
        "name": service.name,
        "skill": service.skill_dir.name,
        "description": service.description,
        "url": service.url,
        "state": state,
        "health": health if state == STATE_RUNNING else None,
        "containers": [
            {"name": c, "state": container_state.get(c, "unknown")} for c in service.containers
        ],
    }


def _states(service: services.Service, runner: Runner) -> Optional[dict]:
    try:
        return services.container_states(service, runner)
    except (subprocess.TimeoutExpired, services.ServiceError):
        return None


def unmanaged_apps(managed_skills: set) -> list[dict]:
    """Catalog ``aplicativos`` this OS offers that have no ``service.yaml``.

    They are installed by their guided skill too, but this backend cannot see
    their state (Open Design runs from a source tree, not containers).
    """
    from janitor import catalog as cat

    try:
        catalog = cat.load_catalog()
        platform = cat.current_platform()
    except (cat.CatalogError, ImportError, OSError):
        return []
    apps = []
    for entry in catalog.entries:
        if entry.purpose != APPS_PURPOSE or entry.id in managed_skills:
            continue
        if not cat.matches_platform(entry, platform):
            continue
        path = cat.resolve(entry)
        if path is None or not (path / "SKILL.md").is_file():
            continue
        apps.append({"skill": entry.id})
    return apps


def list_view(runner: Runner = subprocess.run, root: Path = services.SERVICES_ROOT) -> dict:
    """Docker availability, every service with its state, and the stateless apps."""
    docker = services.docker_status(runner, PROBE_TIMEOUT)
    bounded = _deadline_runner(runner, time.monotonic() + LIST_TIMEOUT)
    rows = [
        (service, _states(service, bounded) if docker == services.DOCKER_OK else None)
        for service in services.discover_services(root)
    ]
    health = services.check_health(rows, HEALTH_BUDGET)
    items = [_service_view(service, docker, states, health[service.name]) for service, states in rows]
    return {
        "docker": {"available": docker == services.DOCKER_OK, "status": docker},
        "services": items,
        "unmanaged": unmanaged_apps({item["skill"] for item in items}),
    }


def _lock_for(name: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(name, threading.Lock())


def act(name: str, action: str, runner: Runner = subprocess.run,
        root: Path = services.SERVICES_ROOT) -> dict:
    """Start or stop one service. Expected failures come back as ``{"ok": False, "error": code}``.

    Codes: ``busy``, ``docker_unavailable``, ``not_installed``, ``timeout``,
    ``docker_failed``. Raises :class:`UnknownService` for an unknown name and
    ``ValueError`` for any other action.
    """
    if action not in ("start", "stop"):
        raise ValueError(action)
    service = resolve_service(name, root)
    lock = _lock_for(service.name)
    if not lock.acquire(blocking=False):
        return {"ok": False, "error": "busy"}
    try:
        docker = services.docker_status(runner, PROBE_TIMEOUT)
        if docker != services.DOCKER_OK:
            return {"ok": False, "error": "docker_unavailable",
                    "service": _service_view(service, docker, None)}
        bounded = _deadline_runner(runner, time.monotonic() + ACTION_TIMEOUT)
        try:
            before = services.container_states(service, bounded)
            if action == "start" and services.summarize(before) == "not deployed":
                return {"ok": False, "error": "not_installed",
                        "service": _service_view(service, docker, before)}
            verb = services.start if action == "start" else services.stop
            code = verb(service, bounded)
        except subprocess.TimeoutExpired:
            error = "timeout"
        except services.ServiceError:
            error = "docker_failed"
        else:
            error = None if code == 0 else "docker_failed"
        after = _states(service, _deadline_runner(runner, time.monotonic() + PROBE_TIMEOUT))
        health = services.check_health([(service, after)], HEALTH_BUDGET)[service.name]
        return {"ok": error is None, "error": error,
                "service": _service_view(service, docker, after, health)}
    finally:
        lock.release()


def build_router(runner: Runner = subprocess.run, root: Path = services.SERVICES_ROOT):
    from fastapi import APIRouter, Body, HTTPException

    from janitor.desktop_plugin import perfiles

    router = APIRouter()

    # Sync handlers: FastAPI runs them in its threadpool, so a slow Docker
    # never blocks the gateway's event loop.
    @router.get("/servicios")
    def get_services() -> dict:
        return list_view(runner, root)

    def _action(name: str, action: str) -> dict:
        try:
            return act(name, action, runner, root)
        except UnknownService:
            raise HTTPException(status_code=404, detail="unknown service") from None

    @router.post("/servicios/{name}/start")
    def start_service(name: str) -> dict:
        return _action(name, "start")

    @router.post("/servicios/{name}/stop")
    def stop_service(name: str) -> dict:
        return _action(name, "stop")

    # --- Skills of one agent (F4-04) and specialists (F4-05) ---------------

    def _profile_call(fn, *args) -> dict:
        try:
            return fn(*args)
        except perfiles.UnknownProfile:
            raise HTTPException(status_code=404, detail="unknown profile") from None
        except perfiles.InvalidSkills:
            raise HTTPException(status_code=400, detail="invalid skills") from None

    @router.get("/perfiles/{perfil}/skills")
    def get_skills(perfil: str) -> dict:
        return _profile_call(perfiles.skills_view, perfil)

    @router.put("/perfiles/{perfil}/skills")
    def put_skills(perfil: str, payload: dict = Body(...)) -> dict:
        return _profile_call(perfiles.set_skills, perfil, payload.get("skills"))

    @router.post("/perfiles/{perfil}/skills/{skill}")
    def activate_skill(perfil: str, skill: str) -> dict:
        return _profile_call(perfiles.activate_skill, perfil, skill)

    @router.get("/agentes")
    def get_agents() -> dict:
        return perfiles.templates_view()

    @router.post("/agentes")
    def create_agent(payload: dict = Body(...)) -> dict:
        return perfiles.create_agent(payload.get("plantilla"), payload.get("nombre"))

    # --- Proyectos (F8-05) --------------------------------------------------

    from janitor.desktop_plugin import proyectos

    def _proyectos(fn, *args) -> dict:
        try:
            return fn(*args)
        except Exception as exc:
            error = exc if isinstance(exc, proyectos.ErrorDeProyectos) else proyectos.traducir(exc)
            if error is None:
                raise
            raise HTTPException(status_code=error.codigo, detail=error.mensaje) from None

    def _objeto(payload) -> dict:
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="La petición debe llevar un objeto JSON")
        return payload

    @router.get("/proyectos")
    def get_projects() -> dict:
        return _proyectos(proyectos.lista)

    @router.put("/proyectos/carpeta")
    def put_projects_folder(payload=Body(None)) -> dict:
        return _proyectos(proyectos.fijar_carpeta, _objeto(payload).get("carpeta"))

    @router.post("/proyectos/olvidar")
    def forget_project(payload=Body(None)) -> dict:
        return _proyectos(proyectos.olvidar, _objeto(payload).get("ruta"))

    @router.get("/proyectos/{nombre}")
    def get_project(nombre: str) -> dict:
        return _proyectos(proyectos.detalle, nombre)

    @router.get("/proyectos/{nombre}/sesiones")
    def get_project_sessions(nombre: str) -> dict:
        return _proyectos(proyectos.sesiones_de, nombre)

    @router.post("/proyectos/{nombre}/adoptar")
    def adopt_project(nombre: str, payload=Body(None)) -> dict:
        return _proyectos(proyectos.adoptar, nombre, _objeto(payload).get("huella"))

    @router.put("/proyectos/{nombre}/equipo")
    def put_project_team(nombre: str, payload=Body(None)) -> dict:
        return _proyectos(proyectos.fijar_equipo, nombre, _objeto(payload).get("equipo"))

    @router.post("/proyectos/{nombre}/reflejo")
    def reflect_project(nombre: str, payload=Body(None)) -> dict:
        return _proyectos(proyectos.reflejar, nombre, _objeto(payload).get("agente"))

    @router.post("/proyectos/{nombre}/agente")
    def create_project_agent(nombre: str, payload=Body(None)) -> dict:
        return _proyectos(proyectos.agente_para_proyecto, nombre, _objeto(payload))

    @router.get("/proyectos/{nombre}/tareas")
    def get_project_tasks(nombre: str) -> dict:
        return _proyectos(proyectos.tareas_de, nombre)

    @router.post("/proyectos/{nombre}/tareas")
    def create_project_task(nombre: str, payload=Body(None)) -> dict:
        return _proyectos(proyectos.crear_tarea, nombre, _objeto(payload).get("titulo"))

    @router.put("/proyectos/{nombre}/tareas/{tarea}")
    def change_project_task(nombre: str, tarea: str, payload=Body(None)) -> dict:
        return _proyectos(proyectos.cambiar_tarea, nombre, tarea, _objeto(payload))

    # Asignar una tarea a un agente del equipo (F8-20): plan y confirmación con su vista,
    # y después ver, cancelar, ver el cambio (solo lectura) y retirar la copia.
    @router.post("/proyectos/{nombre}/tareas/{tarea}/asignar")
    def assign_project_task(nombre: str, tarea: str, payload=Body(None)) -> dict:
        return _proyectos(proyectos.asignar_tarea, nombre, tarea, _objeto(payload))

    @router.get("/proyectos/{nombre}/trabajos/{trabajo}")
    def get_project_job(nombre: str, trabajo: str) -> dict:
        return _proyectos(proyectos.trabajo_de, nombre, trabajo)

    @router.post("/proyectos/{nombre}/trabajos/{trabajo}/cancelar")
    def cancel_project_job(nombre: str, trabajo: str) -> dict:
        return _proyectos(proyectos.cancelar_trabajo, nombre, trabajo)

    @router.get("/proyectos/{nombre}/trabajos/{trabajo}/cambio")
    def get_project_job_change(nombre: str, trabajo: str) -> dict:
        return _proyectos(proyectos.cambio_de_trabajo, nombre, trabajo)

    @router.delete("/proyectos/{nombre}/trabajos/{trabajo}/copia")
    def retire_project_job_copy(nombre: str, trabajo: str) -> dict:
        return _proyectos(proyectos.retirar_copia_de_trabajo, nombre, trabajo)

    @router.get("/proyectos/{nombre}/skills")
    def get_project_skills(nombre: str) -> dict:
        return _proyectos(proyectos.skills_de, nombre)

    @router.post("/proyectos/{nombre}/skills/aprobar")
    def approve_project_skills(nombre: str, payload=Body(None)) -> dict:
        return _proyectos(proyectos.aprobar_skills, nombre, _objeto(payload))

    @router.delete("/proyectos/{nombre}/skills/aprobacion")
    def unapprove_project_skills(nombre: str) -> dict:
        return _proyectos(proyectos.retirar_skills, nombre)

    @router.delete("/proyectos/{nombre}/adopcion")
    def unadopt_project(nombre: str) -> dict:
        return _proyectos(proyectos.retirar, nombre)

    @router.put("/proyectos/{nombre}/ficha")
    def put_project_card(nombre: str, payload=Body(None)) -> dict:
        cuerpo = _objeto(payload)
        return _proyectos(proyectos.guardar_ficha, nombre, cuerpo.get("ficha"), cuerpo.get("huella_edicion"),
                          cuerpo.get("vista"), cuerpo.get("confirmar"))

    # --- Obreros (F7-09) ------------------------------------------------------

    from janitor.desktop_plugin import obreros

    def _obreros(fn, *args) -> dict:
        try:
            return fn(*args)
        except perfiles.UnknownProfile:
            raise HTTPException(status_code=404, detail="Ese agente ya no existe") from None
        except obreros.ErrorDeObreros as exc:
            raise HTTPException(status_code=exc.codigo, detail=exc.mensaje) from None

    def _home_de(perfil: str) -> Path:
        return perfiles.resolve_profile(perfil)[1]

    @router.get("/obreros/programas")
    def get_workers_programs() -> dict:
        return obreros.programas()

    @router.post("/obreros/programas")
    def check_workers_programs() -> dict:
        return obreros.programas(forzar=True)

    @router.get("/perfiles/{perfil}/obreros")
    def get_workers(perfil: str) -> dict:
        return _obreros(lambda: {"perfil": perfil, "perfiles": perfiles.profiles_view(),
                                 **obreros.estado(_home_de(perfil))})

    @router.get("/perfiles/{perfil}/obreros/trabajos/{trabajo}")
    def get_worker_job(perfil: str, trabajo: str) -> dict:
        return _obreros(lambda: obreros.ver(_home_de(perfil), trabajo))

    @router.post("/perfiles/{perfil}/obreros/activar")
    def activate_workers(perfil: str, payload=Body(None)) -> dict:
        return _obreros(lambda: obreros.activar(perfil, _home_de(perfil), _objeto(payload)))

    @router.post("/perfiles/{perfil}/obreros/desactivar")
    def deactivate_workers(perfil: str) -> dict:
        return _obreros(lambda: obreros.desactivar(_home_de(perfil)))

    # Obreros de cada agente del equipo, en la vista de un proyecto (F8-19). Solo lectura;
    # el resultado de un trabajo se pide con la ruta de arriba, como en la pantalla Obreros.
    @router.get("/proyectos/{nombre}/obreros")
    def get_project_workers(nombre: str) -> dict:
        return _proyectos(obreros.de_proyecto, nombre)

    return router
