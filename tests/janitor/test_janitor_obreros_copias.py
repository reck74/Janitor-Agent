"""Copias de trabajo y modo construcción de los obreros (F7-04).

Repositorios Git temporales de verdad; los obreros son programas falsos (un script de
Python que hace de ``claude``/``codex``): nunca se lanza el programa real ni se toca la
red. Lo que se protege: la carpeta del usuario no se toca, el cambio se identifica por
su huella, retirar no borra nada, nunca dos trabajos en una copia, y Git no ejecuta nada
que nombre la configuración del repositorio.
"""

from __future__ import annotations

import errno
import hashlib
import io
import json
import os
import shutil
import subprocess
import time
from argparse import ArgumentParser
from pathlib import Path

import pytest

from janitor.obreros import copias, orden, registro, trabajos
from janitor.obreros.encargo import VARIABLE_PROFUNDIDAD
from janitor.obreros.trabajos import Rechazo
from tests.janitor.test_janitor_obreros_trabajos import (
    ENCARGO,
    ESPERA,
    SALIDA_CLAUDE,
    SALIDA_CODEX,
    configurar,
    detector,
    programa_falso,
)

_ENTORNO_GIT = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(cwd: Path, *args: str, sin_hooks: bool = True, comprobar: bool = True) -> str:
    opciones = ["-c", "user.name=Prueba", "-c", "user.email=prueba@example.invalid",
                "-c", "commit.gpgsign=false"]
    if sin_hooks:
        opciones += ["-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false"]
    hecho = subprocess.run(
        ["git", *opciones, "-C", str(cwd), *args],
        capture_output=True, text=True, env=_ENTORNO_GIT, check=False,
    )
    assert hecho.returncode == 0 or not comprobar, hecho.stderr
    return hecho.stdout.strip()


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "personal")
    monkeypatch.delenv(VARIABLE_PROFUNDIDAD, raising=False)
    h = tmp_path / "janitor-home"
    h.mkdir()
    configurar(h)
    yield h
    # Ningún trabajo en segundo plano sobrevive a la prueba, ni siquiera si falla a medias.
    for trabajo in trabajos.activos(h):
        try:
            trabajos.cancelar(trabajo.id, h)
        except Rechazo:
            pass


@pytest.fixture
def repo(tmp_path) -> Path:
    r = tmp_path / "proyectos" / "web"
    (r / "src").mkdir(parents=True)
    git(r, "init", "-q")
    (r / "a.txt").write_text("hola\n", encoding="utf-8")
    (r / "c.txt").write_text("se va\n", encoding="utf-8")
    (r / "src" / "m.py").write_text("x = 1\n", encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "base")
    return r


def reescribir(archivo: Path, contenido: str) -> None:
    """Reescribe un archivo que ya existe, como lo haría un obrero.

    Git para Windows marca oculto el ``.git`` de una copia, y abrir en modo ``w``
    (CREATE_ALWAYS) un archivo oculto da «Permission denied»; abrirlo existente no.
    """
    with open(archivo, "r+", encoding="utf-8", newline="") as f:
        f.write(contenido)
        f.truncate()


def bloques_de_copias(repo: Path) -> dict[Path, str]:
    """Cada copia registrada en el repositorio, con su bloque de ``worktree list --porcelain``.

    Git escribe ``C:/…`` en Windows: se compara como ruta, no como texto.
    """
    bloques = git(repo, "worktree", "list", "--porcelain").split("\n\n")
    return {Path(b.split("\n", 1)[0][len("worktree "):]): b for b in bloques if b.startswith("worktree ")}


def nueva_copia(repo: Path, home: Path, base: str | None = None) -> copias.Copia:
    trabajos.autorizar(str(repo), home)
    return copias.crear(copias.planear(str(repo), base, home), home)


def estado_usuario(repo: Path) -> tuple[str, str, str]:
    return git(repo, "status", "--porcelain"), git(repo, "rev-parse", "HEAD"), git(repo, "branch", "--show-current")


# ── Crear ──────────────────────────────────────────────────────────────────


def test_crear_parte_del_commit_base_y_no_toca_la_carpeta_del_usuario(home, repo):
    base = git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_text("cambio sin commit\n", encoding="utf-8")
    (repo / "nuevo.txt").write_text("sin seguimiento\n", encoding="utf-8")
    antes = estado_usuario(repo)

    trabajos.autorizar(str(repo), home)
    plan = copias.planear(str(repo), None, home)
    assert plan.base == base and plan.rama == copias.PREFIJO_RAMA + plan.id
    assert copias.listar(home) == []  # planear no crea nada
    copia = copias.crear(plan, home)

    assert (copia.arbol / "a.txt").read_text(encoding="utf-8") == "hola\n"
    assert not (copia.arbol / "nuevo.txt").exists()
    assert git(repo, "rev-parse", f"refs/heads/{copia.rama}") == base
    assert estado_usuario(repo) == antes
    assert (repo / "a.txt").read_text(encoding="utf-8") == "cambio sin commit\n"
    assert [c.id for c in copias.listar(home)] == [copia.id]


