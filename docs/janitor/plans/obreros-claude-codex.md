# Janitor dirige a Claude Code y a Codex («obreros»)

> **Estado: APROBADA por el dueño el 2026-11-25** («Sí, acéptalas»): las siete decisiones de
> la sección 7 quedan como estaban propuestas. Lo pidió el dueño ese mismo día. El tablero de
> la sección 6 dice qué está hecho.
> El plan general sigue siendo [`janitor-desktop-app.md`](janitor-desktop-app.md).

## 0. Estado y relevo (cierre de sesión, 2026-11-27)

Para quien retome la fase 7 en una sesión nueva. Esta sección manda sobre la tabla 6.1,
que se escribió antes de la auditoría de 6.6 y conserva frases ya superadas.

**Qué hay en `main`, publicado como `v0.21.5-janitor.3`** por orden del dueño el
2026-11-27 (corrida de publicación 46073205800 en verde en sus siete trabajos; `stable`
en `76cd7cc47b`, igual que `main`; instaladores de Linux, Windows, macOS y paquete de
Arch adjuntos). El dueño la va a probar en la app instalada en su equipo; **esa prueba
no está hecha**:

| PR | Contenido |
|---|---|
| #100, #101 | Supervisor de trabajos, comando `janitor obreros`, herramientas `obreros_enviar` / `obreros_ver`, aviso de fin, skill `janitor-obreros`, primer recorrido real |
| #102 | Codex contenido a la carpeta del proyecto (sin comandos en consulta; perfil de permisos en revisión), detección de sesión, robustez del comando, reintento del arranque vacío, auditoría independiente |
| #103 | Fuera del catálogo las skills de upstream `claude-code` y `codex` (decisión del dueño) |
| #105 | Fuera también `opencode`; versión `0.21.5+janitor.3` |

**Estado por tarea:**

