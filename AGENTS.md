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

1. **ZERO-RENAMING POLICY**: Nunca hagas buscar-y-reemplazar de la palabra 'hermes' en el core. El motor subyacente se mantiene intacto para garantizar que el merge de cada release upstream funcione sin conflictos destructivos.
2. **CLI WRAPPER**: Las extensiones de Janitor heredan de `HermesCLI` en el paquete `janitor/` (lanzador: `janitor/cli.py`). No se modifica `cli.py` original. El console script `janitor` apunta a `janitor.cli:main`. El único módulo raíz es `janitor_version.py`, alias de `janitor.version` por el que lo importan los touchpoints del banner (directiva #12); no se le añade lógica. Los alias pre-1.0 (`janitor_cli.py`, `janitor_update_*.py`, `janitor_ext/`) se retiraron con las instalaciones antiguas (punto cero).
3. **SKILLS AISLADOS**: Toda skill Janitor vive en `janitor/skills/<grupo>/janitor-*/`, con grupos `core`, `system` (administración del equipo), `projects`, `research`, `services` (con Docker) e `integrations`. Cada skill tiene su entrada en `janitor/catalog.yaml` (directiva #19). Se cargan in place vía `skills.external_dirs` (`janitor.catalog.apply(home)` escribe una ruta absoluta por skill elegida en `janitor.skills`; la entrada heredada `${JANITOR_SKILLS_ROOT}`, que el lanzador aún exporta, solo se reconoce para reemplazarla) y nunca se copian a `~/.janitor/skills`. Los árboles `skills/` y `optional-skills/` son de upstream y no se tocan. Las skills de `services/` declaran un `service.yaml` (contenedores `janitor-*`, script de deploy) que consume `janitor services list|status|deploy|start|stop|uninstall`.
4. **TUI ISOLATION**: Los cambios visuales del TUI se inyectan vía el sistema de skins (`skin_engine.py`, skin `assets/janitor/sentry-janitor.yaml`) sin destruir la compatibilidad del protocolo JSON-RPC. No se hace hardcode en los componentes base del TUI; el único hook es el touchpoint `tui-branding-hook` (`branding.tagline` / `branding.vendor`). El desktop se personaliza en el overlay de build `apps/desktop-janitor/`, nunca reemplazando assets en `apps/desktop/`. El texto visible de la app (marca e idioma) se ajusta únicamente con las reglas de la directiva #17.
5. **NAMING CONVENTION (BRANDING)**: Todo contenedor Docker, red, volumen, servicio de sistema o aplicación de terceros que Janitor instale o configure en el futuro DEBE llevar obligatoriamente el prefijo `janitor-` (ej. `janitor-redis`, `janitor-network`). Sin excepciones.
6. **merge-auditor**: Cada merge debe ser auditado contra estas directivas. Si un PR introduce 'hermes' renombrado en archivos core, se rechaza automáticamente. El gate mecánico es `scripts/janitor-sync-verify.sh` (ver `MERGE_GUIDE.md`).
7. **tui-compilation**: Los cambios en el TUI requieren pasar `npm run build` Y `npm test` (vitest) ANTES de hacer commit. El pipeline CI de Janitor ejecuta esta habilidad como gate obligatorio.
8. **DEPENDENCIAS DE LA BASE**: La instalación base de Janitor NO requiere Docker, Honcho ni un proveedor de IA concreto. La memoria base es la integrada de Hermes (`MEMORY.md` + `USER.md` + `session_search`); `holographic` es el nivel opcional local y Honcho el avanzado. MiniMax es el proveedor **recomendado y preconfigurado**, no obligatorio: se elige en el primer arranque gráfico. La semilla `assets/janitor/config.yaml` contiene solo las diferencias de Janitor (idioma, skin, identidad, plugin, skills); todo lo demás se hereda de los valores por defecto de upstream, y no lleva valores personales (zona horaria, MCP de un proveedor). El nivel gratuito de Nous y cualquier flujo de cuenta de Nous quedan ocultos. Los instaladores por terminal que exigían Docker/Honcho/`MINIMAX_API_KEY` se retiraron (F5-02); la única vía de instalación es la app con `scripts/install.sh`. La instalación base tampoco lleva el navegador (Chromium de Playwright, `browser-use`): se descarga la primera vez que el agente navega, con aviso en español (decisión 2.10 del plan; tarea F1-29).
9. **APLICATIVOS OPCIONALES EXPLÍCITOS**: Honcho, n8n, LightRAG, NocoDB, WAHA, Firecrawl y Open Design son aplicativos opcionales. Ninguno se instala en la base; el usuario los agrega después, y solo entonces se pide Docker. Todos siguen un único patrón: una skill bajo `janitor/skills/services/` con `service.yaml` + `scripts/deploy.sh` que guía la instalación de forma conversacional y automática, administrables con `janitor services ...` y, en la app, desde la pantalla de servicios (plugin de escritorio). WAHA audita el WhatsApp personal del usuario en modo solo lectura: avisa de lo importante, no envía mensajes salvo orden directa, y su skill advierte que las conversaciones viajan al proveedor de IA elegido. Janitor no incluye Infisical ni AgentMemory en su stack.
10. **MIGRATION SUPPORT**: Las instalaciones antiguas por terminal (`~/.janitor/janitor-core`) no se migran ni se adoptan: se desinstalan (punto cero; `scripts/install.sh` se niega a instalar sobre ellas). El mecanismo queda para el futuro: el marcador `~/.janitor/.layout_version` y `LAYOUT_VERSION` en `janitor/home.py`, cuya base es la **v2** (la que `janitor/seed.py` sella en todo home nuevo). Hoy no hay pasos de migración: `janitor.migrations.auto_migrate`, que el lanzador ejecuta antes de arrancar Hermes, solo sella un home sin marcador. Cada reestructuración futura de `~/.janitor` sube `LAYOUT_VERSION`, añade su paso en `janitor/migrations/` y un script `scripts/migrate-*.sh` con `--dry-run`, y hace backup previo en `~/.janitor/.backup/` (incluida una copia consistente de `state.db` vía la API de backup de SQLite). Una migración nunca toca contenedores ni volúmenes Docker, `.env`, líneas del RC de shell ni unidades systemd, y conserva todo archivo que el usuario haya editado. La semilla nunca sobrescribe `config.yaml`, `SOUL.md` ni el skin que el usuario editó, ni toca `.env`.
11. **TEST PRUNING (TWO-TIER CI)**: Todo test Janitor vive en `tests/janitor/` — no hay listas que mantener sincronizadas. El gate de PR (`tests.yml :: test`) corre `scripts/janitor-sync-verify.sh --skip-tui --skip-desktop`: el overlay check (directiva #16) más `scripts/run_tests.sh tests/janitor/`. `janitor-ci.yml` corre el mismo directorio en `python-tests` (ubuntu) y en `os-compat` (macOS vía `scripts/run_tests.sh`, Windows vía `.venv/Scripts/python.exe -m pytest`; los tests `@pytest.mark.linux_only` se saltan fuera de Linux), además de los gates del TUI (`react-tests`) y del overlay desktop (`desktop-overlay`). El suite completo de upstream (~50k tests, salvo `tests/ci/`, que asserta sobre los workflows podados, y los pocos tests deseleccionados en el propio job que chocan con el fork por diseño, como los de descubrimiento de plugins que ven el entry point `janitor`) se ejecuta en el job `upstream-sync-verify`, y su suite e2e (`tests/e2e/`) en el job `e2e`; ambos corren en `workflow_dispatch` (manual) o automaticamente en push a `main` cuyo commit message matche `chore(sync):`, `fix(sync):`, o merge de un branch `upstream-sync-*`. **Razon**: upstream ya valida su propio test suite antes de que cualquier commit llegue al fork. **NO** se borran los archivos de test upstream del arbol — permanecen disponibles para que `upstream-sync-verify` los corra. **NO** se deshabilita el `test` job para que ejecute la suite completa, eso revierte esta directiva.
12. **TEST ASSERTION BRANDING**: Toda aserción de test que compare contra el string del banner CLI (e.g. output de `--version`, el titulo del welcome banner) DEBE assertar sobre `THE JANITOR` / `THE JANITOR v`, NO sobre `Hermes Agent` / `Hermes Agent v`. El touchpoint `banner` re-aplica el string del banner Janitor en `hermes_cli/banner.py` (`format_banner_version_label`), `hermes_cli/_startup_fast.py` (fallback) y `hermes_cli/cli_render.py` (rama rápida de `_build_compact_banner`, que upstream sacó de `cli.py` en v2026.9.24), pero los tests upstream siguen hardcodeando el string upstream. Cuando un nuevo test upstream introduzca el literal `Hermes Agent`, actualizar la aserción a `THE JANITOR` en el mismo commit, añadir un comentario inline que apunte a esta directiva y declarar el archivo en el touchpoint `banner` de `janitor/overlay.yaml`.
13. **JANITOR UPDATE FLOW**: Both `janitor update` entry points — the early intercept in `janitor/cli.py` (`if sys.argv[1] == "update"`, via `janitor/update_bootstrap.py`) and the monkey-patched `cmd_update` (`janitor/cli.py:_janitor_cmd_update`) — delegate to a single shared core in `janitor/update_core.py:run_janitor_update(args)`. The messaging `/update` command reaches the same early intercept: the Janitor plugin wraps `gateway.slash_commands._spawn_detached_update` (`janitor/plugin/gateway_update.py`) so the gateway spawns `python -m janitor.cli update --gateway` instead of upstream's `hermes_cli.main update` (POSIX only; on Windows upstream ignores the argv). Any change to the update flow (pre-check, fetch, pull, fallback, post-pull validation, dependency install, stash handling, error recovery) lives in `janitor/update_core.py`. The entry-point shells may ONLY print their branding banner and call the core. Rationale: the previous two-path design led to silent divergence — one path had a `git pull --ff-only` failure with no recovery because it lacked the `git reset --hard origin/main` fallback. Helpers from `hermes_cli.main` are imported lazily inside the core so the early intercept still works on a partially-broken venv. The core claims upstream's shared update marker (`hermes_cli/update_lock.py`, also used by `hermes update`, the dashboard and the desktop/Tauri updaters) and refuses with exit code 2 while another live update holds it; `--check` stays lock-free, and an unimportable lock module degrades to an unlocked update. The `~/.janitor` layout migration is NOT part of the update flow: the code that pulls a release is the previous release's, so the new launcher migrates on first start (directive #10). **Pinned updates (plan `docs/janitor/plans/actualizacion-automatica.md`, F9-12):** `janitor update --commit <sha>` installs exactly that commit instead of the branch tip; the core accepts it only if `origin/<branch>` contains it, checked before anything changes, and never goes back to a commit HEAD is already past. The desktop app passes the commit of its signed release manifest; the app half of that hand-off (install the new app before the engine, reopen always) is the fork-only `scripts/desktop-update/janitor-app.sh`, sourced by `posix.sh`. **Release channel (owner decision, 2026-11-24): tagged versions only.** The channel is the branch `stable` (`janitor/release_channel.py::RELEASE_BRANCH`, the single source the engine, the installer default, the desktop build patches and the release workflow read). Only `janitor-desktop-release.yml` moves it, fast-forward, to the commit of a pushed `v…` tag that is already on `main`, and only as its last step, after the files and the signed manifest are published and verified (F9-14); `janitor update` (app, terminal, Telegram `/update`), the passive banner probe and the app all follow `stable`, and with no `stable` on origin they report that nothing has been released instead of failing. A merge to `main` is NOT a delivery: tagging is, and only the project owner orders a `v…` tag — no agent creates or moves a tag, and nobody pushes to `stable` by hand (plan §2.10, task F1-28).
14. **MONKEY-PATCH SIGNATURE INVARIANTS**: `janitor/cli.py` monkey-patches upstream callables at import / launch time (currently: `argparse.ArgumentParser.__init__`, `hermes_cli.main.cmd_update`, `hermes_cli.tips.TIPS` / `get_random_tip`, the constant `hermes_cli.banner._UPDATE_BRANCH` (touchpoint `update-channel`, set by `janitor.release_channel.apply_to_engine()` from the launcher and from the plugin's `register()`), and — from the plugin, not the launcher — `gateway.slash_commands._spawn_detached_update` (directive #13); the tips patch is also applied by the Janitor plugin's `register()` so that gateways and other processes not started by the launcher get it. Gateway subcommands hand off with `exec` to `python -m hermes_cli.main` after the launcher's seeding and env exports, so the long-running process has a command line upstream's discovery recognises). Each wrapper's signature MUST stay compatible with the upstream function it replaces — it must accept every parameter the original accepts. When upstream adds a parameter to a patched function, the sync merge adopts the new callee signature AND the new caller, but never touches `janitor/` (fork-only), so the wrapper silently keeps the old signature and crashes at runtime with `TypeError: ... takes 0 positional arguments but 1 was given`. Upstream tests mock the patched functions and never import the launcher, so only our test catches it. **Enforcement**: `tests/janitor/test_janitor_monkeypatch_signatures.py`. When a sync breaks this test, update the wrapper signature in `janitor/cli.py` to match — do NOT weaken the test. Prefer a plugin hook or skin key over a new monkey-patch.
15. **POST-SYNC DUPLICATE DEFINITION AUDIT**: When both the Janitor fork and upstream add a method or function with the same name to the same scope, a sync merge can leave both non-conflicting additions in place. Python's "last definition wins" rule then silently shadows the first, which can change a method from `async` to `sync` while callers still `await` it — producing `TypeError: object NoneType can't be used in 'await' expression` at runtime. **Real-world impact**: the v2026.7.7.2 sync (merge `83d4f8d62`) left duplicate `_refresh_agent_cache_message_count` definitions in `gateway/run.py` and every Telegram message crashed AFTER generating the correct response; the v2026.8.13 audit found more in `cron/`, `tools/`, `agent/`, `hermes_cli/` and `tui_gateway/`. Since v2026.9.24 upstream splits `GatewayRunner` into mixins, so the method now lives in `gateway/run_agent_cache.py` (callers in `gateway/run_turn.py`) and the Janitor cache-refresh touchpoint is retired — the gateway holds an `AsyncSessionDB`, so upstream's direct `await` is correct. **Enforcement**: `tests/janitor/test_janitor_no_duplicate_methods.py` scans the top-level core modules and every core package (`agent/`, `tools/`, `cron/`, `hermes_cli/`, `gateway/`, `tui_gateway/`, `plugins/`) for duplicate class methods (excluding `@property`/`@.setter` pairs) and duplicate module-level functions, and locks `_refresh_agent_cache_message_count` as a single `async` definition across the whole `gateway/` package, resolved as a coroutine on `GatewayRunner` and always awaited by its callers. Upstream's intentional PLUGIN-COMPAT chained module `__getattr__` pairs are listed in `_UPSTREAM_KNOWN_DUPLICATES`. When a sync breaks this test, keep the correct definition (usually the one with the more complete logic) and delete the other — do NOT weaken the test.
16. **OVERLAY INVENTORY**: `janitor/overlay.yaml` declares every divergence from upstream: `fork_paths` (zonas exclusivas del fork: `janitor/`, `assets/janitor/`, `apps/desktop-janitor/`, `tests/janitor/`, `docs/janitor/`, scripts y workflows Janitor) and `touchpoints` (each in-place edit of an upstream file, with `why`, `verify` and `merge: ours|reapply`). `python -m janitor.overlay check` fails on any undeclared difference against `upstream.base`, so merge residue cannot survive silently. Editing an upstream file requires declaring it as a touchpoint in the same PR, with a behavioral check in `tests/janitor/test_janitor_overlay_contract.py` when `verify: test:<id>`. Generic hooks worth upstreaming are marked `upstream_candidate: true` (see `docs/janitor/upstream-candidates.md`).
17. **MARCA E IDIOMA AL COMPILAR**: El usuario no debe ver la palabra «Hermes» ni texto en inglés en el uso normal de la app. Como la directiva #1 prohíbe renombrar el core, el reemplazo ocurre **al compilar**: `apps/desktop-janitor/scripts/build.mjs` aplica las reglas de `apps/desktop-janitor/brand/` (Hermes → Janitor, comando `hermes` → `janitor` en instrucciones, traducción de menús y avisos del sistema, origen de instalación, home `~/.janitor`, español por defecto) sobre una lista explícita de archivos de `apps/desktop/`, compila y **revierte cada archivo**. El árbol del repo queda idéntico a upstream. Una prueba falla si queda «Hermes» en el texto visible en español fuera de la lista de excepciones declarada, de modo que cada frase nueva de upstream se detecta en la sincronización. Los textos que no pasan por ese build (mensajes de gateway en `locales/es.yaml`, TUI) se cubren con touchpoints declarados (directiva #16). Se acepta que permanezcan rutas, variables `HERMES_*`, registros y nombres de servicios de terceros.
18. **IDENTIDAD Y PÚBLICO (INVARIANTE DE PRODUCTO)**: Janitor es sarcástico, rudo, directo y sin filtro; corrige e insulta al usuario cuando pide algo estúpido. Es la característica principal del producto y **no se suaviza**: ningún agente propone un tono «respetuoso», una identidad nueva ni personalidades neutras. Su alcance es **toda la tecnología** (equipos, sistemas, redes, infraestructura, seguridad, proyectos, código), no solo código. El público son personas técnicas hispanohablantes. El **español es obligatorio** en toda superficie visible. El TUI se conserva completo (skin `sentry-janitor`, banner, caras, frases de «pensando», saludo, despedida, `janitor/tips_es.py`) y el comando `janitor` sigue abriéndolo; esas frases viven solo en el terminal, la app de escritorio hereda del skin únicamente los colores (una frase del personaje bajo el banner de bienvenida de la app está decidida por el dueño el 2026-12-12 y pendiente de implementar, tarea F1-34; al implementarla, esta frase se matizará). Las reglas operativas de `SOUL.md` (confirmar antes de mutar, usar la skill disponible, delegar) se mantienen.
19. **AGENTES Y SKILLS POR PERFIL**: Un agente Janitor es un perfil de Hermes. Hay un agente principal (Janitor) y especialistas opcionales por plantilla (Investigador, Creador de proyectos, Constructor). Los perfiles nacen **sin** el paquete de skills de upstream (marcador `.no-bundled-skills`, solo esenciales) y reciben skills de un catálogo Janitor organizado por propósito; ninguna skill se activa por defecto solo porque upstream la añada. No se crean sistemas de agentes paralelos a los perfiles (`janitor/agents.py` y `janitor/opencode/` se retiraron en F2-04). Los **obreros** (decisión del dueño, 2026-11-25; `docs/janitor/plans/obreros-claude-codex.md`) no son agentes: son los programas de código que el usuario ya tiene instalados y con sesión iniciada (Claude Code, Codex), que un perfil dirige a través de `janitor/obreros/`; no tienen memoria ni identidad propias, Janitor ejecuta el binario del usuario sin modificar y nunca lee ni copia sus credenciales, la función se activa de forma explícita y no lleva marcas ajenas en el nombre. Toda skill que toque archivos o el sistema del usuario muestra lo que va a hacer antes de hacerlo y envía a la papelera en lugar de borrar. La app no ofrece el Skills Hub ni el catálogo de plugins de Hermes (páginas externas con marca Hermes que permiten instalar fuera del catálogo): se ocultan al compilar (decisión 2.10 del plan; tarea F1-30). Los **proyectos** (fuente de verdad: `docs/janitor/plans/proyectos.md`; código en `janitor/proyectos/`) son las subcarpetas directas, no ocultas y que no son enlaces, de una única carpeta de proyectos por instalación; su estado vive en la raíz de Janitor (`~/.janitor/proyectos.yaml`, con bloqueo), no por perfil. La ficha del repo (`<proyecto>/.janitor/proyecto.yaml`) es texto ajeno: solo sugiere, no elige agentes ni autoriza nada. Un proyecto se **adopta** de forma explícita tras ver lo que declara su ficha y qué archivos de instrucciones puede cargar el motor (que el agente pueda adoptarlo cuando el usuario se lo pida en la conversación, enseñando antes la ficha y con su confirmación —y qué archivos de instrucciones cargará el motor, añadido por coherencia con este contrato de adopción—, está decidido por el dueño el 2026-12-12 y pendiente de implementar, tarea F8-30; hoy las skills se lo prohíben); si la ficha cambia, queda «por revisar» hasta que se acepte de nuevo. Editar la ficha no es adoptar; retirar no borra nada del disco. Git se lee sin ejecutar nada del repositorio: la rama sale solo de `HEAD`, sin lanzar procesos ni leer `.git/config`. Un nombre de proyecto es un solo tramo de ruta y se comprueba contra el disco como carpeta propia, nunca un enlace. La pestaña no ofrece abrir chat en un proyecto que no esté adoptado o que esté «por revisar» (decisión 7.13). Solo un proyecto adoptado y sin cambios por revisar añade al prompt una sección con su nombre, carpeta, el rol del agente y la ficha si la hay (sección `janitor.proyecto`, tope de 1.500 caracteres), y solo a los agentes de su **equipo**: perfiles que ya existen, cada uno con un rol (por defecto, el principal). La ficha no cambia identidad, tono ni reglas (directiva #18). Solo con backend local. La app muestra un único «Proyectos», la pestaña del plugin de escritorio: el agrupado por proyecto de upstream se oculta al compilar (reglas P18 de `apps/desktop-janitor/brand/hidden-surfaces.mjs`) y su escaneo de repos queda apagado en la semilla (`desktop.repo_scan_enabled: false`); «Sesiones» muestra por defecto las de todos los agentes. **Skills de un proyecto** (F8-16; `janitor/proyectos/skills.py`, `janitor/plugin/proyectos_skills.py`): las que trae el repo de un proyecto adoptado (`.hermes/skills/`, `.agents/skills/`) no salen del catálogo, y hoy el código las ofrece así: el motor no las lee del repo (la semilla pone `skills.project_discovery: false`, y Janitor se niega a aprobarlas o servirlas mientras un agente del equipo tenga esa carga encendida o no tenga `config.yaml`, confíe en una ruta que solape el proyecto en `skills.trusted_project_dirs` o tenga en `skills.external_dirs` una carpeta que solape sus carpetas de skills; un home sembrado antes de esa línea la tiene encendida y hay que apagarla a mano). Solo el usuario, desde la app, aprueba una copia en `~/.janitor/proyectos-skills/<id>/<versión>/`, comprobada contra lo que vio y pasada por el escáner de upstream («dangerous» rechaza la aprobación entera). El plugin registra esa copia como `janitor:<id>--<nombre>` solo en los agentes del equipo, la anuncia con la sección `janitor.proyecto_skills` (tope de 1.200 caracteres) solo en sesiones de ese proyecto y bloquea con una guardia `pre_tool_call` el `skill_view` del chat en cualquier otra sesión. Un cambio en el repo deja las skills «por revisar» y se sigue sirviendo la copia aprobada; retirar la aprobación o la adopción manda la copia a `~/.janitor/proyectos-skills/.papelera/`. **Límites declarados:** tres vías del motor cargan la copia aprobada sin pasar por la guardia, también fuera de la carpeta del proyecto — un trabajo programado con `skills=[…]` (que el propio agente puede crear con `cronjob`), las skills precargadas de una sesión y la skill automática de un canal del gateway —; por ellas nunca llega el repo vivo ni a un agente fuera del equipo. La comprobación de que la copia no se editó a mano es detección de descuidos, no una defensa contra quien escribe en `~/.janitor`. **Excepción a esta directiva** (aprobada por el dueño el 2026-12-12; decisión 7.6 de `proyectos.md`): las skills del repo de un proyecto adoptado pueden llegar a los agentes del equipo sin pasar por el catálogo Janitor, solo en las condiciones de este párrafo: copia aprobada por el usuario desde la app, comprobada contra lo que vio y pasada por el escáner, servida solo a los agentes del equipo y anunciada solo en sesiones de ese proyecto. Los límites declarados quedan aceptados (el motor no se toca para cerrarlos) y un escaneo «dangerous» rechaza la aprobación entera. Un botón en la app para apagar la carga nativa en homes existentes está decidido por el dueño el 2026-12-12, pendiente de implementar (tarea F8-27). **«Crear agente para este proyecto»** (F8-17): en un proyecto adoptado y sin ficha por revisar, la app enseña un plan y, al confirmarlo con la misma vista, crea un especialista de la plantilla `constructor` con memoria vacía y lo añade al equipo con su rol. No se copia ninguna clave, cabecera ni URL del principal (el perfil se crea desde una semilla desechable): por lista blanca solo el nombre del modelo y el de un proveedor que trae el motor (`profile_templates.model_for_new_agent`); si ese proveedor necesita clave, el usuario se la configura con `janitor -p <agente> model`. Con un proveedor personalizado, o sin un modelo que se pueda copiar, no se copia nada y el agente arranca con el modelo preconfigurado de Janitor, sin clave; el plan de la app lo dice antes de crear. La pantalla Agentes y `janitor plantillas crear` sí copian la clave del proveedor del principal. Hoy un nombre que ya existe da un error que manda a «Equipo», sin pisar el agente ni añadirlo solo. Decidido por el dueño el 2026-12-12, pendiente de implementar: copiar siempre la clave del proveedor, también en «Crear agente para este proyecto» (tarea F8-28; extenderlo a `janitor profile create`, vía que la pregunta nombraba entre las que hoy no copian, es interpretación de Claude), y proponer otro nombre libre si el elegido ya existe (tarea F8-29).
20. **PROTOCOLO DE TRABAJO ENTRE AGENTES**: El trabajo del replanteo se ejecuta por tareas del tablero de `docs/janitor/plans/janitor-desktop-app.md`. Cada tarea tiene un alcance de archivos explícito; dos agentes nunca escriben los mismos archivos a la vez. Quien toma una tarea la marca en el tablero, trabaja solo dentro de su alcance, corre las verificaciones indicadas y deja evidencia (comando + resultado). Ninguna tarea se da por hecha por el informe de quien la ejecutó: un revisor distinto lee el diff y vuelve a correr las pruebas antes de marcarla como auditada. Lo no verificado se anota como no verificado. Una decisión de producto registrada en el plan no se reabre sin el dueño del proyecto.

---

## Janitor Architecture (1.0 — thin fork + Janitor layer)

### Philosophy

Janitor is a thin fork: the Hermes core stays as close to upstream as the
touchpoints in `janitor/overlay.yaml` allow, and everything Janitor-specific
lives in fork-only directories. The desktop app installs the engine and seeds a
functional agent (identity, configuration, skin); memory is Hermes' built-in
one, and Honcho is an optional service.
Everything else is delivered as opt-in skills and services.

### Layout

| Path | Role |
|------|------|
| `janitor/cli.py` | `janitor` launcher: `HERMES_HOME=~/.janitor`, skin, layout migration, update intercept |
| `janitor/home.py` | `~/.janitor` and install-tree locations, `LAYOUT_VERSION` (directive #10) |
| `janitor/update_core.py`, `janitor/update_bootstrap.py` | Update flow (directive #13) |
| `janitor/release_channel.py` | Release channel: branch `stable`, tag check for the release workflow (directive #13) |
| `janitor/version.py`, `janitor_version.py` | Display version (`+janitor.N` → `-janitor.N`); the root module is its alias (directive #2) |
| `janitor/migrations/` | `~/.janitor` layout migrations (directive #10) |
| `janitor/plugin/` | Hermes plugin (`plugins.enabled: [janitor]`): Telegram `/start` + avatar, language and project (`janitor.proyecto`) prompt sections, approved project skills (`proyectos_skills.py`: registration, `janitor.proyecto_skills` section, `skill_view` guard), messaging `/update` routed to `janitor update` (`gateway_update.py`), obreros tools (`obreros.py`), CLI commands `janitor services`, `janitor plantillas`, `janitor obreros` |
| `janitor/desktop_plugin/` | App plugin delivered into the home by the seed: `plugin.js` (**Servicios**, **Skills** and **Agentes** screens, **Proyectos** tab) and its backend routes at `/api/plugins/janitor/` (`api.py`, `perfiles.py`, `proyectos.py`) |
| `janitor/proyectos/` | Projects engine (plan `proyectos.md`): projects folder, ficha, adoption with fingerprint, team with roles, sessions across agents, prompt section, mirror into upstream's project list, task list, `janitor proyectos` command, project skills by approved copy (`skills.py`); state in `~/.janitor/proyectos.yaml`, approved copies in `~/.janitor/proyectos-skills/` |
| `janitor/profile_templates.py`, `janitor/templates/` | Specialist templates (`investigador`, `creador-proyectos`, `constructor`) for `janitor plantillas list` and `janitor plantillas crear`; `constructor` is also the template of «Crear agente para este proyecto», which creates without copying keys (directive #19) |
| `janitor/obreros/` | Obreros: drives the user's own Claude Code / Codex (directive #19) |
| `janitor/locales/`, `janitor/language.py`, `janitor/tips_es.py` | Spanish engine copy (`es.yaml` overlay), output-language prompt, Spanish tips |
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
and runs it by stages; the engine lands in `~/.janitor/hermes-agent` (venv in
`~/.janitor/hermes-agent/venv`; on Windows `%USERPROFILE%\.janitor\hermes-agent`),
the `janitor` command in `~/.local/bin` (Windows: `%USERPROFILE%\.janitor\bin`),
and the backend starts as `python -m janitor.cli serve`. `janitor/seed.py` seeds a **new** home with only:
- `~/.janitor/config.yaml` — minimal seed (Janitor's differences; `_config_version` from upstream defaults)
- `~/.janitor/SOUL.md` — agent persona
- `~/.janitor/skins/sentry-janitor.yaml` — visual theme
- `~/.janitor/.no-bundled-skills` — the home does not receive upstream's skill pack

It also stamps `.layout_version` (directive #10), and every start refreshes the
app plugin (`janitor/desktop_plugin/`) in the home, backing up any copy of its
files the user edited before replacing it. It never touches `.env` and never
overwrites `config.yaml`, `SOUL.md` or the skin once the user edited them. **Nothing
else is deployed by default**: no Docker, no Honcho, no services (directives #8, #9).

The old terminal installers (layout `~/.janitor/janitor-core` + `.venv`) are
retired: such a home is not adopted, and `scripts/install.sh` refuses to install
over it until the user uninstalls it.

### Skill Hierarchy

| Group | Skills |
|-------|--------|
| `core/` | `janitor-onboarding` (orientation guide) |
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

Install the Janitor app (AppImage, Arch package, Windows installer or macOS dmg;
see `docs/janitor/instalar-app.md`), open it, pick a provider (MiniMax is the
recommended one). Then, optionally:

```bash
janitor                            # terminal (classic CLI), same home and sessions as the app
janitor --tui                      # full-screen TUI
janitor services list              # optional applications (Docker; not on Windows)
janitor services deploy honcho
```

### Old Terminal Installs

They are not upgraded. Uninstall them with
`docs/janitor/desinstalar-instalacion-antigua.md` and start from the app.

---

# Hermes Agent - Development Guide

Instructions for AI coding assistants and developers working on the hermes-agent codebase.
This root file holds only what applies everywhere. Each area has its own `AGENTS.md` (aim for
~8k chars; `agent/subdirectory_hints.py` delivers up to 32k and truncates head/tail with a warning
past that); see the **routing table** at the end and read the area file before editing in that area.

**Never give up on the right solution.**

## What Hermes Is

Hermes is a personal AI agent that runs the same agent core across a CLI, a messaging
gateway (Telegram, Discord, Slack, ~20 platforms), a TUI, and an Electron desktop app. It
learns across sessions (memory + skills), delegates to subagents, runs scheduled jobs, and
drives a real terminal and browser. It is extended primarily through **plugins and skills**,
not by growing the core.

Two invariants shape almost every design decision and are the lens for reviewing any change:

- **Per-conversation prompt caching is sacred.** A long-lived conversation reuses a cached
  prefix every turn. Anything that mutates past context, swaps toolsets, reloads memories, or
  rebuilds the system prompt mid-conversation invalidates that cache and multiplies the user's
  cost. We do not do it; the ONE exception is context compression. Slash commands that mutate
  system-prompt state (skills, tools, memory) must be **cache-aware**: default to deferred
  invalidation (takes effect next session) with an opt-in `--now` flag (`/skills install --now`
  is the canonical pattern).
- **The core is a narrow waist; capability lives at the edges.** Every model tool is sent on
  every API call, so the bar for a new *core* tool is high. New capability should arrive as a
  CLI command + skill, a service-gated tool, or a plugin — not as core surface.

## Contribution Rubric — What We Want / What We Don't

The project's intent layer. It serves humans aiming a contribution AND the automated triage
sweeper, which may only close on `implemented_on_main`, `cannot_reproduce`, or `incoherent`.
Taste-based "out of scope" closes are a human maintainer's call; the sweeper's job is to
recognize design intent and *avoid wrongly closing a legitimate contribution*.

Read the balance right: Hermes ships a **lot**. Most merges are bug fixes to reported
behavior, and the product surface (platforms, providers, models, desktop/TUI features)
expands aggressively on purpose. The restraint below targets the **core agent + model tool
schema**, the one place where every addition is paid for on every API call. "Smallest
footprint" governs *how a capability is wired into the core*, not whether the product may
grow: expansive at the edges, conservative at the waist.

### What we want

- **Fix real bugs, well.** Reproduce the symptom on current `main`, point to the exact line
  where it manifests, and fix the whole bug class — sibling call paths included.
- **Expand reach at the edges.** New adapters, channels, providers, models, desktop/TUI/
  dashboard features land routinely, including large ones — as long as they integrate with
  the existing setup/config UX (`hermes tools`, `hermes setup`, auto-install) rather than
  bolting on a raw env var.
- **Refactor god-files into clean modules.** Huge mechanical `+N/-N` extraction PRs are
  wanted work. "Every line traces to the request" applies to *feature* PRs; a declared
  refactor's request IS the extraction.
- **Keep the core narrow.** Prefer, in order: extend existing code → CLI command + skill →
  service-gated tool (`check_fn`) → plugin → MCP server in the catalog → new core tool (last
  resort). See the Footprint Ladder.
- **Extend, don't duplicate.** Check whether existing infrastructure covers the use case
  before adding a module/manager/hook. When 3+ open PRs integrate the same *category*
  (memory backends, providers, notifiers), design an ABC + orchestrator, wrap the existing
  built-in as the first provider, and turn the competing PRs into plugins against it.
- **Behavior contracts over snapshots.** Tests assert how two pieces of data relate, never
  freeze a current value (see Testing).
- **E2E validation, not just green unit mocks.** Anything touching resolution chains, config
  propagation, security boundaries, remote backends, or file/network I/O must exercise the
  real path with real imports against a temp `HERMES_HOME` — two of them (A→B→A) when the
  change touches profile scope. Mocks hide integration bugs.
- **Cache-, alternation-, and invariant-safe.** Preserve prompt caching, strict role
  alternation (never two same-role messages in a row; never a synthetic user message injected
  mid-loop), and a system prompt byte-stable for the life of a conversation.
- **Contributor credit preserved.** Salvage external work by cherry-picking (rebase-merge) so
  authorship survives; build on top rather than reimplementing.

### What we don't want (rejected even when well-built)

- **Speculative infrastructure.** Hooks/callbacks/extension points with no concrete consumer.
  Adding a hook is easy; removing one after plugins depend on it is hard. A hook with a real,
  stated use case is NOT speculative even if the consumer ships separately.
- **New `HERMES_*` env vars for non-secret config.** `.env` is for secrets only. Behavioral
  settings (timeouts, thresholds, flags, display prefs) go in `config.yaml`; bridge to an
  internal env var in code if the mechanism needs one. Reject "set X in your .env" docs
  unless X is a credential.
- **A new core tool when terminal + file (or a skill) already do the job.** If the only
  barrier is file visibility on a remote backend, fix the mount, not the toolset.
- **Lazy-reading escape hatches on instructional tools.** No `offset`/`limit` pagination on
  tools that load content the agent must read fully (skills, prompts, playbooks) — models
  read page 1 and skip the rest.
- **"Fixes" that destroy the feature they secure.** Read the original intent
  (`git log -p -S`) before restricting behavior; find a fix that preserves the feature.
- **Outbound telemetry / usage attribution without opt-in gating.** No analytics,
  third-party identifier tagging, or attribution tags until a generic user-facing opt-in
  (config gate + setup prompt + `hermes tools` toggle) exists. Park behind a label.
- **Change-detector tests, cache-breaking mid-conversation, dead code wired in without E2E
  proof, plugins that touch core files.** Plugins work within the ABCs/hooks we provide; if
  one needs more, widen the generic plugin surface, never special-case it in core.
- **Third-party products integrated into the core tree.** Observability backends, vendor
  SaaS connectors, analytics dashboards, and other "someone else's product" plugins do NOT
  land under `plugins/` — every one becomes our burden against a fast-moving core for a
  backend we don't own. Ship as a **standalone plugin repo** (`~/.hermes/plugins/` or pip
  entry point), promoted in the Nous Research Discord `#plugins-skills-and-skins`. This is a
  coupling decision, not a quality bar; such PRs are closed with a pointer to publish.

### Before you call it a bug — verify the premise (and when NOT to close)

The most common reason a well-written PR is closed is a **wrong premise** or treating an
**intentional design as a gap**. These patterns tell a reviewer what to scrutinize and tell
the sweeper when a PR is NOT safe to close (when in doubt, leave it open for a human):

- **"Intentional design, not a gap."** Ask whether the isolation IS the design. Profiles are
  independent islands on purpose: a PR adding live config inheritance from the default
  profile was closed because coupling profiles is exactly what the design prevents (`--clone`
  already covers "start from my default"). Read `git log -p -S "<symbol>"` before assuming
  something is unfinished.
- **"The premise doesn't hold against how X actually works."** Trace the real runtime before
  accepting a rationale. Real closes: a rate-limit "re-probe during cooldown" PR (the breaker
  trips only on a *confirmed-empty* bucket, so re-probing hammers a bucket proven empty); a
  usage fix whose new branch **never executes** because an earlier guard already popped the
  state. If you can't point to the exact line where the bug manifests AND show the fix changes
  that line's behavior, the premise is unverified.
- **"The absence was deliberate."** Restoring "missing" `__init__.py` files made a test tree
  importable as a dotted package that shadowed the real plugin and deleted its `register()`
  at import time. The omission was load-bearing.
- **"Overreached / resurrected an approach we moved past."** Scope creep beyond the agreed
  base, or reviving a direction maintainers closed, is rejected even when it works. Offer the
  rest as a focused follow-up.

Throughline: **verify the claim AND the intent against the codebase before writing or merging
a fix.** A reproduction on current `main` plus a line-level account beats a plausible
rationale. When unsure about intent, asking is cheaper than shipping a fix that fights the
design.

### The Footprint Ladder (new capability decision)

Choose the highest (least-footprint) rung that correctly solves the problem:

1. **Extend existing code** — a variation of something that exists. Zero new surface.
2. **CLI command + skill** — config/state/infra expressible as shell commands; the agent runs
   `hermes <subcommand>` guided by a skill. Default for subscriptions, scheduled tasks,
   service setup (`hermes webhook`, `hermes cron`, `hermes tools`).
3. **Service-gated tool (`check_fn`)** — needs structured params/returns AND only appears when
   a prerequisite is configured (Home Assistant tools, memory-provider tools). This rung gates
   reachability/opt-in process-wide; a capability that varies per SESSION (who is watching) is
   a named toolset folded in by the toolset resolver, not a `check_fn` — see "Surface capability
   is a property of the SESSION" below.
4. **Plugin** — third-party/niche/user-specific; lives in `~/.hermes/plugins/` or a pip
   package, discovered at runtime.
5. **MCP server (in the catalog)** — genuinely a tool but not core-fundamental. Zero permanent
   core-schema footprint, reusable by any MCP host, reached via the built-in MCP client.
6. **New core tool** — only when fundamental, broadly useful to nearly every user, and
   unreachable via terminal + file or an MCP server (terminal, read_file, web_search,
   browser_navigate).

### Surface capability is a property of the SESSION, never of the process env

A tool that works only because of *who is on the other end* (desktop panes, in-app browser,
message reactions, Projects) must resolve availability from the **session's own source**, not
from an env var on the backend. Client and backend are separate machines: the desktop app may
drive a locally spawned backend, one over SSH, one behind URL + token, or Hermes Cloud, and
only the first two carry `HERMES_DESKTOP=1`. An env-keyed gate is a silent no-op on the other
topologies — the tool is stripped from the schema while the platform hint tells the model it
is "inside the Hermes desktop app". The pattern:

- **The toolset is the surface gate.** Keep such tools off `_HERMES_CORE_TOOLS` and in a named
  toolset (`desktop_ui`, `project`); the GUI gateway's `_load_enabled_toolsets(platform)`
  folds it in when the session's platform says GUI. One resolver, every topology.
- **`check_fn` answers reachability or opt-in, not surface.** "Is the bridge wired?" — fine.
  "Was I spawned by Electron?" — not. `check_fn` results are TTL-cached process-wide
  (`tools/registry.py`); a per-session answer does not belong there.
- **Ask which identity you mean.** `HERMES_DESKTOP=1` legitimately means "this backend was
  spawned by the app" (cron ticker, web-dist handling). It does NOT mean "a GUI is watching";
  the embedded terminal pane (`hermes --tui` against that backend) is the counterexample.

Test: if the capability still makes sense with the client on another machine, it is
session-scoped. Assert the GUI session gets the tool **with the env var absent**.

## Development Environment

```bash
source .venv/bin/activate   # or: source venv/bin/activate
```
`scripts/run_tests.sh` probes `.venv`, then `venv`, then `$HOME/.hermes/hermes-agent/venv`
(worktrees sharing the main checkout's venv).

## Project Structure

Counts shift constantly; the filesystem is canonical. Load-bearing entry points:

```
hermes-agent/
├── run_agent.py          # AIAgent facade; the turn loop lives in agent/turn_*.py
├── model_tools.py        # Tool orchestration, discover_builtin_tools(), handle_function_call()
├── toolsets.py           # TOOLSETS dict, _HERMES_CORE_TOOLS
├── cli.py                # HermesCLI (REPL, slash dispatch) + hermes_cli/cli_*_mixin.py
├── hermes_state.py       # SessionDB facade; hermes_state_*.py siblings
├── hermes_constants.py   # get_hermes_home(), display_hermes_home() — profile-aware paths
├── hermes_logging.py     # agent.log / errors.log / gateway.log (profile-aware)
├── batch_runner.py       # Parallel batch processing
├── agent/                # turn_*.py loop phases, providers, memory, compression, prompt builder
├── hermes_cli/           # CLI subcommands, setup, config, plugins loader, skins, updater
│   └── web_routers/      # Dashboard FastAPI routers (one per surface); web_server.py mounts them
├── tools/                # Tool implementations, auto-discovered via tools/registry.py
│   └── environments/     # Terminal backends (local, docker, ssh, modal, daytona, singularity)
├── gateway/              # run.py facade + run_*.py phases + session*.py + platforms/
│   ├── platforms/        # One adapter per platform; see platforms/ADDING_A_PLATFORM.md
│   └── builtin_hooks/    # Always-registered gateway hooks (extension point; none shipped)
├── plugins/              # memory/, context_engine/, model-providers/, kanban/, image_gen/, ...
├── skills/               # Built-in skills (by category)   optional-skills/: shipped, not active
├── ui-tui/               # Ink (React) terminal UI — `hermes --tui`
├── tui_gateway/          # Python JSON-RPC backend for TUI + Desktop — server.py + methods_*.py
├── apps/desktop/         # Electron desktop app (+ apps/shared JSON-RPC client)   web/: dashboard SPA
├── acp_adapter/          # ACP server (VS Code / Zed / JetBrains)
├── cron/                 # jobs.py + scheduler.py (+ scheduler_*.py)
├── evals/                # Offline benchmarks (codebase_navigability/, compaction/, ...)
├── scripts/              # run_tests.sh, release.py, check_compat_pointers.py, ci/
├── website/              # Docusaurus docs (developer-guide/ holds the long-form area docs)
└── tests/                # Pytest suite (~39k tests / ~3.7k files, Sep 2026)
```

**User state:** `~/.hermes/config.yaml` (settings), `~/.hermes/.env` (secrets only),
`~/.hermes/logs/` (`agent.log` INFO+, `errors.log` WARNING+, `gateway.log`); all
profile-aware via `get_hermes_home()`. Browse logs with `hermes logs [--follow] [--level] [--session]`.

**Dependency chain:** `tools/registry.py` (no deps) ← `tools/*.py` (register at import) ←
`model_tools.py` (discovery) ← `run_agent.py`, `cli.py`, `batch_runner.py`, `environments/`.

### Facade + siblings layout (Sep 2026 decomposition)

Every former god file is a **facade** (public entry points + the names other packages import)
plus **siblings** `<stem>_<topic>.py` in the same directory, each owning one topic. Largest
families: `hermes_state.py` (21), `gateway/run.py` (15), `tools/mcp_tool.py` (15),
`hermes_cli/kanban.py` (14), `hermes_cli/web_server.py` (13 + 24 routers), `hermes_cli/auth.py`
(12), `tools/browser_tool.py` (11), `cli.py` (12 `hermes_cli/cli_*_mixin.py`), `run_agent.py`
(`agent/turn_*.py`, `agent_init.py`, `conversation_loop.py`).

- **Find code by topic, not by facade:** `grep -rn "def name" <dir>/<stem>_*.py`. Reading the
  facade first is the expensive way (`evals/codebase_navigability/`).
- **Siblings may import each other and late-import the facade** inside functions. A facade
  never imports a sibling at module level *and* gets imported by that sibling at module level.
- **Patch where production reads.** Siblings often do `from <facade> import name` inside the
  function so `monkeypatch.setattr(facade, "name", ...)` is the seam; a patch on the defining
  module passes silently. Check the call site's binding before writing a patch target
  (blind repointing to defining modules broke 130+ tests).
- **Compat pointers are OFF LIMITS in-tree.** Old import paths kept alive for external plugins
  (`PLUGIN-COMPAT` blocks, `COMPAT_MANIFEST.md`, `compat_manifest.json`) must not be used by
  in-tree code or tests; `scripts/check_compat_pointers.py` runs in CI, and
  `-W error::hermes_cli.plugin_compat.HermesPluginCompatWarning` catches them in the suite.
  They are removed 2026-09-14 by reverting one commit. Import from the defining module.
- **Don't recreate god files.** A file passing ~2,000 lines or a function passing ~300 lines /
  cyclomatic complexity 30 is the signal to split along `<stem>_<topic>` FIRST, in its own
  commit. New behaviour goes in a new or topical sibling — never appended to a facade.
- **No `if/elif` ladders ≥ 4 branches keyed on a name/kind** — use a dict/table → handler
  (`_SLASH_DISPATCH` in `cli.py`, `_command_handler_table` in the gateway are the shape).
- **No re-export shims for internal moves** ("keep the old name importable"). Internal paths
  are not API; external compat is handled ONCE by the compat layer, not per PR.
- **Moving a symbol means fixing its docs in the same PR:** grep `website/docs`,
  `skills/`, and every `AGENTS.md` for the old `path.py` + symbol (23 doc files went stale
  after the refactor). `evals/codebase_navigability/static_metrics.py <tree> <label>` measures
  file/function/CC/elif distributions before/after a large PR in ~2 min.

## Code Shape Rules (all languages)

- No "defense-in-depth" wrappers, `try/except: pass` around code that cannot fail, or flags
  nobody sets. Docstrings/comments keep the WHY, cut the WHAT.
- **Never infer process identity from argv substrings** (`"serve" in cmdline`) — the bug class
  behind ~10 fleet-update issues (#90778, #87594, #78089, #76129, #91964). Use the canonical
  matchers `gateway.status.looks_like_gateway_command_line` and
  `hermes_cli.update_cmd._hermes_holder_subcommand`; flag sets are DERIVED from the parser
  (`_holder_value_flags()`), never hand-written; match FULL cmdlines and truncate only for
  display. Details: `hermes_cli/AGENTS.md`.
- **Never hardcode `~/.hermes`.** `get_hermes_home()` for code paths, `display_hermes_home()`
  for user-facing text (both from `hermes_constants`). Hardcoding breaks profiles (5 bugs in
  PR #3575). Profile operations themselves are HOME-anchored
  (`_get_profiles_root()` = `Path.home()/.hermes/profiles`) so `hermes -p x profile list`
  sees all profiles — intentional, not a bug.
- **One process may serve many profiles; code that runs outside a turn binds the owning
  profile scope explicitly.** A profile = home + secret scope + terminal scope, bound by
  `gateway/run.py::_profile_runtime_scope` (turn), `tui_gateway/server.py::@_profile_scoped` +
  `model_switch.py::_session_profile_runtime_scope` (RPC, teardown), `cron/scheduler_provider.py::
  _profile_cron_scope` (ticker), `gateway/run_agent_cache.py::_run_release_in_profile_scope`
  (eviction). `os.environ`, module globals and import-time values hold the *launch* profile's, so
  an unbound read is a silent default-profile leak, never an error: home/config/`.env`-derived
  module constants are a bug class — key slots by `hermes_home_key()` or resolve at call time.
  Needs a binding: boot probes (`check_fn`, MCP discovery, hooks), session end/eviction, tickers,
  deferred callbacks, RPC methods, config readers, thread hops (`spawn_context_thread`), child
  spawns (`served_profile_child_env`, never `os.environ.copy()`). Fail-closed reads exist only after
  `set_multiplex_active(True)`. Prove live with two homes (A→B→A) under multiplex, not one temp
  `HERMES_HOME`. Advisory lint: `scripts/check_profile_scope_patterns.py`.
- **Machine facts and resource lookup go through `hermes_platform`.** `hermes_platform.host` is the
  one answer for OS family, native architecture (`IsWow64Process2` → `platform.machine()`; never
  `PROCESSOR_ARCHITECTURE` alone, it reads AMD64 under x64-on-ARM64 emulation), CPU identity, and
  WSL/container/Termux. Facts are cached per process and take **no environment-variable input**, so
  a hardware recognizer (`host/products.py`) cannot be set from a shell. Distinguish the control
  host (where this Python runs) from the terminal execution target (SSH/container) and the Desktop
  client (another machine): `host.*` answers only the first. A new bare `shutil.which` or a
  hand-written known-path table outside `hermes_platform/` fails
  `tests/test_managed_runtime_resolution.py` unless allowlisted with a reason; resolvers land in
  `hermes_platform/resolver/`. Lookup never installs, downloads, or starts anything.
- **Argparse alias dispatch:** `add_parser("list", aliases=["ls"])` sets `dest` to the literal
  the user typed (`"ls"`). Dispatch must accept both (caught PTY-testing `hermes webhook ls`).
- **Don't wire in dead code without E2E validation.** Unshipped code was dead for a reason;
  E2E the real resolution chain with real imports against a temp `HERMES_HOME` first.

### TypeScript style (desktop, TUI, website, future TS packages)

Small nanostores over component state when state is shared or read by distant UI; each
feature owns its atoms (chat near chat, shared in `src/store`); rendering components use
`useStore`, non-rendering actions read `$atom.get()`; never thread state through three
components when the leaf can subscribe; persistence sits beside the atom that owns it. Route
roots stay thin (compose routes + shell, never controllers). No monolithic hooks — one narrow
job each; colocated action modules over god hooks. Pure side-effect callbacks use the terse
void form `onState={st => void setGatewayState(st)}`; async handlers make intent explicit
`onClick={() => void save()}`. Interfaces for public props and shared object shapes (not
`type X = {...}`); extend React primitives (`React.ComponentProps<'button'>`, `Omit`, `Pick`).
Table-driven beats condition ladders for ids/routes/views. `src/app` owns routes/pages,
`src/store` shared atoms, `src/lib` pure helpers.

## Dependency Pinning Policy

All dependencies carry upper bounds (litellm compromise #2796/#2810; Mini Shai-Hulud worm,
May 2026). PyPI: `>=floor,<next_major` (`"httpx>=0.28.1,<1"`); pre-1.0: `<0.(minor+2)`
(`>=0.29,<0.32`). Git URLs: 40-char commit SHA. GitHub Actions: SHA + `# vN` comment. CI-only
pip: `==exact`. A bare `>=X.Y.Z` is rejected by CI and reviewers. Run `uv lock` after
changing `pyproject.toml`. Reference: #2810 (bounds), #9801 (SHA pinning + audit CI).

The `[tool.uv] exclude-newer = "14 days"` quarantine covers **Hermes's own dependencies only**
(`uv lock`/`sync`, `hermes update`, `tools.lazy_deps.ensure` extras — `install policy "core"`).
Plugin `python_dependencies` install under the plugin's own policy (`install_specs(policy="plugin")`
→ `uv --no-config`, still inside the core constraints file); Teknium's ruling: "plugins dont have to
abide by our 14 day rule … Only hermes' dependencies themselves have to." We recommend (not require)
plugin authors adopt their own quarantine — the developer guide and `plugin-catalog/README.md` carry
that guidance.

## Commits, Merges, PRs

- **Squash merges from stale branches silently revert recent fixes.** Before squash-merging,
  bring the branch to `main` (`git fetch origin main && git reset --hard origin/main`, re-apply
  the PR's commits). Verify with `git diff HEAD~1..HEAD` after merging — unexpected deletions
  are a red flag.
- Salvage by cherry-pick so contributor authorship survives (see rubric).
- Tests per fix: 1–2 INVARIANT tests (behaviour contract, proven red on base), never
  change-detectors; ≤ 2 tests is the salvage bar too. Reject/rewrite in salvaged diffs:
  appendages to facades, new god helpers, compat aliases, wrappers.

## Testing (applies everywhere)

**ALWAYS use `scripts/run_tests.sh`**, never bare `pytest`. It enforces CI parity: credential
vars unset, `TZ=UTC`, `LANG=C.UTF-8`, `HERMES_HOME` → temp dir, and per-file subprocess
isolation via `scripts/run_tests_parallel.py` (no xdist; workers scale with CPU count) so
module-level dicts/ContextVars cannot leak between files. Direct `pytest` on a big machine
with API keys set has caused repeated "works locally, fails in CI" incidents (and the reverse).

```bash
scripts/run_tests.sh                                    # full suite
scripts/run_tests.sh tests/gateway/                     # one directory
scripts/run_tests.sh tests/agent/test_foo.py -k test_x  # runner is file-granular; -k narrows
scripts/run_tests.sh -v --tb=long                       # pytest flags pass through
```

- **Flake policy:** a failing FILE is retried once in a fresh subprocess (`--file-retries`;
  `HERMES_TEST_FILE_RETRIES=0` disables); a worker killed by signal or the file timeout is never
  retried (relaunching a runaway doubles the damage). Pass-on-retry is green but printed under `⚠ FLAKY`
  with both outputs — a bug to fix, not noise. Timing tests must not assume a quiet runner:
  wall-clock bounds ≥ 2s, event-based sync, no `assert not _wait_until(...)` races.
- **Placement mirrors the source tree.** A test lives in `tests/<top-level source dir>/` (`tests/hermes_cli/`,
  `tests/agent/`, `tests/hermes_state/`, `tests/gateway/relay/`, ...); installer/updater script tests
  under `tests/scripts/{install,desktop_update}/`. Only tests of root-level modules (`batch_runner`,
  `utils`, `hermes_constants`, packaging) sit directly in `tests/`. No issue numbers in filenames —
  cite the issue in the module docstring (`test_89315_x.py` → `test_x.py`, "Regression for #89315").
- **Placement (CI lanes):** `scripts/ci/classify_changes.py` picks jobs by changed files. A Python test
  asserting about `package.json`, `package-lock.json`, `tsconfig.json`, or `.ts/.tsx/.js/
  .mjs/.cjs` sources will not run on a JS-only PR (green on PR, red on `main` where the
  classifier fails open). Such tests belong in the vitest suite, not `tests/*.py`.
- **Tests must not write to `~/.hermes/`.** The autouse `_isolate_hermes_home` fixture in
  `tests/conftest.py` redirects `HERMES_HOME`; never hardcode `~/.hermes/` in tests. Profile
  tests also mock `Path.home()` so `_get_profiles_root()` / `_get_default_hermes_home()` stay
  in the temp dir (pattern: `tests/hermes_cli/test_profiles.py`):
  ```python
  @pytest.fixture
  def profile_env(tmp_path, monkeypatch):
      home = tmp_path / ".hermes"; home.mkdir()
      monkeypatch.setattr(Path, "home", lambda: tmp_path)
      monkeypatch.setenv("HERMES_HOME", str(home))
      return home
  ```
  Tests that `patch.object(Path, "home", ...)` must ALSO set `HERMES_HOME` — code reads the
  env var, not `Path.home()/.hermes`.

### Don't fake the host OS

Behaviour that genuinely differs per host is tested ON that host with `@pytest.mark.linux_only`
/ `macos_only` / `windows_only`, never by patching `sys.platform`. Host-independent things stay
unmarked: pure functions that take the platform as data (`hidden_windows_child_options(opts,
is_windows=True)`) and declaration/packaging invariants ("pyproject declares `tzdata` with a
`sys_platform == 'win32'` marker"). Setting a module-level `IS_WINDOWS` flag and calling
`windows_detach_flags()` IS a fake. The line: **if the test needs the interpreter to believe it
is on another OS to pass, it belongs on that OS.** A test that walks several platforms in
sequence is split — host-native arm on Linux, other arms as their own marked tests.

**Use the marker, never a bare `skipif`.** `scripts/ci/list_os_marked_tests.py` finds files for
the macOS/Windows lanes by grepping the marker *name*, then filters with `-m <marker>`. A
`skipif(sys.platform != "win32")` test skips on Linux AND is never imported on Windows — it runs
nowhere, silently. A file-local alias (`windows_only = pytest.mark.skipif(...)`) is listed but
`-m windows_only` deselects everything: green over zero coverage. Don't `pytest.skip()` non-host
rows of a platform `@parametrize` — split into one marked test per OS.

**Live Windows process-topology E2E (`wine2e` lane):** `windows-venv-e2e.yml` runs
`tests/hermes_cli/test_venv_holder_windows_live.py` on a real `windows-latest` runner (real
processes, no mocked psutil) ONLY on pushes to `wine2e/**` branches. Workflow: write probes
pinning CORRECT behavior, push to `wine2e/` to reproduce live on unfixed code, fix, iterate to
green, then open the PR with the live receipt. Extend it when touching that subsystem; assert
against the gateway ANCESTOR found by argv, not the direct parent (the venv shim makes every
spawn a launcher/worker chain).

### Don't write change-detector tests

A change-detector fails whenever data *expected to change* is updated — model catalogs,
`_config_version`, enumeration counts, hardcoded model lists. It adds no coverage and taxes
every routine update. Don't: `assert "gemini-2.5-pro" in _PROVIDER_MODELS["gemini"]`,
`assert DEFAULT_CONFIG["_config_version"] == 21`, `assert len(models) == 8`. Do: `assert
"gemini" in _PROVIDER_MODELS and len(_PROVIDER_MODELS["gemini"]) >= 1` (plumbing works);
`assert raw["_config_version"] == DEFAULT_CONFIG["_config_version"]` (migration reaches
latest); `assert not (set(moonshot_models) & coding_plan_only_models)` (no leak); every
catalog model has a context-length entry (relationship). If it reads like a snapshot, delete
it; if it reads like a contract between two pieces of data, keep it. Reviewers reject new
change-detectors; authors convert them before re-review.

### Never read source code in tests

A test that reads a `.py`/`.ts`/`.tsx` file's text tests the *shape of the source*, not
behavior — banned outright. It passes when the implementation is subtly broken (regex matches
a mis-wired call site) and fails on correct refactors; it can't run against bundled/minified
artifacts; it blocks structural cleanup; it gives false confidence. Don't
`fs.readFileSync('main.ts')` + `assert.match(source, /spawn\(...hiddenWindowsChildOptions/)`.
Do extract the logic into a pure/DI-testable function and call it:
```ts
export function hiddenWindowsChildOptions(options = {}, isWindows = process.platform === 'win32') {
  if (!isWindows || 'windowsHide' in options) return options
  return { ...options, windowsHide: true }
}
```
If the logic lives inline in a god-file and extraction feels disruptive, that is the signal to
extract, not to regex around it.

## Routing Table — working in X → read X/AGENTS.md

| Area | Read | Covers |
|---|---|---|
| `run_agent.py`, `agent/` | `agent/AGENTS.md` | AIAgent + mixins, turn phases, caching integrity, message-flow invariants, compression, model/aux resolution |
| `cli.py`, `hermes_cli/`, `main.py` | `hermes_cli/AGENTS.md` | CLI mixins, `_SLASH_DISPATCH`, slash registry, config system + loaders, skins, `hermes update` pipeline, profiles / multiplex |
| `gateway/` | `gateway/AGENTS.md` | Adapters, two message guards, streaming contract, background notifications, gateway vs desktop lifecycle, token locks, scoped secrets |
| `tools/`, `toolsets.py`, `model_tools.py` | `tools/AGENTS.md` | Adding tools, registry, toolsets, delegation, cross-tool references, backends |
| `plugins/`, `hermes_cli/plugins*.py` | `plugins/AGENTS.md` | Plugin kinds, native compat contract, in-tree policy, Sep-2026 compat window |
| `tui_gateway/`, `ui-tui/` | `tui_gateway/AGENTS.md` | Process model, JSON-RPC transport, key surfaces, slash flow, dev commands |
| `web/`, `hermes_cli/web_routers/` | `web/AGENTS.md` | Dashboard embeds the real TUI; what React may and may not rebuild |
| `apps/desktop/` | `apps/desktop/AGENTS.md`, `apps/desktop/src/AGENTS.md` | Desktop judgment guide; `serve` backend, slash palette curation, Bot Mode canonical chat |
| `skills/`, `optional-skills/`, `agent/curator*.py` | `skills/AGENTS.md` | Frontmatter, HARDLINE authoring standards, curator |
| `cron/`, kanban (`hermes_cli/kanban*.py`, `tools/kanban_tools.py`, `plugins/kanban/`) | `cron/AGENTS.md` | Scheduler invariants, job fields, kanban board/dispatcher |
| `gateway/platforms/` new adapter | `gateway/platforms/ADDING_A_PLATFORM.md` | Step-by-step adapter guide |
| profiles / multiplex / secret scope (any area) | `gateway/AGENTS.md` § Profile scope, `website/docs/user-guide/multi-profile-gateways.md` § What is isolated per profile | which execution points bind scope, what is isolated per profile |

Long-form background lives in `website/docs/developer-guide/` (agent-loop, prompt-assembly,
context-compression-and-caching, gateway-internals, tools-runtime, plugins/, cron-internals,
session-storage, ...). Workflow rules (PR/issue/review/salvage process) live in the
`hermes-agent-dev` skill, not here.