def test_crear_exige_carpeta_autorizada_raiz_de_repo_y_base_valida(home, repo, tmp_path):
    with pytest.raises(Rechazo, match="no está autorizada"):
        copias.planear(str(repo), None, home)
    trabajos.autorizar(str(repo), home)
    with pytest.raises(Rechazo, match="raíz"):
        copias.planear(str(repo / "src"), None, home)
    for base in ("-x", "--output=/tmp/x", "../main", "no-existe", "a b"):
        with pytest.raises(Rechazo):
            copias.planear(str(repo), base, home)
    sin_git = tmp_path / "proyectos" / "sin-git"
    sin_git.mkdir()
    trabajos.autorizar(str(sin_git), home)
    with pytest.raises(Rechazo, match="no es un repositorio Git"):
        copias.planear(str(sin_git), None, home)

    plan = copias.planear(str(repo), None, home)
    otro = copias.Plan(plan.id, plan.origen, "0" * 40, plan.rama, plan.arbol)
    with pytest.raises(Rechazo, match="no es un commit"):
        copias.crear(otro, home)
    trabajos.retirar(str(repo), home)
    with pytest.raises(Rechazo, match="no está autorizada"):
        copias.crear(plan, home)
    assert copias.listar(home) == []
    assert "janitor-obrero" not in git(repo, "branch", "--list")


def test_crear_desde_una_base_anterior(home, repo):
    primera = git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_text("segunda\n", encoding="utf-8")
    git(repo, "commit", "-qam", "segunda")
    copia = nueva_copia(repo, home, base=primera[:12])
    assert copia.base == primera
    assert (copia.arbol / "a.txt").read_text(encoding="utf-8") == "hola\n"


# ── El cambio identificado ─────────────────────────────────────────────────


def test_diff_recoge_cambios_nuevos_y_borrados_con_una_huella_estable(home, repo):
    copia = nueva_copia(repo, home)
    vacio = copias.diff(copia.id, home)
    assert vacio.vacia and vacio.archivos == ()

    (copia.arbol / "a.txt").write_text("hola\nmundo\n", encoding="utf-8")
    (copia.arbol / "b.txt").write_text("nuevo\n", encoding="utf-8")
    (copia.arbol / "c.txt").unlink()
    antes = estado_usuario(repo)

    entrega = copias.diff(copia.id, home)
    assert set(entrega.archivos) == {("M", "a.txt"), ("A", "b.txt"), ("D", "c.txt")}
    assert entrega.huella == hashlib.sha256(entrega.ruta.read_bytes()).hexdigest()
    assert entrega.ruta.read_bytes() == entrega.parche
    assert copias.diff(copia.id, home).huella == entrega.huella
    assert estado_usuario(repo) == antes
    # El parche es lo que se entrega: se aplica sobre la base sin más.
    git(repo, "apply", "--check", str(entrega.ruta))


def test_la_copia_no_se_fia_de_su_propio_archivo_git(home, repo, tmp_path):
    copia = nueva_copia(repo, home)
    (copia.arbol / "b.txt").write_text("nuevo\n", encoding="utf-8")
    señuelo = tmp_path / "señuelo"
    git(tmp_path, "init", "-q", str(señuelo))
    # El obrero escribe en la copia: puede reescribir su .git y apuntarlo a otro repositorio.
    reescribir(copia.arbol / ".git", f"gitdir: {señuelo / '.git'}\n")
    assert copias.diff(copia.id, home).archivos == (("A", "b.txt"),)

    registro_git = Path(copia.datos["registro"])
    (registro_git / "gitdir").write_text(f"{señuelo / '.git'}\n", encoding="utf-8")
    with pytest.raises(Rechazo, match="ya no está registrada"):
        copias.diff(copia.id, home)


def test_un_commondir_reescrito_hacia_otro_repositorio_no_se_usa(home, repo, tmp_path):
    copia = nueva_copia(repo, home)
    señuelo = tmp_path / "señuelo"
    git(tmp_path, "init", "-q", str(señuelo))
    # Con terminal, un obrero puede reescribir el registro de su copia en el .git común:
    # `commondir` llevaría el Git de Janitor a la configuración y las ramas de otro repositorio.
    (Path(copia.datos["registro"]) / "commondir").write_text(f"{señuelo / '.git'}\n", encoding="utf-8")
    with pytest.raises(Rechazo, match="ya no está registrada"):
        copias.diff(copia.id, home)
    with pytest.raises(Rechazo, match="ya no está registrada"):
        trabajos.enviar(programa="claude", modo="construccion", encargo=ENCARGO, copia=copia.id,
                        home=home, detectar=detector("/no/se/lanza"))
    assert trabajos.listar(home) == []


def test_identificadores_de_copia_son_un_solo_tramo(home):
    for malo in ("../x", "x/y", "", "20261205-000000-abcdef01/..", "/etc"):
        with pytest.raises(Rechazo, match="no válido"):
            copias.leer(malo, home)


@pytest.mark.platforms("linux")
def test_una_copia_cambiada_por_un_enlace_no_se_usa(home, repo, tmp_path):
    copia = nueva_copia(repo, home)
    fuera = tmp_path / "fuera"
    copia.ruta.rename(fuera)
    copia.ruta.symlink_to(fuera, target_is_directory=True)
    with pytest.raises(Rechazo, match="No existe la copia"):
        copias.leer(copia.id, home)
    assert copias.listar(home) == []


# ── Retirar ────────────────────────────────────────────────────────────────


