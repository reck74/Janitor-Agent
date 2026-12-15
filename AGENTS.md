# JANITOR FORK DIRECTIVES (SUPREME RULES)

> **REPLANTEO EN CURSO (desde 2026-11-22) — leer antes de tocar nada.** Janitor pasa de instalarse por terminal a ser una
> **app de escritorio instalable** que convive con el TUI. La fuente de verdad de qué se decidió, qué está hecho y qué
> falta es **`docs/janitor/plans/janitor-desktop-app.md`** (decisiones, fases, tablero de estado y protocolo de trabajo
> entre agentes). Todo agente (Claude, Codex u otro) lee ese archivo primero y actualiza su tablero al terminar una
> tarea. Estas directivas describen las **reglas vigentes**; donde el código heredado todavía no las cumple, el plan
> lista ese código como pendiente de retiro — no lo tomes como modelo ni lo extiendas.
>
> **PUNTO CERO (decisión del dueño, 2026-11-22).** La app es el nuevo punto de partida: las instalaciones
> antiguas por terminal **no se adoptan ni se migran**; se desinstalan (`docs/janitor/desinstalar-instalacion-antigua.md`)
> y se empieza de cero. No se escribe código nuevo para homes antiguos; el que existe se retira (tarea F5-02).
>
> **SALTO A HERMES v1.0.4 (Fase 10, desde 2026-12-14).** La rama `upstream-sync-v1.0.4` lleva el motor de Hermes
> `v2026.9.24` a `v1.0.4` (versión `1.0.4+janitor.1`, que se muestra `1.0.4-janitor.1`). Plan, tablero y decisiones
> del dueño (sección 3.1: 2026-12-12, 2026-12-14 y 2026-12-15): `docs/janitor/plans/sincronizacion-upstream-v1.md`,
> que llega con el PR #134 (abierto; esta rama aún no lo contiene). Estas directivas ya describen el motor v1.0.4.
> Estado el 2026-12-15: etapas 1 a 3 entregadas **sin auditar**; sin verificar todavía una instalación real desde la
> app compilada (F10-32, F10-46), el paso de las instalaciones `0.21.5-janitor.N` (reinstalar sobre el mismo home,
> F10-33; versión de corte `0.21.5-janitor.7`, F10-35), Windows ni macOS reales, ni el CI en GitHub Actions. Mientras
> dure no se publica nada salvo esa versión de corte (2026-12-12), y hasta que cierre F10-21 los commits de la rama van
> sin los hooks de upstream, con el lint corrido a mano sobre lo tocado (2026-12-14).

