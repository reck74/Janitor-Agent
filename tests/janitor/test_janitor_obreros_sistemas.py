"""Obreros en macOS y Windows (F7-12): cómo se encuentra el ejecutable y sus lanzadores, rutas
con espacios, paréntesis y acentos, y la cancelación del árbol de procesos.

El CI corre este archivo en Linux, macOS y Windows (`janitor-ci.yml :: os-compat`). Lo que no
depende del sistema va sin marcar y corre en los tres; lo que solo existe en uno lleva su
marcador. Los programas son dobles hechos en Python (en Windows, un ``.cmd`` que llama a
Python, como los lanzadores de npm): nunca se lanza ``claude`` ni ``codex`` de verdad.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from janitor.obreros import claude, codex, copias, procesos, registro, trabajos
from janitor.obreros.deteccion import buscar_programa, detectar, ejecutar_programa, lanzable
from tests.janitor.test_janitor_obreros_trabajos import (  # noqa: F401 (home es un fixture)
    ENCARGO,
    ESPERA,
    SALIDA_CLAUDE,
    SALIDA_CODEX,
    anota_y_responde,
    configurar,
    detector,
    esperar_archivo,
    home,
    muerto,
)

PATHEXT = ".COM;.EXE;.BAT;.CMD"

# Respuestas de los dobles a las órdenes de la detección.
_DETECCION = (
    "args = sys.argv[1:]\n"
    "if args == ['--version']:\n"
    "    print('2.1.332 (Claude Code)' if 'claude' in NOMBRE else 'codex-cli 0.172.0')\n"
    "elif args == ['auth', 'status']:\n"
    "    print(json.dumps({'loggedIn': True, 'authMethod': 'claude.ai'}))\n"
    "elif args == ['login', 'status']:\n"
    "    sys.stderr.write('Logged in using ChatGPT\\n')\n"
    "else:\n"
    "    sys.exit(2)\n"
)


def lanzador(carpeta: Path, nombre: str, cuerpo: str, *, por_lotes: bool = False) -> Path:
    """Un ejecutable que corre ``cuerpo`` con el stdin ya leído en ``entrada``.

    En Windows siempre es un ``.cmd`` (así llega npm). En POSIX es un guion con shebang; con
    ``por_lotes`` se llama igualmente ``<nombre>.cmd``, para ejercer la regla que se decide
    por el nombre del lanzador.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    marca = carpeta / f"{nombre}.ejecutado"
    codigo = (
        "import json, os, subprocess, sys, time\n"
        f"NOMBRE = {nombre!r}\n"
        f"open({str(marca)!r}, 'a', encoding='utf-8').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "entrada = sys.stdin.buffer.read().decode('utf-8')\n"
        + cuerpo
    )
    if sys.platform == "win32":
        script = carpeta / f"{nombre}.py"
        script.write_text(codigo, encoding="utf-8")
        ruta = carpeta / f"{nombre}.cmd"
        # Como los de npm: el guion se nombra desde la carpeta del propio .cmd (%~dp0). cmd.exe
        # lee el archivo en la página de códigos de la consola, no en UTF-8: una ruta con
        # acentos escrita dentro llegaría rota (F7-12, primer CI en Windows, plan §6.9).
        ruta.write_text(f'@"{sys.executable}" "%~dp0{script.name}" %*\r\n', encoding="ascii")
        return ruta
    ruta = carpeta / (f"{nombre}.cmd" if por_lotes else nombre)
    ruta.write_text(f"#!{sys.executable}\n{codigo}", encoding="utf-8")
    ruta.chmod(0o755)
    return ruta


def llamadas(ruta: Path) -> list[list[str]]:
    """Los argumentos de cada vez que corrió el doble (cada uno los anota junto a sí)."""
    return [json.loads(linea) for marca in sorted(ruta.parent.glob("*.ejecutado"))
            for linea in marca.read_text(encoding="utf-8").splitlines()]


def detectar_anotando(nombre: str) -> tuple:
    """``detectar`` con el ejecutor real, guardando lo que respondió cada orden: si falla, el
    mensaje dice qué ruta se lanzó y con qué código y salida, no solo el veredicto."""
    respuestas = []

    def ejecutar(argv, timeout):
        resultado = ejecutar_programa(argv, timeout)
        respuestas.append((argv, *resultado))
        return resultado

    return detectar(nombre, ejecutar=ejecutar), respuestas