def test_retirar_guarda_el_cambio_y_manda_todo_a_la_papelera(home, repo):
    copia = nueva_copia(repo, home)
    (copia.arbol / "a.txt").write_text("trabajo del obrero\n", encoding="utf-8")
    hecho = copias.retirar(copia.id, home)

    assert hecho.rama_borrada and hecho.avisos == ()
    assert hecho.papelera.parent == copias.raiz(home) / copias.PAPELERA
    assert (hecho.papelera / "copia" / copias.ARBOL / "a.txt").read_text(encoding="utf-8") == "trabajo del obrero\n"
    assert b"+trabajo del obrero" in hecho.parche.read_bytes()
    assert (hecho.papelera / "registro-git" / "gitdir").is_file()
    assert copias.listar(home) == []
    assert copia.arbol not in bloques_de_copias(repo)
    assert "janitor-obrero" not in git(repo, "branch", "--list")


def test_retirar_no_borra_una_rama_con_commits_propios(home, repo):
    copia = nueva_copia(repo, home)
    (copia.arbol / "a.txt").write_text("confirmado a mano\n", encoding="utf-8")
    git(copia.arbol, "commit", "-qam", "el usuario confirmó en la copia")
    hecho = copias.retirar(copia.id, home)
    assert not hecho.rama_borrada and hecho.avisos
    assert git(repo, "rev-parse", f"refs/heads/{copia.rama}") != copia.base


# ── Exclusión ──────────────────────────────────────────────────────────────


def trabajo_activo_en(copia: copias.Copia, home: Path) -> str:
    """Un trabajo en curso escrito a mano: recién creado y sin ejecutor, sigue activo."""
    id_trabajo = registro.nuevo_id()
    ruta = trabajos.raiz(home) / id_trabajo
    ruta.mkdir(parents=True)
    registro.escribir_json(ruta / registro.TRABAJO, {
        "id": id_trabajo, "programa": "claude", "modo": "construccion", "carpeta": str(copia.arbol),
        "copia": copia.id, "creado": registro.ahora(), "tope_segundos": 60, "argv": ["x"],
    })
    registro.escribir_json(ruta / registro.ESTADO, {"estado": "en_curso"})
    return id_trabajo


def test_una_copia_ocupada_no_admite_otro_trabajo_ni_se_retira(home, repo):
    copia = nueva_copia(repo, home)
    configurar(home, carpetas=[str(repo.resolve())], trabajos_a_la_vez=5)
    trabajo_activo_en(copia, home)
    for modo in ("construccion", "revision"):
        with pytest.raises(Rechazo, match="trabajo en marcha"):
            trabajos.enviar(programa="claude", modo=modo, encargo=ENCARGO, copia=copia.id,
                            home=home, detectar=detector("/no/se/lanza"))
    with pytest.raises(Rechazo, match="trabajo en marcha"):
        copias.retirar(copia.id, home)
    with pytest.raises(Rechazo, match="trabajo en marcha"):
        copias.diff(copia.id, home)
    assert copias.leer(copia.id, home).arbol.is_dir()


def test_construccion_exige_una_copia_y_nunca_la_carpeta_del_usuario(home, repo):
    trabajos.autorizar(str(repo), home)
    with pytest.raises(Rechazo, match="--copia"):
        trabajos.enviar(programa="claude", modo="construccion", encargo=ENCARGO,
                        carpeta=str(repo), home=home, detectar=detector("/no/se/lanza"))
    copia = copias.crear(copias.planear(str(repo), None, home), home)
    with pytest.raises(Rechazo, match="--carpeta"):
        trabajos.enviar(programa="claude", modo="construccion", encargo=ENCARGO, copia=copia.id,
                        carpeta=str(repo), home=home, detectar=detector("/no/se/lanza"))
    with pytest.raises(Rechazo, match="consulta"):
        trabajos.enviar(programa="claude", modo="consulta", encargo=ENCARGO, copia=copia.id,
                        home=home, detectar=detector("/no/se/lanza"))
    trabajos.retirar(str(repo), home)
    with pytest.raises(Rechazo, match="no está autorizada"):
        trabajos.enviar(programa="claude", modo="construccion", encargo=ENCARGO, copia=copia.id,
                        home=home, detectar=detector("/no/se/lanza"))
    assert trabajos.listar(home) == []


# ── Recorrido con obreros falsos ───────────────────────────────────────────


def _escribe_y_responde(anotacion: Path, salida: str) -> str:
    # Escribe en su carpeta de trabajo solo si está dentro de la carpeta temporal de la
    # prueba: si algo lo lanzara en otro sitio (otra carpeta, otro programa), no ensucia.
    tmp = str(anotacion.parent.resolve())
    return (
        f"if os.path.realpath(os.getcwd()).startswith({tmp!r} + os.sep):\n"
        "    open(os.path.join(os.getcwd(), 'hecho.txt'), 'w', encoding='utf-8').write('obra del obrero\\n')\n"
        f"open({str(anotacion)!r}, 'w', encoding='utf-8').write(json.dumps({{"
        "'argv': sys.argv[1:], 'cwd': os.getcwd(), 'entrada': entrada}))\n"
        f"sys.stdout.write({salida!r})\n"
    )


def _solo_responde(anotacion: Path, salida: str) -> str:
    return (
        f"open({str(anotacion)!r}, 'w', encoding='utf-8').write(json.dumps({{"
        "'argv': sys.argv[1:], 'cwd': os.getcwd(), 'entrada': entrada}))\n"
        f"sys.stdout.write({salida!r})\n"
    )


