# Candidatos upstream y evaluación de distro separada

Janitor 1.0 es un fork delgado: todo lo propio vive en zonas fork-only
(`janitor/`, `tests/janitor/`, `apps/desktop-janitor/`, …) y lo que queda
editado sobre el core de Hermes está declarado como *touchpoint* en
[`janitor/overlay.yaml`](../../janitor/overlay.yaml). Cada touchpoint es un
costo recurrente: en cada `chore(sync)` hay que re-aplicarlo o verificarlo.

Este documento lista los touchpoints marcados `upstream_candidate: true` y los
monkey-patches que siguen en `janitor/cli.py` y en el plugin, con la propuesta concreta para
upstream y qué borra Janitor cuando se acepte. El objetivo es llevar los
touchpoints a casi cero; la última sección evalúa qué hacer entonces.

Reglas para proponer:

- Un PR upstream por candidato, redactado para Hermes (sin mencionar Janitor
  como motivación de producto; el caso de uso es "white-label / redistribución").
- Debe pasar el rubric de `AGENTS.md` (sección *Contribution rubric*): bug real
  reproducido en `main`, o hook con consumidor concreto. Los hooks de branding
  tienen consumidor concreto (esta distro), así que no son *speculative
  infrastructure*.
- Nada de variables `HERMES_*` nuevas para configuración no secreta: los hooks
  van por skin o `config.yaml`.
- Cuando upstream lo acepte: en el siguiente `chore(sync)` se borra la edición,
  se quita el touchpoint de `overlay.yaml` (el test de contrato falla si queda
  un patrón sin archivo) y se actualiza la tabla de estado de abajo.

## 1. Bugs y correcciones (proponer primero)

Son fixes independientes de Janitor; upstream los quiere por el rubric
("fix real bugs, well").

### 1.1 `gateway-cache-refresh` — retirado (premisa incorrecta)

- **Premisa original:** `GatewayRunner._refresh_agent_cache_message_count`
  hacía `await self._session_db.get_session(session_id)` sobre un
  `SessionDB` síncrono, y Janitor lo envolvía en `asyncio.to_thread`.
- **Por qué se retira:** desde v2026.8.13 el gateway guarda un
  `AsyncSessionDB` (`hermes_state`), cuyos métodos ya son corrutinas que
  delegan en `asyncio.to_thread`. El `await` directo de upstream es correcto;
  la edición Janitor llamaba a `to_thread` sobre el forwarder asíncrono, que
  devolvía una corrutina sin esperar (`AttributeError: 'coroutine' object has
  no attribute 'get'`, tragado por el `except`), así que era la edición la que
  rompía el conteo.
- **Estado (v2026.9.24):** touchpoint eliminado; se conserva el código de
  upstream (`gateway/run_agent_cache.py`). El comportamiento lo cubre
  `tests/janitor/test_janitor_gateway_cache_refresh.py` con un `SessionDB`
  real, y la invariante `async` de la directiva #15 sigue en
  `test_janitor_no_duplicate_methods.py`. No hay nada que proponer.

### 1.2 `web-typecheck` — retirado (resuelto upstream en v1.0.x)

- **Síntoma original:** `web/tsconfig.json` tiene `files: []` y referencias de
  proyecto, así que `tsc -p . --noEmit` terminaba en verde sin compilar nada; la
  edición Janitor ponía `tsc -b --noEmit`.
- **Estado (v1.0.4):** el `typecheck` de upstream en `web/package.json` ya compila
  las referencias (`run-tsrs.mjs -b . --noEmit`). Touchpoint retirado (F10-18).
  Nada que proponer.

### 1.3 `tui-test-timeout` — retirado (resuelto upstream en v1.0.x)

- **Síntoma original:** `cursorDriftRegression.test.ts` pasaba del tope de 5 s de
  vitest en runners cargados; la edición Janitor subía `testTimeout` global en
  `ui-tui/vitest.config.ts`.
- **Estado (v1.0.4):** ese test ya no existe upstream y `ui-tui/vitest.config.ts`
  es el de upstream. Touchpoint retirado (F10-18). Nada que proponer.

### 1.4 `update-single-flight` — retirado (resuelto upstream en v1.0.x)

- **Síntoma original:** el handler de `/update` en mensajería
  (`gateway/slash_commands.py`) reescribía `.update_pending.json` y borraba
  `.update_exit_code` antes de lanzar el proceso, y un segundo `/update` hacía que
  el vigilante del primero anunciara un fallo falso. La edición Janitor
  (`_update_already_running`) respondía «ya en marcha» antes de tocar ningún
  marcador.
