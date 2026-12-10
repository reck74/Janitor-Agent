"""Comando ``janitor proyectos``: la pestaña Proyectos, en el terminal.

``carpeta``, ``lista``, ``ver``, ``adoptar``, ``retirar`` y ``obreros`` (preferencias de
obreros del proyecto, F8-18); todas aceptan ``--json``.
Los datos salen de las mismas vistas que sirve la API del plugin de escritorio
(:mod:`janitor.desktop_plugin.proyectos`): con ``--json`` el terminal y la app ven la
misma forma, y el estado sale de la raíz de Janitor sea cual sea el agente activo.

Adoptar es aceptar texto ajeno: primero se enseñan la ficha y los archivos de
instrucciones que cargará el motor. En un terminal se pide «si»; sin terminal, o con
``--json``, hay que pasar ``--huella``, la que devuelve ``ver --json``. La huella cubre
**solo la ficha** (y la carpeta del proyecto): si la ficha cambió entre lo enseñado y la
confirmación, no se adopta. Los archivos de instrucciones (``AGENTS.md`` y similares) no
entran en la huella: se enseñan, pero uno que aparezca o cambie entre medias no impide la
adopción, y el motor los carga en cualquier chat abierto en la carpeta, adoptada o no
(riesgo 5.4 del plan). Retirar solo deshace la adopción: nada se borra del disco.

Un rechazo sale con código 1; un uso incorrecto, con 2. Todo texto que llega del disco
pasa por :func:`janitor.proyectos.texto.legible` antes de pintarse: un nombre de archivo
con secuencias de terminal no puede reescribir la pantalla.
"""

from __future__ import annotations

import json
import os
import shlex
import sys
import time

from janitor.proyectos import texto

_SITUACIONES = {
    "sin_adoptar": "sin adoptar",
    "adoptado": "adoptado",
    "por_revisar": "por revisar: la ficha cambió desde que la aceptaste",
}


class Rechazo(ValueError):
    """La orden no se puede cumplir tal como se pidió."""


def setup_parser(parser) -> None:
    sub = parser.add_subparsers(dest="proyectos_orden")

    def con_json(p):
        p.add_argument("--json", action="store_true", help="Salida en JSON")
        return p

    carpeta = con_json(sub.add_parser("carpeta", help="Muestra la carpeta de proyectos o elige otra"))
    carpeta.add_argument("ruta", nargs="?", help="Carpeta cuyas subcarpetas son los proyectos")
    con_json(sub.add_parser("lista", help="Lista los proyectos de la carpeta"))
    con_json(sub.add_parser("ver", help="Ficha, Git, equipo, instrucciones y sesiones de un proyecto")).add_argument(
        "nombre")
    adoptar = con_json(sub.add_parser("adoptar", help="Acepta la ficha de un proyecto tras revisarla"))
    adoptar.add_argument("nombre")
    adoptar.add_argument("--huella", help="La huella de la ficha revisada con «ver --json»; adopta esa ficha")
    con_json(sub.add_parser("retirar", help="Deshace la adopción de un proyecto; no borra nada")).add_argument(
        "nombre")
    obreros = con_json(sub.add_parser(
        "obreros", help="Preferencias de obreros de un proyecto adoptado: obrero, instrucciones y topes"))
    obreros.add_argument("nombre")
    obreros.add_argument("--obrero", choices=("claude", "codex", "ninguno"),
                         help="Programa que se usa si el encargo no nombra ninguno")
    instrucciones = obreros.add_mutually_exclusive_group()
    instrucciones.add_argument("--instrucciones", metavar="TEXTO",
                               help="Texto tuyo que se antepone a cada encargo del proyecto")
    instrucciones.add_argument("--sin-instrucciones", action="store_true", help="Quita las instrucciones")
    for opcion, ayuda in (
        ("--a-la-vez", "Trabajos a la vez en el proyecto, sumando los agentes de su equipo"),
        ("--minutos", "Minutos como mucho por trabajo"),
        ("--tope-tokens-dia", "Tokens en 24 horas en el proyecto, sumando los agentes de su equipo"),
    ):
        obreros.add_argument(opcion, metavar="N|ninguno", help=ayuda + "; «ninguno» lo quita")
    obreros.add_argument("--si", action="store_true", help="Confirma sin preguntar")


