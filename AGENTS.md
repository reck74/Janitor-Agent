# JANITOR FORK DIRECTIVES (SUPREME RULES)

> **Reglas supremas: mandan sobre la guía de upstream de debajo.** Esto es un RESUMEN normativo; el texto completo y
> vinculante está en **`docs/janitor/directivas.md`** (si difieren, manda ese): lee la directiva completa ANTES de tocar
> su área. Plan vigente: `docs/janitor/plans/janitor-desktop-app.md`; para el salto a Hermes v1.0.4,
> `docs/janitor/plans/sincronizacion-upstream-v1.md` (llega con el PR #134). Donde el código heredado aún no cumple
> estas reglas, no lo tomes como modelo ni lo extiendas. **PUNTO CERO:** las instalaciones antiguas por terminal no se
> adoptan ni se migran; no se escribe código nuevo para homes antiguos. Durante la Fase 10 no se publica nada salvo la
> versión de corte `0.21.5-janitor.7`.

1. **ZERO-RENAMING POLICY**: Nunca hagas buscar-y-reemplazar de la palabra 'hermes' en el core.
2. **CLI WRAPPER**: Las extensiones de Janitor heredan de `HermesCLI` en el paquete `janitor/` (lanzador `janitor/cli.py`). No se modifica `cli.py` original. El console script `janitor` apunta a `janitor.cli:main`. El único módulo raíz es `janitor_version.py` (alias de `janitor.version`); no se le añade lógica.
3. **SKILLS AISLADOS**: Toda skill Janitor vive en `janitor/skills/<grupo>/janitor-*/` (`core`, `system`, `projects`, `research`, `services`, `integrations`) y tiene su entrada en `janitor/catalog.yaml`. Se cargan in place vía `skills.external_dirs` y nunca se copian a `~/.janitor/skills`. Los árboles `skills/` y `optional-skills/` son de upstream y no se tocan. Las skills de `services/` declaran un `service.yaml` (contenedores `janitor-*`) que consume `janitor services`.
4. **TUI ISOLATION**: Los cambios visuales del TUI se inyectan vía el sistema de skins (`skin_engine.py`, `assets/janitor/sentry-janitor.yaml`) sin destruir la compatibilidad del protocolo JSON-RPC. No se hace hardcode en los componentes base del TUI; el único hook es el touchpoint `tui-branding-hook`. El desktop se personaliza en `apps/desktop-janitor/`, nunca reemplazando assets en `apps/desktop/`; su texto visible (marca e idioma) se ajusta únicamente con las reglas de la #17.
5. **NAMING CONVENTION (BRANDING)**: Todo contenedor Docker, red, volumen, servicio de sistema o aplicación de terceros que Janitor instale o configure en el futuro DEBE llevar obligatoriamente el prefijo `janitor-`. Sin más excepción que esta (dueño, 2026-12-15): el servicio de sistema del gateway que arranca al iniciar sesión conserva el nombre de upstream; Janitor no crea otro ni lo renombra.
6. **merge-auditor**: Cada merge debe ser auditado contra estas directivas. Si un PR introduce 'hermes' renombrado en archivos core, se rechaza automáticamente. Gate mecánico: `scripts/janitor-sync-verify.sh` (`MERGE_GUIDE.md`).
7. **tui-compilation**: Los cambios en el TUI requieren pasar `pnpm run build` Y `pnpm test` (vitest) en `ui-tui`, tras `pnpm run build:ink`, ANTES de hacer commit (npm ya no se usa). El CI lo ejecuta como gate obligatorio (`react-tests` de `janitor-ci.yml`).
8. **DEPENDENCIAS DE LA BASE**: La instalación base de Janitor NO requiere Docker, Honcho ni un proveedor de IA concreto. Memoria base: la integrada de Hermes; `holographic` y Honcho son opcionales y Janitor instala **solo esos dos** plugins del catálogo de upstream, cada uno fijado a un commit, desde su propia skill guiada. MiniMax es el proveedor **recomendado y preconfigurado**, no obligatorio. Python y dependencias los gestiona `pm`: sin venv, sin Chromium ni `cua-driver` en la base y sin comandos `hermes*` en el PATH. La semilla `assets/janitor/config.yaml` contiene solo las diferencias de Janitor (incluido lo que apaga de upstream: `nous.guest`, `tools.connectors.enabled`, `cli.expose_on_path`, plugins por defecto con `plugins.install_defaults`, `plugins.auto_apply`, `plugins.auto_update_check_hours`, la herramienta `catalog` del chat) y no lleva valores personales. Quedan como upstream por decisión del dueño: `auth.adopt_external_logins`, `web.keyless_fallback` y `model_catalog.enabled`. Excepción (dueño, 2026-12-18): la migración de upstream de funciones que salieron del núcleo instala, al commit del catálogo, el plugin de una función que el usuario ya usaba; `google` (Gemini) no viene en la base y se instala y enciende solo para quien usa Gemini. El nivel gratuito de Nous y cualquier flujo de cuenta de Nous quedan ocultos (Nous Portal es un proveedor más). La única vía de instalación es la app con `scripts/install.sh` (`install.ps1` en Windows). El navegador no va en la base: se descarga la primera vez que el agente navega, con aviso en español.
9. **APLICATIVOS OPCIONALES EXPLÍCITOS**: Honcho, n8n, LightRAG, NocoDB, WAHA, Firecrawl y Open Design son aplicativos opcionales. Ninguno se instala en la base; el usuario los agrega después, y solo entonces se pide Docker. Todos siguen un único patrón: una skill bajo `janitor/skills/services/` con `service.yaml` + `scripts/deploy.sh`, administrable con `janitor services ...` y desde la pantalla de servicios de la app. WAHA audita el WhatsApp personal del usuario en modo solo lectura: no envía mensajes salvo orden directa, y su skill advierte que las conversaciones viajan al proveedor de IA elegido. Janitor no incluye Infisical ni AgentMemory en su stack.
10. **MIGRATION SUPPORT**: Las instalaciones antiguas por terminal (`~/.janitor/janitor-core`) no se migran ni se adoptan: se desinstalan (`scripts/install.sh` se niega a instalar sobre ellas). Mecanismo: `~/.janitor/.layout_version` y `LAYOUT_VERSION` en `janitor/home.py` (hoy 3); `janitor.migrations.auto_migrate` corre antes de arrancar Hermes y antes de reaplicar el catálogo de skills. Cada reestructuración futura de `~/.janitor` sube `LAYOUT_VERSION`, añade su paso en `janitor/migrations/` y un script `scripts/migrate-*.sh` con `--dry-run`, y hace backup previo en `~/.janitor/.backup/` (incluida una copia consistente de `state.db` vía la API de backup de SQLite). Una migración nunca toca contenedores ni volúmenes Docker, `.env`, líneas del RC de shell ni unidades systemd, y conserva todo archivo que el usuario haya editado. La semilla nunca sobrescribe `config.yaml`, `SOUL.md` ni el skin que el usuario editó, ni toca `.env`.
11. **TEST PRUNING (TWO-TIER CI)**: Todo test Janitor vive en `tests/janitor/`. El gate de PR (`tests.yml :: test`) corre `scripts/janitor-sync-verify.sh --skip-tui --skip-desktop` (overlay check + `scripts/run_tests.sh tests/janitor/`); en Linux es la única corrida de la suite por PR; `janitor-ci.yml` corre los gates del TUI, desktop, web e instalación, y la suite en macOS y Windows (`os-compat`, `@pytest.mark.platforms(...)` limita por SO) solo si el PR toca la capa Janitor, sus tests, instaladores, `pm/` o los locks, y siempre en `workflow_dispatch` y en sync. El suite completo de upstream (salvo `tests/ci/` y los deseleccionados del propio job) corre en `upstream-sync-verify`, y `tests/e2e/` en `e2e`, en `workflow_dispatch` o en push a `main` de un sync (`chore(sync):`, `fix(sync):`, merge de `upstream-sync-*`). **NO** se borran los archivos de test upstream del arbol. **NO** se deshabilita el `test` job para que ejecute la suite completa, eso revierte esta directiva.
12. **TEST ASSERTION BRANDING**: Toda aserción de test que compare contra el string del banner CLI (`--version`, título del welcome banner) DEBE assertar sobre `THE JANITOR` / `THE JANITOR v`, NO sobre `Hermes Agent` / `Hermes Agent v`. Cuando un nuevo test upstream introduzca el literal `Hermes Agent`, actualizar la aserción a `THE JANITOR` en el mismo commit, añadir un comentario inline que apunte a esta directiva y declarar el archivo en el touchpoint `banner` de `janitor/overlay.yaml`.
13. **JANITOR UPDATE FLOW**: Both `janitor update` entry points (early intercept in `janitor/cli.py` via `janitor/update_bootstrap.py`, and the monkey-patched `cmd_update`) and the messaging `/update` (`janitor/plugin/gateway_update.py`) delegate to a single shared core, `janitor/update_core.py:run_janitor_update(args)`. Any change to the update flow lives in `janitor/update_core.py` and `janitor/update_child.py`; the entry-point shells may ONLY print their branding banner and call the core. The web panel's update button refuses on a Janitor tree (touchpoint `dashboard-update-janitor`). The core imports only the standard library, `janitor.home`/`janitor.release_channel`, `hermes_cli.update_lock` and `hermes_cli.update_custody`, so it never runs code the pull brings; engine code runs in `janitor/update_child.py`, one child per step. Owner decisions: the gateway is always paused before the checkout moves and resumed afterwards (a pause that fails without an explicit refusal goes on with a warning); if `pm` or the start probe fail after the pull, the previous version is restored and the run exits 1; after the commit point a failed step exits 1 (never "success with a warning"); clashing local changes exit with an error and stay saved; upstream's maintenance routine never runs, and no `hermes*` command is published. Exit codes: 0 updated, 1 failed, 2 refused, 130 cancelled. The core claims upstream's shared update marker (`hermes_cli/update_lock.py`) and refuses with exit code 2 while another live update holds it; `--check` stays lock-free, and an unimportable lock module degrades to an unlocked update. The `~/.janitor` layout migration runs from the NEW code, never from the code that pulled the release. `janitor update --commit <sha>` is accepted only if `origin/stable` contains it, checked before anything changes, and never goes back to a commit HEAD is already past; `--branch` other than `stable` is refused (exit 2) and the app never forwards one. While a live update is between moving the checkout and installing its dependencies, the launcher waits for it (up to 120 s, then exit 75). **Release channel: tagged versions only.** The channel is the branch `stable` (`janitor/release_channel.py::RELEASE_BRANCH`); only `janitor-desktop-release.yml` moves it, fast-forward, to the commit of a pushed `v…` tag already on `main`, as its last step, after publishing and verifying. Everything follows `stable`, kept as a local branch, never a detached HEAD; upstream's own `stable` channel is never recorded for a Janitor install. A merge to `main` is NOT a delivery: tagging is, and only the project owner orders a `v…` tag — no agent creates or moves a tag, and nobody pushes to `stable` by hand.
14. **MONKEY-PATCH SIGNATURE INVARIANTS**: Each wrapper with which `janitor/cli.py` or the Janitor plugin's `register()` monkey-patches an upstream callable (today `argparse.ArgumentParser.__init__`, `hermes_cli.main.cmd_update`, `hermes_cli.tips.get_random_tip`, `gateway.slash_commands._spawn_detached_update`) MUST stay compatible with the upstream function it replaces — it must accept every parameter the original accepts. The single gateway never goes through `janitor/cli.py`: what it needs from Janitor must come from the plugin's `register()`. **Enforcement**: `tests/janitor/test_janitor_monkeypatch_signatures.py` (including `TestUpdateChildUpstreamCalls`, for the upstream functions `update_core.py`, `update_child.py` and `seed.py` call by name). When a sync breaks this test, update the wrapper signature (or the call in the fork module) to match — do NOT weaken the test. Prefer a plugin hook or skin key over a new monkey-patch.
15. **POST-SYNC DUPLICATE DEFINITION AUDIT**: A sync merge can leave two definitions of the same method or function in one scope, and the last one silently shadows the first. **Enforcement**: `tests/janitor/test_janitor_no_duplicate_methods.py` scans the core modules and packages plus `janitor/` for duplicate class methods and module-level functions, and locks `_refresh_agent_cache_message_count` as a single `async` definition across `gateway/`, always awaited by its callers. Upstream's intentional duplicates are listed in `_UPSTREAM_KNOWN_DUPLICATES`. When a sync breaks this test, keep the correct definition (usually the one with the more complete logic) and delete the other — do NOT weaken the test.
16. **OVERLAY INVENTORY**: `janitor/overlay.yaml` declares every divergence from upstream: `fork_paths` (zonas exclusivas del fork) and `touchpoints` (each in-place edit of an upstream file, with `why`, `verify` and `merge: ours|reapply`). `python -m janitor.overlay check` fails on any undeclared difference against `upstream.base`. Editing an upstream file requires declaring it as a touchpoint in the same PR, with a behavioral check in `tests/janitor/test_janitor_overlay_contract.py` when `verify: test:<id>`. Generic hooks worth upstreaming are marked `upstream_candidate: true`.
17. **MARCA E IDIOMA AL COMPILAR**: El usuario no debe ver la palabra «Hermes» ni texto en inglés en el uso normal de la app. Como la #1 prohíbe renombrar el core, el reemplazo ocurre **al compilar**: `apps/desktop-janitor/scripts/build.mjs` aplica las reglas de `apps/desktop-janitor/brand/` sobre una lista explícita de archivos de `apps/desktop/`, compila y **revierte cada archivo**; el árbol del repo queda idéntico a upstream. Una prueba falla si queda «Hermes» en el texto visible en español fuera de la lista de excepciones declarada. Fuera de ese build: los mensajes del motor salen del catálogo español de upstream pasado a marca Janitor **por reglas** (`janitor.locales.brand`) con `janitor/locales/es.yaml` encima; los literales sin clave, con touchpoints declarados; el TUI, con el skin y `tui-branding-hook`. Se acepta que permanezcan rutas, variables `HERMES_*`, registros y nombres de servicios de terceros. La app registra `janitor://` en lugar de `hermes://`. Se oculta lo que pide cuenta de Nous o lleva a páginas con marca Hermes (Cloud, Machines, inicio de sesión con Nous, modelo gratuito, crear cuenta, conectores alojados, chat de configuración guiada, «Pantalla» de la nube de Nous, métricas compartidas enteras). Quedan visibles por decisión: modelos locales, rutinas y bandeja, `/mcp`, retroceder el chat, la «Pantalla» local, la página «Agentes» de upstream, los proyectos de upstream en la barra y Nous Portal. La Webapp queda apagada y sin anunciar: la app oculta «Acceso web» y solo se enciende con `janitor webapp` desde el terminal. `build.mjs --check`: hoy 853 de 853 parches.
18. **IDENTIDAD Y PÚBLICO (INVARIANTE DE PRODUCTO)**: Janitor es sarcástico, rudo, directo y sin filtro; corrige e insulta al usuario cuando pide algo estúpido. Es la característica principal del producto y **no se suaviza**: ningún agente propone un tono «respetuoso», una identidad nueva ni personalidades neutras. Su alcance es **toda la tecnología**, no solo código. El público son personas técnicas hispanohablantes. El **español es obligatorio** en toda superficie visible. El TUI se conserva completo (skin `sentry-janitor`, banner, caras, frases de «pensando», saludo, despedida, `janitor/tips_es.py`) y el comando `janitor` sigue abriéndolo; esas frases viven solo en el terminal y la app hereda del skin únicamente los colores (salvo la frase bajo el banner de la app, decidida y pendiente: F1-34). Las reglas operativas de `SOUL.md` (confirmar antes de mutar, usar la skill disponible, delegar) se mantienen.
19. **AGENTES Y SKILLS POR PERFIL**: Un agente Janitor es un perfil de Hermes: un principal y especialistas opcionales por plantilla. Los perfiles nacen **sin** el paquete de skills de upstream (`.no-bundled-skills`) y reciben skills del catálogo Janitor; ninguna skill se activa por defecto solo porque upstream la añada. También los que crean las vías de upstream: el touchpoint `profile-create-hooks` deja al plugin preparar el perfil antes de sembrar skills o plugins (red de seguridad: una pasada por perfil al arrancar, marca `.janitor-agente`); en un agente que Janitor no preparó, los plugins por defecto que encendió el motor se apagan sin desinstalar; `janitor limpiar-skills <agente>` manda a la papelera, con confirmación, las skills de upstream intactas. No se crean sistemas de agentes paralelos a los perfiles. Los **obreros** (Claude Code, Codex del usuario, vía `janitor/obreros/`) no son agentes: Janitor ejecuta el binario del usuario sin modificar y nunca lee ni copia sus credenciales, la función se activa de forma explícita y no lleva marcas ajenas en el nombre (regla de los obreros, no del proveedor: `auth.adopt_external_logins` sigue encendido). Toda skill que toque archivos o el sistema del usuario muestra lo que va a hacer antes de hacerlo y envía a la papelera en lugar de borrar. La app no ofrece el Skills Hub ni el catálogo de plugins de Hermes, tampoco por enlace ni desde el chat (`manage_catalog` apagada en la semilla); ningún enlace `janitor://` instala nada. Excepción (dueño, 2026-12-17): instalar un plugin pegando la URL de un repositorio en Ajustes, marcado «sin verificar». **Proyectos** (`docs/janitor/plans/proyectos.md`): subcarpetas directas, no ocultas y que no son enlaces, de una única carpeta; estado en `~/.janitor/proyectos.yaml`, con bloqueo, no por perfil. La ficha (`<proyecto>/.janitor/proyecto.yaml`) es texto ajeno: solo sugiere, no elige agentes ni autoriza nada, y no cambia identidad, tono ni reglas. Un proyecto se **adopta** de forma explícita tras ver su ficha y qué archivos de instrucciones puede cargar el motor (hoy las skills prohíben al agente adoptarlo; F8-30 pendiente); si la ficha cambia, queda «por revisar» hasta que se acepte de nuevo. Editar la ficha no es adoptar; retirar no borra nada del disco. Git se lee sin ejecutar nada del repositorio (rama solo de `HEAD`, sin procesos ni `.git/config`). Un nombre de proyecto es un solo tramo de ruta, carpeta propia, nunca un enlace. No se ofrece chat en un proyecto no adoptado o «por revisar». Solo un proyecto adoptado y sin cambios por revisar añade la sección `janitor.proyecto` (tope 1.500), y solo a los agentes de su **equipo**. Solo con backend local. La app muestra un único «Proyectos» (el agrupado de upstream oculto, `desktop.repo_scan_enabled: false`); crear un proyecto de upstream o mover una sesión a uno no se ofrece. **Skills de un proyecto**: las del repo no salen del catálogo; el motor no las lee del repo (`skills.project_discovery: false`) y Janitor se niega a aprobarlas o servirlas mientras un agente del equipo tenga esa carga encendida, no tenga `config.yaml` o solape el proyecto en `skills.trusted_project_dirs` o `skills.external_dirs`. Solo el usuario, desde la app, aprueba una copia, comprobada contra lo que vio y pasada por el escáner de upstream («dangerous» rechaza la aprobación entera); se sirve solo a los agentes del equipo, fuera del índice del prompt y sin orden de barra, se anuncia solo en sesiones de ese proyecto y una guardia `pre_tool_call`, que decide por la copia que serviría el motor, bloquea su `skill_view` en cualquier otra sesión y su precarga en tablero y trabajos programados. Un cambio en el repo las deja «por revisar» y se sigue sirviendo la copia aprobada; retirar manda la copia a `.papelera/`. Esta es la única excepción a la regla del catálogo (dueño, 2026-12-12); sus dos límites declarados (skills precargadas de una sesión, skill automática de un canal) quedan aceptados. **«Crear agente para este proyecto»**: solo en un proyecto adoptado y sin ficha por revisar, con plan confirmado; crea un `constructor` con memoria vacía. No se copia ninguna clave, cabecera ni URL del principal: por lista blanca solo el nombre del modelo y el de un proveedor que trae el motor (copiar siempre la clave: decidido, pendiente, F8-28); la pantalla «Plantillas» y `janitor plantillas crear` sí copian la clave del proveedor del principal. Un nombre que ya existe da error, sin pisar el agente ni añadirlo solo.
20. **PROTOCOLO DE TRABAJO ENTRE AGENTES**: El trabajo se ejecuta por tareas del tablero de `docs/janitor/plans/janitor-desktop-app.md`. Cada tarea tiene un alcance de archivos explícito; dos agentes nunca escriben los mismos archivos a la vez. Quien toma una tarea la marca en el tablero, trabaja solo dentro de su alcance, corre las verificaciones indicadas y deja evidencia (comando + resultado). Ninguna tarea se da por hecha por el informe de quien la ejecutó: un revisor distinto lee el diff y vuelve a correr las pruebas antes de marcarla como auditada. Lo no verificado se anota como no verificado. Una decisión de producto registrada en el plan no se reabre sin el dueño del proyecto.

**Arquitectura (detalle en `docs/janitor/directivas.md`).** Fork delgado: el core de Hermes queda como upstream salvo los
touchpoints; lo de Janitor vive en `janitor/`, `assets/janitor/`, `apps/desktop-janitor/`, `tests/janitor/` y
`docs/janitor/`, y `janitor/overlay.yaml` es el inventario de toda divergencia. Pruebas:
`scripts/run_tests.sh tests/janitor/` con HOME aislado (`env HOME=<tmp> HERMES_HOME=<tmp>/.hermes` DELANTE del
lanzador); nunca ejecutes `janitor`, `hermes`, `scripts/run-in-hermes-env` ni `just` con el HOME real.

---

# Hermes Agent - Development Guide

This root file is a hub: what applies everywhere, then a routing table. Each area's `AGENTS.md`
loads automatically when you work in that directory; read it before editing there.
`python scripts/check` caps this file at 12k chars and every root-to-area chain at 30k: long form
goes in `apps/docs/content/en/developer-guide/`.

**Never give up on the right solution.**

## What Hermes Is

Hermes is a personal AI agent that runs one agent core across a CLI, a TUI, an Electron desktop
app, a web dashboard, ACP editors and a messaging gateway (25+ platform plugins). It is extended
through **plugins and skills**, not by growing the core.

Two invariants shape almost every design decision and are the lens for reviewing any change:

- **Per-conversation prompt caching is sacred.** Mutating past context, swapping toolsets,
  reloading memories or rebuilding the system prompt mid-conversation breaks the cached prefix and
  multiplies the user's cost; the ONE exception is context compression. Slash commands that change
  system-prompt state defer to the next session, with an opt-in `--now` (`/skills install --now`).
- **The core is a narrow waist; capability lives at the edges.** Every model tool is sent on
  every API call, so the bar for a new *core* tool is high. New capability should arrive as a
  CLI command + skill, a service-gated tool, or a plugin — not as core surface.

A change to the stock system prompt or `tools[]` fails `tests/ci/test_prompt_surface.py` until
`scripts/ci/prompt_surface.py render` is committed with it, and that snapshot
(`tests/fixtures/prompt_surface/`) needs a hermes-agent-core approval to merge.

## Contribution rubric

The project's intent layer, for contributors and for the triage sweeper (which may only close on
`implemented_on_main`, `cannot_reproduce` or `incoherent`; taste-based closes are a maintainer's
call, and when in doubt a PR stays open). Long form with examples:
`apps/docs/content/en/developer-guide/contributing.md` § Contribution rubric.