def _existe_en(hay: set[str]):
    # Como el disco de Windows: sin distinguir mayúsculas.
    minusculas = {h.lower() for h in hay}
    return lambda ruta: ruta.lower() in minusculas


# ── Lanzadores por lotes (.cmd/.bat): lo que cmd.exe volvería a interpretar ─────


@pytest.mark.parametrize("caracter", ["&", "|", "<", ">", "^", "%", "!", "\n", "\r"])
@pytest.mark.parametrize("lanzador_ruta", [r"C:\Users\ana\AppData\Roaming\npm\codex.cmd", r"C:\npm\CODEX.BAT"])
def test_un_lanzador_por_lotes_no_recibe_lo_que_cmd_interpretaria(caracter, lanzador_ruta):
    argv = [lanzador_ruta, "-a", "never", "-C", rf"C:\Proyectos\R{caracter}D", "exec", "-"]
    with pytest.raises(ValueError, match="cmd.exe"):
        procesos.comprobar_lanzador(argv)
    # Un ejecutable de verdad recibe la ruta tal cual: Python la entrecomilla bien para él.
    procesos.comprobar_lanzador([r"C:\Users\ana\.local\bin\codex.exe", *argv[1:]])
    procesos.comprobar_lanzador(["/usr/local/bin/codex", *argv[1:]])


def test_el_propio_lanzador_en_una_ruta_que_cmd_partiria_tambien_se_rechaza():
    with pytest.raises(ValueError, match="cmd.exe"):
        procesos.comprobar_lanzador([r"C:\Users\R&D\AppData\Roaming\npm\claude.cmd", "--version"])


@pytest.mark.parametrize("final", [".", " ", ". .", "  ."])
def test_windows_ignora_puntos_y_espacios_finales_y_la_regla_tambien(final):
    with pytest.raises(ValueError, match="cmd.exe"):
        procesos.comprobar_lanzador([rf"C:\npm\codex.cmd{final}", "-C", r"C:\R&D"])


@pytest.mark.parametrize("adaptador", [claude, codex])
@pytest.mark.parametrize("modo", ["consulta", "revision", "construccion"])
def test_las_lineas_de_los_adaptadores_caben_por_un_lanzador_por_lotes(tmp_path, adaptador, modo):
    """Contrato entre los adaptadores y la regla: las opciones fijas (JSON de ajustes, `-c` de
    Codex) y una carpeta normal de Windows (espacios, paréntesis, acentos) pasan; si no, nadie
    con npm en Windows podría usar los obreros."""
    carpeta = tmp_path / "Proyectos de José (2026)" / "mi app"
    extra = {"legibles": (str(tmp_path / "Program Files (x86)" / "nodejs"),)} if adaptador is codex else {}
    for sesion in (None, "ses-1"):
        argv = adaptador.construir_argv(
            str(tmp_path / "Roaming" / "npm" / f"{adaptador.__name__.rsplit('.', 1)[-1]}.cmd"),
            modo=modo, carpeta=str(carpeta), modelo="modelo-x", sesion=sesion, **extra,
        )
        procesos.comprobar_lanzador(argv)


# ── Elegir el ejecutable que de verdad arranca ────────────────────────────────


def test_en_windows_se_lanza_el_hermano_con_extension_y_no_el_guion_de_npm():
    hay = {r"C:\npm\codex.cmd", r"C:\npm\codex.ps1", r"C:\npm\codex"}
    elegido = lanzable(r"C:\npm\codex", windows=True, pathext=PATHEXT, existe=_existe_en(hay))
    assert elegido is not None and elegido.lower() == r"c:\npm\codex.cmd"
    # El orden de PATHEXT manda: un .exe gana a un .cmd.
    hay.add(r"C:\npm\codex.exe")
    elegido = lanzable(r"C:\npm\codex", windows=True, pathext=PATHEXT, existe=_existe_en(hay))
    assert elegido is not None and elegido.lower() == r"c:\npm\codex.exe"
    # Con extensión válida se queda como está, en cualquier grafía.
    assert lanzable(r"C:\bin\Claude.Exe", windows=True, pathext=PATHEXT, existe=lambda _: False) == r"C:\bin\Claude.Exe"


def test_en_windows_sin_hermano_lanzable_no_hay_ejecutable():
    # Un .ps1 no está en PATHEXT: CreateProcess no lo arranca.
    hay = {r"C:\npm\codex", r"C:\npm\codex.ps1"}
    assert lanzable(r"C:\npm\codex", windows=True, pathext=PATHEXT, existe=_existe_en(hay)) is None
    assert lanzable(r"C:\npm\codex.ps1", windows=True, pathext=PATHEXT, existe=_existe_en(hay)) is None


