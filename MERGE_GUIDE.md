# Guía de Merge Upstream para Janitor

Janitor es un **fork delgado** de [`NousResearch/hermes-agent`](https://github.com/NousResearch/hermes-agent):
el core de Hermes se mantiene casi idéntico a upstream y todo lo propio de
Janitor vive en zonas exclusivas del fork que un merge nunca toca. Esta guía
describe cómo traer una release nueva de upstream. Lo que antes eran
checklists con `grep` ahora es un solo script:

```bash
scripts/janitor-sync-verify.sh            # gate completo post-merge
scripts/janitor-sync-verify.sh --help     # opciones (--base, --skip-tui, --skip-desktop)
```

Desde Hermes v1.0 no hay `.venv`: el script usa el intérprete de pruebas que
exporta la acción `.github/actions/setup-pm` en CI (`HERMES_PYTHON`) y, fuera de
CI, se relanza solo dentro de `scripts/run-in-hermes-env`. Ese lanzador prepara el
entorno de desarrollo de upstream en el `HOME` que reciba: en un equipo con un
Hermes o un Janitor de verdad, dale un `HOME` y un `HERMES_HOME` aislados en la
misma línea, delante del lanzador.

---

## 1. Dónde vive Janitor

| Zona | Contenido | Merge |
|------|-----------|-------|
| `janitor/` | Lanzador (`janitor/cli.py`), update (`update_core.py` y sus pasos en `update_child.py`), canal `stable` (`release_channel.py`), versión, tips, migraciones de `~/.janitor`, plugin, plugin de la app, servicios, catálogo de skills, obreros, inventario `overlay.yaml` | fork-only |
| `janitor/skills/{core,system,projects,research,services,integrations}/` | Skills Janitor, leídas en su sitio: `janitor.catalog` escribe en `skills.external_dirs` una ruta por skill elegida | fork-only |
| `assets/janitor/` | Config, SOUL, skin `sentry-janitor`, assets de Telegram | fork-only |
| `apps/desktop-janitor/` | Overlay de build del desktop (appId, nombre, iconos) | fork-only |
| `tests/janitor/` | Toda la suite Janitor | fork-only |
| Touchpoints | Ediciones mínimas en archivos upstream (versión, banner, …) | ver `janitor/overlay.yaml` |

`janitor/overlay.yaml` es la fuente de verdad: cada divergencia respecto a
upstream es un `fork_path` o un touchpoint declarado (con `why`, cómo se
verifica y cómo resolver un conflicto: `merge: ours` o `merge: reapply`).
`python -m janitor.overlay check` falla ante cualquier divergencia no
declarada, así que un merge ya no puede dejar código zombie en silencio.

**Regla de oro (directiva #1): zero-renaming.** Nunca buscar-y-reemplazar
`hermes` en el core.

---

## 2. Flujo automático

`.github/workflows/upstream-sync.yml` (semanal o manual; el disparo semanal se
pausa mientras dura el salto a v1.0.4, tarea F10-01, y se reactiva con F10-60):

1. Trae las etiquetas de upstream a su propio espacio (`refs/upstream-tags/*`,
   para que no choquen con las `v…` del fork) y elige la release estable más
   reciente con `scripts/janitor-upstream-target.sh`: solo `vMAYOR.MENOR.PARCHE`
   en orden numérico, sin las antiguas de fecha (`v2026.*`), `rc` ni `+canary`.
   Nunca `upstream/main`. Si `main` ya la contiene, no hace nada.
2. `git merge <tag>` en una rama `upstream-sync-<tag>`. Los conflictos bajo
   `.github/` se resuelven solos con el lado del fork (un workflow de upstream
   que el fork no conserva se borra); la lista sale en el cuerpo del PR. Si queda
   algún conflicto fuera de `.github/`, abre un issue con la lista y se detiene.
3. Poda los workflows de upstream (conserva `tests.yml`, `janitor-ci.yml`,
   `upstream-sync.yml`, `janitor-desktop-release.yml`).
4. Actualiza `upstream.base` en `janitor/overlay.yaml` al commit del tag.
5. Corre `scripts/janitor-sync-verify.sh --skip-tui --skip-desktop` y abre el PR
   con el resultado. Los gates del TUI y del overlay desktop corren en el CI del
   propio PR. El job que fusiona y verifica no tiene credenciales de escritura;
   otro job, con `PAT_WORKFLOW`, solo empuja la rama y abre el PR o el issue.

Al mergear el PR (mensaje `chore(sync):` o rama `upstream-sync-*`), los jobs
`e2e` (la suite `tests/e2e/` de upstream) y `upstream-sync-verify` de
`tests.yml` corren; ninguno corre en los PRs. Para verlos antes del merge,
lanzar el workflow **Tests** a mano sobre la rama del sync. `upstream-sync-verify`
corre la suite completa de upstream,
salvo `tests/ci/` (asserta sobre los workflows que se podan en el paso 3) y
los tests listados en `deselect=(...)` dentro del job. Esa lista es solo para
tests que fallan por diseño del fork, no por un bug: hoy, los de
descubrimiento de plugins que esperan un venv sin entry points y ven el plugin
`janitor` de `pyproject.toml`. Upstream ya los corre en su CI. Un fallo
causado por código Janitor se arregla en el fork. Un fallo que también ocurre
en upstream puro no se deselecciona ni se parchea: es de upstream y queda
visible hasta que un sync posterior lo traiga resuelto.

`tests.yml` es del fork, pero sus jobs `upstream-sync-verify` y `e2e` copian
la instalación de los jobs `test` y `e2e` del `tests.yml` de upstream. Desde
v1.0 todos preparan Python y dependencias con la acción de upstream
`.github/actions/setup-pm` (versiones fijadas en `pm/lock.json`). En cada sync,
comparar sus entradas (`extras`, `packages`, `test-environment`) y los pasos de
pnpm/TUI con los de upstream y portar los cambios: un extra que falta hace fallar
tests que no pueden instalar SDKs a mitad de corrida
(`HERMES_DISABLE_LAZY_INSTALLS`). Lo mismo para `os-compat` de `janitor-ci.yml`
frente a `tests-os.yml`.

---

## 3. Flujo manual (con conflictos)

```bash
git remote add upstream https://github.com/NousResearch/hermes-agent.git 2>/dev/null || true
git fetch --no-tags upstream '+refs/tags/*:refs/upstream-tags/*'
TAG=$(scripts/janitor-upstream-target.sh --tags-ref refs/upstream-tags --branch origin/main)   # p. ej. v0.23.4
git checkout -b upstream-sync-$TAG origin/main
git merge refs/upstream-tags/$TAG --no-edit   # 3-way; prohibido -X theirs / -X ours global
```

Antes de fusionar, medir sin tocar el árbol: `git merge-tree --write-tree
origin/main refs/upstream-tags/$TAG` da la lista de conflictos, y
`node apps/desktop-janitor/scripts/build.mjs --check` sobre una copia temporal con
el `apps/desktop` del tag da los parches de marca que se rompen.

Resolución por archivo:

- **Touchpoints** (`janitor/overlay.yaml`): `merge: reapply` toma upstream y
  vuelve a aplicar lo descrito en `why`, **también en los archivos que git fusionó
  sin conflicto**; antes de re-aplicar, comprobar si upstream ya cubre el caso: un
  touchpoint que sobra se retira del inventario. `merge: ours` conserva la versión
  del fork solo en los documentos que el fork reescribe enteros (`README.md`,
  `README.es.md`, `CHANGELOG.md`, `MERGE_GUIDE.md`, plantillas de GitHub). En
  `.gitignore` y `AGENTS.md`, que upstream también cambia, hace falta fusión a tres
  bandas: en `AGENTS.md`, la parte del fork (por encima de
  `# Hermes Agent - Development Guide`) es del fork y lo de debajo debe quedar
  idéntico al `AGENTS.md` del tag. Esa parte del fork es solo un resumen
  normativo: el texto completo y vinculante de las directivas está en
  `docs/janitor/directivas.md` (zona del fork); un cambio de directiva se hace
  allí y se refleja en el resumen.
- **Workflows**: los de upstream se borran; los cuatro de Janitor se conservan.
- **Archivos upstream que el fork no declara**: siempre la versión de upstream.
- **Tests upstream que asertan el banner** (directiva #12): cambiar
  `Hermes Agent` por `THE JANITOR` con un comentario que apunte a la directiva.

Después del merge:

```bash
sed -i "s|^  base: .*|  base: $(git rev-parse refs/upstream-tags/$TAG^{commit})|" janitor/overlay.yaml
scripts/janitor-sync-verify.sh
```

Desde v1.0 upstream trae `lefthook.yml`: sus hooks exigen el entorno de
desarrollo de Hermes. Durante el salto a v1.0.4 los commits van sin hooks por
decisión del dueño (2026-12-14) hasta que la capa Janitor pase el lint de upstream
(F10-21); el lint se corre a mano sobre lo tocado.

### Lo que enseñó el salto a v1.0.4 (2026-12-14 y 2026-12-15)

Un salto de 20 releases (`v2026.9.24` → `v1.0.4`), hecho a mano porque el bot
paraba en los conflictos. Plan: `docs/janitor/plans/sincronizacion-upstream-v1.md`.

Lo que funcionó:

- **Merge mecánico primero, trabajo después.** El commit de merge solo resolvió
  según el inventario (27 archivos `reapply` con la versión de upstream, los `ours`
  con la del fork, 57 archivos de `.github/` podados) y dejó la rama rota a
  propósito; cada touchpoint se re-aplicó después en su propia tarea, con alcances
  de archivos que no se pisan.
- **Preguntar a cada touchpoint si sigue haciendo falta.** Se retiraron cinco:
  `update-channel` (la sonda de v1.0 sigue la rama sacada), `mcp-dashboard-endpoints`
  (sin consumidores; decisión del dueño), `update-single-flight` (el flujo nuevo de
  `janitor update` no lo necesita), `tui-test-timeout` y `web-typecheck` (upstream
  ya los cubre). Entró uno: `dashboard-update-janitor`.
- **Medir antes y repetir las medidas contra el objetivo final**: conflictos con
  `git merge-tree`, parches de marca con `build.mjs --check` y los imports de
  módulos de upstream que hace la capa Janitor (en v1.0.4 faltaban 5 módulos y 12
  nombres).

Lo que falló o costó:

- **`merge: ours` no basta en archivos que upstream también cambia.** Resolver
  `.gitignore` y `AGENTS.md` con la versión entera del fork perdió cambios de
  upstream (`install-stamp.json`, los bloqueos de actualización y los lockfiles de
  npm dejaron de ignorarse; la guía de upstream dentro de `AGENTS.md` quedó
  antigua). Se rehízo a tres bandas en un commit aparte.
- **Un touchpoint que upstream reescribe no se re-aplica: se rediseña.**
  `scripts/install.sh` y `scripts/install.ps1` pasaron a ser capas finas sobre el
  instalador `pm`, y `janitor update` se rehízo entero (directiva #13).
- **Pruebas que dejan de correr sin fallar.** El marcador `linux_only` ya no
  existe upstream y 42 de 73 archivos de `tests/janitor/` quedaron sin ejecutar
  hasta pasarlos a `@pytest.mark.platforms("linux")`. Un `hermes_agent.egg-info`
  viejo e ignorado en un checkout local hacía pasar allí pruebas de descubrimiento
  del plugin que fallan en CI.
- **El bot semanal** se detiene en conflictos de touchpoints `merge: ours`
  (`README.md`, `README.es.md`, `.gitignore`) y en cuanto upstream publica más de
  una release por semana; propuestas en el plan (F10-60, F10-61).
- **El lanzador del entorno de desarrollo sin `HOME` aislado** montó el entorno
  de upstream en el `~/.hermes` real del equipo una vez: el `HOME` aislado va
  siempre en la misma línea, delante de `scripts/run-in-hermes-env`.

---

## 4. Qué verifica `janitor-sync-verify.sh`

| Paso | Falla cuando… | Arreglo |
|------|---------------|---------|
| Marcadores de conflicto | quedan `<<<<<<<` / `>>>>>>>` en archivos que difieren de upstream | resolver |
| `python -m janitor.overlay check` | un archivo difiere de upstream sin estar declarado | volver a upstream, o declararlo como touchpoint con su `why` |
| `tests/janitor/` | contrato de touchpoints (versión `+janitor.N`, banner, packaging, textos en español del backend y del motor, botón de actualizar del panel web, instaladores y actualizadores de la app), firmas de monkey-patch y llamadas por nombre del flujo de actualización a funciones de upstream (#14), definiciones duplicadas (#15), migración de layout de `~/.janitor`, plugin, servicios, skills, skin | actualizar el código Janitor, **nunca** debilitar el test |
| Overlay desktop | un asset destino ya no existe upstream, o el `productName` empaquetado deja de coincidir (rompería el `userData` de los usuarios) | ajustar `apps/desktop-janitor/` |
| Parches de marca (`node apps/desktop-janitor/scripts/build.mjs --check`, directiva #17) | upstream movió o cambió el texto ancla de un parche en `apps/desktop/` (la salida nombra el parche con `FAIL <id>`), o un archivo parcheado deja de transpilar | rehacer el ancla de ese parche en `apps/desktop-janitor/brand/`; nunca editar `apps/desktop/`. Sin `node_modules` los `.tsx` no se transpilan (`skip transpile`); el job `desktop-overlay` de `janitor-ci.yml` sí los cubre |
| `tests/janitor/` → touchpoint `desktop-update-posix` | upstream cambió `scripts/desktop-update/posix.sh` y la actualización desde la app vuelve a llamar a `hermes update` | re-aplicar el bloque `# JANITOR:` tras la elección de `UPDATE_INVOKE` (directiva #13) |
| TUI (`pnpm run build:ink`, `pnpm run build` + `pnpm test` en `ui-tui`, directiva #7) | el hook de branding del skin o el TUI no compila | re-aplicar el touchpoint `tui-branding-hook` |

**Directiva #14.** Si upstream añade parámetros a una función que
`janitor/cli.py` o el plugin monkey-patchean, actualizar la firma del wrapper; si
cambia la firma de una función que `janitor/update_core.py`,
`janitor/update_child.py` o `janitor/seed.py` llaman por nombre, adaptar esa
llamada.

**Directiva #15.** Si fork y upstream añadieron el mismo método o función,
conservar la definición correcta (normalmente la del fork) y borrar la otra.

---

## 5. Usuarios existentes

`janitor update` trae el código nuevo, y ese código nuevo lleva `~/.janitor` al
layout vigente (`~/.janitor/.layout_version`, hoy v3: las claves de la semilla de
v1.0.4 en cada `config.yaml`, sin pisar las presentes) en su paso `finish` o, si
quedó pendiente, en el siguiente arranque de `janitor`; a mano,
`scripts/migrate-janitor-layout-v3.sh --dry-run`. Las instalaciones de la app
anteriores al salto (`0.21.5-janitor.N`) cruzan reinstalando sobre el mismo home
(decisión D3, pendiente de F10-33 y de la versión de corte de F10-35). Las
instalaciones antiguas por terminal
(`~/.janitor/janitor-core`) no se migran: se desinstalan
(`docs/janitor/desinstalar-instalacion-antigua.md`). Cada reestructuración
nueva añade una migración en `janitor/migrations/` (directiva #10).

---

## 6. Troubleshooting

- **El TUI no compila tras el merge**: recompilar `@hermes/ink` primero
  (`pnpm --dir ui-tui run build:ink`), luego `pnpm --dir ui-tui run build`.
- **Vitest: `Cannot find module ./dist/entry-exports.js`**: falta el build de
  `hermes-ink` (`pnpm run build:ink` en `ui-tui`).
- **`overlay check` lista cientos de archivos**: `upstream.base` sigue
  apuntando a la release anterior; actualizarlo al tag mergeado.