- **Estado (v1.0.4):** upstream comprueba `self._update_in_flight()` antes de
  escribir ningún marcador. El touchpoint se retiró con el flujo nuevo de
  `janitor update` (F10-13). Nada que proponer.

## 2. Hooks de white-label

Upstream ya tiene la superficie correcta para esto: el skin engine
(`hermes_cli/skin_engine.py` + `ui-tui/src/theme.ts`). La propuesta es que
todo texto de marca salga del skin, con los valores actuales de Hermes como
default. Así ningún usuario de Hermes ve un cambio y la distro solo entrega un
skin.

### 2.1 `tui-branding-hook` — tagline y vendor por skin (TUI)

- **Hoy (v1.0.4):** `ui-tui/src/components/branding.tsx` toma los lemas del
  catálogo i18n (`chatBits.branding.tagFull/tagMid`) y deja hardcodeada la
  etiqueta de proveedor `Nous Research` (banner mínimo y panel de sesión).
- **Edición Janitor:** claves opcionales `branding.tagline` y
  `branding.vendor` en `ThemeBrand`/`fromSkin` que, si existen, mandan sobre esos
  textos; sin valor, se usan los de siempre.
- **PR propuesto:** `feat(tui): skin-driven banner tagline and vendor label`,
  con el test `ui-tui/src/__tests__/brandingSkinTagline.test.ts` (upstream ya no
  lo tiene: lo conserva el fork dentro del touchpoint) y la entrada
  correspondiente en la tabla de skins de la documentación. Es el candidato
  más fácil de aceptar: es puro dato, mismo patrón que `branding.welcome`.

### 2.2 `banner` — nombre de producto en la etiqueta de versión (CLI)

- **Hoy (v1.0.4):** `format_banner_version_label()` (`hermes_cli/banner.py`)
  arma la etiqueta con dos literales `"Hermes Agent v…"` (instalación de la app y
  checkout); el fallback `except` de `_startup_fast.py` lleva un tercero, y la rama
  rápida de `_build_compact_banner()` (`hermes_cli/cli_render.py`) ya la toma del
  catálogo i18n (`cli.render.banner_version`).
- **Edición Janitor:** los tres literales y esa línea del banner compacto imprimen
  `THE JANITOR v{display_version(...)}`, y los tests upstream que aserten el
  banner ajustan la aserción (directiva #12; la lista está en el touchpoint
  `banner` de `janitor/overlay.yaml`).
- **PR propuesto, en dos pasos:**
  1. `refactor(cli): single version-label helper` — **parcialmente hecho
     upstream.** Falta que los literales de `format_banner_version_label()` y del
     fallback salgan de un único punto (o de una variante sin imports pesados para
     la rama rápida). Sin cambio de comportamiento.
  2. `feat(skins): branding.product_name for the version label` — el helper
     lee `branding.product_name` del skin (default `Hermes Agent`).
     `_startup_fast.py` no carga el skin engine por diseño (arranque rápido),
     así que ahí el valor debe leerse de forma barata o quedarse en el
     default; hay que acordarlo con upstream antes de escribir código.
- **Al aceptarse:** Janitor pone `product_name: THE JANITOR` en
  `assets/janitor/sentry-janitor.yaml`, desaparecen el touchpoint y la
  directiva #12 deja de exigir editar tests upstream en cada sync.
- **Pendiente propio:** el sufijo `+janitor.N` → `-janitor.N`
  (`janitor/version.py:display_version`) puede quedarse en Janitor: con el
  nombre de producto parametrizado, el helper de Janitor solo formatea la
  versión.

### 2.3 Nombre del programa en `argparse` (monkey-patch)

- **Hoy:** `janitor/cli.py` envuelve `argparse.ArgumentParser.__init__` para
  cambiar `prog="hermes"` por `janitor`. Es el patch más frágil (afecta a
  todo `argparse` del proceso) y lo vigila la directiva #14.
- **PR propuesto:** que el parser raíz de `hermes_cli/_parser.py` (hoy
  `prog="hermes"`) derive `prog` de `os.path.basename(sys.argv[0])` cuando el
  ejecutable no es `hermes` (comportamiento estándar de `argparse` si no se
  fuerza `prog`). No requiere ninguna configuración nueva.
- **Al aceptarse:** se borra el wrapper y su caso en
  `test_janitor_monkeypatch_signatures.py`.

### 2.4 Tips por idioma (monkey-patch)