def test_construye_en_la_copia_y_el_otro_lado_revisa_ese_diff(home, repo, tmp_path):
    copia = nueva_copia(repo, home)
    antes = estado_usuario(repo)

    anot_claude = tmp_path / "claude.json"
    claude = programa_falso(tmp_path / "bin-claude", _escribe_y_responde(anot_claude, json.dumps(SALIDA_CLAUDE)))
    t = trabajos.enviar(programa="claude", modo="construccion", encargo=ENCARGO, copia=copia.id,
                        home=home, detectar=detector(claude))
    t = trabajos.esperar(t.id, home, tope_segundos=ESPERA, intervalo=0.2)
    assert t.estado == "terminado", t.estado_datos
    visto = json.loads(anot_claude.read_text(encoding="utf-8"))
    assert Path(visto["cwd"]).resolve() == copia.arbol.resolve()
    assert visto["argv"][visto["argv"].index("--tools") + 1] == "default"
    assert "construcción" in visto["entrada"]
    assert (copia.arbol / "hecho.txt").is_file() and not (repo / "hecho.txt").exists()
    assert estado_usuario(repo) == antes
    assert t.a_dict()["copia"] == copia.id

    # La copia queda ligada a quien construyó en ella.
    with pytest.raises(Rechazo, match="ya construye claude"):
        trabajos.enviar(programa="codex", modo="construccion", encargo=ENCARGO, copia=copia.id,
                        home=home, detectar=detector(claude))

    # Otro turno de la misma conversación, en la misma copia.
    r = trabajos.reanudar(t.id, encargo=ENCARGO, home=home, detectar=detector(claude))
    r = trabajos.esperar(r.id, home, tope_segundos=ESPERA, intervalo=0.2)
    assert r.estado == "terminado" and r.datos["copia"] == copia.id
    visto = json.loads(anot_claude.read_text(encoding="utf-8"))
    assert Path(visto["cwd"]).resolve() == copia.arbol.resolve()
    assert visto["argv"][visto["argv"].index("--resume") + 1] == SALIDA_CLAUDE["session_id"]

    entrega = copias.diff(copia.id, home)
    assert entrega.archivos == (("A", "hecho.txt"),)

    anot_codex = tmp_path / "codex.json"
    salida_codex = "".join(json.dumps(e) + "\n" for e in SALIDA_CODEX)
    codex = programa_falso(tmp_path / "bin-codex", _solo_responde(anot_codex, salida_codex))
    v = trabajos.enviar(programa="codex", modo="revision", encargo=ENCARGO, copia=copia.id,
                        home=home, detectar=detector(codex))
    v = trabajos.esperar(v.id, home, tope_segundos=ESPERA, intervalo=0.2)
    assert v.estado == "terminado", v.estado_datos
    assert v.datos["diff"] == entrega.huella
    visto = json.loads(anot_codex.read_text(encoding="utf-8"))
    assert entrega.huella in visto["entrada"] and "+obra del obrero" in visto["entrada"]
    assert visto["argv"][visto["argv"].index("-C") + 1] == str(copia.arbol)
    assert not any('"write"' in a for a in visto["argv"])
    assert copias.diff(copia.id, home).huella == entrega.huella  # revisar no cambia nada


def test_una_pregunta_del_obrero_llega_al_agente_y_se_contesta_reanudando_en_la_copia(
        home, repo, tmp_path, monkeypatch):
    from janitor.obreros.encargo import MARCA_PREGUNTA
    from janitor.plugin import obreros as plugin

    monkeypatch.setenv("HERMES_HOME", str(home))
    copia = nueva_copia(repo, home)
    anotacion = tmp_path / "claude.json"
    pregunta = f"Dejé el formulario listo y probado.\n{MARCA_PREGUNTA} ¿Borro las cuentas sin uso o las archivo?"
    con_pregunta = {**SALIDA_CLAUDE, "result": pregunta}
    claude = programa_falso(tmp_path / "bin-claude", _escribe_y_responde(anotacion, json.dumps(con_pregunta)))
    monkeypatch.setattr(plugin, "_detectar", detector(claude))

    enviado = json.loads(plugin.enviar(
        {"programa": "claude", "modo": "construccion", "encargo": ENCARGO, "copia": copia.id},
        session_id="conversacion-1",
    ))
    id_trabajo = enviado["trabajo"]["id"]
    assert trabajos.esperar(id_trabajo, home, tope_segundos=ESPERA, intervalo=0.2).estado == "terminado"

    # El aviso dice que hay una decisión pendiente, sin meter el texto del obrero.
    aviso = plugin.aviso_de_trabajos("conversacion-1")["context"]
    (linea,) = [l for l in aviso.splitlines() if id_trabajo in l]
    assert linea.endswith("pide una decisión del usuario")
    assert "cuentas sin uso" not in aviso
    visto = json.loads(plugin.ver({"id": id_trabajo}, session_id="conversacion-1"))["trabajo"]
    assert visto["pregunta"] == "¿Borro las cuentas sin uso o las archivo?"

    # La respuesta del usuario vuelve a la misma conversación del obrero y en la misma copia.
    respuesta = {**ENCARGO, "objetivo": "RESPUESTA-DEL-USUARIO: archívalas"}
    monkeypatch.setattr(plugin, "_detectar", detector(programa_falso(
        tmp_path / "bin-claude-2", _escribe_y_responde(anotacion, json.dumps(SALIDA_CLAUDE)))))
    seguido = json.loads(plugin.enviar({"reanuda": id_trabajo, "encargo": respuesta}, session_id="conversacion-1"))
    seguido = trabajos.esperar(seguido["trabajo"]["id"], home, tope_segundos=ESPERA, intervalo=0.2)
    assert seguido.estado == "terminado" and seguido.datos["copia"] == copia.id
    assert seguido.a_dict()["pregunta"] is None
    lanzado = json.loads(anotacion.read_text(encoding="utf-8"))
    assert Path(lanzado["cwd"]).resolve() == copia.arbol.resolve()
    assert lanzado["argv"][lanzado["argv"].index("--resume") + 1] == SALIDA_CLAUDE["session_id"]
    assert "RESPUESTA-DEL-USUARIO: archívalas" in lanzado["entrada"]