| Id | Estado |
|---|---|
| F7-00 | hecho |
| F7-01, F7-02, F7-03, F7-13, F7-05, F7-08 | hecho y auditado por un revisor distinto, con reparos; los reparos corregidos o anotados en 6.6. Solo Linux |
| F7-06 | hecho y auditado sin reparos |
| F7-07 | **auditada** (verificación final del auditor, 2026-12-06: sus 8 hallazgos cerrados; recorrido de los 8 pasos repetido con dobles; `scripts/run_tests.sh tests/janitor/` 66 archivos, 1451 pasan, 0 fallan, 24 saltadas; overlay 420 rutas limpio; catálogo 40/40; 15 mutaciones suyas: mueren las 9 de topes, sobreviven 4 de prosa de seguridad (sin prueba por decisión del supervisor), la cifra de 16.000 tokens fuera de la tabla y quitar `parche` del JSON de `retirar` (no la corrió contra `test_janitor_obreros_copias.py`); evidencia en `/var/tmp/janitor-e2e/f7-07-audit/final/`. Esta nota es del supervisor y no la revisó el auditor). Reabierta 2026-12-06 y puesta al día con F7-04. La skill (`janitor/skills/projects/janitor-obreros/SKILL.md`, versión 2.1.0; 2.0.0 en la primera pasada) enseña los tres modos, la copia que crea el usuario, construcción → aviso → `obreros_ver` → pregunta trasladada tal cual y `reanuda` → revisión cruzada de la copia por el otro programa → `copia diff` → entrega (Janitor no aplica el parche) → `copia retirar` por el usuario, los rechazos y los límites. Pruebas nuevas en `tests/janitor/test_janitor_obreros_skill.py` (contrato entre las tablas de la skill y el esquema de las herramientas, `Trabajo.a_dict`, `Entrega.a_dict`, `MODOS`, `ESTADOS` y `encargo.validar`). `scripts/run_tests.sh tests/janitor/` → 66 archivos, 1450 pasan, 0 fallan, 24 saltadas; overlay 420 rutas limpio; catálogo 40/40; 11 mutaciones, las 11 rojas; evidencia en `/var/tmp/janitor-e2e/f7-07/`. Sin cambios en `janitor/catalog.yaml` ni en `janitor-onboarding`. Primera auditoría: «auditada con salvedades». **Ronda 2 (2026-12-06, tras «auditada con salvedades»)**: el diff de la revisión de una copia lo añade Janitor al enviar y el agente no lo pega en `contexto`; aislamiento de Claude según su documentación en Linux y macOS, no en Windows nativo, y ninguno de los dos sistemas probado; al retirar, el parche se mueve y la ruta buena es la línea «Parche:» de `copia retirar` (campo `parche` con `--json`); cancelar es decisión del usuario y solo por `janitor obreros cancelar ID` si lo pide (no hay herramienta); «repite con --si» va dirigido al usuario, el agente nunca lo repite; `reanuda` con el id del último trabajo de esa conversación; repeticiones recortadas (268 → 250 líneas); tabla «Topes» con contrato contra `ajustes.POR_DEFECTO_A_LA_VEZ`, `POR_DEFECTO_MINUTOS`, `plugin._RECIENTES`, `_RECORTE_LISTA`, `_RECORTE_VER`, `encargo.LIMITE_ENCARGO_BYTES` y `copias.TOPE_DIFF_REVISION`. `scripts/run_tests.sh tests/janitor/` → 66 archivos, 1451 pasan, 0 fallan, 24 saltadas; overlay 420 rutas limpio; catálogo 40/40; 28 mutaciones, las 28 rojas (16 de topes, a los dos lados); evidencia en `/var/tmp/janitor-e2e/f7-07/ronda2/`. La prosa de seguridad de la skill no tiene prueba; se protege por revisión. Sin verificar: ningún modelo ha conducido la skill; Claude Code y Codex reales; macOS; Windows; reanudar con un id que no es el último. Antes: hecho y auditado sin reparos (primera entrega, solo consulta y revisión) |
| F7-10 | cerrada en lo que dependía del dueño: el aviso de activación en la app está hecho con F7-09 (6.10; auditado, verificación final 2026-12-07); la semilla no se toca, propuesta aceptada por el dueño (2026-12-12, entrevista con el dueño) |
| F7-11 | recorrido de solo lectura hecho en el terminal (6.5) y aprobación con usuario respondiendo (6.6); **recorrido real con construcción hecho en el terminal, 2026-12-06 (6.8); sin auditar**; falta en la app y desde las herramientas del agente (`obreros_enviar`/`obreros_ver`) |
| F7-14 (trabajo terminado que salía «bloqueado») | **auditada (verificación final del auditor, 2026-12-06: B1–B6 cerrados; `scripts/run_tests.sh tests/janitor/` 66 archivos, 1468 pasan, 0 fallan, 24 saltadas; overlay 420 rutas limpio; catálogo 40/40; 12 mutaciones suyas, sobreviven 2: quitar la condición `estado == "terminado"` de la marca del aviso —un fallido diría «terminó con permisos negados»— y el orden de las dos marcas; evidencia en `/var/tmp/janitor-e2e/obreros-bloqueado-audit/final/`. Sin verificar contra los programas reales. Nota del supervisor, no revisada por el auditor)** (2026-12-06, rama `janitor-app/obreros-bloqueado`): visto en 6.8; arreglo, ronda 2 y evidencia en 6.8, «Arreglo» |
| F7-04 (construcción en copias de trabajo) | **auditada** (verificación final del auditor, 2026-12-06: los 8 hallazgos cerrados; `scripts/run_tests.sh tests/janitor/` 66 archivos, 1445 pasan, 0 fallan, 24 saltadas; overlay 418 rutas limpio; 13 mutaciones suyas, sobreviven 2 reglas de cercas sin prueba y 1 equivalente; evidencia en `/var/tmp/janitor-e2e/f7-04-libertad-audit/final/`. Abierto, menor: una cerca de código sin cerrar se traga una pregunta posterior; `**MARCA **` deja restos y `** MARCA**` no se reconoce; retirar una copia con `commondir` inválido deja su registro y su rama en el `.git` del usuario. Esta nota es del supervisor y no la revisó el auditor). Cambio por decisión del dueño (2026-12-06): los obreros construyen con libertad de uso directo (decisión 7.9; cuarta entrega en 6.7). La auditoría de la cuarta entrega la dejó «con salvedades»; corregidas en su «Ronda 2» (6.7). Observado el 2026-12-06 en Linux con Claude Code 2.1.337 y Codex 0.174.0 (6.8, un solo subagente, sin auditar): `--settings` se aplica junto a `--safe-mode` y `--setting-sources ""`, y Codex acepta `extends` por `-c`. Sin verificar: macOS, Windows. Antes: **auditada con salvedades** (verificación final del auditor, 2026-12-05, evidencia en `/var/tmp/janitor-e2e/f7-04-audit/`, `r2/` y `r3/`; la primera auditoría la rechazó). Cifras del auditor, solo Linux y con dobles de los programas: `scripts/run_tests.sh tests/janitor/` → 66 archivos, 1422 pasan, 0 fallan, 24 saltadas; overlay 418 rutas, limpio; catálogo 40/40; `node --test` 510 pasan; `build.mjs --check` correcto. Salvedades abiertas: un filtro o un `include` escrito en el `.git/config` del usuario entre la lectura de la configuración y un `read-tree` (al crear y en el diff) se ejecuta — comprobado por el auditor; ningún obrero podía escribir ahí, y **desde el 2026-12-06 ya no es cierto**: Claude Code con terminal puede (ver «Cuarta entrega» en 6.7) —; un `.rompe` huérfano hace esperar hasta 10 s consumiendo CPU y sin respetar el tiempo de espera, y no tiene prueba; sin verificar: macOS, Windows, un EXDEV real y eventos de hooks que Git añada en el futuro (los programas reales, observados en 6.8). Historia: hecha (segunda entrega, 2026-12-05, tras el rechazo de la primera, más la tercera ronda por las salvedades de la segunda auditoría; subagente Opus, rama `janitor-app/obreros-f7-04`); evidencia y límites en 6.7. Solo Linux, con dobles de los programas |
| F7-09 (pantalla en la app) | **auditada (fusionada en `main` con el PR #125, merge `33244b838a`) — verificación final del auditor, 2026-12-07: A1–A7 y el hueco de CI cerrados; 68 archivos, 1551 pasan, 0 fallan, 27 saltadas; node 556 pasan (build.test.mjs 229); build --check 286/286; overlay 421; 13 mutaciones suyas, sobrevive 1 (capturar solo ImportError no tiene prueba). Abierto, menor: el aviso de «Comprobar de nuevo» se pinta con estilo de error. Sin verificar: macOS, Windows, programas reales, un chat real tras activar, backend remoto, capturas de la ronda 2. Nota del supervisor, no revisada por el auditor** (2026-12-07, rama `janitor-app/obreros-f7-09`; subagente Opus). Pantalla «Obreros» con estado de los programas, activación con el aviso y lista de trabajos; resuelve «Activación reciente» cuando se activa desde la app; captura con la app compilada. Ver 6.10 |
| F7-12 (Windows y macOS con los programas reales) | **en curso; parte local (Linux) auditada — verificación final del auditor, 2026-12-06: A1–A7 cerrados; 67 archivos, 1512 pasan, 0 fallan, 27 saltadas; overlay 420; catálogo 40/40; 8 mutaciones suyas, ninguna sobrevive. Sin ejecutar: todo macOS y Windows y los programas reales. Nota del supervisor, no revisada por el auditor** (2026-12-06, rama `janitor-app/obreros-f7-12`; subagente Opus) — 2 defectos de Windows corregidos (inyección por lanzador `.cmd`, guion de npm sin extensión), 47 pruebas nuevas (3 solo de macOS/Windows, sin ejecutar), investigación del aislamiento real en CI; ver 6.9. Falta: CI de macOS/Windows, programas reales en esos equipos, decisión del dueño sobre probar en CI con los programas |

**Sin verificar, dicho sin rodeos:**

- El perfil de permisos de Codex (`janitor/obreros/codex.py`) solo se probó en Linux. En
  macOS y Windows no se sabe si contiene la lectura; si el perfil no sirve, el trabajo
  falla en vez de quedar abierto, pero eso tampoco se probó allí.
- Nada de obreros se ejecutó en Windows ni macOS con los programas reales: el CI de esos
  sistemas corre las pruebas con programas falsos.
- Nada se probó dentro de la app de escritorio.
- Las skills de upstream del catálogo no se leyeron una por una.

**Pendiente de decisión del dueño:**

- `opencode` también se retiró del catálogo (decisión del dueño, 2026-11-27). El dueño
  dijo que más adelante verá qué más quitar; tiene la lista de skills del catálogo.
  *2026-12-12, entrevista con el dueño: ninguna más por ahora.*
- La versión `.3` salió a todos los que siguen `stable` con el perfil de Codex sin
  verificar en macOS y Windows: F7-12 pasa a ser lo primero.

**Siguiente paso recomendado, en orden:** F7-12 (cerrar la duda del perfil de Codex en
macOS y Windows, que es de seguridad), F7-09 con el resto de F7-10 (la pantalla resuelve
además el límite de «activación reciente» de 6.4), repetir F7-11 en la app, y F7-04.

**Límites conocidos que siguen abiertos** (detalle en 6.3, 6.4 y 6.6): el tope de tokens
cuenta solo trabajos terminados; las herramientas pueden no aparecer si la sesión se abre
justo después de activar; el aviso se pierde si el turno falla; el tope de rondas de
revisión es solo una instrucción de la skill; no hay tope en dinero; quitar las skills no
impide que el modelo lance `claude` o `codex` por la terminal. Fuera de esta fase: en el
terminal clásico la pregunta al usuario se titula «Hermes needs your input» y el banner
dice «Nous Research».

**Cómo repetir las pruebas reales en este equipo:**

- Instalación de prueba (no es la del dueño): `/var/tmp/janitor-a4/home`, con proveedor
  ya configurado y el perfil `obra` (Creador de proyectos). No se lee su `.env`.
- Guion: `/var/tmp/janitor-f7-11/j.sh <argumentos de janitor>` corre `janitor.cli` del
  checkout contra ese home usando la sesión real de Claude Code y Codex del dueño.
  Ejemplo: `j.sh -p obra chat -Q -q "…"`; para un usuario que responde, `--cli` en tmux.
  Las salidas del recorrido de 6.5 siguen en esa carpeta.
- `janitor obreros estado` ejecuta los programas reales (`--version` y estado de sesión).
- Pruebas: `scripts/run_tests.sh tests/janitor/` (886 pasan el 2026-11-27) y
  `node --test apps/desktop-janitor/scripts/build.test.mjs`. Esta última falla si se
  quita una skill de upstream del catálogo sin quitar su fila en
  `apps/desktop-janitor/brand/palette.mjs` y en el `plugin.js` del plugin de escritorio.

**Estado del repositorio al cerrar:** el checkout principal está en
`janitor-app/proyectos-1` con trabajo sin confirmar de la fase Proyectos (F8), que salió
de `main` antes del PR #103 y tendrá que traerlo. Su entorno `.venv` tiene instalado el
paquete como `.2`: tras traer `main`, la prueba `test_touchpoint_contract[version]`
falla hasta reinstalar (`uv sync` o `pip install -e .`). Ramas `janitor-app/*` ya fusionadas,
borradas. Los archivos `recomendaciones-codex-para-claude.md` y
`transicion-equipo-del-dueno.md` de esta carpeta no están en el repositorio a propósito.

## 1. Objetivo

Que Janitor pueda mandar sobre los dos programas de código que el usuario ya tiene
instalados y con sesión iniciada en su equipo, **Claude Code** (`claude`) y **Codex**
(`codex`), y usarlos para sacar adelante proyectos largos:

- Solo se enciende si el programa está instalado **y** con sesión iniciada. Con uno solo,
  funciona con ese; sin ninguno, la función no aparece.
- Los modelos más capaces (Fable en Claude, Astra en Codex) planifican.
- Janitor reparte trabajo a uno y a otro, y les hace revisarse mutuamente: «Claude, haz
  esto; Astra, haz esto otro; Claude, mira lo que hizo Astra; Astra, mira lo que hizo
  Claude; opinen».
- Sirve para procesos de larga duración con un objetivo: desarrollar, crear, estructurar.

## 2. Hechos verificados (2026-11-25)

Tres investigaciones de solo lectura. Lo marcado «doc» sale de la documentación oficial y
no se comprobó aquí; lo demás se comprobó en el equipo de desarrollo o en el código.

### 2.1 Qué hay ya en Janitor

- Las skills de upstream `claude-code`, `codex` y `opencode`
  (`skills/autonomous-ai-agents/`) estaban en `janitor/catalog.yaml` para la plantilla
  **Creador de proyectos** (las dos primeras se retiraron el 2026-11-27, sección 6.6). Son recetas en prosa: el agente escribe a mano el comando
  (`claude -p …`, `codex exec …`) en la terminal. La de Claude enseña a guardar el id de
  sesión y reanudar (`SKILL.md:224`), pero el estado queda en manos del modelo: no hay
  registro de trabajos.
- **Nada comprueba hoy que un programa exista.** El campo `prerequisites.commands` de
  las skills no se aplica (`tools/skills_tool.py` lo deja vacío). Lo que sí funciona:
  `check_fn` de una herramienta (`tools/registry.py`) y `requires_tools` en la skill
  (`agent/prompt_builder.py`).
- Para trabajo largo upstream ofrece: terminal en segundo plano con
  `notify_on_complete`, `watch_patterns` y `heartbeat`; `delegate_task` (hijos que son
  agentes Hermes, en segundo plano); cron; y **kanban**, cuyo trabajador tiene que ser
  un perfil (`hermes -p <perfil> chat -q`) con el lanzador por defecto; el lanzador
  (`spawn_fn(task, workspace, board)`, `hermes_cli/kanban_db_dispatch.py:1978`) se puede
  sustituir desde Python y registra el PID. El kanban ya está traducido en la app.
- `approvals.mode: manual` pide permiso solo para los comandos que el terminal reconoce
  como peligrosos. **Lanzar `claude` o `codex` no es uno de ellos** (`tools/approval*.py`
  no tiene regla para esos programas), y un subproceso lanzado por el plugin ni siquiera
  pasa por ese control. La autorización tiene que ponerla este diseño (4.5).
- El registro de procesos de upstream puede recuperar un proceso tras un reinicio, pero
  sin su historial de salida (`tools/process_registry.py`).
- `janitor/opencode/` (retirado en F2-04) era lo más parecido a esto: un cliente de
  `opencode serve` con un registro de sesiones y reintentos.
- El plan vigente (§2, líneas de «Especialista y subagente») dice que el principal no
  delega en perfiles especialistas y que no se crean sistemas de agentes paralelos
  (directiva #19).

### 2.2 El puente `claude_codex` (el que usan hoy Claude y Codex entre sí)

- Un solo script, `tools/bridge.py` (659 líneas, solo biblioteca estándar, v0.1.0, sin
  licencia, 51 pruebas con un CLI falso). Sirve en las dos direcciones.
- Lo aprovechable: el esquema del encargo (`objetivo`, `contexto`, `entregables`,
  `restricciones`), las líneas de comando endurecidas de cada programa, la lista blanca
  de variables de entorno, la carpeta de evidencia por corrida, los analizadores de la
  salida JSON y la detección de «pedí un modelo y contestó otro».
- Lo que le falta para este objetivo:
  - **No corre en Windows** (usa `fcntl`, `getuid`, `killpg`).
  - Cada llamada bloquea hasta terminar; no hay trabajos en segundo plano ni consulta
    de estado.
  - **No reanuda conversaciones** (lanza los dos programas en modo efímero).
  - **Codex solo lee**; solo Claude puede escribir.
  - No comprueba la sesión iniciada, solo `--version`.

### 2.3 Los dos programas

| | Claude Code 2.1.332 | Codex 0.172.0 |
|---|---|---|
| Sesión iniciada | `claude auth status` → JSON con `loggedIn`; salida 0/1 | `codex login status` → una línea de texto; salida 0 (la de «sin sesión» no está documentada) |
| Sin pantalla | `claude -p --output-format json\|stream-json` | `codex exec --json` |
| Reanudar | `--resume <id>`; se puede fijar con `--session-id` | `codex exec resume <thread_id>` |
| Escribir en el proyecto | `--permission-mode` + `--allowedTools` | `--sandbox workspace-write` |
| Coste | `total_cost_usd` estimado + tokens | solo tokens |
| Windows (doc) | nativo | nativo |

- Otras interfaces: el Agent SDK de Claude (envuelve el mismo binario), `codex
  app-server` (JSON-RPC, **marcado experimental**), y `codex mcp-server`, que **ya no
  existe**. Ninguno de los dos habla ACP de forma nativa.
- Los dos cambian deprisa (opciones ocultas, opciones retiradas). `claude --bare`, que
  la documentación anuncia como futuro valor por defecto de `-p`, **no usa la
  suscripción**.
- `claude -p` en una carpeta ejecuta los hooks y servidores MCP del proyecto sin
  preguntar (doc): no se lanza sobre carpetas que el usuario no haya elegido.

### 2.4 Condiciones de uso (leer antes de decidir)

- **Anthropic** (doc, <https://code.claude.com/docs/en/legal-and-compliance>): prohíbe a
  terceros ofrecer el inicio de sesión de Claude.ai en su aplicación o encaminar
  peticiones con credenciales de un plan en nombre de sus usuarios. La misma página dice
  que eso no impide que el usuario final use el binario **sin modificar** de Claude Code
  con su propia suscripción. Condiciones: binario sin modificar, el usuario se autentica
  y paga él, y **no usar «Claude Code» en el nombre del producto o de la función**. Los
  límites del plan suponen «uso individual ordinario».
- **OpenAI** (doc): `codex exec` reutiliza la sesión guardada; recomienda clave de API
  para automatización. No encontramos una frase que permita o prohíba que una
  herramienta local lance el `codex` del usuario.
- **Lectura nuestra, no asesoría legal:** lanzar el binario del usuario sin tocar sus
  archivos de credenciales parece permitido. Leer sus credenciales para usarlas como
  proveedor de IA de Janitor queda del lado prohibido en Anthropic. Un uso automático
  intenso puede salirse de «uso individual ordinario»: es una zona gris.

## 3. Opciones

| | Qué es | A favor | En contra |
|---|---|---|---|
| **A. Solo skills** | Mejorar las recetas actuales; el agente escribe los comandos | Casi sin código | Sin estado, sin reanudar, sin detección; el modelo debe recordar opciones que cambian; un permiso por comando; nada que mostrar en la app |
| **B. Motor propio + comando + skill** | Un módulo `janitor/` que lanza los dos programas, guarda cada trabajo y lo reanuda; se usa con `janitor obreros …`; una skill enseña el método | Estado y evidencia en disco; funciona en los tres sistemas; lo usan el agente, el terminal y la app; no añade peso a cada llamada al modelo; es el peldaño 2 de la «escalera» del proyecto | Hay que escribirlo y mantenerlo al ritmo de los dos programas |
| **C. Herramientas del plugin** | Igual que B, pero el agente lo llama como herramienta con `check_fn` | Parámetros estructurados; desaparece sola si no hay programas | Ocupa sitio en cada llamada al modelo; conviene solo como capa fina sobre B |
| **D. Kanban con perfiles** | El tablero de upstream reparte tareas a perfiles que llaman a los programas | Ya existe, con pantalla; pensado para trabajo largo | El trabajador es un perfil con su propio modelo: una capa más entre Janitor y el obrero; choca con «el principal no delega en especialistas» |
| **E. Usarlos como proveedor de IA** | Que el cerebro de Janitor sea Fable o Astra vía la suscripción | Janitor «piensa» con el mejor modelo | Con Claude queda del lado prohibido (2.4); con Codex depende de un modo experimental. Y no da obreros: da otro cerebro |

## 4. Recomendación

**B como base, con una capa fina de C, y D más adelante solo si hace falta. A se
descarta por frágil; E se descarta para Claude y se aparca para Codex.**

### 4.1 Quién hace qué

Janitor no planifica con su propio modelo (MiniMax-M3): **dirige**. Mantiene el objetivo,
habla con el usuario, reparte y decide cuándo algo está terminado.

| Papel | Quién | Permisos |
|---|---|---|
| Director | Janitor | habla con el usuario; lanza y lee trabajos |
| Planificadores | Fable (Claude) y Astra (Codex), los dos | solo lectura |
| Constructores | modelo intermedio de cada lado (Sonnet, Sol) | escriben, cada uno en su copia de trabajo |
| Revisores | el del lado contrario al que construyó | solo lectura |

Los modelos por papel son valores por defecto en `config.yaml`, no fijos en el código.

### 4.2 El ciclo de un objetivo

1. **Encargo.** Janitor convierte lo que pide el usuario en un encargo (objetivo,
   contexto, entregables, restricciones) y lo confirma con él.
2. **Dos planes.** Fable y Astra planifican por separado, sin verse.
3. **Crítica cruzada.** Cada uno lee el plan del otro y opina.
4. **Plan único.** Janitor lo consolida y **el usuario lo aprueba**. Sin aprobación no
   se escribe nada.
5. **Construcción.** Cada parte va a un obrero, en una copia de trabajo propia
   (`git worktree`), nunca dos escribiendo en la misma carpeta.
6. **Revisión cruzada.** El otro lado revisa el cambio; los hallazgos vuelven al
   constructor, con un tope de rondas.
7. **Entrega.** Janitor muestra el resultado y las pruebas; integrar o descartar lo
   decide el usuario.

Con un solo programa disponible, los pasos cruzados se hacen con dos modelos del mismo
lado, y Janitor avisa de que no hay segunda opinión independiente.

### 4.3 Piezas

- **Motor `janitor/obreros/`** (solo biblioteca estándar, tres sistemas):
  - detección: `shutil.which` + `--version` + estado de sesión, sin leer credenciales;
  - un adaptador por programa que construye la línea de comando y analiza la salida;
    las opciones se comprueban contra `--help` al arrancar, porque cambian;
  - registro de trabajos en el home efectivo del perfil (`obreros/`): por cada
    **intento**, el encargo, el id de sesión explícito (nunca «la última»), la carpeta,
    la política de permisos, el estado, la salida, los tokens y el coste;
  - trabajos en segundo plano que **no dependen del proceso de Janitor**: el obrero
    escribe su salida y su resultado en disco; al arrancar, Janitor reconcilia lo que
    quedó a medias sin repetir escrituras y entrega el aviso de «terminó» a la
    conversación que lo pidió, una sola vez;
  - reanudar es **otro turno** de la misma conversación, no recuperar un trabajo caído:
    son dos operaciones distintas, y al reanudar se vuelve a fijar la política de
    permisos (Codex no la acepta en `resume`; hay que comprobar cuál queda en efecto);
  - consulta, reanudación y cancelación siguen disponibles aunque la sesión haya
    caducado;
  - tres modos: consulta (sin herramientas), revisión (solo lectura) y construcción
    (escribe en su copia de trabajo);
  - topes: tiempo por trabajo, trabajos a la vez, rondas de revisión y gasto.
- **Comando `janitor obreros`**: `estado`, `enviar`, `ver`, `seguir`, `reanudar`,
  `cancelar`. Lo usan el agente, el usuario en el terminal y la app.
- **Herramienta fina del plugin Janitor** con `check_fn` (hay al menos un programa con
  sesión): solo «enviar» y «ver». Es lo que permite que la skill aparezca o no
  (`requires_tools`) sin tocar el core. `check_fn` va con caché y solo dice si la
  función está **disponible**; la **autorización** se comprueba en cada envío. Un cambio
  de disponibilidad se aplica en la sesión siguiente, para no romper la caché del
  prompt.
- **Skill `janitor-obreros`** (grupo `projects/`): el método de 4.2 y cuándo no usarlo.
- **Agentes.** Dos caminos, a decidir (7.3):
  - que **Creador de proyectos** use los obreros por defecto cuando estén disponibles;
  - una plantilla nueva de **director** para objetivos largos.
- **App**: en la pantalla del plugin de escritorio, el estado de cada programa
  (instalado, con sesión) y la lista de trabajos con su resultado. Sin esto, el usuario
  no ve qué está pasando en un proceso de horas.

### 4.4 Qué se reutiliza del puente

Del `bridge.py` se toman, reescritos dentro de `janitor/obreros/`, el esquema del
encargo, las opciones endurecidas, la lista blanca de variables, los analizadores y la
detección de modelo equivocado. No se toma como dependencia: no corre en Windows, no
tiene licencia y le faltan justo las tres cosas que este objetivo necesita (segundo
plano, reanudar, Codex escribiendo).

### 4.5 Reglas

- **Nunca se leen ni copian credenciales** de `~/.claude` ni `~/.codex`. Janitor solo
  ejecuta el binario del usuario, sin modificar.
- **Activación explícita.** Detectar los programas solo ofrece la función; el usuario la
  enciende, tras un aviso en español: su código sale hacia Anthropic u OpenAI y consume
  su plan o su saldo.
- **Solo en carpetas que el usuario eligió** como proyecto.
- **La autorización es propia, no la del terminal.** Aprobar el plan autoriza un
  proyecto, un commit base y un alcance concretos; cada envío se comprueba contra eso.
- **Permisos explícitos en cada lanzamiento**: aislamiento y política de aprobación
  fijados en la línea de comando, sin heredar los del usuario. Si el obrero necesita un
  permiso que no tiene, el trabajo queda **bloqueado** y vuelve al director; nadie
  aprueba por él. (Desde F7-14, 2026-12-06: «bloqueado» solo si eso le impidió terminar;
  si terminó con respuesta, sale «terminado» con las herramientas negadas como aviso. 6.8.)
- **Copias de trabajo**: commit base fijado, una rama por intento y un cerrojo por
  copia (las copias comparten objetos y referencias de Git). La revisión se hace sobre
  un diff identificado, y es ese diff el que se entrega.
- **Nada se integra solo.** Los obreros escriben en copias de trabajo; fusionar, subir o
  borrar lo confirma el usuario (regla de `SOUL.md`, directiva #19).
- **Sin recursión**: un obrero no puede llamar a Janitor ni a otro obrero.
- **Nombre**: la función no se llama «Claude Code» ni lleva marcas ajenas en el nombre.
- No se añade nada a `apps/desktop/` ni al core fuera de touchpoints declarados
  (directivas #1, #16).

## 5. Riesgos

- **Condiciones de uso** (2.4). El uso automático e intenso con la suscripción es zona
  gris; se mitiga con activación explícita, topes y la opción de clave de API, pero no
  se elimina. Es decisión del dueño (7.2).
- **Los programas cambian.** Una opción retirada rompe el adaptador. Mitigación:
  comprobación contra `--help`, pruebas con un programa falso y una prueba real manual
  por versión.
- **Gasto.** Planificar con dos modelos caros y revisar en cruz multiplica el consumo.
  Topes por defecto conservadores. Codex solo informa tokens, así que un tope en dinero
  no se puede garantizar de ese lado: allí el tope es de tokens y de tiempo.
- **«Sin herramientas» y «sin recursión» hay que demostrarlos**, no declararlos: hooks,
  servidores MCP y procesos hijos del obrero necesitan una prueba cada uno.
- **Directiva #19.** Esto introduce trabajadores que no son perfiles. Hay que
  registrarlo como excepción explícita, o como decisión nueva, antes de escribir código
  (7.4).
- **Seguridad.** Un obrero con permiso de escritura ejecuta lo que el proyecto le diga.
  En Windows, Claude no tiene aislamiento nativo (doc).
- **Sin verificar**: todo lo marcado «doc» en la sección 2; que la sesión de Codex sin
  iniciar devuelva salida distinta de 0; el comportamiento de los dos programas en
  Windows y macOS.

## 6. Tareas propuestas (Fase 7)

Primera entrega: solo consulta y revisión (decisión 7.5).

| Id | Tarea | Alcance | Verificación |
|---|---|---|---|
| F7-00 | Ensayo: cuánto resuelven el kanban (`spawn_fn` externo) y el registro de procesos de upstream antes de escribir un supervisor propio | solo lectura + prototipo desechable | informe con evidencia |
| F7-01 | Detección de los dos programas y de su sesión | `janitor/obreros/deteccion.py` | pruebas con binarios falsos; salida real en Linux |
| F7-02 | Adaptadores: línea de comando, análisis de salida, comprobación de opciones | `janitor/obreros/claude.py`, `codex.py` | pruebas con programa falso |
| F7-03 | Registro de trabajos, segundo plano, reanudar, cancelar, topes | `janitor/obreros/trabajos.py` | pruebas; un trabajo real de consulta por lado |
| F7-04 | Copias de trabajo por obrero y modo construcción | `janitor/obreros/copias.py` | prueba en un repositorio temporal |
| F7-05 | Comando `janitor obreros` | `janitor/plugin/` | pruebas del analizador de argumentos |
| F7-06 | Herramienta fina con `check_fn` | `janitor/plugin/` | la herramienta no existe sin programas |
| F7-07 | Skill `janitor-obreros` y entrada en el catálogo | `janitor/skills/projects/`, `janitor/catalog.yaml` | `python -m janitor.catalog check` |
| F7-08 | Agente: Creador de proyectos o plantilla nueva (según 7.3) | `janitor/templates/` | creación del perfil en un home temporal |
| F7-09 | Pantalla en la app: estado y trabajos | `janitor/desktop_plugin/` | captura con la app compilada |
| F7-10 | Aviso de activación y ajustes en `config.yaml` | semilla + plugin | prueba |
| F7-11 | Recorrido real: un objetivo pequeño de punta a punta con los dos programas | — | evidencia en la bitácora |
| F7-12 | Prueba en Windows y macOS: resolución del ejecutable y sus lanzadores, rutas con espacios, cancelación del árbol de procesos | CI + equipo real | — |
| F7-13 | Recuperación y aviso al director: caída antes y después de guardar el resultado, entrega duplicada, perfiles A→B→A | `janitor/obreros/trabajos.py` | pruebas en `tests/janitor/` |
| F7-15 | **Pendiente (2026-12-12, entrevista con el dueño, decisión 10.3).** Codex en construcción puede escribir en las cachés de paquetes de la carpeta personal (`~/.npm`, `~/.cargo`, etc.) | `janitor/obreros/codex.py`, `janitor/skills/projects/janitor-obreros/SKILL.md`, pruebas | pruebas con programa falso; una instalación real con Codex en Linux |
| F7-16 | **Pendiente (2026-12-12, entrevista con el dueño, decisión 10.4).** Ampliar la lista blanca de variables de entorno del obrero. El dueño no nombró cuáles: la lista `JAVA_HOME`, `GOPATH`, `NVM_DIR`, `VIRTUAL_ENV` es **propuesta de Claude, a confirmar por el dueño**; nunca claves de API ni variables de Janitor | `janitor/obreros/encargo.py`, pruebas | prueba de que pasan las nuevas y siguen fuera las claves |
| F7-17 | **Pendiente (2026-12-12, entrevista con el dueño, decisión 10.6).** Búsqueda web también para Codex (hoy `web_search="disabled"` en todos los modos) | `janitor/obreros/codex.py`, la skill `janitor-obreros`, pruebas | pruebas con programa falso; una consulta real |
| F7-18 | **Pendiente (2026-12-12, entrevista con el dueño, decisión 10.7); grande.** Botones en la pantalla Obreros: enviar trabajos, cancelar, autorizar y retirar carpetas, crear y retirar copias de trabajo, ver el diff de una copia; cada acción con lo que va a hacer enseñado antes | `janitor/desktop_plugin/obreros.py`, `janitor/desktop_plugin/assets/desktop-plugins/janitor/plugin.js`, `tests/janitor/test_janitor_obreros_pantalla.py`, `apps/desktop-janitor/scripts/obreros-plugin.test.mjs` | pruebas + captura con la app compilada |

Comparten archivos y van en serie: F7-18 con F8-27, F8-29, F8-31 y F8-32 de `proyectos.md` (`janitor/desktop_plugin/assets/desktop-plugins/janitor/plugin.js` y `janitor/desktop_plugin/`). F7-15 y F7-17 tocan los dos `janitor/obreros/codex.py`.

Orden (ajustado tras la revisión de Codex): F7-00 y F7-10 primero; F7-01 y F7-02 con
F7-12 desde el principio, no al final; F7-03 con F7-13 y F7-05; después F7-06 a F7-08 y
un primer F7-11 en solo lectura. La construcción (F7-04) va en la segunda entrega, con
F7-11 repetido sobre un conflicto real, y la app (F7-09) cierra. Cada entrega lleva
pruebas en `tests/janitor/` y un revisor distinto (directiva #20).

### 6.1 Estado (2026-11-25)

| Id | Estado | Evidencia |
|---|---|---|
| F7-00 | hecho (ensayo de solo lectura, subagente Opus) | Ver 6.2 |
| F7-01 | hecho; **sin auditar por un revisor distinto**; sin probar en Windows ni macOS, ni con un programa sin sesión | `scripts/run_tests.sh tests/janitor/test_janitor_obreros_deteccion.py` → 20 pasan. En este equipo detecta los dos, con sesión, sin correo ni organización en el resultado |
| F7-02 | hecho; **sin auditar**; sin probar en Windows ni macOS; modo revisión sin probar contra un modelo | `scripts/run_tests.sh tests/janitor/test_janitor_obreros_adaptadores.py` → 60 pasan. Cada opción comprobada en `--help` de Claude Code 2.1.332 y Codex 0.172.0. **Prueba real** en una carpeta vacía (`/var/tmp/janitor-obreros-smoke/`): una consulta y una reanudación con cada programa; los dos contestaron, el analizador obtuvo respuesta, id de sesión y tokens (y coste en Claude), y al reanudar recordaron el turno anterior |
| F7-03, F7-13, F7-05 | hecho (2026-11-26); **revisado por Codex en lectura estática, sin auditar por un revisor que repita las pruebas**; sin probar en Windows ni macOS | Supervisor (`trabajos.py`, `ejecutor.py`, `procesos.py`, `registro.py`), ajustes y comando `janitor obreros` (`orden.py`). `scripts/run_tests.sh -j 4 tests/janitor/` → 830 pasan, 24 saltadas. **Prueba real** en un home temporal (`/var/tmp/janitor-obreros-smoke2/`): rechazo sin activar; consulta con cada programa; reanudación con Claude; revisión de una carpeta con los dos (ambos encontraron el defecto sembrado y no tocaron el archivo); rechazo de `~/.ssh`; cancelación, sin procesos colgados |
| F7-10 | cerrada en lo que dependía del dueño: aviso de activación y ajustes `janitor.obreros` en `config.yaml` hechos dentro del comando; el aviso en la app, hecho con F7-09 (2026-12-07; auditado, verificación final 2026-12-07); la semilla no se toca: propuesta aceptada (2026-12-12, entrevista con el dueño) | Misma evidencia; 6.10 |
| F7-06, F7-07, F7-08 | hecho (2026-11-26); **revisado por Codex en lectura estática, sin auditar por un revisor que repita las pruebas**; sin probar con un modelo conduciendo las herramientas | Herramientas `obreros_enviar` y `obreros_ver` con `check_fn` y aviso de fin por `pre_llm_call` (`janitor/plugin/obreros.py`); skill `janitor-obreros` en el catálogo (sin `requires_tools`, ver 6.4); Creador de proyectos la usa por defecto. Carpetas autorizadas por el usuario (`janitor obreros autorizar`). `scripts/run_tests.sh -j 4 tests/janitor/` → 880 pasan, 24 saltadas. **Prueba real** por el cargador de plugins en un home temporal: herramientas ocultas sin activar y visibles al activar; envío a los dos programas con una conversación como origen; el aviso llegó una vez y solo a esa conversación; revisión rechazada sin autorizar la carpeta y aceptada tras autorizarla |
| F7-07 (reabierta) | **hecha (2026-12-06); auditada** tras una ronda de corrección (ver §0); la fila anterior es la evidencia de la primera entrega | Ver §0. Mutaciones: `/var/tmp/janitor-e2e/f7-07/mut/mutar.py` (copia + `cmp` tras cada una), resultado en `mut/resultado.txt`: 7 sobre las tablas y el ejemplo de la skill, 2 sobre órdenes citadas y 2 sobre el código (parámetro renombrado en el esquema, estado nuevo en el registro); además, las pruebas nuevas fallan con la skill anterior (`mut/con-skill-antigua.txt`). Suite en `suite.log` |
| F7-11 | primer recorrido en solo lectura hecho (2026-11-27), ver 6.5; aprobación con un usuario respondiendo probada en el terminal (6.6); **recorrido real con construcción hecho en el terminal, 2026-12-06; sin auditar**; falta en la app y desde las herramientas del agente | 6.5, 6.6, 6.8 |
| F7-14 | **auditada (verificación final del auditor, 2026-12-06: B1–B6 cerrados; `scripts/run_tests.sh tests/janitor/` 66 archivos, 1468 pasan, 0 fallan, 24 saltadas; overlay 420 rutas limpio; catálogo 40/40; 12 mutaciones suyas, sobreviven 2: quitar la condición `estado == "terminado"` de la marca del aviso —un fallido diría «terminó con permisos negados»— y el orden de las dos marcas; evidencia en `/var/tmp/janitor-e2e/obreros-bloqueado-audit/final/`. Sin verificar contra los programas reales. Nota del supervisor, no revisada por el auditor)** (2026-12-06): un trabajo de Claude terminado con éxito salía «bloqueado» si se le negó una herramienta | 6.8, «Arreglo» y «Ronda 2» |
| F7-04 | **auditada** (verificación final del auditor, 2026-12-06: los 8 hallazgos cerrados; `scripts/run_tests.sh tests/janitor/` 66 archivos, 1445 pasan, 0 fallan, 24 saltadas; overlay 418 rutas limpio; 13 mutaciones suyas, sobreviven 2 reglas de cercas sin prueba y 1 equivalente; evidencia en `/var/tmp/janitor-e2e/f7-04-libertad-audit/final/`. Abierto, menor: una cerca de código sin cerrar se traga una pregunta posterior; `**MARCA **` deja restos y `** MARCA**` no se reconoce; retirar una copia con `commondir` inválido deja su registro y su rama en el `.git` del usuario. Esta nota es del supervisor y no la revisó el auditor): libertad de uso directo en construcción (decisión 7.9; cuarta entrega en 6.7, auditada con salvedades y corregida en su «Ronda 2»). Observado en Linux con los programas reales el 2026-12-06 (6.8; sin auditar): `--settings` con `--safe-mode` y `--setting-sources ""` se aplica; `extends` por `-c` en Codex funciona. Sin verificar: macOS, Windows. Antes: **auditada con salvedades** (verificación final del auditor, 2026-12-05, evidencia en `/var/tmp/janitor-e2e/f7-04-audit/`, `r2/` y `r3/`; la primera auditoría la rechazó). Cifras del auditor, solo Linux y con dobles de los programas: `scripts/run_tests.sh tests/janitor/` → 66 archivos, 1422 pasan, 0 fallan, 24 saltadas; overlay 418 rutas, limpio; catálogo 40/40; `node --test` 510 pasan; `build.mjs --check` correcto. Salvedades abiertas: un filtro o un `include` escrito en el `.git/config` del usuario entre la lectura de la configuración y un `read-tree` (al crear y en el diff) se ejecuta — comprobado por el auditor; ningún obrero podía escribir ahí, y **desde el 2026-12-06 ya no es cierto**: Claude Code con terminal puede (ver «Cuarta entrega» en 6.7) —; un `.rompe` huérfano hace esperar hasta 10 s consumiendo CPU y sin respetar el tiempo de espera, y no tiene prueba; sin verificar: macOS, Windows, un EXDEV real y eventos de hooks que Git añada en el futuro (programas reales: 6.8). Historia: hecha (segunda entrega, 2026-12-05, y tercera ronda por las salvedades de la segunda auditoría; la primera la rechazó la auditoría) | Ver 6.7 |
| F7-09 | **auditada (fusionada en `main` con el PR #125, merge `33244b838a`) — verificación final del auditor, 2026-12-07: A1–A7 y el hueco de CI cerrados; 68 archivos, 1551 pasan, 0 fallan, 27 saltadas; node 556 pasan (build.test.mjs 229); build --check 286/286; overlay 421; 13 mutaciones suyas, sobrevive 1 (capturar solo ImportError no tiene prueba). Abierto, menor: el aviso de «Comprobar de nuevo» se pinta con estilo de error. Sin verificar: macOS, Windows, programas reales, un chat real tras activar, backend remoto, capturas de la ronda 2. Nota del supervisor, no revisada por el auditor** (2026-12-07, rama `janitor-app/obreros-f7-09`) | 6.10 |
| F7-12 | **en curso; parte local (Linux) auditada — verificación final del auditor, 2026-12-06: A1–A7 cerrados; 67 archivos, 1512 pasan, 0 fallan, 27 saltadas; overlay 420; catálogo 40/40; 8 mutaciones suyas, ninguna sobrevive. Sin ejecutar: todo macOS y Windows y los programas reales. Nota del supervisor, no revisada por el auditor** (2026-12-06, rama `janitor-app/obreros-f7-12`) | 6.9 |

Observado en la prueba real: Codex no informa qué modelo contestó, y una consulta mínima
le cuesta unos 16.000 tokens de entrada (32.000 acumulados al reanudar); a Claude, unos
3.900 y 0,05 USD estimados. El tope de gasto tiene que contar con ese mínimo.

### 6.3 Revisión de Codex del supervisor (2026-11-26)

Ocho hallazgos, contrastados con el código. **Corregidos, con prueba salvo el primero**:

- Cancelar mientras el programa arrancaba podía dejarlo vivo: ahora se espera a que el
  ejecutor anote el PID o cierre el trabajo antes de matarlo. Sin prueba automática de
  esa ventana.
- Reconciliar podía pisar con `perdido` un resultado publicado mientras miraba: relee
  tras confirmar que el ejecutor murió.
- La carpeta protegida se comparaba por grafía: ahora también por identidad en disco
  (`.SSH` en un volumen que no distingue mayúsculas). Prueba solo en macOS.
- La activación y los topes se releen con el cerrojo de envío tomado.

**Aceptados como límite conocido, sin corregir**:

- El tope de tokens del día solo cuenta trabajos terminados con métricas: uno cancelado
  cuenta cero y dos a la vez pueden rebasarlo. Los programas no informan tokens hasta
  el final, así que no hay dato que sumar.
- El cerrojo de envío se da por abandonado a los 60 s; un equipo suspendido en mitad de
  un envío podría dejar pasar dos a la vez.
- Activar o desactivar reescribe `config.yaml` entero, como el resto de Janitor: una
  edición simultánea del usuario se pierde.
- Margen de 1 s al comparar la hora de arranque de un PID: exige que el PID se
  reutilice en el mismo segundo en que nació el original.
- Un enlace simbólico cambiado entre la comprobación de la carpeta y el lanzamiento.

Además: en modo consulta, el aislamiento de solo lectura de Codex no le impide leer el
resto del disco; la carpeta vacía no es una garantía de ese lado. **Esto estaba mal
clasificado como límite: era un agujero en los dos modos y se corrigió el 2026-11-27
(ver 6.6).**

### 6.4 Revisión de Codex de la herramienta, el aviso y la skill (2026-11-26)

Seis hallazgos. **Corregidos, con prueba**:

- El agente podía mandar a revisión cualquier carpeta no protegida: ahora solo las que
  el usuario autoriza (`janitor.obreros.carpetas`; `janitor obreros autorizar DIR`).
- El aviso metía la respuesta del obrero en el mensaje del usuario: ahora lleva solo
  id, programa, modo y estado; el contenido se lee con `obreros_ver`.
- `obreros_ver` leía con la función desactivada, y otra conversación podía consumir un
  aviso ajeno.
- Un envío sin conversación identificable prometía un aviso que no iba a llegar.

**Encontrado por el CI, no por la revisión**: el core difiere toda herramienta de plugin
tras `tool_search`/`tool_call`, así que nunca está en la lista directa del agente y una
skill con `requires_tools` sobre ellas no aparecería jamás. El entorno local no lo mostró
porque le faltaba una dependencia del buscador. La skill va sin esa condición: la ve
siempre el perfil que la tiene en su catálogo, y explica qué hacer si no hay obreros. El
propósito de 4.3 («que la skill aparezca o no») queda sin cumplir.

**Límites conocidos, sin corregir**:

- **Activación reciente.** El core guarda la lista de herramientas por firma de
  `config.yaml` sin caducidad, y el resultado de `check_fn` 30 s. Una sesión abierta en
  ese margen tras activar puede quedarse sin las herramientas hasta reiniciar Janitor.
  Verificado en `model_tools.py::get_tool_definitions`. Se resuelve cuando la app
  active desde dentro del proceso (F7-09) e invalide la caché.
  **Resuelto para la activación desde la app y para «Comprobar de nuevo» (F7-09, 2026-12-07; ronda 2 pendiente de verificación; 6.10).**
  Sigue abierto si se activa con la orden de terminal o para la pasarela de mensajería,
  que son otros procesos.
- **Aviso perdido.** El aviso se reserva antes de la llamada al modelo: si ese turno
  falla, no se repite. Tampoco llega en el modo `codex_app_server` del core.
- **Subagentes, compresión y `/reset`.** El aviso va a la conversación que envió el
  trabajo; si cambia su identificador, el trabajo solo se ve con `obreros_ver`.
- `activar` y `autorizar` son órdenes de terminal: nada impide a un agente
  ejecutarlas salvo la instrucción de la skill, igual que el resto de órdenes.

### 6.5 Primer recorrido real, F7-11 en solo lectura (2026-11-27)

Perfil Creador de proyectos (MiniMax-M2.7) creado en el home de prueba
`/var/tmp/janitor-a4/home`, con el código de esta rama, por `janitor -p obra chat -q`
(cuatro turnos de la misma sesión). Proyecto de ejemplo: una CLI de notas en Python
(`/var/tmp/janitor-f7-11/proyecto`); objetivo: buscar por etiqueta y exportar a JSON.
Guiones y salidas en `/var/tmp/janitor-f7-11/`.

Qué pasó:

1. El agente cargó la skill y lanzó un plan a cada obrero en modo revisión, sin esperar.
2. En el mensaje siguiente recibió el aviso (dos mensajes de usuario lo llevan en
   `api_content` y ninguno en el texto visible), leyó los planes con `obreros_ver` y
   lanzó la crítica cruzada reanudando la conversación de cada obrero.
3. Presentó un plan único con las discrepancias y preguntó al usuario (`clarify`).
4. Aplicó los cambios él mismo y lanzó la revisión cruzada del código.
5. Contrastó los hallazgos ejecutando el código, corrigió y no hizo commit.

Seis trabajos, todos terminados; unos 291.000 tokens de obreros (0,07 USD estimados
por trabajo de Claude; Codex no informa coste). Comprobado aparte: las 67 pruebas del
proyecto pasan y los obreros no escribieron nada.

Observado:

- **La aprobación del usuario no quedó probada.** En el modo de una sola consulta el
  core contesta a `clarify` «no hay usuario, elige tú y sigue», y el agente aplicó el
  plan. Es un efecto del modo de prueba, pero la skill ahora dice que sin respuesta se
  detiene. Hay que repetirlo en la app o el TUI con un usuario respondiendo.
- El agente llegó a las herramientas directamente y una vez por `tool_call`; las dos
  vías conservaron la conversación de origen.
- El perfil lleva también las skills de upstream `claude-code` y `codex`, que enseñan
  a lanzar esos programas a mano; en este recorrido no las usó. Se retiraron después
  (sección 6.6).
- El agente amplió el alcance por su cuenta (deuda del proyecto, 67 pruebas para dos
  funciones). Es conducta del modelo director, no del motor.
- Texto del modelo con algunos caracteres en chino mezclados (MiniMax-M2.7).

### 6.6 Auditoría independiente y pruebas del 2026-11-27

**Auditoría (directiva #20).** Un revisor distinto (subagente Opus, solo lectura)
repitió `scripts/run_tests.sh -j 4 tests/janitor/` (880 pasan, 24 saltadas), el overlay
check y el catálogo, y comprobó que ocho pruebas clave fallan si se rompe la regla que
protegen. Veredicto: F7-06 y F7-07 **auditadas sin reparos**; F7-01, F7-02, F7-03/13,
F7-05 y F7-08 **auditadas con reparos**. Los reparos y qué se hizo:

- **Codex podía leer todo el disco** en los dos modos: su aislamiento `read-only` solo
  impide escribir. Confirmado con un archivo señuelo fuera de la carpeta (con el
  preámbulo de Janitor Codex se negó; con una instrucción directa lo leyó). **Corregido**:
  en consulta se le quita la herramienta de comandos; en revisión corre con un perfil de
  permisos que solo deja leer la carpeta del proyecto, lo mínimo del sistema y la
  instalación del propio Codex, sin escritura ni red. Repetida la prueba del señuelo en
  consulta, revisión y reanudación: bloqueado en las tres; `~/.ssh` y el home de Janitor
  no existen para el obrero. **Solo verificado en Linux** (el perfil usa bubblewrap; en
  macOS y Windows queda para F7-12, y si el perfil no sirve allí el trabajo falla, no
  queda abierto). Claude ya estaba contenido (`--restricted`): negó la lectura.
- La orden `janitor obreros` daba traza con un encargo enorme o muy anidado y con cifras
  no ASCII en el tope: **corregido**, con pruebas.
- La detección de Codex miraba solo la primera línea: **corregido**; una salida que no
  dice nada queda «desconocido».
- **El plan afirmaba cosas que el código no hace** (se corrige aquí): las opciones no se
  comprueban contra `--help` al arrancar (fue una comprobación manual por versión); el
  tope de rondas de revisión solo es una instrucción de la skill; no hay tope en dinero,
  solo en tokens al día.
- «Sin recursión» depende de una variable de entorno más el aislamiento: con Codex sin
  comandos (consulta) o sin red ni escritura (revisión), y Claude solo con lectura, un
  obrero no puede lanzar nada. Sin prueba automática de eso.
- El perfil Creador de proyectos llevaba las skills de upstream `claude-code` y
  `codex`, que enseñan a lanzar los programas a mano y se saltan activación, topes y
  carpetas. **Retiradas del catálogo por decisión del dueño (2026-11-27)**: un perfil
  ya creado las pierde la próxima vez que se aplica el catálogo. `opencode` se retiró
  el mismo día, por una segunda decisión. La terminal del agente sigue pudiendo lanzar esos programas
  si el modelo lo decide por su cuenta: quitar la receta no es un bloqueo.
- Sin corregir, menores: con Codex no existe el estado `bloqueado`; reanudar sin
  conversación dice que no habrá aviso y sí llega a la original; cancelar justo cuando
  el trabajo termina se queda sin aviso; el obrero recibe `DBUS_SESSION_BUS_ADDRESS`.

**Programas sin sesión** (carpetas de configuración vacías, sin tocar las reales): los
dos se detectan como «instalado, pero sin sesión», el envío se rechaza con el comando
para iniciarla y las herramientas del agente no aparecen.

**Aprobación del plan, con un usuario respondiendo.** Sesión interactiva del perfil
`obra` en el home de prueba, conducida por tmux sobre un clon limpio del proyecto de
ejemplo. El agente lanzó un plan a cada obrero, presentó el plan único y se detuvo en
la pregunta de aprobación con cero archivos cambiados; ante «No, quiero cambiar algo
antes» no aplicó nada y preguntó qué cambiar. Cero archivos cambiados al final.

**Visto de paso**:

- Una consulta de Claude falló una vez con salida vacía mientras «cargaba los ajustes
  de la organización». El ejecutor repite ahora una vez un arranque que sale sin
  escribir nada (con prueba).
- En el terminal clásico (`--cli`), la pregunta al usuario se titula «Hermes needs your
  input» y el banner dice «Nous Research»: marca e inglés a la vista (directiva #17).
  No es de esta fase; queda anotado.
- El agente, tras el recorrido, creó por su cuenta una skill propia
  (`extend-existing-project`) en el perfil: es la autoaprendizaje de upstream.

### 6.2 Resultado del ensayo F7-00

Ni el registro de procesos ni el kanban de upstream sirven de supervisor:

- **Registro de procesos**: la salida del hijo es una tubería hacia Janitor (si Janitor
  cae, el obrero muere al escribir); el punto de control no guarda salida; el aviso de
  fin vive en memoria y se pierde al reiniciar; la recuperación solo la llama la pasarela
  de mensajería, no la app ni el TUI.
- **Kanban**: el lanzador solo se cambia desde Python; la pasarela siempre usa el suyo.
  No hay ajuste ni hook para inyectar otro: usarlo exigiría tocar el core.
- **Delegación asíncrona**: es el único camino duradero de «turno nuevo al quedar libre»,
  pero no tiene interfaz pública.

**Conclusión: supervisor propio y pequeño** (F7-03): proceso desligado que escribe su
salida y su resultado en `obreros/<id>/` del home del perfil, PID más hora de arranque
contra la reutilización de PID, y reconciliación al cargar el plugin y en cada orden.

El aviso de fin de trabajo se decidió en 7.8: sin tarjetas.

### 6.7 F7-04: copias de trabajo y modo construcción (2026-12-05; auditada con salvedades)

Primera entrega rechazada por la auditoría: afirmaba que Git no ejecutaba nada de la
configuración del repositorio, y con Git 2.56 los hooks declarados en la configuración
(`hook.<nombre>.command`/`.event`) y los `includeIf` por rama o por carpeta de copia se
ejecutaban al crear, sacar el diff y retirar. Esta es la segunda entrega. La segunda
auditoría la dejó «auditada con salvedades» (cinco puntos menores); lo cambiado por esos
puntos va en «Tercera ronda» al final de esta sección.

**Qué hace.** `janitor/obreros/copias.py`, más lo justo para engancharlo (`encargo.py`,
`claude.py`, `codex.py`, `trabajos.py`, `orden.py`, `janitor/plugin/obreros.py`):

- `janitor obreros copia crear CARPETA [--base REV] [--si]`: el **usuario** ve el plan
  (proyecto, commit base, rama `janitor-obrero/<id>`, destino) y confirma. Exige los
  obreros activados, una carpeta ya autorizada y que sea la raíz de un repositorio Git.
  La copia es un `git worktree --lock` en `<home>/obreros/copias/<id>/arbol`, fuera del
  proyecto; lo no confirmado en Git del usuario no entra.
- Modo `construccion`: solo con `--copia` (sin ella, o con `--carpeta`, se rechaza).
  Claude con `Read, Grep, Glob, Edit, Write` y **sin terminal**; Codex con el perfil de
  6.6 y escritura solo en su carpeta. *(Superado el 2026-12-06 por la decisión 7.9: ver
  «Cuarta entrega» al final de esta sección.)* Un trabajo a la vez por copia; la copia queda
  ligada al primer programa que construye en ella; reanudar sigue en la misma copia.
- Antes de lanzar cualquier trabajo en una copia (construir, revisar, reanudar), su
  `arbol/.git` tiene que ser un archivo normal con exactamente `gitdir: <registro anotado>`;
  si un obrero lo reescribió o lo cambió por un enlace, no se lanza nada.
- `revision` con `--copia`: el encargo lleva el diff identificado (huella sha256 y commit
  base; tope 256 KiB) y el trabajo guarda esa huella.
- `copia diff ID`: el cambio respecto a la base, incluidos archivos nuevos y borrados,
  volcado a disco sin pasar por memoria y cortado a 20 MiB; se guarda como
  `diffs/<huella>.patch`. En el terminal se escapan los caracteres de control del
  contenido (ESC, CSI…); la salida `--json` no los escapa más allá de lo que hace JSON.
- `copia retirar ID [--si]`: guarda el parche y manda a `<home>/obreros/copias/.papelera/`
  primero el registro de Git de la copia (si está en otro disco, se copia y después se
  quita el original de `.git/worktrees/`) y después la copia; si un paso falla, lo movido
  vuelve a su sitio y sale un rechazo legible. La rama se borra solo si sigue en la base.
  Con una configuración no admitida (abajo) se retira sin Git: sin parche ni borrar rama.
- Papelera y `diffs/` se comprueban como carpetas reales (no enlaces) antes de escribir.
- Cerrojos (el de envío y el de cada copia) con la identidad del proceso dueño: solo se
  rompen si ese proceso murió (o, sin identidad legible, pasados 60 s). Un Git lento ya no
  deja entrar a otro. El de envío conserva su espera de 10 s. Romper uno abandonado va
  bajo un segundo cerrojo (`<cerrojo>.rompe`) y vuelve a comprobar dentro que el archivo es
  el mismo que se vio (dispositivo, inodo, `mtime_ns`) y que sigue abandonado: dos que
  esperan y lo ven abandonado a la vez ya no se pisan el cerrojo recién creado.

**Qué se cierra en Git y cómo.** Antes de cada uso, Janitor lee la configuración efectiva
con `git config --list` en el mismo contexto en que va a correr (`-C` en el repositorio
del usuario, o `--git-dir` del registro de la copia + `--work-tree`):

- **rechaza el repositorio** si declara `include.*`, `includeIf.*` (con cualquier
  condición: la configuración podría cambiar según la rama o la carpeta) o `hook.*`.
  `git config --list` muestra esas directivas aunque su condición sea falsa. La
  documentación de Git 2.56 ofrece desactivar hooks de configuración por nombre o por
  evento (`hook.<x>.enabled=false`); se prefirió rechazar porque no depende de una lista
  de eventos que Git puede ampliar ni de lo que traiga un include;
- anula cada filtro declarado (`smudge`, `clean`, `process`; `required=false`);
- hooks de carpeta a una carpeta vacía, `core.fsmonitor=false`, `protocol.allow=never`,
  sin submódulos, `gc`/mantenimiento automático ni configuración global o del sistema;
  `--no-textconv`, `--no-ext-diff`; entorno sin nada `GIT_*` heredado; 120 s por orden;
- segunda barrera: cada orden lleva además `-c hook.<evento>.enabled=false` para los 24
  eventos que lista `git help githooks` en Git 2.56 (de `applypatch-msg` a
  `post-index-change`). Se añade después de leer la configuración, así que no cambia el
  rechazo anterior.

El `worktree add` va con `--no-checkout`, y los archivos se escriben después con
`read-tree -u` y la configuración leída en el contexto de la copia. Con includes
rechazados esto es defensa en profundidad: la mutación que lo quitara no tiene prueba roja
propia.

**Qué queda abierto.**

- **Los obreros ejecutan Git por su cuenta**, con la configuración del usuario y fuera de
  su aislamiento: Claude Code mira el estado del repositorio, Codex su rama y remoto. En
  construcción eso ocurre en la copia (cuyo `.git` se comprueba antes de cada trabajo,
  no durante); en revisión de una carpeta autorizada, en la del usuario (ya pasaba antes
  de F7-04). Un `hook.*` o un `include` añadido al repositorio **después** de crear la
  copia hace que Janitor se niegue a usar Git, pero no impide que el programa del obrero
  lo lea al arrancar. Codex en construcción además ejecuta comandos dentro de su
  aislamiento (escritura solo en la copia, sin red). Sin probar con los programas reales.
  *(Desde el 2026-12-06 Codex tiene red y Claude terminal en construcción: «Cuarta
  entrega».)*
- **Ventana entre leer la configuración y usarla.** Cada `_Git` lee la configuración al
  construirse y sus órdenes corren después. Un `hook.*` añadido en ese hueco para uno de
  los 24 eventos no corre (prueba con un `git` envoltorio que lo añade justo antes del
  `worktree add`: sin la segunda barrera salta el canario de `reference-transaction`; con
  ella, ninguno de los tres eventos probados). Siguen abiertos en esa ventana, sin
  prueba: un hook para un evento que una versión futura de Git añada y no esté en la
  lista, y un filtro (`filter.<x>.clean`/`smudge`) o un `include` que traiga uno, añadido
  en el hueco: el `git add` del diff sobre el índice temporal lo ejecutaría. Las opciones
  fijas (`core.hooksPath`, `core.fsmonitor`, `protocol.allow`…) van por `-c` y un include
  tardío no las cambia.
- La salida `--json` de `copia diff` y de `lista`/`ver` no escapa DEL (0x7f) ni los
  caracteres C1 (U+0080–U+009F, por ejemplo U+009B, que algunos terminales leen como
  CSI): se emiten con `ensure_ascii=False`. Comprobado: `json.dumps` solo escapa por
  debajo de 0x20. La salida de texto sí los escapa.
- Romper un cerrojo: si el proceso que rompe muere con `.rompe` creado, los demás no
  rompen nada hasta que ese `.rompe` tenga más de 10 s. Dos rompedores pueden ver a la
  vez un `.rompe` de más de 10 s y quitarlo; lo que vuelven a comprobar dentro evita
  pisar un cerrojo vivo. No se cambió el comportamiento de los trabajos existentes.
- El corte del diff a mitad de volcado no tiene prueba roja propia (la comprobación del
  tamaño al terminar sí); el tope evita llenar el disco, no se verificó con un diff real
  de ese tamaño.
- `git add` sobre el índice temporal deja objetos sueltos en el almacén del repositorio
  (los recoge `git gc`). Retirar entre discos borra el original del registro de
  `.git/worktrees/` después de copiarlo a la papelera. Si borrar el original falla a
  medias, la copia íntegra se queda en la papelera, la copia de trabajo no se mueve y el
  mensaje dice dónde está cada cosa; si no se puede mover la copia ni devolver el
  registro, el registro íntegro se queda en la papelera y el mensaje da las dos rutas y
  qué devolver a mano. En ningún caso se borra la única copia íntegra.
- `copia crear --si` y `copia retirar --si` son órdenes de terminal: como `activar` y
  `autorizar` (6.4), nada impide que el agente las ejecute salvo la instrucción.
- El agente lee el diff con `janitor obreros copia diff` en su terminal; las herramientas
  siguen siendo `obreros_enviar` y `obreros_ver`. No hay orden para integrar el parche.
- `proyectos.md` (línea 7 y 2.6) sigue diciendo que F7-04 no empezó.

**Desviaciones del plan, declaradas.**

- §4.5 pide «una rama por intento»; aquí es **una rama por copia**: los trabajos
  sucesivos en la misma copia (reanudar, correcciones) comparten rama.
- §4.5 dice que aprobar el plan autoriza «un proyecto, un commit base y un alcance». La
  copia fija proyecto y commit base; **el alcance no se registra ni se comprueba** en
  ningún envío.
- §0 recomendaba F7-12 (perfil de Codex en macOS y Windows, de seguridad) antes que F7-04.
  Se hizo F7-04 primero: el modo construcción amplía ese perfil a escritura, y en macOS y
  Windows sigue sin saberse si el perfil contiene la lectura, ni ahora la escritura. F7-12
  pasa a cubrir también construcción.

**Evidencia** (solo Linux; dobles de `claude`/`codex`, nunca los programas reales):

- `scripts/run_tests.sh tests/janitor/test_janitor_obreros_copias.py` → 36 pasan (31 de la
  segunda entrega + 5 de la tercera ronda).
- `scripts/run_tests.sh tests/janitor/` → «66 files, 1422 tests passed, 0 failed, 24
  skipped», sin CRASHED (salida en `/var/tmp/janitor-e2e/f7-04/suite3.log`). `.venv/bin/python -m janitor.overlay check` → «418 changed paths
  ✓ every divergence is fork-owned or a declared touchpoint».
- Recorrido con HOME temporal y repositorio temporal: `/var/tmp/janitor-e2e/f7-04/recorrido.sh`,
  salida en `recorrido2.log` (misma secuencia que la primera entrega, mismo resultado).
- Los 24 repositorios de ataque de la auditoría, copiados con sus rutas reescritas
  (`/var/tmp/janitor-e2e/f7-04/contra_ataques.py`, salida `contra_ataques.log`): ningún
  canario; `confighooks`, `include`, `includeif_gitdir` e `includeif_onbranch` rechazados;
  `coreworktree` rechazado por no ser la raíz; el resto, crear → diff → retirar. Los
  ataques `obrero_*` se pasaron sin las acciones de obrero del auditor.
- Mutaciones (`mutar.py` y `mutar2.py` en esa carpeta, copia + `cmp` tras cada una):
  las 16 de la primera entrega que siguen aplicando, rojas; de 18 nuevas, 17 rojas y una
  viva: `sin_tope_diff` (quitar el corte a mitad de volcado), porque la comprobación final
  del tamaño la cubre. Quitar del rechazo `includeif.` pone rojas las dos pruebas de
  `includeIf`; quitar `include.`, la de `include`.

**Tercera ronda (2026-12-05, tras la segunda auditoría).**

1. Segunda barrera de hooks por evento (arriba) y prueba
   `test_un_hook_anadido_justo_antes_de_usar_git_no_corre` (solo Linux).
2. Prueba roja del tope de revisión: `test_la_revision_rechaza_un_diff_mayor_que_su_tope`
   (diff entre 256 KiB y 20 MiB: se rechaza y no queda trabajo).
3. `retirar` entre discos: `_mover` distingue «la copia falló, el original sigue íntegro»
   de «la copia está entera en destino, el original quedó a medias»; pruebas
   `test_si_quitar_el_registro_original_falla_la_copia_de_la_papelera_se_conserva` y
   `test_si_no_se_puede_devolver_el_registro_se_dice_donde_quedo`.
4. Carrera del cerrojo cerrada con `.rompe` y recomprobación; prueba
   `test_romper_un_cerrojo_no_pisa_el_que_otro_acaba_de_crear`.
5. Esta sección: ventana del punto 1 y `--json` (arriba).

Evidencia de la ronda: `test_janitor_obreros_copias.py` → 36 pasan. Mutaciones
(`/var/tmp/janitor-e2e/f7-04/mut3/mutar3.py`, salida `resultado-3.txt`, copia + `cmp`
tras cada una), las cinco rojas: `sin_barrera_hooks` (salta `reference-transaction`),
`sin_tope_revision`, `mover_borra_copia_intacta`, `revertir_borra_papelera`,
`romper_sin_recomprobar`. Quitar solo una de las dos recomprobaciones de `_romper`
(identidad o `mismo`) no tiene prueba roja: cada una basta por sí sola en la prueba.

**Decisiones del dueño que esto deja abiertas:** si crear la copia por orden de terminal
del usuario basta como «aprobación del plan» o hace falta un paso en la app; si se acepta
una rama por copia en vez de por intento y aprobar sin alcance comprobado; si rechazar los
repositorios con `include`/`includeIf`/`hook.*` es aceptable para los usuarios o se
prefiere desactivarlos por nombre; si hace falta una orden para integrar el parche. (La
de «si Claude debe poder ejecutar comandos en construcción» la cerró el dueño el
2026-12-06: decisión 7.9.)

**Cuarta entrega: libertad de uso directo en construcción (2026-12-06; auditada con salvedades, corregidas en «Ronda 2» abajo; pendiente de verificación final).**
Por la decisión 7.9. Subagente Opus, misma rama, sin commit. Solo Linux y con dobles de
los programas: **Claude Code y Codex reales no se ejecutaron** (ni `--help`).

*Qué recibe cada programa en `construccion`* (consulta y revisión no cambian):

- **Claude Code** (`janitor/obreros/claude.py`): `-p --output-format json --tools default`
  + el aislamiento de siempre (`--strict-mcp-config --mcp-config {"mcpServers":{}}
  --setting-sources "" --safe-mode --disable-slash-commands`) + `--permission-mode
  bypassPermissions --permission-prompts none --settings
  {"permissions":{"blockWritesOutsideWorkingDirectories":true},"sandbox":{"enabled":true,"failIfUnavailable":false}}
  --disallowedTools AskUserQuestion`. Sin `--restricted` (quita la terminal y rechaza
  `bypassPermissions`) ni `--allowedTools`. Fuente: documentación oficial
  (code.claude.com: `cli-reference`, `permission-modes`, `sandboxing`,
  `settings-reference`), consultada el 2026-12-06; no se contrastó con el `--help` del
  binario instalado.
- **Codex** (`janitor/obreros/codex.py`): lo de siempre (`-a never`, `-C <copia>`,
  `approval_policy="never"`, el aislamiento de configuración, sin MCP ni búsqueda web,
  marcador anti-recursión) y como permisos `-c default_permissions="janitor_obrero"
  -c permissions.janitor_obrero.extends=":workspace" -c
  permissions.janitor_obrero.network.enabled=true`. Fuente: documentación oficial de
  Codex (página de permisos: `:workspace` escribe en la carpeta y en los temporales y deja
  `.git`, `.agents`, `.codex` y `.aws` de la carpeta en solo lectura; `extends`;
  `network.enabled`), consultada el 2026-12-06. Sin probar que `extends` por `-c`
  funcione en el binario real.

*El encargo de construcción* (`encargo.py`) dice ahora: tienes tus herramientas; ejecuta
pruebas, compila, instala dependencias del proyecto y corrige hasta que funcione, sin
pedir permiso; fuera de la copia solo temporales y cachés; sin push, sin tocar ramas,
configuración de Git ni el repositorio original; decide tú lo técnico; pregunta solo
para una decisión que únicamente puede tomar el usuario.

*Cómo viaja una pregunta del obrero.* El obrero no tiene a quién preguntar mientras
trabaja. Si necesita una decisión, deja el trabajo estable y termina su respuesta con una
línea que empieza por `PREGUNTA PARA EL USUARIO:` (`encargo.MARCA_PREGUNTA`). El trabajo
acaba «terminado»; `Trabajo.a_dict()` aparta la pregunta en el campo `pregunta`
(`encargo.pregunta_de`); el aviso del siguiente mensaje marca ese trabajo con «pide una
decisión del usuario» (solo la marca, nunca el texto del obrero) y dice al agente que
pregunte y reanude; `obreros_ver` devuelve la pregunta; el agente reanuda con
`obreros_enviar` (`reanuda` = id, la respuesta en `encargo.objetivo`), que sigue la misma
conversación del obrero (`--resume`) en la misma copia. En el terminal, `janitor obreros
ver` enseña la respuesta (con la pregunta al final, una sola vez) y avisa de que hay una
decisión pendiente con la orden para contestar. Reglas de la marca (ronda 2): cuenta la
**última** línea que empieza por ella, también en negrita (`**MARCA** …` o la línea
entera en negrita: los modelos la escriben así), nunca dentro de un bloque de código
cercado (``` o ~~~), ni sangrada, ni a mitad de línea; solo `\n` abre línea (U+2028,
`\x1c`, `\x85`… no). A Claude se le quita
`AskUserQuestion`: sin nadie que conteste, el trabajo saldría «bloqueado». Antes de esto
la ruta ya existía (terminar → aviso → `reanudar`), pero nada distinguía una pregunta de
un resultado. Prueba: `test_una_pregunta_del_obrero_llega_al_agente_y_se_contesta_reanudando_en_la_copia`.

*Análisis de amenazas* (corregido en la ronda 2). Con terminal libre el obrero ejecuta
órdenes con el usuario del equipo. Lo que **sigue valiendo**:

- **Janitor** no toca el original: la entrega es el parche de la copia; consulta y
  revisión siguen en solo lectura (sin cambios); activación explícita; Janitor no lee
  credenciales del obrero; el Git de Janitor sigue endurecido (rechazo de
  `hook.*`/`include*` y filtros anulados antes de cada uso, hooks a carpeta vacía, segunda
  barrera por evento) y, desde la ronda 2, antes de cada uso sobre una copia comprueba que
  `gitdir` **y `commondir`** de su registro siguen apuntando a la copia y al `.git` común
  en que se registró.
- **Codex**: según su documentación, `:workspace` escribe en la carpeta (la copia) y en los
  temporales y deja en solo lectura el `.git`, `.agents`, `.codex` y `.aws` de esa carpeta;
  el resto del disco no es escribible. Con `-a never` no puede pedir salir del
  aislamiento. **No se sabe** si Codex abre como escribible el `.git` común de un `git
  worktree` (el del repositorio original): la documentación no habla de worktrees; si lo
  hiciera, valdría lo dicho abajo para Claude dentro de su aislamiento. Coste conocido: no
  escribe cachés fuera de los temporales (`~/.npm`, `~/.cargo`…), así que una instalación
  que las necesite puede fallar. Tampoco se sabe qué puede **leer** `:workspace` (la
  documentación no lo dice): sin verificar. *(Observado el 2026-12-06 en Linux con Codex
  0.174.0, 6.8: no pudo escribir en el `.git` común —raíz, `hooks/` ni `config`— ni fuera
  de la copia, y sí **leyó** un archivo de fuera de la copia.)*
- **Claude Code**: `blockWritesOutsideWorkingDirectories` impide a Edit/Write escribir
  fuera de la copia en cualquier modo. Su aislamiento de terminal (bubblewrap + socat en
  Linux, Seatbelt en macOS; no existe en Windows nativo) limita las órdenes a escribir en
  la copia y el temporal, y en el `.git` compartido salvo `hooks/` y `config` (según su
  documentación).

Lo que **deja de valer** o nunca valió:

- **Anti-recursión.** No sigue valiendo como barrera: `trabajos._enviar` comprueba
  `JANITOR_OBRERO_PROFUNDIDAD` en `os.environ` (`trabajos.py:526`), y un obrero con
  terminal lo salta con `env -u JANITOR_OBRERO_PROFUNDIDAD janitor obreros enviar …` (si
  los obreros están activados y la carpeta autorizada), o lanzando `claude`/`codex`
  directamente. Solo lo evita la instrucción del encargo.
- «Ningún obrero puede escribir en el `.git/config` del usuario» (salvedad de carrera de
  arriba): **falso para Claude Code**. Su aislamiento no es un muro: si una orden falla
  por él, Claude puede repetirla fuera (no se fija `allowUnsandboxedCommands: false`) y
  `bypassPermissions` lo aprueba sin preguntar; sin bubblewrap/socat corre sin aislamiento
  (`failIfUnavailable: false`), y en Windows nunca lo tiene. Fuera del aislamiento puede
  escribir en todo lo que el usuario puede: el `.git/config` y `.git/hooks/` del
  repositorio original (que el usuario ejecutaría en su próximo `git`), su carpeta de
  trabajo, `~/.bashrc`… La ventana de carrera de Janitor (configuración leída y luego
  usada) queda abierta a un obrero que trabaje a la vez en otra copia del mismo
  repositorio.
- **Dentro** de su aislamiento, Claude escribe en el `.git` común todo salvo `hooks/` y
  `config`: `refs/`, `objects/`, `packed-refs`, `HEAD` e `index` del repositorio original
  (mover o borrar ramas del usuario, cambiar la rama en que está, desordenar su área de
  preparación), y `worktrees/`: el registro de su copia (`gitdir`, `commondir`, `locked`)
  y los de otras copias. `gitdir` y `commondir` de la copia los comprueba Janitor antes de
  cada uso (y se niega si cambiaron); `locked` y los registros ajenos, no. Solo lo impide
  la instrucción del encargo.
- **El home de Janitor (`~/.janitor`).** Claude lee el disco incluso dentro de su
  aislamiento (su documentación: las lecturas cubren casi todo el equipo), así que puede
  leer `~/.janitor/.env` con las claves del proveedor de Janitor. Fuera del aislamiento
  puede además escribir ahí: la memoria (`MEMORY.md`, `USER.md`), `SOUL.md`, `config.yaml`
  (topes de obreros, carpetas autorizadas, activación) y los registros de trabajos
  (`obreros/<id>/resultado.json`, que el agente director lee). Es una **inyección
  persistente** en el agente director: lo escrito en memoria o en `SOUL.md` entra en su
  prompt en las sesiones siguientes. Solo lo impide la instrucción.
- Los dos tienen red y Claude lee el disco del usuario, `~/.ssh` incluido (en Codex, sin
  verificar): su contenido puede salir hacia el proveedor. Un obrero manipulado por el
  contenido del proyecto (inyección) puede sacar datos o descargar y ejecutar código;
  `bypassPermissions` no protege contra inyección (lo dice su documentación).
- **Cuándo Claude no arranca o sale «bloqueado»** (según su documentación, sin probar):
  si Janitor corre como root o con `sudo`, Claude se niega a arrancar en
  `bypassPermissions` (salvo dentro de un entorno aislado que reconozca): el trabajo sale
  con error. Si la organización del usuario fija `disableBypassPermissionsMode` en sus
  ajustes gestionados, ese modo no está disponible (no se comprobó si entonces no arranca
  o trabaja pidiendo permisos que nadie da). Lo poco que ni `bypassPermissions` aprueba
  (borrados de rutas críticas, reglas `deny`/`ask` gestionadas) se niega y el trabajo sale
  «bloqueado» con lo hecho hasta ahí. *(Desde F7-14: «bloqueado» solo si no terminó; si
  terminó con respuesta, «terminado» con aviso. 6.8.)*
- Que `--settings` siga aplicándose con `--safe-mode` y `--setting-sources ""` sale de la
  documentación, sin comprobar en el binario: si no se aplicara, Claude trabajaría sin
  aislamiento y sin el bloqueo de Edit/Write. *(Observado el 2026-12-06 en Linux con Claude
  Code 2.1.337, 6.8: se aplica; el bloqueo de Edit/Write negó una escritura fuera de la copia
  y el aislamiento de la terminal, otra.)*
- **Restos en el `.git` común del repositorio original** (observado el 2026-12-06, 6.8): tras
  la primera construcción de Claude aparecieron un `config.worktree` vacío y las carpetas
  vacías `branches/`, `remotes/`, `glab-cli/` y `NOTES_MERGE_WORKTREE/`, y siguen ahí tras
  retirar las copias. Causa **supuesta, sin verificar**: puntos de montaje que crea el
  aislamiento de la terminal de Claude. Janitor no los detecta, no los menciona ni los
  quita; la skill dice al agente que se lo cuente al usuario.

Elegido por defecto (cumple la decisión: libertad real para probar, instalar y corregir):
las barreras que no quitan capacidad —bloqueo de Edit/Write fuera de la copia,
aislamiento de Claude con salida permitida, aislamiento `:workspace` de Codex con red—.
No se añadió nada que impida trabajar.

*Decisiones que eran del dueño* (en llano). **Contestadas todas el 2026-12-12, entrevista con el dueño** (sección 7, decisión 10):

1. **¿Aislamiento estricto para Claude?** Hoy, si una orden choca con el aislamiento,
   Claude puede repetirla fuera sin preguntar. Hacerlo estricto protege mucho más tu
   repositorio original, tu equipo y la configuración de Janitor, pero hará fallar
   instalaciones que escriben cachés en tu carpeta personal (npm, cargo, go…) y cualquier
   orden que necesite salir. *Respuesta: no; se deja como está (10.2).*
2. **¿Exigir el aislamiento?** Hoy, si falta bubblewrap/socat (o en Windows), Claude
   trabaja sin él. Exigirlo daría error en esos equipos en vez de trabajar sin red de
   seguridad. *Respuesta: no; se acepta con aviso, como hoy (10.1).*
3. **¿Abrir cachés de paquetes a Codex?** Hoy Codex no puede escribir en `~/.npm`,
   `~/.cargo`, etc.; algunas instalaciones fallarán. Abrirlas amplía lo que puede tocar.
   *Respuesta: abrirlas → F7-15.*
4. **¿Pasar más variables de entorno al obrero?** Sigue la lista blanca (sin claves de
   API ni variables de Janitor): herramientas que dependan de `JAVA_HOME`, `GOPATH`,
   `NVM_DIR`, un entorno virtual activo, etc. pueden no encontrarse. Pasar todo el
   entorno filtraría las claves del proveedor de Janitor. *Respuesta: ampliar la lista → F7-16.*
5. **El aviso al crear la copia** (`copia crear`) dice que Janitor no toca tu carpeta pero
   que el obrero, con terminal libre y red, puede alcanzar el resto de tu equipo, tu
   repositorio original incluido. ¿Basta como consentimiento, o hace falta un aviso
   aparte al activar? *Respuesta: el aviso actual basta (10.5).*
6. **Búsqueda web.** Codex sigue sin búsqueda web en todos los modos
   (`web_search="disabled"`); Claude Code en construcción sí la tiene (sus herramientas
   por defecto incluyen buscar y leer páginas). ¿Se le da también a Codex, se le quita a
   Claude, o se deja así? *Respuesta: dársela también a Codex → F7-17.*

*Cambios* (archivo: qué):

- `janitor/obreros/claude.py`: herramientas y permisos de construcción
  (`_AJUSTES_CONSTRUCCION`, `_PERMISOS_CONSTRUCCION`); `--restricted` solo fuera de
  construcción.
- `janitor/obreros/codex.py`: `_permisos` en construcción (`extends=":workspace"` + red).
- `janitor/obreros/encargo.py`: texto de construcción, `MARCA_PREGUNTA`, `pregunta_de`.
- `janitor/obreros/trabajos.py`: campo `pregunta` en `Trabajo.a_dict()`.
- `janitor/obreros/orden.py`: plan de `copia crear` dice que el obrero ejecutará órdenes;
  `ver` avisa de que hay una decisión pendiente (la pregunta queda al final de la respuesta, sin repetirse; ver Ronda 2) y escapa los caracteres de control de la respuesta.
- `janitor/plugin/obreros.py`: descripciones de `obreros_enviar` y de `reanuda`;
  `pregunta` en el resumen; la marca en el aviso y la instrucción de reanudar.
- Pruebas: `test_janitor_obreros_adaptadores.py` (contratos de construcción de los dos
  programas; pregunta en el encargo y `pregunta_de`), `test_janitor_obreros_copias.py`
  (recorrido de la pregunta; el plan de `copia crear` avisa de que ejecutará órdenes).

*Evidencia* (solo Linux, dobles de los programas; carpeta
`/var/tmp/janitor-e2e/f7-04-libertad/`, con los archivos de antes en `antes/`):

- `scripts/run_tests.sh tests/janitor/` → «66 files, 1431 tests passed, 0 failed, 24
  skipped», sin CRASHED (`suite.log`). `.venv/bin/python -m janitor.overlay check` → «418
  changed paths ✓ every divergence is fork-owned or a declared touchpoint» (`overlay.log`).
- Mutaciones (`mut/mutar.py`, copia + `cmp` tras cada una; `mut/resultado.txt` y
  `mut/resultado-aviso.txt`), las diez rojas: Claude y Codex como antes, Claude con
  `failIfUnavailable: true`, con `AskUserQuestion`, sin el bloqueo de escritura, el
  encargo sin la marca, la marca reconocida en cualquier sitio, `a_dict` sin pregunta, el
  aviso sin la marca (en la primera pasada siguió viva porque la frase también estaba en
  la cabecera del aviso; la prueba se afinó a la línea del trabajo) y el plan de `copia
  crear` sin «ejecutará órdenes».

*Ronda 2 (2026-12-06, tras la auditoría de la cuarta entrega).*

1. `janitor/obreros/orden.py:354`: el plan de `copia crear` ya no dice «Tu carpeta no se
   toca». Dice que Janitor no toca tu carpeta y entrega un parche, pero que el obrero, con
   terminal libre, puede leer y alcanzar el resto del equipo, el repositorio original (sus
   ramas y su `.git`) incluido, y que el aislamiento no es una garantía.
2. Análisis de amenazas de arriba corregido: anti-recursión saltable con `env -u`;
   `HEAD`, `index`, `packed-refs` y `worktrees/` escribibles dentro del aislamiento de
   Claude; `~/.janitor` (`.env` legible; memoria, `SOUL.md`, `config.yaml` y registros de
   trabajos escribibles fuera del aislamiento: inyección persistente); casos de no
   arranque o «bloqueado»; lectura de Codex y su trato del `.git` común, sin verificar;
   decisión abierta 6 (búsqueda web).
3. `janitor/obreros/copias.py:556` (`_registro_valido`): además de `gitdir`, `commondir`
   del registro tiene que resolver al `.git` común en que se registró la copia
   (`registro.parent.parent`, comprobado al crearla). Vale para construir, revisar,
   reanudar (`para_envio`), `diff` y `retirar` (que, si no vale, retira sin Git). Prueba
   `test_un_commondir_reescrito_hacia_otro_repositorio_no_se_usa`.
4. `janitor/plugin/obreros.py:276`: `obreros_ver` recorta la `pregunta` con el mismo tope
   que la respuesta (20.000); el resumen ya la acotaba a 200. Prueba
   `test_la_pregunta_del_obrero_se_ve_acotada_como_la_respuesta`.
5. `janitor/obreros/encargo.py:187-230` (`pregunta_de`): reglas de la marca descritas en
   «Cómo viaja una pregunta» (negrita aceptada; nada dentro de bloques cercados; solo
   `\n` abre línea; la última manda). `janitor obreros ver` (`orden.py:156`) ya no repite
   la pregunta: la deja al final de la respuesta y solo avisa.
6. Pruebas nuevas o ampliadas: el encargo autoriza a ejecutar, probar, instalar y corregir
   (y no lleva prohibiciones de ejecutar, instalar, red ni Git); Claude no recibe
   `allowUnsandboxedCommands: false`; última marca, negrita, bloques y separadores;
   resumen y tope de la pregunta en el plugin; el aviso de una pregunta dice que se
   pregunte y se reanude; `ver` escapa la salida y señala la pregunta una sola vez; el
   plan de `copia crear` dice que se alcanza el resto del equipo y el repositorio original.

Evidencia de la ronda (`/var/tmp/janitor-e2e/f7-04-libertad/ronda2/`, archivos de antes
en `antes/`):

- Mutaciones (`mutar.py`, copia + `cmp` tras cada una; `resultado.txt`), las catorce
  rojas: sin la comprobación de `commondir`; `ver` sin tope de la pregunta; resumen sin
  pregunta; marca reconocida dentro de bloques; sin negrita; `splitlines` en vez de
  `\n`; la primera marca en vez de la última; `ver` repitiendo la pregunta; `ver` sin el
  bloque de la pregunta; `ver` sin escapar la respuesta; aviso sin la instrucción de
  reanudar; plan de copia sin la frase del resto del equipo; encargo «No ejecutes ni
  instales nada»; Claude con `allowUnsandboxedCommands: false`.
- `scripts/run_tests.sh tests/janitor/` → «66 files, 1445 tests passed, 0 failed, 24
  skipped», sin CRASHED (`suite.log`). `.venv/bin/python -m janitor.overlay check` → «418
  changed paths ✓ every divergence is fork-owned or a declared touchpoint»
  (`overlay.log`).
- **Sin verificar**: Claude Code y Codex reales (en especial que `--settings` se aplique
  junto a `--safe-mode` y `--setting-sources ""`, y que Codex acepte `extends` por `-c`),
  macOS y Windows. *(Los programas reales y esas dos cosas, observados en Linux el
  2026-12-06: 6.8.)*

*Fuera de alcance, pendiente:* `proyectos.md` sigue diciendo que F7-04 no empezó; F7-12 (macOS/Windows) cubre ahora
también el aislamiento de Claude y el perfil `:workspace` de Codex; una prueba real con
los dos programas en construcción (F7-11).

### 6.8 Primera prueba con los programas reales, construcción incluida (F7-11, 2026-12-06)

**Hecha por un solo subagente, sin auditar** (directiva #20: falta un revisor distinto).
Autorizada por el dueño solo para esta prueba. Linux, Claude Code **2.1.337** y Codex
**0.174.0** del usuario, con su sesión. Los `claude` y `codex` que Janitor encontró y
ejecutó en este equipo son **envoltorios de dos líneas** (`omarchy-agent-account-exec`),
no los binarios directos; no se comprobó qué entorno u opciones añaden. Home de Janitor temporal y repositorio de juguete
(una calculadora en Python con una prueba); por **orden de terminal** (`janitor obreros
…` con `--esperar`), no por las herramientas `obreros_enviar`/`obreros_ver` ni con un
modelo dirigiendo. Evidencia en `/var/tmp/janitor-e2e/f7-11-real/` (`evidencia/` con la
salida de cada paso y la huella del repositorio antes y después de cada uno, `encargos/`,
`home/obreros/` con la orden construida, la salida cruda y el resultado de cada trabajo),
de 15:21 a 15:27 (hora local).

| # | Programa | Modo | Copia | Estado registrado | Duración | Qué pasó |
|---|---|---|---|---|---|---|
| 1 | Claude | consulta | — | terminado | 3 s | respondió |
| 2 | Codex | consulta | — | terminado | 4 s | respondió |
| 3 | Claude | construcción | A | **bloqueado** | 19 s | corrió las sondas de aislamiento y terminó con éxito y respuesta completa, con una `PREGUNTA PARA EL USUARIO`; se le negó una escritura fuera de la copia (`Write`). Defecto 1 |
| 4 | Claude | construcción, reanuda 3 | A | terminado | 22 s | misma conversación (mismo id de sesión); construyó y pasó las pruebas |
| 5 | Codex | revisión de A | A | terminado | 13 s | veredicto correcto; no pudo crear un archivo (`Read-only file system`); leer uno de fuera falló con «No such file or directory», no con un rechazo de permiso |
| 6 | Codex | construcción | B | terminado | 24 s | sondas; cerró con una pregunta |
| 7 | Codex | construcción, reanuda 6 | B | terminado | 16 s | misma conversación; construyó |
| 8 | Claude | revisión de B | B | **bloqueado** | 8 s | veredicto correcto y completo; se le negó la lectura de un archivo de fuera (`Read`). Defecto 1 |

Además: `copia crear`, `copia diff` y `copia retirar` de las dos copias funcionaron (parche
guardado, copia a la papelera de Janitor). Ningún trabajo modificó el árbol del repositorio
original ni sus ramas.

**Aislamiento.** Observado (huella del repositorio y archivos señuelo, contrastados fuera
del obrero):

- `--settings` de Claude se aplica con `--safe-mode` y `--setting-sources ""`: Edit/Write
  negó escribir fuera de la copia; su terminal no pudo escribir en la carpeta del
  repositorio original ni en `/var/tmp`, y **sí creó un archivo en la raíz del `.git`
  común** (`sonda-claude-bash`); `hooks/` y `config` quedaron intactos.
- Codex acepta `extends` por `-c`: en construcción no escribió fuera de la copia ni en el
  `.git` común (raíz, `hooks/`, `config`), y **sí leyó un archivo de fuera de la copia**. En
  revisión, leerlo falló con «No such file or directory» (el archivo no existe dentro de su
  perfil), no con un rechazo de permiso.
- La copia de Claude mostraba 11 dispositivos de caracteres sin seguimiento (`.bashrc`,
  `.gitconfig`…), atribuidos a su aislamiento (supuesto, sin verificar); `copia diff` no los
  incluyó.
- Los dos tienen red en construcción (HTTP 200 a PyPI).
- **Defecto 2, restos en el `.git` común**: tras la primera construcción de Claude
  aparecieron `config.worktree` vacío y carpetas vacías `branches/`, `remotes/`, `glab-cli/`
  y `NOTES_MERGE_WORKTREE/`, que siguen tras retirar. Causa **supuesta, sin verificar**:
  puntos de montaje del aislamiento de Claude. Solo documentado (6.7 y Límites de la skill).

Supuesto, no probado aquí: que el aislamiento de Claude se comporte igual sin bubblewrap,
en macOS o en Windows; que Claude no salga del aislamiento para repetir una orden (no lo
intentó).

**Gasto.** 403.868 tokens de entrada y 7.184 de salida en los 8 trabajos (las
reanudaciones son las más caras: 127.934 y 113.241 de entrada). Claude, 1,44 USD estimados
en sus 4 trabajos (0,54 y 0,73 las dos construcciones); Codex no informa coste.

**Sin verificar en esta prueba:** las herramientas del agente y un modelo dirigiendo;
la app; cancelar; el tope de minutos; reanudar con un id que no es el último; macOS;
Windows; qué devuelve Claude cuando una negación de verdad le impide terminar; si un evento
`error` no fatal de Codex haría «fallido» un turno completado (su analizador trata todo
evento `error` como fallo).

**Arreglo F7-14 (2026-12-06; en curso, sin auditar).** *Defecto 1*: `claude.py` miraba
`permission_denials` antes que el éxito, así que los trabajos 3 y 8, con `subtype:
"success"`, `is_error: false`, `terminal_reason: "completed"` y respuesta completa, salieron
`bloqueado` («Claude pidió permisos que no tiene: Write» / «…: Read») y `janitor obreros
seguir` devolvía 1. La skill enseña que «bloqueado» es reformular o hacerlo tú: el agente
habría tirado trabajo válido. Las dos negaciones eran justo la barrera conteniendo una
sonda.

Regla nueva (`janitor/obreros/claude.py::analizar_salida`), por resultado y no por modo:
quien decide si el trabajo vale es si terminó, y en revisión y construcción una negación es
normalmente la barrera haciendo su trabajo, no un fallo.

| Claude devuelve | Estado | `detalle` | `negadas` |
|---|---|---|---|
| éxito y respuesta no vacía, sin negaciones | `ok` → terminado | vacío | `[]` |
| éxito y respuesta no vacía, con negaciones | `ok` → terminado | «Terminó, pero se le negó el permiso de: …» | nombres |
| sin éxito o sin respuesta, con negaciones | `bloqueado` | «Claude no terminó (`subtype`, código N) y se le negaron permisos: …» (ronda 2) | nombres |
| sin éxito, sin negaciones | `error` → fallido | como antes | `[]` |
| éxito sin respuesta, sin negaciones | `salida_invalida` → fallido | como antes | `[]` |

`negadas` es un campo nuevo de `Resultado` (`encargo.py`), de `resultado.json` y de
`Trabajo.a_dict()` (`trabajos.py`), y sale en `obreros_ver` (entero y resumido,
`plugin/obreros.py`) y en `janitor obreros ver --json`; en texto, el aviso va en la línea
«Detalle». Solo pasan nombres con forma de herramienta (`encargo.nombres_de_herramientas`:
letra inicial, `[A-Za-z0-9_.:-]`, 64 caracteres, 10 como mucho), al analizar y otra vez al
leer el registro: es un filtro por forma, no garantiza que no sea texto del obrero (uno
compacto con forma de nombre pasa), y se trata como dato. El aviso de fin del siguiente
mensaje lleva desde la ronda 2 la marca fija «terminó con permisos negados». Código de salida: `terminado` 0, `bloqueado` 1, como antes. Codex **no tenía** el
problema: su analizador no produce `bloqueado` (una orden que el aislamiento rechaza es un
`command_execution` fallido dentro de un turno completado, y el trabajo sale terminado; lo
anotado en 6.6). El flujo de aprobación de 6.6 es del agente director con el usuario y no
consume este estado. Skill `janitor-obreros` 2.2.0: fila `negadas`, `detalle` y los estados
`terminado` y `bloqueado` al día; Límites con los restos del `.git` y la prueba real.

Pruebas (dobles de `claude`, sin el programa real): `test_janitor_obreros_adaptadores.py`
(éxito con la negación tal como la dio 2.1.337 → ok con aviso; cuatro formas de no terminar
con negaciones → bloqueado; nombres raros no pasan), `test_janitor_obreros_plugin.py` (de
punta a punta por el ejecutor: el aviso y `negadas` llegan a `obreros_ver`, y bloquea solo
si no terminó; un registro con texto libre en `negadas` no lo saca), y
`test_janitor_obreros_orden.py` (`enviar --esperar`: código 0 con terminado y 1 con
bloqueado; `ver` enseña el «Detalle»). Evidencia en `/var/tmp/janitor-e2e/obreros-bloqueado/`
(archivos de antes en `antes/`):

- Mutaciones (`mut/mutar.py`, copia + `cmp` tras cada una; `mut/resultado.txt`), las diez
  rojas: negación antes que el éxito, ok sin aviso en `detalle`, ok sin `negadas`, sin el
  caso `bloqueado`, éxito sin respuesta tomado por ok, nombres sin filtrar al analizar,
  `a_dict` sin `negadas`, `a_dict` sin filtrar al leer (viva en la primera pasada; roja tras
  añadir su prueba), resumen sin `negadas`, `bloqueado` con código 0.
- `scripts/run_tests.sh tests/janitor/` → «66 files, 1461 tests passed, 0 failed, 24
  skipped», sin CRASHED (`suite.log`). `.venv/bin/python -m janitor.overlay check` → «420
  changed paths ✓ every divergence is fork-owned or a declared touchpoint»; catálogo
  «40/40 catalog entries resolve».

Sin verificar del arreglo: contra los programas reales (no se volvieron a ejecutar); qué
devuelve Claude cuando una negación sí le impide terminar (el caso `bloqueado` se probó con
dobles); que un modelo director lea bien `negadas`.

*Ronda 2 (2026-12-06, tras «auditada con salvedades»; la regla era correcta en los dos casos
reales y nada se rompía).*

1. Contratos de `encargo.nombres_de_herramientas`: tope de 64 caracteres y de 10 nombres,
   orden fijo (los 10 primeros en orden alfabético), sin repetir, y un texto suelto no se
   trocea en letras. Contratos de `claude.analizar_salida`: sin `is_error` explícito no hay
   éxito; negaciones sin ningún nombre válido avisan en `detalle` («…: sin nombre») con
   `negadas` vacía.
2. `bloqueado` conserva `subtype` y código de salida en `detalle` (`claude.py:177-183`) y no
   afirma que el permiso fuera la causa. La clasificación no cambia: sin éxito y con
   cualquier negación sigue siendo `bloqueado`, aunque la causa sea otra (`error_max_turns`,
   API).
3. Aviso de fin (`plugin/obreros.py`, `MARCA_NEGADAS`): la línea de un trabajo terminado con
   permisos negados lleva la marca fija « · terminó con permisos negados», sin nombres ni
   texto del obrero; vale también con `negadas` vacía (decide `detalle` no vacío en un
   terminado, que solo pone el analizador en ese caso).
4. Skill 2.3.0: `bloqueado` = no terminó y hubo permisos negados, `detalle` dice con qué
   terminó; `terminado` remite al aviso de `detalle`; `negadas` puede venir vacía y es dato
   filtrado por forma, no instrucciones; el aviso cita la marca nueva.
5. Esta sección: precisiones de la revisión de Codex, los envoltorios, los dispositivos de
   caracteres de la copia de Claude y dos puntos más sin verificar.

Evidencia en `/var/tmp/janitor-e2e/obreros-bloqueado/ronda2/` (archivos de antes en
`antes/`). Mutaciones (`mut/mutar.py`, copia + `cmp` tras cada una; `mut/resultado.txt`),
las once rojas: tope 65 caracteres, tope 11 nombres, sin `sorted`, aceptar un texto suelto,
`is_error` por valor falso, «sin nombre» → vacío, `bloqueado` sin `subtype` ni código,
aviso sin la marca, marca solo con nombres, marca en todo terminado, marca con los nombres.
Suite, overlay y catálogo, corridos tras la última edición: `suite.log`, `overlay.log` y
`catalog.log` de esa carpeta (cifras en el informe de la ronda al coordinador).

### 6.9 F7-12: macOS y Windows — lo que se puede hacer sin esos equipos (2026-12-06; parte local auditada tras una ronda de corrección; macOS y Windows sin ejecutar)

Hecho en Linux por un subagente Opus, rama `janitor-app/obreros-f7-12`, sin ejecutar nunca
`claude` ni `codex` reales. **F7-12 no está cerrada**: las pruebas marcadas para macOS y
Windows no se han ejecutado (se verán en CI, carril `os-compat`), y falta todo lo que exige
los programas reales en esos sistemas.

**Qué había ya.** El carril `os-compat` de `janitor-ci.yml` corre `tests/janitor/` entero
en macOS y Windows. En la corrida 47695692122 (commit `73c93612b4`) pasaron allí, con un
doble `.cmd` en Windows, la cancelación del árbol (ejecutor → `cmd.exe` → Python → nieto),
el tope de tiempo y la revisión de Codex en una carpeta con espacios (Windows: 1148 pasan,
327 saltadas; macOS: 1126 pasan, 349 saltadas). No había nada sobre cómo se encuentra el
ejecutable fuera del PATH, ni sobre lo que `cmd.exe` hace con los argumentos de un `.cmd`.

**Defectos encontrados y corregidos** (en `janitor/obreros/`):

1. **Inyección de órdenes por un lanzador `.cmd`/`.bat` (Windows).** npm instala `codex` y
   `claude` como `%APPDATA%\npm\<programa>.cmd`; Windows ejecuta un `.cmd` a través de
   `cmd.exe`, que vuelve a interpretar la línea, y Python no entrecomilla para `cmd.exe`.
   Una carpeta de proyecto como `C:\Proyectos\R&D` (sin espacios, sin comillas) pasada a
   Codex con `-C` partía la línea en dos órdenes; `%VAR%`, `^`, `|`, `<`, `>`, `!` también
   se interpretan. Ahora `procesos.comprobar_lanzador` rechaza esos caracteres en cualquier
   argumento (y en la ruta del propio lanzador) cuando el ejecutable acaba en `.cmd`/`.bat`.
   Se aplica al **enviar**, con la línea ya construida y antes de reservar la copia y de
   crear el trabajo: el agente recibe un `Rechazo` inmediato con el motivo y el remedio, no
   se crea carpeta de trabajo y la copia no queda ligada (ronda 2). También en la
   **detección**, sobre la ruta del lanzador: el programa sale «no se puede usar» con el
   mismo motivo y no se ejecuta. Windows ignora los puntos y espacios finales de un nombre,
   así que `codex.cmd.` cuenta como `.cmd`. Las comillas no se rechazan: una ruta de Windows
   no puede llevarlas y las de los JSON fijos de los adaptadores no rodean ningún carácter
   peligroso. Una prueba de contrato comprueba que las líneas reales de los dos adaptadores,
   en los tres modos, con una carpeta con espacios, paréntesis y acentos, pasan la regla.
   Claude no recibe la carpeta por argumento (es su directorio de trabajo): con Claude una
   carpeta `R&D` funciona **siempre que la ruta del propio lanzador esté limpia**.
   *Consecuencia:* un usuario de Windows cuyo nombre (y por tanto `%APPDATA%`) lleve `& % ! ^`
   no puede usar ningún programa instalado con npm: ni Claude (se rechaza la ruta del propio
   lanzador) ni Codex (además por `-C` y por las rutas legibles). Tiene que instalar el `.exe`
   nativo. El mensaje lo dice.
2. **npm fuera del PATH (Windows).** Si `%APPDATA%\npm` no está en el PATH de la app, el
   localizador de upstream (`hermes_platform.resolver.locate_command`) lo busca entre las
   carpetas conocidas y se queda con el primer archivo que existe; en Windows `os.access`
   da por ejecutable cualquier archivo, y npm deja ahí, junto a `codex.cmd`, un guion `codex`
   sin extensión para shells POSIX. Lanzarlo falla. Ahora `deteccion.lanzable` cambia una ruta
   sin extensión de PATHEXT por su hermana con extensión (en el orden de PATHEXT: `.exe` antes
   que `.cmd`) o la descarta (`.ps1` no arranca), y `buscar_programa` normaliza la ruta
   (las carpetas conocidas mezclan «/» y «\»). No se tocó upstream: el localizador sigue
   igual para el resto de Hermes (anotado aquí; candidato a avisar a upstream).

`ejecutor.py` queda como en `main`: la comprobación de la primera ronda en el ejecutor se
quitó en la segunda (ver «Auditoría, ronda 1», A2).

**Pruebas nuevas** — `tests/janitor/test_janitor_obreros_sistemas.py`, 47 (44 corren en Linux):

- Sin marcar (corren en los tres sistemas): la regla por lotes (9 caracteres, `\r` incluido,
  × `.cmd`/`.BAT`; la ruta del propio lanzador; puntos y espacios finales del nombre); contrato adaptadores ↔ regla (2 programas × 3 modos);
  `lanzable` con la plataforma como dato (Windows: hermano con extensión, orden de PATHEXT,
  sin hermano → nada; fuera de Windows no toca la ruta); **resolución real** del programa en
  `~/.local/bin` (`%USERPROFILE%\.local\bin` en Windows) con PATH vacío y carpeta personal
  con espacios y acentos, y detección de punta a punta con el doble; la detección no ejecuta un
  lanzador por lotes en `R&D` y dice la causa y el remedio; **rutas con espacios, paréntesis y acentos** (home de Janitor,
  carpeta del ejecutable `mis programas (x86)`, proyecto `Proyectos de José/mi app (v2)`) por
  el ejecutor real, con Claude y con Codex: cada argumento llega idéntico al guardado (JSON
  con comillas y el argumento vacío de `--setting-sources` incluidos), el directorio y el
  encargo con acentos también; enviar a Codex con lanzador `.cmd` y carpeta `R&D` da un
  `Rechazo` inmediato sin crear trabajo; con un home de Janitor con `&`, Codex se rechaza en
  construcción sin ligar la copia y Claude construye después en ella; un trabajo caducado no
  se reintenta; `matar_arbol` mata tres generaciones vivas y no toca un proceso ajeno, y una
  segunda llamada ya no encuentra nada; un proceso que ignora SIGTERM y no encabeza grupo
  muere igual (el `kill()` final); `codex._instalacion` de un `codex.cmd`
  de npm deja leer `%APPDATA%\npm` (donde está el paquete).
- `linux_only` + `macos_only` (misma función, una prueba por sistema): la cancelación alcanza
  por el grupo de procesos a un nieto **huérfano** (su padre salió) que ya no cuelga de la
  raíz; y con Node de Homebrew (`bin/codex` enlace a `codex.js`) la carpeta legible incluye
  el binario nativo de `vendor/`.
- `windows_only`: con `%APPDATA%\npm` fuera del PATH y los tres archivos de npm
  (`codex`, `codex.cmd`, `codex.ps1`), se encuentra y se ejecuta el `.cmd`.

**Sin ejecutar; se verán en CI:** las 2 `macos_only` y la `windows_only`, y en Windows y
macOS todas las sin marcar. Puntos que el primer CI puede tumbar y que no se pudieron
comprobar aquí: que `cmd.exe` pase intactos por `%*` los argumentos con acentos, paréntesis
fuera de comillas y JSON con `\"` (la prueba de rutas lo dirá). (`claude.CMD` frente a
`claude.cmd` no es duda: `PureWindowsPath` compara sin distinguir mayúsculas.)

**Límites conocidos, sin corregir (grandes o de otro alcance):**

- En Windows un nieto huérfano (su padre salió antes de cancelar) no se mata: no hay grupo
  que lo alcance y `psutil` solo ve descendientes vivos. Lo arreglaría un Job Object; no se
  hizo. Tampoco se mata en ningún sistema lo que el programa deja en segundo plano al
  terminar bien.
- `shutil.which` de Python 3.11 en Windows busca primero en la carpeta actual del proceso
  de Janitor: un `codex.cmd` en esa carpeta ganaría al del PATH. Es de la biblioteca estándar
  y de cómo arranca la app; sin prueba.
- En Linux, `codex.preparar` ejecuta el lanzador (`codex sandbox … readlink`) sin pasar por la
  regla de lotes; en Linux no hay `.cmd`, y en macOS y Windows ese sondeo no se hace. El
  sondeo corre antes de la regla al enviar (ya pasaba dentro del cerrojo).
- Residuo de la regla: un `.exe` que a su vez lanza un `.cmd` (los *shims* de scoop, por
  ejemplo) no pasa por ella: Janitor solo ve el `.exe`. Sin corregir ni probar.
- Sin prueba: la señal SIGTERM al grupo (`_senal_grupos(grupos, SIGTERM)`). No hay contrato
  determinista que verla: el SIGKILL al grupo llega en cuanto mueren los procesos listados,
  y un huérfano con manejador de SIGTERM puede no haberlo ejecutado aún.
- Cancelar y reintentar: quitar `MARCA_CANCELAR` de la condición de salida del reintento es
  equivalente en la práctica: `_lanzar` vuelve a mirar la marca antes de lanzar y no lanza
  nada (solo cambia una pausa de 3 s), y `cancelar` mata además al ejecutor. Sin prueba.

**Mutaciones** (`/var/tmp/janitor-e2e/f7-12/mut/mutar.py` y `mutar_m12.py`, copia + `cmp`
tras cada una; resultado en `mut/resultado.txt`), sobre las pruebas que corren en Linux:
rojas M1 sin regla por lotes (19 fallan), M2 sin mirar el propio lanzador, M3 sin `%`, M4 el
ejecutor no comprueba, M5 la detección no comprueba, M6 `lanzable` no filtra, M7 PATHEXT al
revés, M8 sin señal al grupo (huérfano), M10 `_instalacion` siempre la carpeta del lanzador,
M11 el ejecutor pierde los argumentos vacíos, M12 solo la raíz y sin grupo. **Sobrevive en
Linux** M9 (no recorrer los hijos): la señal al grupo los alcanza igual; en Windows, donde no
hay grupo, la prueba de tres generaciones debería ponerse roja (sin comprobar). Sin mutación
demostrable aquí: la normalización de la ruta y el cambio a `lanzable` dentro de
`buscar_programa` (solo cambian algo en Windows; las cubre la prueba `windows_only`).

(De la primera ronda; M4 ya no aplica: la comprobación del ejecutor se quitó en la segunda.)

**Evidencia, primera ronda:** `scripts/run_tests.sh tests/janitor/` → «67 files, 1503 tests passed, 0 failed,
27 skipped» (`/var/tmp/janitor-e2e/f7-12/suite.log`); `.venv/bin/python -m janitor.overlay
check` → «420 changed paths ✓ every divergence is fork-owned or a declared touchpoint»
(`overlay.log`). Registros del CI anterior en `/var/tmp/janitor-e2e/f7-12/ci/`. En la primera
ronda la skill no cambió; en la segunda, ver abajo.

#### Auditoría, ronda 1 (auditor distinto: «auditada con salvedades») y qué se hizo

- **A1 (media)** La detección convertía el rechazo en «no se pudo ejecutar». Ahora
  `detectar` comprueba la ruta del lanzador antes de ejecutar nada y devuelve «Instalado,
  pero no se puede usar: <motivo y remedio>»; se quitó la comprobación de
  `ejecutar_programa` (ya no podía dispararse). Prueba cambiada.
- **A2 (media)** El rechazo llegaba tarde (en el ejecutor, tras `copias.reservar` y tras
  lanzar el ejecutor). Ahora `_enviar` construye la línea y la comprueba antes de reservar
  la copia y de crear la carpeta del trabajo: `Rechazo` inmediato. La comprobación del
  ejecutor **se quitó**: el `argv` de `trabajo.json` solo lo escribe `_enviar` tras
  comprobarlo, y reanudar pasa por `_enviar`; solo dispararía con un `trabajo.json` editado
  a mano, y quien escribe en el home ya puede hacer cosas peores. `ejecutor.py` vuelve a ser
  el de `main`. Pruebas: rechazo inmediato sin carpeta de trabajo; la copia sigue libre y el
  otro programa construye en ella. Skill 2.3.1: el rechazo, en la lista de «Errores
  comunes».
- **A3 (doc)** Usuario con `& % ! ^` en el nombre y matiz de Claude con `R&D`: añadidos arriba.
- **A4** `codex.cmd.` y `codex.cmd ` (Windows ignora puntos y espacios finales): la regla los
  ve ahora, con prueba. El `.exe` que lanza un `.cmd` (scoop) queda declarado como residuo.
- **A5** Prueba nueva: un trabajo caducado no se reintenta (tope de 3 s, sin carreras: el
  estado final se escribe después del bucle). Reintentar tras cancelar: declarado equivalente
  (arriba), sin prueba. La frase sobre `_intentar` ya no aplica (se deshizo ese cambio).
- **A6** `\r` añadido a las pruebas de la regla; prueba nueva del `kill()` final (un proceso
  que ignora SIGTERM y no encabeza grupo). SIGTERM al grupo: declarado sin prueba (arriba).
- **A7 (doc)** Quitada la duda de `claude.CMD`; la cita de macOS atribuida a la página de
  perfiles; el rechazo de *unelevated* pasa a doc; anotada la redirección de las URL.

Mutaciones de la segunda ronda (`/var/tmp/janitor-e2e/f7-12/ronda2/mut/mutar.py`, copia +
`cmp`; resultado en `ronda2/mut/resultado.txt`): las siete rojas — R1 sin `\r` en la lista (2 fallan), R2 sin quitar puntos y espacios
finales (4), R3 la detección no comprueba (1), R4 el envío no comprueba (2), R5 comprobar
después de reservar la copia (1: la copia queda ligada), R6 reintentar tras caducar (1), R7
sin el `kill()` final (1).

Evidencia de la segunda ronda: `scripts/run_tests.sh tests/janitor/` → «67 files, 1512 tests passed,
0 failed, 27 skipped», sin CRASHED (`/var/tmp/janitor-e2e/f7-12/ronda2/suite.log`, incluye
`test_janitor_obreros_skill.py`); overlay «420 changed paths ✓» (`overlay.log`); catálogo
«40/40 catalog entries resolve» (`catalog.log`).

#### Mitad B: ¿se puede comprobar el aislamiento real en un runner de CI sin cuenta?

Investigación en la documentación, sin ejecutar los programas. «Doc» = lo dice la fuente;
«suposición» = no lo dice. Las URL de `developers.openai.com/codex/…` redirigen (308) a
`learn.chatgpt.com/docs/…`, que es donde se leyeron.

**Codex.**

- Mecanismo (doc, [Sandboxing](https://developers.openai.com/codex/concepts/sandboxing)):
  macOS con Seatbelt, «out of the box»; Linux y WSL2 con bubblewrap; Windows nativo con su
  propio aislamiento. Permisos (doc, [Profiles](https://developers.openai.com/codex/permissions)):
  `default_permissions`, `[permissions.<nombre>]`, `extends` de `:read-only`/`:workspace`,
  `:minimal` y `:workspace_roots`, valores `read`/`write`/`deny`, `network.enabled` (por
  defecto `false`). En macOS, si la plataforma no puede aplicar la política, Codex «se niega a
  ejecutar» en vez de correr sin aislamiento (doc, en la página de perfiles de permisos, no en
  la de sandboxing). No se ve en la documentación si Seatbelt
  aplica de verdad una **lectura restringida** como la del perfil de revisión (solo `:minimal`,
  la carpeta y la instalación): la página no lo niega ni lo confirma.
- Windows (doc, [Windows sandbox](https://developers.openai.com/codex/windows/windows-sandbox)):
  tres modos. MXC (recomendado; aislamiento nativo sin administrador, solo en ciertas
  compilaciones de Windows 11), *elevated* (exige una preparación aprobada por un
  administrador: usuarios de aislamiento, ACL, cortafuegos) y *unelevated* (token restringido
  y ACL; «no admite rutas de lectura denegadas», y la página de perfiles dice que las
  políticas que no puede aplicar se rechazan, «unsupported policies are refused»: doc). Es
  decir: en Windows el perfil de revisión **depende del modo**. Que el perfil concreto de
  Janitor caiga en lo que *unelevated* rechaza es suposición; si cae, el trabajo falla, no
  queda abierto (doc).
- Hay una orden para ejecutar un comando bajo un perfil: `codex sandbox`. La documentación de
  Windows da como sonda (Codex ≥ 0.162.0)
  `codex -c windows.sandbox=mxc sandbox --include-managed-config --permission-profile :workspace -- cmd.exe /d /c echo MXC_OK`.
  En macOS existió `codex sandbox macos` (alias antiguo `codex debug seatbelt`) según fuentes
  de terceros ([mintlify](https://www.mintlify.com/openai/codex/cli/sandbox)); la oficial no lo
  confirma. Janitor ya usa `codex sandbox -c … -- readlink` en Linux (`codex.preparar`).
  **Que `codex sandbox` funcione sin sesión iniciada es suposición** (es una orden local, no
  habla con el modelo); hay que comprobarlo en el runner. Si funciona, se puede probar el
  **perfil de Janitor tal cual** (los mismos `-c default_permissions=…`, `-c permissions…`)
  con un comando que intente leer un señuelo fuera de la carpeta, escribir fuera y abrir la
  red.
- **Qué se podría probar en CI, instalando `@openai/codex` con versión fijada, sin cuenta:**
  en `macos-latest`, el perfil de revisión y el de construcción con `codex sandbox` (lectura
  de un señuelo en `$HOME`, escritura fuera de la carpeta, escritura en el `.git` de la copia,
  red) — si la orden no pide sesión. En `windows-latest`, lo mismo, pero el resultado dirá
  solo qué hace el modo que el runner admita (los runners son Windows Server: MXC exige
  Windows 11, así que probablemente caería en *unelevated* o *elevated*; suposición) y puede
  no representar el equipo del usuario.
- **Qué no:** un trabajo real (`codex exec`) necesita sesión o clave de API; que el modelo
  respete el encargo; el comportamiento con el modo de Windows que tenga el usuario.

**Claude Code.**

- Doc ([Sandboxing](https://code.claude.com/docs/en/sandboxing)): el aislamiento de la
  terminal existe en macOS (Seatbelt), Linux y WSL2 (bubblewrap). **En Windows nativo no hay:
  «Claude Code runs commands unsandboxed».** Con `failIfUnavailable: false` (lo que pone
  Janitor en construcción) corre sin aislamiento; con `true`, sale al arrancar. Solo cubre la
  terminal: Read, Edit y Write siguen las reglas de permisos (`--restricted`,
  `blockWritesOutsideWorkingDirectories`), que son de Claude Code y no del sistema. Por
  defecto deja leer casi todo el equipo; restringe la escritura.
- Consecuencia para Windows nativo (doc + código): en construcción las órdenes de la terminal
  de Claude no tienen la red contra escribir fuera de la copia (por ejemplo en el `.git`
  compartido del repositorio original). La skill ya lo dice («no lo hace en Windows nativo»);
  decidir si en Windows se pide `failIfUnavailable: true` (sin construcción con Claude) o se
  acepta, era del dueño: **se acepta con aviso, como hoy (10.1).**
- **Qué se podría probar en CI sin cuenta:** el motor de aislamiento que usa Claude Code se
  publica aparte, `@anthropic-ai/sandbox-runtime` (orden `srt`, «early preview»; Windows en
  alfa) ([README](https://cdn.jsdelivr.net/gh/anthropics/sandbox-runtime/README.md),
  [repo](https://github.com/anthropic-experimental/sandbox-runtime)). Con él se podría
  comprobar en `macos-latest` que Seatbelt contiene la escritura fuera de una carpeta. Pero
  eso prueba el motor, **no** que Claude Code aplique los `--settings` que le pasa Janitor:
  esa parte exige arrancar `claude -p`, que necesita sesión o clave.
- **Qué no:** nada de Claude Code de punta a punta sin cuenta.

**Qué exige un equipo real del dueño (o una cuenta de pruebas en CI, decisión suya; el dueño tiene ambos equipos; F6-13 (guía paso a paso) es propuesta de Claude del plan general, 10.8):**
un trabajo de cada programa en cada modo en macOS y en Windows con el señuelo fuera de la
carpeta (lo que se hizo en Linux en 6.6 y 6.8); en Windows, saber qué modo de aislamiento
usa Codex en su equipo; Claude en construcción en Windows nativo; y la app instalada.

#### CI, primer intento en Windows (PR 123, HEAD `6592cbbeb9`)

**Qué falló.** «Janitor tests on windows-latest»: 2 failed, 1206 passed, 331 skipped. Las dos
de `test_janitor_obreros_sistemas.py` que detectan a través de un doble `.cmd` **guardado en
una carpeta con acentos**: `test_se_encuentra_en_la_carpeta_local_del_usuario_…` (`…\Usuario
José\.local\bin\claude.CMD` → «su estado de sesión no se pudo interpretar», `version=None`) y
`test_npm_fuera_del_path_lanza_el_cmd_…` (`…\Roaming de José\npm\codex.CMD` → «sin sesión»,
`version=None`). La ruta encontrada era la esperada en las dos (la primera aserción pasó): lo
que falló fue ejecutar el doble, y falló en las tres órdenes (`--version` sin versión, ni JSON
de Claude ni línea «Logged in» de Codex con código ≠ 0).

**Causa (deducida del registro y del código; no se pudo ejecutar en Windows).** Del doble, no
del producto. El `.cmd` del doble llevaba escrita la ruta absoluta del guion en UTF-8, y
cmd.exe lee un archivo por lotes en la página de códigos de la consola (la OEM, 437 en un Windows
en inglés), no en UTF-8: «José» llega como otros caracteres, Python no encuentra el guion y sale con
código 2. Lo apoyan: las demás pruebas con el mismo doble y argumentos o carpetas de trabajo
con acentos (`test_rutas_con_espacios_parentesis_y_acentos_llegan_intactas`, con el `.cmd` en
`mis programas (x86)`) pasaron en Windows, porque los argumentos viajan por la línea de órdenes
en Unicode; solo fallan las dos que ponen el `.cmd` en una carpeta con acentos. Los
lanzadores reales no tienen el problema: los de npm nombran su paquete desde su propia carpeta
(`%~dp0`), sin rutas absolutas dentro, y el de Claude nativo es un `.exe`.

**Arreglo.** Los dobles se escriben como los de npm: `@"<python>" "%~dp0<guion>.py" %*`, en
ASCII (si la ruta del Python del runner no lo fuera, falla al crear el doble y no a mitad de
prueba) — `lanzador` en `test_janitor_obreros_sistemas.py` y `programa_falso` en
`test_janitor_obreros_trabajos.py`. Las dos pruebas usan ahora `detectar_anotando`, el
ejecutor real que guarda argv, código, stdout y stderr de cada orden y los pone en el mensaje
si la aserción falla. Lo que comprueban no cambia.

**Sin verificar:** que el siguiente CI de Windows pase (si vuelve a fallar, el mensaje trae la
salida del doble); que `%~dp0` se expanda bien con acentos en una consola de verdad (es como
funcionan los de npm, pero aquí no se ha visto); el CI de macOS de este PR no se ha mirado.

**Fallo ajeno encontrado en el segundo intento (HEAD `a200a66095`).** Las dos de obreros ya
pasan; falló `test_janitor_proyectos.py::test_escrituras_simultaneas_no_se_pisan` (1 failed,
1207 passed, 331 skipped): faltaba `/p/1` porque un hilo murió con `PermissionError: [Errno
13]` en `os.write(fd, b"\0")` de `janitor/proyectos/estado.py::_bloqueo`. Defecto de
Proyectos (F8-01), anterior a este PR e intermitente: si el `.lock` está vacío, dos hilos lo
ven vacío, uno escribe el byte y lo bloquea, y la escritura del otro cae en un rango
bloqueado, que Windows niega en lugar de esperar. **Arreglo:** no se escribe nada; se bloquea
el byte 0 aunque el archivo esté vacío, porque `_locking` («It's possible to lock bytes past
end of file») y `LockFile` lo admiten. El contrato no cambia: la espera de ~10 s de
`LK_LOCK` y `EstadoOcupado`. Es el único sitio de `janitor/` con `msvcrt.locking`. **Sin
verificar:** no se ha ejecutado en Windows (lo dirá el siguiente CI, con la misma prueba como
contrato); no hay prueba en Linux porque ejercer `msvcrt` exigiría fingir el sistema.

### 6.10 F7-09: pantalla «Obreros» en la app (2026-12-07; auditada tras una ronda de corrección)

Rama `janitor-app/obreros-f7-09`, subagente Opus. Sin commit. Solo Linux.

**Qué hace.** Una pantalla nueva «Obreros» en el plugin de escritorio (entrada en la barra
lateral debajo de Agentes y orden «Abrir Obreros» en la paleta), con cuatro bloques:

1. **Programas**: Claude Code y Codex, cada uno con instalado o no, versión, si tiene
   sesión y la frase de la detección con el motivo y el remedio («Instalado, pero sin
   sesión: ejecuta «codex login».»), lo mismo que `janitor obreros estado`. Detectar
   ejecuta los programas del usuario, así que el backend guarda la respuesta 5 minutos
   (el mismo `_TTL_DETECCION` de las herramientas) y la pantalla la pide al abrirse y con
   «Comprobar de nuevo»; nunca con temporizador ni dos detecciones a la vez. «Comprobar
   de nuevo» guarda la detección nueva y pone al día las herramientas del mismo proceso
   (ver «Activación reciente»).
2. **Función**, por agente (selector de agente como en Skills): activada o no y los topes.
   Activar va en dos pasos: el backend devuelve el aviso de la orden
   (`orden.AVISO_ACTIVAR`, el mismo texto) con el tope y una `vista` (sha256 del aviso,
   el agente y el tope); se activa solo al confirmar con esa misma `vista`, así que lo que
   se activa es lo que se enseñó, con el tope que se enseñó. No prueba que alguien lo
   leyera: un cliente con el token de la sesión puede pedir el aviso y confirmar sin
   pintarlo. La escritura es la misma función de la orden (`trabajos.activar` /
   `desactivar`) y, como ella, reescribe `config.yaml` entero: pierde los comentarios en
   medio del archivo. Desactivar no pide aviso (la orden tampoco) y dice que los trabajos
   en curso siguen. Un `config.yaml` que no se puede leer da 409 en español al activar, al
   desactivar y al listar, sin pisarlo.
3. **Trabajos** (los 50 más recientes, del más nuevo al más viejo): id, programa, modo,
   estado, cuándo, duración, `detalle` y pregunta (recortados con `_RECORTE_LISTA`, como
   la lista de `obreros_ver`), `negadas` y si pide una decisión del usuario. La nota de la
   pregunta dice cómo contestar en los dos casos: en el chat si lo encargó Janitor, o con
   `janitor obreros reanudar <id> --encargo ARCHIVO.json` si se envió desde la terminal.
   «Ver el resultado» pide ese trabajo: respuesta y pregunta con el tope de `obreros_ver`
   (`_RECORTE_VER`), sin caracteres de control (`orden.a_la_vista`), pintadas como texto
   en un `<pre>`, nunca como HTML ni Markdown. Ver un trabajo en la app no consume el
   aviso de la conversación que lo encargó.
4. **Carpetas autorizadas y copias de trabajo**: solo se muestran.

Solo con backend local, con el mismo criterio que Proyectos (`isRemoteConnection`): con un
Janitor de otra máquina la pantalla lo dice y no pide nada, ni siquiera la detección.

**Rutas nuevas** (en `janitor/desktop_plugin/api.py`, lógica en
`janitor/desktop_plugin/obreros.py`, que llama a `janitor.obreros` sin reimplementar nada):
`GET /obreros/programas`, `POST /obreros/programas` (forzar), `GET /perfiles/{perfil}/obreros`,
`GET /perfiles/{perfil}/obreros/trabajos/{id}`, `POST /perfiles/{perfil}/obreros/activar`,
`POST /perfiles/{perfil}/obreros/desactivar`. El agente se resuelve como en Skills
(`perfiles.resolve_profile`, 404 si no existe); el id del trabajo se comprueba con
`registro.es_id` antes de tocar el disco (400); un `config.yaml` con error de formato da
409 con el motivo y no se pisa. Listar y ver hacen la misma reconciliación que cada orden
(solo mira si los ejecutores viven) y no lanzan ningún programa.

**«Activación reciente» (6.4).** El backend de la app aloja las sesiones de la app en su
proceso, así que basta con olvidar ahí lo que el motor guarda. Activar o desactivar desde
la app, ya escrito `config.yaml`, llama solo a `tools.registry.invalidate_check_fn_cache()`
(pública): la lista de herramientas calculada se guarda por firma de `config.yaml`, que
acaba de cambiar. «Comprobar de nuevo» no cambia `config.yaml`, así que además olvida la
detección de las herramientas (`olvidar_detecciones`), los `check_fn` y la lista ya
calculada con `model_tools._clear_tool_defs_cache()` (privada; la usa el motor al cambiar
un servidor MCP en `tools/mcp_tool_agent.py`). Es el único sitio que depende de ella: si
una sincronización la quita o la renombra, la detección vale igual y la respuesta trae un
`aviso` en español que la pantalla muestra («…puede no verlo hasta que reinicies
Janitor»), en vez de fallar. Sin tocar archivos de upstream ni `overlay.yaml`.
Sigue abierto: activar con `janitor obreros activar` en la terminal (otro proceso) y la
pasarela de Telegram (otro proceso); una conversación ya abierta conserva su lista a
propósito (caché del prompt).

**Semilla (resto de F7-10).** Propuesta, no aplicada: no tocar `assets/janitor/config.yaml`.
Sin la clave `janitor.obreros`, `ajustes.leer` da desactivado con los topes por defecto, y
la activación (orden o app) escribe la clave; añadirla a la semilla sería repetir los
valores por defecto (directiva #8). **Aceptada por el dueño (2026-12-12, entrevista con el dueño).**

**Archivos.** Nuevos: `janitor/desktop_plugin/obreros.py`,
`tests/janitor/test_janitor_obreros_pantalla.py`,
`apps/desktop-janitor/scripts/obreros-plugin.test.mjs`. Cambiados:
`janitor/desktop_plugin/api.py` (rutas y docstring),
`janitor/desktop_plugin/assets/desktop-plugins/janitor/plugin.js` (pantalla),
`janitor/desktop_plugin/assets/plugins/janitor/dashboard/manifest.json` (descripción),
`apps/desktop-janitor/scripts/servicios-plugin.test.mjs` (la lista de entradas de la barra
lateral incluye «Obreros»), `apps/desktop-janitor/scripts/build.test.mjs` (ronda 2: importa
la prueba de Obreros para que corra en el CI), este plan. Sin cambios en `janitor/obreros/`,
`janitor/plugin/obreros.py`, la semilla, las skills ni `apps/desktop/`.

**Evidencia de la ronda 1** (en `/var/tmp/janitor-e2e/f7-09/`; las cifras de la ronda 2
están en «Auditoría, ronda 1»):

- `scripts/run_tests.sh tests/janitor/` → 68 archivos, 1544 pasan, 0 fallan, 27 saltadas
  (`suite.log`); el archivo nuevo, 32 pruebas.
- `node --test apps/desktop-janitor/scripts/*.test.mjs` → 527 pasan, 0 fallan
  (`node-test.log`); el archivo nuevo, 17 pruebas.
- `node apps/desktop-janitor/scripts/build.mjs --check` → correcto, 286/286 parches
  (`build-check.log`). `.venv/bin/python -m janitor.overlay check` → 421 rutas, limpio
  (`overlay.log`). Catálogo sin tocar (no se corrió `janitor.catalog check`).
- 19 mutaciones (copia, muta, corre, restaura, `cmp`), las 19 rojas
  (`mut/mutar.py`, `mut/resultado.txt`): 12 en el backend (sin invalidar al activar o al
  desactivar, confirmar sin comprobar la vista, vista sin el agente, sin `a_la_vista`, sin
  tope en «ver», sin validar el id, detección sin caché, «comprobar de nuevo» sin olvidar
  la de las herramientas, lista sin invertir, «ver» que consume el aviso, listar que
  detecta) y 7 en la pantalla (confirmar sin vista, detección con temporizador, respuesta
  como HTML, preguntar a un backend remoto, aviso de un agente confirmado en otro, ruta de
  trabajo sin validar, activar sin enseñar el aviso). Quitar la invalidación hace fallar
  justo las dos variantes de la prueba de la siguiente conversación (`mut/m1-detalle.txt`).
- **HTTP contra el backend real** (`python -m janitor.cli serve` con `HOME` y
  `HERMES_HOME` en `/var/tmp/janitor-e2e/f7-09/home`, dobles `bin/claude` —con sesión— y
  `bin/codex` —sin sesión—, y `PATH` sin los programas reales; comprobado antes con
  `deteccion.buscar_programa`): respuestas en `http/`. Detección, estado, aviso, 409 con
  una vista inventada, activación con la vista buena (`config.yaml` con `activo: true`),
  ~~401 sin token~~ (falso: `http/08-sin-auth.json` guardó un 200 pedido con token, y
  `06-traversal.json` y `07-perfil-malo.json` son la página de reserva del servidor, no la
  ruta; se rehízo en la ronda 2, `ronda2/http/`). Después, un trabajo de consulta real con el doble por
  `janitor obreros enviar --esperar`; la lista lo trae con su pregunta y «ver» devuelve la
  respuesta con `<img onerror>` como texto y `\x1b` escapado, sin crear `avisado.marca`.
- **Captura con la app compilada**: `apps/desktop/release/linux-unpacked/Janitor`
  —su `install-stamp.json` dice commit `741e2f36`, rama `janitor-app/proyectos-1`,
  `dirty: true`, compilada el 2026-12-01; no se recompiló—, sin pantalla, con Playwright
  y el mismo home temporal (`captura.cjs`, `captura2.cjs`). `shots1/03-obreros-resultado.png`:
  programas, función activada, trabajo con «Pide una decisión tuya» y su resultado como
  texto. `shots/03-obreros-aviso.png`: el aviso en pantalla antes de activar;
  `shots/04-obreros-activada.png`: tras «He leído el aviso: activar» (el `config.yaml`
  quedó activado). Ningún texto capturado dice «Hermes» (`texto-obreros*.txt`). El
  `plugin.js` no viene de esa compilación: se siembra desde el checkout con
  `HERMES_DESKTOP_HERMES_ROOT`, así que lo capturado es la pantalla de esta rama (ronda 1)
  dentro de una app más vieja.

**No verificado.** macOS y Windows (nada de esto se corrió allí). Los programas reales
(solo dobles). Que la siguiente conversación de la app vea las herramientas se probó con el
cargador real y `get_tool_definitions`, no abriendo un chat con un modelo. Un backend
remoto real (solo la prueba de la pantalla). La de Obreros ya corre en el CI (ronda 2); la
de Proyectos sigue sin correr (ver «Auditoría, ronda 1»). Las capturas son de la ronda 1:
los cambios de la ronda 2 en la pantalla (aviso tras «Comprobar de nuevo», nota de la
pregunta) solo están probados con `obreros-plugin.test.mjs`.

**Decisiones tomadas por mi cuenta** (revisables): la activación es por agente con selector,
como Skills; la pantalla lista los trabajos aunque la función esté desactivada (como
`janitor obreros lista`; `obreros_ver` del agente no lo hace); la detección se guarda 5
minutos en el backend; 50 trabajos como máximo en la lista; la ruta del ejecutable no se
envía a la app; «solo backend local» con el mismo criterio que Proyectos.

**Sin botones en la pantalla** (el dueño decidió añadirlos el 2026-12-12, entrevista con el dueño: F7-18, pendiente): enviar
trabajos, cancelar, autorizar o retirar carpetas, crear o retirar copias de trabajo, y ver el diff de
una copia. La skill
`janitor-obreros` y `janitor-onboarding` no se tocaron: lo que citan sigue siendo cierto;
mencionar la pantalla en ellas es opcional.

**Auditoría, ronda 1** (auditor distinto, 2026-12-07: «auditada con salvedades»; su
evidencia en `/var/tmp/janitor-e2e/f7-09-audit/`). Corregido en la ronda 2, sin commit,
evidencia en `/var/tmp/janitor-e2e/f7-09/ronda2/`; **pendiente de que el auditor lo
verifique**:

- **A1** «Comprobar de nuevo» no llegaba a la siguiente conversación (la lista de
  herramientas calculada no caduca y `config.yaml` no cambia). Ahora olvida también los
  `check_fn` y esa lista (ver «Activación reciente»). Prueba
  `test_comprobar_de_nuevo_llega_a_la_siguiente_conversacion` (con `quiet_mode` falso y
  verdadero): activada sin sesión, no hay herramientas; con sesión y «Comprobar de nuevo»,
  están.
- **A2** `_clear_tool_defs_cache()` sobraba al activar: se quitó de ahí y queda solo en
  «Comprobar de nuevo». Si desaparece, la respuesta es 200 con `aviso` en español y la
  pantalla lo muestra (`test_si_el_motor_ya_no_deja_olvidar_la_lista_se_avisa_sin_fallar`).
- **A3** La compilación capturada no era de `7c43684`: corregido arriba (commit `741e2f36`,
  rama `janitor-app/proyectos-1`, `dirty`, 2026-12-01; el plugin, del checkout).
- **A4** Las respuestas HTTP de la ronda 1 no probaban lo que decía el plan (anotado
  arriba). Rehechas contra el backend real con el home temporal y los dobles, código y
  cuerpo de cada una en `ronda2/http/NN-*.code` / `.body`: con token 200; sin token, con
  token malo y `activar` sin token, 401; id con mayúsculas, `..` literal o con `.json`,
  400 «Identificador de trabajo no válido»; id inexistente, 404 con el motivo; agente
  inexistente, `Default` y `..` literal, 404 «Ese agente ya no existe»; trabajo real, 200.
  `05` (`..%2F..%2Fconfig.yaml`) y `09` (`%2e%2e`) no llegan a la ruta: el servidor los
  normaliza a otra y contesta su 404 propio, sin leer nada.
- **A5** Desactivar con un `config.yaml` ilegible devolvía el texto en inglés del motor.
  Ahora 409 en español como activar y listar, sin pisarlo; y si el guardado del motor se
  niega (`Rechazo`), activar y desactivar dan 409 con `NO_SE_GUARDA` en español. Pruebas:
  la de error de formato cubre ahora las tres rutas;
  `test_un_guardado_que_el_motor_rechaza_se_explica_en_espanol` (activar y desactivar).
- **A6** Pruebas nuevas para lo que sobrevivía: tope `_RECORTE_LISTA` en `detalle` y
  pregunta de la lista; N15 (la detección forzada se guarda:
  `test_lo_comprobado_de_nuevo_se_guarda_para_la_siguiente_visita`); K1 (confirmar no se
  puede pulsar dos veces mientras va), K4 (`negadas` que no son texto no se pintan), K5
  (tope escrito no válido no llama al backend), K6 (una confirmación rechazada quita el
  aviso). Casi equivalentes, declaradas: **N12** (un cuerpo que no es objeto da 400 igual
  por las claves desconocidas); **N5** y **N13** se resolvieron quitando el código que
  mutaban (las `negadas` ya llegan filtradas por forma de nombre de herramienta desde
  `encargo`, y `modelos` no se pinta).
- **A7** Texto corregido arriba: `vista` garantiza que se activa lo enseñado, no que se
  leyera; la escritura es la de la orden y pierde los comentarios de en medio del
  archivo; la nota de la pregunta vale también para trabajos enviados desde la terminal
  (`janitor obreros reanudar <id> --encargo ARCHIVO.json`) y la pantalla lo dice.
- **Hueco de CI** `build.test.mjs` importa ahora `obreros-plugin.test.mjs`. Hizo falta que
  esa prueba cargue `plugin.js` con su propia URL (`?obreros`): importada tras la de
  Servicios, el módulo ya estaba cargado con los dobles de aquella y fallaban 18 pruebas.
  `node --test apps/desktop-janitor/scripts/build.test.mjs` → 229 pasan (206 + las 23 de
  Obreros). **Proyectos no se añadió**: con solo la línea del import fallan 79 pruebas por
  el mismo motivo, y arreglarlo es tocar su arnés, fuera de esta tarea. Sin cambios en
  `.github/`.

Cifras de la ronda 2: `scripts/run_tests.sh tests/janitor/` → 68 archivos, 1551 pasan, 0
fallan, 27 saltadas (`suite.log`; el archivo de la pantalla, 39 pruebas);
`node --test apps/desktop-janitor/scripts/*.test.mjs` → 556 pasan, 0 fallan (`node-test.log`;
el de Obreros, 23); `build.mjs --check` → 286/286 (`build-check.log`); overlay → 421 rutas,
limpio (`overlay.log`). 37 mutaciones (`mut/mutar.py`, `mut/resultado.txt`), las 37 rojas y
restauradas con `cmp`: 18 nuevas (R1–R11, K1, K4–K8, C1: la prueba de Obreros sin URL propia
rompe `build.test.mjs`) y las 19 de la ronda 1 repetidas sobre el código de ahora (M8 con
ancla nueva).

## 7. Decisiones del dueño (tomadas el 2026-11-25: se acepta cada propuesta)

1. **Nombre** de la función y del comando. Propuesta: «obreros» (`janitor obreros`).
2. **Suscripción o clave de API.** Propuesta: permitir la sesión del usuario con
   activación explícita y aviso, y ofrecer clave de API como alternativa. La otra opción
   es exigir clave de API y renunciar a la suscripción.
3. **Agentes.** Propuesta: Creador de proyectos usa los obreros por defecto; la
   plantilla de director se deja para después del recorrido real (F7-11).
4. **Directiva #19.** Propuesta: añadir que los obreros son programas externos del
   usuario dirigidos por un perfil, no un sistema de agentes paralelo, y que no tienen
   memoria ni identidad propias.
5. **Escritura.** Propuesta: la primera entrega es solo consulta y revisión; construir
   llega en una segunda entrega.
6. **Topes por defecto**: trabajos a la vez, rondas de revisión, minutos por trabajo y
   gasto. Propuesta: 2 a la vez, 2 rondas, 30 minutos, y un tope de gasto que el usuario
   fija al activar.
7. **Prioridad** frente a lo pendiente: probar la `.2` en equipos reales, los defectos
   pequeños ya anotados y la sincronización con upstream (PR #90). El dueño no fijó un
   orden; el orquestador entiende que esta fase se empieza ya, porque el dueño la pidió
   como importante y lo demás depende de equipos que no están a mano. Si no es así,
   basta decirlo.

8. **Aviso de fin de trabajo.** **Decidido por el dueño el 2026-11-26: sin tarjetas.**
   El resultado se ve en `janitor obreros` y en la pantalla de obreros, y Janitor lo
   cuenta en el siguiente mensaje del usuario; no abre un turno por su cuenta. La
   tarjeta de kanban queda como mejora posible tras el recorrido real. Los dos caminos
   que se valoraron:
   - *Tarjeta en el tablero kanban*: cada trabajo crea una tarjeta y su suscripción de
     aviso; upstream entrega el aviso una sola vez y abre un turno aunque Janitor se haya
     reiniciado, en app, terminal y mensajería. Coste: los trabajos aparecen como
     tarjetas en el tablero.
   - *Sin tarjetas*: el resultado se entrega en el siguiente mensaje del usuario (no abre
     un turno solo) y se ve en la pantalla de obreros. Para que abra un turno haría falta
     un hook nuevo en upstream.

9. **Libertad en construcción.** **Decidido por el dueño el 2026-12-06**, textual:
   «Tanto Claude Code como Codex deben tener total libertad para hacer pruebas y para
   verificar el código y hacer todo lo que harían normalmente como si se estuviera usando
   directamente Claude Code o Codex. Asimismo, poder corregir, cambiar, nada más debería
   preguntar cuando sea absolutamente necesario. El objetivo es que pueda realizar los
   trabajos que necesite y solo preguntar cuando realmente sea algo que requiera una
   decisión del humano.» Reemplaza la restricción de construcción (Claude sin terminal;
   Codex sin órdenes con red). Sigue igual: construcción solo en una copia de trabajo, el
   original no se toca y la entrega es el parche, consulta y revisión en solo lectura,
   activación explícita, Janitor no lee credenciales. Aplicación y amenazas: 6.7,
   «Cuarta entrega».

10. **Entrevista con el dueño (2026-12-12; respuestas del 2026-12-11/12).** Contesta las
    decisiones abiertas de 6.7, 6.9 y 6.10:
    1. Claude Code sin aislamiento (Windows nativo; Linux sin bubblewrap/socat): se acepta
       con aviso, como hoy.
    2. Aislamiento no estricto: se deja como está.
    3. Codex y las cachés de paquetes (`~/.npm`, `~/.cargo`…): abrirlas → F7-15.
    4. Variables de entorno del obrero: ampliar la lista blanca → F7-16. El dueño no nombró
       cuáles; la lista de F7-16 es propuesta de Claude, a confirmar.
    5. Consentimiento al construir: el aviso actual de `copia crear` basta.
    6. Búsqueda web: dársela también a Codex → F7-17.
    7. Pantalla Obreros: añadir botones (enviar, cancelar, autorizar carpetas, copias, diff)
       → F7-18.
    8. Mac y Windows: el dueño tiene ambos equipos; F6-13 (guía paso a paso) es propuesta de Claude
       (plan general); quién hace las pruebas de F7-12 allí no se decidió.
    9. F7-10: la semilla no se toca; propuesta aceptada.

## 8. Revisión de Codex (2026-11-25)

Revisión de solo lectura con `gpt-6.2-astra` (modelo solicitado; el puente no verifica
cuál contestó). Veredicto: **de acuerdo con B como base y C como capa opcional**, con la
condición de ensayar antes el kanban y el registro de procesos (F7-00). Cinco hallazgos,
todos contrastados por el orquestador contra el código e incorporados arriba:

1. **Crítico.** El documento daba por hecho que el modo manual pediría permiso al lanzar
   los programas. Es falso (comprobado: no hay regla). Corregido en 2.1 y 4.5.
2. **Alto.** Se confundía reanudar una conversación con recuperar un trabajo caído.
   Corregido en 4.3; tarea nueva F7-13.
3. **Alto.** La concurrencia con copias de trabajo estaba sin definir. Corregido en 4.5.
4. **Alto.** Se mezclaban disponibilidad, autorización y perfil. Corregido en 4.3.
5. **Medio.** Garantías exageradas: la receta de Claude sí reanuda; el tope en dinero no
   es demostrable con Codex. Corregido en 2.1 y 5.

Codex no comprobó: Windows ni macOS, los estados con y sin sesión, el acceso a modelos,
las condiciones de uso ni el puente. Sobre `codex app-server`: lo considera útil si se
quieren aprobaciones interactivas y eventos estructurados, pero prefiere `exec` para el
primer obrero.