class _Contexto:
    def __init__(self, args, out, preguntar):
        self.args = args
        self.out = out
        self.preguntar = preguntar

    @property
    def json(self) -> bool:
        return bool(getattr(self.args, "json", False))

    def emitir(self, datos) -> None:
        self.out(json.dumps(datos, ensure_ascii=False, indent=2))


def _v():
    from janitor.desktop_plugin import proyectos

    return proyectos


def _l(valor) -> str:
    return texto.legible(str(valor))


def _arg(nombre) -> str:
    """El nombre tal como hay que escribirlo en el terminal para copiar y pegar la orden."""
    return shlex.quote(_l(nombre))


def _fecha(marca) -> str:
    if not isinstance(marca, (int, float)) or marca <= 0:
        return ""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(marca))


def _git(info) -> str:
    if info is None:
        return "sin Git"
    if info.get("rama"):
        return f"rama {_l(info['rama'])}"
    if info.get("commit"):
        return f"commit {_l(info['commit'])} (sin rama)"
    return "Git (rama ilegible)"


# ── carpeta / lista ───────────────────────────────────────────────────────


def _pintar_lista(ctx: _Contexto, datos: dict) -> None:
    if not datos.get("carpeta"):
        ctx.out("Todavía no has elegido la carpeta de proyectos. Elígela con «janitor proyectos carpeta RUTA».")
        return
    ctx.out(f"Carpeta de proyectos: {_l(datos['carpeta'])}")
    if datos.get("error"):
        ctx.out(f"  {_l(datos['error'])}")
        return
    for aviso in datos.get("avisos") or ():
        ctx.out(f"Aviso: {_l(aviso)}")
    proyectos = datos.get("proyectos") or []
    if not proyectos:
        ctx.out("  No hay proyectos: crea una subcarpeta dentro.")
    for p in proyectos:
        sesiones = p.get("sesiones") or 0
        linea = f"  {_l(p['nombre'])}  [{_SITUACIONES.get(p['situacion'], _l(p['situacion']))}]  {_git(p.get('git'))}"
        linea += f"  {sesiones} {'sesión' if sesiones == 1 else 'sesiones'}"
        if p.get("ultima_actividad"):
            linea += f" (última: {_fecha(p['ultima_actividad'])})"
        ctx.out(linea)
        cabecera = " — ".join(_l(x) for x in (p.get("titulo"), p.get("descripcion")) if x)
        if cabecera:
            ctx.out(f"      {cabecera.splitlines()[0]}")
    for o in datos.get("omitidos") or ():
        ctx.out(f"  Omitido «{_l(o['nombre'])}»: {_l(o['motivo'])}")
    if datos.get("huerfanas"):
        ctx.out("Adoptados que ya no están en esta carpeta (se conservan por si vuelves a ella):")
        for ruta in datos["huerfanas"]:
            ctx.out(f"  {_l(ruta)}")


def _carpeta(ctx: _Contexto) -> int:
    v = _v()
    ruta = ctx.args.ruta
    if ruta is None:
        datos = v.lista()
        if ctx.json:
            ctx.emitir({"carpeta": datos.get("carpeta"), "carpeta_elegida": datos.get("carpeta_elegida")})
        elif datos.get("carpeta"):
            ctx.out(f"Carpeta de proyectos: {_l(datos['carpeta'])}")
        else:
            ctx.out("Todavía no has elegido la carpeta de proyectos. Elígela con «janitor proyectos carpeta RUTA».")
        return 0
    # En el terminal una ruta relativa lo es a donde está el usuario; la app solo manda absolutas.
    datos = v.fijar_carpeta(os.path.abspath(os.path.expanduser(ruta)))
    if ctx.json:
        ctx.emitir(datos)
    else:
        _pintar_lista(ctx, datos)
    return 0