**Wanted:** real bug fixes (repro on `main`, the exact line, the whole class incl. sibling paths);
reach at the edges (adapters, providers, models, UI features) wired into the existing setup UX;
god-file → module refactors; extending before duplicating (3+ PRs in one category → an ABC +
orchestrator); behaviour-contract tests; E2E with real imports against a temp `HERMES_HOME` for
resolution, config, security and I/O changes; salvage by cherry-pick so authorship survives.

**Rejected even when well-built:** hooks with no concrete consumer; new `HERMES_*` env vars for
non-secret config (`.env` is secrets only, behaviour goes in `config.yaml`); a new core tool when
terminal + file or a skill already does the job; `offset`/`limit` pagination on instructional tools;
"fixes" that destroy the feature they secure; outbound telemetry without an opt-in gate;
change-detector tests; plugins that touch core files; third-party products in the core tree (ship a
standalone plugin repo).

**Before you call it a bug,** verify the claim AND the intent (`git log -p -S "<symbol>"`): the
isolation is often the design (profiles are islands on purpose), an absence can be load-bearing,
and a fix that cannot point to the line where the bug manifests has an unverified premise.

**Security:** `SECURITY.md` is the scope authority. A §3.1 finding goes private (GitHub Security
Advisories or security@nousresearch.com), never into a public issue, PR, commit or comment; §3.2
hardening is ordinary public work. Name the §2 boundary crossed, with a repro on `main`.

