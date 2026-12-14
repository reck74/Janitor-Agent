"""Motor de Proyectos (F8-01): estado local en la raíz, lista de la carpeta, ficha y rama de Git."""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path, PureWindowsPath

import pytest

from janitor.proyectos import carpeta, estado, ficha, git


@pytest.fixture
def raiz(tmp_path, monkeypatch) -> Path:
    r = tmp_path / "raiz"
    r.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(r))
    return r


@pytest.fixture
def proyectos(tmp_path) -> Path:
    p = tmp_path / "Mis proyectos ñ"
    p.mkdir()
    return p


def _repo(ruta: Path, cabeza: str = "ref: refs/heads/main\n") -> Path:
    (ruta / ".git").mkdir(parents=True)
    (ruta / ".git" / "HEAD").write_text(cabeza, encoding="utf-8")
    return ruta


def _sin_colgarse(funcion, *args):
    """Lo que devuelve ``funcion``; falla si no termina (un FIFO o un bloqueo la retendría)."""
    resultado = []
    hilo = threading.Thread(target=lambda: resultado.append(funcion(*args)), daemon=True)
    hilo.start()
    hilo.join(10)
    assert not hilo.is_alive(), "la llamada se quedó colgada"
    assert resultado, "la llamada lanzó una excepción"
    return resultado[0]


def _ficha(proyecto: Path, texto: str) -> Path:
    destino = proyecto / ".janitor"
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "proyecto.yaml").write_text(texto, encoding="utf-8")
    return destino / "proyecto.yaml"


# ── estado ──────────────────────────────────────────────────────────────────────────────────


def test_sin_archivo_no_hay_carpeta_ni_proyectos(raiz):
    assert estado.leer() == estado.Estado()
    assert not estado.ruta_estado().exists()  # leer no crea nada


def test_la_carpeta_elegida_se_lee_igual_desde_dos_agentes(raiz, proyectos, monkeypatch):
    agente_a = raiz / "profiles" / "a"
    agente_b = raiz / "profiles" / "b"
    for home in (agente_a, agente_b):
        home.mkdir(parents=True)

    monkeypatch.setenv("HERMES_HOME", str(agente_a))
    guardada = estado.fijar_carpeta(str(proyectos))
    monkeypatch.setenv("HERMES_HOME", str(agente_b))
    assert estado.leer().carpeta == guardada
    monkeypatch.setenv("HERMES_HOME", str(agente_a))
    assert estado.leer().carpeta == guardada
    monkeypatch.setenv("HERMES_HOME", str(raiz))
    assert estado.leer().carpeta == guardada

    assert estado.ruta_estado() == raiz / "proyectos.yaml"
    assert not (agente_a / "proyectos.yaml").exists()
    assert not (agente_b / "proyectos.yaml").exists()


@pytest.mark.platforms("linux")
def test_si_se_elige_por_un_enlace_se_guardan_las_dos_formas(raiz, proyectos, tmp_path):
    atajo = tmp_path / "atajo"
    atajo.symlink_to(proyectos, target_is_directory=True)

    estado.fijar_carpeta(str(atajo))
    leido = estado.leer()
    assert leido.carpeta == os.path.realpath(proyectos)
    assert leido.carpeta_elegida == str(atajo)

    estado.fijar_carpeta(str(proyectos))  # elegida de nuevo sin enlace: no queda rastro del anterior
    assert estado.leer().carpeta_elegida is None


def test_cambiar_la_carpeta_conserva_los_proyectos_adoptados_y_lo_desconocido(raiz, proyectos, tmp_path):
    with estado.modificar() as datos:
        datos["proyectos"]["/p/uno"] = {"huella": "abc", "equipo": [{"agente": "default"}]}
        datos["futuro"] = {"algo": 1}
    otra = tmp_path / "otra"
    otra.mkdir()
    estado.fijar_carpeta(str(otra))

    leido = estado.leer()
    assert leido.carpeta == os.path.realpath(otra)
    assert leido.proyectos == {"/p/uno": {"huella": "abc", "equipo": [{"agente": "default"}]}}
    with estado.modificar() as datos:
        assert datos["futuro"] == {"algo": 1}


def test_un_estado_ilegible_no_se_sobrescribe(raiz, proyectos):
    ruta = estado.ruta_estado()
    ruta.write_text("carpeta: [sin cerrar\n", encoding="utf-8")
    with pytest.raises(estado.EstadoIlegible):
        estado.leer()
    with pytest.raises(estado.EstadoIlegible):
        estado.fijar_carpeta(str(proyectos))
    assert ruta.read_text(encoding="utf-8") == "carpeta: [sin cerrar\n"


