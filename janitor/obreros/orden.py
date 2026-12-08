"""Comando ``janitor obreros``: lo usan el usuario en el terminal, el agente y la app.

Cada orden reconcilia primero los trabajos que quedaron a medias. Las que devuelven
datos aceptan ``--json``. Un rechazo sale con código 1; un uso incorrecto, con 2.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from janitor.obreros import trabajos
from janitor.obreros.encargo import LIMITE_ENCARGO_BYTES, MODOS
from janitor.obreros.trabajos import Rechazo

PROGRAMAS = ("claude", "codex")

AVISO_ACTIVAR = """\
Antes de activar los obreros, lee esto:

- Janitor encargará trabajo a Claude Code y a Codex, los programas que ya tienes
  instalados y con tu sesión. El contenido de cada encargo y los archivos que el
  obrero lea salen de tu equipo hacia Anthropic o hacia OpenAI.
- Cada trabajo consume tu plan o tu saldo con ese proveedor.
- El uso automático e intenso de una suscripción puede chocar con las condiciones
  del proveedor. Si te preocupa, usa en esos programas una clave de API.
- Janitor nunca lee ni copia tus credenciales: solo ejecuta los programas.
"""


def setup_parser(parser) -> None:
    sub = parser.add_subparsers(dest="obreros_orden")

    def con_json(p):
        p.add_argument("--json", action="store_true", help="Salida en JSON")
        return p

    con_json(sub.add_parser("estado", help="Programas detectados, activación, topes y trabajos en curso"))

    activar = sub.add_parser("activar", help="Activa los obreros en este perfil (pide confirmación)")
    activar.add_argument("--si", action="store_true", help="Confirma sin preguntar")
    activar.add_argument("--tope-tokens-dia", type=int, metavar="N",
                         help="Tokens (entrada + salida) permitidos en 24 horas")
    sub.add_parser("desactivar", help="Desactiva los obreros en este perfil")

    con_json(sub.add_parser("carpetas", help="Carpetas autorizadas para el modo revisión"))
    autorizar = con_json(sub.add_parser("autorizar", help="Autoriza una carpeta de proyecto para el modo revisión"))
    autorizar.add_argument("carpeta", help="Ruta absoluta de la carpeta del proyecto")
    autorizar.add_argument("--si", action="store_true",
                           help="Confirma sin preguntar si la carpeta autoriza todos los proyectos a la vez")
    retirar = con_json(sub.add_parser("retirar", help="Retira la autorización de una carpeta"))
    retirar.add_argument("carpeta", help="Ruta absoluta de la carpeta autorizada")

    enviar = con_json(sub.add_parser("enviar", help="Encarga un trabajo a un obrero, en segundo plano"))
    enviar.add_argument("--programa", choices=PROGRAMAS,
                        help="Obligatorio salvo en un proyecto con obrero preferido (janitor proyectos obreros NOMBRE)")
    enviar.add_argument("--modo", required=True, choices=MODOS)
    enviar.add_argument("--carpeta", help="Carpeta del proyecto (solo en modo revisión), ruta absoluta")
    enviar.add_argument("--copia", metavar="ID",
                        help="Copia de trabajo: obligatoria en construcción; en revisión, revisa su cambio")
    enviar.add_argument("--encargo", required=True, metavar="ARCHIVO.json|-",
                        help="Encargo en JSON (objetivo, contexto, entregables, restricciones; y archivos y "
                             "aceptacion, obligatoria en un proyecto); «-» lo lee de la entrada")
    enviar.add_argument("--modelo")
    enviar.add_argument("--origen", help="Quién lo pidió (conversación o perfil), para el aviso de fin")
    enviar.add_argument("--esperar", action="store_true", help="Espera a que termine")

    lista = con_json(sub.add_parser("lista", help="Lista los trabajos"))
    lista.add_argument("--proyecto", metavar="NOMBRE", help="Solo los de ese proyecto de la carpeta de proyectos")
    con_json(sub.add_parser("ver", help="Muestra un trabajo y su resultado")).add_argument("id")
    seguir = con_json(sub.add_parser("seguir", help="Espera a que un trabajo termine"))
    seguir.add_argument("id")

    reanudar = con_json(sub.add_parser("reanudar", help="Otro turno de la conversación de un trabajo terminado"))
    reanudar.add_argument("id")
    reanudar.add_argument("--encargo", required=True, metavar="ARCHIVO.json|-")
    reanudar.add_argument("--modelo")
    reanudar.add_argument("--origen")
    reanudar.add_argument("--esperar", action="store_true")

    con_json(sub.add_parser("cancelar", help="Detiene un trabajo y todos sus procesos")).add_argument("id")

    copia = sub.add_parser("copia", help="Copias de trabajo donde construyen los obreros")
    sub_copia = copia.add_subparsers(dest="copia_orden")
    crear = con_json(sub_copia.add_parser("crear", help="Crea una copia de trabajo de un proyecto autorizado (pide confirmación)"))
    crear.add_argument("carpeta", help="Ruta absoluta de la raíz del repositorio del proyecto")
    crear.add_argument("--base", metavar="REV", help="Commit, rama o etiqueta de partida (por defecto, HEAD)")
    crear.add_argument("--si", action="store_true", help="Confirma sin preguntar")
    con_json(sub_copia.add_parser("lista", help="Lista las copias de trabajo"))
    con_json(sub_copia.add_parser("diff", help="El cambio de una copia, identificado por su huella")).add_argument("id")
    retirar_copia = con_json(sub_copia.add_parser("retirar", help="Guarda el cambio y manda la copia a la papelera (pide confirmación)"))
    retirar_copia.add_argument("id")
    retirar_copia.add_argument("--si", action="store_true", help="Confirma sin preguntar")


class _Contexto:
    def __init__(self, args, out, home, detectar, entrada, preguntar):
        self.args = args
        self.out = out
        self.home = home
        self.detectar = detectar
        self.entrada = entrada
        self.preguntar = preguntar

    @property
    def json(self) -> bool:
        return bool(getattr(self.args, "json", False))

    def emitir(self, datos) -> None:
        self.out(json.dumps(datos, ensure_ascii=False, indent=2))


def _leer_encargo(origen: str, entrada) -> dict:
    # Un carácter más que el límite basta para saber que sobra, sin leer un archivo sin fin.
    tope = LIMITE_ENCARGO_BYTES + 1
    try:
        if origen == "-":
            texto = entrada.read(tope)
        else:
            with open(origen, encoding="utf-8") as archivo:
                texto = archivo.read(tope)
    except (OSError, UnicodeDecodeError) as exc:
        raise Rechazo(f"No se pudo leer el encargo «{origen}»: {getattr(exc, 'strerror', None) or 'no es texto UTF-8'}") from exc
    if len(texto) >= tope:
        raise Rechazo("El encargo supera el límite de 64 KiB")
    try:
        return json.loads(texto)
    except (ValueError, RecursionError) as exc:
        raise Rechazo("El encargo no es JSON válido") from exc


def _linea(t: trabajos.Trabajo) -> str:
    d = t.a_dict()
    proyecto = f"  [{a_la_vista(d['proyecto'])}]" if d["proyecto"] else ""
    return f"{d['id']}  {d['programa']:<6} {d['modo']:<9} {d['estado']:<10} {d['origen'] or ''}{proyecto}"


def _mostrar(ctx: _Contexto, t: trabajos.Trabajo) -> None:
    if ctx.json:
        ctx.emitir(t.a_dict())
        return
    d = t.a_dict()
    ctx.out(f"Trabajo {d['id']}: {d['estado']}")
    for etiqueta, clave in (
        ("Programa", "programa"), ("Modo", "modo"), ("Proyecto", "proyecto"), ("Carpeta", "carpeta"), ("Copia", "copia"),
        ("Diff revisado", "diff"), ("Modelo", "modelo"),
        ("Origen", "origen"), ("Reanuda", "anterior"), ("Creado", "creado"), ("Fin", "fin"),
        ("Sesión", "sesion"), ("Tokens de entrada", "tokens_entrada"),
        ("Tokens de salida", "tokens_salida"), ("Coste estimado (USD)", "coste_usd"),
    ):
        if d[clave] is not None:
            ctx.out(f"  {etiqueta}: {d[clave]}")
    if d["detalle"]:
        ctx.out(f"  Detalle: {d['detalle']}")
    if d["respuesta"]:
        ctx.out("")
        ctx.out(a_la_vista(d["respuesta"]))
    if d["pregunta"]:
        ctx.out("")
        # La pregunta ya está al final de la respuesta: no se repite.
        ctx.out("El obrero se detuvo porque necesita una decisión tuya: es la pregunta del final de su respuesta.")
        ctx.out(f"Contesta con «janitor obreros reanudar {d['id']} --encargo ARCHIVO.json» "
                "(tu respuesta en el objetivo).")


def _codigo_fin(t: trabajos.Trabajo) -> int:
    return 0 if t.estado in ("terminado", "en_cola", "en_curso") else 1


def _estado(ctx: _Contexto) -> int:
    from janitor.obreros import ajustes, deteccion

    home = trabajos._home(ctx.home)
    detectar = ctx.detectar or deteccion.detectar
    programas = {n: detectar(n) for n in PROGRAMAS}
    conf = ajustes.leer(home)
    en_curso = trabajos.activos(home)
    datos = {
        "activo": conf.activo,
        "topes": {
            "trabajos_a_la_vez": conf.trabajos_a_la_vez,
            "minutos_por_trabajo": conf.minutos_por_trabajo,
            "tope_tokens_dia": conf.tope_tokens_dia,
            "tokens_ultimas_24h": trabajos.tokens_ultimas_24h(home),
        },
        "programas": {
            n: {"instalado": p.ruta is not None, "version": p.version, "sesion": p.sesion,
                "disponible": p.disponible, "detalle": p.detalle}
            for n, p in programas.items()
        },
        "carpetas_autorizadas": len(conf.carpetas),
        "en_curso": [t.a_dict() for t in en_curso],
    }
    if ctx.json:
        ctx.emitir(datos)
        return 0
    ctx.out("Obreros: " + ("activados" if conf.activo else "desactivados (janitor obreros activar)"))
    for nombre, p in programas.items():
        ctx.out(f"  {nombre:<6} {p.detalle}")
    topes = datos["topes"]
    ctx.out(
        f"Topes: {topes['trabajos_a_la_vez']} a la vez, {topes['minutos_por_trabajo']:g} minutos por trabajo, "
        f"{topes['tope_tokens_dia'] or 'sin fijar'} tokens al día ({topes['tokens_ultimas_24h']} usados en 24 h)"
    )
    ctx.out(f"Carpetas autorizadas para revisión: {len(conf.carpetas)} (janitor obreros carpetas)")
    ctx.out(f"En curso: {len(en_curso)}")
    for t in en_curso:
        ctx.out("  " + _linea(t))
    return 0


def _activar(ctx: _Contexto) -> int:
    from janitor.obreros import ajustes

    home = trabajos._home(ctx.home)
    ctx.out(AVISO_ACTIVAR)
    tope = ctx.args.tope_tokens_dia
    if not ctx.args.si:
        if ctx.preguntar is None:
            raise Rechazo("Sin terminal para confirmar: repite con --si y --tope-tokens-dia N")
        respuesta = ctx.preguntar("¿Activar los obreros? Escribe «si» para confirmar: ").strip().lower()
        if respuesta not in ("si", "sí"):
            ctx.out("No se activó nada.")
            return 1
        if tope is None and ajustes.leer(home).tope_tokens_dia is None:
            texto = ctx.preguntar("Tope de tokens (entrada + salida) en 24 horas: ").strip()
            if not (texto.isascii() and texto.isdigit()):
                raise Rechazo("El tope de tokens debe ser un número entero")
            tope = int(texto)
    conf = trabajos.activar(tope, home)
    ctx.out(f"Obreros activados. Tope: {conf.tope_tokens_dia} tokens al día.")
    return 0


def _desactivar(ctx: _Contexto) -> int:
    trabajos.desactivar(ctx.home)
    ctx.out("Obreros desactivados. Los trabajos en curso siguen hasta terminar o cancelarse.")
    return 0


def _mostrar_carpetas(ctx: _Contexto, lista) -> None:
    if ctx.json:
        ctx.emitir(list(lista))
    elif not lista:
        ctx.out("No hay carpetas autorizadas. Autoriza una con «janitor obreros autorizar CARPETA».")
    else:
        ctx.out("Carpetas autorizadas para el modo revisión:")
        for carpeta in lista:
            ctx.out(f"  {carpeta}")


def _carpetas(ctx: _Contexto) -> int:
    _mostrar_carpetas(ctx, trabajos.carpetas(ctx.home))
    return 0


AVISO_TODOS = """\
Atención: «{carpeta}» es tu carpeta de proyectos o la contiene ({proyectos}).
Autorizarla autoriza para revisión TODOS tus proyectos de una vez, también los que
añadas después, para este agente: cualquier obrero que envíe podrá leerlos y su
contenido saldrá hacia el proveedor del obrero. Lo normal es autorizar solo el
proyecto que hace falta: janitor obreros autorizar <carpeta del proyecto>"""


AVISO_ILEGIBLE = """\
Atención: no se puede leer tu estado de proyectos ({motivo}).
Así que no se sabe si «{carpeta}» es tu carpeta de proyectos o la contiene: si lo
es, autorizarla autoriza para revisión TODOS tus proyectos de una vez, también los
que añadas después, para este agente. Autorízala solo si sabes que no es así, o
arregla antes ese archivo."""


def _confirmar_autorizar(ctx: _Contexto, carpeta: str, riesgo) -> bool:
    """El aviso de autorizar (o quizá autorizar) todos los proyectos de una vez, y la
    confirmación explícita.

    Sin terminal o con ``--json`` no se pregunta (no se queda esperando ni ensucia el JSON):
    hay que repetir con ``--si``.
    """
    if ctx.args.si:
        return True
    if ctx.json or ctx.preguntar is None:
        if riesgo.ilegible is not None:
            raise Rechazo(
                f"No se puede leer tu estado de proyectos ({riesgo.ilegible}): no se sabe si «{carpeta}» "
                "autoriza todos tus proyectos de una vez. Sin terminal para confirmar: si de verdad es "
                "lo que quieres, repite con --si"
            )
        raise Rechazo(
            f"«{carpeta}» es tu carpeta de proyectos o la contiene: autorizarla autoriza todos tus "
            "proyectos de una vez. Sin terminal para confirmar: si de verdad es lo que quieres, repite con --si"
        )
    if riesgo.ilegible is not None:
        ctx.out(AVISO_ILEGIBLE.format(motivo=a_la_vista(riesgo.ilegible), carpeta=a_la_vista(carpeta)))
        pregunta = "¿Autorizarla igualmente? Escribe «si» para confirmar: "
    else:
        ctx.out(AVISO_TODOS.format(carpeta=a_la_vista(carpeta), proyectos=a_la_vista(riesgo.proyectos)))
        pregunta = "¿Autorizar TODOS tus proyectos? Escribe «si» para confirmar: "
    try:
        respuesta = ctx.preguntar(pregunta)
    except EOFError:
        respuesta = ""
    return respuesta.strip().lower() in ("si", "sí")


def _autorizar(ctx: _Contexto) -> int:
    riesgo = trabajos.riesgo_al_autorizar(ctx.args.carpeta, ctx.home)
    if riesgo is not None and not _confirmar_autorizar(ctx, ctx.args.carpeta, riesgo):
        ctx.out("No se autorizó nada.")
        return 1
    lista = trabajos.autorizar(ctx.args.carpeta, ctx.home)
    if not ctx.json:
        ctx.out("Carpeta autorizada. Los obreros podrán leerla (solo lectura) en el modo revisión, "
                "y su contenido saldrá hacia el proveedor del obrero.")
    _mostrar_carpetas(ctx, lista)
    return 0


def _retirar(ctx: _Contexto) -> int:
    lista = trabajos.retirar(ctx.args.carpeta, ctx.home)
    if not ctx.json:
        ctx.out("Autorización retirada. Los trabajos ya en marcha siguen hasta terminar o cancelarse.")
    _mostrar_carpetas(ctx, lista)
    return 0


def _tras_envio(ctx: _Contexto, t: trabajos.Trabajo) -> int:
    if ctx.args.esperar:
        t = trabajos.esperar(t.id, ctx.home)
        _mostrar(ctx, t)
        return _codigo_fin(t)
    if ctx.json:
        ctx.emitir(t.a_dict())
    else:
        ctx.out(f"Trabajo {t.id} enviado a {t.datos['programa']}. Síguelo con «janitor obreros seguir {t.id}».")
    return 0


def _enviar(ctx: _Contexto) -> int:
    a = ctx.args
    t = trabajos.enviar(
        programa=a.programa, modo=a.modo, encargo=_leer_encargo(a.encargo, ctx.entrada),
        carpeta=a.carpeta, modelo=a.modelo, origen=a.origen, home=ctx.home, detectar=ctx.detectar,
        copia=a.copia,
    )
    return _tras_envio(ctx, t)


def _reanudar(ctx: _Contexto) -> int:
    a = ctx.args
    t = trabajos.reanudar(
        a.id, encargo=_leer_encargo(a.encargo, ctx.entrada), modelo=a.modelo, origen=a.origen,
        home=ctx.home, detectar=ctx.detectar,
    )
    return _tras_envio(ctx, t)


def _lista(ctx: _Contexto) -> int:
    lista = trabajos.listar(ctx.home)
    proyecto = getattr(ctx.args, "proyecto", None)
    if proyecto is not None:
        lista = trabajos.filtrar_por_proyecto(lista, proyecto, ctx.home)
    if ctx.json:
        ctx.emitir([t.a_dict() for t in lista])
    elif not lista:
        ctx.out("No hay trabajos de ese proyecto." if proyecto is not None else "No hay trabajos.")
    else:
        for t in lista:
            ctx.out(_linea(t))
    return 0


def _ver(ctx: _Contexto) -> int:
    _mostrar(ctx, trabajos.leer(ctx.args.id, ctx.home))
    return 0


def _seguir(ctx: _Contexto) -> int:
    t = trabajos.esperar(ctx.args.id, ctx.home)
    _mostrar(ctx, t)
    return _codigo_fin(t)


def _cancelar(ctx: _Contexto) -> int:
    t = trabajos.cancelar(ctx.args.id, ctx.home)
    if ctx.json:
        ctx.emitir(t.a_dict())
    else:
        ctx.out(f"Trabajo {t.id}: {t.estado}.")
    return 0


# ── Copias de trabajo ──────────────────────────────────────────────────────


def _confirmar(ctx: _Contexto, pregunta: str) -> bool:
    if ctx.args.si:
        return True
    if ctx.preguntar is None:
        raise Rechazo("Sin terminal para confirmar: repite con --si")
    return ctx.preguntar(pregunta).strip().lower() in ("si", "sí")


def _copia_crear(ctx: _Contexto) -> int:
    from janitor.obreros import copias

    plan = copias.planear(ctx.args.carpeta, ctx.args.base, ctx.home)
    if not ctx.json:
        ctx.out("Plan de la copia de trabajo:")
        ctx.out(f"  Proyecto: {plan.origen}")
        ctx.out(f"  Commit base: {plan.base}")
        ctx.out(f"  Rama nueva en tu repositorio: {plan.rama}")
        ctx.out(f"  Copia en: {plan.arbol}")
        ctx.out("Lo que no está confirmado en Git en tu carpeta (cambios sin commit, archivos nuevos)")
        ctx.out("no entra en la copia. Janitor no toca tu carpeta: el obrero trabaja en la copia y")
        ctx.out("lo que entrega es un parche, que integras tú si quieres. Pero el obrero trabajará")
        ctx.out("como si lo usaras tú directamente: ejecutará órdenes en tu equipo con tu usuario")
        ctx.out("(pruebas, compilar, instalar dependencias, con acceso a la red) sin pedir permiso en")
        ctx.out("cada paso, y con esa terminal puede leer y alcanzar el resto de tu equipo, incluido")
        ctx.out("tu repositorio original (sus ramas y su .git). Se le pide escribir solo en la copia")
        ctx.out("y el aislamiento de cada programa lo frena donde está disponible, pero no es una")
        ctx.out("garantía. El contenido del proyecto saldrá hacia el proveedor del obrero. El Git de")
        ctx.out("Janitor se ejecuta sin hooks, filtros ni tu configuración global.")
    if not _confirmar(ctx, "¿Crear la copia? Escribe «si» para confirmar: "):
        ctx.out("No se creó nada.")
        return 1
    copia = copias.crear(plan, ctx.home)
    if ctx.json:
        ctx.emitir(copia.a_dict())
    else:
        ctx.out(f"Copia {copia.id} creada. Constrúyela con «janitor obreros enviar --modo construccion --copia {copia.id} …».")
    return 0


def _copia_lista(ctx: _Contexto) -> int:
    from janitor.obreros import copias

    lista = copias.listar(ctx.home)
    if ctx.json:
        ctx.emitir([c.a_dict() for c in lista])
    elif not lista:
        ctx.out("No hay copias de trabajo. Crea una con «janitor obreros copia crear CARPETA».")
    else:
        for c in lista:
            ctx.out(f"{c.id}  {c.programa or '-':<6} {c.base[:12]}  {c.origen}")
    return 0


def a_la_vista(texto: str) -> str:
    """Texto escrito por un obrero, sin secuencias de control que el terminal ejecutaría.

    Se conservan saltos de línea y tabuladores; cualquier otro carácter de control (C0,
    DEL, C1, como ESC o CSI) se muestra escapado.
    """
    return "".join(
        c if c in "\n\t" or not (ord(c) < 0x20 or 0x7F <= ord(c) <= 0x9F) else f"\\x{ord(c):02x}"
        for c in texto
    )


def _copia_diff(ctx: _Contexto) -> int:
    from janitor.obreros import copias

    entrega = copias.diff(ctx.args.id, ctx.home)
    if ctx.json:
        ctx.emitir(entrega.a_dict())
        return 0
    if entrega.vacia:
        ctx.out(f"La copia {entrega.copia} no tiene cambios respecto a {entrega.base}.")
        return 0
    ctx.out(f"Cambio de la copia {entrega.copia} sobre {entrega.base}")
    ctx.out(f"  Huella: {entrega.huella}")
    ctx.out(f"  Parche: {entrega.ruta}")
    for estado, ruta in entrega.archivos:
        ctx.out(a_la_vista(f"  {estado}  {ruta}"))
    ctx.out("")
    ctx.out(a_la_vista(entrega.parche.decode("utf-8", errors="replace")))
    return 0


def _copia_retirar(ctx: _Contexto) -> int:
    from janitor.obreros import copias

    copia = copias.leer(ctx.args.id, ctx.home)
    if not ctx.json:
        ctx.out(f"Retirar la copia {copia.id} ({copia.origen}):")
        ctx.out("  El cambio se guarda como parche y la copia va a la papelera de Janitor")
        ctx.out(f"  ({copias.raiz(ctx.home) / copias.PAPELERA}); no se borra nada.")
        ctx.out(f"  La rama {copia.rama} se borra solo si sigue en el commit base.")
    if not _confirmar(ctx, "¿Retirar la copia? Escribe «si» para confirmar: "):
        ctx.out("No se retiró nada.")
        return 1
    hecho = copias.retirar(copia.id, ctx.home)
    datos = {
        "copia": hecho.copia, "papelera": str(hecho.papelera),
        "parche": None if hecho.parche is None else str(hecho.parche),
        "rama_borrada": hecho.rama_borrada, "avisos": list(hecho.avisos),
    }
    if ctx.json:
        ctx.emitir(datos)
        return 0
    ctx.out(f"Copia {hecho.copia} en la papelera: {hecho.papelera}")
    ctx.out(f"  Parche: {hecho.parche}" if hecho.parche else "  Sin cambios que guardar.")
    for aviso in hecho.avisos:
        ctx.out(f"  Aviso: {aviso}")
    return 0


_COPIA = {
    "crear": _copia_crear,
    "lista": _copia_lista,
    "diff": _copia_diff,
    "retirar": _copia_retirar,
}


def _copia(ctx: _Contexto) -> int:
    orden = getattr(ctx.args, "copia_orden", None) or "lista"
    return _COPIA[orden](ctx)


_ORDENES = {
    "estado": _estado,
    "activar": _activar,
    "desactivar": _desactivar,
    "carpetas": _carpetas,
    "autorizar": _autorizar,
    "retirar": _retirar,
    "enviar": _enviar,
    "reanudar": _reanudar,
    "lista": _lista,
    "ver": _ver,
    "seguir": _seguir,
    "cancelar": _cancelar,
    "copia": _copia,
}


def _preguntar_por_defecto():
    return input if sys.stdin is not None and sys.stdin.isatty() else None


def handle(args, *, out=print, home=None, detectar=None, entrada=None, preguntar="terminal") -> int:
    orden = getattr(args, "obreros_orden", None) or "estado"
    manejador = _ORDENES.get(orden)
    if manejador is None:
        out(f"error: orden desconocida «{orden}»")
        return 2
    ctx = _Contexto(
        args, out, home, detectar,
        entrada if entrada is not None else sys.stdin,
        _preguntar_por_defecto() if preguntar == "terminal" else preguntar,
    )
    try:
        trabajos.reconciliar(home)
        return manejador(ctx)
    except (Rechazo, ValueError) as exc:
        if ctx.json:
            ctx.emitir({"error": str(exc)})
        else:
            out(f"error: {exc}")
        return 1


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="janitor obreros")
    setup_parser(parser)
    return handle(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
