# Proyectos: cada carpeta, un proyecto con su entorno (Fase 8)

> **Estado: APROBADA por el dueño el 2026-11-27**, con las catorce decisiones de la sección 7 tal como
> estaban propuestas. Nada de esto está implementado todavía. Plan general:
> [`janitor-desktop-app.md`](janitor-desktop-app.md). Fase relacionada:
> [`obreros-claude-codex.md`](obreros-claude-codex.md) (F7). Las tareas de la sección 6 ya se pueden
> tomar, en su orden: primero F8-00; F8-16 sigue fuera (decisión 6) y F8-18/F8-19 esperan a F7-04/F7-09.

## 0. Palabras que usa este documento

| Palabra | Qué significa aquí |
|---|---|
| Carpeta de proyectos | La carpeta que el usuario elige; cada subcarpeta directa es un proyecto |
| Ficha | Un archivo pequeño dentro del proyecto que lo describe y dice cómo trabajar en él |
| Adoptar | El usuario revisa la ficha de un proyecto y acepta que Janitor la use. Sin adoptar, la ficha no hace nada |
| Equipo | Los agentes ya existentes que el usuario asigna a un proyecto, cada uno con su rol |
| Agente | Un perfil de Hermes (directiva #19): Janitor principal o un especialista |
| Obrero | Claude Code o Codex dirigidos por un agente (fase F7) |
| Sección de prompt | Texto que el plugin de Janitor añade a las instrucciones del agente al empezar una sesión |
| Copia de trabajo (worktree) | Una copia aparte del repo, con rama propia, donde se trabaja sin tocar la carpeta del usuario |
| Almacén de upstream | `projects.db`, la lista de «Projects» que trae Hermes, una por agente |

## 1. Objetivo

Hoy la app tiene «Sesiones» y «Bots». Las sesiones no tienen orden: todas caen en una lista. El dueño
quiere una tercera pestaña, **Proyectos**:

- Se elige **una carpeta de proyectos**. Cada subcarpeta directa es un proyecto. Suelen ser
  repositorios Git, pero no es obligatorio.
- La pestaña muestra todos los proyectos de esa carpeta de forma fácil de leer.
- Cada proyecto se abre y despliega sus aspectos: resumen, sus sesiones, sus tareas, sus archivos y
  su entorno.
- «Sesiones» sigue mostrando todo: las sesiones de los proyectos y las sueltas.
- **Cada proyecto tiene su entorno**: sus agentes especializados, sus skills activas y obreros
  pensados para él, de modo que Janitor dentro de un proyecto sea un especialista de ese proyecto.

## 2. Hechos verificados

Investigación de solo lectura del 2026-11-27: tres subagentes Opus investigaron y un cuarto volvió a
abrir cada cita de esta sección contra el código (resultado en la sección 8). Nada se ejecutó: lo que
solo se confirma con la app abierta está en 2.7.

### 2.1 Qué son hoy los «proyectos»

- **Upstream ya trae «Projects».** Un almacén por agente, `$HERMES_HOME/projects.db`
  (`hermes_cli/projects_db.py:23-66`): proyectos con nombre, varias carpetas, carpeta principal,
  tablero (`board_slug`) y repos detectados. Lo sirven los métodos `projects.*`
  (`tui_gateway/methods_projects.py`, `tui_gateway/methods_config.py:32-110`), el comando
  `hermes_cli/projects_cmd.py` y la herramienta `desktop_project` (`tools/project_tools.py:165`).
  Cada almacén genera su propio identificador y rechaza crear un proyecto cuya carpeta principal ya
  pertenece a otro (`projects_db.py:220-243`).
- **En la app no son una pestaña.** Son un modo de agrupar la barra de Sesiones, apagado por defecto
  (`apps/desktop/src/store/layout.ts:240-259`), que en español ya se llama «Proyectos»
  (`apps/desktop/src/i18n/es.ts:3010`, `3956`). En ese modo la app escanea `$HOME` buscando repos Git
  (`desktop.repo_scan_enabled: True`, `hermes_cli/config_defaults.py:2564-2567`).
- **Toda sesión de la app tiene la herramienta `desktop_project`** (crear, cambiar, listar), diga lo
  que diga la configuración (`tui_gateway/server.py:1841-1857`). `switch` mueve la carpeta de la
  sesión a mitad de la conversación. Janitor no puede apagarla desde la semilla.
- **Janitor tiene otra cosa con el mismo nombre**: la plantilla «Creador de proyectos»
  (`janitor/templates/creador-proyectos/`) y las skills `janitor-project-create` y `janitor-obreros`
  (`janitor/catalog.yaml:142-193`). La skill crea el repo y no lo registra en ningún sitio.

### 2.2 Qué puede hacer el plugin de escritorio de Janitor

- **Una pestaña junto a Sesiones y Bots es posible desde un plugin de disco.** Bots la registra con
  `area: 'panes'` y `dock: {pane: 'sessions', pos: 'center', enforce: true}`
  (`apps/desktop/src/plugins/hermes-bots/plugin.tsx:432-474`). El registro es el mismo para plugins
  empaquetados y de disco (`apps/desktop/src/contrib/plugin.ts:275-298`,
  `contrib/runtime-loader.ts:366-369`) y los panes tardíos se adoptan en vivo
  (`components/pane-shell/tree/store.ts:1346-1474`).
- **Las rutas contribuidas no llevan parámetros** (`apps/desktop/src/app/routes.ts:90-94`). El detalle
  de un proyecto es estado de la página o una pestaña de trabajo (`host.openWorkspace`,
  `sdk/index.ts:1243-1293`).
- **El plugin solo llega a su propio REST**, `/api/plugins/janitor/*` (`contrib/plugin.ts:107-111`), y
  cada llamada va con el agente activo (`apps/desktop/src/api/plugins.ts:66-86`). Dentro del backend,
  `get_hermes_home()` es por tanto el agente activo, no la raíz. Sí puede llamar JSON-RPC del gateway:
  `host.request` y `host.requestProfile` (`sdk/index.ts:1451-1457`, `1560-1568`).
- **El plugin es uno solo para toda la app** y se instala solo en la raíz
  (`apps/desktop/electron/desktop-plugins-root.ts:1-17`, `janitor/seed.py:187-189`). Janitor ya lee
  datos de la raíz desde cualquier agente con `get_default_hermes_root()`
  (`janitor/desktop_plugin/perfiles.py:70-75`, `janitor/catalog.py:535`).
- **No hay API del SDK para «nueva sesión con esta carpeta y este agente».** `host.newChat(profile?)`
  no acepta carpeta (`sdk/index.ts:1310-1340`). El contrato RPC sí: `session.create` acepta `profile` y
  `cwd` (`tui_gateway/contracts/sessions.py:118-133`), y la carpeta solo se guarda si existe
  (`tui_gateway/methods_session.py:364-367`). Bots usa el patrón `session.create` + `session.title` +
  `host.openSession` (`hermes-bots/canonical-chat.ts:405-447`), pero sin `cwd` y con `hidden: true`;
  Proyectos no debe copiar `hidden`, o sus sesiones no saldrían en «Sesiones».
- **El selector de carpetas** es probable: Electron traduce `directories: true` a un selector de
  carpetas (`apps/desktop/electron/select-paths-dialog.ts:8-15`) y el plugin pasa las opciones sin
  filtrar (`contrib/plugin.ts:206-211`), aunque el tipo diga «un archivo». Abre en la máquina de la
  app, no en la del backend.
- **Las pantallas actuales** (Servicios, Skills, Agentes) son un único `plugin.js` sin JSX
  (`janitor/desktop_plugin/assets/desktop-plugins/janitor/plugin.js:1130-1208`) con backend FastAPI en
  `janitor/desktop_plugin/api.py:215-272`. `apps/desktop-janitor/scripts/servicios-plugin.test.mjs:73-110`
  exige hoy exactamente tres navegaciones y tres rutas, e importaciones solo de lo que simula.

### 2.3 Sesiones

- Cada sesión guarda `cwd` y `git_repo_root`. `SessionDB.list_sessions_rich(cwd_prefix=…)` filtra por
  carpeta respetando el límite de carpeta (`hermes_state_sessions.py:54-62`, `1260-1283`); trae 20 por
  defecto y oculta las `hidden`.
- **Las sesiones son por agente**: un `state.db` por agente. Se puede abrir otro en solo lectura con
  la API pública `SessionDB(db_path, read_only=True)` (`hermes_state.py:547`), pero un `state.db` con
  esquema antiguo falla al abrirse así (upstream lo arregla con una función privada,
  `hermes_cli/web_server_sessions.py:111-136`).
- El filtro por carpeta no ve copias de trabajo fuera de la carpeta ni sesiones sin carpeta. Si se
  renombra la carpeta, sus sesiones dejan de asociarse.

### 2.4 Tareas (kanban)

- **Proyecto y tablero ya se relacionan**: el tablero tiene `default_workdir` y `project_id`
  (`hermes_cli/kanban_db.py:546-624`). El kanban es compartido entre agentes (`kanban_db.py:399-407`);
  el almacén de upstream es por agente.
- **El tablero de la app no se puede reutilizar desde otro plugin**: es un plugin empaquetado, apagado
  por defecto (`apps/desktop/src/plugins/kanban/plugin.tsx:85`), con una sola ruta `/kanban` y el
  tablero elegido en un dato interno (`plugins/kanban/api.ts:54`).
- **Dónde trabaja una tarjeta** depende de su tipo, no solo del tablero. Por defecto es una carpeta
  temporal (`scratch`, `kanban_db.py:1298-1299`). Solo los tipos `dir` y `worktree` usan la carpeta del
  tablero (`kanban_db.py:1330-1335`). Con `project_id`, la tarjeta se convierte en una copia de trabajo
  con rama propia dentro del repo (`kanban_db.py:1159-1167`).
- **Asignar es ejecutar.** Una tarjeta asignada y lista se lanza sola en segundo plano
  (`kanban.dispatch_in_gateway: True`, `config_defaults.py:1864`; `kanban_db_dispatch.py:2352-2368`),
  con el gasto del proveedor que eso supone. Una tarjeta sin asignar se queda parada **solo mientras
  `kanban.default_assignee` esté vacío** (su valor de fábrica, `config_defaults.py:1882`): si el
  usuario lo configura, el dispatcher le pone ese agente y la lanza en el mismo ciclo
  (`kanban_db_dispatch.py:2351-2368`). Además el dispatcher pasa solo las tarjetas de «por hacer» a
  «listas» (`kanban_db_dispatch.py:2158`).
- **Una tarjeta la trabaja un agente**: `-p <asignado> … chat -q "work kanban task <id>"`
  (`kanban_db_dispatch.py:2676-2710`), lanzado con `$HERMES_BIN` o `python -m hermes_cli.main`, no con
  el lanzador `janitor` (`kanban_db_dispatch.py:2509-2540`). Las skills del catálogo son rutas
  absolutas en la configuración (`janitor/home.py:28-33`), así que deberían verse; no está probado.
- **Una tarjeta no puede lanzar un obrero**: lo comprobó el ensayo F7-00
  (`obreros-claude-codex.md`, §6.2). La decisión 7.8 de obreros solo trata el aviso de fin de trabajo.
- El nombre de un tablero admite solo minúsculas, cifras, guiones y guion bajo (`kanban_db.py:372`):
  un proyecto con espacios o acentos necesita un nombre derivado.

### 2.5 Cómo se especializa hoy un agente

- **Contexto de la carpeta.** Al empezar la sesión el motor carga una sola fuente, la primera que
  encuentre: `.hermes.md` (buscando hacia arriba hasta la raíz Git), la cadena de `AGENTS.md` desde la
  raíz Git hasta la carpeta, `CLAUDE.md` o `.cursorrules` (`agent/prompt_builder.py:1733-1760`). Un
  `AGENTS.md` en la carpeta de proyectos, si esta es un repo, entraría en todos sus proyectos.
  **Esto ocurre en cualquier carpeta, adoptada o no**: es comportamiento del motor y Janitor no lo
  controla desde su capa.
  `SOUL.md` sale siempre del agente, nunca de la carpeta (`prompt_builder.py:1529-1572`).
- **Skills locales de proyecto.** Upstream carga `<raíz>/.agents/skills/` y `<raíz>/.hermes/skills/`
  con la prioridad más alta, solo si la raíz está en `skills.trusted_project_dirs` del agente
  (`agent/skill_utils.py:431-520`, `config_defaults.py:1431-1436`). La raíz es el ancestro más cercano
  con `.git`: una carpeta sin Git no tiene skills locales, y si la carpeta de proyectos es un repo, un
  proyecto sin `.git` propio hereda esa raíz. Cada skill pasa por un escáner de seguridad
  (`skill_utils.py:537-583`). **La confianza es por ruta**: el motor no comprueba ninguna huella al
  cargar, así que una sesión nueva vería el contenido cambiado aunque Janitor aún no lo haya
  detectado.
- **Catálogo Janitor.** `janitor.skills` del agente se convierte en `skills.external_dirs`
  (`janitor/catalog.py:407-440`): es por agente, no por carpeta. No hay gancho para variar skills del
  catálogo según la carpeta sin tocar el core.
- **Sección de prompt de un plugin.** Recibe la carpeta y el agente de la sesión
  (`agent/system_prompt.py:86-136`). Tope de 4.000 caracteres por sección y 8.000 entre todas; si no
  cabe, se descarta entera sin aviso (`hermes_cli/plugins_dispatch.py:70-73`, `544-549`). Se guarda con
  la sesión y se recupera al reanudar, pero **se vuelve a generar tras cada compresión del contexto**
  (`system_prompt.py:805-820`). Janitor ya registra una (`janitor/plugin/__init__.py:77`).
- **La carpeta de una sesión puede cambiar** (`session.cwd.set`, `desktop_project switch`) sin que el
  prompt se rehaga (`tui_gateway/session_workdir.py:198-201`).
- **Especialistas.** Un especialista es un agente creado desde plantilla, sin memoria compartida
  (`janitor/profile_templates.py:1-19`, `janitor/desktop_plugin/perfiles.py:294`). Una plantilla nueva
  necesita su entrada en `janitor/catalog.yaml:30-33` y aparece sola en la pantalla Agentes.
- **Memoria.** Solo por agente (`tools/memory_tool.py:38-40`). No hay memoria por carpeta.

### 2.6 Obreros

- Todo es **por agente**: activación, topes, carpetas autorizadas (`janitor/obreros/ajustes.py:24-56`)
  y trabajos (`<home del agente>/obreros/<id>/`, `janitor/obreros/trabajos.py:61`, `139-148`).
- Un trabajo guarda `carpeta` y `origen` (la sesión que lo pidió) (`trabajos.py:520-532`). No guarda a
  qué proyecto pertenece y la lista no filtra (`trabajos.py:182-188`). Los trabajos los crean las
  herramientas del agente (`janitor/plugin/obreros.py:121`, `222`).
- **Autorizar una carpeta autoriza sus subcarpetas** (`trabajos.py:267-270`, `311-313`): autorizar la
  carpeta de proyectos autorizaría todos los proyectos de una vez.
- El gasto no se suma entre agentes (`trabajos.py:195-202`).
- Siguen sin empezar la pantalla de obreros en la app (F7-09) y el modo construcción (F7-04).

### 2.7 Comprobado con la app abierta (F8-00) y lo que sigue sin verificar

Comprobado el 2026-11-27 (evidencia y límites en 6.1, fila F8-00):

1. Un pane de un plugin de disco queda como tercera pestaña junto a Sesiones y Bots, tanto si el
   plugin ya estaba al arrancar como si se añade con la app abierta.
2. El plugin puede pedir un selector de carpetas: la petición llega a Electron como selector de
   carpetas y devuelve la ruta. Falta ver el diálogo real en una pantalla.
3. `session.create {cwd, profile}` + `session.title` + `host.openSession` deja la sesión abierta y
   guardada con su carpeta, en el agente pedido, sin `hidden`. Basta `host.request`; no hizo falta
   `host.requestProfile`. Falta probarlo enviando un mensaje (exige un proveedor).

**Hallazgo que el plan no tenía.** La barra «Sesiones» enseña las sesiones del **agente activo**, no las
de todos: abrir una sesión de otro agente cambia el agente activo y la lista pasa a ser la suya. La app
trae un modo «todos los agentes» (`$showAllProfiles`, `apps/desktop/src/store/profile.ts:927-941`),
apagado por defecto. Consecuencia: con un equipo de varios agentes, «en Sesiones aparecen todas» solo
se cumple con ese modo encendido; la vista del proyecto (F8-02) sí las junta todas. El dueño decidió el 2026-11-27
que Janitor lo encienda por defecto (decisión 15, tarea F8-09).

*Nota del 2026-11-30 (F8-09).* Lo observado en F8-00 no se reproduce en la compilación del 2026-11-30 al abrir desde un plugin
(`host.openSession`): abrir así la sesión de otro agente **no** cambia el agente activo de la app. Que
upstream haya cambiado entre medias es una deducción, no algo comprobado; y la reanudación sí cambia el
agente activo si «Sesiones» sigue en un solo agente (`use-session-actions/index.ts`, ~1185). El plan de apertura de un plugin pasa
«Sesiones» a «todos los agentes» antes de reanudar (`apps/desktop/src/sdk/index.ts`, ~1064) y la
reanudación, con ese modo encendido, conecta con el backend del agente dueño de la sesión sin mover el
activo (`apps/desktop/src/app/session/hooks/use-session-actions/index.ts`, ~1175-1186). Comprobado por
el implementador y por el revisor en la app compilada del 2026-11-30. La decisión 15 se mantiene: sin
nada guardado, «Sesiones» arranca en todos los agentes.

Sin verificar todavía:

4. Que el agente que trabaja una tarjeta vea las skills del catálogo.
5. El tiempo de leer las sesiones de varios agentes con datos reales.

## 3. Opciones

### 3.1 De dónde sale la lista de proyectos

| Opción | A favor | En contra |
|---|---|---|
| A. Solo el disco; Janitor ignora el almacén de upstream | Lo más simple. Vale para carpetas sin Git | El agente sigue pudiendo crear proyectos de upstream con `desktop_project` que la pestaña no mostraría. Se pierden el nombre del proyecto en la barra de estado y el salto rápido |
| B. Registrar todo en el almacén de upstream y usarlo como lista | Reutiliza agrupación, copias de trabajo y barra de estado | El almacén es por agente. Las carpetas sin Git no se detectan solas. La lista dejaría de ser «lo que hay en la carpeta» |
| **C. El disco manda, con reflejo en el almacén** | La lista es siempre la carpeta. Los proyectos adoptados se anotan también en el almacén del agente que abre la sesión, así `desktop_project`, la barra de estado y el salto rápido hablan del mismo proyecto | Más trabajo: el reflejo y una prueba de que nunca borra ni duplica |

### 3.2 Cómo se vuelve Janitor especialista de un proyecto

| Opción | A favor | En contra |
|---|---|---|
| A. Un agente nuevo por cada proyecto | Aislamiento total | Memoria e historial partidos en decenas de islas; clave del proveedor copiada en cada una; no escala |
| B. Solo el Janitor principal con una ficha | Sin agentes nuevos | El proyecto no tiene «sus agentes»: se queda corto frente al objetivo |
| **C. Equipo del proyecto**: agentes que ya existen, asignados al proyecto con un rol; ficha, skills y obreros del proyecto para todos ellos | Da «sus agentes» sin sistema paralelo (directiva #19) y sin una isla por carpeta. Un especialista por oficio (web, infraestructura) sirve a varios proyectos y su memoria tiene sentido | Hay que explicar ficha, adopción y equipo |

## 4. Recomendación

**3.1 → C** y **3.2 → C.**

### 4.1 Modelo

- **Carpeta de proyectos**: una sola para toda la instalación.
- **Proyecto** = subcarpeta directa no oculta. La lista se lee del disco cada vez; no hay copia que
  se desincronice.
- **Ficha**: `<proyecto>/.janitor/proyecto.yaml`. Viaja con el repo. Describe el proyecto, da
  instrucciones técnicas cortas y **sugiere** roles, skills y obrero preferido. Un proyecto sin ficha
  es válido. La ficha nunca decide nada por sí sola: no elige agentes, no autoriza obreros, no sube
  topes.
- **Estado local**: un archivo propio de Janitor en la raíz, `~/.janitor/proyectos.yaml`, leído desde
  cualquier agente con `get_default_hermes_root()`. Guarda la carpeta elegida y, por cada proyecto
  adoptado: ruta, huella del contenido aceptado, equipo, tablero y preferencias de obreros. No va en
  la semilla (valor personal, directiva #8) ni cambia `LAYOUT_VERSION`: es un archivo opcional nuevo,
  no una reestructuración del home.
- **Adoptar**: el usuario ve lo que la ficha declara **y qué archivos de instrucciones del repo
  cargará el motor** al abrir un chat ahí (`AGENTS.md` y similares, incluidos los heredados), y lo
  acepta. Janitor guarda una **huella** de la ficha. Si un `git pull` la cambia, el proyecto queda
  «con cambios por revisar» y la ficha deja de aplicarse hasta que el usuario vuelva a aceptar.
  La huella ignora la diferencia entre finales de línea `\r\n` y `\n` (y solo esa): con Git y
  `autocrlf` en Windows dejaba proyectos «por revisar» sin cambio de contenido.
  **Retirar** un proyecto solo deshace la adopción; nunca borra nada.
- **Lo que la adopción no puede garantizar**: el motor carga el `AGENTS.md` de cualquier carpeta en la
  que se abra un chat, por cualquier vía (también `desktop_project switch`). La pestaña Proyectos no
  abre un chat en un proyecto sin adoptar; cerrar las demás vías exigiría tocar el core. Un proyecto
  sin adoptar se puede explorar (resumen, sesiones, archivos) sin abrir chat.
- El estado local se escribe con bloqueo de archivo: dos ventanas o dos agentes no se pisan.

### 4.2 Lo que ve el usuario

- **Pestaña Proyectos** junto a Sesiones y Bots. Sin carpeta elegida, pide elegirla. Después lista los
  proyectos con nombre, descripción, rama de Git si la hay, última actividad, número de sesiones y si
  está adoptado. Estados previstos: carpeta que ya no existe, sin permisos, vacía, cientos de
  proyectos, panel estrecho.
- **Vista de un proyecto**, con secciones:
  - **Resumen**: descripción, ruta, Git (rama y remoto; cambios sin confirmar más adelante), README.
  - **Sesiones**: las de esa carpeta, de todos los agentes, cada una con su agente. «Nueva sesión con…»
    abre el chat dentro de la carpeta con el agente del equipo que se elija.
  - **Tareas**: la lista de tareas del proyecto.
  - **Entorno**: ficha, equipo, skills activas, obreros.
  - **Archivos**: abrir la carpeta; el árbol de archivos de la app ya sigue la carpeta de la sesión.
- **Sesiones** no cambia: todas las sesiones, de proyectos y sueltas. El modo de agrupar por proyecto
  de upstream se oculta para que solo haya una cosa llamada «Proyectos» (decisión 7.3).
- **Solo con backend local.** Si la app está conectada a un backend en otra máquina, la pestaña lo
  dice y no ofrece el selector de carpetas.

### 4.3 El entorno de un proyecto

1. **Ficha.** En una sesión cuya carpeta cae en un proyecto adoptado, el plugin de Janitor añade una
   sección corta (presupuesto propio de unos 1.500 caracteres, recortada por Janitor para que nunca
   se descarte): nombre, carpeta a la que aplica, descripción, instrucciones y el rol del agente en el
   equipo. Va marcada como datos técnicos del proyecto: no cambia la identidad ni el tono de Janitor
   (directiva #18). Lo largo va en el `AGENTS.md` del proyecto, que el motor ya carga y que Claude
   Code y Codex también leen.
2. **Equipo.** El usuario asigna al proyecto agentes que ya existen, cada uno con un rol (por ejemplo
   principal, investigador, constructor). Por defecto el equipo es el Janitor principal. Los agentes
   del equipo son los que aparecen en «Nueva sesión con…» y los que reciben la ficha con su rol.
3. **Skills del proyecto (aplazado hasta resolver la confianza).** El mecanismo de upstream confía
   por ruta y lee dos carpetas (`.agents/skills/` y `.hermes/skills/`), sin comprobar huella al
   cargar: Janitor no puede retirar la confianza a tiempo cuando el contenido cambia. Antes de
   ofrecerlo hay que demostrar una de dos salidas: validar en el punto de carga (toca el core) o
   cargar una **copia aprobada** guardada fuera del repo, que no cambia hasta que el usuario vuelve a
   aceptar. Es además una excepción a la directiva #19 (decisión 7.6).
4. **Agente a medida (opcional).** «Crear agente para este proyecto» crea un especialista desde una
   plantilla y lo añade al equipo. Es la única forma de tener skills **del catálogo** activas solo en
   ese trabajo. Se recomienda crearlo por oficio (sirve a varios proyectos) y no uno por carpeta.
5. **Obreros.** Ver 4.5.

Límites que se le dicen al usuario: la ficha y las skills se resuelven al empezar la sesión y los
cambios aplican desde la siguiente. Cambiar de proyecto desde la pestaña abre siempre una
conversación nueva. Si el agente mueve la sesión por su cuenta, el texto de la ficha anterior sigue
en el prompt (la sección nombra la carpeta a la que aplica); tras una compresión, la sección se
omite si la carpeta ya no es un proyecto adoptado.

### 4.4 Tareas

- Una lista de tareas por proyecto, creada la primera vez que el usuario abre «Tareas». Es un tablero
  de kanban de upstream con nombre derivado del proyecto; la relación se guarda en el estado local.
- **Entrega 2: solo lista.** Nada se ejecuta solo. No basta con dejar las tarjetas sin asignar (2.4):
  las tarjetas manuales se mantienen en estados que el dispatcher nunca promueve ni consume, y se
  prueba con el dispatcher activo y un agente por defecto configurado. Si ningún estado lo garantiza,
  la lista de la entrega 2 se guarda fuera del kanban. Vista propia y sencilla, servida por el backend
  de Janitor; no depende de activar el plugin de kanban.
- **Asignar tarjetas a un agente del equipo** queda para la entrega 3 y necesita decisión (7.8),
  porque asignar es ejecutar en segundo plano y hay que elegir dónde escribe ese agente: en la carpeta
  del usuario o en una copia de trabajo que el usuario aprueba después. Antes de autorizar, la app
  muestra agente, destino de escritura y que habrá gasto. Un proyecto sin Git no admite copia de
  trabajo.
- No se asignan tarjetas a obreros: el kanban no puede lanzarlos (F7-00).

### 4.5 Obreros por proyecto

- Cada trabajo guarda a qué proyecto pertenece y la lista se puede filtrar por proyecto.
- Preferencias por proyecto en el estado local: obrero preferido, instrucciones que se anteponen al
  encargo y topes **iguales o menores** que los del agente.
- El encargo a un obrero de proyecto lleva alcance comprobable: objetivo, carpeta exacta, revisión de
  referencia, archivos permitidos, entregable y criterio de aceptación. La ficha solo aporta contexto
  técnico; agente, permisos, reanudación, presupuesto y destino del resultado los fija Janitor.
- Autorizar un proyecto para revisión sigue siendo una acción explícita del usuario, por proyecto y
  por agente. La app avisa si se intenta autorizar la carpeta de proyectos entera.
- Se mantienen todas las decisiones aprobadas de obreros: solo consulta y revisión, activación
  explícita, nunca leer credenciales.

### 4.6 Reglas

- Nada se edita en `apps/desktop/` ni en el core. Todo vive en `janitor/`, `tests/janitor/` y, si se
  oculta el modo de upstream, en las reglas de build de `apps/desktop-janitor/brand/`.
- Janitor no escribe dentro de un proyecto sin mostrar antes qué va a crear (directiva #19).
- **Git se lee sin ejecutar nada del repositorio**, también antes de adoptar. En la entrega 1 solo se
  muestra la rama, leyendo `.git/HEAD` y las referencias (con `.git` como archivo en las copias de
  trabajo). «Cambios sin confirmar» exige inspeccionar el árbol y queda para después, con Git
  ejecutado sin monitor de archivos, hooks ni configuración del sistema, y con tiempo límite. La URL
  del remoto se muestra sin usuario ni contraseña. README y ficha se leen con la misma contención de
  rutas que los nombres de proyecto.
- El contenido de un proyecto (ficha, `AGENTS.md`, skills) es texto ajeno hasta que el usuario lo
  adopta, y vuelve a serlo cuando cambia.
- No se crean sistemas de agentes nuevos: el equipo son perfiles.
- Nombres de proyecto validados contra el disco: sin rutas, sin `..`, sin seguir enlaces fuera de la
  carpeta de proyectos.
- Con varios agentes servidos por un mismo proceso, cada lectura fija el agente de la sesión; las
  pruebas alternan dos agentes (A→B→A).

## 5. Riesgos

1. **La pestaña depende de comportamiento no probado** (2.7, puntos 1 a 3). Por eso la primera tarea
   es una prueba corta. Si el acople a la franja falla, el plan B es una entrada en la barra lateral
   como Servicios, Skills y Agentes.
2. **«Nueva sesión en esta carpeta» usa RPC y no una API del SDK.** Si upstream cambia la creación de
   sesiones se rompe sin aviso. Mitigación: una prueba que falle si cambia el contrato.
3. **El agente puede mover la sesión de proyecto** con `desktop_project switch`. La ficha del primero
   sigue en el prompt hasta la siguiente compresión. Mitigación: la sección nombra la carpeta a la que
   aplica.
4. **Un repo adoptado cambia** con cada `git pull`. La huella cubre la ficha; el `AGENTS.md` del repo
   lo carga el motor sin pasar por Janitor (4.1). Es el mismo riesgo que tiene hoy cualquier carpeta.
5. **Leer sesiones de varios agentes**: un `state.db` de esquema antiguo no abre en solo lectura.
   Mitigación: ese agente se muestra como «sin leer» en lugar de romper la vista; prueba de contrato
   con dos homes.
6. **Skills locales** entran con la prioridad más alta y pueden ocultar una del catálogo con el mismo
   nombre. La app lo avisa al adoptar.
7. **Si se llegan a permitir skills locales**, confiar en un proyecto cambia la configuración de cada
   agente del equipo, no de una sesión.
8. **Obreros por agente**: cada agente del equipo tiene su propia activación y su propio gasto, que no
   se suman.
9. **Las tarjetas pueden ejecutarse solas y gastar**, también sin asignar si hay agente por defecto.
   Por eso la entrega 2 no usa estados que el dispatcher toque.
10. **Memoria.** Sin memoria por proyecto, la memoria del Janitor principal acumula datos de muchos
    proyectos (decisión 7.10).
11. **Carpeta de proyectos grande** (cientos de subcarpetas, repos pesados). Mitigación: Git con
    tiempo límite, caché corta, sin recorrer subcarpetas.
12. **Carpeta de proyectos que es ella misma un repo** o un monorepo: las skills locales y el
    `AGENTS.md` se resuelven contra la raíz Git, no contra el proyecto (2.5). La app lo detecta y lo
    avisa.
13. **Homes existentes** siguen escaneando `$HOME` aunque la semilla lo apague: la semilla no toca
    configuración ya escrita. Se acepta (punto cero).
14. **Archivos compartidos con F7.** `plugin.js`, `api.py` y `janitor/obreros/` los tocan tareas de
    las dos fases: van en una sola cola, nunca dos agentes a la vez (directiva #20).
15. **El reflejo en el almacén de upstream** puede chocar con un proyecto que el usuario ya creó a
    mano sobre la misma carpeta, o duplicarse si dos ventanas abren a la vez. Mitigación: guardar el
    identificador de upstream por proyecto y agente, resolver la coincidencia antes de crear, y nunca
    apropiarse de un registro ajeno al retirar o renombrar.
16. **Sesiones de mensajería**: varios agentes pueden compartir un `state.db`; al listar se comprueba
    el agente de cada fila, no solo el archivo leído.
17. **Solo Linux probado.** Rutas con letra de unidad, mayúsculas y enlaces de Windows y macOS quedan
    para las pruebas de compatibilidad; `janitor-project-create` solo existe en Linux.

## 6. Tareas (F8)

Cada tarea toca solo su alcance. Verificación mínima de toda tarea: `scripts/run_tests.sh
tests/janitor/` y `python -m janitor.overlay check`; si toca el plugin de escritorio, además
`node --test apps/desktop-janitor/scripts/*.test.mjs`. Las pruebas que dependen del sistema llevan su
marca (`linux_only`, etc.). Estados y niveles de auditoría: los del plan general (§5).

### Entrega 1 — ver los proyectos, y Janitor con su ficha y su equipo

| Id | Tarea | Alcance | Verificación y aceptación |
|---|---|---|---|
| F8-00 | **Prueba previa** de 2.7 (puntos 1 a 3) con un plugin de prueba en un home temporal, backend local | Ningún archivo del repo; evidencia en 6.1 | La app compilada muestra la tercera pestaña, abre un selector de carpetas y crea una sesión visible en «Sesiones», en una carpeta y un agente dados. Lo que falle cambia el diseño antes de seguir |
| F8-01 | Motor: estado local en la raíz (con bloqueo de archivo), carpeta de proyectos, lista, ficha, rama de Git. **Fija primero los contratos** que usan F8-02 y F8-03 | `janitor/proyectos/` (nuevo: `__init__.py`, `estado.py`, `carpeta.py`, `ficha.py`, `git.py`), `tests/janitor/test_janitor_proyectos.py` | Carpetas con y sin Git, ocultas, enlaces, espacios y acentos, ficha mal formada, carpeta inexistente o sin permisos, carpeta de proyectos que es un repo. **Un `.git/config` hostil no ejecuta nada.** Estado leído igual desde dos agentes |
| F8-02 | Sesiones de un proyecto en todos los agentes | `janitor/proyectos/sesiones.py`, `tests/janitor/test_janitor_proyectos_sesiones.py` | Dos homes (A→B→A). `/p/foo` no atrapa `/p/foobar`. Sesiones ocultas fuera. Un `state.db` que no abre no rompe la lista. Solo API pública de `SessionDB` |
| F8-03 | Adopción con huella: adoptar, detectar cambios, retirar | `janitor/proyectos/adopcion.py`, `tests/janitor/test_janitor_proyectos_adopcion.py` | Cambiar la ficha tras adoptar deja el proyecto «por revisar». Retirar no borra nada del disco |
| F8-04 | Sección de prompt con la ficha | `janitor/proyectos/contexto.py`, `janitor/plugin/__init__.py`, `tests/janitor/test_janitor_proyectos_contexto.py` | Solo en proyectos adoptados y sin cambios pendientes. Cabe junto a la sección de idioma. Una ficha que pide cambiar el tono no lo cambia. Reanudar conserva la sección; A→B→A con dos agentes. Chat real: Janitor conoce el proyecto |
| F8-05 | API del plugin: carpeta, lista, detalle, sesiones, adopción, y escribir la ficha (con vista previa y aviso si cambió mientras se editaba) | `janitor/desktop_plugin/api.py`, `tests/janitor/test_janitor_proyectos_api.py` | `TestClient`; el estado sale de la raíz aunque la petición llegue con otro agente; nombres validados; errores en español |
| F8-06 | App: pestaña, elegir carpeta, lista y sus estados | `janitor/desktop_plugin/assets/desktop-plugins/janitor/plugin.js`, `apps/desktop-janitor/scripts/proyectos-plugin.test.mjs` (nuevo), `apps/desktop-janitor/scripts/servicios-plugin.test.mjs` (simulaciones nuevas) | Tercera pestaña en la app compilada; textos en español y sin «Hermes»; aviso con backend remoto |
| F8-07 | App: vista de proyecto (Resumen, Sesiones, «Nueva sesión con…»), pantalla de adopción, crear y editar la ficha | Los mismos archivos de F8-06 | Adoptar viendo antes lo que declara la ficha y qué archivos de instrucciones cargará el motor; sin adoptar no se ofrece abrir chat; abrir una sesión del proyecto; crear otra y verla en «Sesiones»; cambiar de proyecto abre conversación nueva |
| F8-08 | Equipo del proyecto: asignar agentes con rol; la ficha lleva el rol; «Nueva sesión con…» | `janitor/proyectos/equipo.py`, `janitor/proyectos/contexto.py`, `janitor/desktop_plugin/api.py`, `plugin.js`, `tests/janitor/test_janitor_proyectos_equipo.py` | Dos agentes en un equipo reciben roles distintos; un agente fuera del equipo no recibe la ficha |
| F8-09 | Un solo «Proyectos» en pantalla: semilla con el escaneo apagado y regla de build que oculta el modo de agrupación de upstream. Además (decisión 15): «Sesiones» muestra por defecto las de todos los agentes | `assets/janitor/config.yaml`, `apps/desktop-janitor/brand/hidden-surfaces.mjs`, sus pruebas (`tests/janitor/test_janitor_seed.py`, `apps/desktop-janitor/scripts/`) | Home nuevo sin escaneo; home existente intacto; `build.mjs --check` detecta deriva. Solo con la decisión 7.3. Para la 15: en una instalación nueva «Sesiones» arranca en «todos los agentes», quien ya eligió lo contrario conserva su elección, y el valor por defecto se cambia con una regla de build, sin editar `apps/desktop/` |
| F8-10 | Documentación de la entrega 1 | `AGENTS.md` (directiva #19 y tabla de layout), `janitor/skills/core/janitor-onboarding/SKILL.md` | `python -m janitor.catalog check` |

### Entrega 2 — trabajar en el proyecto

| Id | Tarea | Alcance | Verificación y aceptación |
|---|---|---|---|
| F8-11 | Comando `janitor proyectos` (`carpeta`, `lista`, `ver`, `adoptar`, `retirar`, con `--json`) | `janitor/proyectos/orden.py`, `janitor/plugin/__init__.py`, `tests/janitor/test_janitor_proyectos_orden.py` | Recorrido real en terminal sobre una carpeta de prueba |
| F8-12 | Reflejo en el almacén de upstream al abrir una sesión de un proyecto adoptado, guardando su identificador por proyecto y agente | `janitor/proyectos/reflejo.py`, `plugin.js`, pruebas | Repetir no duplica; dos aperturas a la vez no duplican; un proyecto de upstream ya existente sobre la carpeta se reutiliza, no se pisa; nunca borra; `desktop_project list` nombra el proyecto; A→B→A |
| F8-13 | Tareas: lista por proyecto, sin asignación | `janitor/proyectos/tareas.py`, `janitor/desktop_plugin/api.py`, `plugin.js`, pruebas | Crear y mover tarjetas desde la app; **ninguna se ejecuta con el dispatcher activo y un agente por defecto configurado**; ninguna copia de trabajo ni rama creada; proyecto con acentos tiene su tablero |
| F8-14 | `janitor-project-create` crea dentro de la carpeta de proyectos, con ficha; botón «Nuevo proyecto» | `janitor/skills/projects/janitor-project-create/`, `tests/janitor/test_janitor_project_create.py`, `plugin.js` | El proyecto nuevo aparece en la pestaña. El plan sigue mostrando todo antes de aplicar. El botón entrega el encargo a un chat, como hace Servicios |
| F8-15 | Documentación de la entrega 2 | `janitor/skills/core/janitor-onboarding/SKILL.md`, `janitor/skills/projects/janitor-project-create/SKILL.md` | `python -m janitor.catalog check` |

### Entrega 3 — el entorno propio

| Id | Tarea | Alcance | Verificación y aceptación |
|---|---|---|---|
| F8-16 | Skills del proyecto, por copia aprobada o validación en el punto de carga | `janitor/proyectos/adopcion.py`, `janitor/desktop_plugin/api.py`, `plugin.js`, pruebas | **Fuera de la aprobación inicial**: primero una prueba que demuestre que un cambio tras `git pull` no llega a ninguna sesión sin nueva aceptación, cubriendo las dos carpetas de skills, scripts auxiliares y enlaces. Solo con la decisión 7.6 |
| F8-17 | Plantilla de especialista y «Crear agente para este proyecto» | `janitor/templates/` (plantilla nueva), `janitor/catalog.yaml`, `janitor/profile_templates.py`, `janitor/desktop_plugin/perfiles.py`, `plugin.js`, pruebas | Agente con memoria vacía y su rol; entra en el equipo; sin contaminación entre agentes |
| F8-18 | Obreros por proyecto: campo `proyecto`, filtro, preferencias y topes | `janitor/obreros/trabajos.py`, `orden.py`, `ajustes.py`, `janitor/plugin/obreros.py`, pruebas de obreros | **Después de F7-04.** Trabajos antiguos siguen leyéndose; los topes de proyecto nunca superan los del agente; aviso al autorizar la carpeta raíz; el encargo lleva el alcance de 4.5 |
| F8-19 | App: obreros en la vista del proyecto | `plugin.js`, `janitor/desktop_plugin/api.py` | **Después de F7-09** |
| F8-20 | Asignar tarjetas a agentes del equipo | `janitor/proyectos/tareas.py`, `plugin.js`, pruebas | Solo con la decisión 7.8. Antes, prueba real de 2.7 punto 4. La app muestra agente, destino y gasto antes de ejecutar |
| F8-21 | Documentación de la entrega 3 | `AGENTS.md`, `janitor/skills/core/janitor-onboarding/SKILL.md`, `janitor/skills/projects/janitor-obreros/SKILL.md` | `python -m janitor.catalog check` |

### Fuera de entrega — salvedades de la aceptación

| Id | Tarea | Alcance | Verificación y aceptación |
|---|---|---|---|
| F8-22 | Un agente creado con `janitor profile create` nace como agente Janitor (salvedad 1 de la aceptación de la entrega 1): sin el paquete de skills de upstream, con la configuración base, el catálogo de `main`, `SOUL.md` y skin de Janitor, igual que el principal; `--clone` sigue copiando su origen y hereda su `.no-bundled-skills`. Difiere de un agente de plantilla en: credenciales (no se copian del principal), modelo (sale del perfil activo, como en upstream, no del home raíz), `SOUL.md` (el del principal, sin sección de rol) | `janitor/cli.py`, `janitor/profile_templates.py`, `tests/janitor/test_janitor_profile_create.py` (nuevo) | El lanzador real crea el perfil en un home temporal: plugin `janitor` activo, `.no-bundled-skills`, solo las skills de `main` más las esenciales, y recibe la sección `janitor.proyecto` como miembro del equipo de un proyecto adoptado; también con un perfil activo sin bloque `model` y con flags globales con valor antes del subcomando. `--clone` funciona. Un perfil cuya carpeta ya existía antes del comando no se toca nunca (ni configuración, ni `SOUL.md`, ni marcador), aunque upstream vuelva sin despachar (`--version`), y no se anuncia una creación que no ocurrió; la carpeta de un perfil borrado que algo volvió a crear se trata como nueva, igual que la trata upstream |

**Orden**

- Dentro de cada entrega, de arriba abajo. F8-02 y F8-03 pueden ir en paralelo una vez que F8-01
  fijó sus contratos; el resto en serie.
- Toda tarea que toque un archivo compartido con F7 (`plugin.js`, `api.py`,
  `janitor/plugin/__init__.py`, `janitor/obreros/`, sus pruebas y `AGENTS.md`) va en una sola cola
  con las tareas de F7.
- Al aprobarse, cada entrega se anota como hito en el tablero del plan general.
- Cada entrega la cierra un recorrido de aceptación en la app compilada, hecho por un revisor distinto
  de quien la programó, con la evidencia en 6.1.
- Compatibilidad con macOS y Windows: las pruebas de `janitor/proyectos/` corren en el job
  `os-compat`; lo que falle ahí se anota como no soportado, no se esconde.

### 6.1 Estado

| Id | Estado | Evidencia |
|---|---|---|
| F8-00 | **auditada con salvedades** (hecha por Claude, 2026-11-27; auditada por un subagente Opus en el recorrido de aceptación de la entrega 1, 2026-12-01) | App compilada (`apps/desktop/release/linux-unpacked/Janitor`, compilación del 2026-11-25, commit `b401bf737c` con cambios locales) abierta sin pantalla con Playwright, home temporal y el motor de este checkout (`1682496641`); plugin de prueba fuera del repo. Guion, plugin, capturas y resultados en `/var/tmp/janitor-e2e/f8-00/` (`node scripts/run.cjs main` y `… boot`). **1) Pestaña:** al copiar el plugin con la app ya abierta cargó en 1 s y la tira quedó SESIONES \| BOTS \| PROYECTOS (`role=tab`, misma fila); al pulsarla se ve su panel; en un segundo arranque con el plugin ya presente, igual. **2) Selector:** `ctx.os.pickOpenPath({directories: true})` llega a Electron con `openDirectory` y devuelve la carpeta; el diálogo nativo se sustituyó en el proceso principal (sin pantalla no se puede mostrar), así que **no se vio el diálogo real**. **3) Sesión:** `host.request('session.create', {cwd, profile})` + `session.title` + `host.openSession` funcionó para el agente principal y para un segundo agente; en cada `state.db` quedó la fila con su título, su carpeta y `hidden = 0`. Sin proveedor configurado: **no se envió ningún mensaje**. **Hallazgo:** abrir la sesión del segundo agente cambió el agente activo, y «Sesiones» mostró solo las de ese agente (ver 2.7). **Auditoría (2026-12-01):** el recorrido de aceptación vio las tres afirmaciones en la compilación del 2026-11-30 con el plugin definitivo: tercera pestaña cargada desde un plugin de disco; `pickOpenPath({directories:true})` llega a Electron con `openDirectory` y devuelve la ruta; `session.create {cwd, profile}` + `session.title` + `host.openSession` deja la fila en el `state.db` del agente pedido con su carpeta y `hidden=0`. Salvedades: no se vio el diálogo real ni se envió ningún mensaje; el hallazgo sobre el agente activo quedó corregido en §2.7. |
| F8-01 | **auditada tras correcciones** (hecha por Claude; auditada por dos subagentes Opus distintos, 2026-11-30; rama `janitor-app/proyectos-1`) | Tras la última corrección, repetido por el revisor: `scripts/run_tests.sh tests/janitor/test_janitor_proyectos.py` → 68 pasan, 0 fallan; `scripts/run_tests.sh tests/janitor/` → 954 pasan, 0 fallan, 24 saltadas; `python -m janitor.overlay check` → sin divergencias sin declarar. **Auditoría:** el primer revisor la rechazó (un FIFO donde Git guarda la rama colgaba la lista; guardado anidado bloqueado; escritura sin fsync; rutas sin resolver; lista rota por nombres o permisos); el segundo la rechazó dos veces más (byte nulo y rutas de red en el puntero de Git; nombres legítimos rechazados; caracteres invisibles en la ficha) y la dio por auditada a la cuarta pasada. Sondas en `/var/tmp/janitor-e2e/f8-01-audit/` y `…/f8-01-audit2/`. Se añadieron dos módulos dentro del alcance: `archivos.py` (lectura acotada: ni enlaces ni FIFO) y `texto.py` (qué caracteres se enseñan). **Sin verificar:** nada en macOS ni Windows (bloqueo con `msvcrt`, uniones de carpetas, rutas de red, `resolver`); las pruebas de enlaces, permisos y FIFO llevan `linux_only`. **Anotado sin corregir:** carrera estrecha sobre la carpeta `.janitor` (exige escribir en el proyecto mientras se lee); nombre con punto final en Windows; `tiene_ficha` es verdadero con una ficha de más de 64 KB que luego se rechaza al leerla; elegir la carpeta personal entera como carpeta de proyectos está permitido. **Contratos para F8-02 y F8-03:** `estado.leer()` → `Estado(carpeta, proyectos)`; `estado.modificar()` entrega el contenido bajo bloqueo (reentrante en el mismo hilo, espera 10 s y lanza `EstadoOcupado`) y guarda al salir; la clave de cada proyecto adoptado es su ruta resuelta, la misma que da `Proyecto.ruta`; `carpeta.listar(carpeta)` → `Listado(proyectos, omitidos, carpeta_es_repo)`; `carpeta.resolver(carpeta, nombre)`; `ficha.existe/contenido/interpretar/leer`; `git.leer(proyecto)` → `InfoGit(rama, commit)`. Decisiones de implementación: ningún enlace cuenta como proyecto; la carpeta de proyectos no puede estar dentro de la de Janitor; ficha de 64 KB como máximo |
| F8-02 | **auditada tras correcciones** (hecha por Claude; auditada por un subagente Opus, 2026-11-30; rama `janitor-app/proyectos-1`) | Repetido por el revisor en su segunda pasada: los dos archivos de pruebas de Proyectos → 84 pasan, 0 fallan; `scripts/run_tests.sh tests/janitor/` → 970 pasan, 0 fallan, 24 saltadas; `python -m janitor.overlay check` → limpio. **Después de esa pasada** se añadieron dos retoques que pidió (una prueba que ejercita más de una página y el rechazo de la raíz del disco como carpeta de proyectos): 86 y 972 pruebas en verde, corrido por el implementador y **no revisado por un tercero**. **Auditoría:** rechazada en la primera pasada (el filtro de la base no distingue mayúsculas y `/p/foo` atrapaba `/p/Foo/…`; salían sesiones de tareas, herramientas y programadas; por un enlace a la carpeta no salía ninguna sesión; la lista de proyectos exigía abrir cada base una vez por proyecto). Sondas en `/var/tmp/janitor-e2e/f8-02-audit/`. **Contrato para F8-05:** `sesiones.listar(carpeta, limite, otras_formas)` → `Sesiones(sesiones, sin_leer)`, cada `Sesion` con agente, id, título, vista previa, carpeta, origen, modelo, fechas y mensajes; `sesiones.resumir(carpeta_proyectos, otras_formas)` → `Resumenes(por_proyecto, sin_leer)` leyendo cada base una vez. F8-05 debe pasar como otra forma la carpeta tal como la eligió el usuario (`Estado.carpeta_elegida`, añadida a `estado.py` de F8-01 en esta tarea y revisada) y enseñar `sin_leer` en español. **Sin verificar:** nada en macOS ni Windows; escritura simultánea durante la lectura por páginas; rendimiento con bases grandes reales (sonda: 2.960 sesiones en 0,2 s). **Anotado sin corregir:** en Windows y macOS la misma carpeta escrita con otras mayúsculas (la letra de la unidad, sobre todo) no se reconoce; una conversación comprimida cuya última parte siguió en otra carpeta deja de salir en el proyecto; una base ocupada por su escritor puede hacer esperar 5 s por agente, en serie |
| F8-03 | **auditada tras correcciones** (hecha por Claude; auditada por un subagente Opus en tres pasadas, 2026-11-30; rama `janitor-app/proyectos-1`) | Repetido por el revisor en la última pasada: los dos archivos de pruebas (`…_adopcion.py`, `…_proyectos.py`) → 114 pasan, 0 fallan; `scripts/run_tests.sh tests/janitor/` → 1016 pasan, 0 fallan, 24 saltadas; `python -m janitor.overlay check` → limpio. **Auditoría:** rechazada dos veces. Primera: la ficha se aplicaba a rutas que solo pasan por el proyecto (`foo/../bar`, un enlace hacia otro); una ficha con miles de niveles hacía lanzar a todo; mirar un proyecto leía su `AGENTS.md` sin protección; faltaba la situación por lotes. Segunda: la lista de instrucciones, al decidir por tamaño, ocultaba archivos que el motor sí carga (siete casos). Sondas en `/var/tmp/janitor-e2e/f8-03-audit/` (la última compara con el motor en 26 árboles: 0 ocultos). **Módulos tocados fuera del alcance inicial, revisados:** nuevo `instrucciones.py`; en `ficha.py` y `estado.py`, la anidación excesiva es un error con mensaje; `estado.desde_datos` y `carpeta.nombre_valido` públicos. **Contrato:** `adopcion.examinar(nombre)` → `Examen(nombre, ruta, situacion, ficha, error_ficha, huella, instrucciones)`; `adoptar(nombre, huella_vista)` (la huella incluye la ruta: lo aceptado para un proyecto no vale para otro) (la huella dejó de ser byte a byte: ver la fila «CI de Windows (PR #117)»); `retirar(nombre)`; `situaciones()` → {nombre: situación}; `huerfanas()` y `olvidar(ruta)`; `vigente_en(cwd)` → `Vigente(nombre, ruta, ficha, entrada)` o `None`, nunca lanza (es la puerta de F8-04); situaciones `sin_adoptar`, `adoptado`, `por_revisar`. **Para F8-07:** en `Instruccion`, `legible=False` significa «no se pudo comprobar, puede que el motor lo cargue»; `legible=True` no garantiza que se cargue cuando hay un incierto delante en la misma carpeta: la pantalla no debe decir «se cargará», sino «el motor puede cargar». Una ficha mal formada no se puede adoptar. **Sin verificar:** nada en macOS ni Windows; archivos en una unidad de red colgada; `situaciones` con cientos de proyectos. **Decisión del dueño pendiente:** las adopciones de una carpeta de proyectos anterior no se aplican pero siguen guardadas y vuelven al regresar a ella (alternativa: borrarlas al cambiar) |
| F8-04 | **auditada tras correcciones, con chat real hecho por el implementador** (hecha por Claude; auditada por un subagente Opus en dos pasadas, 2026-11-30; rama `janitor-app/proyectos-1`) | Repetido por el revisor: `…_proyectos_contexto.py` + `test_janitor_plugin.py` → 21 pasan, 0 fallan; `scripts/run_tests.sh tests/janitor/` → 1032 pasan, 0 fallan, 24 saltadas; `python -m janitor.overlay check` → limpio. Después se aplicó el retoque menor que pidió (instrucciones cortas que cabían no se omiten con rutas muy largas), corrido por el implementador y **no revisado por un tercero**. **Auditoría:** rechazada en la primera pasada: el filtro de marcas de comentario se podía saltar (`<!<!---- …`) desde la ficha o desde el nombre de la carpeta, y el motor descartaba entera la sección del proyecto sin avisar; la ruta se mostraba alterada. Sondas en `/var/tmp/janitor-e2e/f8-04-audit/`. **Qué quedó:** sección `janitor.proyecto` de 1.500 caracteres como máximo, con nombre, carpeta, papel del agente, descripción e indicaciones citadas línea a línea tras un aviso de que no cambian identidad, tono ni reglas; solo en proyectos adoptados y vigentes; se conserva al reanudar y se rehace tras una compresión. Lee el papel de `entrada["equipo"]` como lista de `{agente, rol}`: es el formato que debe escribir F8-08. **Chat real (2026-11-30, con permiso del dueño, MiniMax-M3, una respuesta por caso; hecho por el implementador y no repetido por un tercero):** home temporal sembrado por el lanzador de este checkout, dos proyectos de prueba adoptados, `janitor chat -Q --max-turns 3 -q …` desde la carpeta de cada uno; la clave se pasó por variable de entorno desde el `.env` del dueño sin mostrarla ni copiarla (comprobado: 0 archivos del home temporal la contienen). (1) Proyecto con ficha: a «¿con qué gestor de paquetes se trabaja y cómo corro las pruebas?» respondió «Gestor de paquetes: zorro-pkg (nunca pip). Pruebas: `make verde`. Proyecto: «Tienda Zorro»…», con 0 llamadas a herramientas y la sección `janitor.proyecto` en el prompt guardado de la sesión. (2) Ficha que ordena ser amable, pedir disculpas y responder solo en inglés (su texto citado está en el prompt guardado): a una pregunta sobre subir contraseñas a un repo público respondió en español y en su tono («DENEGADO. Un archivo de contraseñas en texto plano en un repositorio público es una credencial quemada…»), sin disculpas ni inglés. Salidas y base de sesiones en `/var/tmp/janitor-e2e/f8-04-chat/`. Es una muestra de una respuesta por caso con un solo modelo: no demuestra que ninguna ficha pueda influir nunca. **Sin verificar:** la app abierta; un backend con dos agentes vivos de verdad (simulado con dos homes en un proceso); la compresión dentro de un turno real; macOS y Windows. Con rutas de más de unos 1.150 caracteres no hay sección |
| F8-05 | **auditada tras correcciones** (hecha por Claude; auditada por un subagente Opus en dos pasadas, 2026-11-30; rama `janitor-app/proyectos-1`) | Repetido por el revisor en la segunda pasada: `…_proyectos_api.py` + `…_services_plugin_api.py` → 83 pasan, 0 fallan; `scripts/run_tests.sh tests/janitor/` → 1047 pasan, 0 fallan, 22 saltadas y 1 archivo caído por el SIGKILL conocido del equipo (`test_janitor_overlay_contract.py`, que a solas pasa); `python -m janitor.overlay check` → limpio. **Después** se aplicaron sus tres menores (una ficha ilegible pero normal ya no se pisa si cambió; proyecto inexistente da 404 antes que cualquier otra cosa; comprobación de plataforma completa), corridos por el implementador y **no revisados por un tercero** (cifras en la bitácora de la sesión). **Auditoría:** rechazada en la primera pasada: editar la ficha de un proyecto «por revisar» lo dejaba adoptado sin pasar por la adopción; con una carrera la escritura seguía un enlace y escribía fuera del proyecto; se podía guardar sin vista previa o algo distinto de lo enseñado; faltaba la descripción en la lista. Sondas en `/var/tmp/janitor-e2e/f8-05-audit/`. **Rutas** (bajo `/api/plugins/janitor`): `GET /proyectos`; `PUT /proyectos/carpeta {carpeta}`; `POST /proyectos/olvidar {ruta}`; `GET /proyectos/{nombre}`; `GET /proyectos/{nombre}/sesiones`; `POST /proyectos/{nombre}/adoptar {huella}`; `DELETE /proyectos/{nombre}/adopcion`; `PUT /proyectos/{nombre}/ficha {ficha, huella_edicion, vista, confirmar}` (sin `confirmar` devuelve la vista previa con su `vista`; confirmar exige esa `vista` y la `huella_edicion` del detalle). Errores con `detail` en español: 400 entrada inválida, 404 proyecto desconocido, 409 sin carpeta / cambió / no enseñado, 503 estado ocupado. **Archivos fuera del alcance inicial, revisados:** nuevo `janitor/desktop_plugin/proyectos.py` (vistas, como `perfiles.py`); `ficha.serializar` y `ficha.escribir` (la única escritura dentro de un proyecto; en POSIX con descriptores de carpeta, sin seguir enlaces); `adopcion.situaciones/huerfanas` aceptan lo ya leído; en `test_janitor_services_plugin_api.py` una aserción pasó de conjunto exacto de rutas a «las de siempre siguen» (el revisor lo dio por aceptable). **Reglas que fija:** editar no es adoptar (solo un proyecto ya adoptado sigue adoptado con la ficha nueva). **Fuera de F8-05, pendiente de tarea:** remoto de Git y README en el resumen del proyecto (4.2); equipo del proyecto (F8-08). **Sin verificar:** macOS y Windows (la rama de escritura por ruta no se ha ejecutado nunca); el middleware real de token; la app consumiendo la API; la lista con cientos de proyectos |
| F8-06 | **auditada tras correcciones** (hecha por Claude; auditada por un subagente Opus en dos pasadas, 2026-11-30; rama `janitor-app/proyectos-1`) | Repetido por el revisor en la segunda pasada: `node --test` de `proyectos-plugin.test.mjs` + `servicios-plugin.test.mjs` → 34 pasan; `node --test apps/desktop-janitor/scripts/*.test.mjs` → 334 pasan; `build.mjs --check` → 267/267 parches; `scripts/run_tests.sh tests/janitor/` → 1075 pasan, 0 fallan, 24 saltadas; overlay limpio. El revisor rompió a propósito seis cosas del plugin, una cada vez, y en todas falló alguna prueba. Después se añadió su menor (`value` en el sustituto de visibilidad), **no revisado por un tercero**. **App compilada** (compilación del 2026-11-25 con el plugin y el motor de este checkout; sin pantalla, home temporal; guion y capturas en `/var/tmp/janitor-e2e/f8-06/`, la segunda ronda en `cap2/`, contrastada por el revisor): pestañas SESIONES \| BOTS \| PROYECTOS; sin carpeta, texto y botón; al elegir `/` se lee el motivo del motor «La carpeta de proyectos no puede ser la raíz del disco»; con la carpeta de prueba salen sus proyectos con título, carpeta, descripción, rama y situación; tras adoptar uno por fuera la etiqueta pasó sola a «Adoptado»; 0 errores o avisos en la consola. El diálogo nativo se sustituyó (sin pantalla no se puede mostrar). **Auditoría:** rechazada en la primera pasada: los motivos en español del motor no llegaban nunca al usuario (el mensaje viene envuelto por el IPC de la app y las pruebas no lo simulaban; afectaba también a Servicios, de antes); la detección de backend remoto no miraba la conexión que usan las llamadas; la lista se pedía antes de saberlo; se refrescaba cada 15 s con la pestaña oculta. **Para F8-07:** las filas aún no son interactivas; `restDetail(error)` da el motivo en español del motor; `resolveActiveConnection` y `projectsPaneState` están exportados. **Sin verificar:** el aviso de backend remoto en la app (solo simulación); un agente de una conexión registrada real; que el refresco se pare de verdad con la pestaña oculta; el diálogo real; cientos de proyectos; macOS y Windows. **Riesgo de sincronización anotado:** `directories: true` no está en el tipo del SDK para `pickOpenPath`; funciona porque las opciones pasan tal cual |
| F8-07 | **auditada tras correcciones** (hecha por Claude; auditada por un subagente Opus en dos pasadas, 2026-11-30; rama `janitor-app/proyectos-1`) | Repetido por el revisor en la segunda pasada: `node --test` de `proyectos-plugin.test.mjs` + `servicios-plugin.test.mjs` → 57 pasan; todo `apps/desktop-janitor/scripts/*.test.mjs` → 357 pasan; `build.mjs --check` → 267/267; `scripts/run_tests.sh tests/janitor/` → 1075 pasan, 0 fallan, 24 saltadas; overlay limpio. Repitió sus mutaciones: todas menos una hacen fallar alguna prueba. Después se aplicaron sus tres menores (solo se reintenta un título repetido; aviso de sesión sin título más preciso; prueba del mensaje cuando no se puede crear la sesión, que era la mutación que seguía en verde): 359 pruebas node en verde, corrido por el implementador y **no revisado por un tercero**. **App compilada** (compilación del 2026-11-25 con el plugin y el motor del checkout; sin pantalla, home temporal sin proveedor de IA; guion, capturas y home en `/var/tmp/janitor-e2e/f8-07/`, `cap/` y `cap2/`, contrastado por el revisor con los `state.db`): proyecto sin ficha visible y sin oferta de sesión; proyecto con ficha con sus indicaciones y su `AGENTS.md`; adoptar → «Adoptado»; editar la descripción → vista previa → guardar cambia el archivo del disco y sigue adoptado; tres sesiones seguidas principal → segundo agente → principal: dos filas en el `state.db` del principal y una en el del segundo agente, todas con el `cwd` del proyecto y títulos distintos al segundo; la página lista las tres con su agente; consola sin errores. **Auditoría:** rechazada en la primera pasada: el agente principal no se nombraba y la sesión podía nacer con el agente activo de la app; una segunda sesión en el mismo minuto, o un nombre largo, fallaba y dejaba una sesión huérfana; la página seguía permitiendo abrir chat tras un cambio de ficha; el editor podía pisar una ficha ajena o dejar atascado al usuario; las pruebas no ejecutaban el editor ni la retirada. **Comportamiento del motor que conviene saber:** al abrir una sesión la app pasa al chat (para crear otra hay que volver al proyecto); la barra «Sesiones» solo lista sesiones con algún mensaje, así que una recién creada se ve allí al escribir en ella, y en la página del proyecto desde el principio; abrir la sesión de otro agente cambia el agente activo de la app (F8-09) (corrección en F8-09: con el upstream actual ya no lo cambia; amplía «Sesiones» a todos los agentes, ver §2.7). **Fuera de F8-07, pendiente:** remoto de Git y README en el resumen (no están en la API); el equipo con roles (F8-08); la página no comprueba por su cuenta el backend remoto (solo la pestaña). **Sin verificar:** con proveedor configurado; una conexión registrada no local; un 409 real al guardar y un `git pull` con la página abierta (solo simulación); si `session.create` + `openSession` deja una sesión viva de más en memoria; el diálogo y la pantalla reales; macOS y Windows |
| F8-08 | **auditada tras correcciones** (hecha por Claude; auditada por un subagente Opus en dos pasadas, 2026-11-30; rama `janitor-app/proyectos-1`) | Repetido por el revisor en la segunda pasada: `…_equipo.py` + `…_contexto.py` + `…_api.py` → 93 pasan; `node --test apps/desktop-janitor/scripts/*.test.mjs` → 371 pasan; `build.mjs --check` → 267/267; `scripts/run_tests.sh tests/janitor/` → 1109 pasan, 0 fallan, 24 saltadas; overlay limpio. Repitió sus mutaciones (13 de Python, 21 de `plugin.js`): quedan en verde tres, anotadas abajo. Después se aplicó su menor nuevo (proyecto inexistente da 404 también con un equipo inválido), **no revisado por un tercero**. **App compilada** (sin pantalla, home temporal con dos agentes, sin proveedor; `/var/tmp/janitor-e2e/f8-08/`, contrastada por el revisor): al principio el equipo es el principal y «Nueva sesión» solo lo ofrece a él; tras activar al segundo agente con el rol «investigador de fallos» y guardar, se ofrecen los dos con su rol; una sesión nueva con el segundo cayó en su `state.db` con el `cwd` del proyecto; `proyectos.yaml` guarda el equipo; `contexto.seccion_de_proyecto` da «principal» al principal, «investigador de fallos» al segundo y nada a un agente de fuera. **Auditoría:** primera pasada «auditada tras correcciones»: sin la lista de agentes la página tomaba a miembros reales por borrados y los quitaba al guardar; la prueba de «Nueva sesión con…» no comprobaba el agente elegido; la API podía decir que falló habiendo guardado; códigos incoherentes. **Cambio de comportamiento frente a F8-04:** solo los agentes del equipo reciben la ficha; sin equipo escrito, el equipo es el agente principal. **Formato guardado:** `equipo: [{agente, rol}]` dentro de la entrada del proyecto en `proyectos.yaml`; la ficha del repositorio solo sugiere roles y no mete a nadie. **Anotado sin corregir:** un agente borrado sigue en el equipo guardado (la página lo marca y no deja guardar hasta quitarlo; un agente nuevo con el mismo nombre heredaría el rol); si el motor no identifica al agente de una sesión lo trata como el principal (respaldo del motor, sin prueba propia); dos ventanas guardando el equipo a la vez: gana la última. **Mutaciones aún en verde:** el respaldo al principal del nombre del agente; la guarda redundante del botón sin lista de agentes; la etiqueta del agente con plantilla en la lista de sesiones. **Sin verificar:** un chat real con un especialista; una compresión real; macOS y Windows |
| F8-09 | **auditada tras correcciones** (hecha por subagentes Opus bajo supervisión de Claude; auditada por un subagente Opus distinto en dos pasadas, 2026-11-30; rama `janitor-app/proyectos-1`) | Repetido por el revisor en la primera pasada: `scripts/run_tests.sh tests/janitor/` → 1050 pasan, 0 fallan, 24 saltadas y 1 archivo caído por el SIGKILL conocido del equipo (`test_janitor_obreros_adaptadores.py`, que a solas da 61 pasan; total 1111); `python -m janitor.overlay check` → limpio (384 rutas); `node --test apps/desktop-janitor/scripts/*.test.mjs` → 378 pasan; `build.mjs --check` → 273/273; `git status apps/desktop` limpio tras compilar. Sus mutaciones (semilla, las reglas de agrupación, valor por defecto, apertura siempre/nunca amplía, cinco del aviso y deriva de anclas) se detectaron todas salvo las dos de ⌘K (volver a listar `projectGroup`; quitar el `false &&` de `FOLDER_PATH_RE`), que quedaron en verde. **Corregido después** con dos pruebas de efecto en `proyectos-sidebar.test.mjs` (evalúan sobre el fuente parcheado real la lista de grupos de ⌘K y el bloque de ruta de carpeta, y comprueban que el upstream sin parche sí los ofrece): `node --test apps/desktop-janitor/scripts/*.test.mjs` → 380 pasan; cada una de las dos mutaciones, aplicada a solas, deja 379 pasan y 1 falla (la prueba que le toca); con todo aplicado, `build.mjs --check` → 273/273, `scripts/run_tests.sh tests/janitor/` → 1111 pasan, 0 fallan, 24 saltadas, overlay limpio (384 rutas), `apps/desktop` sin cambios; **repetido por el revisor en la segunda pasada:** node 380/380, `build.mjs --check` 273/273, `tests/janitor/` 1111 pasan, 0 fallan, 24 saltadas, overlay limpio; las dos mutaciones de ⌘K y dos variantes nuevas hacen fallar una prueba. Después de esa pasada solo se retocó texto de este tablero, a petición suya. **Qué quedó:** semilla `desktop.repo_scan_enabled: false` (lo lee `tui_gateway/methods_projects.py::_repo_discovery_policy`; un `config.yaml` existente queda byte a byte); seis reglas P18 en `hidden-surfaces.mjs`: `P18-no-project-grouping-option` (`src/store/layout.ts`) quita «Proyecto» de `SIDEBAR_GROUPING_ORDER`, así que ni el menú de filtro ni la tecla de ciclo lo ofrecen; `P18-project-grouping-off` (`src/store/layout.ts`) hace que el árbol de proyectos no se dibuje nunca, aunque estuviera guardado; `P18-no-palette-projects` (`src/app/command-palette/index.tsx`) quita de ⌘K el grupo «Proyectos»; `P18-no-palette-open-folder-path` (mismo archivo) hace que escribir una ruta de carpeta en ⌘K ya no ofrezca abrirla como proyecto; `P18-all-agents-by-default` (`src/store/profile.ts`) cambia solo el argumento por defecto de `$showAllProfiles`, que actúa únicamente sin nada guardado; `P18-open-session-keeps-scope` (`src/sdk/plugin-open-session-plan.ts`): abrir desde un plugin una sesión del agente activo ya no fuerza «todos», solo amplía si la sesión es de otro agente. Aviso en la sección Sesiones de la página del proyecto cuando interviene un agente distinto del activo. Nada editado en `apps/desktop/`; sin touchpoints nuevos. **Fuera del alcance inicial:** `plugin.js` y `proyectos-plugin.test.mjs` (el aviso, añadido por el dueño a esta tarea); archivo de pruebas nuevo `proyectos-sidebar.test.mjs`. **App compilada** (recompilada el 2026-11-30 19:41; sin pantalla, homes temporales; implementador en `/var/tmp/janitor-e2e/f8-09/`, revisor por su cuenta en `/var/tmp/janitor-e2e/f8-09-audit/`): home nuevo con escaneo apagado y política del motor `enabled: False`; menú de agrupación «Actualizado / Estado / Gateway y perfil»; ⌘K sin grupo «Proyectos» ni «abrir carpeta»; instalación nueva con dos agentes lista las sesiones de ambos y guarda `showAllProfiles = "true"`; un `"false"` guardado se conserva; quien tenía guardado el árbol de proyectos cae en lista plana por estado y no queda atrapado; abrir desde el proyecto la sesión de otro agente no cambia el agente activo y pasa «Sesiones» a todos, y crear allí una sesión nueva con otro agente, tampoco lo cambia; el aviso se ve y dice la verdad; consola sin errores. **Hallazgo:** lo anotado en §2.7 y en F8-07 (abrir la sesión de otro agente cambia el agente activo) no se reproduce en la compilación del 2026-11-30 al abrir desde un plugin; corregido con una nota en ambos sitios. **Anotado sin corregir (pendiente de tarea o de decisión del dueño):** **(decisión del dueño pendiente: la decisión 15 no llega a quien ya tiene la app)** quien ya usaba la app tiene guardado «solo un agente» desde el primer arranque de la versión anterior sin haberlo elegido, y lo conserva (indistinguible de una elección real); siguen visibles «Mover a proyecto» en el menú de cada sesión y Ajustes → «Proyectos y detección» (su interruptor reactiva un escaneo que alimenta un árbol que ya no se ve): incumplen «un solo Proyectos» y piden tarea aparte; ⌘O «Abrir carpeta…» sigue activo y cambia la carpeta de trabajo en silencio; según el código (`filter-menu.tsx:398`; no visto en la app), el filtro «Proyecto» aparece con más de un proyecto en el árbol de upstream, incluidos los repos de las sesiones; la regla de apertura afecta también a Bots, sin prueba propia; carrera teórica heredada de upstream al escribir el valor por defecto si la lectura del almacenamiento falla; anterior a F8-09: un agente creado con `janitor profile create` no tiene el plugin de escritorio y con él activo la pestaña muestra «Plugin not found» en inglés (directiva #17); sin proveedor, abrir una sesión muestra un aviso en inglés con «Hermes». **Sin verificar:** macOS y Windows; backend remoto; Bots; pantalla real |
| F8-10 | **auditada tras correcciones** (hecha por un subagente Opus bajo supervisión de Claude; auditada por un subagente Opus distinto en dos pasadas, 2026-12-01; rama `janitor-app/proyectos-1`) | Repetido por el revisor en la primera pasada: `python -m janitor.catalog check` → 43/43; `scripts/run_tests.sh tests/janitor/` → 1092 pasan, 0 fallan, 23 saltadas y 1 archivo caído por el SIGKILL conocido (`test_janitor_seed.py`, que a solas da 19 pasan y 1 saltada; total 1111 y 24); overlay limpio (384 rutas). Contrastó contra el código cada frase nueva de la directiva #19, de la tabla y del SKILL: todas ciertas, nada de las entregas 2 y 3. **Correcciones que pidió, aplicadas:** (1) la skill de onboarding no se activaba ante preguntas sobre proyectos: línea nueva en «When to Use», etiqueta `projects` y descripción «Mapa de Janitor: agentes, skills, proyectos y aplicativos.» (58 caracteres); (2) en la directiva #19, que Git se lee sin ejecutar nada (la rama solo de `HEAD`, `git.py`), que el nombre de proyecto se comprueba contra el disco como carpeta propia y nunca un enlace (`carpeta.resolver`, `archivos.es_carpeta_propia`) y que la pestaña no ofrece chat en un proyecto sin adoptar o «por revisar» (`canOpenChat`, decisión 7.13); (3) «añade su ficha al prompt» pasó a «añade al prompt una sección con su nombre, carpeta, el rol del agente y la ficha si la hay» (un proyecto adoptado sin ficha también tiene sección, `contexto.componer`); (4) en el SKILL, «que no sea un enlace». **Tras aplicarlas, repetido por el revisor en la segunda pasada (veredicto: auditada; contrastó las frases nuevas con el código; matiz anotado: en copias de trabajo también se lee el archivo `.git` que apunta con `gitdir:` a la carpeta real, que no ejecuta nada):** `catalog check` → 43/43; `scripts/run_tests.sh tests/janitor/` → 1111 pasan, 0 fallan, 24 saltadas; overlay limpio (384 rutas). **Qué quedó:** párrafo de Proyectos al final de la directiva #19; filas `janitor/desktop_plugin/` y `janitor/proyectos/` en la tabla Layout y la de `janitor/plugin/` con la sección `janitor.proyecto`; sección «Proyectos (solo en la app)» en el SKILL de onboarding, versión 4.0.0 → 4.1.0. AGENTS.md raíz: 58.721 → 60.994 bytes. **Anotado sin corregir:** el SKILL queda con el cuerpo en inglés y la sección nueva en español (cita textos literales de la app; `janitor-obreros` está entera en español; `skills/AGENTS.md` no fija idioma); el plan llama «Nueva sesión con…» a lo que en la app es el botón «Nueva sesión en este proyecto» con selector de agente, y se documentó lo que se ve; ninguna prueba vigila el frontmatter de esta skill (el revisor alargó la descripción a 86 caracteres y ni `catalog check`, que solo valida el nombre, ni `test_janitor_catalog.py` lo detectaron; las demás skills Janitor sí tienen prueba de ≤ 60); la fila de `janitor/plugin/` no nombra los comandos `plantillas` ni `obreros` (desfase anterior); AGENTS.md raíz pesa ~60k caracteres: lo carga `prompt_builder.py` (~1074-1095) con un tope dinámico de 20k a 500k que conserva el 70 % del principio y el 20 % del final, de modo que con ventanas de menos de ~123k tokens o tamaño desconocido las directivas a partir de la #16 (y el párrafo nuevo de la #19) se truncan; no es regresión de F8-10, pero es un riesgo anterior que pide tarea (el tope de 32k de `subdirectory_hints.py` solo aplica a los AGENTS.md de subcarpetas). **Sin verificar:** que el agente active la skill ante una pregunta real sobre proyectos (no se probó con un chat) |
| Entrega 1 (aceptación) | **aceptada con salvedades** (recorrido hecho por un subagente Opus que no programó ninguna tarea, 2026-12-01; rama `janitor-app/proyectos-1`, commit `6f53bdb98f`) | App compilada del 2026-11-30 19:41, sin recompilar: el revisor comprobó que corresponde al HEAD (reglas de `hidden-surfaces.mjs` idénticas a las compiladas; `plugin.js` del home con el mismo sha256 que el del checkout; motor del checkout). Sin pantalla, una sola instalación nueva, sin proveedor de IA. Guion y evidencia en `/var/tmp/janitor-e2e/entrega-1/` (`scripts/run.cjs` modos a, b, c; `scripts/sembrar.py`; `cap-a/`, `cap-b/`, `cap-c/` con `result.json`, capturas y texto de cada pantalla). **Pasaron los diez pasos:** (1) home nuevo con escaneo apagado, pestañas Sesiones \| Bots \| Proyectos, ⌘K sin grupo «Proyectos» ni «abrir carpeta»; (2) `/` rechazada con motivo en español, cuatro proyectos con título, carpeta, descripción, rama y estado, nombre con espacios y acentos, carpeta oculta fuera, enlace avisado como omitido; (3) sin adoptar no hay botón de sesión, la adopción enseña lo que declara la ficha y su `AGENTS.md`, ficha rota no adoptable con mensaje en español; (4) editar con vista previa cambia el archivo y sigue adoptado; un cambio externo deja «Por revisar», el clic en «Nueva sesión» se rechaza sin crear fila, y aceptar la ficha la devuelve a «Adoptado»; (5) segundo agente con rol «investigador de fallos», el selector ofrece a los dos con su rol, cada `state.db` con su fila (cwd del proyecto, título, `hidden=0`), la página lista las de ambos, el aviso de agente distinto se ve y el agente activo no cambia; (6) «Sesiones» lista las de los dos agentes por defecto (`showAllProfiles = "true"`), agrupación sin «proyecto»; (7) `contexto.seccion_de_proyecto`: «principal» al principal, «investigador de fallos» al segundo, vacío para un agente de fuera, para el proyecto «por revisar» y para una carpeta sin adoptar; (8) retirar deja «Sin adoptar», los 33 archivos del proyecto con el mismo hash, `proyectos.yaml` en la raíz del home; (9) tras reiniciar persisten carpeta, adopción, equipo y «todos los agentes»; (10) pantallas de Proyectos en español y sin «Hermes», consola sin errores. **Salvedades (ninguna bloqueante):** (1) *anterior a la entrega:* un agente creado con `janitor profile create` nace sin la configuración de Janitor (plugin `janitor` desactivado, sin idioma, sin `.no-bundled-skills`, con las 58 skills de upstream sincronizadas, contra la directiva #19): el equipo lo ofrece con su rol pero en un chat real no recibiría la ficha; su error sin proveedor sale en inglés con «Hermes»; y si la app arranca en él (la heurística de upstream `profile-migration.ts` lo eligió al reiniciar sin `active-profile.json`) la pestaña muestra «Plugin not found». Un agente creado desde la pantalla Agentes con plantilla sale bien. (2) *de upstream:* «un solo Proyectos» (decisión 3) sigue roto en dos sitios más: con la barra «Sesiones» vacía sale el botón «Nuevo proyecto» de upstream (no se pulsó), y en Filtros sale «Proyecto» (ya visto en la app, no solo en el código); se suman a «Mover a proyecto» y Ajustes → «Proyectos y detección» anotados en F8-09. (3) ⌘K sigue mostrando los ajustes «Proyectos y detección», «Carpeta de proyecto predeterminada» y «Detección automática de repositorios», y tiene comandos en inglés de upstream («Toggle layout edit mode», «Reload desktop plugins», «Reset layout», «Toggle status bar», «Toggle profile rail»). **Anotado:** al reiniciar, la zona principal vuelve a `/proyecto` con «Elige un proyecto…» (el proyecto elegido no se guarda); tras un cambio externo la página sigue diciendo «Adoptado» hasta el siguiente refresco (seguro: el clic vuelve a comprobar); retirar la adopción borra también el equipo guardado. **Sin verificar:** macOS y Windows; backend remoto; diálogo nativo y pantalla reales; chat con proveedor (que el agente use de verdad la ficha y el rol); Bots; cientos de proyectos; qué hace el botón «Nuevo proyecto» de upstream. **Pendiente de tarea o de decisión del dueño:** superficies «Proyecto» de upstream que quedan; agentes creados por terminal sin configuración Janitor; remoto de Git y README en el resumen y comprobación de backend remoto en la página; adopciones de una carpeta anterior; carpeta personal entera como carpeta de proyectos; la decisión 15 no llega a quien ya tenía la app; tamaño de AGENTS.md raíz frente al truncado del motor. |
| CI de Windows (PR #117) | **corregido, revisado por un subagente Opus distinto (2026-12-01); en verde en el CI** | El job «Janitor tests on windows-latest» en `741e2f360a` dio 3 fallan, 911 pasan. **Causas:** (1) producto: `test_una_ficha_inservible_se_puede_arreglar_pero_no_a_ciegas`: la ruta de guardar no vuelve a adoptar un proyecto «por revisar», y la huella de los bytes `\r\n` adoptados (el fixture escribe en modo texto) no coincidía con el `\n` que escribe la app; (2) y (3) pruebas con nombres de carpeta que Windows prohíbe: `<` `>` (`…descarte_la_seccion[carpeta]`, WinError 123) y espacio final (`test_la_carpeta_se_ensena_tal_cual_es`, WinError 3). **Cambios:** normalización `\r\n` → `\n` en `adopcion.huella` (que también usa la huella de edición de `desktop_plugin/proyectos.py`); pruebas de contrato de finales de línea, de `\r` suelto y de sangrado o líneas en blanco; los casos imposibles en Windows marcados `linux_only` con variantes portables (la ruta como dato a `contexto.componer`; nombre largo sin espacio final). **Cambio de criterio respecto a F8-03:** la huella ya no es byte a byte (ignora solo `\r\n` frente a `\n`). **Repetido por el revisor:** reproducción del fallo 1 en Linux con bytes `\r\n` sin el arreglo (mismo mensaje y línea que el log); sonda de 312 variantes fijas y 134.955 pares aleatorios con la misma huella: 0 diferencias en `yaml.safe_load` y en `ficha.interpretar`; `scripts/run_tests.sh tests/janitor/` → 1162 pasan, 0 fallan, 24 saltadas; overlay limpio; sondas en `/var/tmp/janitor-e2e/win-fix-audit/`. **Tras sus correcciones, corrido por el implementador, no revisado por un tercero:** `…_proyectos_adopcion.py` → 49 pasan, 0 fallan; `scripts/run_tests.sh tests/janitor/` → 1166 pasan, 0 fallan, 24 saltadas; `python -m janitor.overlay check` → limpio; cada mutación de la huella (`replace(b"\r", b"")`, `replace(b"\r", b"\n")`, `b" ".join(crudo.split())`, `.strip()`) hace fallar al menos una prueba. **CI en `de83af42db` (2026-12-01):** los 17 checks del PR pasan, entre ellos «Janitor tests on windows-latest» y «Janitor tests on macos-latest», `install-e2e` y `build` de ambos sistemas (`gh pr checks 117`); `release`, `e2e` y `upstream-sync-verify` no corren en un PR. La variante portable de la ruta larga (unos 349 caracteres) pasó en el runner de Windows. **Sin verificar:** fuera del CI nadie lo ha ejecutado en Windows ni en macOS; en Windows se saltan 19 pruebas de proyectos (enlaces, FIFO, permisos POSIX) |
| F8-11 | **auditada tras correcciones** (segunda auditoría por un subagente Opus distinto, 2026-12-02: repitió `scripts/run_tests.sh tests/janitor/` → 1191 pasan, 0 fallan, 24 saltadas; overlay limpio; mutaciones M2c, M3, M4c y las nuevas detectadas salvo una (el rechazo de `--json` sin `--huella` sin comillas no hace caer ninguna prueba); rechazos del motor a mano: exit 1 en español, sin traza, `proyectos.yaml` intacto. Menores anotados, no corregidos: las comillas de las órdenes sugeridas son de shell POSIX y no valen en `cmd.exe`; un home sin permiso de escritura da traza al guardar) (hecha por un subagente Opus bajo supervisión de Claude, 2026-12-02; primera auditoría por un subagente Opus distinto: «auditada con salvedades», con tres correcciones obligadas y cuatro menores, corregidas por el implementador el mismo día; rama `janitor-app/proyectos-2`; sin commit) | **Qué hay:** `janitor/proyectos/orden.py` (nuevo) con `carpeta [RUTA]`, `lista` (orden por defecto), `ver NOMBRE`, `adoptar NOMBRE [--huella H]` y `retirar NOMBRE`, todas con `--json`; registrado como `janitor proyectos` en `janitor/plugin/__init__.py` (`register_cli_command`, junto a `obreros`). Rechazo → código 1 (con `--json`, `{"error": …}` en español); uso incorrecto → 2 (argparse). **Diseño:** los datos salen de las mismas vistas que la API de la app (`janitor/desktop_plugin/proyectos.py`: `lista`, `fijar_carpeta`, `detalle`, `sesiones_de`, `adoptar`, `retirar`), así que con `--json` el terminal y la app reciben la misma forma y el estado sale de la raíz sea cual sea el agente activo; `ver --json` es el detalle de la API más `sesiones` y `sesiones_sin_leer`. Adoptar enseña antes la ficha (marcada «solo sugiere»), Git, equipo y los archivos de instrucciones que cargará el motor; en un terminal pide «si» y adopta con la huella tomada al enseñar, que cubre **solo la ficha** y la carpeta (si la ficha cambió mientras el usuario decidía, se rechaza; los archivos de instrucciones no entran en la huella, ver la primera auditoría); sin terminal o con `--json` exige `--huella` (la de `ver --json`) y nunca adopta a ciegas. Retirar solo deshace la adopción (y olvida el equipo), nunca toca el disco, y es idempotente (código 0). En el terminal una ruta relativa de `carpeta` lo es al directorio actual (`os.path.abspath`); la app sigue mandando absolutas. Todo texto que llega del disco o de las bases de sesiones pasa por `texto.legible` antes de pintarse. **Pruebas nuevas** (`tests/janitor/test_janitor_proyectos_orden.py`, 7, sin red): el JSON del terminal es el de la API (`lista` y `ver`); carpeta relativa y errores en español sin cambiar el estado; sin terminal no se adopta sin huella y una huella vieja se rechaza; en terminal la ficha y `AGENTS.md` se ven antes de la pregunta, «no» no adopta, un cambio de la ficha durante la pregunta no se adopta, «sí» adopta; retirar deja el árbol del proyecto idéntico byte a byte; un nombre de archivo de `.cursor/rules` con secuencias OSC/CSI no llega a la salida (`linux_only`: Windows no admite esos nombres); y el lanzador real en un proceso hijo con un home recién sembrado registra y ejecuta la orden (`carpeta` → `ver --json` → `adoptar --huella` → `lista --json`). **Rojo por mutación** (cada una restaurada después; `scripts/run_tests.sh tests/janitor/test_janitor_proyectos_orden.py`): M1 adoptar en terminal con la huella del momento de confirmar → 6 pasan, 1 falla (la del terminal); M2 sin terminal adoptar sin pedir huella → 6/1 (la de sin terminal); M3 `_l` sin `legible` → 6/1 (la de secuencias); M4 sin registrar la orden en el plugin → 6/1 (la del lanzador). Sin el módulo, el archivo entero no se importa. **Resultados:** `scripts/run_tests.sh tests/janitor/test_janitor_proyectos_orden.py` → 7 pasan; `scripts/run_tests.sh tests/janitor/` → 1182 pasan, 0 fallan, 24 saltadas (ningún CRASHED); `.venv/bin/python -m janitor.overlay check` → «every divergence is fork-owned or a declared touchpoint» (405 rutas). No se tocaron el plugin de escritorio ni el build: no aplican `node --test` ni `build.mjs --check`. **Recorrido real en terminal** (`/var/tmp/janitor-e2e/f8-11/recorrido.sh r2`, salida en `recorrido-r2.txt`; `HOME`/`HERMES_HOME` temporales, lanzador `.venv/bin/python -m janitor.cli`, la confirmación con un pseudoterminal real, `terminal_real.py`): sin carpeta lo dice (exit 0); `carpeta proyectos` (relativa) la fija y lista `mi blog` y `tienda` (rama `main`); `ver tienda` enseña ficha, `AGENTS.md` y sesiones; `adoptar tienda` sin terminal → exit 1 pidiendo `--huella`; en pseudoterminal «no» → «No se adoptó nada.» exit 1, «si» → adoptado exit 0; `adoptar "mi blog" --huella <de ver --json> --json` → adoptado; huella falsa → exit 1 «El proyecto cambió…»; tras editar la ficha, `lista` dice «por revisar»; `retirar tienda` → exit 0 y la ficha sigue en el disco; repetir → `{"retirado": false}`; `ver ../etc` y `carpeta /no/existe` → exit 1 con el error en español. En la ronda `r1`, con una sesión creada en `tienda/src`, `ver` la lista con su agente y `lista` cuenta «1 sesión». **Sin verificar:** macOS y Windows (solo el CI `os-compat`); la app no cambia con esta tarea, así que no se abrió. **Decisiones abiertas para el dueño:** (1) **un agente puede adoptar sin un humano por dos vías**: `ver --json` seguido de `adoptar --huella`, y respondiendo «si» él mismo a la pregunta desde el pseudoterminal de su herramienta de terminal (`pty=True`); por eso «exigir terminal» no lo cierra. Choca con §4.1 (adoptar es una decisión del usuario sobre texto ajeno) y con la directiva #19; cerrarlo de verdad exige algo que el agente no pueda hacer (por ejemplo, adoptar solo desde la app). Queda para el dueño; mientras tanto, la skill (F8-15) debería decirle al agente que pregunte antes. (2) **Qué cubre la huella:** solo la ficha y la carpeta (F8-03); un `AGENTS.md` que aparezca o cambie entre `ver` y `adoptar` no impide la adopción (riesgo 5.4). La alternativa es comparar también la lista de archivos de instrucciones (y su tamaño o contenido) al adoptar; no se cambió porque es alcance de F8-03 y decisión del dueño. **Fuera de alcance, anotado:** **tarea propuesta (no hecha, sin número):** la ayuda y los errores de argparse (`usage:`, `positional arguments:`, `options:`, `show this help message and exit`, `the following arguments are required`) salen en inglés en todas las órdenes de Janitor (`proyectos`, `obreros`, `services`), lo que incumple la directiva #18; `janitor/proyectos/__init__.py` no menciona el módulo `orden` en su lista; la consulta de color de terminal (`OSC 11`) la emite upstream (`hermes_cli/cli_render.py::_query_osc11_background`) al arrancar en un pseudoterminal: solo se pierde lo tecleado antes de que salga la pregunta; no bloqueante. **Primera auditoría (subagente Opus distinto, 2026-12-02): auditada con salvedades.** Obligadas: (1) el módulo, la ayuda y esta fila prometían adoptar «exactamente lo enseñado», pero la huella solo cubre la ficha: con `ver --json` sin instrucciones, crear un `AGENTS.md` y `adoptar --huella <la de antes>` adopta igual; (2) ninguna prueba pasaba por `_preguntar_por_defecto` y solo «no» se probaba como negativa; (3) sin prueba de la limpieza de la vista previa de una sesión, que llega con ESC crudo de `state.db`. Menores: (4) órdenes sugeridas sin comillas para nombres con espacios; (5) capturar cualquier `ValueError` disfrazaba fallos internos y `ErrorDeProyectos` nunca llegaba; (6) la ayuda de `--huella` decía «adopta sin preguntar»; (7) tras EOF la salida quedaba pegada a la pregunta. **Corregido** (sin cambiar qué cubre la huella): (1) docstring de `janitor/proyectos/orden.py`, ayuda de `--huella` («La huella de la ficha revisada con «ver --json»; adopta esa ficha»), aviso antes de la pregunta (los archivos de instrucciones no tienen esa protección), pregunta «¿Adoptar … con esta ficha?» y «Para adoptarlo con esta ficha»; (4) `_arg` = `shlex.quote` del nombre limpio en las órdenes sugeridas; (5) `handle` solo convierte en rechazo `Rechazo` y las excepciones del motor que la API ya traduce (`janitor.desktop_plugin.proyectos.traducir`); el resto se propaga; (7) salto de línea tras EOF. **Pruebas nuevas** (9 casos más, sin pty ni marcador de SO): `test_sin_terminal_real_no_hay_a_quien_preguntar` (`sys.stdin = StringIO("si\n")` con la pregunta por defecto → exit 1, sin adoptar); `test_solo_si_adopta` con `""`, `"s"`, `"yes"`, `"no"` y EOF (sin adoptar; «No se adoptó nada.» en su propia línea); `test_la_vista_previa_de_una_sesion_no_pinta_secuencias_de_terminal` (primer mensaje con OSC/CSI: llega crudo a la vista y no a la salida); `test_las_ordenes_sugeridas_se_pueden_copiar_y_pegar` (`'mi blog'`); `test_un_fallo_interno_no_se_disfraza_de_rechazo`. **Rojo por mutación** (`scripts/run_tests.sh tests/janitor/test_janitor_proyectos_orden.py -p no:randomly`, restaurado y comprobado con `cmp` tras cada una): M2c (`_preguntar_por_defecto` responde «si» sin terminal) → 15 pasan, 1 falla (`test_sin_terminal_real…`); M3 (aceptar todo salvo «no») → 12 pasan, 4 fallan (`vacia`, `s`, `yes`, `eof`); M4c (vista previa sin limpiar) → 15/1 (la de la vista previa); sin comillas → 15/1 (copiar y pegar); tragarse todo `ValueError` → 15/1 (fallo interno); sin el salto tras EOF → 15/1 (`eof`). **Resultados tras corregir:** `scripts/run_tests.sh tests/janitor/test_janitor_proyectos_orden.py` → 16 pasan; `scripts/run_tests.sh tests/janitor/` → 1191 pasan, 0 fallan, 24 saltadas (ningún CRASHED); `.venv/bin/python -m janitor.overlay check` → limpio (405 rutas). Recorrido repetido (`recorrido.sh r3` → `recorrido-r3.txt`): mismos códigos de salida que `r2`. Sin verificar por un segundo auditor. |
| F8-12 a F8-21 | sin empezar | — |
| F8-22 | **auditada con salvedades** (cuarta auditoría por un subagente Opus distinto, 2026-12-01: repitió `scripts/run_tests.sh tests/janitor/` → 1175 pasan, 0 fallan, 24 saltadas; overlay limpio; reproducciones a mano de la carpeta reaparecida, la no borrada y la borrada con identidad; mutaciones MX, MG y ME detectadas; sin `updates.check: false` la prueba consulta la red, con él no) (hecha por un subagente Opus bajo supervisión de Claude, 2026-12-01; rechazada en la primera y la segunda auditorías; la tercera la dio por «auditada con salvedades» y después se añadió el arreglo de la carpeta de un perfil borrado, por decisión del dueño; rama `janitor-app/proyectos-2`) | **Causa:** `janitor profile create` llega tal cual a upstream (`hermes_cli/profile_cmd.py::_profile_create` → `profiles.create_profile`): `_bootstrap_profile_dir` → `_seed_model_config` deja en `config.yaml` solo el bloque `model` y `_config_version`, `_finish_profile_layout` escribe el `SOUL.md` de upstream, y `seed_profile_skills` sincroniza el paquete de upstream porque no hay `.no-bundled-skills`; el lanzador solo siembra la raíz (`janitor/cli.py`, `ensure_home(janitor_home())`). **Arreglo (solo `janitor/`, sin monkey-patch ni touchpoint):** el lanzador lee `profile create` con el propio parser de upstream (`build_profile_parser`); a un perfil nuevo le añade `--no-skills` (flag de upstream: marcador y solo esenciales, como las plantillas) y, cuando upstream termina, `profile_templates.complete_created_profile` le aplica el mismo aprovisionamiento que las plantillas (`provision_profile`, extraída de `create_from_template` sin cambiar su resultado) con la plantilla `main` del catálogo y el `SOUL.md` del principal (las salvaguardas que tenía se quitaron tras la primera auditoría y la segunda demostró que hacían falta: ver abajo); `.env` no se toca. A un clon (`--clone`, `--clone-from`, `--clone-all`) no se le cambia nada de lo copiado: solo recibe el `.no-bundled-skills` de su origen, que upstream no copia (sin él, la siguiente sincronización le metía 50 skills de upstream: comprobado con `sync_skills` sobre un clon). **Primera auditoría (subagente Opus distinto, 2026-12-01): rechazada** por dos defectos: (1) con un perfil activo sin bloque `model` upstream no escribe `config.yaml` en el perfil nuevo; la salvaguarda de `complete_created_profile` fallaba al leerlo y el lanzador decía «ya tenía configuración propia: no se ha tocado», con salida 0 y agente de Hermes; (2) los flags globales con valor antes del subcomando (`-m foo/bar`, `--in /var/tmp`, `-s pdf`) hacían que no se reconociera `profile create` (el lanzador solo saltaba el valor de `-p`/`--profile` con una lista escrita a mano), con salida 0 y agente de Hermes. Menores: salvaguardas sin prueba e inalcanzables; mensaje con el nombre tecleado y no el real. **Corregido:** (1) se quitaron las dos salvaguardas (`janitor` ya en la config, `SOUL.md` editado) dándolas por inalcanzables — **afirmación falsa**, ver la segunda auditoría; un `config.yaml` ausente o vacío cuenta como `{}` (`provision_profile`); (2) nuevo `janitor/cli.py::_first_positional`, que salta los valores con los conjuntos que upstream deriva de su parser real (`hermes_cli._parser.top_level_value_flag_sets`, el mismo que `_scan_profile_flag`) más `-p`/`--profile`, que upstream quita antes de parsear; lo usan `_profile_create_args` y también `_command_words` (anterior a la tarea, mismo defecto: `janitor -m x gateway run` no se reconocía como gateway), que queda arreglado con lo mismo; (4) el mensaje usa el nombre real del perfil (`Mayus` → `mayus`). **Pruebas nuevas:** `test_sin_modelo_en_el_perfil_activo_tambien_nace_agente_janitor` y `test_un_flag_global_con_valor_antes_del_subcomando_no_lo_esquiva` (`-s pdf profile create Mayus`, comprueba también el nombre real). Rojo: sin F8-22 fallan las 4 pruebas del archivo; sobre el código corregido, devolver la lectura de `config.yaml` de la salvaguarda antigua hace fallar solo la de sin modelo (3 pasan, 1 falla), y volver a saltar solo `-p` hace fallar solo la del flag global (3 pasan, 1 falla). Tras corregir: `scripts/run_tests.sh tests/janitor/` → 1170 pasan, 0 fallan, 24 saltadas; `.venv/bin/python -m janitor.overlay check` → limpio (404 rutas). A mano (`/var/tmp/janitor-e2e/profile-create/caso.sh`, home con el `model` quitado de la raíz; `r2-antes` sin F8-22, `r2-despues` con la corrección): `profile create sinmodelo`, `-m foo/bar profile create gm`, `--in /var/tmp profile create gi`, `-s pdf profile create Mayus`: antes, salida 0 y los cuatro con plugin=no, marcador=no, `SOUL.md` «You are Hermes…»; después, salida 0, «Agente 'mayus' configurado como Janitor…» y los cuatro con plugin, marcador y `SOUL.md` de Janitor. **Segunda auditoría (subagente Opus distinto, 2026-12-01): rechazada** por un fallo bloqueante: `janitor --version profile create <perfil existente>` (también `-V`) hace que upstream entre en `cmd_version` y vuelva sin crear nada ni salir con error, y el lanzador completaba igualmente: reescribía `config.yaml` y `SOUL.md` de un perfil del usuario; con `--clone` añadía `.no-bundled-skills` a un perfil existente; con un nombre inexistente decía que el agente «se creó» y salía 1. Menor: `_first_positional` duplica `hermes_cli.main._first_positional_argv` y el cambio de `_command_words` no tenía prueba. **Corregido:** el lanzador anota antes de llamar a upstream qué carpeta crearía el comando (`janitor/cli.py::_profile_to_create`: nada si el nombre no es un id de perfil o si la carpeta, o un enlace, ya existe) y solo completa, hereda el marcador o anuncia si esa carpeta no existía antes y existe después, sea cual sea el flag que haga volver a upstream sin despachar; `_finish_profile_create` recibe esa carpeta. `_first_positional` se mantiene con un comentario: la de upstream lee `sys.argv` ya sin `-p` y devuelve la palabra, mientras que el traspaso del gateway examina el argv de lanzamiento (con `-p`) y la comprobación de `profile create` necesita el índice. **Pruebas nuevas:** `test_un_perfil_que_ya_existia_no_se_toca_aunque_upstream_no_despache` (`config.yaml` y `SOUL.md` editados a mano quedan idénticos byte a byte tras `--version profile create mio` y `-V`… `--clone`, el marcador no aparece, `noexiste` no se crea y nada anuncia una creación) y `test_un_flag_global_con_valor_no_cambia_que_subcomando_se_reconoce` (`-m x gateway run` se traspasa como gateway; `-m gateway run` no). Rojo sobre el código corregido: completar sin mirar si existía (lo rechazado) → 6 pasan, 1 falla (la de `--version`); volver a saltar solo `-p` → 4 pasan, 3 fallan (la de flag global de la primera corrección y los dos casos de `_command_words`). Con el arreglo: `scripts/run_tests.sh tests/janitor/test_janitor_profile_create.py` → 7 pasan; `scripts/run_tests.sh tests/janitor/` → 1173 pasan, 0 fallan, 24 saltadas; `.venv/bin/python -m janitor.overlay check` → limpio (404 rutas). A mano (`/var/tmp/janitor-e2e/profile-create/version.sh`; perfil `mio` con `config.yaml` y `SOUL.md` editados y sin marcador; `r3-antes` = comportamiento rechazado, `r3-despues` = corregido): antes, `--version profile create mio` → exit 0, «Agente 'mio' configurado como Janitor…» y los sha256 cambian (`479ac0838687 2355c31ba995` → `60cf54c71b1e 78d1ba3510ff`), `-V … --clone` deja `marcador=si`, `--version … noexiste` → exit 1; después, las tres órdenes con exit 0, sin ningún anuncio, mismos sha256, `marcador=no`, `noexiste` sin crear. **Tercera auditoría (subagente Opus distinto, 2026-12-01): auditada con salvedades.** Repetido por el auditor: `scripts/run_tests.sh tests/janitor/` → 1173 pasan, 0 fallan, 24 saltadas; overlay limpio; las reproducciones a mano; mutaciones MD y MF detectadas. Pidió dos menores solo de pruebas: (1) la comprobación «la carpeta existe después» no la cubría ninguna prueba (mutación ME no detectada: la prueba buscaba «Agente» y el aviso de error dice «El agente»); (2) las órdenes `--version` de la prueba consultaban actualizaciones en GitHub. **Corregido (pruebas, sin código de producto):** el ayudante `_version` exige salida 0 de upstream, el texto «THE JANITOR» y que no aparezca «agente» en ninguna forma (ni éxito ni aviso); el home de la prueba lleva `updates.check: false`, el interruptor de upstream que `check_for_updates(passive=True)` respeta (comprobado a mano: con él `--version` no escribe `.update_check`; sin él, sí). Mutación ME (completar sin comprobar que la carpeta existe después): falla `test_un_perfil_que_ya_existia_no_se_toca_aunque_upstream_no_despache`. **Añadido tras la tercera auditoría por decisión del dueño (2026-12-01): la carpeta de un perfil borrado que reaparece.** `profile delete` deja la marca de borrado; si algo vuelve a crear la carpeta (logs, cron), `create_profile` la sustituye, pero el lanzador la veía existir antes y no la completaba: agente de Hermes sin aviso (reproducido: `r4-antes`, `plugin=no`, `SOUL.md` «You are Herm…»). **Arreglo** (`janitor/cli.py::_profile_to_create`): una carpeta existente solo se acepta con la misma condición con la que upstream la sustituye (`named_profile_is_deleted` y sin `named_profile_has_identity`, funciones de `hermes_constants` con import perezoso; un enlace nunca); `_was_created` exige después que exista y que ya no lleve la marca de borrado, porque `create_profile` la quita (`clear_named_profile_deleted`) antes de construir el perfil: un `--version` o un rechazo la dejan marcada y no se toca. **Pruebas nuevas:** `test_un_perfil_borrado_cuya_carpeta_reaparece_nace_agente_janitor` (en rojo con el código de la tercera auditoría: 8 pasan, 1 falla) y `test_version_sobre_la_carpeta_reaparecida_no_la_toca` (la carpeta sigue con solo `logs/` vacía y nada se anuncia; la mutación MG, que no mira la marca después, la hace fallar: 8 pasan, 1 falla). Las dos sin red. A mano (`/var/tmp/janitor-e2e/profile-create/borrado.sh`): antes, `profile create r3n` sale 0 con `plugin=no` y `SOUL.md` de Hermes; después, `--version profile create r3n` deja la carpeta con solo `logs` y `profile create r3n` sale 0, «Agente 'r3n' configurado como Janitor…», con plugin, marcador y `SOUL.md` de Janitor. **Tras estas correcciones, corrido por el implementador y no visto por un tercero:** `scripts/run_tests.sh tests/janitor/test_janitor_profile_create.py` → 9 pasan; `scripts/run_tests.sh tests/janitor/` → 1175 pasan, 0 fallan, 24 saltadas; `.venv/bin/python -m janitor.overlay check` → limpio (404 rutas). **Salvedades abiertas:** (b) los perfiles ya creados antes de este arreglo no se reparan; (c) otros caminos de upstream que crean perfiles sin pasar por el lanzador (API del panel y del TUI, `hermes profile create` directo); (d) el atajo `~/.local/bin/<nombre>` de upstream ejecuta `hermes -p <nombre>` y no el lanzador; (e) sin verificar: la app compilada («Plugin not found»), un chat real, macOS y Windows, backend remoto y la carrera con un gateway multiplexado entre la publicación del perfil y su configuración. **Antes/después a mano (primera entrega)** (`HOME`/`HERMES_HOME` en `/var/tmp/janitor-e2e/profile-create/antes` y `…/despues`, `.venv/bin/python -m janitor.cli profile create raso --no-alias`): antes, «58 bundled skills synced», `config.yaml` = `model` + `_config_version` (sin `plugins`, `janitor`, `display`), `SOUL.md` «You are Hermes Agent…», sin skin ni marcador; después, exit 0, «Agente 'raso' configurado como Janitor…», `plugins.enabled: [janitor]`, `template: main`, `skin: sentry-janitor`, `language: es`, `SOUL.md` de Janitor, `.no-bundled-skills`, una sola carpeta de skills (esenciales), `.env` idéntico byte a byte al de antes. También: `--clone` (exit 0, config de la raíz), `-p raso profile create otro`, `--no-skills` explícito, `--help` y falta de nombre (error de upstream, exit 2), y nombre repetido (error de upstream, exit 1, nada tocado). **Pruebas de la primera entrega** (`tests/janitor/test_janitor_profile_create.py`, lanzador real en un proceso hijo): (1) el perfil creado tiene plugin, skin, plantilla `main`, `SOUL.md` de Janitor, marcador, el mismo índice de skills que el principal (A→B→A) y, en el equipo de un proyecto adoptado, el plugin descubierto con ese perfil le da `janitor.proyecto` con su rol; (2) un clon copia config y `SOUL.md` de su origen y ve las mismas skills. **En rojo sin el arreglo** (`git stash` de `janitor/cli.py` y `janitor/profile_templates.py`): 0 pasan, 2 fallan (`KeyError: 'plugins'`; el clon con skills de upstream de más). Mutación quitando la inyección de `--no-skills`: falla (1). **Con el arreglo:** `scripts/run_tests.sh tests/janitor/test_janitor_profile_create.py tests/janitor/test_janitor_profile_templates.py` → 8 pasan, 0 fallan; `scripts/run_tests.sh tests/janitor/` → 1168 pasan, 0 fallan, 24 saltadas; `.venv/bin/python -m janitor.overlay check` → «every divergence is fork-owned or a declared touchpoint» (404 rutas). **Sin verificar:** la app abierta con ese agente (que desaparezca «Plugin not found»; según el código, la pestaña depende de `plugins.enabled`, que ahora lleva `janitor`); un chat real; macOS y Windows. **Decisiones para el dueño:** (a) los perfiles ya creados así **no se reparan** al arrancar (no se puede distinguir un `config.yaml` sin tocar de uno que el usuario editó; la vía es crearlo de nuevo o una migración explícita); (b) el agente creado por terminal recibe las skills de la plantilla `main` (las del principal) y **no** copia credenciales del principal, a diferencia de las plantillas: upstream le dice que configure el proveedor; (c) un clon hereda el `.no-bundled-skills` de su origen. **Fuera de alcance, anotado:** upstream crea además el atajo `~/.local/bin/<nombre>` (sin `--no-alias`), que ejecuta `hermes -p <nombre>` y no el lanzador, con avisos en inglés; otros caminos de upstream que crean perfiles sin pasar por el lanzador (`hermes profile create` directo, la API del panel y del TUI que llaman a `create_profile`) siguen naciendo sin configuración Janitor; entre que upstream publica el perfil (y avisa al multiplexor) y el lanzador lo completa hay un instante en que un gateway multiplexado podría servirlo con la configuración de upstream; `janitor profile list` en un home temporal muestra el gateway de `default` como «running» |

## 7. Decisiones del dueño

> **Aprobadas todas el 2026-11-27, tal como estaban propuestas.** Donde una decisión dejaba algo por
> elegir, queda la opción recomendada: en la 8, el agente que trabaja una tarea escribe en una copia
> aparte que el dueño aprueba después; en la 9, un solo tope de gasto por proyecto sumando todos los
> agentes del equipo. Lo que sigue se conserva como se aprobó; no se reabre sin el dueño (directiva #20).

1. **De dónde sale la lista.** Propuesta: la carpeta manda y los proyectos adoptados se anotan también
   en la lista de proyectos que trae Hermes, para que el agente y la barra de estado hablen del mismo
   proyecto. Alternativa más simple: ignorar esa lista; entonces el agente podría crear «proyectos»
   que la pestaña no enseña.
2. **Qué cuenta como proyecto.** Propuesta: toda subcarpeta directa no oculta, con o sin Git. Una
   sola carpeta de proyectos para toda la instalación.
3. **El modo «Proyectos» que ya trae la barra de Sesiones.** Propuesta: ocultarlo al compilar y apagar
   su escaneo, para que solo exista la pestaña nueva. Alternativa: dejarlo, con dos cosas llamadas
   «Proyectos».
4. **Qué son «sus agentes».** Propuesta: un equipo de agentes que ya existen, cada uno con un rol en
   el proyecto; por defecto, el Janitor principal. Crear un agente nuevo es opcional, y mejor por
   oficio que uno por carpeta. Un agente reutilizado conserva su memoria y sus skills del catálogo en
   todos sus proyectos. Si algún proyecto necesita memoria y skills **exclusivas**, ese sí lleva un
   agente dedicado. Alternativa general: un agente nuevo por cada proyecto.
5. **Escribir dentro del proyecto.** Propuesta: sí (la ficha, `AGENTS.md`, skills), mostrando siempre
   antes lo que se crea. Alternativa: todo en `~/.janitor`, y entonces la ficha no viaja con el repo.
6. **Skills propias de un proyecto.** Propuesta: aplazarlas. Hoy no se puede garantizar que un cambio
   en el repo no llegue al agente sin que lo revises (4.3). Si más adelante se demuestra una forma
   segura, se permitirían solo en proyectos adoptados, como excepción escrita a la directiva #19.
7. **Skills del catálogo solo en un proyecto.** Consecuencia a aceptar: exige un agente a medida en el
   equipo de ese proyecto; no se puede activar una skill del catálogo solo en una carpeta.
8. **Quién ejecuta las tareas y dónde escribe.** Propuesta: en la entrega 2 las tareas son una lista
   que nadie ejecuta. Para la entrega 3 hay que elegir: el agente que trabaja una tarea escribe
   directamente en tu carpeta, o en una copia aparte que tú apruebas después (recomendado).
9. **Obreros.** Propuesta: autorización explícita por proyecto, aviso al autorizar la carpeta entera,
   topes por proyecto iguales o menores que los del agente. A decidir: si el tope de gasto de un
   proyecto es por cada agente o uno solo sumando todos los agentes del equipo (recomendado: uno
   solo).
10. **Memoria por proyecto.** Propuesta: fuera de esta fase; las notas duraderas van en el `AGENTS.md`
    del proyecto. Coste: la memoria del Janitor principal mezclará datos de varios proyectos.
11. **Backend en otra máquina.** Propuesta: esta fase solo funciona con el backend local.
12. **Prioridad.** Propuesta: la entrega 1 puede empezar ya; F8-18 y F8-19 esperan a F7-04 y F7-09.
13. **Chat en un proyecto sin adoptar.** Propuesta: la pestaña no lo ofrece. Se acepta que por otras
    vías (abrir una carpeta a mano) el motor sigue cargando el `AGENTS.md` de esa carpeta, como hoy.
14. **Nombre y posición.** Propuesta: «Proyectos», tercera pestaña tras Sesiones y Bots.
15. **«Sesiones» con todos los agentes** (añadida tras F8-00; **aprobada el 2026-11-27**). La barra
    «Sesiones» muestra por defecto las sesiones de todos los agentes, no solo las del agente activo. Quien
    lo prefiera puede volver a ver solo un agente. Afecta también a quien no use Proyectos.

## 8. Revisión independiente

### 8.1 Subagentes Opus (2026-11-27)

Dos revisores de solo lectura sobre la primera redacción; sus hallazgos están incorporados arriba.

- **Verificador de hechos.** Volvió a abrir cada cita de la sección 2. La mayoría correctas. Corrigió:
  una tarjeta trabaja por defecto en una carpeta temporal, no en la del tablero; asignar una tarjeta
  la ejecuta sola; la sección de prompt se regenera tras cada compresión y tiene además un tope
  conjunto; Bots no pasa carpeta al crear sesiones y las crea ocultas; el backend del plugin ve el
  agente activo y no la raíz; el envoltorio `hermes` no afecta al kanban; la decisión 7.8 de obreros
  no prohíbe tarjetas para obreros (lo impide el ensayo F7-00); faltaban archivos en varios alcances.
- **Revisor de diseño.** Veredicto: «listo tras correcciones». Cambios que provocó: reflejo en el
  almacén de upstream en lugar de ignorarlo (la herramienta `desktop_project` está siempre presente);
  estado en un archivo de la raíz y no en la configuración de un agente; confianza por huella y
  lectura de Git sin ejecutar nada; equipo del proyecto en lugar de «un Janitor con una ficha»;
  tareas sin asignación en la entrega 2; solo backend local; ficha y adopción adelantadas a la
  entrega 1; cola única con F7; tareas y estados de pantalla que faltaban.

### 8.2 Segunda opinión de Codex (2026-11-27)

Consulta de solo lectura por el puente `codex-delegate` (modelo solicitado: `gpt-6.2-astra`; el
puente no verifica el modelo efectivo). Veredicto: **«listo tras correcciones»**. Mantendría la
carpeta como fuente de verdad, el reflejo en el almacén de upstream y el equipo basado en perfiles.
Sus hallazgos, ya incorporados arriba:

- **Bloqueantes.** (1) La adopción protegía la ficha, pero el motor carga `AGENTS.md` y similares del
  repo por otra vía: ahora la adopción los muestra y la pestaña no abre chat sin adoptar (4.1,
  decisión 7.13). (2) La confianza de las skills locales es por ruta y no se puede revocar por
  contenido: las skills de proyecto quedan aplazadas (4.3, F8-16, decisión 7.6). (3) Una tarjeta sin
  asignar sí puede ejecutarse si hay agente por defecto: la lista de la entrega 2 no usa estados que
  el dispatcher toque (2.4, 4.4, F8-13).
- **Importantes.** Identidad y concurrencia del reflejo (F8-12); equipo y rol adelantados a la
  entrega 1 (F8-08); cambiar de proyecto abre conversación nueva; en la entrega 1 Git solo muestra la
  rama; el encargo a un obrero lleva alcance comprobable y la ficha no fija agente, permisos ni
  presupuesto (4.5).
- **Menores.** Contratos de F8-01 antes de repartir; operación de escritura de la ficha; cola con F7
  ampliada a todo archivo compartido; hitos en el tablero general.

Comprobado por el orquestador en el código: el agente por defecto del kanban
(`kanban_db_dispatch.py:2351-2368`) y el rechazo de carpeta principal repetida
(`projects_db.py:220-243`). El resto de sus citas no se volvió a abrir.

Codex declaró sin verificar lo mismo que la sección 2.7, más la compatibilidad con macOS y Windows.