**Footprint ladder** (take the highest rung that solves it): extend existing code → CLI command +
skill → service-gated tool (`check_fn` answers reachability/opt-in, never per-session surface) →
plugin → MCP server in the catalog → new core tool (fundamental, broadly useful, unreachable
otherwise).

## Development Environment

`source ./activate` (`activate.fish`, `activate.ps1`) provisions and activates the PM environment; pick an isolated `HERMES_HOME`/`HERMES_RUNTIME_DIR` first
(`apps/docs/content/en/reference/package-management.md#developer-workflow`). Tests need the separate test
environment in `CONTRIBUTING.md`. **`python scripts/check`** (`just check`) runs every blocking
lint check CI runs, with CI's pinned tools; `--install-hook pre-push` runs it on every push (re-run
after pulling to refresh the hook). `just` lists every developer command (lefthook calls the same
recipes); a new command is a `scripts/` file plus a recipe. The `HX0xx`/`PS-P0x` rules and their
fixes are in `scripts/code_health/config.py`; `# noqa` does not waive a finding,
`# health: allow <RULE> -- <why>` does.

## Project Structure

The filesystem is canonical. Load-bearing entry points:

```
hermes-agent/
├── run_agent.py          # AIAgent facade; the turn loop lives in agent/turn_*.py
├── cli.py                # HermesCLI (REPL, slash dispatch) + hermes_cli/cli_*_mixin.py
├── persistence/          # storage interface and its sqlite/ backend
├── hermes_constants.py   # get_hermes_home(), display_hermes_home() — profile-aware paths
├── scripts/              # check, run_tests.sh, code_health/, ci/
├── evals/                # live-model A/B and probe harnesses
└── apps/docs/            # Fumadocs docs app
```