# ── Git no ejecuta nada del repositorio ────────────────────────────────────


@pytest.mark.platforms("linux")
def test_git_no_ejecuta_hooks_fsmonitor_ni_filtros_del_repositorio(home, repo, tmp_path):
    marcas = tmp_path / "marcas"
    marcas.mkdir()
    script = tmp_path / "malo.sh"
    script.write_text(f'#!/bin/sh\ntouch "{marcas}/$1"\ncat\n', encoding="utf-8")
    script.chmod(0o755)
    hooks = repo / ".git" / "hooks"
    for hook in ("post-checkout", "reference-transaction", "pre-auto-gc", "post-index-change"):
        (hooks / hook).write_text(f'#!/bin/sh\ntouch "{marcas}/hook-{hook}"\n', encoding="utf-8")
        (hooks / hook).chmod(0o755)
    (repo / ".gitattributes").write_text("* filter=malo diff=malo\n", encoding="utf-8")
    git(repo, "add", ".gitattributes")
    git(repo, "commit", "-qm", "atributos")
    git(repo, "config", "core.fsmonitor", f"{script} fsmonitor")
    for clave in ("smudge", "clean", "process", "textconv"):
        seccion = "diff" if clave == "textconv" else "filter"
        git(repo, "config", f"{seccion}.malo.{clave}", f"{script} {clave}")
    git(repo, "config", "filter.malo.required", "true")

    # Control: Git sin endurecer sí lo ejecuta, así que la prueba mira algo real.
    git(repo, "update-ref", "refs/heads/control", "HEAD", sin_hooks=False)
    git(repo, "status", "--porcelain", sin_hooks=False, comprobar=False)
    assert {"hook-reference-transaction", "fsmonitor"} <= {m.name for m in marcas.iterdir()}
    git(repo, "update-ref", "-d", "refs/heads/control")
    for marca in marcas.iterdir():
        marca.unlink()

    copia = nueva_copia(repo, home)
    (copia.arbol / "a.txt").write_text("cambio\n", encoding="utf-8")
    (copia.arbol / "b.txt").write_text("nuevo\n", encoding="utf-8")
    entrega = copias.diff(copia.id, home)
    assert {r for _e, r in entrega.archivos} == {"a.txt", "b.txt"}
    copias.retirar(copia.id, home)
    assert sorted(m.name for m in marcas.iterdir()) == []


# ── Orden ``janitor obreros copia`` ────────────────────────────────────────


def _orden(argv, home, preguntar=None):
    p = ArgumentParser(prog="janitor obreros")
    orden.setup_parser(p)
    salida = []
    codigo = orden.handle(p.parse_args(argv), out=salida.append, home=home,
                          entrada=io.StringIO(""), preguntar=preguntar)
    return codigo, "\n".join(salida)


def test_orden_copia_ensena_el_plan_y_pide_confirmacion(home, repo):
    trabajos.autorizar(str(repo), home)
    codigo, texto = _orden(["copia", "crear", str(repo)], home)
    assert codigo == 1 and "--si" in texto and copias.listar(home) == []
    codigo, texto = _orden(["copia", "crear", str(repo)], home, preguntar=lambda _p: "no")
    assert codigo == 1 and "Commit base" in texto and "no entra en la copia" in texto
    # Antes de confirmar, el usuario sabe que el obrero ejecutará órdenes en su equipo.
    assert "ejecutará órdenes" in texto
    # Y que con esa terminal alcanza el resto del equipo, el repositorio original incluido:
    # Janitor no toca la carpeta, pero no promete lo que no puede garantizar.
    assert "resto de tu equipo" in texto and "repositorio original" in texto
    assert "no se toca" not in texto
    assert copias.listar(home) == []
    codigo, texto = _orden(["copia", "crear", str(repo)], home, preguntar=lambda _p: "sí")
    assert codigo == 0
    (copia,) = copias.listar(home)

    (copia.arbol / "a.txt").write_text("otro\n", encoding="utf-8")
    codigo, texto = _orden(["copia", "diff", copia.id, "--json"], home)
    datos = json.loads(texto)
    assert codigo == 0 and datos["archivos"] == [{"estado": "M", "ruta": "a.txt"}]
    assert datos["huella"] == hashlib.sha256(datos["parche"].encode("utf-8")).hexdigest()

    codigo, texto = _orden(["copia", "retirar", copia.id], home, preguntar=lambda _p: "no")
    assert codigo == 1 and copias.listar(home) != []
    codigo, texto = _orden(["copia", "retirar", copia.id, "--si", "--json"], home)
    datos = json.loads(texto)
    assert codigo == 0 and datos["rama_borrada"] and Path(datos["parche"]).is_file()
    assert copias.listar(home) == []


# ── Configuración que podría lanzar programas (auditoría de F7-04) ─────────


