"""Ejecutor desligado de una tarea asignada: ``python -m janitor.proyectos.ejecutor <carpeta>``.

Vive aparte del backend de la app (que puede cerrarse o reiniciarse): lanza al agente con la
línea de órdenes guardada en ``trabajo.json``, deja su salida en archivos, respeta el tope de
tiempo y, con el agente ya parado (termine bien, por un tope, cancelado o con fallo), guarda lo
que haya en la copia en un commit de Janitor sobre su rama; después escribe ``resultado.json``
y, al final, el estado. Si se cae, nadie lo relanza:
la reconciliación cierra el trabajo (:func:`janitor.proyectos.ejecucion.reconciliar`).

Su entorno ya es el del agente (lo prepara quien lo lanza) y el agente lo hereda tal cual.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from janitor.obreros.procesos import identidad, identidad_propia, matar_arbol, opciones_desligado
from janitor.obreros.registro import actualizar_estado, ahora, es_id, escribir_json
from janitor.proyectos import registro_tareas as reg

# Margen sobre el presupuesto que el propio motor respeta (``--run-budget``): cerrar la
# sesión y escribir su resultado lleva un momento. Pasado, el ejecutor corta.
MARGEN_SEGUNDOS = 90.0


def _valido(carpeta: Path) -> dict | None:
    datos = reg.leer_json(carpeta / reg.TRABAJO)
    if (
        datos is None
        or not es_id(carpeta.name)
        or datos.get("id") != carpeta.name
        or not isinstance(datos.get("argv"), list)
        or not datos["argv"]
        or not all(isinstance(a, str) for a in datos["argv"])
        or not isinstance(datos.get("carpeta"), str)
        or type(datos.get("tope_segundos")) not in (int, float)
        or datos["tope_segundos"] <= 0
    ):
        return None
    return datos


def _lanzar(datos: dict, carpeta: Path) -> tuple[int | None, bool]:
    """Ejecuta al agente; devuelve su código (None si no arrancó) y si caducó."""
    with (
        open(os.devnull, "rb") as entrada,
        open(carpeta / reg.SALIDA, "wb") as salida,
        open(carpeta / reg.ERRORES, "wb") as errores,
    ):
        if (carpeta / reg.MARCA_CANCELAR).exists():
            return None, False
        try:
            proceso = subprocess.Popen(
                datos["argv"], cwd=datos["carpeta"], stdin=entrada, stdout=salida, stderr=errores,
                env=dict(os.environ),
                # Grupo propio: al caducar o cancelar se mata al agente y a sus hijos.
                **opciones_desligado(),
            )
        except OSError as exc:
            errores.write(f"No se pudo ejecutar el agente: {type(exc).__name__}\n".encode())
            return None, False
        agente = identidad(proceso.pid)
        try:
            actualizar_estado(carpeta, proceso_programa=agente)
        except BaseException:
            # Sin su identidad en el estado nadie podría pararlo: no se deja vivo (F8-24).
            matar_arbol(agente)
            proceso.wait()
            raise
        if (carpeta / reg.MARCA_CANCELAR).exists():
            matar_arbol(agente)
        try:
            return proceso.wait(timeout=datos["tope_segundos"] + MARGEN_SEGUNDOS), False
        except subprocess.TimeoutExpired:
            matar_arbol(agente)
            return proceso.wait(), True


def _rechazo_del_arranque(carpeta: Path, codigo: int) -> str | None:
    """El motivo por el que el arranque no lanzó al agente, solo si de verdad no lo lanzó.

    ``arranque.json`` lo puede escribir el agente desde su terminal: solo cuenta si el proceso
    salió con el código de rechazo y el agente no dejó ni salida ni sesión. En cualquier otro caso
    la tarjeta cuenta lo que pasó (gasto, rama, fallo del motor)."""
    from janitor.proyectos.arranque import CODIGO_RECHAZO

    if codigo != CODIGO_RECHAZO:
        return None
    try:  # la sesión del agente sale de esta salida: sin salida tampoco hay sesión
        if (carpeta / reg.SALIDA).stat().st_size:
            return None
    except OSError:
        return None
    rechazo = reg.leer_json(carpeta / reg.ARRANQUE)
    motivo = rechazo.get("motivo") if rechazo else None
    return motivo if isinstance(motivo, str) and motivo else "el arranque no lo dejó pasar (sin motivo legible)"


def ejecutar(carpeta: Path) -> int:
    datos = _valido(carpeta)
    if datos is None:
        print("Carpeta de trabajo no válida", file=sys.stderr)
        return 2
    if (carpeta / reg.MARCA_CANCELAR).exists():
        actualizar_estado(carpeta, estado="cancelado", fin=ahora(), detalle="Cancelada antes de empezar")
        return 0
    actualizar_estado(carpeta, estado="en_curso", inicio=ahora(), proceso_ejecutor=identidad_propia())
    codigo, caducado = _lanzar(datos, carpeta)
    salida = reg.leer_salida(carpeta)
    minutos = datos["tope_segundos"] / 60
    if (carpeta / reg.MARCA_CANCELAR).exists():
        final, detalle = "cancelado", "Cancelada por el usuario"
    elif caducado:
        final, detalle = "caducado", f"Superó el tope de {minutos:g} minutos y se detuvo"
    elif codigo is None:
        final, detalle = "fallido", "No se pudo arrancar al agente"
    elif (motivo := _rechazo_del_arranque(carpeta, codigo)) is not None:
        from janitor.obreros.encargo import una_linea

        final, detalle = "fallido", ("No se arrancó al agente: al cargarse, " + una_linea(motivo, 400)
                                     + ". No se ejecutó nada; corrígelo y vuelve a asignar la tarea.")
    elif codigo == 0 and salida.terminada:
        final, detalle = "terminado", "Terminada"
    else:
        final, detalle = "fallido", reg.motivo_de_fallo(codigo, salida)
    from janitor.proyectos.ejecucion import guardar_cambio

    guardado = guardar_cambio(carpeta, datos)
    # Primero el resultado y después el estado: si el ejecutor muere entre los dos, la
    # reconciliación cierra el trabajo con este resultado en vez de darlo por perdido.
    escribir_json(carpeta / reg.RESULTADO, reg.resultado(datos, salida, codigo, final, detalle, guardado))
    actualizar_estado(carpeta, estado=final, fin=ahora(), detalle=detalle)
    return 0


def main(argv: list[str] | None = None) -> int:
    argumentos = sys.argv[1:] if argv is None else argv
    if len(argumentos) != 1:
        print("uso: python -m janitor.proyectos.ejecutor <carpeta_del_trabajo>", file=sys.stderr)
        return 2
    carpeta = Path(argumentos[0])
    try:
        return ejecutar(carpeta)
    except Exception as exc:
        if _valido(carpeta) is not None:
            actualizar_estado(carpeta, estado="fallido", fin=ahora(),
                              detalle=f"Error interno del ejecutor ({type(exc).__name__})")
        raise


if __name__ == "__main__":
    raise SystemExit(main())