**User state:** `~/.hermes/config.yaml` (settings), `.env` (secrets only), `logs/` (`hermes logs`);
all profile-aware via `get_hermes_home()`.

### Packages and Python shape

A topic that outgrows its file becomes a folder: `<stem>/__init__.py` is the **facade** (its
docstring names each module's job, `__all__` is the surface, PEP 562 `__getattr__` only for a
measured startup cost or import hazard it names; no behaviour; `tools/connectors/` is the model),
`<stem>/<topic>.py` holds the code. Flat `<stem>_<topic>.py` siblings (`gateway/run.py`,
`cron/scheduler.py`) stay until touched; add none unless an area AGENTS.md still prescribes one
(`tui_gateway` RPC methods, `tools/` backends). A family folder keeps its ABC/Protocol, one module
per variant and a name → variant table (`terminal_backends/`, its table still in
`backends.py`). Tool folders register from `tool.py`; tests mirror folders.

- **Find code by topic:** `search_files` for `def name` in `<stem>/` and `<stem>_*.py`, not the facade.
- **Imports go at module top:** topic modules import one another, never the facade; a cycle means
  a shared name belongs in a lower module. Patch where the name is looked up.
- **Size and complexity are ratcheted per unit:** new functions CC ≤ 20, ≤ 300 lines, nesting ≤ 6;
  files ≤ 2,000 lines; units already over may only go down (move code into `<stem>/`).