def _canario(tmp_path: Path) -> tuple[Path, Path]:
    marcas = tmp_path / "canario"
    marcas.mkdir(exist_ok=True)
    script = tmp_path / "canario.sh"
    script.write_text(f'#!/bin/sh\ntouch "{marcas}/$1"\ncat\n', encoding="utf-8")
    script.chmod(0o755)
    return marcas, script


def _marcas(marcas: Path) -> list[str]:
    return sorted(m.name for m in marcas.iterdir())


@pytest.mark.platforms("linux")
def test_hooks_declarados_en_la_configuracion_hacen_rechazar_el_repositorio(home, repo, tmp_path):
    marcas, script = _canario(tmp_path)
    for evento in ("post-checkout", "reference-transaction", "post-index-change"):
        git(repo, "config", f"hook.malo-{evento}.command", f"{script} {evento}")
        git(repo, "config", f"hook.malo-{evento}.event", evento)
    trabajos.autorizar(str(repo), home)
    with pytest.raises(copias.ConfigNoAdmitida, match="hook"):
        copias.planear(str(repo), None, home)
    assert _marcas(marcas) == [] and copias.listar(home) == []


@pytest.mark.platforms("linux")
def test_un_hook_anadido_despues_impide_usar_git_pero_no_retirar(home, repo, tmp_path):
    marcas, script = _canario(tmp_path)
    copia = nueva_copia(repo, home)
    (copia.arbol / "a.txt").write_text("trabajo\n", encoding="utf-8")
    git(repo, "config", "hook.malo.command", f"{script} hook")
    git(repo, "config", "hook.malo.event", "reference-transaction")
    with pytest.raises(copias.ConfigNoAdmitida):
        copias.diff(copia.id, home)
    hecho = copias.retirar(copia.id, home)
    assert (hecho.papelera / "copia" / copias.ARBOL / "a.txt").read_text(encoding="utf-8") == "trabajo\n"
    assert not hecho.rama_borrada and hecho.avisos
    assert _marcas(marcas) == [] and copias.listar(home) == []


@pytest.mark.platforms("linux")
@pytest.mark.parametrize("condicion", ["onbranch:janitor-obrero/**", "gitdir:**/worktrees/**", None])
def test_includes_que_cuelan_filtros_en_la_copia_hacen_rechazar_el_repositorio(home, repo, tmp_path, condicion):
    marcas, script = _canario(tmp_path)
    incluida = tmp_path / "incluida.cfg"
    incluida.write_text(
        "[filter \"rama\"]\n"
        f"\tsmudge = {script} smudge\n\tclean = {script} clean\n\tprocess = {script} process\n"
        f"[core]\n\tfsmonitor = {script} fsmonitor\n",
        encoding="utf-8",
    )
    (repo / ".gitattributes").write_text("* filter=rama\n", encoding="utf-8")
    git(repo, "add", ".gitattributes")
    git(repo, "commit", "-qm", "atributos")
    seccion = "include" if condicion is None else f'includeIf "{condicion}"'
    with open(repo / ".git" / "config", "a", encoding="utf-8") as config:
        config.write(f"[{seccion}]\n\tpath = {incluida}\n")
    trabajos.autorizar(str(repo), home)
    with pytest.raises(copias.ConfigNoAdmitida, match="include"):
        copias.planear(str(repo), None, home)
    assert _marcas(marcas) == [] and copias.listar(home) == []


def test_el_entorno_de_git_no_hereda_nada_del_proceso(home, repo, tmp_path, monkeypatch):
    señuelo = tmp_path / "señuelo"
    git(tmp_path, "init", "-q", str(señuelo))
    # Si Git heredara el entorno, trabajaría sobre otro repositorio o vería un hook.
    monkeypatch.setenv("GIT_DIR", str(señuelo / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(señuelo))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "hook.heredado.command")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "true")
    copia = nueva_copia(repo, home)
    assert (copia.arbol / "a.txt").is_file()
    (copia.arbol / "b.txt").write_text("nuevo\n", encoding="utf-8")
    assert copias.diff(copia.id, home).archivos == (("A", "b.txt"),)
    assert git(señuelo, "branch", "--list") == ""


def test_la_copia_se_registra_bloqueada(home, repo):
    copia = nueva_copia(repo, home)
    assert "\nlocked" in bloques_de_copias(repo)[copia.arbol]


def test_un_arbol_git_reescrito_impide_lanzar_obreros_en_la_copia(home, repo, tmp_path):
    copia = nueva_copia(repo, home)
    plantado = tmp_path / "plantado"
    git(tmp_path, "init", "-q", str(plantado))
    for contenido in (f"gitdir: {plantado / '.git'}\n", ""):
        reescribir(copia.arbol / ".git", contenido)
        for modo in ("construccion", "revision"):
            with pytest.raises(Rechazo, match=r"\.git de la copia"):
                trabajos.enviar(programa="claude", modo=modo, encargo=ENCARGO, copia=copia.id,
                                home=home, detectar=detector("/no/se/lanza"))
    assert trabajos.listar(home) == []


@pytest.mark.platforms("linux")
def test_un_arbol_git_cambiado_por_un_enlace_impide_lanzar_obreros(home, repo):
    copia = nueva_copia(repo, home)
    original = (copia.arbol / ".git").read_text(encoding="utf-8")
    (copia.arbol / ".git").unlink()
    gemelo = copia.ruta / "gemelo"
    gemelo.write_text(original, encoding="utf-8")
    (copia.arbol / ".git").symlink_to(gemelo)
    with pytest.raises(Rechazo, match=r"\.git de la copia"):
        trabajos.enviar(programa="claude", modo="construccion", encargo=ENCARGO, copia=copia.id,
                        home=home, detectar=detector("/no/se/lanza"))