def test_fuera_de_windows_la_ruta_no_se_toca():
    assert lanzable("/usr/local/bin/codex", windows=False, pathext=PATHEXT, existe=lambda _: False) == "/usr/local/bin/codex"


def test_se_encuentra_en_la_carpeta_local_del_usuario_aunque_no_este_en_el_path(tmp_path, monkeypatch):
    """El instalador nativo de Claude Code deja el programa en `~/.local/bin`, que a menudo
    no está en el PATH de la app. Con una carpeta personal con espacios y acentos."""
    personal = tmp_path / "Usuario José"
    vacia = tmp_path / "vacía"
    vacia.mkdir()
    esperado = lanzador(personal / ".local" / "bin", "claude", _DETECCION)
    monkeypatch.setenv("HOME", str(personal))
    monkeypatch.setenv("USERPROFILE", str(personal))
    monkeypatch.setenv("PATH", str(vacia))
    monkeypatch.chdir(vacia)  # en Windows, `which` mira antes la carpeta actual

    encontrado = buscar_programa("claude")
    programa, respuestas = detectar_anotando("claude")

    assert encontrado is not None and Path(encontrado) == esperado
    assert programa.disponible and programa.version == "2.1.332", (programa.detalle, respuestas)


def test_la_deteccion_no_pasa_por_cmd_una_ruta_que_lo_partiria(tmp_path):
    ruta = lanzador(tmp_path / "R&D" / "npm", "claude", _DETECCION, por_lotes=True)

    programa = detectar("claude", buscar=lambda _nombre: str(ruta))

    # Ni se ejecuta, y el usuario lee la causa y el remedio, no un «no se pudo ejecutar».
    assert not programa.disponible and programa.sesion is None
    assert "no se puede usar" in programa.detalle and "cmd.exe" in programa.detalle
    assert "R&D" in programa.detalle and ".exe" in programa.detalle
    assert llamadas(ruta) == []


# ── Rutas con espacios, paréntesis y acentos, por el ejecutor real ─────────────


@pytest.mark.parametrize("programa", ["claude", "codex"])
def test_rutas_con_espacios_parentesis_y_acentos_llegan_intactas(tmp_path, monkeypatch, programa):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "personal")
    home_janitor = tmp_path / "home de Janitor (pruebas)"
    home_janitor.mkdir()
    configurar(home_janitor)
    proyecto = tmp_path / "Proyectos de José" / "mi app (v2)"
    proyecto.mkdir(parents=True)
    anotacion = tmp_path / "anotación.json"
    salida = json.dumps(SALIDA_CLAUDE) if programa == "claude" else "".join(json.dumps(e) + "\n" for e in SALIDA_CODEX)
    ruta = lanzador(tmp_path / "mis programas (x86)", programa, anota_y_responde(anotacion, salida))
    trabajos.autorizar(str(proyecto), home_janitor)
    encargo = {**ENCARGO, "objetivo": "Revisa el código de José en «mi app»"}

    enviado = trabajos.enviar(programa=programa, modo="revision", encargo=encargo, carpeta=str(proyecto),
                              home=home_janitor, detectar=detector(str(ruta)))
    trabajo = trabajos.esperar(enviado.id, home_janitor, tope_segundos=ESPERA, intervalo=0.2)

    assert trabajo.estado == "terminado", (trabajo.estado_datos, trabajo.resultado)
    visto = json.loads(anotacion.read_text(encoding="utf-8"))
    assert Path(visto["cwd"]).resolve() == proyecto.resolve()
    assert encargo["objetivo"] in visto["entrada"]
    # Cada argumento llega igual que se guardó, también los JSON con comillas y los vacíos.
    assert visto["argv"] == trabajo.datos["argv"][1:]
    if programa == "codex":
        assert visto["argv"][visto["argv"].index("-C") + 1] == str(proyecto.resolve())


def _trabajos_creados(home: Path) -> list[str]:
    raiz = trabajos.raiz(home)
    return [p.name for p in raiz.iterdir() if registro.es_id(p.name)] if raiz.is_dir() else []