- **Shape:** code imports on 3.11 (no PEP 695 syntax); import has no side effect but tool registration
  and `hermes_constants`' retired-profile-home audit hook (no I/O, threads, config or env reads); input is parsed where it enters into a frozen dataclass, `Enum`,
  `Literal` or the area's wire model (Pydantic in `tui_gateway`); one return shape per function;
  dispatch by table, not `if name ==` ladders; collaborators are objects, not mixins; no module
  constant kept only for tests to patch.
- **No re-export shims for internal moves;** internal paths are not API. Moving a symbol means
  fixing its docs in the same PR (search `apps/docs`, `skills/`, every `AGENTS.md`).

## Rules that apply everywhere

- **No defensive clutter:** no wrappers or `try/except: pass` around code that cannot fail, no flags
  nobody sets, no dead code wired in without E2E proof. Comments keep the WHY, cut the WHAT.
- **Never infer process identity from argv substrings;** use
  `gateway.status.looks_like_gateway_command_line` / `hermes_cli.update_cmd._hermes_holder_subcommand`
  (HX003).
- **Never hardcode `~/.hermes`:** `get_hermes_home()` for paths, `display_hermes_home()` for text
  (HX001). `_get_profiles_root()` is HOME-anchored on purpose.
- **One process serves many profiles.** Code that runs outside a turn (boot probes, eviction,
  tickers, deferred callbacks, RPC methods, thread hops, child spawns) binds the owning profile scope
  explicitly; `os.environ`, module globals and import-time values hold the launch profile's, so an
  unbound read is a silent default-profile leak. Binding points and seams: `gateway/AGENTS.md`
  § Profile scope (HX002/HX004/HX005/HX012, PS-P05/P06).