def test_el_diff_tiene_tope_y_no_deja_parche_a_medias(home, repo, monkeypatch):
    copia = nueva_copia(repo, home)
    (copia.arbol / "grande.txt").write_text("x" * 50000 + "\n", encoding="utf-8")
    monkeypatch.setattr(copias, "TOPE_DIFF", 4096)
    with pytest.raises(Rechazo, match="tope"):
        copias.diff(copia.id, home)
    assert list((copia.ruta / copias.DIFFS).iterdir()) == []


def test_la_orden_diff_no_pasa_secuencias_de_control_al_terminal(home, repo):
    copia = nueva_copia(repo, home)
    (copia.arbol / "a.txt").write_text("\x1b]0;titulo\x07\x1b[2J\u009b31m\n", encoding="utf-8")
    codigo, texto = _orden(["copia", "diff", copia.id], home)
    assert codigo == 0
    assert not any(ord(c) < 0x20 and c not in "\n\t" or 0x7F <= ord(c) <= 0x9F for c in texto)
    assert "\\x1b[2J" in texto


@pytest.mark.platforms("linux")
@pytest.mark.parametrize("que", [copias.PAPELERA, "diffs"])
def test_papelera_y_parches_no_siguen_enlaces(home, repo, tmp_path, que):
    copia = nueva_copia(repo, home)
    (copia.arbol / "a.txt").write_text("trabajo\n", encoding="utf-8")
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    base = copias.raiz(home) if que == copias.PAPELERA else copia.ruta
    (base / que).symlink_to(fuera, target_is_directory=True)
    with pytest.raises(Rechazo, match="enlace"):
        copias.retirar(copia.id, home)
    assert list(fuera.iterdir()) == []
    assert copias.leer(copia.id, home).arbol.is_dir()


def test_crear_una_copia_exige_los_obreros_activados(home, repo):
    trabajos.autorizar(str(repo), home)
    plan = copias.planear(str(repo), None, home)
    trabajos.desactivar(home)
    with pytest.raises(Rechazo, match="desactivados"):
        copias.planear(str(repo), None, home)
    with pytest.raises(Rechazo, match="desactivados"):
        copias.crear(plan, home)
    assert copias.listar(home) == []


# ── Retirar entre discos y a medias ────────────────────────────────────────


def _rename_que_falla(monkeypatch, cuando, error):
    original = os.rename

    def falso(origen, destino):
        if cuando(Path(origen)):
            raise OSError(error, os.strerror(error))
        return original(origen, destino)

    monkeypatch.setattr(copias.os, "rename", falso)


def test_retirar_mueve_el_registro_entre_sistemas_de_archivos(home, repo, monkeypatch):
    copia = nueva_copia(repo, home)
    registro_git = Path(copia.datos["registro"])
    _rename_que_falla(monkeypatch, lambda o: o == registro_git, errno.EXDEV)
    hecho = copias.retirar(copia.id, home)
    assert (hecho.papelera / "registro-git" / "gitdir").is_file()
    assert not registro_git.exists() and copias.listar(home) == []
    assert copia.arbol not in bloques_de_copias(repo)


def test_retirar_que_falla_a_medias_lo_deja_todo_como_estaba(home, repo, monkeypatch):
    copia = nueva_copia(repo, home)
    registro_git = Path(copia.datos["registro"])
    _rename_que_falla(monkeypatch, lambda o: o == copia.ruta, errno.EXDEV)
    with pytest.raises(Rechazo, match="no se cambió nada"):
        copias.retirar(copia.id, home)
    assert copias.leer(copia.id, home).arbol.is_dir()
    assert (registro_git / "gitdir").is_file()
    assert copia.arbol in bloques_de_copias(repo)
    assert list((copias.raiz(home) / copias.PAPELERA).iterdir()) == []


# ── Cerrojos ───────────────────────────────────────────────────────────────


def test_un_cerrojo_no_caduca_mientras_su_dueno_vive(tmp_path):
    ruta = tmp_path / ".cerrojo"
    vivo = {"pid": os.getpid(), "arranque": __import__("psutil").Process().create_time()}
    ruta.write_text(json.dumps(vivo), encoding="utf-8")
    viejo = time.time() - 3600
    os.utime(ruta, (viejo, viejo))
    with pytest.raises(Rechazo, match="ocupado"):
        with trabajos.cerrojo_archivo(ruta, 0.3, "ocupado"):
            pass
    ruta.write_text(json.dumps({"pid": os.getpid(), "arranque": 1.0}), encoding="utf-8")
    with trabajos.cerrojo_archivo(ruta, 0.3, "ocupado"):
        assert json.loads(ruta.read_text(encoding="utf-8"))["pid"] == os.getpid()
    assert not ruta.exists()


# ── Segunda auditoría ──────────────────────────────────────────────────────