def _lista(ctx: _Contexto) -> int:
    datos = _v().lista()
    if ctx.json:
        ctx.emitir(datos)
    else:
        _pintar_lista(ctx, datos)
    return 0


# ── ver ───────────────────────────────────────────────────────────────────


def _pintar_ficha(ctx: _Contexto, d: dict) -> None:
    if d.get("error_ficha"):
        ctx.out(f"  Ficha: no se puede usar: {_l(d['error_ficha'])}")
        return
    f = d.get("ficha")
    if f is None:
        ctx.out("  Ficha: no tiene (.janitor/proyecto.yaml). Un proyecto sin ficha también se puede adoptar.")
        return
    ctx.out("  Ficha (texto del repositorio; solo sugiere, no decide nada):")
    for etiqueta, clave in (("Nombre", "nombre"), ("Descripción", "descripcion"), ("Obrero sugerido", "obrero")):
        if f.get(clave):
            ctx.out(f"    {etiqueta}: {_l(f[clave])}")
    for etiqueta, clave in (("Roles sugeridos", "roles"), ("Skills sugeridas", "skills")):
        if f.get(clave):
            ctx.out(f"    {etiqueta}: {', '.join(_l(x) for x in f[clave])}")
    if f.get("instrucciones"):
        ctx.out("    Instrucciones:")
        for linea in f["instrucciones"].splitlines():
            ctx.out(f"      {_l(linea)}")
    if not any(f.values()):
        ctx.out("    (vacía)")


def _pintar_instrucciones(ctx: _Contexto, lista: list) -> None:
    if not lista:
        ctx.out("  Archivos de instrucciones: ninguno; el motor no cargará ninguno al abrir un chat aquí.")
        return
    ctx.out("  Archivos de instrucciones que el motor cargará al abrir un chat aquí, adoptado o no:")
    for i in lista:
        notas = []
        if i.get("heredado"):
            notas.append("llega de la carpeta que lo contiene")
        if i.get("apunta_fuera"):
            notas.append("es un enlace a fuera del proyecto")
        if not i.get("legible"):
            notas.append("no se pudo comprobar su contenido")
        tamano = f"{i['tamano']} bytes" if i.get("tamano") else ""
        extra = "; ".join(x for x in (tamano, *notas) if x)
        ctx.out(f"    {_l(i['etiqueta'])}" + (f" ({extra})" if extra else ""))


def _pintar_detalle(ctx: _Contexto, d: dict) -> None:
    ctx.out(f"Proyecto «{_l(d['nombre'])}»: {_SITUACIONES.get(d['situacion'], _l(d['situacion']))}")
    ctx.out(f"  Carpeta: {_l(d['ruta'])}")
    ctx.out(f"  Git: {_git(d.get('git'))}")
    _pintar_ficha(ctx, d)
    if d.get("equipo"):
        ctx.out("  Equipo: " + ", ".join(f"{_l(m['agente'])} ({_l(m['rol'])})" for m in d["equipo"]))
    _pintar_instrucciones(ctx, d.get("instrucciones") or [])


def _pintar_sesiones(ctx: _Contexto, s: dict) -> None:
    sesiones = s.get("sesiones") or []
    if not sesiones:
        ctx.out("  Sesiones: ninguna en esta carpeta.")
    else:
        ctx.out(f"  Sesiones ({len(sesiones)}, de la más reciente):")
        for x in sesiones:
            titulo = x.get("titulo") or x.get("vista_previa") or x.get("id")
            ctx.out(f"    [{_l(x['agente'])}] {_l(titulo).splitlines()[0] if titulo else ''}  "
                    f"({_fecha(x.get('ultima_actividad'))}, {x.get('mensajes', 0)} mensajes, id {_l(x['id'])})")
    if s.get("sin_leer"):
        ctx.out("  No se pudieron leer las sesiones de: " + ", ".join(_l(a) for a in s["sin_leer"]))