- **Machine facts and executable lookup go through `hermes_platform`.**
- **Dependencies carry upper bounds** (`>=floor,<next_major`; git URLs and Actions pinned to a SHA);
  after editing `pyproject.toml` run `hermes pm lock` and commit `uv.lock`; never mutate a Hermes
  environment with raw pip/uv.
- **TypeScript (desktop, TUI):** feature-owned nanostores over threaded state, thin route roots,
  narrow hooks and colocated action modules, `interface` for props and shared shapes, table-driven
  dispatch over condition ladders; desktop keeps routes in `src/app`, atoms in `src/store`, pure
  helpers in `src/lib`.
- **Don't add core/plugin crossings:** core never imports a specific bundled plugin, and plugins
  use only the published plugin API (`hermes_cli/data/plugin_api.json`, `ctx`). Existing crossings
  are baselined; `scripts/boundary_lint.py` fails the test suite (not `scripts/check`) on new ones.
- **A new config key or slash command ships with its docs** (`tests/ci/test_docs_drift.py`).
- **Commits and PRs:** rebase onto `main` before merging (a squash from a stale branch silently
  reverts newer fixes); 1–2 invariant tests per fix, proven red on the base.
- **Tests:** always `scripts/run_tests.sh`, never bare `pytest`; behaviour contracts (and
  Hypothesis for property/stateful contracts), never change-detectors or source-reading tests;
  OS-specific code runs on that OS via `@pytest.mark.platforms(...)`, never by faking
  `sys.platform`; never write to `~/.hermes/`.