- **Hoy (v1.0.4):** upstream ya elige los tips por idioma: viven en el catálogo
  i18n (`tips.tNNN` en `locales/<idioma>.yaml`) y su número lo fija el catálogo
  inglés. `hermes_cli.tips.TIPS` ya no existe. Janitor sigue reemplazando solo el
  selector `get_random_tip` (`janitor.tips_es.apply_to_engine()`, desde el
  lanzador y desde el plugin) porque su corpus no es una traducción de los tips de
  upstream: es el del personaje (directiva #18).
- **Propuesta:** la mitad «por idioma» ya está hecha upstream. Lo que quedaría es
  un corpus de tips que no dependa del número de tips del inglés (por ejemplo,
  leer los de un idioma hasta donde lleguen sus claves), de modo que una distro
  ponga el suyo en su capa de catálogo sin monkey-patch. Sin redactar todavía;
  hay que comprobar antes si a upstream le sirve fuera de Janitor.
- **Al aceptarse:** se borran el patch y `janitor/tips_es.py`, y los tips pasan a
  `janitor/locales/es.yaml`.

### 2.5 Flujo de `update` con remoto y hooks configurables

- **Hoy (v1.0.4):** el patch más grande. `janitor update` es un flujo propio
  sobre `pm` (directiva #13): `janitor/update_core.py` hace git, el bloqueo de
  update compartido (`hermes_cli/update_lock.py`, el mismo de `hermes update`, el
  dashboard y los updaters de desktop/Tauri), el canal `stable` y una transacción
  con vuelta atrás verificada; `janitor/update_child.py` corre cada paso que
  necesita código del motor en un proceso aparte, llamando por nombre a funciones
  privadas de `pm` y `hermes_cli.update_cmd_*` (la lista está en
  `tests/janitor/test_janitor_monkeypatch_signatures.py`,
  `TestUpdateChildUpstreamCalls`). Cada sync obliga a comparar a mano contra
  upstream.
- **PR propuesto (orden):**
  1. `fix(update): recover from non-fast-forward pulls` — **hecho upstream**
     en v2026.9.24: `hermes_cli/update_cmd.py` hace merge (rama propia) o
     `reset --hard origin/<branch>` cuando el fast-forward falla, y
     `_rollback_if_pulled_syntax_error` vuelve al SHA previo si la validación
     de sintaxis falla. Ya no hay nada que proponer aquí.
  2. `feat(update): post-update hook` — punto de extensión por plugin
     (`ctx.register_hook("post_update", ...)` o similar) para que una distro
     haga su trabajo tras el pull. **Falta un consumidor concreto:** las
     migraciones de `~/.janitor` no sirven, porque la directiva #13 las saca
     del flujo de update (las ejecuta el lanzador nuevo en su primer
     arranque). Sin otro consumidor real, este paso es infraestructura
     especulativa y no se propone.
  El remoto ya lo resuelve git (`origin` apunta al fork en una instalación
  Janitor); no hace falta configuración nueva. Lo que impide hoy delegar en el
  actualizador de upstream son decisiones de producto, no código que falte: el
  canal estable de upstream exige etiquetas `vX.Y.Z` exactas, y el dueño decidió
  que `janitor update` no ejecute la rutina de mantenimiento de upstream ni
  publique comandos `hermes*` (2026-12-14).
- **Además:** el plugin envuelve `gateway.slash_commands._spawn_detached_update`
  (`janitor/plugin/gateway_update.py`) para que `/update` en mensajería lance
  `python -m janitor.cli update --gateway` en lugar del update de upstream, y el
  touchpoint `dashboard-update-janitor` hace que el botón de actualizar del panel
  web se niegue en un árbol de Janitor. Un hook de argv del update en upstream
  permitiría borrar los dos.
- **Al aceptarse:** `janitor update` pasa a ser un wrapper de pocas líneas que
  imprime el banner y llama a `cmd_update` upstream; `update_core.py`, el
  patch de `cmd_update` y el wrapper de `_spawn_detached_update` se eliminan.

### 2.6 `update-channel` — retirado (resuelto upstream en v1.0)

- **Premisa original:** el sondeo pasivo de un checkout local comparaba contra
  `main` fijo; Janitor lo llevaba a la constante `_UPDATE_BRANCH` de
  `hermes_cli/banner.py` y la ponía en `stable` con un monkey-patch.
- **Estado (v1.0.4):** el sondeo (`hermes_cli.source_check.check_for_updates`)
  compara contra la punta remota de la rama que tiene sacada el checkout, que era
  justo lo que proponía este punto. Se retiraron el touchpoint, el patch y
  `janitor.release_channel.apply_to_engine()` (F10-12, F10-14). A cambio, el
  instalador y `janitor update` dejan siempre el checkout en la rama local
  `stable`, nunca desacoplado (directiva #13). Nada que proponer.

### 2.7 `backend-user-copy` y `runtime-copy` — textos al usuario por catálogo

- **Hoy (v1.0.4):** literales en inglés que el motor envía al usuario sin clave
  en el `en.yaml` de upstream (errores de sesión y turno en
  `tui_gateway/user_messages.py`; errores del emparejamiento QR de Telegram en
  `hermes_cli/web_server_messaging.py` y líneas de `--version` en
  `hermes_cli/_startup_fast.py`) consultan primero el catálogo i18n
  (`agent.i18n.t_default(key, english)`) y caen al inglés de siempre. Con los
  catálogos de upstream la salida es idéntica byte a byte; Janitor aporta el
  español en `janitor/locales/es.yaml`. Desde v1.0 los avisos de canal, las
  notificaciones del `/update` y las descripciones de comandos ya son claves del
  catálogo de upstream, así que `runtime-copy` bajó de 7 archivos a 3 (F10-14).
- **PR propuesto:** `feat(i18n): route remaining user-facing literals through
  the catalog`, con las claves en `locales/en.yaml` de upstream. Beneficia a
  cualquier traducción de Hermes, no solo a Janitor.
- **Al aceptarse:** se borran ambos touchpoints y las claves pasan a
  traducirse en el catálogo español de upstream.

### 2.8 `mcp-dashboard-endpoints` — retirado (decisión del dueño, 2026-12-14)

- **Era:** `POST /api/mcp/servers/{name}/discover` y
  `GET /api/mcp/servers/{name}/logs` en `hermes_cli/web_routers/mcp.py`, con
  helpers en `hermes_cli/mcp_config.py`.
- **Estado (v1.0.4):** nada los usaba; el dueño decidió retirarlos junto con su
  touchpoint (F10-14). Nada que proponer.

### 2.9 `version` — versión declarada con segmento local

- **Hoy (v1.0.4):** upstream declara `version = "0.0.0"` en `pyproject.toml` y
  deriva la versión de las etiquetas git `vX.Y.Z` alcanzables. En un checkout de
  Janitor esas etiquetas son las del fork (o una etiqueta local suelta).
- **Edición Janitor:** `pyproject.toml` declara `<hermes>+janitor.N` y
  `hermes_cli/version_info.py` informa esa versión declarada, con su segmento
  local, en lugar de la de las etiquetas.
- **PR propuesto:** que `version_info` respete una versión declarada con segmento
  local (`+…`) cuando exista, para cualquier redistribución. Sin redactar.
- **Al aceptarse:** el touchpoint queda solo en `pyproject.toml`/`uv.lock`.

## 3. Lo que no se propone

| Touchpoint | Motivo |
|------------|--------|
| `packaging` (y la parte de `pyproject.toml`/`uv.lock` de `version`) | Identidad de la distro (`+janitor.N`, script `janitor`, entry point del plugin). Siempre serán propios; en una distro separada viven en su propio `pyproject.toml`. |
| `install-sh`, `install-ps1`, `desktop-update-posix`, `desktop-update-windows`, `desktop-update-ui`, `dashboard-update-janitor` | Instalan y actualizan desde el fork en `~/.janitor`, por la rama `stable`, con `janitor update`; identidad de la distro. |
| `fork-docs`, `fork-ci`, `fork-github-meta` | Documentación, CI y plantillas de GitHub de la distro. |

## 4. Estado

| Candidato | Tipo | PR upstream | Estado |
|-----------|------|-------------|--------|
| 1.1 gateway-cache-refresh | fix | — | retirado (premisa incorrecta, v2026.9.24) |
| 1.2 web-typecheck | fix | — | retirado: resuelto upstream (v1.0.4) |
| 1.3 tui-test-timeout | fix | — | retirado: resuelto upstream (v1.0.4) |
| 2.1 tui-branding-hook | hook | — | por proponer |
| 2.2 banner (refactor + product_name) | hook | — | paso 1 parcial upstream; quedan los literales de `format_banner_version_label()` y del fallback, y `product_name` |
| 2.3 argparse `prog` | hook | — | por proponer |
| 2.4 tips por idioma | feature | — | la elección por idioma ya es de upstream (v1.0); queda el corpus propio, sin redactar |
| 1.4 update-single-flight | fix | — | retirado: resuelto upstream (v1.0.4) |
| 2.5 update (fallback + post_update) | fix + hook | — | paso 1 hecho upstream; `post_update` sin consumidor, no se propone |
| 2.6 update-channel | hook | — | retirado: resuelto upstream (v1.0) |
| 2.7 backend-user-copy + runtime-copy | feature | — | por proponer |
| 2.8 MCP discover/logs | feature | — | retirado por decisión del dueño (2026-12-14) |
| 2.9 version (segmento local) | fix | — | sin redactar |

Actualizar esta tabla con el link al PR y el resultado (aceptado / rechazado /
plan B). Un rechazo no es un fracaso: el touchpoint queda declarado y el gate
de sync lo sigue verificando.

## 5. Evaluación: separar Janitor como paquete o distro

### Opciones

1. **Fork delgado (estado actual, 1.0).** El repo es Hermes + overlay. Cada
   release upstream entra por `upstream-sync.yml` y se valida con
   `scripts/janitor-sync-verify.sh`.
2. **Distro como paquete.** Repo propio `janitor` que depende de
   `hermes-agent` fijado a un tag (`hermes-agent==2026.9.24`, o git URL con
   SHA según la política de pinning) y contiene solo lo que hoy es
   `fork_paths`: `janitor/` (CLI, plugin, migraciones, skills, skin),
   `apps/desktop-janitor/` (overlay que construye el desktop desde el
   `apps/desktop` de Hermes) y los instaladores.
3. **Solo plugin + skills.** Sin CLI ni desktop propios: un plugin pip y un
   skin que el usuario instala sobre Hermes. Pierde la identidad de producto
   (`janitor`, `~/.janitor`, app de escritorio), que es parte del valor para
   los usuarios actuales. Descartado salvo que el producto cambie de rumbo.

### Cuándo migrar a la opción 2

Se cumple cuando **todos** estos criterios son ciertos:

- Los touchpoints de la sección 3 son los únicos que quedan en
  `overlay.yaml` (todos los candidatos aceptados o resueltos por plan B).
- `janitor/cli.py` no monkey-patchea nada de upstream
  (`test_janitor_monkeypatch_signatures.py` sin casos).
- Hermes publica en PyPI (o en tags con SHA estable) un artefacto que incluye
  `ui-tui` compilado y `apps/desktop` consumible por el overlay; hoy la distro
  necesita el árbol fuente completo para construir TUI y desktop.
- `skills.external_dirs` y el plugin entry point (`hermes_agent.plugins`), en
  los que ya se apoya Janitor 1.0, siguen siendo superficie documentada de
  plugins (ver *Native plugin compatibility contract* en `plugins/AGENTS.md`).

### Qué se gana y qué cuesta

| | Fork delgado | Distro separada |
|--|--------------|-----------------|
| Actualizar Hermes | merge de tag + verify (automático, puede tener conflictos en touchpoints) | subir el pin + verify; sin conflictos de merge |
| Divergencias invisibles | detectadas por `janitor.overlay check` | imposibles: no hay copia del core |
| Parchear un bug del core urgente | editar en el árbol (nuevo touchpoint) | esperar a upstream o fijar un fork-SHA temporal |
| Tamaño del repo / CI | repo completo de Hermes; el gate corre solo `tests/janitor/` | solo código Janitor |
| Desktop / TUI | se construyen del árbol | dependen de que upstream publique artefactos (criterio 3) |

### Migración de usuarios (cuando toque)

El layout de `~/.janitor` no cambia: `skills.external_dirs` y
`plugins.enabled` ya apuntan al paquete `janitor`, no a rutas del fork. El
cambio para el usuario sería de método de instalación (`pip`/`uv tool` en vez
de checkout git), y debe venir con su `scripts/migrate-*.sh` con backup
(directiva #10) que convierta el checkout en `~/.janitor/hermes-agent` en una
instalación de paquete sin tocar `config.yaml`, `SOUL.md`, `skills/`,
`state.db` ni los volúmenes `janitor-*`.

### Conclusión actual

Quedarse en el fork delgado. Con 15 touchpoints (5 candidatos a upstream) y
cuatro monkey-patches (`argparse`, `cmd_update`, `get_random_tip` y
`_spawn_detached_update`; cifras de diciembre de 2026, tras el salto a v1.0.4;
`janitor/overlay.yaml` manda), además de los 425 parches de marca de la app y
del flujo propio de `janitor update`, separar hoy significaría vendorizar esas ediciones en
otro sitio sin reducir trabajo. Revisar esta evaluación cada vez que se
acepte un candidato; el disparador concreto es que la tabla de la sección 4
quede completa y `overlay.yaml` solo contenga los touchpoints de la sección 3.