def test_un_lanzador_por_lotes_con_una_carpeta_que_cmd_partiria_se_rechaza_al_enviar(home, tmp_path):
    proyecto = tmp_path / "R&D"
    proyecto.mkdir()
    jsonl = "".join(json.dumps(e) + "\n" for e in SALIDA_CODEX)
    ruta = lanzador(tmp_path / "npm", "codex", anota_y_responde(tmp_path / "anotacion.json", jsonl), por_lotes=True)
    trabajos.autorizar(str(proyecto), home)

    with pytest.raises(trabajos.Rechazo, match="cmd.exe") as rechazo:
        trabajos.enviar(programa="codex", modo="revision", encargo=ENCARGO, carpeta=str(proyecto),
                        home=home, detectar=detector(str(ruta)))

    assert "R&D" in str(rechazo.value)
    assert _trabajos_creados(home) == []
    # En Linux, `codex.preparar` sondea el aislamiento con el lanzador (`codex sandbox …`,
    # sin la carpeta); el trabajo en sí (`exec`) no llegó a lanzarse.
    assert not [a for a in llamadas(ruta) if "exec" in a]


def test_el_rechazo_por_lotes_no_liga_la_copia_y_el_otro_programa_puede_construir(tmp_path, monkeypatch):
    """La copia vive en el home de Janitor: si su ruta lleva «&», Codex (que la recibe con
    `-C`) se rechaza antes de reservarla; Claude, que la recibe como directorio de trabajo,
    puede construir en ella."""
    from tests.janitor.test_janitor_obreros_copias import git, nueva_copia

    monkeypatch.setattr(Path, "home", lambda: tmp_path / "personal")
    home_janitor = tmp_path / "janitor&home"
    home_janitor.mkdir()
    configurar(home_janitor)
    repo = tmp_path / "proyectos" / "web"
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / "a.txt").write_text("hola\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    copia = nueva_copia(repo, home_janitor)
    jsonl = "".join(json.dumps(e) + "\n" for e in SALIDA_CODEX)
    ruta_codex = lanzador(tmp_path / "npm", "codex", anota_y_responde(tmp_path / "codex.json", jsonl), por_lotes=True)
    ruta_claude = lanzador(tmp_path / "bin", "claude",
                           anota_y_responde(tmp_path / "claude.json", json.dumps(SALIDA_CLAUDE)))

    with pytest.raises(trabajos.Rechazo, match="cmd.exe"):
        trabajos.enviar(programa="codex", modo="construccion", encargo=ENCARGO, copia=copia.id,
                        home=home_janitor, detectar=detector(str(ruta_codex)))

    assert copias.leer(copia.id, home_janitor).programa is None
    assert _trabajos_creados(home_janitor) == []
    enviado = trabajos.enviar(programa="claude", modo="construccion", encargo=ENCARGO, copia=copia.id,
                              home=home_janitor, detectar=detector(str(ruta_claude)))
    trabajo = trabajos.esperar(enviado.id, home_janitor, tope_segundos=ESPERA, intervalo=0.2)
    assert trabajo.estado == "terminado", (trabajo.estado_datos, trabajo.resultado)
    assert copias.leer(copia.id, home_janitor).programa == "claude"


def test_un_trabajo_caducado_no_se_reintenta(home, tmp_path):
    """El reintento es solo para un arranque que sale sin escribir nada; uno que se mató por
    el tope de tiempo tampoco escribió nada y no debe volver a lanzarse."""
    configurar(home, minutos_por_trabajo=0.05)  # 3 segundos
    ruta = lanzador(tmp_path / "bin", "claude", "time.sleep(120)\n")

    enviado = trabajos.enviar(programa="claude", modo="consulta", encargo=ENCARGO, home=home,
                              detectar=detector(str(ruta)))
    trabajo = trabajos.esperar(enviado.id, home, tope_segundos=ESPERA, intervalo=0.5)

    assert trabajo.estado == "caducado", trabajo.estado_datos
    assert len(llamadas(ruta)) == 1


# ── Cancelación del árbol de procesos ─────────────────────────────────────────

_DUERME = "import time; time.sleep(120)"


def _python(codigo: str, *args: str, **opciones) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-c", codigo, *args], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **opciones)


def _limpiar(*procesos_: psutil.Process | subprocess.Popen) -> None:
    """Mata lo que haya quedado. Con los objetos tomados mientras vivían: psutil no envía la
    señal si el PID ya es de otro proceso, y Popen no la envía tras recoger al hijo."""
    for proceso in procesos_:
        try:
            proceso.kill()
        except (psutil.Error, OSError):
            pass


def _esperar_pids(carpeta: Path, cuantos: int) -> list[int]:
    limite = time.monotonic() + ESPERA
    while True:
        pids = [int(p.name) for p in carpeta.iterdir()]
        if len(pids) >= cuantos:
            return pids
        assert time.monotonic() < limite, f"no aparecieron {cuantos} PID en {carpeta}"
        time.sleep(0.1)


# Raíz → hijo → nieto, todos vivos; cada uno deja un archivo con su PID por nombre (uno por
# proceso: en Windows, añadir a un mismo archivo desde varios procesos no es atómico).
_GENERACION = (
    "import os, subprocess, sys, time\n"
    "ruta, quedan, guion = sys.argv[1], int(sys.argv[2]), sys.argv[3]\n"
    "if quedan:\n"
    "    subprocess.Popen([sys.executable, guion, ruta, str(quedan - 1), guion],\n"
    "                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
    "open(os.path.join(ruta, str(os.getpid())), 'w').close()\n"
    "time.sleep(120)\n"
)


@pytest.mark.live_system_guard_bypass
def test_matar_arbol_mata_tres_generaciones_y_nada_mas(tmp_path):
    guion = tmp_path / "generacion.py"
    guion.write_text(_GENERACION, encoding="utf-8")
    pids = tmp_path / "pids"
    pids.mkdir()
    raiz = _python(_GENERACION, str(pids), "2", str(guion), **procesos.opciones_desligado())
    ajeno = _python(_DUERME)
    arbol: list[psutil.Process] = []
    try:
        arbol = [psutil.Process(pid) for pid in _esperar_pids(pids, 3)]
        ident = procesos.identidad(raiz.pid)

        assert procesos.matar_arbol(ident) is True
        raiz.wait(timeout=ESPERA)

        for proceso in arbol:
            assert muerto(proceso.pid), proceso.pid
        assert ajeno.poll() is None, "matar_arbol alcanzó a un proceso fuera del árbol"
        # Muerta la raíz, su identidad ya no apunta a nada que matar.
        assert procesos.matar_arbol(ident) is False
    finally:
        _limpiar(*arbol, raiz, ajeno)
        ajeno.wait(timeout=ESPERA)


_IGNORA_SIGTERM = (
    "import signal, sys, time\n"
    "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "open(sys.argv[1], 'w').write('listo')\n"
    "time.sleep(120)\n"
)


@pytest.mark.live_system_guard_bypass
def test_un_proceso_que_ignora_la_peticion_de_terminar_muere_igual(tmp_path):
    """Sin grupo propio (no lo encabeza), solo el `kill()` final lo alcanza."""
    listo = tmp_path / "listo"
    terco = _python(_IGNORA_SIGTERM, str(listo))
    try:
        esperar_archivo(listo)

        assert procesos.matar_arbol(procesos.identidad(terco.pid)) is True

        assert terco.wait(timeout=ESPERA) is not None
    finally:
        _limpiar(terco)


# Raíz viva cuyo hijo lanza un nieto y sale: el nieto queda huérfano, fuera de los
# descendientes de la raíz, pero en su grupo de procesos (POSIX).
_INTERMEDIO = (
    "import subprocess, sys\n"
    "nieto = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'],\n"
    "                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
    "open(sys.argv[1], 'w').write(str(nieto.pid))\n"
)
_HUERFANO = (
    "import subprocess, sys, time\n"
    "subprocess.run([sys.executable, '-c', open(sys.argv[3]).read(), sys.argv[1]])\n"
    "open(sys.argv[2], 'w').write('listo')\n"
    "time.sleep(120)\n"
)


def _el_grupo_alcanza_al_nieto_huerfano(tmp_path: Path) -> None:
    pid_nieto, listo, intermedio = tmp_path / "nieto.pid", tmp_path / "listo", tmp_path / "intermedio.py"
    intermedio.write_text(_INTERMEDIO, encoding="utf-8")
    raiz = _python(_HUERFANO, str(pid_nieto), str(listo), str(intermedio), **procesos.opciones_desligado())
    nieto = None
    try:
        esperar_archivo(listo)
        nieto = psutil.Process(int(pid_nieto.read_text()))
        assert nieto.pid not in {p.pid for p in psutil.Process(raiz.pid).children(recursive=True)}

        assert procesos.matar_arbol(procesos.identidad(raiz.pid)) is True
        raiz.wait(timeout=ESPERA)

        assert muerto(nieto.pid), "el nieto huérfano sobrevivió a la cancelación"
    finally:
        _limpiar(*([nieto] if nieto else []), raiz)


@pytest.mark.platforms("linux")
@pytest.mark.live_system_guard_bypass
def test_cancelar_alcanza_al_nieto_huerfano_por_su_grupo_linux(tmp_path):
    _el_grupo_alcanza_al_nieto_huerfano(tmp_path)


@pytest.mark.platforms("macos")
@pytest.mark.live_system_guard_bypass
def test_cancelar_alcanza_al_nieto_huerfano_por_su_grupo_macos(tmp_path):
    _el_grupo_alcanza_al_nieto_huerfano(tmp_path)


# ── Lo que el aislamiento de Codex debe poder leer de su propia instalación ──


def test_codex_de_npm_en_windows_puede_leer_su_carpeta_global(tmp_path):
    npm = tmp_path / "AppData" / "Roaming de José" / "npm"
    (npm / "node_modules" / "@openai" / "codex" / "bin").mkdir(parents=True)
    lanzador_cmd = npm / "codex.cmd"
    lanzador_cmd.write_text("@echo off\r\n", encoding="utf-8")

    legibles = codex._instalacion(str(lanzador_cmd))

    assert legibles is not None and Path(legibles) == npm
    assert (Path(legibles) / "node_modules" / "@openai" / "codex").is_dir()


def _homebrew_con_npm(tmp_path: Path) -> None:
    """Node de Homebrew: `bin/codex` es un enlace al `codex.js` del paquete, y el binario
    nativo que de verdad corre vive en `vendor/` dentro del mismo paquete."""
    prefijo = tmp_path / "opt" / "homebrew"
    paquete = prefijo / "lib" / "node_modules" / "@openai" / "codex"
    (paquete / "bin").mkdir(parents=True)
    (paquete / "bin" / "codex.js").write_text("// lanzador\n", encoding="utf-8")
    nativo = paquete / "vendor" / "aarch64-apple-darwin" / "codex" / "codex"
    nativo.parent.mkdir(parents=True)
    nativo.write_text("", encoding="utf-8")
    (prefijo / "bin").mkdir()
    os.symlink(paquete / "bin" / "codex.js", prefijo / "bin" / "codex")

    legibles = Path(codex._instalacion(str(prefijo / "bin" / "codex")))

    assert legibles == paquete.resolve()
    assert nativo.resolve().is_relative_to(legibles)


@pytest.mark.platforms("linux")
def test_codex_de_npm_con_homebrew_puede_leer_su_binario_nativo_linux(tmp_path):
    _homebrew_con_npm(tmp_path)


@pytest.mark.platforms("macos")
def test_codex_de_npm_con_homebrew_puede_leer_su_binario_nativo_macos(tmp_path):
    _homebrew_con_npm(tmp_path)


# ── Solo Windows: npm fuera del PATH ─────────────────────────────────────────


@pytest.mark.platforms("windows")
def test_npm_fuera_del_path_lanza_el_cmd_y_no_el_guion_sin_extension(tmp_path, monkeypatch):
    """npm deja tres archivos por programa en su carpeta global: `codex` (guion para shells
    POSIX), `codex.cmd` y `codex.ps1`. Si esa carpeta no está en el PATH de la app, el
    localizador la encuentra entre las conocidas y debe acabar en el `.cmd`."""
    personal, roaming, local, vacia = (tmp_path / n for n in ("perfil", "Roaming de José", "Local", "vacia"))
    for carpeta in (personal, local, vacia):
        carpeta.mkdir()
    npm = roaming / "npm"
    esperado = lanzador(npm, "codex", _DETECCION)
    (npm / "codex").write_text('#!/bin/sh\nexec node "$basedir/node_modules/@openai/codex/bin/codex.js" "$@"\n',
                               encoding="utf-8")
    (npm / "codex.ps1").write_text("# lanzador de PowerShell\n", encoding="utf-8")
    for variable, valor in (("USERPROFILE", personal), ("HOME", personal), ("APPDATA", roaming),
                            ("LOCALAPPDATA", local), ("PATH", vacia), ("PATHEXT", PATHEXT)):
        monkeypatch.setenv(variable, str(valor))
    monkeypatch.chdir(vacia)

    encontrado = buscar_programa("codex")
    programa, respuestas = detectar_anotando("codex")

    assert encontrado is not None and Path(encontrado) == esperado
    assert programa.disponible and programa.version == "0.172.0", (programa.detalle, respuestas)