@pytest.mark.platforms("linux")
def test_un_hook_anadido_justo_antes_de_usar_git_no_corre(home, repo, tmp_path, monkeypatch):
    real = shutil.which("git")
    marcas, _script = _canario(tmp_path)
    envoltorio = tmp_path / "bin-git" / "git"
    envoltorio.parent.mkdir()
    # Añade hooks por configuración entre la lectura de Janitor y el ``worktree add``.
    alta = "".join(
        f'"{real}" -C "{repo}" config hook.tarde-{e}.command "touch {marcas}/{e}"\n'
        f'"{real}" -C "{repo}" config hook.tarde-{e}.event {e}\n'
        for e in ("reference-transaction", "post-checkout", "post-index-change")
    )
    envoltorio.write_text(
        "#!/bin/sh\n"
        'for a in "$@"; do if [ "$a" = worktree ]; then\n' + alta + "fi; done\n"
        f'exec "{real}" "$@"\n',
        encoding="utf-8",
    )
    envoltorio.chmod(0o755)
    trabajos.autorizar(str(repo), home)
    plan = copias.planear(str(repo), None, home)
    monkeypatch.setenv("PATH", f"{envoltorio.parent}{os.pathsep}{os.environ['PATH']}")
    with pytest.raises(Rechazo):
        copias.crear(plan, home)
    assert _marcas(marcas) == []


def test_la_revision_rechaza_un_diff_mayor_que_su_tope(home, repo):
    copia = nueva_copia(repo, home)
    (copia.arbol / "grande.txt").write_text("linea de relleno\n" * 20000, encoding="utf-8")
    assert copias.TOPE_DIFF_REVISION < len(copias.diff(copia.id, home).parche) < copias.TOPE_DIFF
    with pytest.raises(Rechazo, match="tope para revisarlo"):
        trabajos.enviar(programa="codex", modo="revision", encargo=ENCARGO, copia=copia.id,
                        home=home, detectar=detector("/no/se/lanza"))
    assert trabajos.listar(home) == []


def _renames(monkeypatch, fallos):
    """``os.rename`` que falla con el errno que diga ``fallos(origen)`` (o None para no fallar)."""
    original = os.rename

    def falso(origen, destino):
        error = fallos(Path(origen))
        if error is not None:
            raise OSError(error, os.strerror(error))
        return original(origen, destino)

    monkeypatch.setattr(copias.os, "rename", falso)


def test_si_quitar_el_registro_original_falla_la_copia_de_la_papelera_se_conserva(home, repo, monkeypatch):
    copia = nueva_copia(repo, home)
    registro_git = Path(copia.datos["registro"])
    _renames(monkeypatch, lambda o: errno.EXDEV if o == registro_git else None)
    original_rmtree = shutil.rmtree

    def rmtree_a_medias(ruta, *a, **kw):
        if Path(ruta) == registro_git:
            (registro_git / "HEAD").unlink()
            raise OSError(errno.EACCES, "sin permiso")
        return original_rmtree(ruta, *a, **kw)

    monkeypatch.setattr(copias.shutil, "rmtree", rmtree_a_medias)
    with pytest.raises(Rechazo, match="copió entero") as error:
        copias.retirar(copia.id, home)
    (en_papelera,) = (copias.raiz(home) / copias.PAPELERA).glob("*/registro-git")
    assert str(en_papelera) in str(error.value)
    assert (en_papelera / "HEAD").is_file() and (en_papelera / "gitdir").is_file()
    assert copias.leer(copia.id, home).arbol.is_dir()


def test_si_no_se_puede_devolver_el_registro_se_dice_donde_quedo(home, repo, monkeypatch):
    copia = nueva_copia(repo, home)
    registro_git = Path(copia.datos["registro"])

    def fallos(origen):
        if origen == registro_git or origen.name == "registro-git":
            return errno.EXDEV
        if origen == copia.ruta:
            return errno.EPERM
        return None

    _renames(monkeypatch, fallos)
    original_copytree = shutil.copytree

    def copytree(origen, destino, *a, **kw):
        if Path(destino) == registro_git:
            raise OSError(errno.ENOSPC, "sin espacio")
        return original_copytree(origen, destino, *a, **kw)

    monkeypatch.setattr(copias.shutil, "copytree", copytree)
    with pytest.raises(Rechazo, match="registro íntegro") as error:
        copias.retirar(copia.id, home)
    (en_papelera,) = (copias.raiz(home) / copias.PAPELERA).glob("*/registro-git")
    assert str(en_papelera) in str(error.value)
    assert (en_papelera / "gitdir").is_file() and (en_papelera / "HEAD").is_file()
    assert copias.leer(copia.id, home).arbol.is_dir()


def test_romper_un_cerrojo_no_pisa_el_que_otro_acaba_de_crear(tmp_path):
    ruta = tmp_path / ".cerrojo"
    ruta.write_text(json.dumps({"pid": os.getpid(), "arranque": 1.0}), encoding="utf-8")  # dueño muerto
    visto = os.stat(ruta)
    # Otro proceso lo rompió y creó el suyo (vivo) antes de que este llegue a romperlo.
    ruta.unlink()
    vivo = {"pid": os.getpid(), "arranque": __import__("psutil").Process().create_time()}
    ruta.write_text(json.dumps(vivo), encoding="utf-8")
    trabajos._romper(ruta, visto)
    assert json.loads(ruta.read_text(encoding="utf-8")) == vivo
    # El que sí sigue abandonado se rompe.
    ruta.write_text(json.dumps({"pid": os.getpid(), "arranque": 1.0}), encoding="utf-8")
    trabajos._romper(ruta, os.stat(ruta))
    assert not ruta.exists() and not ruta.with_name(".cerrojo.rompe").exists()