def test_un_cambio_que_falla_no_se_guarda(raiz, proyectos):
    estado.fijar_carpeta(str(proyectos))
    with pytest.raises(RuntimeError):
        with estado.modificar() as datos:
            datos["carpeta"] = "/otra"
            raise RuntimeError("a medias")
    assert estado.leer().carpeta == os.path.realpath(proyectos)


def test_escrituras_simultaneas_no_se_pisan(raiz):
    def anotar(i: int) -> None:
        with estado.modificar() as datos:
            datos["proyectos"][f"/p/{i}"] = {"n": i}

    hilos = [threading.Thread(target=anotar, args=(i,)) for i in range(6)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert set(estado.leer().proyectos) == {f"/p/{i}" for i in range(6)}


@pytest.mark.parametrize("mala", ["", "relativa/ruta", None])
def test_la_carpeta_debe_ser_una_ruta_absoluta(raiz, mala):
    with pytest.raises(estado.CarpetaInvalida):
        estado.fijar_carpeta(mala)


def test_la_carpeta_debe_existir_y_ser_carpeta(raiz, tmp_path):
    (tmp_path / "archivo").write_text("x", encoding="utf-8")
    for ruta in (tmp_path / "no-existe", tmp_path / "archivo"):
        with pytest.raises(estado.CarpetaInvalida):
            estado.fijar_carpeta(str(ruta))
    assert estado.leer().carpeta is None


def test_la_raiz_del_disco_no_sirve_como_carpeta_de_proyectos(raiz):
    with pytest.raises(estado.CarpetaInvalida):
        estado.fijar_carpeta(os.path.abspath(os.sep))


def test_la_carpeta_no_puede_estar_dentro_de_la_de_janitor(raiz):
    dentro = raiz / "cosas"
    dentro.mkdir()
    for ruta in (raiz, dentro):
        with pytest.raises(estado.CarpetaInvalida):
            estado.fijar_carpeta(str(ruta))


@pytest.mark.platforms("linux")
def test_una_carpeta_sin_permiso_de_lectura_se_rechaza(raiz, proyectos):
    if os.geteuid() == 0:
        pytest.skip("root lee cualquier carpeta")
    proyectos.chmod(0o000)
    try:
        with pytest.raises(estado.CarpetaInvalida):
            estado.fijar_carpeta(str(proyectos))
        with pytest.raises(carpeta.CarpetaNoDisponible):
            carpeta.listar(str(proyectos))
    finally:
        proyectos.chmod(0o755)


def test_un_cambio_dentro_de_otro_no_se_espera_a_si_mismo(raiz, proyectos):
    terminado = []

    def anidado() -> None:
        with estado.modificar() as fuera:
            fuera["proyectos"]["/p/a"] = {"n": 1}
            estado.fijar_carpeta(str(proyectos))
            with estado.modificar() as dentro:
                dentro["proyectos"]["/p/b"] = {"n": 2}
            assert not estado.ruta_estado().exists()  # solo guarda el exterior
        terminado.append(True)

    _sin_colgarse(anidado)
    assert terminado == [True]
    leido = estado.leer()
    assert leido.carpeta == os.path.realpath(proyectos)
    assert set(leido.proyectos) == {"/p/a", "/p/b"}


@pytest.mark.platforms("linux")
def test_la_misma_raiz_escrita_de_otra_forma_tampoco_se_espera_a_si_misma(raiz, tmp_path):
    atajo = tmp_path / "atajo"
    atajo.symlink_to(raiz, target_is_directory=True)

    def anidado() -> bool:
        with estado.modificar(raiz) as fuera:
            with estado.modificar(atajo) as dentro:
                assert dentro is fuera
            with estado.modificar(raiz / ".." / raiz.name) as dentro:
                assert dentro is fuera
        return True

    assert _sin_colgarse(anidado) is True


def test_si_otro_no_suelta_el_estado_se_avisa_en_vez_de_esperar_para_siempre(raiz, monkeypatch):
    monkeypatch.setattr(estado, "_ESPERA_BLOQUEO", 0.2)
    dentro, soltar = threading.Event(), threading.Event()

    def retener() -> None:
        with estado.modificar():
            dentro.set()
            soltar.wait(30)

    otro = threading.Thread(target=retener, daemon=True)
    otro.start()
    assert dentro.wait(10)
    try:
        with pytest.raises(estado.EstadoOcupado):
            with estado.modificar():
                pass
    finally:
        soltar.set()
        otro.join(10)


def test_un_estado_de_una_version_mas_nueva_conserva_su_numero(raiz):
    estado.ruta_estado().write_text(f"version: {estado.VERSION + 5}\nproyectos:\n", encoding="utf-8")
    with estado.modificar() as datos:
        datos["proyectos"]["/p/a"] = {}
    with estado.modificar() as datos:
        assert datos["version"] == estado.VERSION + 5
        assert set(datos["proyectos"]) == {"/p/a"}


def test_un_estado_con_proyectos_que_no_es_un_mapa_no_se_vacia(raiz):
    ruta = estado.ruta_estado()
    for contenido in ("proyectos: [a, b]\n", "proyectos: []\n", "proyectos: false\n"):
        ruta.write_text(contenido, encoding="utf-8")
        with pytest.raises(estado.EstadoIlegible):
            estado.leer()
        with pytest.raises(estado.EstadoIlegible):
            with estado.modificar():
                pass
        assert ruta.read_text(encoding="utf-8") == contenido


# ── lista ───────────────────────────────────────────────────────────────────────────────────


def test_cada_subcarpeta_directa_es_un_proyecto_con_o_sin_git(proyectos):
    _repo(proyectos / "beta")
    (proyectos / "Alfa con espacios y ñ").mkdir()
    (proyectos / "gamma" / "anidada").mkdir(parents=True)
    _repo(proyectos / "gamma" / "anidada")
    (proyectos / ".oculta").mkdir()
    (proyectos / "suelto.txt").write_text("x", encoding="utf-8")
    _ficha(proyectos / "beta", "nombre: Beta\n")

    listado = carpeta.listar(str(proyectos))

    assert [p.nombre for p in listado.proyectos] == ["Alfa con espacios y ñ", "beta", "gamma"]
    por_nombre = {p.nombre: p for p in listado.proyectos}
    assert por_nombre["beta"].git == git.InfoGit(rama="main")
    assert por_nombre["beta"].tiene_ficha is True
    assert por_nombre["gamma"].git is None  # el repo anidado no convierte a gamma en repo
    assert por_nombre["Alfa con espacios y ñ"].tiene_ficha is False
    assert por_nombre["Alfa con espacios y ñ"].ruta == str(proyectos / "Alfa con espacios y ñ")
    assert listado.omitidos == ()
    assert listado.carpeta_es_repo is False


def test_una_carpeta_de_proyectos_que_es_un_repo_se_lista_y_se_avisa(proyectos):
    _repo(proyectos)
    (proyectos / "src").mkdir()
    listado = carpeta.listar(str(proyectos))
    assert [p.nombre for p in listado.proyectos] == ["src"]
    assert listado.carpeta_es_repo is True


def test_una_carpeta_que_ya_no_existe_lo_dice(tmp_path):
    with pytest.raises(carpeta.CarpetaNoDisponible):
        carpeta.listar(str(tmp_path / "borrada"))


@pytest.mark.platforms("linux")
def test_los_enlaces_no_son_proyectos(proyectos, tmp_path):
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (proyectos / "real").mkdir()
    (proyectos / "sale").symlink_to(fuera, target_is_directory=True)
    (proyectos / "alias").symlink_to(proyectos / "real", target_is_directory=True)
    (proyectos / "roto").symlink_to(tmp_path / "nada")

    listado = carpeta.listar(str(proyectos))

    assert [p.nombre for p in listado.proyectos] == ["real"]
    assert {o.nombre for o in listado.omitidos} == {"sale", "alias"}
    for nombre in ("sale", "alias", "roto"):
        with pytest.raises(carpeta.ProyectoDesconocido):
            carpeta.resolver(str(proyectos), nombre)


@pytest.mark.parametrize("nombre", ["", ".", "..", "../fuera", "a/b", "a\\b", ".oculta", "no-existe", "suelto.txt", None])
def test_un_nombre_que_no_es_un_proyecto_de_la_carpeta_se_rechaza(proyectos, tmp_path, nombre):
    (tmp_path / "fuera").mkdir()
    (proyectos / "a" / "b").mkdir(parents=True)
    (proyectos / ".oculta").mkdir()
    (proyectos / "suelto.txt").write_text("x", encoding="utf-8")
    with pytest.raises(carpeta.ProyectoDesconocido):
        carpeta.resolver(str(proyectos), nombre)


def test_un_nombre_con_unidad_de_disco_no_es_un_nombre_de_proyecto():
    # En Windows «C:secreto» unido a la carpeta cambia de unidad y sale de ella.
    assert carpeta.nombre_valido("C:secreto", PureWindowsPath) is False
    assert carpeta.nombre_valido("mi proyecto ñ", PureWindowsPath) is True


@pytest.mark.platforms("linux")
def test_las_rutas_salen_resueltas_aunque_se_llegue_por_un_enlace(proyectos, tmp_path):
    (proyectos / "p").mkdir()
    atajo = tmp_path / "atajo"
    atajo.symlink_to(proyectos, target_is_directory=True)

    directo = carpeta.listar(str(proyectos))
    por_enlace = carpeta.listar(str(atajo))

    assert por_enlace == directo
    assert directo.proyectos[0].ruta == os.path.realpath(proyectos / "p")
    assert str(carpeta.resolver(str(atajo), "p")) == directo.proyectos[0].ruta


@pytest.mark.platforms("linux")
def test_un_nombre_que_no_se_puede_mostrar_se_omite_sin_romper_la_lista(proyectos):
    (proyectos / "bueno").mkdir()
    os.mkdir(os.fsencode(str(proyectos)) + b"/mal\xff")
    (proyectos / "con\x1b[2Jescape").mkdir()

    listado = carpeta.listar(str(proyectos))

    assert [p.nombre for p in listado.proyectos] == ["bueno"]
    assert len(listado.omitidos) == 2
    for omitido in listado.omitidos:
        omitido.nombre.encode("utf-8")
        assert omitido.nombre.isprintable()
    with pytest.raises(carpeta.ProyectoDesconocido):
        carpeta.resolver(str(proyectos), "con\x1b[2Jescape")


@pytest.mark.platforms("linux")
def test_lo_ilegible_dentro_de_un_proyecto_no_lo_quita_de_la_lista(proyectos):
    if os.geteuid() == 0:
        pytest.skip("root lee cualquier carpeta")
    _ficha(proyectos / "a", "nombre: A\n")
    (proyectos / "b").mkdir()
    (proyectos / "a" / ".janitor").chmod(0o000)
    (proyectos / "b").chmod(0o000)
    try:
        listado = carpeta.listar(str(proyectos))
    finally:
        (proyectos / "a" / ".janitor").chmod(0o755)
        (proyectos / "b").chmod(0o755)
    assert [(p.nombre, p.tiene_ficha) for p in listado.proyectos] == [("a", False)]
    assert [o.nombre for o in listado.omitidos] == ["b"]


@pytest.mark.platforms("linux")
def test_un_fifo_donde_se_espera_un_archivo_no_cuelga_nada(proyectos, tmp_path):
    cabeza = proyectos / "cabeza"
    (cabeza / ".git").mkdir(parents=True)
    os.mkfifo(cabeza / ".git" / "HEAD")
    ajena = tmp_path / "ajena"
    ajena.mkdir()
    os.mkfifo(ajena / "HEAD")
    puntero = proyectos / "puntero"
    puntero.mkdir()
    (puntero / ".git").write_text(f"gitdir: {ajena}\n", encoding="utf-8")
    con_ficha = proyectos / "ficha"
    (con_ficha / ".janitor").mkdir(parents=True)
    os.mkfifo(con_ficha / ".janitor" / "proyecto.yaml")

    listado = _sin_colgarse(carpeta.listar, str(proyectos))

    assert {p.nombre: (p.git, p.tiene_ficha) for p in listado.proyectos} == {
        "cabeza": (git.InfoGit(rama=None), False),
        "puntero": (git.InfoGit(rama=None), False),
        "ficha": (None, False),
    }

    def leer_ficha():
        with pytest.raises(ficha.FichaInvalida):
            ficha.leer(con_ficha)
        return True

    assert _sin_colgarse(leer_ficha) is True


@pytest.mark.platforms("linux")
def test_un_git_que_es_un_enlace_no_se_sigue(proyectos, tmp_path):
    otro = _repo(tmp_path / "otro", "ref: refs/heads/secreta\n")
    p = proyectos / "p"
    p.mkdir()
    (p / ".git").symlink_to(otro / ".git", target_is_directory=True)
    assert git.leer(p) is None


@pytest.mark.parametrize("apunta", ["/tmp/a\x00b", "//servidor/recurso", "\\\\servidor\\recurso", "/\\servidor\\recurso", "\\/servidor/recurso", ""])
def test_un_puntero_de_git_raro_no_rompe_la_lista(proyectos, apunta):
    (proyectos / "bueno").mkdir()
    raro = proyectos / "raro"
    raro.mkdir()
    (raro / ".git").write_bytes(b"gitdir: " + apunta.encode("utf-8") + b"\n")

    listado = carpeta.listar(str(proyectos))

    assert [(p.nombre, p.git) for p in listado.proyectos] == [("bueno", None), ("raro", None)]


def test_todo_proyecto_listado_se_puede_resolver(proyectos):
    (proyectos / "Informe\u00a02026").mkdir()
    (proyectos / "\U0001F468\u200D\U0001F4BB código").mkdir()
    (proyectos / "日本\u3000語").mkdir()
    assert carpeta.listar(str(proyectos)).omitidos == ()
    (proyectos / "con espacios ñ").mkdir()
    _repo(proyectos / "beta")
    for p in carpeta.listar(str(proyectos)).proyectos:
        assert str(carpeta.resolver(str(proyectos), p.nombre)) == p.ruta


# ── ficha ───────────────────────────────────────────────────────────────────────────────────


def test_un_proyecto_sin_ficha_es_valido(proyectos):
    (proyectos / "p").mkdir()
    assert ficha.leer(proyectos / "p") is None
    assert ficha.contenido(proyectos / "p") is None


def test_la_ficha_se_lee_y_lo_desconocido_se_ignora(proyectos):
    _ficha(proyectos / "p", (
        "nombre: '  Mi proyecto  '\n"
        "descripcion: Una cosa con ñ\n"
        "instrucciones: |\n  Usa uv.\n  No toques main.\n"
        "roles: [principal, investigador, principal]\n"
        "skills: [janitor-repo-research]\n"
        "obrero: codex\n"
        "topes: {gasto: 999999}\n"
        "agente: root\n"
    ))
    leida = ficha.leer(proyectos / "p")
    assert leida == ficha.Ficha(
        nombre="Mi proyecto",
        descripcion="Una cosa con ñ",
        instrucciones="Usa uv.\nNo toques main.",
        roles=("principal", "investigador"),
        skills=("janitor-repo-research",),
        obrero="codex",
    )
    # Lo que la ficha no puede decidir no tiene dónde quedar.
    assert not hasattr(leida, "topes") and not hasattr(leida, "agente")


def test_la_ficha_no_conserva_secuencias_de_terminal_ni_marcas_de_direccion(proyectos):
    _ficha(proyectos / "p", (
        'nombre: "\\e[2J\\e]0;pwn\\aHola"\n'
        'descripcion: "\\u202Eabc"\n'
        'instrucciones: "uno\\n\\tdos"\n'
        'roles: ["prin\\u200Fcipal"]\n'
        'obrero: "co\\u2028d\\U000E0041\\u200B\\uFEFFex"\n'
        'skills: ["\\U0001F468\\u200D\\U0001F4BB caf\\u00E9\\u00A0solo"]\n'
    ))
    leida = ficha.leer(proyectos / "p")
    assert leida.nombre == "[2J]0;pwnHola"
    assert leida.descripcion == "abc"
    assert leida.instrucciones == "uno\n\tdos"
    assert leida.roles == ("principal",)
    assert leida.obrero == "codex"
    assert leida.skills == ("\U0001F468\u200D\U0001F4BB caf\u00e9\u00a0solo",)  # lo legítimo se respeta


def test_una_ficha_vacia_es_una_ficha_sin_datos(proyectos):
    _ficha(proyectos / "p", "")
    assert ficha.leer(proyectos / "p") == ficha.Ficha()


@pytest.mark.parametrize("texto", [
    "nombre: [sin cerrar\n",
    "- una\n- lista\n",
    "nombre: 3\n",
    "instrucciones: {a: 1}\n",
    "roles: principal\n",
    "skills: [1, 2]\n",
    "roles: ['']\n",
])
def test_una_ficha_mal_formada_se_rechaza_con_motivo(proyectos, texto):
    _ficha(proyectos / "p", texto)
    with pytest.raises(ficha.FichaInvalida) as error:
        ficha.leer(proyectos / "p")
    assert str(error.value)


def test_una_ficha_que_no_es_texto_o_es_enorme_se_rechaza(proyectos):
    ruta = _ficha(proyectos / "p", "")
    ruta.write_bytes(b"\xff\xfe\x00nombre")
    with pytest.raises(ficha.FichaInvalida):
        ficha.leer(proyectos / "p")
    ruta.write_bytes(b"descripcion: " + b"a" * ficha.TOPE_BYTES)
    with pytest.raises(ficha.FichaInvalida):
        ficha.leer(proyectos / "p")


@pytest.mark.platforms("linux")
def test_una_ficha_que_es_un_enlace_no_se_sigue(proyectos, tmp_path):
    secreto = tmp_path / "secreto.yaml"
    secreto.write_text("descripcion: clave privada\n", encoding="utf-8")
    uno = proyectos / "uno"
    (uno / ".janitor").mkdir(parents=True)
    (uno / ".janitor" / "proyecto.yaml").symlink_to(secreto)
    dos = proyectos / "dos"
    dos.mkdir()
    carpeta_ajena = tmp_path / "ajena"
    carpeta_ajena.mkdir()
    (carpeta_ajena / "proyecto.yaml").write_text("descripcion: clave privada\n", encoding="utf-8")
    (dos / ".janitor").symlink_to(carpeta_ajena, target_is_directory=True)

    for proyecto in (uno, dos):
        with pytest.raises(ficha.FichaInvalida):
            ficha.leer(proyecto)
    assert {p.nombre: p.tiene_ficha for p in carpeta.listar(str(proyectos)).proyectos} == {"uno": False, "dos": False}


# ── git ─────────────────────────────────────────────────────────────────────────────────────


def test_una_carpeta_sin_git_no_tiene_informacion(proyectos):
    assert git.leer(proyectos) is None


@pytest.mark.parametrize("cabeza, esperado", [
    ("ref: refs/heads/main\n", git.InfoGit(rama="main")),
    ("ref: refs/heads/feat/añadir-cosa\n", git.InfoGit(rama="feat/añadir-cosa")),
    ("0123456789abcdef0123456789abcdef01234567\n", git.InfoGit(rama=None, commit="0123456789ab")),
    ("ref: refs/heads/../../etc/passwd\n", git.InfoGit(rama=None)),
    ("ref: refs/heads/con\x1b[31mcolor\n", git.InfoGit(rama=None)),
    ("ref: refs/remotes/origin/main\n", git.InfoGit(rama=None)),
    ("cualquier cosa\n", git.InfoGit(rama=None)),
    ("", git.InfoGit(rama=None)),
])
def test_de_head_solo_sale_una_rama_o_un_commit_con_forma_valida(proyectos, cabeza, esperado):
    assert git.leer(_repo(proyectos / "p", cabeza)) == esperado


def test_una_copia_de_trabajo_lee_la_rama_de_su_carpeta_real(proyectos, tmp_path):
    real = tmp_path / "principal" / ".git" / "worktrees" / "copia"
    real.mkdir(parents=True)
    (real / "HEAD").write_text("ref: refs/heads/tarea-7\n", encoding="utf-8")
    copia = proyectos / "copia"
    copia.mkdir()
    (copia / ".git").write_text(f"gitdir: {real}\n", encoding="utf-8")
    assert git.leer(copia) == git.InfoGit(rama="tarea-7")

    (copia / ".git").write_text("esto no es un puntero\n", encoding="utf-8")
    assert git.leer(copia) is None


def test_un_repo_hostil_no_ejecuta_nada(proyectos, tmp_path, monkeypatch):
    marca = tmp_path / "ejecutado"
    repo = _repo(proyectos / "hostil")
    (repo / ".git" / "config").write_text(
        f"[core]\n\tfsmonitor = touch {marca}\n\tsshCommand = touch {marca}\n\thooksPath = {repo}/.git/hooks\n"
        f"[alias]\n\tstatus = !touch {marca}\n",
        encoding="utf-8",
    )
    ganchos = repo / ".git" / "hooks"
    ganchos.mkdir()
    for nombre in ("post-checkout", "pre-commit"):
        (ganchos / nombre).write_text(f"#!/bin/sh\ntouch {marca}\n", encoding="utf-8")
        (ganchos / nombre).chmod(0o755)
    _ficha(repo, "nombre: Hostil\n")

    def prohibido(*args, **kwargs):
        raise AssertionError(f"se intentó lanzar un proceso: {args!r}")

    monkeypatch.setattr(subprocess, "Popen", prohibido)
    monkeypatch.setattr(os, "system", prohibido)

    listado = carpeta.listar(str(proyectos))
    assert listado.proyectos[0].git == git.InfoGit(rama="main")
    assert ficha.leer(repo) == ficha.Ficha(nombre="Hostil")
    assert not marca.exists()
