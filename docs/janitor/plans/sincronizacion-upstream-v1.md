# Sincronización con upstream: salto de Hermes v2026.9.24 a v1.0.4 (Fase 10)

> **Objetivo cambiado a `v1.0.4` por el dueño el 2026-12-14**, antes de crear la rama.
> Donde este documento dice `v1.0.2` como destino del salto, léase `v1.0.4`; la versión
> será `1.0.4-janitor.1`. Las medidas de la sección 2 se tomaron contra `v1.0.2`: el
> ensayo de merge contra `v1.0.4` da los mismos 24 conflictos y los instaladores no
> cambiaron, pero el escritorio sí (1.153 archivos): el recuento de parches rotos y la
> comprobación de imports se repiten contra `v1.0.4` dentro de F10-02.

> **Estado: APROBADA por el dueño el 2026-12-12**, con las decisiones de la sección 3.1
> (respondidas una por una). Nada implementado. **No se toca el repositorio remoto ni se
> crea la rama del salto hasta que el dueño confirme que la `0.21.5-janitor.6` está
> publicada.** Propuesta escrita el 2026-12-11. Lo pidió el dueño
> ese día: saber qué trae upstream que Janitor no tiene y cómo hacer que la adopción del
> motor sea automática. Este plan cubre el salto único hasta `v1.0.2` (sección 5) y lo que
> hace falta después para no volver a quedarse atrás (sección 8).
> Donde la tabla de la sección 3 (lo que se propuso) y la 3.1 (lo que se decidió)
> difieran, **manda la 3.1**.
> Escrito por Claude (orquestador) con dos subagentes Opus de solo lectura; las
> afirmaciones de esos informes que sostienen una tarea se volvieron a comprobar contra el
> código (sección 2.7 dice cuáles no). **Segunda opinión de Codex recibida el
> 2026-12-12** (modelo solicitado `gpt-6.2-astra`, solo lectura): coincide con la
> estrategia y con D1 a D4, con condiciones; sus hallazgos, comprobados contra el código,
> están incorporados (resumen en la sección 10).
> El plan general sigue siendo [`janitor-desktop-app.md`](janitor-desktop-app.md).

## 1. Objetivo y criterio de «hecho»

Llevar `main` a Hermes `v1.0.2` conservando todo lo que Janitor es hoy (directivas 1 a 20
de `AGENTS.md`), y publicar esa base como una versión `v1.0.2-janitor.1`.

Está hecho cuando, en este orden:

1. `scripts/janitor-sync-verify.sh` pasa completo sobre la rama del salto (overlay,
   `tests/janitor/`, overlay de escritorio, parches de marca al 100 %, TUI).
2. La suite completa de upstream y su `tests/e2e/` corren sobre la rama (jobs
   `upstream-sync-verify` y `e2e`, lanzados a mano) y cada fallo está explicado.
3. Una instalación real desde la app compilada, en un HOME vacío, llega a chatear; el TUI
   abre; `janitor update --check` responde.