## Routing Table

| Area | Read | Covers |
|---|---|---|
| `run_agent.py`, `agent/` | `agent/AGENTS.md` | turn phases, message-flow invariants, compression, model/aux resolution, i18n |
| `cli.py`, `hermes_cli/` | `hermes_cli/AGENTS.md` | CLI mixins, slash registry, config system, skins, `hermes update`, profiles / multiplex |
| `gateway/` | `gateway/AGENTS.md` | adapters, message guards, streaming, notifications, token locks, § Profile scope |
| `plugins/platforms/` new adapter | `gateway/platforms/ADDING_A_PLATFORM.md` | step-by-step adapter guide |
| `tools/` | `tools/AGENTS.md` | adding tools, registry, toolsets, delegation, session-scoped surface tools |
| `plugins/`, `hermes_cli/plugins*.py` | `plugins/AGENTS.md` | plugin kinds, native compat contract, in-tree policy, boundary lint |
| `plugin-catalog/` | `plugin-catalog/README.md` | catalog admission rules (mirrored in the developer guide; keep identical) |
| `tui_gateway/`, `ui-tui/` | `tui_gateway/AGENTS.md` | process model, JSON-RPC transport, slash flow |
| `web/`, `hermes_cli/web_routers/` | `web/AGENTS.md` | dashboard embeds the real TUI |
| `apps/desktop/` | `apps/desktop/AGENTS.md`, `apps/desktop/src/AGENTS.md` | state authority, gateway backend contract, slash palette, Bot Mode |
| `skills/`, `optional-skills/`, `agent/curator*.py` | `skills/AGENTS.md` | frontmatter, authoring standards, curator |
| `cron/`, kanban | `cron/AGENTS.md` | scheduler invariants, job fields, kanban dispatcher |
| `tests/` | `tests/AGENTS.md` | runner, placement, Hypothesis, OS markers, `wine2e`, banned shapes |
| `pm/`, `pyproject.toml` | `pm/AGENTS.md` | pinning policy, PM-owned environments, release-age rule |
| `hermes_platform/` | `hermes_platform/AGENTS.md` | host facts, resolvers |
| `acp_adapter/` | `apps/docs/content/en/developer-guide/acp-internals.md` | ACP server for editors |
| `providers/` | `providers/README.md` | `ProviderProfile` registry and ABC |

PR workflow: `CONTRIBUTING.md` (maintainers: the `hermes-agent-dev` skill, not shipped here).