1. **ZERO-RENAMING POLICY**: Nunca hagas buscar-y-reemplazar de la palabra 'hermes' en el core. El motor subyacente se mantiene intacto para garantizar que el merge de cada release upstream funcione sin conflictos destructivos.
2. **CLI WRAPPER**: Las extensiones de Janitor heredan de `HermesCLI` en el paquete `janitor/` (lanzador: `janitor/cli.py`). No se modifica `cli.py` original. El console script `janitor` apunta a `janitor.cli:main` (`pyproject.toml`); con `pm` (directiva #8) no hay distribución instalada, así que el comando que se publica es el lanzador `<checkout>/.hermes/bin/janitor`, que ejecuta `janitor.cli` (`janitor.seed --link-command`, ver «Install Contract»). El único módulo raíz es `janitor_version.py`, alias de `janitor.version` por el que lo importan los touchpoints del banner (directiva #12); no se le añade lógica. Los alias pre-1.0 (`janitor_cli.py`, `janitor_update_*.py`, `janitor_ext/`) se retiraron con las instalaciones antiguas (punto cero).
3. **SKILLS AISLADOS**: Toda skill Janitor vive en `janitor/skills/<grupo>/janitor-*/`, con grupos `core`, `system` (administración del equipo), `projects`, `research`, `services` (con Docker) e `integrations`. Cada skill tiene su entrada en `janitor/catalog.yaml` (directiva #19). Se cargan in place vía `skills.external_dirs` (`janitor.catalog.apply(home)` escribe una ruta absoluta por skill elegida en `janitor.skills`; la entrada heredada `${JANITOR_SKILLS_ROOT}`, que el lanzador aún exporta, solo se reconoce para reemplazarla) y nunca se copian a `~/.janitor/skills`. Los árboles `skills/` y `optional-skills/` son de upstream y no se tocan. Las skills de `services/` declaran un `service.yaml` (contenedores `janitor-*`, script de deploy) que consume `janitor services list|status|deploy|start|stop|uninstall`.
4. **TUI ISOLATION**: Los cambios visuales del TUI se inyectan vía el sistema de skins (`skin_engine.py`, skin `assets/janitor/sentry-janitor.yaml`) sin destruir la compatibilidad del protocolo JSON-RPC. No se hace hardcode en los componentes base del TUI; el único hook es el touchpoint `tui-branding-hook` (`branding.tagline` / `branding.vendor`). El desktop se personaliza en el overlay de build `apps/desktop-janitor/`, nunca reemplazando assets en `apps/desktop/`. El texto visible de la app (marca e idioma) se ajusta únicamente con las reglas de la directiva #17.
5. **NAMING CONVENTION (BRANDING)**: Todo contenedor Docker, red, volumen, servicio de sistema o aplicación de terceros que Janitor instale o configure en el futuro DEBE llevar obligatoriamente el prefijo `janitor-` (ej. `janitor-redis`, `janitor-network`). Sin más excepción que esta, decidida por el dueño el 2026-12-15 (sustituye la parte «prefijo `janitor-`» de la decisión D5): el servicio de sistema del gateway que arranca al iniciar sesión conserva el nombre de upstream (`hermes-gateway-<hash>` en systemd, `ai.hermes.gateway-<hash>` en launchd, `Hermes_Gateway_<hash>` en Windows); Janitor no crea otro ni lo renombra, y así la pausa y el reinicio de `janitor update`, `gateway ensure` y el interruptor de Ajustes de la app lo encuentran sin código propio (F10-49; sin probar contra systemd, launchd ni Windows reales).
6. **merge-auditor**: Cada merge debe ser auditado contra estas directivas. Si un PR introduce 'hermes' renombrado en archivos core, se rechaza automáticamente. El gate mecánico es `scripts/janitor-sync-verify.sh` (ver `MERGE_GUIDE.md`).
7. **tui-compilation**: Los cambios en el TUI requieren pasar `pnpm run build` Y `pnpm test` (vitest) en `ui-tui`, tras `pnpm run build:ink`, ANTES de hacer commit (desde Hermes v1.0 `ui-tui` es un paquete del workspace pnpm de upstream, con `pnpm-lock.yaml` en la raíz; npm ya no se usa). El pipeline CI de Janitor ejecuta esta habilidad como gate obligatorio (job `react-tests` de `janitor-ci.yml`, que corre también `pnpm --dir ui-tui run typecheck`).
8. **DEPENDENCIAS DE LA BASE**: La instalación base de Janitor NO requiere Docker, Honcho ni un proveedor de IA concreto. La memoria base es la integrada de Hermes (`MEMORY.md` + `USER.md` + `session_search`); `holographic` es el nivel opcional local y Honcho el avanzado. Desde Hermes v1.0 los dos son plugins del catálogo de upstream (`plugin-catalog/holographic.yaml`, `plugin-catalog/honcho.yaml`), que la app no ofrece: Janitor instala **solo esos dos**, cada uno fijado a un commit, desde su propia skill guiada (`janitor-holographic`, `janitor-honcho`) (decisión D8, 2026-12-12; skill de `holographic`, 2026-12-14). MiniMax es el proveedor **recomendado y preconfigurado**, no obligatorio: se elige en el primer arranque gráfico. Python y dependencias los gestiona `pm`, el gestor de upstream (decisión D2, 2026-12-12): Python 3.14 dentro de `~/.janitor`, sin venv, sin Chromium ni `cua-driver` en la base y sin comandos `hermes*` en el PATH. La semilla `assets/janitor/config.yaml` contiene solo las diferencias de Janitor (idioma, skin, identidad, plugin, skills, y lo que apaga de upstream: `nous.guest: false`, `tools.connectors.enabled: false`, `cli.expose_on_path: false`, los plugins que upstream instala por defecto en `plugins.disabled`, y sin actualización ni consulta diaria del catálogo de plugins, `plugins.auto_apply: false` y `plugins.auto_update_check_hours: 0`, decisión del 2026-12-14); todo lo demás se hereda de los valores por defecto de upstream, y no lleva valores personales (zona horaria, MCP de un proveedor). Quedan como upstream por decisión del dueño (2026-12-14): `auth.adopt_external_logins` (directiva #19), la búsqueda web sin clave por niveles gratuitos de terceros (`web.keyless_fallback`; explicarla en la guía de primeros pasos está decidido y pendiente) y la descarga de la lista de modelos desde el sitio de Nous (`model_catalog.enabled`). El nivel gratuito de Nous y cualquier flujo de cuenta de Nous quedan ocultos; Nous Portal se queda como un proveedor más en «Otros proveedores» (2026-12-14). Los instaladores por terminal que exigían Docker/Honcho/`MINIMAX_API_KEY` se retiraron (F5-02); la única vía de instalación es la app con `scripts/install.sh` (`scripts/install.ps1` en Windows). La instalación base tampoco lleva el navegador (Chromium de Playwright, `browser-use`): se descarga la primera vez que el agente navega, con aviso en español (decisión 2.10 del plan; tarea F1-29).
9. **APLICATIVOS OPCIONALES EXPLÍCITOS**: Honcho, n8n, LightRAG, NocoDB, WAHA, Firecrawl y Open Design son aplicativos opcionales. Ninguno se instala en la base; el usuario los agrega después, y solo entonces se pide Docker. Todos siguen un único patrón: una skill bajo `janitor/skills/services/` con `service.yaml` + `scripts/deploy.sh` que guía la instalación de forma conversacional y automática, administrables con `janitor services ...` y, en la app, desde la pantalla de servicios (plugin de escritorio). Honcho necesita además su plugin de memoria del catálogo, que su skill instala fijado a un commit (directiva #8). WAHA audita el WhatsApp personal del usuario en modo solo lectura: avisa de lo importante, no envía mensajes salvo orden directa, y su skill advierte que las conversaciones viajan al proveedor de IA elegido. Janitor no incluye Infisical ni AgentMemory en su stack.
10. **MIGRATION SUPPORT**: Las instalaciones antiguas por terminal (`~/.janitor/janitor-core`) no se migran ni se adoptan: se desinstalan (punto cero; `scripts/install.sh` se niega a instalar sobre ellas). El mecanismo: el marcador `~/.janitor/.layout_version` y `LAYOUT_VERSION` en `janitor/home.py`. La base es la **v2** (la de todo home sembrado por la app antes del salto a Hermes v1.0.4; un home sin marcador cuenta como v2). `LAYOUT_VERSION` es hoy **3** (F10-34, 2026-12-15) y `janitor/seed.py` sella v3 en todo home nuevo: el paso `janitor/migrations/v3.py` lleva al `config.yaml` de la raíz y de cada perfil lo que la semilla de v1.0.4 da a un home nuevo (directiva #8) sin pisar ninguna clave presente, añade `janitor` a `plugins.enabled` y pasa la selección de skills retiradas a las nuevas (`docx`/`xlsx`/`powerpoint` → `microsoft-office`, `notion` fuera); se ejecuta a mano con `scripts/migrate-janitor-layout-v3.sh [--dry-run]`. `janitor.migrations.auto_migrate` corre antes de arrancar Hermes y **antes** de reaplicar el catálogo de skills (`janitor.catalog.apply_quietly`), en el lanzador y en el paso `finish` de `janitor update` (directiva #13). Sin ejecutar todavía sobre una instalación real ni en Windows o macOS. Cada reestructuración futura de `~/.janitor` sube `LAYOUT_VERSION`, añade su paso en `janitor/migrations/` y un script `scripts/migrate-*.sh` con `--dry-run`, y hace backup previo en `~/.janitor/.backup/` (incluida una copia consistente de `state.db` vía la API de backup de SQLite). Una migración nunca toca contenedores ni volúmenes Docker, `.env`, líneas del RC de shell ni unidades systemd, y conserva todo archivo que el usuario haya editado. La semilla nunca sobrescribe `config.yaml`, `SOUL.md` ni el skin que el usuario editó, ni toca `.env`.
11. **TEST PRUNING (TWO-TIER CI)**: Todo test Janitor vive en `tests/janitor/` — no hay listas que mantener sincronizadas. El gate de PR (`tests.yml :: test`) corre `scripts/janitor-sync-verify.sh --skip-tui --skip-desktop`: el overlay check (directiva #16) más `scripts/run_tests.sh tests/janitor/`. Desde Hermes v1.0 no hay `.venv`: cada job prepara Python y dependencias con la acción de upstream `.github/actions/setup-pm` (entorno de pruebas aislado, exportado como `HERMES_PYTHON`), y en local los lanzadores lo toman de `scripts/run-in-hermes-env`. `janitor-ci.yml` corre el mismo directorio en `python-tests` (ubuntu) y en `os-compat` (macOS y Windows, los dos con `scripts/run_tests.sh`; en Windows bajo Git Bash); los tests marcados `@pytest.mark.platforms("linux")` se saltan fuera de Linux (upstream ya no declara `linux_only`). Además corren los gates del TUI (`react-tests`), del overlay desktop (`desktop-overlay`), de la web (`web-tests`) y de instalación (`installer-e2e`, `install-e2e`). El suite completo de upstream (salvo `tests/ci/`, que asserta sobre los workflows podados, y los pocos tests deseleccionados en el propio job que chocan con el fork por diseño, como los de descubrimiento de plugins que ven el entry point `janitor` o los de `tests/scripts/desktop_update/` que fijan en inglés los nombres de etapa que el fork muestra en español) se ejecuta en el job `upstream-sync-verify`, y su suite e2e (`tests/e2e/`) en el job `e2e`; ambos corren en `workflow_dispatch` (manual) o automaticamente en push a `main` cuyo commit message matche `chore(sync):`, `fix(sync):`, o merge de un branch `upstream-sync-*`. **Razon**: upstream ya valida su propio test suite antes de que cualquier commit llegue al fork. **NO** se borran los archivos de test upstream del arbol — permanecen disponibles para que `upstream-sync-verify` los corra. **NO** se deshabilita el `test` job para que ejecute la suite completa, eso revierte esta directiva.
12. **TEST ASSERTION BRANDING**: Toda aserción de test que compare contra el string del banner CLI (e.g. output de `--version`, el titulo del welcome banner) DEBE assertar sobre `THE JANITOR` / `THE JANITOR v`, NO sobre `Hermes Agent` / `Hermes Agent v`. El touchpoint `banner` re-aplica el string del banner Janitor en `hermes_cli/banner.py` (`format_banner_version_label`), `hermes_cli/_startup_fast.py` (fallback) y `hermes_cli/cli_render.py` (rama rápida de `_build_compact_banner`, que upstream sacó de `cli.py` en v2026.9.24), pero los tests upstream siguen hardcodeando el string upstream. Cuando un nuevo test upstream introduzca el literal `Hermes Agent`, actualizar la aserción a `THE JANITOR` en el mismo commit, añadir un comentario inline que apunte a esta directiva y declarar el archivo en el touchpoint `banner` de `janitor/overlay.yaml`.
13. **JANITOR UPDATE FLOW**: Both `janitor update` entry points — the early intercept in `janitor/cli.py` (`if sys.argv[1] == "update"`, via `janitor/update_bootstrap.py`) and the monkey-patched `cmd_update` (`janitor/cli.py:_janitor_cmd_update`) — delegate to a single shared core in `janitor/update_core.py:run_janitor_update(args)`. The messaging `/update` command reaches the same early intercept: the Janitor plugin wraps `gateway.slash_commands._spawn_detached_update` (`janitor/plugin/gateway_update.py`) so the gateway spawns `python -m janitor.cli update --gateway` instead of upstream's `hermes_cli.main update`; on Windows, where upstream's spawner ignores the argv, the wrapper spawns it itself with upstream's helper. The web panel's update button (`POST /api/hermes/update`, also the app's leg against a remote backend) refuses on a Janitor tree and points to `janitor update` (touchpoint `dashboard-update-janitor`). Any change to the update flow (pre-check, fetch, pull, fallback, post-pull validation, dependency sync, stash handling, error recovery) lives in `janitor/update_core.py` and `janitor/update_child.py`. The entry-point shells may ONLY print their branding banner and call the core. Rationale: the previous two-path design led to silent divergence — one path had a `git pull --ff-only` failure with no recovery because it lacked the `git reset --hard origin/main` fallback. **On `pm` (Hermes v1.0.4, F10-13, 2026-12-14):** the core is the parent process: git, the update lock, the release channel and a persistent transaction (`<git dir>/janitor-update-transaction.json`); it imports only the standard library, `janitor.home`/`janitor.release_channel` and upstream's `hermes_cli.update_lock` and `hermes_cli.update_custody`, so it never runs code the pull brings. Everything that needs the engine's own code runs in `janitor/update_child.py`, one child process per step (`state`, `prepare`, `sync`, `probe`, `finish`, `resume`) from the tree as it is on disk. Owner decisions (2026-12-14): this install's gateway is always paused before the checkout moves and resumed after success, failure or cancellation (a pause that fails without an explicit refusal goes on with a warning); if `pm` or the start probe fail after the pull, the checkout and the dependency generation go back to the previous version and the run exits 1, saying "it stayed as it was" only when a probe of the previous version verified it; after the commit point a failed step exits 1 and the next `janitor update` finishes it (never "success with a warning"); local changes that clash when restored exit with an error and an explanation (the engine is updated and the changes stay saved); upstream's maintenance routine (bundled skills, default plugins, model catalog) never runs, and no `hermes*` command is published. The commit point leaves `.update_engine_committed` and the end leaves `.update_exit_code` (read by the chat's watcher with `--gateway` and by the app's updater). Exit codes: 0 updated, 1 failed, 2 refused (another update holds the lock, or an upstream mode the flow does not implement), 130 cancelled. The core claims upstream's shared update marker (`hermes_cli/update_lock.py`, also used by `hermes update`, the dashboard and the desktop/Tauri updaters) and refuses with exit code 2 while another live update holds it; `--check` stays lock-free, and an unimportable lock module degrades to an unlocked update. The `~/.janitor` layout migration runs from the NEW code, never from the code that pulled the release: the `finish` step (a child of the new tree) runs it before re-applying the skill catalog, and the new launcher runs it on start if it is still pending (directive #10). Not verified yet: a real update end to end with `pm` and live gateways, Windows, macOS. **Pinned updates (plan `docs/janitor/plans/actualizacion-automatica.md`, F9-12):** `janitor update --commit <sha>` installs exactly that commit instead of the branch tip; the core accepts it only if `origin/<branch>` contains it, checked before anything changes, and never goes back to a commit HEAD is already past. The desktop app passes the commit of its signed release manifest; the app half of that hand-off (install the new app before the engine, reopen always) is the fork-only `scripts/desktop-update/janitor-app.sh`, sourced by `posix.sh`. **Release channel (owner decision, 2026-11-24): tagged versions only.** The channel is the branch `stable` (`janitor/release_channel.py::RELEASE_BRANCH`, the single source the engine, the installer default, the desktop build patches and the release workflow read). Only `janitor-desktop-release.yml` moves it, fast-forward, to the commit of a pushed `v…` tag that is already on `main`, and only as its last step, after the files and the signed manifest are published and verified (F9-14); `janitor update` (app, terminal, Telegram `/update`), the passive banner probe and the app all follow `stable`, and with no `stable` on origin they report that nothing has been released instead of failing. Since Hermes v1.0 the passive probe (`hermes_cli.source_check.check_for_updates`: banner, TUI, dashboard) compares the checkout against the remote tip of the branch it has checked out, so the installer and `janitor update` keep the engine on the local branch `stable`, never on a detached HEAD; upstream's own `stable` channel (the latest exact `vX.Y.Z`) is never recorded for a Janitor install. A merge to `main` is NOT a delivery: tagging is, and only the project owner orders a `v…` tag — no agent creates or moves a tag, and nobody pushes to `stable` by hand (plan §2.10, task F1-28).
14. **MONKEY-PATCH SIGNATURE INVARIANTS**: `janitor/cli.py` monkey-patches upstream callables at import / launch time (currently: `argparse.ArgumentParser.__init__` at import; inside `main()`, `hermes_cli.main.cmd_update` and `hermes_cli.tips.get_random_tip`, the latter through `janitor.tips_es.apply_to_engine()`), and the Janitor plugin's `register()` applies the tips patch again and wraps `gateway.slash_commands._spawn_detached_update` (directive #13). Hermes v1.0 removed `hermes_cli.tips.TIPS` (tips live in the i18n catalogs; only the selector is replaced) and `hermes_cli.banner._UPDATE_BRANCH` (the passive probe follows the checked-out branch, directive #13), so those patches, `janitor.release_channel.apply_to_engine()` and the touchpoint `update-channel` are retired. There is one gateway per machine for every profile: upstream starts it as `python -m hermes_cli.main … gateway run` with the profile's `HERMES_HOME` (`hermes_cli/gateway_runtime_start.py`), never through `janitor/cli.py`, so what it needs from Janitor (Spanish catalogs, tips, `/update`) must come from the plugin's `register()`; the launcher's `argparse` and `cmd_update` patches never reach it. A gateway started through the launcher (`janitor gateway run`) is handed off with `exec` to `python -m hermes_cli.main` after the launcher's seeding, migration and env exports, so the long-running process has a command line upstream's discovery recognises. Each wrapper's signature MUST stay compatible with the upstream function it replaces — it must accept every parameter the original accepts. When upstream adds a parameter to a patched function, the sync merge adopts the new callee signature AND the new caller, but never touches `janitor/` (fork-only), so the wrapper silently keeps the old signature and crashes at runtime with `TypeError: ... takes 0 positional arguments but 1 was given`. Upstream tests mock the patched functions and never import the launcher, so only our test catches it. **Enforcement**: `tests/janitor/test_janitor_monkeypatch_signatures.py`, which also binds, with the argument shapes the fork uses, every upstream function that `janitor/update_core.py`, `janitor/update_child.py` and `janitor/seed.py` call by name (`TestUpdateChildUpstreamCalls`): a renamed parameter there breaks the update only at run time. When a sync breaks this test, update the wrapper signature (or the call in the fork module) to match — do NOT weaken the test. Prefer a plugin hook or skin key over a new monkey-patch.
15. **POST-SYNC DUPLICATE DEFINITION AUDIT**: When both the Janitor fork and upstream add a method or function with the same name to the same scope, a sync merge can leave both non-conflicting additions in place. Python's "last definition wins" rule then silently shadows the first, which can change a method from `async` to `sync` while callers still `await` it — producing `TypeError: object NoneType can't be used in 'await' expression` at runtime. **Real-world impact**: the v2026.7.7.2 sync (merge `83d4f8d62`) left duplicate `_refresh_agent_cache_message_count` definitions in `gateway/run.py` and every Telegram message crashed AFTER generating the correct response; the v2026.8.13 audit found more in `cron/`, `tools/`, `agent/`, `hermes_cli/` and `tui_gateway/`. Since v2026.9.24 upstream splits `GatewayRunner` into mixins, so the method now lives in `gateway/run_agent_cache.py` (callers in `gateway/run_turn.py` and `gateway/run_turn_persistence.py` in v1.0.4) and the Janitor cache-refresh touchpoint is retired — the gateway holds an `AsyncSessionDB`, so upstream's direct `await` is correct. **Enforcement**: `tests/janitor/test_janitor_no_duplicate_methods.py` scans the top-level core modules and every core package (`agent/`, `tools/`, `cron/`, `hermes_cli/`, `gateway/`, `tui_gateway/`, `plugins/`, `acp_adapter/`, `providers/`) plus `janitor/` for duplicate class methods (excluding `@property`/`@.setter` pairs) and duplicate module-level functions, and locks `_refresh_agent_cache_message_count` as a single `async` definition across the whole `gateway/` package, resolved as a coroutine on `GatewayRunner` and always awaited by its callers. Upstream's intentional PLUGIN-COMPAT chained module `__getattr__` pairs are listed in `_UPSTREAM_KNOWN_DUPLICATES`. When a sync breaks this test, keep the correct definition (usually the one with the more complete logic) and delete the other — do NOT weaken the test.
16. **OVERLAY INVENTORY**: `janitor/overlay.yaml` declares every divergence from upstream: `fork_paths` (zonas exclusivas del fork: `janitor/`, `assets/janitor/`, `apps/desktop-janitor/`, `tests/janitor/`, `docs/janitor/`, scripts y workflows Janitor) and `touchpoints` (each in-place edit of an upstream file, with `why`, `verify` and `merge: ours|reapply`). `python -m janitor.overlay check` fails on any undeclared difference against `upstream.base`, so merge residue cannot survive silently. Editing an upstream file requires declaring it as a touchpoint in the same PR, with a behavioral check in `tests/janitor/test_janitor_overlay_contract.py` when `verify: test:<id>`. Generic hooks worth upstreaming are marked `upstream_candidate: true` (see `docs/janitor/upstream-candidates.md`).
17. **MARCA E IDIOMA AL COMPILAR**: El usuario no debe ver la palabra «Hermes» ni texto en inglés en el uso normal de la app. Como la directiva #1 prohíbe renombrar el core, el reemplazo ocurre **al compilar**: `apps/desktop-janitor/scripts/build.mjs` aplica las reglas de `apps/desktop-janitor/brand/` (Hermes → Janitor, comando `hermes` → `janitor` en instrucciones, traducción de menús y avisos del sistema, origen de instalación, home `~/.janitor`, español por defecto) sobre una lista explícita de archivos de `apps/desktop/`, compila y **revierte cada archivo**. El árbol del repo queda idéntico a upstream. Una prueba falla si queda «Hermes» en el texto visible en español fuera de la lista de excepciones declarada, de modo que cada frase nueva de upstream se detecta en la sincronización. Los textos que no pasan por ese build se cubren así: los mensajes del motor (gateway de mensajería y backend del TUI y de la app) salen del catálogo español de upstream pasado a marca Janitor **por reglas** al generarlo (`janitor.locales.brand`, decisión del dueño, 2026-12-14), con `janitor/locales/es.yaml` encima, exportado como `HERMES_BUNDLED_LOCALES` por el lanzador y por el plugin; los literales sin clave en el catálogo, con touchpoints declarados (`runtime-copy`, `backend-user-copy`; directiva #16); el TUI, con el skin y `tui-branding-hook`. Sin cubrir todavía (2026-12-14): `es.tui.yaml`, `es.desktop.yaml` y algunos textos en inglés de `tui_gateway/user_messages.py`. Se acepta que permanezcan rutas, variables `HERMES_*`, registros y nombres de servicios de terceros. **Sobre Hermes v1.0.4** (decisiones del dueño D6/D6b del 2026-12-12 y del 2026-12-14): la app registra el esquema `janitor://` en lugar de `hermes://` (parche P23; se pierden los botones «Add to Hermes»). Se oculta lo que pide cuenta de Nous o lleva a páginas con marca Hermes: Cloud, Machines, inicio de sesión con Nous, modelo gratuito, crear cuenta, conectores alojados, el chat de configuración guiada, la variante de «Pantalla» (Bot Screen) servida por la nube de Nous y las métricas compartidas enteras (ni consentimiento ni interruptor ni enlace); parte lo apaga la semilla (`nous.guest: false`, `tools.connectors.enabled: false`) y parte un parche (`apps/desktop-janitor/brand/hidden-surfaces.mjs`, `first-run.mjs`). Quedan visibles por decisión: modelos locales, rutinas y bandeja, `/mcp` y retroceder el chat, la «Pantalla» local, la página «Agentes» de upstream, los proyectos de upstream en la barra (directiva #19) y Nous Portal como proveedor. La Webapp queda apagada y sin anunciar en este salto (decisión del dueño, 2026-12-15, que sustituye a «visible pero apagada»): la app oculta la tarjeta «Acceso web», porque iniciar desde ella exige una cuenta de Nous, y solo se enciende desde el terminal con `janitor webapp`, en el propio equipo; lo que sirve se compila sin las reglas de marca de Janitor, y entregarla marcada es una tarea posterior al salto (F10-48). `node apps/desktop-janitor/scripts/build.mjs --check` resuelve 425 de 425 parches (2026-12-15); nada de esto se ha visto aún en una app compilada (F10-46).
18. **IDENTIDAD Y PÚBLICO (INVARIANTE DE PRODUCTO)**: Janitor es sarcástico, rudo, directo y sin filtro; corrige e insulta al usuario cuando pide algo estúpido. Es la característica principal del producto y **no se suaviza**: ningún agente propone un tono «respetuoso», una identidad nueva ni personalidades neutras. Su alcance es **toda la tecnología** (equipos, sistemas, redes, infraestructura, seguridad, proyectos, código), no solo código. El público son personas técnicas hispanohablantes. El **español es obligatorio** en toda superficie visible. El TUI se conserva completo (skin `sentry-janitor`, banner, caras, frases de «pensando», saludo, despedida, `janitor/tips_es.py`) y el comando `janitor` sigue abriéndolo; esas frases viven solo en el terminal, la app de escritorio hereda del skin únicamente los colores (una frase del personaje bajo el banner de bienvenida de la app está decidida por el dueño el 2026-12-12 y pendiente de implementar, tarea F1-34; al implementarla, esta frase se matizará). Las reglas operativas de `SOUL.md` (confirmar antes de mutar, usar la skill disponible, delegar) se mantienen.
19. **AGENTES Y SKILLS POR PERFIL**: Un agente Janitor es un perfil de Hermes. Hay un agente principal (Janitor) y especialistas opcionales por plantilla (Investigador, Creador de proyectos, Constructor). Los perfiles nacen **sin** el paquete de skills de upstream (marcador `.no-bundled-skills`, solo esenciales) y reciben skills de un catálogo Janitor organizado por propósito; ninguna skill se activa por defecto solo porque upstream la añada. El catálogo sigue a upstream cuando este retira o fusiona skills: desde v1.0.4 `docx`, `xlsx` y `powerpoint` son `microsoft-office`, y `notion` ya no existe (la migración v3 de la directiva #10 lo lleva a los homes existentes). No se crean sistemas de agentes paralelos a los perfiles (`janitor/agents.py` y `janitor/opencode/` se retiraron en F2-04). Los **obreros** (decisión del dueño, 2026-11-25; `docs/janitor/plans/obreros-claude-codex.md`) no son agentes: son los programas de código que el usuario ya tiene instalados y con sesión iniciada (Claude Code, Codex), que un perfil dirige a través de `janitor/obreros/`; no tienen memoria ni identidad propias, Janitor ejecuta el binario del usuario sin modificar y, para los obreros, nunca lee ni copia sus credenciales, la función se activa de forma explícita y no lleva marcas ajenas en el nombre. Esa regla es de los obreros, no del proveedor de IA: el motor conserva `auth.adopt_external_logins` encendido, como upstream (decisión del dueño, 2026-12-14), así que, cuando un agente no tiene un acceso propio al proveedor, puede usar como proveedor de IA la sesión de Claude Code o Codex que haya en el equipo. Toda skill que toque archivos o el sistema del usuario muestra lo que va a hacer antes de hacerlo y envía a la papelera en lugar de borrar. La app no ofrece el Skills Hub ni el catálogo de plugins de Hermes (páginas externas con marca Hermes que permiten instalar fuera del catálogo): se ocultan al compilar (decisión 2.10 del plan; tarea F1-30). Los **proyectos** (fuente de verdad: `docs/janitor/plans/proyectos.md`; código en `janitor/proyectos/`) son las subcarpetas directas, no ocultas y que no son enlaces, de una única carpeta de proyectos por instalación; su estado vive en la raíz de Janitor (`~/.janitor/proyectos.yaml`, con bloqueo), no por perfil. La ficha del repo (`<proyecto>/.janitor/proyecto.yaml`) es texto ajeno: solo sugiere, no elige agentes ni autoriza nada. Un proyecto se **adopta** de forma explícita tras ver lo que declara su ficha y qué archivos de instrucciones puede cargar el motor (que el agente pueda adoptarlo cuando el usuario se lo pida en la conversación, enseñando antes la ficha y con su confirmación —y qué archivos de instrucciones cargará el motor, añadido por coherencia con este contrato de adopción—, está decidido por el dueño el 2026-12-12 y pendiente de implementar, tarea F8-30; hoy las skills se lo prohíben); si la ficha cambia, queda «por revisar» hasta que se acepte de nuevo. Editar la ficha no es adoptar; retirar no borra nada del disco. Git se lee sin ejecutar nada del repositorio: la rama sale solo de `HEAD`, sin lanzar procesos ni leer `.git/config`. Un nombre de proyecto es un solo tramo de ruta y se comprueba contra el disco como carpeta propia, nunca un enlace. La pestaña no ofrece abrir chat en un proyecto que no esté adoptado o que esté «por revisar» (decisión 7.13). Solo un proyecto adoptado y sin cambios por revisar añade al prompt una sección con su nombre, carpeta, el rol del agente y la ficha si la hay (sección `janitor.proyecto`, tope de 1.500 caracteres), y solo a los agentes de su **equipo**: perfiles que ya existen, cada uno con un rol (por defecto, el principal). La ficha no cambia identidad, tono ni reglas (directiva #18). Solo con backend local. La app muestra un único «Proyectos», la pestaña del plugin de escritorio: el agrupado por proyecto de upstream se oculta al compilar (reglas P18 de `apps/desktop-janitor/brand/hidden-surfaces.mjs`) y su escaneo de repos queda apagado en la semilla (`desktop.repo_scan_enabled: false`); «Sesiones» muestra por defecto las de todos los agentes. En la navegación nueva de v1.0.4 «Proyectos» es una página de la barra lateral y en el shell clásico sigue siendo pestaña (F10-45). Los proyectos de upstream que ya aparecen bajo un agente en la barra siguen visibles, porque son el reflejo de los proyectos adoptados (decisión del dueño, 2026-12-14); crear uno nuevo de upstream o mover una sesión a uno no se ofrece. **Skills de un proyecto** (F8-16; `janitor/proyectos/skills.py`, `janitor/plugin/proyectos_skills.py`): las que trae el repo de un proyecto adoptado (`.hermes/skills/`, `.agents/skills/`) no salen del catálogo, y hoy el código las ofrece así: el motor no las lee del repo (la semilla pone `skills.project_discovery: false`, y Janitor se niega a aprobarlas o servirlas mientras un agente del equipo tenga esa carga encendida o no tenga `config.yaml`, confíe en una ruta que solape el proyecto en `skills.trusted_project_dirs` o tenga en `skills.external_dirs` una carpeta que solape sus carpetas de skills; un home sembrado antes de esa línea la tiene encendida y hay que apagarla a mano). Solo el usuario, desde la app, aprueba una copia en `~/.janitor/proyectos-skills/<id>/<versión>/`, comprobada contra lo que vio y pasada por el escáner de upstream («dangerous» rechaza la aprobación entera). El plugin registra esa copia como `janitor:<id>--<nombre>` solo en los agentes del equipo, la anuncia con la sección `janitor.proyecto_skills` (tope de 1.200 caracteres) solo en sesiones de ese proyecto y bloquea con una guardia `pre_tool_call` el `skill_view` del chat en cualquier otra sesión. Un cambio en el repo deja las skills «por revisar» y se sigue sirviendo la copia aprobada; retirar la aprobación o la adopción manda la copia a `~/.janitor/proyectos-skills/.papelera/`. **Límites declarados:** tres vías del motor cargan la copia aprobada sin pasar por la guardia, también fuera de la carpeta del proyecto — un trabajo programado con `skills=[…]` (que el propio agente puede crear con `cronjob`), las skills precargadas de una sesión y la skill automática de un canal del gateway —; por ellas nunca llega el repo vivo ni a un agente fuera del equipo. La comprobación de que la copia no se editó a mano es detección de descuidos, no una defensa contra quien escribe en `~/.janitor`. **Excepción a esta directiva** (aprobada por el dueño el 2026-12-12; decisión 7.6 de `proyectos.md`): las skills del repo de un proyecto adoptado pueden llegar a los agentes del equipo sin pasar por el catálogo Janitor, solo en las condiciones de este párrafo: copia aprobada por el usuario desde la app, comprobada contra lo que vio y pasada por el escáner, servida solo a los agentes del equipo y anunciada solo en sesiones de ese proyecto. Los límites declarados quedan aceptados (el motor no se toca para cerrarlos) y un escaneo «dangerous» rechaza la aprobación entera. Un botón en la app para apagar la carga nativa en homes existentes está decidido por el dueño el 2026-12-12, pendiente de implementar (tarea F8-27). **«Crear agente para este proyecto»** (F8-17): en un proyecto adoptado y sin ficha por revisar, la app enseña un plan y, al confirmarlo con la misma vista, crea un especialista de la plantilla `constructor` con memoria vacía y lo añade al equipo con su rol. No se copia ninguna clave, cabecera ni URL del principal (el perfil se crea desde una semilla desechable): por lista blanca solo el nombre del modelo y el de un proveedor que trae el motor (`profile_templates.model_for_new_agent`); si ese proveedor necesita clave, el usuario se la configura con `janitor -p <agente> model`. Con un proveedor personalizado, o sin un modelo que se pueda copiar, no se copia nada y el agente arranca con el modelo preconfigurado de Janitor, sin clave; el plan de la app lo dice antes de crear. La pantalla «Plantillas» de la app (se llamaba «Agentes» hasta la decisión del dueño del 2026-12-15) y `janitor plantillas crear` sí copian la clave del proveedor del principal. La página «Agentes» de upstream sigue visible junto a ella (decisión del 2026-12-14, que deja sin efecto ocultarla); unificarlas se evalúa después del salto a v1.0.4. Hoy un nombre que ya existe da un error que manda a «Equipo», sin pisar el agente ni añadirlo solo. Decidido por el dueño el 2026-12-12, pendiente de implementar: copiar siempre la clave del proveedor, también en «Crear agente para este proyecto» (tarea F8-28; extenderlo a `janitor profile create`, vía que la pregunta nombraba entre las que hoy no copian, es interpretación de Claude), y proponer otro nombre libre si el elegido ya existe (tarea F8-29).
20. **PROTOCOLO DE TRABAJO ENTRE AGENTES**: El trabajo del replanteo se ejecuta por tareas del tablero de `docs/janitor/plans/janitor-desktop-app.md`. Cada tarea tiene un alcance de archivos explícito; dos agentes nunca escriben los mismos archivos a la vez. Quien toma una tarea la marca en el tablero, trabaja solo dentro de su alcance, corre las verificaciones indicadas y deja evidencia (comando + resultado). Ninguna tarea se da por hecha por el informe de quien la ejecutó: un revisor distinto lee el diff y vuelve a correr las pruebas antes de marcarla como auditada. Lo no verificado se anota como no verificado. Una decisión de producto registrada en el plan no se reabre sin el dueño del proyecto.

---

## Janitor Architecture (1.0 — thin fork + Janitor layer)

### Philosophy

Janitor is a thin fork: the Hermes core stays as close to upstream as the
touchpoints in `janitor/overlay.yaml` allow, and everything Janitor-specific
lives in fork-only directories. The desktop app installs the engine and seeds a
functional agent (identity, configuration, skin); memory is Hermes' built-in
one, and `holographic` and Honcho are optional catalog plugins that their own
skills install (directive #8).
Everything else is delivered as opt-in skills and services.

### Layout

| Path | Role |
|------|------|
| `janitor/cli.py` | `janitor` launcher: `HERMES_HOME=~/.janitor`, skin, layout migration, update intercept, gateway hand-off |
| `janitor/home.py` | `~/.janitor` and install-tree locations, `LAYOUT_VERSION` (directive #10) |
| `janitor/update_core.py`, `janitor/update_bootstrap.py`, `janitor/update_child.py` | Update flow: the parent (git, lock, channel, transaction) and one child process per step (directive #13) |
| `janitor/desktop-compat.json` | App↔engine contract number baked into the app build (patch P13) |
| `janitor/release_channel.py` | Release channel: branch `stable`, tag check for the release workflow (directive #13) |
| `janitor/version.py`, `janitor_version.py` | Display version (`+janitor.N` → `-janitor.N`); the root module is its alias (directive #2) |
| `janitor/migrations/` | `~/.janitor` layout migrations (directive #10) |
| `janitor/plugin/` | Hermes plugin (`plugins.enabled: [janitor]`), the only way Janitor behaviour reaches the single gateway (directive #14): Spanish catalogs and tips, Telegram `/start` + avatar, language and project (`janitor.proyecto`) prompt sections, approved project skills (`proyectos_skills.py`: registration, `janitor.proyecto_skills` section, `skill_view` guard), messaging `/update` routed to `janitor update` (`gateway_update.py`), obreros tools (`obreros.py`), CLI commands `janitor services`, `janitor plantillas`, `janitor obreros` |
| `janitor/desktop_plugin/` | App plugin delivered into the home by the seed: `plugin.js` (**Servicios**, **Skills**, **Plantillas** and **Obreros** screens; **Proyectos**, a page in v1.0.4's navigation and a tab in the classic shell) and its backend routes at `/api/plugins/janitor/` (`api.py`, `perfiles.py`, `proyectos.py`, `crear_agente.py`, `obreros.py`) |
| `janitor/proyectos/` | Projects engine (plan `proyectos.md`): projects folder, ficha, adoption with fingerprint, team with roles, sessions across agents, prompt section, mirror into upstream's project list, task list, `janitor proyectos` command, project skills by approved copy (`skills.py`); state in `~/.janitor/proyectos.yaml`, approved copies in `~/.janitor/proyectos-skills/` |
| `janitor/profile_templates.py`, `janitor/templates/` | Specialist templates (`investigador`, `creador-proyectos`, `constructor`) for `janitor plantillas list` and `janitor plantillas crear`; `constructor` is also the template of «Crear agente para este proyecto», which creates without copying keys (directive #19) |
| `janitor/obreros/` | Obreros: drives the user's own Claude Code / Codex (directive #19) |
| `janitor/locales/`, `janitor/language.py`, `janitor/tips_es.py` | Spanish engine copy (upstream's catalog rebranded by rule, `janitor.locales.brand`, plus the `es.yaml` overlay; directive #17), output-language prompt, Spanish tips |
| `janitor/stdio.py` | UTF-8 console streams for output printed before `hermes_cli` loads (Windows) |
| `janitor/services.py` | Service lifecycle (`service.yaml`) |
| `janitor/seed.py` | Seeds a new `~/.janitor` (minimal config, `SOUL.md`, skin, `.no-bundled-skills`); never overwrites user-edited files |
| `janitor/catalog.py`, `janitor/catalog.yaml` | Skill catalog by purpose and template; `apply(home)` turns a profile's `janitor.skills` into `skills.external_dirs` (directive #19) |
| `janitor/skills/` | All Janitor skills (directive #3) |
| `janitor/overlay.py`, `janitor/overlay.yaml` | Overlay inventory and check (directive #16) |
| `assets/janitor/` | Seed `config.yaml`, `SOUL.md`, `honcho.json`, `sentry-janitor.yaml` skin, Telegram assets |
| `apps/desktop-janitor/` | Desktop build overlay (`scripts/build.mjs`, `electron-builder.janitor.json`) |
| `tests/janitor/` | The Janitor test suite (directive #11) |

### Install Contract

The desktop app is the entry point. A Janitor build of the app (directive #17)
downloads `scripts/install.sh` from this fork (`scripts/install.ps1` on Windows)
and runs it by stages (`prerequisites`, `repository`, `venv`, `python-deps`,
`config`, `products`, `setup`, `gateway`, `complete`). Since Hermes v1.0.4 both
scripts are thin layers over upstream's `pm` installer (touchpoints `install-sh`,
`install-ps1`; decisions D1 and D2, 2026-12-12):

- The engine lands in `~/.janitor/hermes-agent` (Windows:
  `%USERPROFILE%\.janitor\hermes-agent`), on the local branch `stable` at the
  commit of the app's signed manifest, never on a detached HEAD (directive #13);
  a repair over an engine that is already past that commit keeps it (owner,
  2026-12-14). There is **no venv**: `pm` keeps Python 3.14 and the dependency
  generations inside `~/.janitor`, without Chromium or `cua-driver`.
- `config` runs `python -m janitor.seed --home` (below) after upstream's templates.
- `products` runs `janitor/update_child.py finish` (none of upstream's
  maintenance) and publishes `janitor` with `python -m janitor.seed --link-command`:
  the launcher `<checkout>/.hermes/bin/janitor` plus `~/.local/bin/janitor`
  (Windows: a real `%USERPROFILE%\.local\bin\janitor.exe`, owner decision
  2026-12-14, never run on Windows yet). No `hermes*` command reaches the PATH
  (`cli.expose_on_path: false`).
- `setup` runs no wizard: the provider is picked in the app.
- `gateway` installs the login service by default (decision D5), with upstream's
  name (directive #5); `--no-gateway-service` (`-NoGatewayService`) records the
  refusal, and the app's Settings switch turns it off.

The app runs the local backend through Janitor (patch P3):
`<checkout>/.hermes/bin/hermes --run-module janitor.cli gateway ensure --json`
(`python -m janitor.cli` from a source checkout). One gateway per machine
serves every profile (directive #14). `janitor/seed.py` seeds a **new** home with only:
- `~/.janitor/config.yaml` — minimal seed (Janitor's differences; `_config_version` from upstream defaults)
- `~/.janitor/SOUL.md` — agent persona
- `~/.janitor/skins/sentry-janitor.yaml` — visual theme
- `~/.janitor/.no-bundled-skills` — the home does not receive upstream's skill pack

It also stamps `.layout_version` (directive #10), and every start refreshes the
app plugin (`janitor/desktop_plugin/`) in the home, backing up any copy of its
files the user edited before replacing it. It never touches `.env` and never
overwrites `config.yaml`, `SOUL.md` or the skin once the user edited them. **Nothing
else is deployed by default**: no Docker, no Honcho, no services, no catalog plugin (directives #8, #9).

The old terminal installers (layout `~/.janitor/janitor-core` + `.venv`) are
retired: such a home is not adopted, and `scripts/install.sh` refuses to install
over it until the user uninstalls it.

### Skill Hierarchy

| Group | Skills |
|-------|--------|
| `core/` | `janitor-onboarding` (orientation guide), `janitor-holographic` (optional local memory: the catalog plugin at a pinned commit; no Docker, no `service.yaml`) |
| `system/` | System administration: `janitor-system-health`, `janitor-maintenance`, `janitor-cleanup`, `janitor-file-organizer` |
| `projects/` | `janitor-project-create` (Creador de proyectos), `janitor-obreros` (drives the user's Claude Code / Codex) |
| `research/` | `janitor-repo-research` |
| `services/` | `janitor-honcho`, `janitor-firecrawl`, `janitor-n8n`, `janitor-lightrag`, `janitor-nocodb`, `janitor-waha` — each with `service.yaml` + `scripts/deploy.sh` |
| `integrations/` | `janitor-opendesign` (no Docker, no `service.yaml`: `janitor services` does not list it) |

`janitor/catalog.yaml` also offers upstream skills by purpose; this table lists only the fork's own.

Each skill contains `SKILL.md`, optional `scripts/`, and compose files scoped to
that service only. SKILL.md prose references its own files as
`${HERMES_SKILL_DIR}/...` so it works from any install tree.

### Adding a New Janitor Skill

1. Create `janitor/skills/<group>/janitor-<name>/` with a `SKILL.md` (name, description ≤ 60 chars, version, platforms, metadata).
2. Add scripts under `scripts/`. A Docker service also gets a `service.yaml` (`name`, `description`, `deploy`, `compose`, `url`, `containers` — all `janitor-*`).
3. Add its entry to `janitor/catalog.yaml` (purpose, platforms, templates); `python -m janitor.catalog check` must pass. A skill is only visible to an agent whose `janitor.skills` lists it.
4. Check that users can still discover it: `janitor-onboarding` reads `janitor/catalog.yaml`, so name the skill in its `SKILL.md` only when it needs a command of its own.
5. Add its tests under `tests/janitor/`.
6. Do NOT modify core Hermes files or built-in skills.
7. A skill that touches the user's files or system follows directive #19: plan first, user confirms, trash instead of delete, never `sudo`.

Retiring or renaming a skill changes its `janitor/catalog.yaml` entry; skills are read in place, so homes hold no copy to clean. If a change ever leaves something in existing homes, removing it is a layout migration (directive #10).

### User Workflow

Install the Janitor app (AppImage, Arch package, Windows NSIS installer or macOS
Apple Silicon dmg; macOS Intel is retired, decision D4; see
`docs/janitor/instalar-app.md`), open it, pick a provider (MiniMax is the
recommended one). Then, optionally (in a new terminal, so `~/.local/bin` is on
the PATH):

```bash
janitor                            # terminal (classic CLI), same home and sessions as the app
janitor --tui                      # full-screen TUI
janitor services list              # optional applications (Docker; not on Windows)
janitor services deploy honcho
```

### Old Terminal Installs

They are not upgraded. Uninstall them with
`docs/janitor/desinstalar-instalacion-antigua.md` and start from the app.

App installs of `0.21.5-janitor.N` (before the v1.0.4 sync) are a different case:
decision D3 (2026-12-12) is to reinstall from the new app over the same
`~/.janitor`, keeping configuration, memory and sessions with a prior backup,
conditioned on F10-33; a cut-off `0.21.5-janitor.7` keeps them from crossing on
their own (D3b, F10-35). Both are pending.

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