4. El camino de los usuarios actuales (decisión D3) se probó de punta a punta.
5. Un revisor distinto del ejecutor leyó el diff de cada tarea y repitió sus pruebas
   (directiva #20).

Fuera de alcance: funciones nuevas de Janitor, y adoptar funciones nuevas de upstream más
allá de decidir si se muestran u ocultan (D6).

## 2. Hechos verificados (2026-12-11)

Todo leído con git, sin tocar el árbol de trabajo: `refs/upstream-tags/v1.0.2`
(commit `1b2bfa83bc`) contra `origin/main` y contra la base declarada
`f97608f178` (`janitor/overlay.yaml`).

### 2.1 Distancia

- Base actual: Hermes `v2026.9.24` (2026-09-24). Último sync fusionado: PR #84, 2026-11-01.
- `git rev-list --count main..refs/upstream-tags/v1.0.2` → **44.826 commits**.
  `git diff --shortstat` base..v1.0.2 → 27.271 archivos, +3.329.049 / −956.309.
- Faltan 20 releases estables: `v0.21.6`, `v0.21.7`, `v0.22.0`–`v0.22.7`,
  `v0.23.0`–`v0.23.6`, `v1.0.0`, `v1.0.1`, `v1.0.2`. Upstream publica una cada 3 a 6 días.
- El fork difiere de upstream en 41 archivos del core (+1.916 / −391), repartidos en
  19 touchpoints (16 `reapply`, 3 `ours`).

### 2.2 El sync automático ya existe y está parado

- `.github/workflows/upstream-sync.yml` corre cada lunes: elige la release estable más
  nueva, hace merge, resuelve solo los conflictos de `.github/`, corre la verificación y
  abre un PR.
- Corridas del 2026-11-30 y 2026-12-07: conflicto. Issues abiertos #115 (`v0.23.5`) y
  #124 (`v0.23.6`), con los mismos 21 archivos.
- Intento manual anterior: PR #90 (`v0.22.5`, 13.030 archivos), en borrador, cerrado sin
  fusionar el 2026-11-27. Su rama `cursor/upstream-sync-v0.22.5-e6df` sigue en `origin`.
  Parte de `main` del 2026-11-01; `main` lleva 197 commits desde ahí (todo el replanteo).
  Sirve de **referencia de diseño**, no de base: sus 15 commits `fix(sync):` resuelven
  problemas que vuelven a aparecer aquí (lista en la sección 5, columna «Referencia»).

### 2.3 Ensayo del merge de `v1.0.2`

`git merge-tree --write-tree origin/main refs/upstream-tags/v1.0.2`:

- 53 archivos en conflicto: 29 bajo `.github/` (el bot ya los resuelve) y **24 reales**:
  `.gitignore`, `README.md`, `README.es.md`, `agent/i18n.py`,
  `gateway/run_notifications.py`, `gateway/run_turn.py`, `hermes_cli/__init__.py`,
  `hermes_cli/_startup_fast.py`, `hermes_cli/banner.py`, `hermes_cli/cli_render.py`,
  `hermes_cli/commands.py`, `hermes_cli/commands_platforms.py`,
  `hermes_cli/mcp_config.py`, `hermes_cli/web_routers/mcp.py`, `pyproject.toml`,
  `scripts/desktop-update/posix.sh`, `scripts/desktop-update/windows.ps1`,
  `scripts/install.ps1`, `scripts/install.sh`, `tui_gateway/user_messages.py`,
  `ui-tui/src/components/branding.tsx`, `ui-tui/vitest.config.ts`, `uv.lock`,
  `web/package.json`. Todos son touchpoints declarados.
- Los conflictos de texto son la parte pequeña. Lo que sigue no da conflicto y rompe igual.

### 2.4 Capa Python de Janitor contra `v1.0.2`

Comprobación mecánica de los 314 imports de módulos de upstream que hacen `janitor/` y
`tests/janitor/` (159 archivos):

| Ya no existe en `v1.0.2` | Lo usa |
|---|---|
| `hermes_state_sessions` (módulo) | `janitor/proyectos/sesiones.py` |
| `plugins.memory.honcho` y sus submódulos `client`, `oauth`, `oauth_flow` | `janitor/cli.py`, `janitor/skills/services/janitor-honcho/scripts/honcho_setup.py` |
| `hermes_state.SessionDB`, `AsyncSessionDB` (queda un sustituto con aviso de retiro) | `janitor/proyectos/sesiones.py` y 6 pruebas |
| `hermes_cli.main_tui_launch._tui_need_npm_install`, `_workspace_root`; `hermes_cli.update_cmd_fleet._collect_fleet_snapshot` | `janitor/update_core.py` |
| `tools.environments.local.served_profile_child_env` | `janitor/desktop_plugin/perfiles.py`, `janitor/proyectos/ejecucion.py` |
| `tools.approval_context._normalize_approval_mode` | `janitor/proyectos/seguridad.py` |
| `agent.i18n.t_default`, `gateway.slash_commands._update_already_running`, `hermes_cli.commands.localized_description`, `hermes_cli.mcp_config._slice_mcp_log_for_server`, `tui_gateway.server.resolve_skin` | pruebas de `tests/janitor/` (contrato de touchpoints, skin, MCP) |

Además:

- **Monkey-patches (directiva #14):** `hermes_cli.tips.TIPS` y
  `hermes_cli.banner._UPDATE_BRANCH` ya no existen. Siguen `cmd_update(args)`
  (`hermes_cli/main.py`), `get_random_tip`, `format_banner_version_label` y
  `_spawn_detached_update(hermes_cmd, output_path, exit_code_path)`.
- **YAML:** upstream reemplazó PyYAML por `hermes_yaml.py`; 16 módulos de `janitor/`
  hacen `import yaml`.
- **Empaquetado:** `pyproject.toml` declara `version = "0.0.0"`; `.python-version` es
  3.14; aparece `pm/` (gestor de dependencias y entornos de upstream).
- **Catálogo de skills:** de las 25 skills de upstream que ofrece `janitor/catalog.yaml`,
  4 ya no existen: `docx`, `xlsx`, `powerpoint` (fusionadas en `microsoft-office`) y
  `notion`.
- **Touchpoints:** `ui-tui/src/__tests__/brandingSkinTagline.test.ts` ya no existe;
  `CHANGELOG.md` y `MERGE_GUIDE.md` tampoco existen en upstream (son del fork, sin
  consecuencia). Upstream reescribió casi por completo `scripts/install.sh`
  (+1.275 / −3.853), `scripts/install.ps1` (+1.507 / −4.871), `gateway/run_turn.py`
  (+361 / −2.581) y `hermes_cli/banner.py` (+88 / −349).

### 2.5 Motor: instalación, actualización y arranque en `v1.0.2`

- **Instalador.** `scripts/install.sh` ya no crea un venv: prepara un Python de arranque e
  instala con `python -m pm.cli install`. Acepta `HERMES_REPO_URL` (`install.sh:23`),
  `--branch`, `--commit`, `--channel`, `--skip-browser` y `--skip-computer-use`. Las
  funciones que el touchpoint del fork edita hoy ya no existen: **no se puede re-aplicar,
  hay que reescribirlo** como una capa fina sobre esas opciones.
- **Lo que `pm` instala por defecto:** Chromium y `cua-driver`, salvo que se le pase
  `--without`. Publica `hermes`, `hermes-acp` y `hermes-agent` en `~/.local/bin`, salvo
  `cli.expose_on_path: false` (`hermes_cli/_launchers.py:1057`). Dos límites de esa
  clave: el instalador instala dependencias **antes** de la etapa de configuración, así
  que en una instalación nueva la semilla aún no la ha escrito; y en Windows el
  publicador sale por otra rama antes de leerla (`_launchers.py:1043`).
- **Checkout existente.** `install.sh` reconoce un `hermes-agent` que ya es un checkout:
  puede cambiarle `origin`, guarda en una ref de respaldo los commits que no estén en la
  rama y hace `reset --hard` (`install.sh:783-933`). Un directorio ocupado que no sea un
  checkout lo rechaza (`:940`). La app, ante un checkout existente, **sigue la rama y no
  el commit empaquetado** (`apps/desktop/electron/bootstrap-runner.ts:139-145`).
- **Canal.** Upstream llama «stable» a la última release `vX.Y.Z` exacta
  (`hermes_cli/update_channel.py:87`). Las etiquetas del fork (`v…-janitor.N`) no encajan
  en ese patrón y la rama `stable` del fork usa el mismo nombre para otra cosa. Para el
  actualizador de upstream, un fork sin canal registrado sigue `main` (`:394`).
- **Actualizador.** Parte de los ayudantes que `janitor/update_core.py` importa de
  `hermes_cli.main` desaparecieron y otros lanzan `RetiredUpdaterHook`
  (`hermes_cli/_old_updater.py:247`): la instalación de dependencias por pip/uv que hace
  hoy el núcleo de Janitor no puede funcionar sobre `v1.0.2`. `hermes_cli/update_lock.py`
  sigue.
- **Backend.** La app ya no arranca `serve`: lanza `gateway ensure --json`
  (`apps/desktop/electron/main.ts:11161`). `serve` sigue pero imprime aviso de retiro
  (`hermes_cli/web_server.py:1385`). Hay un solo gateway por máquina para todos los
  perfiles, y lo arranca upstream con `python -m hermes_cli.main … gateway run` y
  `HERMES_HOME` fijado al home del perfil (`hermes_cli/gateway_runtime_start.py:163-176`),
  **sin pasar por `janitor/cli.py`**: lo que hoy hace el lanzador con monkey-patches no llega a
  ese proceso; solo llega lo que haga `register()` del plugin.
- **Persistencia.** Capa nueva `persistence/`; el lector de solo lectura es
  `persistence_assembly.open_persistence_reader` (`:259`), que **nunca crea, migra ni
  repara** el almacén: la migración de un `state.db` antiguo solo ocurre cuando el motor
  nuevo lo abre para escribir.
- **Semilla.** `janitor/seed.py` no toca un `config.yaml` que el usuario ya tiene: una
  clave nueva en la semilla no llega a los homes existentes.
- **Memoria.** `plugins/memory/` ya no trae proveedores. `honcho` y `holographic` son
  entradas del catálogo (`plugin-catalog/honcho.yaml`, `holographic.yaml`) que se
  instalan clonando de GitHub.
- **Nous.** `nous.guest` vale `True` por defecto (`hermes_cli/config_defaults.py:2634`);
  la semilla de Janitor no lo apaga.
- **Lo que sigue igual:** `.no-bundled-skills`, `skills.external_dirs`,
  `skills.trusted_project_dirs`, `desktop.repo_scan_enabled`, `plugins.enabled`, los
  skins YAML, y todos los ganchos que usa el plugin Janitor (`pre_gateway_dispatch`,
  `pre_llm_call`, `pre_tool_call`, secciones de prompt, comandos CLI, `register_skill`).
  `skills.project_discovery` cambió de significado: ahora solo carga raíces que estén en
  `trusted_project_dirs` (`config_defaults.py:1403`).

### 2.6 Escritorio en `v1.0.2`

- `apps/desktop` pasó de 3.076 a 6.615 archivos. Electron 44.10.2.
- **Parches de marca:** `node apps/desktop-janitor/scripts/build.mjs --check` contra el
  escritorio de `v1.0.2` → **173 de 286 resuelven; 113 fallan**, 50 en `electron/main.ts`.
  Reparto aproximado del informe: unos 20 por archivo eliminado o movido, unos 55 por
  código reestructurado (rediseño del parche) y unos 38 de re-anclado mecánico.
- **Arranque:** el home y el backend salieron de `main.ts` hacia `data-paths.mjs` y
  `source-backend.ts`. La URL del instalador sigue escrita a mano
  (`electron/bootstrap-runner.ts:232`), así que la instalación por script sigue viva.
  Existe además una variante sellada que trae Python y Node preparados por `pm`.
- **Empaquetado:** toda la configuración vive en `electron-builder.config.cjs`; ya no hay
  campo `build` en `package.json`, que es lo que lee hoy `build.mjs`. Targets de upstream:
  Windows solo `msix` (`:281`), macOS `dmg`+`zip` (`:225`), Linux `AppImage` (`:334`).
- **Actualización de la app:** upstream elige el mecanismo por el sello de compilación
  (`electron/install-stamp.ts:85`): `electron-updater`, `app-installer`,
  `microsoft-store`, `external` o relevo a los guiones de `scripts/desktop-update/`, que
  crecieron mucho.
- **Idioma:** el catálogo español se partió en `es.ts` más 34 archivos `es_*.ts`. Hay un
  mecanismo nuevo: un plugin puede registrar un `<idioma>.desktop.yaml`
  (`hermes_cli/plugins_context.py:798`, `agent/i18n_layers.py`) que el backend sirve
  encima del catálogo empaquetado.
- **Plugin de escritorio de Janitor:** las áreas y funciones del SDK que usa siguen
  existiendo, y también `<home>/desktop-plugins/<id>/plugin.js` y las rutas
  `/api/plugins/<nombre>/`. Con la navegación nueva, sus pantallas aparecen como destinos
  de la barra lateral. Existe un área nueva (`SIDEBAR_NAV_PREFS_AREA`) con la que un plugin
  oculta o reordena filas del menú.
- **Superficies nuevas** que no existían en la base: Hermes Cloud y «Machines», inicio de
  sesión con Nous, modelo gratuito `nous/welcome`, chat de configuración guiada en el
  primer arranque, conectores alojados, Webapp, Bot Screen, página «Agents» propia de
  upstream, y un plugin que se instala por defecto con red
  (`hermes_cli/default_plugins.py`).

### 2.7 Sin verificar

- Por qué se cerró el PR #90 y por qué las cuatro corridas del sync de noviembre salieron
  en verde sin abrir PR.
- Si `pm` publica el comando `janitor` y registra el entry point del plugin al instalar
  el checkout.
- Si `gateway ensure` puede lanzarse a través de `janitor.cli` y qué hace el lanzador
  `.hermes/bin/hermes` con `HERMES_HOME` cuando la app no lo pasa.
- Si un MSIX se puede instalar sin certificado de firma (el fork no tiene ninguno).
- Que la reinstalación sobre un `~/.janitor/hermes-agent` existente funcione de verdad:
  el código dice que el instalador lo acepta (2.5), pero no se ha ejecutado, ni se ha
  visto migrar un `state.db` real.
- Qué hace hoy un cliente `0.21.5-janitor.N` cuando `janitor update` descarga un árbol
  que solo se instala con `pm` (riesgo de la tarea F10-35).
- Si el plugin `honcho` del catálogo instala en `v1.0.2`: en `v0.22.5` no instalaba
  (upstream #146435), y fue el bloqueante del PR #90.
- Si la pestaña Proyectos se ve acoplada en la navegación nueva.
- El reparto fino de los 113 parches rotos por grupo (cifras del informe, aproximadas).
- Nada de esto se ejecutó: es lectura de código.

## 3. Decisiones del dueño

Cada una lleva la recomendación del orquestador. **D1 a D4 bloquean** el arranque de las
etapas 1 a 3.

| # | Decisión | Opciones | Recomendación |
|---|---|---|---|
| **D1** | Cómo instala la app el motor | (a) Como hoy: la app descarga `install.sh` del fork y el motor queda en `~/.janitor/hermes-agent`. (b) Paquete sellado: la app trae el motor dentro | **(a).** Conserva el contrato de instalación, `janitor update` y el actualizador de la Fase 9. (b) obliga a construir el paquete con `pm` y a rehacer la actualización. Condición: repositorio, guion y motor fijados al mismo commit también al reparar (F10-30) |
| **D2** | Aceptar `pm` como gestor de Python y dependencias | No hay alternativa real: el instalador de `v1.0.2` solo instala con `pm`. Lo que se decide es con qué valores | **Aceptarlo con:** Python 3.14 gestionado dentro de `~/.janitor`; sin Chromium ni `cua-driver` (decisión 2.10 vigente); sin comandos `hermes*` en `~/.local/bin`. Cambia el contrato de instalación de `AGENTS.md` (ya no hay `hermes-agent/venv`) |
| **D3** | Qué pasa con las instalaciones actuales (máximo 10 personas, `0.21.5-janitor.N`) | (a) Actualización en sitio: exige publicar antes una versión puente de la `0.21.5` que sepa entregar el relevo. (b) Reinstalar desde la app nueva sobre el mismo `~/.janitor`, conservando configuración, memoria y sesiones, con copia previa. (c) Nuevo punto cero: desinstalar y empezar | **(b),** si la tarea F10-33 demuestra que el instalador nuevo respeta el home y que los datos se pueden restaurar. El código que descarga una versión es el de la versión anterior (directiva #13), y ese código no sabe instalar sobre `pm`. **Consecuencia:** como todos los clientes siguen la rama `stable`, hace falta impedir que un cliente viejo cruce solo (F10-35); lo más simple es una última versión `0.21.5-janitor.N` «de corte» que avise y no descargue |
| **D4** | Plataformas del primer release tras el salto | Upstream dejó Windows solo en MSIX (Windows 11 22H2), macOS solo Apple Silicon (macOS 13+). El fork publica AppImage, NSIS x64, dmg arm64 y x64, y paquete de Arch | **Linux primero** (AppImage y paquete de Arch) como aceptación del salto. Windows y macOS arm64 en una segunda entrega, tras comprobar si se puede mantener NSIS. Retirar macOS x64 (Codex aplazaría la retirada hasta saber si alguien lo usa). Condición: el workflow de release exige hoy Windows y macOS arm64 para publicar; hay que cambiarlo antes de etiquetar (F10-57) |
| D5 | Proceso en segundo plano | Con `gateway ensure` queda un gateway por máquina vivo mientras se use Janitor. Upstream además ofrece arrancarlo al iniciar sesión | Aceptar el gateway único; **arranque al iniciar sesión apagado** por defecto, con el interruptor visible en Ajustes |
| D6 | Qué superficies nuevas de upstream se muestran | Lista de 2.6 | **Ocultar** todo lo que pide cuenta de Nous o lleva a páginas con marca Hermes: Cloud, Machines, inicio de sesión, modelo gratuito, tarjeta de crear cuenta, conectores alojados, Bot Screen, chat de configuración guiada (corre sobre el modelo gratuito) y el plugin por defecto. **Mostrar** lo local: modelos locales, rutinas y bandeja, `/rewind`, `/mcp`. **Webapp:** apagada, como viene |
| D7 | Página «Agents» de upstream frente a la pantalla «Agentes» de Janitor | (a) Conservar la de Janitor y ocultar la de upstream. (b) Adoptar la de upstream y mover ahí las plantillas | **(a)** en el salto; (b) se evalúa después (F10-62) |
| D8 | Memoria opcional | `holographic` y Honcho pasan a instalarse del catálogo de plugins, que la app oculta (decisión 2.10) | Permitir que Janitor instale **solo esos dos**, fijados a un commit, desde sus propios flujos guiados; el catálogo sigue oculto |
| D9 | Número de versión | Tras el salto la versión mostrada sería `1.0.2-janitor.1`. En `origin` existe una etiqueta antigua del fork llamada `v1.0.0` | Seguir el esquema actual (`v<upstream>-janitor.N`, rama `stable`). Decidir si la etiqueta antigua `v1.0.0` se deja o se retira |

### 3.1 Decisiones tomadas por el dueño (2026-12-12)

No se reabren sin él (directiva #20). «≠» marca dónde eligió distinto de la recomendación.

| # | Decidido | Efecto en el tablero |
|---|---|---|
| D1 | Instalación **como hoy**: la app descarga el instalador del fork; motor en `~/.janitor/hermes-agent` | F10-30, F10-41 |
| D2 | `pm` aceptado **con valores Janitor**: Python 3.14 dentro de `~/.janitor`, sin Chromium ni `cua-driver` en la base, sin comandos `hermes*` en el PATH | F10-16, F10-30, F10-31; contrato de instalación en F10-51 |
| D3 | Instalaciones actuales: **reinstalar sobre el mismo home** conservando datos, condicionado a F10-33 | F10-33, F10-34 |
| D3b | Freno para clientes viejos: **versión de corte `0.21.5-janitor.7`**, única excepción a la pausa de publicaciones; solo añade el freno | F10-35 |
| D4 ≠ | **Linux, Windows y macOS Apple Silicon a la vez** en la primera versión. macOS Intel se retira | F10-31 y F10-57 dejan de ser «segunda entrega»; F10-56 exige las tres |
| D4b | Windows **mantiene NSIS** (`.exe` sin firmar), forzándolo sobre la configuración de upstream. Si no resulta viable, se vuelve al dueño | F10-47 (nueva, se hace pronto), F10-40 |
| D5 ≠ | Gateway único **con arranque al iniciar sesión por defecto**, con interruptor para apagarlo. El servicio de sistema lleva prefijo `janitor-` (directiva #5) | F10-16, F10-49 (nueva) |
| D6 | **Ocultar** todo lo que pide cuenta de Nous o muestra marca Hermes: Cloud, Machines, inicio de sesión, modelo gratuito, crear cuenta, conectores alojados, Bot Screen, chat de configuración guiada; apagar el plugin por defecto | F10-44, F10-16 |
| D6b ≠ | **Visibles:** modelos locales, rutinas y bandeja, `/mcp` y retroceder chat, **y la Webapp** | F10-44, F10-48 (nueva) |
| D6c | Webapp **visible pero apagada** por defecto; solo el propio equipo y la red local. El acceso por URL pública queda oculto hasta revisarlo aparte | F10-48 |
| D7 | Queda la pantalla **«Agentes» de Janitor**; la página de upstream se oculta. Unificarlas se evalúa después | F10-44, F10-45 |
| D8 | Memoria opcional: Janitor instala **solo `holographic` y Honcho**, fijados a un commit, desde sus flujos guiados; el catálogo sigue oculto | F10-19 |
| D9 | Versión `1.0.x-janitor.1` con el esquema actual. La etiqueta antigua `v1.0.0` del fork **se retira**; borrarla es una acción sobre algo publicado: la hace el dueño o la ordena expresamente | F10-58 (nueva) |
| Base | La **`0.21.5-janitor.6`**, que se está publicando, es la base del salto. Después **se pausan las publicaciones** hasta terminar, salvo la `.7` de corte. Las tareas decididas y sin implementar (F1-34, F8-27 a F8-30) se hacen después, sobre la base nueva | regla 5 de la sección 4; F10-02 |
| Objetivo | **`v1.0.4`** en lugar de `v1.0.2` (decidido el 2026-12-14, con el trabajo aún sin empezar). Rama `upstream-sync-v1.0.4`; versión `1.0.4-janitor.1` | F10-02; F10-55 solo si upstream publica otra antes de terminar |
| Hooks | Hasta que cierre F10-21, commits y push de la rama del salto van **sin los hooks** de upstream; el lint se corre a mano sobre lo tocado (2026-12-14) | F10-21 |
| MCP | Se **retiran** los endpoints propios `discover` y `logs` de servidores MCP y su touchpoint: nada los usa (2026-12-14) | F10-14 |
| Textos del motor | El catálogo español de upstream se pasa a marca Janitor **por reglas** al generarlo (`janitor.locales.brand`), no frase por frase (2026-12-14) | F10-14 |
| Actualización: fallo de `pm` | Si `pm` o la prueba de arranque fallan tras el pull, **se vuelve a la versión anterior** y se sale con error; «quedó como estaba» solo se dice si se verificó (2026-12-14) | F10-13 |
| Actualización: fallo tardío | Tras el punto de confirmación, un paso fallido **sale con error** y se repara al reintentar; no «éxito con aviso» (2026-12-14) | F10-13, F10-42 |
| Actualización: mantenimiento | La rutina de mantenimiento de upstream **no se ejecuta** (skills empaquetadas, plugins por defecto, catálogo de modelos) (2026-12-14) | F10-13 |
| Actualización: gateway | El gateway de la instalación **se pausa siempre** antes de mover el checkout y se reanuda tras éxito, fallo o cancelación (recomendación de Codex, distinta de la del diseño) (2026-12-14) | F10-13, F10-49 |
| Logins externos | `auth.adopt_external_logins` queda **encendido, como upstream**: el motor puede usar como proveedor la sesión de Claude Code o Codex del equipo. Distinto de lo recomendado; la directiva #19 («nunca lee ni copia sus credenciales») hay que reescribirla para decir que eso vale para los obreros y no para el proveedor de IA (2026-12-14) | F10-51 |
| Plugins por defecto | La base **no descarga ninguno**: `google`, `qqbot` y `weixin` se rechazan en la semilla junto al conector móvil; **sin consulta diaria** al catálogo (`plugins.auto_update_check_hours: 0`) (2026-12-14; commit `3dd7eaa78d`) | F10-16, F10-34 |
| Búsqueda web | La búsqueda sin clave por niveles gratuitos de terceros queda **encendida, como upstream**; se explica en la guía de primeros pasos (2026-12-14) | F10-51 |
| Lista de modelos | La descarga de la lista de modelos desde el sitio de Nous queda **encendida, como upstream**. Distinto de lo recomendado (2026-12-14) | — |
| `holographic` | Se ofrece con **skill guiada propia**, fijada a un commit (2026-12-14) | F10-22 (nueva) |
| Honcho local antiguo | La skill **ofrece reconstruir** el servidor con confirmación, conservando volúmenes; antes hay que probar con Docker que los datos antiguos sobreviven (2026-12-14) | F10-23 (nueva) |
| Actualización: cambios locales | Si los cambios locales del usuario chocan al reponerlos, `janitor update` **sale con error y explicación** (el motor sí quedó actualizado; los cambios quedan guardados) (2026-12-14) | F10-13 |
| Actualización: pausa fallida | Si la pausa del gateway falla sin rechazo explícito, **se sigue con aviso** (2026-12-14) | F10-13 |
| `holographic`: deshacer | Deshacer vuelve **siempre a la memoria integrada**, nombrando la anterior sin restaurarla (2026-12-14) | F10-22 |
| Windows: comando | `janitor` va en `%USERPROFILE%\.local\bin` y es un **`janitor.exe` real**, no `.cmd` (distinto de lo recomendado) (2026-12-14) | F10-31, F10-51 |
| Enlaces | El esquema pasa de `hermes://` a **`janitor://` ahora** (distinto de lo recomendado); se pierden los botones «Add to Hermes» (2026-12-14) | remate de escritorio |
| Bot Screen | Se oculta **solo la parte gestionada en la nube de Nous**; la parte local queda visible (matiza D6) (2026-12-14) | F10-44 |
| Página Agentes de upstream | **Visible por ahora**, junto a la de Janitor; unificar después del salto (2026-12-14) | — |
| Proyectos de upstream en la barra | **Visibles**: son el reflejo de los proyectos adoptados (2026-12-14) | — |
| Nous Portal como proveedor | **Se queda** como uno más en «Otros proveedores» (2026-12-14) | — |
| Métricas compartidas | **Ocultarlo todo**: ni consentimiento ni interruptor ni enlace (2026-12-14) | F10-44 |
| Reparar instalación | **No retrocede**: si el motor ya pasó el commit de la app, se queda en su versión (2026-12-14) | F10-30, F10-31 |
| Actualizar con backend remoto | El botón **se niega con mensaje** y remite a `janitor update` en ese equipo (2026-12-14) | F10-42 |
| Servicio del gateway | **Excepción a la directiva 5**: conserva el nombre de upstream; Janitor no crea otro ni lo renombra. Sustituye la parte «prefijo `janitor-`» de D5 (2026-12-15) | F10-49, F10-51 |
| Pantalla de Janitor | La pantalla «Agentes» de Janitor pasa a llamarse **«Plantillas»** (2026-12-15) | F10-45 |
| Webapp | **Sustituye a D6c:** la app oculta la tarjeta «Acceso web» (iniciar desde ella exige cuenta de Nous); solo `janitor webapp` desde el terminal; no oficial en este salto (lo que sirve se compila sin la marca de Janitor) (2026-12-15) | F10-48 |
| AGENTS.md | Directivas completas en `docs/janitor/directivas.md` (versión que manda); resumen en la raíz; exención acotada en la comprobación de tamaño de upstream (2026-12-15) | F10-51 |
| CI por PR | Suite de Linux una vez (`tests.yml :: test`; se retira `python-tests`); macOS y Windows solo en PR que toquen la capa Janitor, sus pruebas o los instaladores (2026-12-15) | F10-57 |
| Skills de proyecto: orden de barra | Se **cierra** con un touchpoint en upstream (`plugin-skill-offer-gate`); kanban y cronjob se cierran en la guardia; quedan como límites declarados las skills precargadas de una sesión y la skill automática de un canal (2026-12-15) | F10-52 |
| Plugins por defecto | Interruptor propio en upstream (`default-plugins-off`, `plugins.install_defaults: false`), en la semilla y en la migración v3 (2026-12-15) | F10-52 |
| Plugins desde un repositorio | **Se quita el enlace** `janitor://plugin/install`; se conserva pegar la URL en Ajustes. `manage_catalog` apagada en la semilla (2026-12-17) | F10-52 |
| Enlace MCP | `janitor://mcp/install` **se queda bloqueado**: ningún enlace instala nada (2026-12-17) | F10-52 |
| `--branch` | `janitor update` **rechaza siempre** una rama distinta de `stable`; `--commit` se valida contra `origin/stable` (2026-12-17) | F10-13 |
| Agentes creados por la vía de upstream | Se cierra con **un touchpoint en upstream** (`profile-create-hooks`); skills de upstream ya copiadas: **orden explícita** `janitor limpiar-skills`; plugins por defecto que activó el motor: **se apagan sin desinstalar** (2026-12-17) | F10-52 |
| CI | **PR en borrador** hacia `main` para ejecutar el CI (reck74/Janitor-Agent#135); no se fusiona sin orden (2026-12-17) | F10-50 |
| Pruebas reales | Abrir la app y probar la actualización **en un HOME aislado y sin instalar servicio**; consultas de solo lectura a systemd permitidas (2026-12-17) | F10-32, F10-46 |
| Docker | **Autorizada** la prueba con Docker de los datos del Honcho antiguo, con nombres de prueba y borrando al terminar (2026-12-17) | F10-23 |
| App en Windows y macOS | Actualizar la app (no solo el motor) con manifiesto firmado en Windows y macOS queda **para después del salto**, como tarea propia; la guía y la app lo dicen (2026-12-17) | F10-65 (nueva) |
| Textos de la app (2026-12-18) | Temas: se dejan **los provisionales**. Textos de Nous como proveedor: **se dejan** (son parte de usar ese proveedor). Descripciones de los plugins del motor: **tabla de descripciones en español en la app**. Versión requerida: se deja «Janitor 1.0.4» | F10-45, F10-49 |
| Migración de upstream de lo que salió del core (2026-12-18) | **Se permite**, como excepción a la directiva 8: instala, al commit del catálogo, el plugin de una función que el usuario ya usaba (Copilot, Home Assistant, Gemini…). Sus avisos salen en español y con la orden `janitor` (touchpoint `left-core-copy`) | F10-52 |
| `google` = proveedor Gemini (2026-12-18) | **Apagado solo si no se usa**: no viene en la base; deja de estar en `plugins.disabled` de la semilla y de v3; se instala y enciende solo a quien usa Gemini, también si lo elige con la app abierta (touchpoint `left-core-provider-recheck`) | F10-52 |
| Arranque | Plan aprobado. Se registran las decisiones y **se espera** a que el dueño confirme la `.6` publicada antes de cualquier acción remota o rama | etapa 0 |

## 4. Estrategia

1. **Un solo salto a `v1.0.2`.** Parar en versiones intermedias obligaría a dejar verdes
   todos los gates en cada parada, y los parches del escritorio se re-anclarían varias
   veces contra código que upstream volvió a mover.
2. **Rama `upstream-sync-v1.0.2`** desde `main`. El nombre hace que al fusionarla corran
   `upstream-sync-verify` y `e2e` (directiva #11).
3. **El merge es mecánico; el trabajo va después.** En el merge, cada touchpoint `reapply`
   toma la versión de upstream sin más, y cada `ours` conserva la del fork. La rama queda
   rota a propósito. Cada touchpoint se re-aplica luego en su tarea, y antes de
   re-aplicar se pregunta si upstream ya cubre el caso: un touchpoint que se puede retirar
   se retira. La regla vale también para los archivos de touchpoint que git fusionó sin
   conflicto, y cada entrada de `janitor/overlay.yaml` tiene una tarea dueña (tabla al
   final de la sección 5).
4. **Congelar el objetivo.** `v1.0.2` no se mueve durante el trabajo. Si al terminar
   upstream publicó otra `1.0.x`, se trae en un sync pequeño aparte (F10-55), antes de
   etiquetar.
5. **`main` quieto mientras dure (decisión del dueño, 2026-12-12).** La base es la
   `0.21.5-janitor.6`. Después de ella no se publica nada hasta terminar el salto, salvo
   la `.7` de corte (F10-35). A `main` solo entran esa versión y arreglos imprescindibles,
   que la rama del salto recoge con un merge. Las funciones pendientes se implementan
   después, sobre la base nueva.
6. **Archivos de un solo escritor.** `janitor/overlay.yaml` y
   `tests/janitor/test_janitor_overlay_contract.py` los toca casi cada tarea. Solo los
   escribe el orquestador: cada tarea entrega su fragmento en el informe.
7. **Seguridad del equipo de desarrollo.** Ninguna orden `janitor`, `hermes` o
   `python -m janitor…` (ni `--help`) sin `HOME=… HERMES_HOME=…` bajo
   `/var/tmp/janitor-e2e/` en la misma línea. Sin cargas concurrentes de pruebas.

## 5. Tablero de tareas

Estados y niveles de auditoría: los del tablero general
([`janitor-desktop-app.md`](janitor-desktop-app.md), sección 5). Todas `pendiente`.
Tamaño: P (una sesión corta), M (una sesión larga), G (varias).

### Etapa 0 — Preparación (no depende de D1–D4)

| ID | Tarea | Alcance | Verificación | Tam. |
|---|---|---|---|---|
| F10-00 | ~~Aprobar este plan y resolver las decisiones. Segunda opinión de Codex~~ **Hecho (2026-12-12)** | este archivo | sección 3.1, sección 10 y bitácora | P |
| F10-01 | **Hecho (2026-12-14), sin auditar:** cron del sync semanal pausado (queda el disparo manual) y cerrados los issues #115, #124 y #133 enlazando este plan | `.github/workflows/upstream-sync.yml` | el workflow solo tiene `workflow_dispatch` | P |
| F10-02 | **Hecho (2026-12-14), sin auditar; rama `upstream-sync-v1.0.4` en `origin`, commit de merge `6099917925`.** Cuando el dueño confirme que la `0.21.5-janitor.6` está publicada (PR #131 fusionado y etiqueta), crear la rama desde ese commit. Merge de `refs/upstream-tags/v1.0.2` según la regla 3 de la sección 4, poda de workflows, `upstream.base` | todo el árbol de upstream; `janitor/overlay.yaml` (solo `base`) | sin marcadores de conflicto; `git diff refs/upstream-tags/v1.0.2 HEAD` solo muestra `fork_paths`, los touchpoints `ours` y los workflows podados | M |
| F10-03 | **Hecho (2026-12-14), sin auditar y sin validar en GitHub Actions; commit `1abf5d17e3`.** Entorno de pruebas sobre `pm` y Python 3.14: CI y guion de verificación. Referencia: `3513f025ef`, `45329ea4b0`, `5edc7414e9` | `.github/workflows/{tests,janitor-ci}.yml`, `scripts/janitor-sync-verify.sh` | `scripts/run_tests.sh tests/janitor/` arranca y recoge las pruebas (aún con fallos) | M |

### Etapa 1 — Motor (capa Python)

F10-10 va primero porque toca muchos archivos; después, las demás tienen alcances
disjuntos y pueden ir en paralelo.

| ID | Tarea | Alcance | Depende | Verificación | Tam. |
|---|---|---|---|---|---|
| F10-10 | **Hecho (2026-12-14), sin auditar; commit `51d58b207b`.** Leer YAML con `hermes_yaml` en la capa Janitor. Referencia: `606b8d86ae` | los 16 módulos de `janitor/` con `import yaml` | F10-02 | ningún `import yaml` en `janitor/`; las pruebas de esos módulos | P |
| F10-11 | **Hecho (2026-12-14), sin auditar; commit `6a51b1db4e`.** Versión y empaquetado: de dónde sale `1.0.2+janitor.1` con `version = "0.0.0"`; entry points `janitor` y plugin. Referencia: `22e2d96776` | `pyproject.toml`, `uv.lock`, `hermes_cli/__init__.py`, `janitor/version.py` | F10-02 | pruebas `version` y `packaging`; el plugin `janitor` se descubre por los metadatos de una instalación hecha con `pm`, no solo por estar declarado | M |
| F10-12 | **Hecho (2026-12-14), sin auditar; commit `a7d3de22e1`.** Lanzador y monkey-patches: importar `hermes_bootstrap` primero; parchear solo `get_random_tip`; el lado Janitor del canal sin `_UPDATE_BRANCH` (la sonda nueva sigue la rama del checkout: comprobar si el touchpoint `update-channel` se retira; el cambio en `hermes_cli/banner.py` lo escribe F10-14); quitar el import de Honcho; siembra, migración de layout y entorno hechos **antes** de entregar `gateway ensure`. Referencia: `3274ec8820` | `janitor/cli.py`, `janitor/release_channel.py`, `janitor/tips_es.py` | F10-10 | `tests/janitor/test_janitor_monkeypatch_signatures.py`; `--check-tag v1.0.2-janitor.1`; `gateway ensure --json` a través del lanzador deja la salida legible por la app | M |
| F10-13 | **Hecho (2026-12-14), sin auditar; commit `5b9578f5ed`; diseño revisado por Codex.** Sin verificar: instalación real, `pm` real, gateways reales, Windows. **Flujo de actualización.** Rediseñar `run_janitor_update`: lo posterior al pull corre en un intérprete nuevo del código descargado y sincroniza con `pm`; sin relevo al actualizador de upstream ni comandos `hermes*` publicados; se conservan `--commit`, los códigos de salida y la rama `stable`; el bloqueo se mantiene hasta comprobar la generación instalada. Incluye el touchpoint `update-single-flight`. Se retiran pip/uv, la búsqueda de `venv/bin/python` y los ayudantes privados del TUI. Referencia: `6bb90602c5`, `b0b386d8b7`, `janitor/update_child.py` del PR #90 | `janitor/update_core.py`, `janitor/update_bootstrap.py`, `janitor/update_child.py` (nuevo), `janitor/plugin/gateway_update.py`, `gateway/slash_commands.py` | F10-12, D1, D2 | `tests/janitor/test_janitor_update_*.py`; en un HOME aislado: actualización real entre dos commits de la rama, fallo de `pm` y reintento, y un segundo actualizador a la vez | G |
| F10-14 | **Hecho (2026-12-14), sin auditar; commit `aa64bbaac1`.** Re-aplicar los touchpoints de texto y marca del motor: `banner` (4 archivos), `update-channel` (la parte de `hermes_cli/banner.py`), `runtime-copy` (7), `backend-user-copy`, `mcp-dashboard-endpoints`. En cada uno, primero comprobar si upstream ya lo cubre | los archivos de esos cinco touchpoints; no toca `gateway/slash_commands.py` | F10-02 | las pruebas `verify: test:<id>` de cada uno; aserciones de banner según la directiva #12 | G |
| F10-15 | **Hecho (2026-12-14), sin auditar; commit `a3ca501ca4`.** Persistencia y proyectos: sesiones con `open_persistence_reader` y `persistence.conversation.sessions`; reemplazos de `served_profile_child_env` y `_normalize_approval_mode`; rehacer la prueba de la directiva #15 sobre la capa nueva | `janitor/proyectos/{sesiones,seguridad,ejecucion}.py`, `janitor/desktop_plugin/perfiles.py`, sus pruebas | F10-10 | `tests/janitor/test_janitor_proyectos_*.py`, `test_janitor_no_duplicate_methods.py`; prueba con dos homes (A→B→A) | G |
| F10-16 | **Hecho (2026-12-14), sin auditar; commit `ab631a6e9d`.** El arranque al iniciar sesión no existe como clave de configuración en v1.0.4: D5 pasa al instalador (F10-30) y a F10-49. Semilla y catálogo (solo homes nuevos; los existentes son F10-34): `nous.guest: false`, `cli.expose_on_path: false`, plugin por defecto apagado sin apagar la descarga del navegador, arranque al iniciar sesión (D5), nuevo significado de `skills.project_discovery` (revisar la guarda de F8-16); catálogo: `docx`/`xlsx`/`powerpoint` → `microsoft-office`, `notion` | `assets/janitor/config.yaml`, `janitor/seed.py`, `janitor/catalog.yaml`, `janitor/templates/`, `janitor/proyectos/skills.py` | D5, D6 | `python -m janitor.catalog check`; pruebas de semilla; un home sembrado no crea `~/.hermes` | M |
| F10-17 | **Hecho (2026-12-14), sin auditar; commit `4c87e2dc1b`.** Plugin Janitor con gateway único: todo lo que el gateway necesita debe salir de `register()`, no del lanzador (los parches de `argparse` y `cmd_update` no llegan a ese proceso) | `janitor/plugin/`, salvo `gateway_update.py` | F10-12 | pruebas del plugin; un gateway arrancado como lo arranca upstream muestra textos en español, tips, canal y `/update` de Janitor | M |
| F10-18 | **Hecho (2026-12-14), sin auditar; commit `31044b3258`.** Se retiran `tui-test-timeout` y `web-typecheck`. TUI y web: re-aplicar `tui-branding-hook`, `tui-test-timeout` y `web-typecheck`; reubicar la prueba que upstream movió; reemplazo de `resolve_skin` | `ui-tui/src/components/branding.tsx`, `ui-tui/src/theme.ts`, `ui-tui/vitest.config.ts`, la prueba de branding, `web/package.json`, `tests/janitor/test_janitor_skin.py` | F10-02 | `npm run build` y `npm test` en `ui-tui` (directiva #7); job `web-tests` | M |
| F10-19 | **Hecho (2026-12-14), sin auditar; commit `ffa30771c1`.** Solo Honcho; `holographic` necesita skill propia (pendiente de decisión del dueño). Sin verificar: Docker, dependencias reales del plugin, activación de punta a punta. Memoria opcional: Honcho y `holographic` desde el catálogo, fijados a un commit; reescribir el guion de la skill sin `plugins.memory.honcho.*` | `janitor/skills/services/janitor-honcho/`, `assets/janitor/honcho.json`, `janitor/services.py` | D8 | el plugin instala en un HOME aislado; pruebas de servicios | M |
| F10-21 | **Parcial (2026-12-14); commit `7f6495642c`.** `just ruff janitor tests/janitor` y `just check --only shims` en verde. Los hooks siguen sin exigirse: `just pre-push` falla en la rama (en su mayoría por el merge de upstream) y de Janitor quedan hallazgos que piden reestructurar: fixtures compartidos (F811), 13 de tipos (`ty`), lectores de `.env`, `create_profile` frente a `provision_profile`, `install-root`. Dejar la capa Janitor limpia bajo el lint de upstream (`just ruff`: 292 avisos en `janitor/` y `tests/janitor/`, 207 con arreglo automático) y su comprobación de imports (`just check --only shims`), y **volver a exigir los hooks** de `lefthook.yml` desde entonces. Decisión del dueño (2026-12-14): hasta que esta tarea cierre, commits y push de la rama del salto van sin hooks, corriendo el lint a mano sobre lo tocado | `janitor/`, `tests/janitor/` (solo formato y avisos, sin cambios de comportamiento) | F10-15, F10-20 | `just ruff janitor tests/janitor` y `just check --only shims` en verde; un commit pasa por el hook | M |
| F10-22 | **Hecho (2026-12-14), sin auditar; commit `e03a25e50a`.** Sin verificar: activación y deshacer reales. Skill `janitor-holographic` (decisión del dueño, 2026-12-14): enseña qué se descarga, instala el plugin en el commit fijado `8e91e977510312e7208b649022662d4344a7065b`, lo activa, comprueba con `memory status` y sabe deshacerlo; entrada en `janitor/catalog.yaml` | `janitor/skills/<grupo>/janitor-holographic/`, `janitor/catalog.yaml`, pruebas propias | F10-19 | pruebas de la skill; instalación real con dependencias en HOME aislado | M |
| F10-23 | Honcho local antiguo (decisión del dueño, 2026-12-14): la skill ofrece reconstruir el servidor con confirmación, conservando volúmenes. Requiere probar con Docker que una base creada por el servidor anterior funciona con el nuevo; sin esa prueba no se entrega | `janitor/skills/services/janitor-honcho/` | F10-19 | prueba real con Docker, autorizada por el dueño | M |
| F10-20 | Cierre parcial de la etapa: `tests/janitor/` en verde **salvo** las pruebas de contrato de instaladores y de actualización de la app, que dependen de las etapas 2 y 3 y se listan por nombre; el cierre completo es F10-50 | lo que quede, dentro de `fork_paths` | F10-10 a F10-19 | `scripts/run_tests.sh tests/janitor/` con la lista de exclusiones escrita en la bitácora | M |

### Etapa 2 — Instalación

| ID | Tarea | Alcance | Depende | Verificación | Tam. |
|---|---|---|---|---|---|
| F10-30 | **Hecho (2026-12-14), sin auditar; commits `b043823848`, `7dae323f3c`.** Instalación real por etapas en HOME aislado comprobada por el subagente. La semilla corre tras `python-deps` (necesita ruamel), antes de `products`, que es la primera etapa que publica comandos. Sin verificar: corrida sin etapas, macOS, shellcheck, reinstalación sobre 0.21.5. Reescribir el touchpoint de `install.sh` como capa fina: repo y rama del fork, `~/.janitor`, sin navegador ni `cua-driver`, rechazo de homes `janitor-core`, semilla **antes** de instalar dependencias (para que `cli.expose_on_path: false` ya esté escrito), comando `janitor` publicado de forma explícita, mensajes en español. Repositorio, guion y motor quedan en el **mismo commit del manifiesto firmado**, también al reparar un checkout existente | `scripts/install.sh` | D1, D2, F10-11 | prueba `install-sh`; `bash -n`; con `stable` avanzando entre etapas, el `HEAD` final es el commit pedido | G |
| F10-31 | **Hecho (2026-12-14), sin auditar y SIN EJECUTAR en Windows; commits `54daca0825`, `66c9d2ddab`, `49da0439b7`.** `janitor.exe` real en `%USERPROFILE%\.local\bin` (decisión del dueño); `<home>\bin` fuera del PATH. No hay `pwsh` en el equipo: 27 pruebas solo corren en Windows. Lo mismo en Windows (entra en la primera versión: D4). Allí `cli.expose_on_path` no aplica: comprobar qué comandos deja upstream en la carpeta `bin` del home y retirar los `hermes*` | `scripts/install.ps1` | D4, F10-30 | prueba `install-ps1`; job `install-e2e` de Windows | G |
| F10-32 | Instalación real por etapas en un HOME vacío | — | F10-20, F10-30 | motor en `~/.janitor/hermes-agent` en el commit pedido; sin `hermes*` en `~/.local/bin`; sin `~/.hermes`; sin Chromium ni `cua-driver`; `janitor --version` → `THE JANITOR v1.0.2-janitor.1`; tiempos y tamaño anotados | M |
| F10-33 | Camino de las instalaciones actuales según D3: instalar la `0.21.5-janitor.N` vigente en un HOME aislado con datos de prueba (dos perfiles, uno sin usar, y un `config.yaml` editado a mano) y llevarla a la versión nueva. Parar lo que escriba, copiar de forma consistente el `state.db` de **cada perfil**, abrir con el motor nuevo | lo que decida D3 | D3, F10-32 | mensajes, relación entre sesiones, memoria y proyectos siguen ahí; la copia permite volver al motor anterior y se comprueba volviendo; copia en `~/.janitor/.backup/` | G |
| F10-34 | **Hecho (2026-12-15), sin auditar; commit `31426634c5`.** `LAYOUT_VERSION` = 3; corre antes que el catálogo. Sin ejecutar en una instalación real, Windows ni macOS. Homes existentes: llevar a su `config.yaml` las claves que la semilla nueva da a los homes nuevos (`nous.guest: false` y las demás de F10-16) como paso de migración de layout (directiva #10): sube `LAYOUT_VERSION`, copia previa, `--dry-run` | `janitor/home.py`, `janitor/migrations/`, `scripts/migrate-*.sh`, sus pruebas | F10-16 | un home con `config.yaml` editado recibe las claves y conserva lo demás byte a byte | M |
| F10-35 | Clientes viejos y rama `stable`: diseñar y probar qué ve un cliente `0.21.5-janitor.N` (app, terminal y Telegram `/update`) cuando `stable` pasa a la versión nueva. **Decidido (D3b):** una `0.21.5-janitor.7` de corte, única publicación durante la pausa, cuyo `janitor update` no descarga una versión que exige reinstalar y explica en español qué hacer. No lleva nada más. La etiqueta la ordena el dueño | `janitor/update_core.py` y `janitor/desktop-compat.json` **en `main`, antes del salto** | D3 | un cliente de la versión de corte, con `stable` ya en la versión nueva, no cambia nada en disco y muestra el aviso; un cliente anterior a la de corte queda descrito con su recuperación | M |

### Etapa 3 — Escritorio

| ID | Tarea | Alcance | Depende | Verificación | Tam. |
|---|---|---|---|---|---|
| F10-40 | **Hecho (2026-12-14), sin auditar; commit `c096767cc3`.** Sin compilar ningún paquete real; la ruta NSIS nunca se ejecutó (F10-47). Overlay de build sobre `electron-builder.config.cjs`: identidad del producto, targets según D4, sello de compilación. Referencia: `eee5bef4bf` | `apps/desktop-janitor/scripts/`, `apps/desktop-janitor/electron-builder.janitor.json` | D4 | `node --test apps/desktop-janitor/scripts/*.test.mjs`; `productName` empaquetado sin cambios | G |
| F10-41 | **Hecho (2026-12-14), sin auditar; commit `2d121cc581`.** 55/55 parches propios. Sin abrir la app: arranque en frío, gateway vivo y cambio de perfil quedan para F10-46 (guion en la bitácora del subagente, `/var/tmp/janitor-e2e/f10-41/`). Parches de arranque (P1, P2, P3, P16) sobre `data-paths.mjs`, `source-backend.ts` y `bootstrap-runner.ts`; la app arranca `gateway ensure` a través de Janitor, por las dos vías que usa upstream (comando publicado y `python -m`) | `apps/desktop-janitor/brand/{patches,install-boot,first-run}.mjs` | D1, F10-12 | `build.mjs --check` para esos ids; con la app compilada: arranque en frío, conexión a un gateway ya vivo, y cambio de perfil A→B→A, todo con un Hermes instalado al lado, sin que nada toque `~/.hermes` | G |
| F10-42 | **Hecho (2026-12-14), sin auditar; commit `49da0439b7`.** Contrato app↔motor: 2. Touchpoint nuevo `dashboard-update-janitor`. Sin app real, Windows ni macOS; `windows.ps1` del relevo sigue siendo el de upstream. Actualización de la app (P13, P19–P22) y guiones `scripts/desktop-update/`: mecanismo de upstream en `external`, actualizador de la Fase 9 encima; subir el número de contrato | `apps/desktop-janitor/brand/{app-update,app-update-patches,compat,release-channel}.mjs`, `scripts/desktop-update/`, `janitor/desktop-compat.json` | F10-13 | pruebas `desktop-update-*`; `tests/scripts/desktop_update/` | G |
| F10-43 | **Hecho (2026-12-14), sin auditar; commit `da47133d0b`.** Nada visto en pantalla. Texto e idioma (P4, P6, P7, P8, P10): reglas de marca sobre los 35 archivos del catálogo español; español por defecto aunque el sistema esté en otro idioma | `apps/desktop-janitor/brand/{literals,catalog-rules,catalog-overrides,platforms,theme,palette}.mjs`, `brand/plugin-locales/` | F10-02 | la prueba de «Hermes» en texto visible en español | G |
| F10-44 | **Hecho (2026-12-14), sin auditar; commit `dfefd3d89f`; remate en curso por decisiones posteriores.** Nada visto en pantalla; sin comprobación de tipos con `tsc`. Superficies ocultas: P9 y P18 rehechos, más la lista de D6 y D7; preferir `SIDEBAR_NAV_PREFS_AREA` a un parche cuando alcance | `apps/desktop-janitor/brand/hidden-surfaces.mjs`, `brand/inventory/` | D6, D7 | inventario de URLs de Nous sin entradas nuevas visibles | G |
| F10-45 | **Hecho (2026-12-15), sin auditar; commits `b4c6ceece2`, `31426634c5`.** Proyectos es página en el shell nuevo y pestaña en el clásico; la pantalla de Janitor se llama «Plantillas». Nada visto en pantalla. Plugin de escritorio en la navegación nueva: Servicios, Skills, Agentes, Obreros en la barra; pestaña Proyectos | `janitor/desktop_plugin/` | F10-15 | pruebas del plugin; capturas de cada pantalla en la app compilada | M |
| F10-47 | **Pronto, antes que el resto de la etapa:** comprobar en CI que el `.exe` NSIS x64 se puede seguir construyendo sobre el empaquetado de `v1.0.2` y que la app instalada arranca (D4b). Si no es viable, parar y volver al dueño | `apps/desktop-janitor/scripts/`, `electron-builder.janitor.json` | F10-02 | job de Windows: instalador construido, instalado en silencio y prueba de arranque | M |
| F10-48 | **Hecho (2026-12-15), sin auditar; commits `141a41c5e1`, `07411ec2b4`. Cambia D6c por decisión del dueño:** la app oculta «Acceso web»; la Webapp queda apagada, sin anunciar y solo desde `janitor webapp`; entregarla con marca es tarea posterior al salto. Webapp visible y apagada por defecto (D6c): reglas de marca e idioma sobre sus pantallas; solo equipo y red local; el acceso por URL pública, oculto | `apps/desktop-janitor/brand/` (archivos nuevos propios de la Webapp), `assets/janitor/config.yaml` solo si F10-16 ya cerró | F10-43, F10-16 | la prueba de «Hermes» en texto visible cubre la Webapp; encendida en un HOME aislado, responde en `localhost` y no ofrece URL pública | G |
| F10-49 | **Hecho (2026-12-15), sin auditar; commit `31426634c5`. El dueño decidió la excepción a la directiva 5: el servicio conserva el nombre de upstream (`hermes-gateway-<hash>` y equivalentes).** La etapa `gateway` lo activa por defecto, también desde la app; `--no-gateway-service` declina. Nada probado contra systemd, launchd ni Windows reales. Arranque al iniciar sesión por defecto (D5): servicio con prefijo `janitor-`, interruptor en Ajustes, y que la reinstalación de D3 no deje dos servicios. Hoy la vía por etapas de la app **no** lo activa: hay que activarlo a propósito | `scripts/install.sh`, `scripts/install.ps1` (tras F10-30 y F10-31), `apps/desktop-janitor/brand/first-run.mjs` | F10-30, F10-31 | en un HOME aislado: tras instalar existe el servicio `janitor-…`; apagarlo desde Ajustes lo quita; ninguna unidad `hermes-…` | M |
| F10-46 | **Parcial (2026-12-15); commits `ad0ffe90c8`, `5f18a42c5b`.** Compilan el directorio, el AppImage x64 (137 MB) y el paquete de Arch; typecheck con parches en 0 errores; 511/511 parches. **Falta abrir la app**: no se abre mientras el gateway real del dueño esté vivo (al arrancar consulta systemd). Cierre de la etapa: parches al 100 %, AppImage compilado, instalación desde ese AppImage y un chat que responde | — | F10-40 a F10-45, F10-32 | `build.mjs --check` → 0 `FAIL`; título «Janitor», `lang=es`, sin «Hermes» en la pantalla inicial; del clic en instalar a una respuesta del agente, con tiempos | M |

### Etapa 4 — Integración, aceptación y entrega

| ID | Tarea | Depende | Verificación | Tam. |
|---|---|---|---|---|
| F10-50 | Verificación completa y suite de upstream sobre la rama, lanzada a mano | F10-20, F10-33, F10-34, F10-46 | `scripts/janitor-sync-verify.sh`; jobs `upstream-sync-verify` y `e2e`; cada fallo clasificado (del fork → se arregla; también en upstream puro → se deja visible) | M |
| F10-51 | **Hecho (2026-12-15), sin auditar; commits `3059c4dc99`, `1e3048c165`, `d9741485c0`.** Directivas completas en `docs/janitor/directivas.md`; resumen normativo en `AGENTS.md`; touchpoint `agents-md-fork-block`. Documentación: directivas #8, #10, #13 y #14 y el contrato de instalación en `AGENTS.md`; portar a mano los cambios del `AGENTS.md` de upstream (es `merge: ours`); `MERGE_GUIDE.md`, `CHANGELOG.md`, `docs/janitor/upstream-candidates.md` | F10-50 | un revisor comprueba cada ruta y símbolo citado | M |
| F10-52 | **Hecho a nivel de código y pruebas (2026-12-17) por tres revisores Opus independientes, con varias pasadas cada uno; pendiente la revisión de Codex y todo lo que exige ejecutar (app, Windows, macOS, instalación real).** Auditoría por revisor distinto de cada tarea, y revisión de Codex de la actualización y los instaladores | F10-50 | niveles «código» y «pruebas» en el tablero | G |
| F10-53 | Aceptación en real con el dueño: instalar, elegir proveedor, chatear, TUI, Telegram, un proyecto adoptado, un aplicativo opcional | F10-52 | nivel «aceptación»; lo no probado queda escrito | M |
| F10-54 | PR a `main`. Fusiona el dueño | F10-53 | CI del PR en verde | P |
| F10-55 | Si upstream publicó otra `1.0.x`, sync pequeño hasta ella. Cambia la base: se recalcula la versión y se repite la aceptación | F10-54 | como F10-50 y F10-53 | M |
| F10-57 | **Hecho (2026-12-15), sin auditar y SIN EJECUTAR en Actions; commits `7421a9af20`, `db4c0cf3d6`, `d9741485c0`.** Workflow de release sobre el empaquetado nuevo (D4): Linux, Windows x64 (NSIS) y macOS arm64 obligatorios; se retira el build de macOS x64 y su archivo del manifiesto firmado | F10-40, F10-47 | corrida de prueba del workflow sin etiqueta, con los tres sistemas en verde | M |
| F10-58 | Retirar la etiqueta antigua `v1.0.0` del fork (D9). **La borra el dueño o la ordena expresamente**; ningún agente la toca por su cuenta | F10-54 | la etiqueta no existe en `origin`; el workflow de release no se disparó | P |
| F10-56 | Etiqueta `v<upstream>-janitor.1`. **Solo la ordena el dueño** (directiva #13) | F10-55, F10-57, F10-35 | workflow de release en verde; `stable` movida | P |

### Dueño de cada entrada de `janitor/overlay.yaml`

| Touchpoint | Tarea |
|---|---|
| `version`, `packaging` | F10-11 |
| `banner`, `update-channel` (archivo de upstream), `runtime-copy`, `backend-user-copy`, `mcp-dashboard-endpoints` | F10-14 |
| `update-single-flight` | F10-13 |
| `tui-branding-hook`, `tui-test-timeout`, `web-typecheck` | F10-18 |
| `install-sh` | F10-30 |
| `install-ps1` | F10-31 |
| `desktop-update-posix`, `desktop-update-windows`, `desktop-update-ui` | F10-42 |
| `fork-docs` | F10-51 |
| `fork-ci`, `fork-github-meta` | F10-02 (merge) y F10-03 |

## 6. Orden y paralelismo

```
Etapa 0 ──► F10-10 ──┬─► F10-11 ─► F10-30 ─► F10-31
                     ├─► F10-12 ─► F10-13 ─► F10-42
                     │        └──► F10-17, F10-41
                     ├─► F10-14
                     ├─► F10-15 ─► F10-45
                     ├─► F10-16, F10-18, F10-19
                     └─► F10-40, F10-43, F10-44        (escritorio: no espera al motor)
todo ──► F10-20 / F10-46 ──► F10-32 ─► F10-33 ──► Etapa 4
```

F10-35 (versión de corte para los clientes actuales) no vive en la rama del salto: va en
`main` y se publica antes, así que puede empezar en cuanto el dueño decida D3. F10-34 y
F10-57 entran antes de la etapa 4.

Las tareas del escritorio que solo re-anclan parches (F10-40, F10-43, F10-44) pueden
empezar en cuanto exista la rama. Las más largas y con más riesgo son F10-13
(actualización), F10-30 (instalador) y F10-41/F10-42 (arranque y actualización de la app):
conviene empezarlas pronto.

## 7. Riesgos

| Riesgo | Qué lo limita |
|---|---|
| El salto tarda y upstream sigue publicando | Objetivo congelado (regla 4) y sync corto al final (F10-55) |
| `main` sigue moviéndose y la rama se desincroniza | Regla 5: solo arreglos en `main` mientras dure |
| El flujo de actualización de Janitor deja de ser sostenible sobre `pm` | F10-13 se diseña primero en papel y lo revisa Codex antes de escribir código. Si no cabe, se vuelve al dueño con la alternativa (delegar en el actualizador de upstream) |
| El gateway único arranca sin el lanzador y pierde comportamiento de Janitor | F10-17, con una prueba que arranca el gateway como lo hace upstream |
| Honcho del catálogo no instala (pasó en `v0.22.5`) | F10-19 lo comprueba pronto. Honcho es opcional: no bloquea el salto, se publica como «no disponible» |
| Los usuarios actuales no pueden cruzar | D3 y F10-33; son 10 personas como máximo y el dueño las avisa |
| Un cliente viejo se actualiza solo al moverse `stable` y se queda a medias | F10-35, que se publica **antes** que la versión nueva; F10-56 depende de ella |
| La app repara un checkout existente siguiendo la rama y no el commit firmado | F10-30 fija repositorio, guion y motor al mismo commit; se prueba con `stable` moviéndose |
| El gateway arranca sobre el home de Hermes porque la app eligió mal el perfil | F10-41, con un Hermes instalado al lado |
| Windows queda sin instalador viable y bloquea la versión entera (D4: las tres plataformas a la vez) | F10-47 lo comprueba al principio; si NSIS no sirve, se vuelve al dueño antes de invertir en el resto |
| El arranque al iniciar sesión deja un servicio vivo que el usuario no pidió, o duplicado tras reinstalar | F10-49, con interruptor visible y prueba de reinstalación |
| La Webapp abre un puerto en el equipo de un agente que ejecuta órdenes | D6c: apagada por defecto y sin URL pública; F10-48 lo prueba |
| Upstream instala algo por red sin preguntar en un home nuevo | F10-16 y F10-32 lo miran en una instalación real, no en el código |
| Se da por hecho algo que solo pasó en pruebas | Niveles de auditoría del tablero general; F10-32, F10-33 y F10-53 son recorridos reales |

## 8. Después del salto: no volver a quedarse atrás

No forman parte del salto. Se aprueban aparte.

| ID | Propuesta | Efecto |
|---|---|---|
| F10-60 | El bot apunta a la **siguiente** release estable, no a la más nueva, avanza de una en una con un solo PR abierto, y al fusionarse uno arranca el siguiente sin esperar al lunes (upstream publica más de una por semana). Reactiva el cron que pausa F10-01 | Cada PR de sync es pequeño; un atraso no se convierte en un salto |
| F10-61 | El bot resuelve solo los touchpoints `merge: ours` leyendo `janitor/overlay.yaml`, como ya hace con `.github/` | Hoy `README.md`, `README.es.md` y `.gitignore` bastan para detenerlo |
| F10-62 | Aviso temprano: un job semanal que no fusiona nada y corre el ensayo de merge y `build.mjs --check` contra `upstream/main`, y actualiza un único issue con las anclas que se movieron | Se ve qué se va a romper antes de la release |
| F10-63 | Ante un conflicto o una verificación en rojo, el bot sube la rama como PR en borrador y arranca un agente que re-aplica los touchpoints `reapply` según su `why` y re-ancla parches. El agente repara sin credenciales de escritura; publicar la rama sigue en el job separado que ya existe. Una persona revisa y fusiona | Es lo más cerca de «automático» que admite un fork con parches |
| F10-64 | Reducir la superficie: mover texto de marca al paquete de idioma que ahora admite upstream; ocultar menús con `SIDEBAR_NAV_PREFS_AREA` en lugar de parches; proponer a upstream los touchpoints marcados `upstream_candidate`. Antes de mover texto al paquete de idioma, comprobar el primer arranque, cuando aún no hay backend que lo sirva | Menos anclas que se rompen en cada release |

Límite que no cambia: mientras Janitor edite archivos de upstream y parchee el escritorio
al compilar, una release que reescriba esos puntos necesita a alguien que decida. Lo que
sí se puede automatizar es todo lo demás.

## 9. Bitácora

| Fecha | Quién | Qué |
|---|---|---|
| 2026-12-11 | Claude (orquestador), a petición del dueño; dos subagentes Opus de solo lectura | Plan escrito. Evidencia reunida sin tocar el árbol: recuento de commits y releases; ensayo de merge con `git merge-tree` (53 conflictos, 22 fuera de `.github/`); `build.mjs --check` contra el escritorio de `v1.0.2` en una copia temporal (173/286); comprobación de 314 imports de la capa Janitor (5 módulos y 12 nombres desaparecidos); estado de cada touchpoint; lectura de las notas de release `v0.22.0`, `v0.23.0` y `v1.0.0`. Las afirmaciones de los subagentes usadas en la sección 2 se volvieron a comprobar con `git grep` sobre el tag, salvo las de 2.7. Nada ejecutado sobre un Janitor real. Efecto lateral corregido: un `git fetch --tags` dejó 293 etiquetas de upstream en el espacio local de tags; se borraron (siguen en `refs/upstream-tags/`) |
| 2026-12-12 | Claude (orquestador), por orden del dueño («Sí, pásalo a Codex») | Segunda opinión de Codex (modelo solicitado `gpt-6.2-astra`, solo lectura, una consulta; registro en `.bridge/runs/codex-0vy8327c/`). Nueve hallazgos; los que cambian el plan se comprobaron con `git show` sobre el tag y sobre `origin/main` antes de incorporarlos (sección 10). Corregido el recuento de 2.3: 24 conflictos fuera de `.github/` y 29 dentro, no 22 y 31. Tareas nuevas: F10-34, F10-35 y F10-57. Sin comprobar por nadie: lo de la sección 2.7 |
| 2026-12-12 | Dueño del proyecto, respondiendo una por una a 16 preguntas con opciones | **Plan aprobado y decisiones tomadas** (sección 3.1). Distintas de lo recomendado: las tres plataformas a la vez en lugar de Linux primero; arranque al iniciar sesión encendido por defecto; Webapp visible (apagada, sin URL pública). Además: la `0.21.5-janitor.6` es la base y después se pausan las publicaciones salvo una `.7` de corte. Tareas nuevas: F10-47, F10-48, F10-49, F10-58. Orden de trabajo: registrar y esperar a que confirme la `.6` publicada; nada remoto ni ramas hasta entonces |
| 2026-12-14 | Claude (orquestador), tras confirmar el dueño «ya está la .6 publicada» | **Arranca la etapa 0.** Comprobado: release `v0.21.5-janitor.6` publicado (no borrador, 9 archivos); la etiqueta y `origin/stable` apuntan a `0d2a6a80b7`; `origin/main` es `2e846a53fd` (la etiqueta más el PR #132, solo documentación). F10-01: `upstream-sync.yml` queda solo con `workflow_dispatch`; issues #115, #124 y #133 cerrados (el #133, de `v1.0.3`, lo abrió la corrida de ese mismo lunes). **Novedad:** upstream publicó `v1.0.3` (2026-12-12) y `v1.0.4` (2026-12-14), a 1.687 y 2.168 commits de `v1.0.2`. El objetivo del plan sigue siendo `v1.0.2` hasta que el dueño decida si se cambia antes de crear la rama del salto |
| 2026-12-14 | Dueño del proyecto | **Objetivo del salto: `v1.0.4`** («v1.0.4 (Recomendada)»). Evidencia previa: `git merge-tree` de `origin/main` contra `refs/upstream-tags/v1.0.4` → 53 conflictos, 24 fuera de `.github/`, la misma lista que con `v1.0.2`; `git diff --shortstat v1.0.2..v1.0.4`: `scripts/install.sh`, `install.ps1` y `hermes_cli/update_channel.py` sin cambios, `scripts/desktop-update/` 2 archivos, `pm/` 8, `apps/desktop/` 1.153 |
| 2026-12-14 | Claude (orquestador) | **F10-02: merge mecánico de `v1.0.4`.** Rama `upstream-sync-v1.0.4` desde `origin/main` (`2e846a53fd`); commit de merge `6099917925` (padres `2e846a53fd` y `3158e0779a`), **solo en local**. Resolución, guiada por `janitor/overlay.yaml`: 27 archivos de touchpoints `reapply` tomados de upstream (también los que git había fusionado solo), 16 de touchpoints `ours` con la versión del fork, 57 archivos de `.github/` que el fork no conserva borrados en el mismo commit (workflows podados y plantillas), y `ui-tui/src/__tests__/brandingSkinTagline.test.ts` conservado (upstream ya no lo tiene; lo decide F10-18). `upstream.base` → `3158e0779a`. Evidencia: 0 archivos sin resolver; ningún marcador de conflicto en lo que difiere del tag; `git diff --cached --name-status v1.0.4` clasificado contra el inventario → 360 rutas en `fork_paths`, 70 en touchpoints `ours`, 1 en `reapply` (esa prueba), **0 sin declarar**. No se corrió `python -m janitor.overlay check` ni ninguna suite: la rama no puede importarse todavía. **Medidas repetidas contra `v1.0.4`:** `build.mjs --check` → 171/286 parches resuelven, **115 fallan** (eran 113 contra `v1.0.2`); imports: los mismos 5 módulos y 12 nombres desaparecidos. **Hook:** con el merge llegó `lefthook.yml` de upstream; sus hooks de pre-commit exigen el entorno de desarrollo de Hermes y rechazaron el commit. Por decisión del dueño, este commit se confirmó con `LEFTHOOK=0`; preparar ese entorno queda dentro de F10-03 y los commits siguientes pasan por el hook |
| 2026-12-14 | Claude (orquestador), tras «sí, sube y sigue» del dueño | **Entorno de pruebas local (F10-03) y F10-10.** El entorno de desarrollo de upstream (`setup-hermes.sh --runtime-only`: uv 0.13.5, Python 3.14.9, just, node, pnpm, ripgrep, ffmpeg, Chromium y `cua-driver` del conjunto de pruebas) se instaló con `HOME=/var/tmp/janitor-e2e/fase10-dev` (3,8 GB, 1 min 17 s); el `~/.hermes` real del equipo no cambió (comprobado listándolo antes y después). `scripts/run_tests.sh tests/janitor/` con ese HOME: primera corrida, 42 de 73 archivos sin ejecutar por el marcador `linux_only`, que upstream ya no declara; tras pasar los marcadores a `platforms("…")` → **73 archivos, 1.615 pruebas pasan, 264 fallan, 29 omitidas; 36 archivos con fallos; 208 s**. Es la línea base de la etapa 1. F10-10: 50 archivos de `janitor/` y `tests/janitor/` importan `hermes_yaml as yaml` (los argumentos de `safe_dump` que usa el fork existen todos en `hermes_yaml`); pendiente menor: los guiones `firecrawl_setup.py` y `honcho_setup.py` leen la configuración antes de añadir la raíz del repo a `sys.path`, así que fuera del entorno responden «pyyaml_unavailable» (lo recoge F10-19 para Honcho; Firecrawl queda sin dueño hasta F10-20). `janitor-sync-verify.sh` lee `overlay.yaml` con `hermes_yaml`. Commit `51d58b207b`; rama subida a `origin`. **Hooks:** ese commit salió sin hooks sin querer (con el HOME aislado, `scripts/run-lefthook` no encuentra lefthook y los omite); comprobado a mano después: `just ruff` sobre sus archivos → 167 avisos, todos en código previo del fork; `just check --only shims` → 5 imports viejos en `janitor/proyectos/` (F10-15). El dueño decidió: sin hooks hasta limpiar (tarea nueva F10-21). **Reparto:** cinco subagentes Opus en paralelo, con alcances de archivos disjuntos y sin permiso para hacer commits: F10-03 (CI), F10-11, F10-12, F10-14, F10-15 |
| 2026-12-14 | Claude (orquestador) con cinco subagentes Opus; cada entrega revisada por diff antes de su commit | **Primera tanda de la etapa 1.** `scripts/run_tests.sh tests/janitor/` → **71 archivos, 1.786 pasan, 81 fallan, 29 omitidas; 18 archivos con fallos** (línea base: 264 fallos en 36 archivos). `python -m janitor.overlay check` → «444 changed paths, every divergence is fork-owned or a declared touchpoint». Rama subida hasta `aa64bbaac1`. **F10-03 (CI):** `tests.yml` y `janitor-ci.yml` instalan con `.github/actions/setup-pm` y pnpm; `e2e` pasa a 5 trozos de 45 min; `installer-e2e` e `install-e2e` quedan sin tocar y fallarán hasta F10-30 a F10-32. Nada ejecutado en Actions. Pendiente fuera de alcance: `janitor-desktop-release.yml` sigue con `npm ci` sin `package-lock.json` (→ F10-57), `upstream-sync.yml` (→ F10-60), directivas 7 y 11 y `MERGE_GUIDE.md` nombran npm y `.venv` (→ F10-51), `platforms.test.mjs` no resuelve `builder-util` con pnpm (→ etapa 3). **F10-11:** `pyproject` declara `1.0.4+janitor.1`; el touchpoint `version` pasa de `hermes_cli/__init__.py` a `hermes_cli/version_info.py` (`_declared_fork_version`); entry points y datos del paquete `janitor`. Hay un `hermes_agent.egg-info` viejo e ignorado en la raíz del checkout del dueño que hace pasar en local pruebas que fallarían en CI. **F10-12:** el lanzador importa `hermes_bootstrap`, lee `honcho.json` sin el plugin y solo parchea `get_random_tip`; el canal `stable` no toca el motor porque la sonda (`source_check`) sigue la rama sacada: **el instalador y el actualizador deben dejar el checkout en la rama `stable`, nunca desacoplado** (condición nueva para F10-13 y F10-30). `gateway ensure --json` real **no verificado**: en el equipo hay un gateway del dueño vivo y `ensure` consulta el bus de systemd del usuario. Pregunta abierta para F10-41: ¿el bloqueo de Honcho sin credencial exime a `gateway ensure`? **F10-14:** `banner` (más 5 pruebas de upstream), `runtime-copy` (de 7 archivos a 3) y `backend-user-copy` re-aplicados; `update-channel` y `mcp-dashboard-endpoints` retirados del inventario. Sin cubrir: `es.tui.yaml`, `es.desktop.yaml` y varios textos en inglés de `tui_gateway/user_messages.py` que el fork tampoco cubría. **F10-15:** sesiones con `open_persistence_reader`; `approval.gate`/`approval.context` y `terminal_backends.local`; hallazgo: `hermes_yaml.safe_dump` con ancho 80 parte claves largas con espacios y el archivo no se relee (esquivado en `estado.py`; revisar los demás escritores en F10-16). Quedan de la etapa: F10-13, F10-16 a F10-19, y dos arreglos de obreros (resolución de enlaces en bucle en Python 3.14; import de `model_tools`) asignados con F10-17 |
| 2026-12-14 | Claude (orquestador) con subagentes Opus; Codex (`gpt-6.2-astra`, solo lectura) sobre el diseño de F10-13; dueño en cuatro decisiones | **Segunda tanda de la etapa 1.** Entregadas y revisadas por diff F10-16, F10-17, F10-18 y F10-19. `scripts/run_tests.sh tests/janitor/` → **71 archivos, 1.813 pasan, 63 fallan, 29 omitidas; 8 archivos con fallos**, todos de tareas abiertas: `update_core` 16, `update_outcomes` 2, `update_bootstrap` 1 (F10-13); `install_sh` 16, `install_ps1` 2 (F10-30/31); `desktop_update_app` 14, `desktop_update` 7 (F10-42); `overlay_contract` 5 (`desktop-update-posix`, `desktop-update-ui`, `install-sh`, `update-single-flight`, `version`). `python -m janitor.overlay check` → 446 rutas, sin diferencias sin declarar. **Corrección del merge:** `.gitignore` y `AGENTS.md` se habían resuelto con la versión entera del fork y perdían cambios de upstream (`install-stamp.json`, bloqueos de actualización, lockfiles de npm; guía de upstream); rehechos a tres bandas en `f9f06b9b31`. Los README y plantillas de GitHub siguen con la versión del fork (F10-51). **Hallazgos para otras tareas:** el botón de actualizar del panel web llama al actualizador de upstream (`hermes_cli/web_routers/actions.py`) → F10-42; el reinicio de flota de upstream no reconoce una unidad `janitor-…` → F10-49; en Windows `hermes.exe` se publica sin mirar `cli.expose_on_path` → F10-31; instalador y actualizador deben dejar el checkout en la rama `stable` → F10-30; las pruebas de descubrimiento del plugin dependían de un `egg-info` local y quedan otras por arreglar → F10-20; etiquetas de la pantalla Skills (`microsoft-office`, sin Notion) → F10-45. Sin verificar: CI en GitHub Actions, ningún gateway real, nada de Windows ni macOS. |
| 2026-12-14 | Claude (orquestador) con dos subagentes Opus | **F10-13 y F10-22 entregadas y revisadas por diff.** `janitor update` reescrito sobre `pm` (`janitor/update_core.py` + nuevo `janitor/update_child.py`): transacción persistente, vuelta atrás verificada, pausa del gateway, sin mantenimiento de upstream; se retira el touchpoint `update-single-flight`. Pruebas del flujo y vecinas: 13 archivos, 225 pasan, 12 fallan (7 de `scripts/desktop-update` → F10-42; 4 de `overlay_contract` → `version`, `install-sh`, `desktop-update-*`; 1 de empaquetado de `update_bootstrap` → F10-20). Suite completa antes de portar tres pruebas: 73 archivos, 1.816 pasan, 58 fallan; no se repitió entera después. Casos retirados porque el comportamiento ya no existe: elección de venv para uv (4) y envoltorio `_ensure_loaded` (2). **Asumido por el orquestador, sin pregunta al dueño:** se acepta que `build_update_products` de upstream prepare las dependencias de las funciones que el usuario ya configuró; la normalización de CRLF en Windows queda para F10-31; `holographic` aparece bajo «Aplicativos opcionales». **Pendiente para otras tareas:** `janitor/cli.py` debería avisar de una transacción de actualización pendiente antes de arrancar el motor; contrato de resultado para la app (`.update_engine_committed` frente a `.update_exit_code`) → F10-42; unidad `janitor-…` invisible para la pausa y el reinicio de upstream → F10-49; E2E real del flujo → F10-32. |
| 2026-12-14 | Claude (orquestador) con dos subagentes Opus | **F10-30 entregada y F10-21 parcial.** `scripts/run_tests.sh tests/janitor/` → **73 archivos, 1.858 pasan, 27 fallan, 29 omitidas**: `desktop_update_app` 14 y `desktop_update` 7 (F10-42), `overlay_contract` 2 tras rehacer `version` (`desktop-update-posix`, `desktop-update-ui`), `install_ps1` 2 (F10-31). `janitor.overlay check` → 452 rutas, sin diferencias sin declarar. Instalación real de F10-30 en `/var/tmp/janitor-e2e/f10-30/real` (3,7 GB): HEAD en el commit pedido sobre `stable` con `origin/stable` ya avanzado; solo `janitor` en `~/.local/bin`; sin `~/.hermes`; sin Chromium ni `cua-driver`; `install-stamp.json` con `updateMechanism: self`. El comando `janitor` pasa a ser un lanzador propio sobre el Python de `pm`; `janitor update` lo vuelve a publicar. Retirada la prueba de «paquete instalado» (con `pm` no hay distribución instalada). **Para F10-42:** `janitor-app.sh` busca `venv/bin/janitor`, que ya no existe; la app solo pasa `--commit` en instalaciones nuevas; falta etiqueta de la etapa `products`. **Para F10-31:** publicar `janitor` en Windows y retirar los `hermes*.exe`. **Para F10-49:** `stage_gateway` es el enganche, apagado. |
| 2026-12-14 | Claude (orquestador) con subagentes Opus | **Etapas 2 y 3, primera pasada.** Entregadas y revisadas por diff F10-31, F10-40, F10-41, F10-42, F10-43 y F10-44. `scripts/run_tests.sh tests/janitor/` → **73 archivos, 1.900 pasan, 0 fallan, 40 omitidas** (las omitidas incluyen 27 solo de Windows). `build.mjs --check` → 374/374 parches resuelven. `janitor.overlay check` → 458 rutas, sin diferencias sin declarar. `just ruff janitor tests/janitor` limpio. **Incidente (error del orquestador):** a las 19:27 un subagente ejecutó `scripts/run-in-hermes-env` sin el HOME aislado delante y montó el entorno de upstream en el `~/.hermes` real (`tools/` 1,5 GB, `installs/`, `cache/`, `logs/update_receipts/`); el resto del home y `~/.janitor` no cambiaron. El dueño ordenó borrarlo («Sí, bórralo») y se borraron esas cuatro carpetas, creadas a esa hora. Regla añadida a `briefs/COMUN.md` y a la memoria. **Sin verificar en toda la etapa:** ningún paquete compilado, la app nunca abierta, nada de Windows ni macOS, CI no ejecutado. **Supuesto del orquestador:** el instalador de macOS queda con fondo liso (se quitó el de Nous). |
| 2026-12-15 | Claude (orquestador) con subagentes Opus | **Remates y F10-34, F10-45, F10-49.** `scripts/run_tests.sh tests/janitor/` → **74 archivos, 1.944 pasan, 0 fallan, 46 omitidas** (32 solo de Windows). `node --test apps/desktop-janitor/scripts/*.test.mjs` → 676 pasan, 0 fallan. `build.mjs --check` → 425/425. `janitor.overlay check` → 462 rutas, sin diferencias sin declarar. `just ruff janitor tests/janitor` limpio. Remate de la app (`cf4e46ba88`): Pantalla visible salvo la variante de la nube de Nous, métricas ocultas, `janitor://` (P23), sin selector de canal. Remate del motor (`67ff2a3b17`): reparar no retrocede, resultado de actualización legible en todos los modos, aviso al arrancar de una actualización a medias, lector de `.env` del motor. **Supuestos del orquestador:** una reparación sobre un motor que va por delante no aparta cambios locales; los agentes se siguen creando con `create_profile` (la entrada nueva de upstream copiaría credenciales e instalaría plugins por defecto); un plugin por defecto ya activado en un home existente se respeta; un `config.yaml` que no se puede editar sin reescribir otras líneas recibe solo las secciones que faltan enteras y el home se da por migrado; los enlaces a la guía de instalación apuntan a `main`. **Pendiente de F10-21:** `just pre-push` sigue fallando por el merge de upstream (`ty`, `health`, `blob-size`) y por `agents-md` (AGENTS.md mide 46.900 caracteres frente a un tope de 12.100); falta registrar la línea base de `install-root`. **No lanzado:** la prueba de actualización de punta a punta, porque el flujo consulta el systemd de la sesión del dueño. **Sin verificar:** ningún paquete compilado, la app nunca abierta, nada de Windows ni macOS, CI no ejecutado. |
| 2026-12-15 | Claude (orquestador) con subagentes Opus | **F10-48, F10-51, F10-57 y primera mitad de F10-46.** Primera compilación real de la app en Linux, en un worktree aparte (`/var/tmp/janitor-e2e/f10-46/`, 5,9 GB): hubo que preparar el binario de Electron desde `build.mjs` y pasar la configuración a las claves de electron-builder 27 (`mac.sign`, `win.sign`); con esa versión instalada, las pruebas de la app dan 686/686 sin omitidas. Inspección estática del AppImage: identidad, sello (`1.0.4-janitor.1`) y `janitor://` correctos; encontró texto visible con «Hermes» fuera del catálogo, ya traducido, y se añadieron pruebas que fallan con archivo y línea ante un literal español con «Hermes» en el renderer o un texto mostrado por Electron fuera de una lista de excepciones. En el checkout principal: `node --test apps/desktop-janitor/scripts/*.test.mjs` → 693 pasan, 0 fallan, 4 omitidas (electron-builder antiguo instalado); `build.mjs --check` → 511/511; `scripts/check --only agents-md` pasa. **Supuestos del orquestador:** el campo `author` del paquete sigue siendo «Nous Research» (atribución); `repository` y `homepage` apuntan al fork. **Sin verificar:** la app sin abrir; macOS (cambió la firma sin certificado) y Windows; ningún workflow ejecutado en Actions; riesgo anotado en el paso de pruebas del release (necesita el Python del entorno). **Efecto lateral fuera del aislamiento:** se renovaron enlaces de versión en `~/.local/share/uv/python` y hay ahí un Python 3.14.9 del 2026-12-14 16:09; no es `~/.hermes` ni `~/.janitor`. |
| 2026-12-15 a 2026-12-17 | Claude (orquestador); tres revisores Opus que no escribieron el código; los autores arreglan y el revisor vuelve a comprobar | **F10-52, auditoría independiente.** Estado final comprobado por el orquestador: `scripts/run_tests.sh tests/janitor/` → 75 archivos, **2.025 pasan, 0 fallan, 50 omitidas**; pruebas de la app 713 pasan, 0 fallan; `build.mjs --check` 528/528; `janitor.overlay check` sin diferencias sin declarar ni touchpoints perdidos; `ruff` limpio; `scripts/check --only agents-md` pasa. **Flujo de actualización, instaladores y migración (cinco pasadas):** defectos reales encontrados y arreglados: vuelta atrás que quedaba en bucle; tres caminos que perdían cambios locales del usuario; una regresión introducida por el primer arreglo (un `git clean` que borraba archivos sin guardar); cerrojo de git huérfano; migración sin bloqueo; instalador que heredaba la carpeta del entorno y podía escribir en `~/.hermes`; archivo ignorado pisado por una ruta nueva. Conclusión del revisor en la quinta pasada: nada confirmado de gravedad alta ni media. **Error del merge del orquestador, hallado aquí:** el touchpoint `desktop-update-windows` se perdió (`windows.ps1` idéntico a upstream); reaplicado, y `janitor.overlay check` falla ahora ante un touchpoint declarado que no difiere de upstream. **Skills de proyecto y memoria (dos pasadas):** la guardia se saltaba con el prefijo `plugin:` que acepta v1.0.4, y v1.0.4 anunciaba y cargaba las copias fuera del proyecto (índice del prompt y orden de barra); arreglado; fugas de nombres cerradas; Honcho y holographic comprueban el commit fijado. Nada confirmado alto ni medio. **Overlay de la app (dos pasadas):** Facturación de Nous alcanzable por ⌘K; deep links que instalaban del Skills Hub y del catálogo; `manage_catalog` en el chat; `HERMES_HOME` heredado que llevaba la app a `~/.hermes`; el build podía dejar `apps/desktop` parcheado; arreglado. La segunda pasada del revisor sobre los últimos arreglos (`manage_catalog`, enlace de plugins) no se ha hecho. **Touchpoints nuevos en upstream:** `agents-md-fork-block`, `plugin-skill-offer-gate`, `default-plugins-off`, `dashboard-update-janitor`. **Decisiones del orquestador sin consulta:** cerrar `cronjob` en la guardia (era un límite aceptado); ignorar también el enlace `mcp/install`; si el filtro de nombres falla deja pasar el resultado; el plugin de mensajería que el usuario activa a mano con `install_defaults: false` no se instala y no avisa (límite documentado). **Hallazgos fuera del plan:** en Windows y macOS la app solo actualiza el motor, no la app, y sin manifiesto firmado; el aviso de un archivo apartado no llega a la ventana de la app. **Sin verificar:** nada ejecutado en Windows ni macOS; la app nunca abierta; ninguna instalación ni actualización real de punta a punta; CI no ejecutado. |
| 2026-12-17 | Claude (orquestador); Codex (`gpt-6.2-astra`, solo lectura); dueño en ocho decisiones | **Revisión de Codex y decisiones.** Codex encontró lo que tres revisores no vieron: los instaladores pisaban un archivo ignorado al reparar; `/update` de mensajería podía publicar su rechazo como resultado de otra actualización; Windows no aplicaba «no retroceder» sin `-Commit`; arreglado (`916c5ac55c`). Además: un agente creado por la página «Agentes» de upstream nacía fuera de Janitor y recibía 42 skills y los plugins por defecto de upstream; arreglado con pasada de arranque (`a136a817f2`) y touchpoint `profile-create-hooks` (`670ea01433`). Estado: `tests/janitor/` 78 archivos, **2.054 pasan, 0 fallan**; app 713 pasan; 528/528 parches; inventario limpio. PR en borrador reck74/Janitor-Agent#135 abierto para el CI. **Supuestos del orquestador:** el lanzador espera hasta 120 s a una actualización que está moviendo el checkout (en la app el usuario ve la pantalla de arranque sin explicación); `janitor profile create` en terminal registra el mismo gancho desde el lanzador. **Sin verificar:** Windows y macOS hasta que termine el CI; app y actualización reales, en curso. |
| 2026-12-18 | Claude (orquestador); subagente del CI; revisor Opus independiente; dueño en seis decisiones | **CI en verde en los tres sistemas y pasada final de revisión.** PR en borrador reck74/Janitor-Agent#135. Windows: el instalador NSIS se construye (`toolsets.nsis: "0.0.0"`; `win-exe-company.mjs` pone «Janitor Agent» en el exe) y **la app abre** (corrida `50365399113`, commit `99d14d26e4`: título «Janitor», `lang=es`, pantalla «Configurar Janitor»); el fallo previo («Failed to get 'userData' path») era del arnés: el perfil desechable no creaba `AppData`. macOS arm64: build y humo pasaron una vez (6 min); en PR solo corre si el PR toca lo que le afecta, y a veces GitHub no asigna máquina. Docker (F10-23): los datos del Honcho antiguo sobreviven; `rebuild --confirm <commit>` con `pg_dump` previo. Pasada final sobre `e7d5953d07..99d14d26e4`: nada alto; un medio cerrado (`profile_ensure` apagaba plugins que encendió el usuario: ahora solo los de `_default_plugins_installed`) y dos bajos cerrados (`JANITOR_UPDATE_RESULT_FILE` ya no se hereda; `port_free` de Honcho). De ahí salió que `google` es el proveedor Gemini y que la migración left-core de upstream instala plugins por su cuenta: dos decisiones del dueño (3.1). Suite `tests/janitor/`: 2.085 pasan, 0 fallan, 54 omitidas (commit `257c80393b`). **Sin verificar:** el plugin `google` real (sin red; se demostró con un árbol mínimo); la `.ps1` de actualización en Windows; instalar desde cero desde la app; chat con modelo real. **Pendientes bajos anotados:** en Windows `windows.ps1` aún puede heredar la variable del archivo de resultado en el camino de éxito; salida 75 del lanzador tras un doble fallo de la actualización; `recover_previous` de Honcho no restaura el compose; `Resolve-JanitorPhysicalPath` rechaza puntos de reanálisis sin destino legible; el filtro de macOS en PR no incluye `brand/` ni `apps/desktop/electron/`; `profile_ensure` reescribe sin copia en `.backup/`; el selector de proveedores no ofrece Gemini en un home nuevo; avisos de upstream que siguen en inglés (lista en el informe de F10-52); editor «Nous Research» en el instalador de Windows; pantalla Servicios con varios homes. |
| 2026-12-18 | Claude (orquestador); un autor y un revisor Opus distintos, dos pasadas | **F10-35, versión de corte `0.21.5-janitor.7`: hecha y revisada, sin fusionar ni etiquetar** (PR en borrador reck74/Janitor-Agent#136, rama `janitor-app/corte-janitor-7`, commit `843fe39484`, CI en verde en Linux, macOS arm64/x64 y Windows). Marca: «línea de instalación» = el mayor entre `install_line` de `janitor/desktop-compat.json` y 2 si existe `pm/`; la `.7` lleva la línea 1 y la rama del salto declara `install_line: 2` (commit `36d046240f`). `janitor update`, el relevo de la app y `install.sh`/`install.ps1` leen la marca tras el fetch sobre un commit fijo; si es posterior no mueven nada (salida 2; instalador 42) y avisan en español, con texto distinto para app, terminal (`janitor-core`: apartar el home, las sesiones no pasan) y Mac Intel (no hay versión nueva). La app no arranca sola hacia un destino rechazado y en Windows rearranca los gateways tras el rechazo. La revisión cerró: carrera entre comprobación y pull, rama local ausente, aviso falso para terminal, gateways parados en Windows, reparación sin freno, bucle del arranque automático; y el CI cazó un fallo real de `install.ps1` (comparación cultural de U+FEFF). **Clientes `.1`–`.6` que no instalen la `.7`** (deducido del código, no ejecutado): al saltar `stable` su `pull --ff-only` deja el checkout en la v1 sobre el venv viejo, termina con error y sin vuelta atrás; con app `.6` además se instala antes la app nueva, y su «Reintentar» usa el `install.sh` viejo. Recuperación: instalar la app nueva encima (depende de F10-33, sin verificar); instalación por terminal, la guía de desinstalación. **Orden de publicación:** primero la `.7`, avisar y dar tiempo, y solo entonces `v1.0.4-janitor.1`. **Sin verificar:** Electron y Telegram reales; una app x64 bajo Rosetta se trata como Mac Intel; PowerShell no ve un BOM en el archivo de marca (única diferencia con el motor, documentada en la prueba). |

## 10. Segunda opinión de Codex (2026-12-12)

Coincide en: un solo merge a `v1.0.2` con historial común (reconstruir la capa Janitor
sobre un árbol limpio complicaría el siguiente merge); D1(a); D2; D3(b); D4 «Linux
primero»; y conservar `janitor update` propio en lugar de delegar en el actualizador de
upstream, cuyo canal estable exige etiquetas `vX.Y.Z` exactas y trata a un fork sin
configurar como seguidor de `main`.

Lo que añadió, ya incorporado. «Comprobado» quiere decir leído por Claude en el código
después de recibir la opinión:

| Hallazgo de Codex | Comprobado | Dónde quedó |
|---|---|---|
| Ante un checkout existente la app sigue la rama, no el commit empaquetado; la reparación puede instalar otra cosa que la firmada | Sí (`bootstrap-runner.ts:139-145`) | F10-30, D1, riesgos |
| El instalador acepta un checkout existente (cambia `origin`, respalda commits, `reset --hard`); el lector de persistencia nunca migra | Sí (`install.sh:783-933`, `persistence_assembly.py:263`) | 2.5, F10-33 |
| La semilla no toca un `config.yaml` existente: `nous.guest: false` no llega a los homes actuales | Sí (`janitor/seed.py`) | F10-34 |
| El gateway hijo recibe el home que eligió la app; si la app elige mal, el plugin llega tarde | Sí (`gateway_runtime_start.py:163-176`) | F10-12, F10-17, F10-41 |
| El workflow de release exige Windows y macOS arm64; y una rama `stable` compartida expone el motor nuevo a clientes viejos | Sí lo primero (`janitor-desktop-release.yml:466-471`); lo segundo se deduce de la directiva #13 | F10-57, F10-35, D3, D4 |
| Dependencias antes que configuración en el instalador; en Windows el publicador ignora `cli.expose_on_path` | Sí (`_launchers.py:1043-1057`); el orden de etapas viene del informe del subagente | 2.5, F10-30, F10-31 |
| Tareas en paralelo que escribían el mismo archivo; `web-typecheck` sin dueño; F10-20 pedía la suite completa antes de tiempo | Sí, contra este mismo plan | sección 5 y tabla de dueños |
| El recuento de conflictos de 2.3 no cuadraba | Sí (53 = 29 + 24) | 2.3 |
| El bot semanal acumula cola si upstream publica dos releases por semana | Sí en cuanto al ritmo (2.1) | F10-60 |

Diferencia que quedaba para el dueño: Codex aplazaría retirar macOS x64 hasta saber si
alguien lo usa. **Resuelta el 2026-12-12:** el dueño lo retira (D4).

Codex tampoco ejecutó nada: su opinión es lectura de código, igual que el plan.