def _siguiente_paso(ctx: _Contexto, d: dict) -> None:
    nombre = _arg(d["nombre"])
    if d.get("error_ficha"):
        ctx.out("No se puede adoptar hasta que la ficha se arregle.")
    elif d["situacion"] == "sin_adoptar":
        ctx.out(f"Para adoptarlo con esta ficha: janitor proyectos adoptar {nombre}")
    elif d["situacion"] == "por_revisar":
        ctx.out(f"La ficha no se aplica hasta que la aceptes de nuevo: janitor proyectos adoptar {nombre}")


def _ver(ctx: _Contexto) -> int:
    v = _v()
    d = v.detalle(ctx.args.nombre)
    s = v.sesiones_de(ctx.args.nombre)
    if ctx.json:
        ctx.emitir({**d, "sesiones": s["sesiones"], "sesiones_sin_leer": s["sin_leer"]})
        return 0
    _pintar_detalle(ctx, d)
    _pintar_sesiones(ctx, s)
    _siguiente_paso(ctx, d)
    return 0


# ── adoptar / retirar ─────────────────────────────────────────────────────


def _adoptado(ctx: _Contexto, d: dict) -> None:
    if ctx.json:
        ctx.emitir(d)
        return
    ctx.out(f"Proyecto «{_l(d['nombre'])}» adoptado. Los agentes de su equipo lo conocerán en las sesiones nuevas que se abran en él.")
    if d.get("equipo"):
        ctx.out("  Equipo: " + ", ".join(f"{_l(m['agente'])} ({_l(m['rol'])})" for m in d["equipo"]))


def _adoptar(ctx: _Contexto) -> int:
    v = _v()
    nombre, huella = ctx.args.nombre, ctx.args.huella
    if huella is not None:
        _adoptado(ctx, v.adoptar(nombre, huella))
        return 0
    if ctx.json:
        raise Rechazo(f"Con --json hay que pasar --huella: la que devuelve «janitor proyectos ver {_arg(nombre)} --json»")
    if ctx.preguntar is None:
        raise Rechazo(f"Sin terminal para confirmar: revisa el proyecto con «janitor proyectos ver {_arg(nombre)} --json» "
                      "y repite con --huella HUELLA")
    d = v.detalle(nombre)
    _pintar_detalle(ctx, d)
    if d.get("error_ficha"):
        raise Rechazo("No se puede adoptar hasta que la ficha se arregle")
    if d["situacion"] == "adoptado":
        ctx.out("Ya está adoptado con esta ficha; no hay nada que aceptar.")
        return 0
    ctx.out("")
    ctx.out("Al adoptarlo, el proyecto y su ficha entran en las instrucciones de los agentes de su equipo en cada")
    ctx.out("sesión nueva abierta en él. Si la ficha cambia, incluso antes de que confirmes, no se adopta o deja")
    ctx.out("de aplicarse hasta que la revises. Los archivos de instrucciones no tienen esa protección: el motor")
    ctx.out("carga los que haya al abrir cada chat, aunque cambien después de esta revisión.")
    try:
        respuesta = ctx.preguntar(f"¿Adoptar «{_l(nombre)}» con esta ficha? Escribe «si» para confirmar: ")
    except EOFError:
        ctx.out("")  # la pregunta quedó sin salto de línea
        respuesta = ""
    if respuesta.strip().lower() not in ("si", "sí"):
        ctx.out("No se adoptó nada.")
        return 1
    # La ficha que se enseñó, no la que haya ahora: si cambió mientras se leía, se rechaza.
    _adoptado(ctx, v.adoptar(nombre, d["huella"]))
    return 0


def _retirar(ctx: _Contexto) -> int:
    retirado = _v().retirar(ctx.args.nombre)["retirado"]
    nombre = _l(ctx.args.nombre)
    if ctx.json:
        ctx.emitir({"retirado": retirado})
    elif retirado:
        ctx.out(f"Proyecto «{nombre}» retirado: su ficha ya no entra en las sesiones nuevas y se olvida su equipo. "
                "No se ha borrado nada del disco.")
    else:
        ctx.out(f"«{nombre}» no estaba adoptado; no hay nada que retirar.")
    return 0


