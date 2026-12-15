"""Vistas de la pestaña Proyectos para el backend del plugin de escritorio.

Las rutas viven en :mod:`janitor.desktop_plugin.api`; aquí está lo que devuelven. Todo
sale de :mod:`janitor.proyectos`, que lee el estado de la raíz de Janitor: la respuesta
es la misma sea cual sea el agente con el que llega la petición.

Los errores que el usuario puede provocar (nombre que no existe, carpeta que no sirve,
ficha que cambió) salen como ``ErrorDeProyectos`` con un mensaje en español y un código
HTTP; nunca como un 500.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import stat
from pathlib import Path

import hermes_yaml as yaml

from janitor.proyectos import (
    adopcion, carpeta, copias, ejecucion, equipo, estado, ficha, git, reflejo, sesiones, skills, tareas,
)

_CAMPOS_FICHA = tuple(f.name for f in dataclasses.fields(ficha.Ficha))


class ErrorDeProyectos(Exception):
    def __init__(self, codigo: int, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


# De la más concreta a la más general: varias heredan de ValueError.
_CODIGOS = (
    (carpeta.ProyectoDesconocido, 404),
    (adopcion.FichaCambiada, 409),
    (adopcion.SinCarpeta, 409),
    (estado.EstadoOcupado, 503),
    (estado.EstadoIlegible, 500),
    (carpeta.CarpetaNoDisponible, 409),
    (estado.CarpetaInvalida, 400),
    (adopcion.NoSePuedeAdoptar, 400),
    (equipo.ProyectoSinAdoptar, 409),
    (equipo.EquipoInvalido, 400),
    (ficha.FichaInvalida, 400),
    (reflejo.NoSeRefleja, 409),
    (reflejo.AlmacenNoDisponible, 503),
    (tareas.SinTareas, 409),
    (tareas.TareaDesconocida, 404),
    (tareas.TareaInvalida, 400),
    (skills.SkillsCambiadas, 409),
    (skills.SinAdoptar, 409),
    (skills.ViaNativaAbierta, 409),
    (skills.NoSePuedenAprobar, 400),
    (ejecucion.AsignacionInvalida, 400),
    (ejecucion.NoSePuedeAsignar, 409),
    (ejecucion.VistaCambiada, 409),
    (ejecucion.TrabajoDesconocido, 404),
    (ejecucion.TrabajoEnMarcha, 409),
    (copias.SinGit, 409),
    (copias.CopiaInvalida, 409),
)


def traducir(exc: Exception) -> ErrorDeProyectos | None:
    exc = ejecucion.errores_de_obreros(exc) or exc  # el cerrojo y el Git que se reutilizan de obreros
    for tipo, codigo in _CODIGOS:
        if isinstance(exc, tipo):
            return ErrorDeProyectos(codigo, str(exc))
    return None


def _otras_formas(est: estado.Estado, nombre: str | None = None) -> list[str]:
    """La carpeta tal como la eligió el usuario: el motor guarda así la de cada sesión."""
    if not est.carpeta_elegida:
        return []
    return [str(Path(est.carpeta_elegida) / nombre) if nombre else est.carpeta_elegida]


def _git(info: git.InfoGit | None) -> dict | None:
    return None if info is None else {"rama": info.rama, "commit": info.commit}


def lista() -> dict:
    """La carpeta de proyectos y sus proyectos, con situación y resumen de sesiones."""
    est = estado.leer()
    if not est.carpeta:
        return {"carpeta": None, "proyectos": [], "omitidos": [], "avisos": []}
    base = {"carpeta": est.carpeta, "carpeta_elegida": est.carpeta_elegida}
    try:
        listado = carpeta.listar(est.carpeta)
    except carpeta.CarpetaNoDisponible as exc:
        # La carpeta se desmontó o se borró: es un estado de la pantalla, no un fallo.
        return {**base, "proyectos": [], "omitidos": [], "avisos": [], "error": str(exc)}
    situaciones = adopcion.situaciones(estado=est, listado=listado)
    resumenes = sesiones.resumir(est.carpeta, _otras_formas(est))
    avisos = []
    if listado.carpeta_es_repo:
        avisos.append("La carpeta de proyectos es ella misma un repositorio; quizá querías elegir la que lo contiene.")
    if resumenes.sin_leer:
        avisos.append("No se pudieron leer las sesiones de: " + ", ".join(resumenes.sin_leer) + ".")
    proyectos = []
    for p in listado.proyectos:
        resumen = resumenes.por_proyecto.get(p.nombre)
        de_ficha = _de_ficha(p) if p.tiene_ficha else None
        proyectos.append({
            "nombre": p.nombre,
            "titulo": de_ficha.nombre if de_ficha else "",
            "descripcion": de_ficha.descripcion if de_ficha else "",
            "ruta": p.ruta,
            "git": _git(p.git),
            "tiene_ficha": p.tiene_ficha,
            "situacion": situaciones.get(p.nombre, adopcion.SIN_ADOPTAR),
            "sesiones": resumen.sesiones if resumen else 0,
            "ultima_actividad": resumen.ultima_actividad if resumen else None,
        })
    return {
        **base,
        "proyectos": proyectos,
        "omitidos": [dataclasses.asdict(o) for o in listado.omitidos],
        "huerfanas": list(adopcion.huerfanas(estado=est)),
        "avisos": avisos,
    }


def _de_ficha(proyecto: carpeta.Proyecto) -> ficha.Ficha | None:
    try:
        return ficha.leer(Path(proyecto.ruta))
    except ficha.FichaInvalida:
        return None  # el detalle del proyecto dice por qué


def fijar_carpeta(ruta) -> dict:
    estado.fijar_carpeta(ruta)
    return lista()


def detalle(nombre: str) -> dict:
    """Lo que se enseña de un proyecto, adoptado o no: su ficha y lo que el motor puede cargar."""
    examen = adopcion.examinar(nombre)
    entrada = estado.leer().proyectos.get(examen.ruta)
    return {
        "nombre": examen.nombre,
        "ruta": examen.ruta,
        "situacion": examen.situacion,
        # Solo un proyecto adoptado tiene equipo; sin escribir, es el agente principal.
        "equipo": [dataclasses.asdict(m) for m in equipo.leer(entrada)] if entrada is not None else [],
        "git": _git(git.leer(Path(examen.ruta))),
        "ficha": None if examen.ficha is None else dataclasses.asdict(examen.ficha),
        "error_ficha": examen.error_ficha,
        "huella": examen.huella,
        "huella_edicion": _huella_edicion(Path(examen.ruta)),
        "instrucciones": [dataclasses.asdict(i) for i in examen.instrucciones],
    }


def sesiones_de(nombre: str) -> dict:
    est = estado.leer()
    if not est.carpeta:
        raise adopcion.SinCarpeta("Elige primero la carpeta de proyectos")
    ruta = carpeta.resolver(est.carpeta, nombre)
    encontradas = sesiones.listar(str(ruta), otras_formas=_otras_formas(est, nombre))
    return {
        "sesiones": [dataclasses.asdict(s) for s in encontradas.sesiones],
        "sin_leer": list(encontradas.sin_leer),
    }


def adoptar(nombre: str, huella) -> dict:
    if not isinstance(huella, str) or not huella:
        raise adopcion.FichaCambiada("Vuelve a mirar el proyecto antes de adoptarlo")
    adopcion.adoptar(nombre, huella)
    return detalle(nombre)


def fijar_equipo(nombre: str, pedido) -> dict:
    equipo.fijar(nombre, pedido)
    return detalle(nombre)


def reflejar(nombre: str, agente) -> dict:
    """Anota el proyecto en la lista de proyectos de upstream del agente que abre la sesión."""
    return dataclasses.asdict(reflejo.reflejar(nombre, agente))


def _tareas(lista: tareas.Lista) -> dict:
    return {
        "proyecto": lista.proyecto,
        "columnas": [{"id": c, "titulo": t} for c, t in tareas.COLUMNAS],
        "tarjetas": [dataclasses.asdict(t) for t in lista.tarjetas],
        # Los últimos trabajos de cada tarjeta asignada a un agente (F8-20), del más reciente.
        "trabajos": ejecucion.por_tarjeta(lista.proyecto),
    }


def tareas_de(nombre: str) -> dict:
    """La lista de tareas del proyecto y, en cada tarjeta, los trabajos de agente que tuvo.

    Una tarea solo se ejecuta si el usuario la asigna a un agente del equipo (F8-20)."""
    return _tareas(tareas.leer(nombre))


def asignar_tarea(nombre: str, tarea: str, cuerpo: dict) -> dict:
    """Plan (sin ``confirmar``) o asignación confirmada con la misma ``vista`` (F8-20)."""
    respuesta = ejecucion.asignar(nombre, tarea, cuerpo)
    if respuesta.get("asignada"):
        respuesta["tareas"] = tareas_de(nombre)
    return respuesta


def trabajo_de(nombre: str, trabajo: str) -> dict:
    return ejecucion.ver(nombre, trabajo)


def cancelar_trabajo(nombre: str, trabajo: str) -> dict:
    return {"trabajo": ejecucion.cancelar(nombre, trabajo), "tareas": tareas_de(nombre)}


def cambio_de_trabajo(nombre: str, trabajo: str) -> dict:
    return ejecucion.cambio(nombre, trabajo)


def retirar_copia_de_trabajo(nombre: str, trabajo: str) -> dict:
    return {**ejecucion.retirar_copia(nombre, trabajo), "tareas": tareas_de(nombre)}


def crear_tarea(nombre: str, titulo) -> dict:
    return _tareas(tareas.crear(nombre, titulo))


def cambiar_tarea(nombre: str, tarea: str, cambios) -> dict:
    return _tareas(tareas.cambiar(nombre, tarea, cambios))


def _skills(examen: skills.Examen) -> dict:
    """Lo que la app enseña de las skills del repositorio y de la copia aprobada. Sin huellas de archivo."""
    return {
        "proyecto": examen.proyecto,
        "estado": examen.situacion,
        "huella": examen.huella,
        "skills": [
            {
                "nombre": s.nombre,
                "origen": s.origen,
                "ruta": s.ruta,
                "descripcion": s.descripcion,
                "servido": f"{skills.ESPACIO}:{skills.servido(examen.id, s.nombre)}" if s.aprobable else "",
                "aprobable": s.aprobable,
                "oculta_por": s.oculta_por,
                "rechazos": list(s.rechazos),
                "archivos": [{"ruta": a.ruta, "tamano": a.tamano, "ejecutable": a.ejecutable} for a in s.archivos],
            }
            for s in examen.skills
        ],
        "rechazos": [dataclasses.asdict(r) for r in examen.rechazos],
        "bloqueo": examen.bloqueo,
        "via_nativa": list(examen.via_nativa),
        "aprobadas": [
            {"nombre": s.nombre, "servido": f"{skills.ESPACIO}:{s.servido}", "descripcion": s.descripcion}
            for s in examen.aprobadas
        ],
        "aprobadas_el": examen.aprobadas_el,
        "copia_perdida": examen.copia_perdida,
        "copia_alterada": examen.copia_alterada,
    }


_CLAVES_APROBAR = ("huella",)


def skills_de(nombre: str) -> dict:
    """Las skills del repositorio del proyecto y lo aprobado. Leer no copia ni registra nada."""
    return _skills(skills.examinar(nombre))


def aprobar_skills(nombre: str, cuerpo: dict) -> dict:
    """Solo la persona, desde la app: el agente no tiene orden ni herramienta para esto."""
    if set(cuerpo) - set(_CLAVES_APROBAR):
        raise ErrorDeProyectos(400, "Aprobar las skills solo admite: " + ", ".join(_CLAVES_APROBAR))
    return _skills(skills.aprobar(nombre, cuerpo.get("huella")))


def retirar_skills(nombre: str) -> dict:
    retiradas = skills.retirar_aprobacion(nombre)
    return {**_skills(skills.examinar(nombre)), "retiradas": retiradas}


def retirar(nombre: str) -> dict:
    return {"retirado": adopcion.retirar(nombre)}


def olvidar(ruta) -> dict:
    return {"olvidado": isinstance(ruta, str) and adopcion.olvidar(ruta)}


def _huella_edicion(ruta: Path) -> str:
    """De los bytes de la ficha que hay en el disco, sirvan o no: es lo que tiene delante quien
    la edita. Distinta de la huella de adopción, que no existe para una ficha inservible."""
    try:
        return adopcion.huella(str(ruta), ficha.contenido(ruta))
    except ficha.FichaInvalida:
        pass
    try:
        info = os.lstat(ficha.ruta_ficha(ruta))
    except OSError:
        return "ilegible"
    if not stat.S_ISREG(info.st_mode):
        return "ilegible"  # un enlace, un FIFO: ``escribir`` se niega a sustituirlo
    # Un archivo normal que no se deja leer (enorme, sin permiso): al menos que no haya cambiado.
    return f"sin-leer:{info.st_size}:{info.st_mtime_ns}:{info.st_ino}"


def _ficha_pedida(datos) -> ficha.Ficha:
    if not isinstance(datos, dict) or set(datos) - set(_CAMPOS_FICHA):
        raise ficha.FichaInvalida("La ficha solo admite: " + ", ".join(_CAMPOS_FICHA))
    # Por el mismo validador que una ficha leída del disco: tipos, limpieza y tope.
    return ficha.interpretar(yaml.safe_dump(datos, allow_unicode=True).encode("utf-8"))


def guardar_ficha(nombre: str, datos, huella_edicion, vista, confirmar) -> dict:
    """Vista previa de la ficha que se escribiría y, con ``confirmar``, la escritura.

    Janitor no escribe dentro de un proyecto sin enseñar antes qué va a crear
    (directiva #19). Sin ``confirmar`` solo devuelve el texto exacto, dónde iría y su
    ``vista`` (la huella de ese texto). Confirmar exige esa misma ``vista``: lo que se
    escribe es, byte a byte, lo que se enseñó. Si la ficha del disco ya no es la que el
    usuario estaba editando (``huella_edicion``), no se pisa.

    Editar no es adoptar: un proyecto adoptado sigue adoptado con la ficha nueva (quien la
    escribe la está viendo), pero uno «por revisar» sigue por revisar, porque lo pendiente
    de aceptar incluye lo que llegó de fuera, y uno sin adoptar sigue sin adoptar.
    """
    ruta_vista = Path(adopcion.examinar(nombre).ruta)  # antes que nada: que el proyecto exista
    nueva = _ficha_pedida(datos)
    crudo = ficha.serializar(nueva)
    huella_vista = hashlib.sha256(crudo).hexdigest()

    def previa(ruta: Path) -> dict:
        return {
            "ruta": str(ficha.ruta_ficha(ruta)),
            "texto": crudo.decode("utf-8"),
            "vista": huella_vista,
            "crea_carpeta": not (ruta / ficha.CARPETA).exists(),
            "sustituye": ficha.ruta_ficha(ruta).exists(),
            "guardada": False,
        }

    if confirmar is not True:
        return previa(ruta_vista)
    if vista != huella_vista:
        raise ErrorDeProyectos(409, "Lo que se iba a guardar no es lo que se enseñó; vuelve a revisar la ficha")
    # Bajo el bloqueo del estado: dos ventanas que guardan a la vez no pasan las dos la comprobación.
    with estado.modificar():
        examen = adopcion.examinar(nombre)
        ruta = Path(examen.ruta)
        if huella_edicion != _huella_edicion(ruta):
            raise adopcion.FichaCambiada("La ficha cambió en el disco mientras la editabas; revisa los cambios antes de guardar")
        resultado = previa(ruta)
        ficha.escribir(ruta, crudo)
        aviso = ""
        if examen.situacion == adopcion.ADOPTADO:
            try:
                adopcion.adoptar(nombre, adopcion.huella(str(ruta), crudo))
            except adopcion.FichaCambiada:
                aviso = "La ficha se guardó, pero algo la cambió justo después; revisa el proyecto y acéptalo de nuevo."
    return {**resultado, "guardada": True, "aviso": aviso, "proyecto": detalle(nombre)}


# ── «Crear agente para este proyecto» (F8-17) ────────────────────────────────

PLANTILLA_DE_PROYECTO = "constructor"
_CLAVES_AGENTE = ("nombre", "rol", "vista", "confirmar")
_NOMBRE_DE_AGENTE_INVALIDO = (
    "Nombre de agente no válido: minúsculas, números, «-» o «_», empezando por letra o número, hasta 64 "
    "caracteres. Algunos nombres de sistema, como «default», «root» o «test», están reservados."
)


def _equipo_con_el_nuevo(nombre: str, agente: str, rol) -> tuple[equipo.Miembro, ...]:
    """El equipo que quedaría; lanza si el proyecto no está adoptado y vigente o si no cabe."""
    examen = adopcion.examinar(nombre)
    if examen.situacion == adopcion.POR_REVISAR:
        raise ErrorDeProyectos(409, "La ficha de este proyecto cambió y está por revisar: acéptala de nuevo antes "
                                    "de crearle un agente")
    entrada = estado.leer().proyectos.get(examen.ruta)
    if examen.situacion != adopcion.ADOPTADO or not isinstance(entrada, dict):
        raise equipo.ProyectoSinAdoptar("Adopta el proyecto antes de crearle un agente")
    return equipo.con_uno_mas(entrada, agente, rol)


def _plan_de_agente(nombre: str, agente, rol) -> dict:
    """Lo que se va a hacer, tal como se enseña antes de hacerlo, con su ``vista``."""
    from janitor.desktop_plugin import perfiles

    problema = perfiles.validate_new_name(agente)
    if problema == perfiles.ERR_EXISTS:
        raise ErrorDeProyectos(409, f"Ya hay un agente llamado «{agente}» y no se toca. Si quieres que trabaje en "
                                    "este proyecto, añádelo al equipo en «Equipo».")
    if problema:
        raise ErrorDeProyectos(400, _NOMBRE_DE_AGENTE_INVALIDO)
    miembros = _equipo_con_el_nuevo(nombre, agente, rol)
    plan = {
        "proyecto": nombre,
        "agente": agente,
        "rol": miembros[-1].rol,
        **perfiles.new_agent_plan(PLANTILLA_DE_PROYECTO),
        "memoria": "vacia",
        "credenciales": False,
        "equipo": [dataclasses.asdict(m) for m in miembros],
    }
    plan["vista"] = hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return plan


_FALLOS_AL_CREAR = {
    "existe": (409, "Ya hay un agente con ese nombre y no se toca: elige otro o añade el existente en «Equipo»."),
    "nombre_invalido": (400, _NOMBRE_DE_AGENTE_INVALIDO),
    "tiempo_agotado": (504, "Crear el agente tardó demasiado. El equipo no se ha tocado; mira en la pantalla "
                            "Plantillas si llegó a crearse antes de reintentar."),
}
_FALLO_AL_CREAR = (500, "No se pudo crear el agente y el equipo no se ha tocado. Si quedó algo a medias, lo verás "
                        "en la pantalla Plantillas: Janitor no borra nada.")


def agente_para_proyecto(nombre: str, cuerpo: dict) -> dict:
    """Crea un especialista de la plantilla ``constructor`` y lo mete en el equipo del proyecto.

    Sin ``confirmar`` solo devuelve el plan (plantilla, skills, memoria vacía, rol, equipo
    resultante, modelo que copia del principal) y su ``vista``; confirmar exige esa misma
    ``vista``: se crea lo que se enseñó. Del principal solo se copian, por lista blanca, el
    nombre del modelo y el de un proveedor de los que trae el motor
    (:func:`janitor.profile_templates.model_for_new_agent`); ninguna clave, cabecera ni URL.

    Orden y fallos a medias: todo se comprueba antes de crear (proyecto adoptado y sin
    ficha por revisar, nombre libre, rol y equipo válidos). Si crear el perfil falla, el
    equipo no se toca. Si el perfil se creó pero no se puede añadir al equipo (el proyecto
    dejó de estar adoptado mientras tanto), el perfil se queda (directiva #19: nada se
    borra sin que el usuario lo decida) y el error lo dice: el agente está en Agentes y se
    puede añadir al equipo más tarde.
    """
    from janitor.desktop_plugin import perfiles

    if set(cuerpo) - set(_CLAVES_AGENTE):
        raise ErrorDeProyectos(400, "Crear un agente solo admite: " + ", ".join(_CLAVES_AGENTE))
    agente, rol = cuerpo.get("nombre"), cuerpo.get("rol")
    plan = _plan_de_agente(nombre, agente, rol)
    if cuerpo.get("confirmar") is not True:
        return {**plan, "creado": False}
    if cuerpo.get("vista") != plan["vista"]:
        raise ErrorDeProyectos(409, "Lo que se iba a crear ya no es lo que se enseñó; vuelve a revisarlo")

    creado = perfiles.create_agent(PLANTILLA_DE_PROYECTO, agente, copy_credentials=False)
    if not creado["ok"]:
        codigo, mensaje = _FALLOS_AL_CREAR.get(creado.get("error"), _FALLO_AL_CREAR)
        if creado.get("error") != perfiles.ERR_EXISTS and (perfiles.janitor_root() / "profiles" / agente).exists():
            # El hijo se cortó después de publicar la carpeta: no se borra (directiva #19).
            mensaje = (f"La creación se cortó y quedó a medias un agente «{agente}»: no entró en el equipo y puede no "
                       "estar configurado como agente Janitor. Janitor no lo borra: bórralo desde los perfiles de la "
                       "app (o con «janitor profile delete " + agente + "») y vuelve a intentarlo, o usa otro nombre.")
        raise ErrorDeProyectos(codigo, mensaje)

    try:
        # Bajo el bloqueo del estado: la adopción se comprueba y el equipo se escribe juntos.
        with estado.modificar():
            miembros = _equipo_con_el_nuevo(nombre, agente, plan["rol"])
            equipo.fijar(nombre, [dataclasses.asdict(m) for m in miembros])
    except Exception as exc:
        error = exc if isinstance(exc, ErrorDeProyectos) else traducir(exc)
        if error is None:
            raise
        raise ErrorDeProyectos(error.codigo, f"El agente «{agente}» se creó, pero no entró en el equipo: "
                                             f"{error.mensaje.rstrip('.')}. Sigue en la pantalla Plantillas (Janitor no "
                                             "borra nada); añádelo en «Equipo» cuando se pueda.") from None
    return {**plan, "creado": True, "agente_creado": creado["agente"], "detalle": detalle(nombre)}