# ── obreros ───────────────────────────────────────────────────────────────

_ETIQUETAS_PREF = (
    ("obrero", "Obrero preferido"),
    ("trabajos_a_la_vez", "Trabajos a la vez (todo el equipo)"),
    ("minutos_por_trabajo", "Minutos por trabajo"),
    ("tope_tokens_dia", "Tokens en 24 horas (todo el equipo)"),
)


def _numero(valor: str | None, campo: str, decimal: bool = False):
    """``N`` → número; ``ninguno`` → quitar (None); sin opción → no se cambia (``...``)."""
    if valor is None:
        return ...
    if valor.strip().lower() == "ninguno":
        return None
    try:
        numero = float(valor) if decimal else int(valor)
    except ValueError:
        raise Rechazo(f"{campo}: un número mayor que 0, o «ninguno» para quitarlo") from None
    if numero <= 0 or numero != numero or numero == float("inf"):
        raise Rechazo(f"{campo}: un número mayor que 0, o «ninguno» para quitarlo")
    return numero


def _cambios_pedidos(a) -> dict:
    cambios = {}
    if a.obrero is not None:
        cambios["obrero"] = None if a.obrero == "ninguno" else a.obrero
    if a.sin_instrucciones:
        cambios["instrucciones"] = None
    elif a.instrucciones is not None:
        cambios["instrucciones"] = a.instrucciones
    for campo, valor, decimal in (
        ("trabajos_a_la_vez", a.a_la_vez, False),
        ("minutos_por_trabajo", a.minutos, True),
        ("tope_tokens_dia", a.tope_tokens_dia, False),
    ):
        numero = _numero(valor, campo, decimal)
        if numero is not ...:
            cambios[campo] = numero
    return cambios


def _uso(nombre: str) -> dict:
    """Gasto y trabajos en marcha del proyecto: tareas asignadas y obreros de su equipo. Solo lee."""
    from janitor.obreros import trabajos
    from janitor.proyectos import adopcion, equipo, estado, preferencias

    est = estado.leer()
    ruta = adopcion.examinar(nombre).ruta
    entrada = est.proyectos.get(ruta)
    id_proyecto = preferencias.id_de(entrada)
    raiz = estado.raiz_janitor()
    homes = [raiz if m.agente == "default" else raiz / "profiles" / m.agente for m in equipo.leer(entrada)]
    if id_proyecto is None:
        return {"en_marcha": 0, "tokens_ultimas_24h": 0, "sin_leer": [], "tareas_sin_leer": []}
    uso = trabajos.uso_del_proyecto(id_proyecto, homes, raiz=raiz)
    return {"en_marcha": uso.en_marcha, "tokens_ultimas_24h": uso.tokens_ultimas_24h, "sin_leer": list(uso.sin_leer),
            "tareas_sin_leer": list(uso.tareas_sin_leer)}


def _pintar_preferencias(ctx: _Contexto, nombre: str, pref: dict, uso: dict | None = None) -> None:
    ctx.out(f"Obreros del proyecto «{_l(nombre)}» (estado local de Janitor; la ficha no los cambia):")
    for clave, etiqueta in _ETIQUETAS_PREF:
        valor = pref.get(clave)
        if isinstance(valor, float):
            valor = f"{valor:g}"  # 600.0 → «600», como en «janitor obreros estado»
        ctx.out(f"  {etiqueta}: {_l(valor) if valor is not None else 'sin fijar'}")
    if pref.get("instrucciones"):
        ctx.out("  Instrucciones que se anteponen a cada encargo:")
        for linea in pref["instrucciones"].splitlines():
            ctx.out(f"    {_l(linea)}")
    else:
        ctx.out("  Instrucciones que se anteponen a cada encargo: ninguna")
    if uso is not None:
        ctx.out(f"  En marcha ahora: {uso['en_marcha']}; tokens en 24 h: {uso['tokens_ultimas_24h']} "
                "(incluye las tareas asignadas y los obreros de los agentes del equipo)")
        if uso["sin_leer"]:
            ctx.out("  No se pudo leer el registro de: " + ", ".join(_l(a) for a in uso["sin_leer"]))
        if uso.get("tareas_sin_leer"):
            from janitor.proyectos import ejecucion

            ctx.out("  " + _l(ejecucion.sin_leer_texto(uso["tareas_sin_leer"])))
    ctx.out("Cada agente aplica el menor entre estos topes y los suyos (janitor obreros estado).")
    ctx.out("Tope y uso son los del equipo: un agente que no está en él gasta aparte, con sus propios topes.")


def _obreros(ctx: _Contexto) -> int:
    from janitor.proyectos import preferencias

    a = ctx.args
    cambios = _cambios_pedidos(a)
    try:
        actuales = preferencias.de_proyecto(a.nombre)
        if not cambios:
            datos = {"proyecto": a.nombre, "preferencias": actuales.a_dict(), "uso": _uso(a.nombre)}
            if ctx.json:
                ctx.emitir(datos)
            else:
                _pintar_preferencias(ctx, a.nombre, datos["preferencias"], datos["uso"])
            return 0
        # Validados antes de enseñarlos y de preguntar: no se confirma algo que no se guardaría.
        preferencias.validar_cambios(cambios)
        nuevas = {**actuales.a_dict(), **{k: (v if v is not None else ("" if k == "instrucciones" else None))
                                          for k, v in cambios.items()}}
        if not a.si:
            if ctx.json or ctx.preguntar is None:
                raise Rechazo("Sin terminal para confirmar: repite con --si")
            ctx.out("Quedarán así:")
            _pintar_preferencias(ctx, a.nombre, nuevas)
            try:
                respuesta = ctx.preguntar("¿Guardar estas preferencias? Escribe «si» para confirmar: ")
            except EOFError:
                ctx.out("")
                respuesta = ""
            if respuesta.strip().lower() not in ("si", "sí"):
                ctx.out("No se cambió nada.")
                return 1
        guardadas = preferencias.fijar(a.nombre, cambios)
    except preferencias.PreferenciaInvalida as exc:
        raise Rechazo(str(exc)) from exc
    if ctx.json:
        ctx.emitir({"proyecto": a.nombre, "preferencias": guardadas.a_dict()})
    else:
        ctx.out("Preferencias guardadas.")
        _pintar_preferencias(ctx, a.nombre, guardadas.a_dict())
    return 0


_ORDENES = {
    "carpeta": _carpeta,
    "lista": _lista,
    "ver": _ver,
    "adoptar": _adoptar,
    "retirar": _retirar,
    "obreros": _obreros,
}


def _preguntar_por_defecto():
    return input if sys.stdin is not None and sys.stdin.isatty() else None


def handle(args, *, out=print, preguntar="terminal") -> int:
    orden = getattr(args, "proyectos_orden", None) or "lista"
    manejador = _ORDENES.get(orden)
    if manejador is None:
        out(f"error: orden desconocida «{_l(orden)}»")
        return 2
    ctx = _Contexto(args, out, _preguntar_por_defecto() if preguntar == "terminal" else preguntar)
    try:
        return manejador(ctx)
    except ValueError as exc:
        # Solo los rechazos al usuario que el motor declara (los mismos que la API traduce a
        # un error con mensaje); cualquier otro ``ValueError`` es un fallo y sale como tal.
        if not isinstance(exc, Rechazo) and _v().traducir(exc) is None:
            raise
        mensaje = str(exc)
        if ctx.json:
            ctx.emitir({"error": mensaje})
        else:
            out(f"error: {_l(mensaje)}")
        return 1


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="janitor proyectos")
    setup_parser(parser)
    return handle(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
