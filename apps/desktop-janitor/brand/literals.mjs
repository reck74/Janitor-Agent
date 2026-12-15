// Exact-literal map for user-visible text OUTSIDE the i18n catalogs
// (patches P7: Electron main process, P8: renderer chrome). Directive #17.
//
// Each entry is [exact source text, replacement, expected count = 1]. The
// anchor is the source text byte for byte (escapes as written in the .ts file,
// hence `\\n` and `\\u2019` below); `${...}` inside these quoted strings is
// literal source text, not interpolation. Never a blanket regex: outside the
// catalogs, lowercase `hermes` is storage keys, IPC channels, protocol schemes
// and IDs.
//
// Spanish follows the terms already used in src/i18n/es.ts (backend, registro,
// Reintentar, Abrir registros, Reparar instalación, Recargar y reintentar,
// entorno de ejecución, tú).
//
// Deliberately NOT patched (see ALLOWLISTED_FILES / KEPT_LITERALS):
//   - `Details:` in bootstrap-failure-copy.ts: the install overlay splits the
//     message on that marker (src/components/desktop-install-overlay.tsx).
//   - Backend labels used only in logs, thrown Errors (inventoried in
//     brand/inventory/thrown-errors.tsv), Electron role menu items (labelled
//     by Electron itself).

export const LITERALS = {
  'electron/main.ts': [
    // Default app name (P5 sets the title-bar/window defaults; this is the
    // name used by app.setName, the macOS menu and the HUD window title).
    // — application menu —
    ["label: 'Check for Updates…'", "label: 'Buscar actualizaciones…'"],
    ['{ label: `About ${APP_NAME}`', '{ label: `Acerca de ${APP_NAME}`'],
    ["label: 'File',", "label: 'Archivo',"],
    ["label: 'New Window' }", "label: 'Nueva ventana' }"],
    ["label: 'Open Folder…' }", "label: 'Abrir carpeta…' }"],
    ["label: 'Close'", "label: 'Cerrar'"],
    ["label: 'Edit',", "label: 'Editar',"],
    ["label: 'Substitutions',", "label: 'Sustituciones',"],
    ["label: 'View',", "label: 'Ver',"],
    ["label: 'Reload' }", "label: 'Recargar' }"],
    ["label: 'Toggle Developer Tools',", "label: 'Herramientas de desarrollo',"],
    ["label: 'Actual Size',", "label: 'Tamaño real',"],
    ["label: 'Zoom In',", "label: 'Acercar',"],
    ["label: 'Zoom Out',", "label: 'Alejar',"],
    ["label: 'Help',", "label: 'Ayuda',"],
    // — update hand-off dialogs —
    // — file dialogs —
    ["title: 'Save Image',", "title: 'Guardar imagen',"],
    ["'Save File'", "'Guardar archivo'"],
    ["title: options?.title || 'Add context',", "title: options?.title || 'Añadir contexto',"],
    ["title: 'Choose default project directory',", "title: 'Elegir directorio de proyecto predeterminado',"],
    // — boot progress (rendered verbatim by the onboarding overlay) —
    ["message: 'Waiting to start Hermes backend',", "message: 'Esperando para iniciar el backend de Janitor',"],
    [
      'message: `Still waiting for first-run setup choice after ${Math.round(stuckAfterMs / 1000)} seconds`,',
      'message: `Seguimos esperando que elijas la configuración inicial (${Math.round(stuckAfterMs / 1000)} s)`,'
    ],
    ["message: 'Waiting for first-run setup choice',", "message: 'Esperando que elijas la configuración inicial',"],
    [
      "'An update is finishing — Hermes will start automatically when it completes…'",
      "'Hay una actualización terminando; Janitor se iniciará automáticamente cuando acabe…'"
    ],
    ["'Restarting Hermes to load the updated app…'", "'Reiniciando Janitor para cargar la app actualizada…'"],
    // — update hand-off progress (F1-21b; shown by the updates overlay before the app quits) —
    ["advanceBootProgress('runtime.external', `Using ${backend.label}`", "advanceBootProgress('runtime.external', `Usando ${backend.label}`"],
    ["message: 'Restarting desktop connection',", "message: 'Reiniciando la conexión de escritorio',"],
    ["'Resolving Hermes backend'", "'Buscando el backend de Janitor'", 2],
    ["'Resolving Hermes runtime'", "'Buscando el entorno de ejecución de Janitor'"],
    ['message: `Desktop boot failed: ${message}`,', 'message: `Falló el inicio de la app: ${message}`,'],
    ["'Starting Hermes gateway...'", "'Iniciando el gateway de Janitor…'"],
    ["message: 'Hermes gateway is ready',", "message: 'El gateway de Janitor está listo',"],
    // — renderer crash recovery page —
    ["title: 'Hermes desktop UI was terminated',", "title: 'La interfaz de Janitor se cerró inesperadamente',"],
    [
      'errorDescription: `The desktop UI process was terminated unexpectedly (reason: ${reason}${exit}). Your sessions and the background gateway are unaffected — reload to continue.`,',
      'errorDescription: `El proceso de la interfaz se cerró inesperadamente (motivo: ${reason}${exit}). Tus sesiones y el gateway en segundo plano no se vieron afectados; recarga para continuar.`,'
    ],
    [
      "errorDescription: 'The desktop renderer crashed repeatedly (Windows STATUS_STACK_BUFFER_OVERRUN / 0xC0000409). GPU fallback could not recover the window.',",
      "errorDescription: 'La interfaz se cerró repetidamente (Windows STATUS_STACK_BUFFER_OVERRUN / 0xC0000409). El modo sin aceleración gráfica no pudo recuperar la ventana.',"
    ],
    ["errorDescription: 'The desktop renderer failed to load repeatedly after the update.',", "errorDescription: 'La interfaz no se pudo cargar varias veces seguidas después de la actualización.',"],
    [
      'errorDescription: `The desktop renderer bundle is incomplete after the last update (${tornAssets.length} missing file(s)).`,',
      'errorDescription: `A la interfaz le faltan archivos después de la última actualización (${tornAssets.length} archivo(s)).`,'
    ],
    // The repair command shown on the error page (renderer-load-error-page.ts prints it).
    ["repairHint: 'hermes desktop --force-build',", "repairHint: 'janitor desktop --force-build',", 3],
    ['`, exit code ${String(details.exitCode)}`', '`, código de salida ${String(details.exitCode)}`'],
    // — open-in-terminal result shown to the user —
    ["error: 'Hermes is not installed yet' }", "error: 'Janitor aún no está instalado' }"]
  ],

  'electron/window-menu.ts': [
    ["label: 'Window',", "label: 'Ventana',"],
    ["label: 'Close',", "label: 'Cerrar',"]
  ],

  // Update hand-off dialogs (moved out of main.ts).
  'electron/update-handoff-report.ts': [
    ["title: 'Hermes update',", "title: 'Actualización de Janitor',", 4],
    ["message: 'Hermes updated, but some follow-up steps need another try',", "message: 'Janitor se actualizó, pero algunos pasos posteriores deben repetirse',"],
    [
      'detail: `${result.warnings.join(\'\\n\')}\\n\\nHermes retries them on the next launch or the next update.`',
      'detail: `${result.warnings.join(\'\\n\')}\\n\\nJanitor los reintenta en el próximo inicio o en la próxima actualización.`'
    ],
    ["message: 'The update finished, but needs one more step',", "message: 'La actualización terminó, pero falta un paso más',"],
    ['message: explained?.message ?? "Hermes couldn\'t finish updating",', "message: explained?.message ?? 'Janitor no pudo terminar la actualización',"],
    [
      '"You\'re still on the previous version and can keep using it. Try the update again, or open the update log to report the problem.\\n\\n" +',
      "'Sigues en la versión anterior y puedes seguir usándola. Vuelve a intentar la actualización o abre el registro de actualización para informar del problema.\\n\\n' +"
    ],
    ['`Details: ${result.message}`', '`Detalles: ${result.message}`'],
    [': `${explained.detail}\\n\\nDetails: ${result.message}`,', ': `${explained.detail}\\n\\nDetalles: ${result.message}`,'],
    [
      "buttons: explained === null ? ['Try again', 'Open log', 'Close'] : ['Update settings', 'Open log', 'Close'],",
      "buttons: explained === null ? ['Reintentar', 'Abrir registro', 'Cerrar'] : ['Ajustes de actualización', 'Abrir registro', 'Cerrar'],"
    ]
  ],

  'electron/save-text-file.ts': [["title: options?.title || 'Save',", "title: options?.title || 'Guardar',"]],

  'electron/gateway-file-download.ts': [["title: 'Save File'", "title: 'Guardar archivo'", 2]],

  // Update hand-off progress (F1-21b; shown by the updates overlay before the app quits).
  'electron/updater/checkout.ts': [
    [
      "'Updating Hermes — this window will close and the updater will open. Don’t reopen Hermes yourself; it restarts automatically when the update finishes.',",
      "'Actualizando Janitor: esta ventana se cerrará y se abrirá el actualizador. No vuelvas a abrir Janitor; se abre solo cuando termina la actualización.',"
    ],
    [
      "'Updating Hermes — this window will close. Don’t reopen Hermes yourself; it restarts automatically when the update finishes.',",
      "'Actualizando Janitor: esta ventana se cerrará. No vuelvas a abrir Janitor; se abre solo cuando termina la actualización.',"
    ]
  ],

  // Boot progress of a remote primary backend (rendered verbatim by the onboarding overlay).
  'electron/primary-remote-startup.ts': [
    ['`Connecting to remote Hermes backend at ${remote.baseUrl}`', '`Conectando al backend remoto de Janitor en ${remote.baseUrl}`'],
    ["message: 'Remote Hermes backend is ready',", "message: 'El backend remoto de Janitor está listo',"]
  ],

  // The managed-runtime label, interpolated into the boot progress line
  // (`Using ${backend.label}`, main.ts).
  'electron/source-backend.ts': [['label: `Hermes at ${root}`,', 'label: `Janitor en ${root}`,']],

  'electron/quit-guard.ts': [
    ["buttons: backendOwned ? ['Keep Running', 'Quit Anyway'] : ['Cancel', 'Quit'],", "buttons: backendOwned ? ['Seguir ejecutando', 'Salir de todos modos'] : ['Cancelar', 'Salir'],"],
    ["remaining === 1 ? '• 1 more' : `• ${remaining} more`", "remaining === 1 ? '• 1 más' : `• ${remaining} más`"],
    [
      "'Quitting stops the agent mid-turn. Any work it has not finished writing is lost.'",
      "'Salir detiene al agente a mitad de turno. Se pierde todo lo que aún no haya terminado de escribir.'"
    ],
    [
      "'The agent keeps running on the gateway. Quitting only closes Hermes on this computer; reconnect later to see the results.'",
      "'El agente sigue ejecutándose en el gateway. Salir solo cierra Janitor en este equipo; vuelve a conectarte más tarde para ver los resultados.'"
    ],
    [
      "work.count === 1 ? 'Hermes is still working on 1 chat.' : `Hermes is still working on ${work.count} chats.`",
      "work.count === 1 ? 'Janitor sigue trabajando en 1 chat.' : `Janitor sigue trabajando en ${work.count} chats.`"
    ]
  ],

  'electron/minimize-to-tray.ts': [
    ["tray.setToolTip('Hermes')", "tray.setToolTip('Janitor')"],
    ["{ label: 'Show Hermes', click: restore }", "{ label: 'Mostrar Janitor', click: restore }"],
    ["{ label: 'Quit Hermes', click: () => app.quit() }", "{ label: 'Salir de Janitor', click: () => app.quit() }"]
  ],

  'electron/bootstrap-failure-copy.ts': [
    ["['uv', 'Package installer']", "['uv', 'Instalador de paquetes']"],
    ["['system-packages', 'System packages']", "['system-packages', 'Paquetes del sistema']"],
    ["['repository', 'Hermes source code']", "['repository', 'Código fuente de Janitor']"],
    ["['python', 'Python runtime']", "['python', 'Entorno de ejecución de Python']"],
    ["['venv', 'Python environment']", "['venv', 'Entorno de Python']"],
    ["['dependencies', 'Python packages']", "['dependencies', 'Paquetes de Python']"],
    ["['node-deps', 'Browser tool packages']", "['node-deps', 'Paquetes de la herramienta de navegador']"],
    ["['desktop', 'Desktop app build']", "['desktop', 'Compilación de la app de escritorio']"],
    ["['platform-sdks', 'Platform tools']", "['platform-sdks', 'Herramientas de la plataforma']"],
    ["['configure', 'Settings']", "['configure', 'Configuración']"],
    ["['config-templates', 'Settings templates']", "['config-templates', 'Plantillas de configuración']"],
    ["['path', 'Hermes command']", "['path', 'Comando janitor']"],
    ["['gateway', 'Hermes service']", "['gateway', 'Servicio de Janitor']"],
    ["['bootstrap-marker', 'Finishing touches']", "['bootstrap-marker', 'Últimos ajustes']"],
    ["['prerequisites', 'System prerequisites']", "['prerequisites', 'Requisitos del sistema']"],
    ["['python-deps', 'Python packages']", "['python-deps', 'Paquetes de Python']"],
    ["['config', 'Settings']", "['config', 'Configuración']"],
    ["['setup', 'Settings']", "['setup', 'Configuración']"],
    ["['complete', 'Finishing touches']", "['complete', 'Últimos ajustes']"],
    [
      "'Common causes: no internet connection, antivirus blocking the installer, or another copy of Hermes running. ' +",
      "'Causas comunes: no hay conexión a internet, un antivirus bloquea el instalador u otra copia de Janitor está en ejecución. ' +"
    ],
    [
      "'Close other Hermes windows and choose Reload and retry; if it fails again, open the logs and send them to support.'",
      "'Cierra las demás ventanas de Janitor y elige Recargar y reintentar; si vuelve a fallar, abre los registros y envíalos al soporte.'"
    ],
    ["? `Setting up Hermes stopped during the '${label}' step.`", '? `La instalación de Janitor se detuvo en el paso “${label}”.`'],
    [": 'Setting up Hermes stopped before it could finish.'", ": 'La instalación de Janitor se detuvo antes de terminar.'"],
    [": 'unknown error'", ": 'error desconocido'"],
    [
      '"Part of Hermes\' installation is missing (it may have been deleted or quarantined by antivirus). " +',
      "'Falta parte de la instalación de Janitor (puede que se haya borrado o que un antivirus la haya puesto en cuarentena). ' +"
    ],
    [
      "'Choose Repair install below to put it back — your chats and settings are not affected. ' +",
      "'Elige Reparar instalación abajo para restaurarla; tus chats y ajustes no se ven afectados. ' +"
    ]
  ],

  'electron/renderer-load-error-page.ts': [
    ['<button id="reload" type="button">Reload</button>', '<button id="reload" type="button">Recargar</button>'],
    [
      '`<p>The renderer bundle is missing ${missingAssets!.length} module file(s) ` +',
      '`<p>A la interfaz le faltan ${missingAssets!.length} archivo(s) de módulo ` +'
    ],
    [
      '`(first ${assets.length} shown) — the last update replaced the app while ` +',
      '`(se muestran los primeros ${assets.length}): la última actualización reemplazó la app mientras ` +'
    ],
    ['`its files were locked.</p><ul>${items}</ul>`', '`sus archivos estaban bloqueados.</p><ul>${items}</ul>`'],
    ["'Hermes couldn\\u2019t start the desktop UI'", "'Janitor no pudo iniciar la interfaz'"],
    ["'The desktop renderer failed to load.'", "'No se pudo cargar la interfaz de escritorio.'"],
    ['<html lang="en">', '<html lang="es">'],
    [
      '`<p>Repair with: <code>${escapeHtml(details.repairHint)}</code></p>`',
      '`<p>Repárala con: <code>${escapeHtml(details.repairHint)}</code></p>`'
    ],
    [
      '`check <code>logs/desktop.log</code> and try\\n  <code>${escapeHtml(details.repairHint)}</code>, then restart the app.`',
      '`revisa <code>logs/desktop.log</code> y prueba\\n  <code>${escapeHtml(details.repairHint)}</code>; luego reinicia la app.`'
    ],
    ["'check <code>logs/desktop.log</code> and restart the app.'", "'revisa <code>logs/desktop.log</code> y reinicia la app.'"],
  ],

  'electron/notification-ipc.ts': [["title: payload?.title || 'Hermes',", "title: payload?.title || 'Janitor',"]],

  'electron/notification-linux.ts': [
    // D-Bus Notify app_name: the name the notification daemon shows.
    ["body: [\n                'Hermes',", "body: [\n                'Janitor',"],
    ["['default', 'View',", "['default', 'Ver',"]
  ],

  // F1-19: label of the local entry in Settings → Gateway → Saved connections
  // (and the gateway switcher). Stored in the connection registry when it is
  // first written; a registry created by an earlier build keeps its label.
  'electron/connection-registry.ts': [["function localEntry(label = 'This device'): RegistryConnection {", "function localEntry(label = 'Este equipo'): RegistryConnection {"]],

  'electron/update-marker.ts': [
    [
      'return `An update is already running (PID ${owner.pid}, started ${elapsed} ago). Wait for it to finish, then try again.`',
      'return `Ya hay una actualización en curso (PID ${owner.pid}, iniciada hace ${elapsed}). Espera a que termine y vuelve a intentarlo.`'
    ]
  ],

  // ---- P8: renderer chrome that bypasses i18n ----

  'src/components/pane-shell/tree/renderer/tree-group.tsx': [['cursor prefix={1} text="HERMES" />', 'cursor prefix={1} text="JANITOR" />']],
  'src/app/contrib/context.tsx': [['cursor prefix={1} text="HERMES" />', 'cursor prefix={1} text="JANITOR" />']],
  // «Obtener el instalador» / «Abrir la página de descarga»: the Janitor app is downloaded from the
  // fork's releases, never from upstream's site (which installs Hermes).
  'src/components/update-status.tsx': [
    ["const RELEASE_NOTES_URL = 'https://github.com/NousResearch/hermes-agent/releases'", "const RELEASE_NOTES_URL = 'https://github.com/reck74/Janitor-Agent/releases'"],
    ["const INSTALLER_URL = 'https://hermes-agent.nousresearch.com/'", "const INSTALLER_URL = 'https://github.com/reck74/Janitor-Agent/releases/latest'"]
  ],
  // F1-21b / Nous links (brand/inventory/nous-urls.tsv, decisions a and b).
  // «Obtener clave» of the custom-endpoint option pointed at a section of upstream's README; no link.
  'src/components/onboarding/index.tsx': [
    [
      "    docsUrl: 'https://github.com/NousResearch/hermes-agent#bring-your-own-endpoint',",
      "    docsUrl: '', // Janitor build: upstream's README is not Janitor documentation"
    ]
  ],
  // Corrupt state.db notice: the command shown to the user is `janitor`.
  'src/app/chat/sidebar/section-states.tsx': [
    ['hermes sessions recover --source &lt;state.db&gt; --inspect-only', 'janitor sessions recover --source &lt;state.db&gt; --inspect-only']
  ],
  // Telegram QR: without a name the backend creates the bot as "Hermes Agent"
  // (hermes_cli/web_routers/messaging.py, start_telegram_onboarding).
  'src/app/messaging/telegram-qr-setup.tsx': [
    ['startTelegramOnboarding(undefined, scopeProfile)', "startTelegramOnboarding('Janitor', scopeProfile)"]
  ],
  // /billing (Nous balance and plan; v1.0.4 folds /topup and /subscription
  // into it as aliases) leaves the slash palette and /help, like
  // /login already does (plan 2.2: Nous account flows hidden). The offline
  // registry row decides, because a non-null row is never overridden by the
  // live catalog (desktop-slash-commands.ts, REGISTRY_OFFERED_NAMES).
  'src/lib/desktop-slash-registry.json': [
    ['"/billing": null,', '"/billing": "settings",'],
    // /debug uploads logs (conversation text) to a public paste service or to
    // Nous staff storage and says to share the links with the Hermes team: an
    // upstream support flow. `janitor debug share --local` stays in the terminal.
    ['"/debug": null,', '"/debug": "terminal",']
  ],
  // F1-19: what the chat shows when a hidden or desktop-owned command is typed,
  // and the app-side rows of the slash palette (brand/palette.mjs covers the
  // group headers, usage hints and skill rows).
  'src/lib/desktop-slash-commands.ts': [
    [
      '`${command} is not shown in the desktop slash palette. Use the relevant desktop control or terminal interface instead.`',
      '`${command} no está en la paleta de comandos de la app. Usa el control de la app que corresponda o la terminal.`'
    ],
    [
      '\'Voice chat lives in the composer here: click the microphone button and choose "Start voice chat", or use the voice shortcut from Settings → Keyboard Shortcuts.\',',
      "'El chat de voz está en el compositor: pulsa el micrófono y elige «Iniciar conversación de voz», o usa el atajo de voz de Ajustes → Atajos de teclado.',"
    ],
    ['`${command} is only used from messaging platforms.`', '`${command} solo se usa desde las plataformas de mensajería.`'],
    ['`${command} is managed from the desktop sidebar.`', '`${command} se gestiona desde la barra lateral de la app.`'],
    ['`${command} is only available in the terminal interface.`', '`${command} solo está disponible en la terminal.`'],
    ['`${command} uses the desktop model picker instead of a slash command.`', '`${command} usa el selector de modelos de la app, no un comando de barra.`'],
    ['`${command} uses the desktop session picker instead of a slash command.`', '`${command} usa el selector de sesiones de la app, no un comando de barra.`'],
    ["meta: 'Show available desktop themes'", "meta: 'Mostrar los temas disponibles'"],
    ["meta: 'Cycle to the next desktop theme'", "meta: 'Pasar al siguiente tema'"],
    ["${theme.name === activeThemeName ? ' (current)' : ''}", "${theme.name === activeThemeName ? ' (actual)' : ''}"]
  ],
  'src/app/session/hooks/use-prompt-actions/slash.ts': [
    ['`/${name} is not available in the desktop app.`', '`/${name} no está disponible en la app.`', 2]
  ],
  'src/components/assistant-ui/thread/message-reactions.tsx': [['title="Reacted by Hermes"', 'title="Reacción de Janitor"']],
  'src/main.tsx': [["document.title = 'Hermes HUD'", "document.title = 'Janitor HUD'"]],
  // F1-08/F1-10: English renderer literals seen on a fresh install.
  'src/lib/model-status-label.ts': [
    // Provider titles in the first-run picker and the model pill.
    ["  anthropic: 'Anthropic Account',", "  anthropic: 'Cuenta de Anthropic',"],
    [
      "  'claude-code': 'Anthropic OAuth: Required Extra Usage Credits to Use Subscription',",
      "  'claude-code': 'Anthropic OAuth: requiere créditos de uso adicional para usar la suscripción',"
    ],
    ["  'openai-codex': 'ChatGPT or Codex Subscription',", "  'openai-codex': 'Suscripción de ChatGPT o Codex',"]
  ],
  // Settings section without a catalog key (t.settings.sections.browser is
  // absent, so the English fallback label renders).
  'src/app/settings/constants.ts': [["    label: 'Browser',", "    label: 'Navegador',"]],
  // Composer "+" button label.
  'src/app/chat/use-chat-bar-state.ts': [["        label: 'Add context',", "        label: 'Añadir contexto',"]],
  // F10-43: the redesign names Capabilities "Hermes Market" in hardcoded
  // literals (the catalog rule `market` covers the i18n copy); same Spanish name.
  'src/app/chat/route-tile.tsx': [["    label: () => 'Hermes Market'", "    label: () => 'Capacidades'"]],
  'src/app/chat/sidebar/simplified-global-nav.tsx': [
    ["      label: 'Hermes Market',", "      label: 'Capacidades',"],
    // Product wordmark at the head of the redesign's navigation.
    ['<span className="portal-nav-brand">Hermes Agent</span>', '<span className="portal-nav-brand">Janitor</span>']
  ],
  'src/app/command-palette/index.tsx': [["const REDESIGN_CAPABILITIES_LABEL = 'Hermes Market'", "const REDESIGN_CAPABILITIES_LABEL = 'Capacidades'"]],
  'src/app/overlays/page-header-skeleton.tsx': [["    capabilities: { title: 'Hermes Market', tabs: true },", "    capabilities: { title: 'Capacidades', tabs: true },"]],
  'src/app/capabilities/index.tsx': [["!catalogDrilldown ? 'Hermes Market' : undefined,", "!catalogDrilldown ? 'Capacidades' : undefined,"]],
  'src/app/capabilities/catalog/catalog-drilldown.tsx': [["const MARKET_TITLE = 'Hermes Market'", "const MARKET_TITLE = 'Capacidades'"]],
  // Spoken by the live voice when a hand-off to the agent fails.
  'src/app/chat/composer/hooks/use-voice-live-conversation.ts': [
    ["session.speak(delegationId, 'Sorry, I could not reach Hermes for that request.')", "session.speak(delegationId, 'Lo siento, no pude contactar con Janitor para esa petición.')"]
  ],
  // Directive #17, Spanish by default: v1.0.4 follows the OS language when the
  // user has not chosen one (resolveInitialLocale). Janitor starts in Spanish;
  // an explicit choice still wins (P4 sets DEFAULT_LOCALE to 'es').
  'src/i18n/languages.ts': [["  return osPreferredLocale(osLocale) ?? DEFAULT_LOCALE\n}", "  return DEFAULT_LOCALE\n}"]],
  // Capabilities ▸ Plugins descriptions of the bundled plugins.
  'src/plugins/kanban/plugin.tsx': [
    [
      "  description: 'Multi-agent task board — board page, sidebar entry, and a live in-flight count in the status bar.',",
      "  description: 'Tablero de tareas multiagente: página del tablero, entrada en la barra lateral y recuento en vivo en la barra de estado.',"
    ]
  ],
  'src/plugins/radio/plugin.js': [
    [
      "  description: 'Free live radio with pinned stations, search, and an audio-reactive waveform.',",
      "  description: 'Radio en vivo gratuita con emisoras fijadas, búsqueda y una onda que reacciona al audio.',"
    ]
  ],
  'src/plugins/hermes-bots/plugin.tsx': [
    [
      "    'Bot Mode — a one-chat-per-agent roster with avatars, routines, group chats, and bot-to-bot messaging. Ships with the app; disable here if unwanted.',",
      "    'Modo Bot: una lista con un chat por agente, avatares, rutinas, chats de grupo y mensajes entre bots. Viene con la app; desactívalo aquí si no lo quieres.',"
    ]
  ],
  // — remate de escritorio (2026-12-14): links that pointed at upstream, and
  //   reachable English left outside the catalogs —
  // Settings ▸ About ▸ version details: the commit is the fork's.
  'src/components/version-details.tsx': [
    [
      'href={`https://github.com/NousResearch/hermes-agent/commit/${version.commit}`}',
      'href={`https://github.com/reck74/Janitor-Agent/commit/${version.commit}`}'
    ]
  ],
  // Boot failure ▸ «reinstall the app»: Janitor's install guide.
  'src/lib/docs.ts': [
    [
      "export const DESKTOP_DOCS_URL = 'https://hermes-agent.nousresearch.com/docs/user-guide/desktop'",
      "export const DESKTOP_DOCS_URL = 'https://github.com/reck74/Janitor-Agent/blob/main/docs/janitor/instalar-app.md'"
    ]
  ],
  // An update the updater refused (downgrade_refused): Spanish, Janitor's guide,
  // and no advice to switch channels (the channel is fixed, decision D6).
  'electron/update-stop-remedy.ts': [
    [
      "const UPDATES_GUIDE = 'https://hermes-agent.nousresearch.com/docs/getting-started/updating'",
      "const UPDATES_GUIDE = 'https://github.com/reck74/Janitor-Agent/blob/main/docs/janitor/instalar-app.md#8-actualizar'"
    ],
    [
      "    message: 'Hermes kept your install: the offered release is older than it',",
      "    message: 'Janitor dejó tu instalación como estaba: la versión ofrecida es más antigua',"
    ],
    [
      "      'The updater refused to move this install back to the release it offered, because that release predates the ' +\n" +
        "      'gateway runtime your session stores already use. Downgrading is unsupported, and nothing was changed: you are ' +\n" +
        "      'still on the version you had.\\n\\n' +\n" +
        "      'To follow this checkout instead of the release channel, run `hermes update --set-channel main`, or pick a ' +\n" +
        '      `channel in About ▸ Updates.\\n\\n${UPDATES_GUIDE}`',
      "      'El actualizador no quiso llevar esta instalación a la versión que ofrecía, porque es anterior al motor que ya ' +\n" +
        "      'usan tus sesiones guardadas. Volver a una versión anterior no está soportado y no se cambió nada: sigues en la ' +\n" +
        "      'versión que tenías.\\n\\n' +\n" +
        "      'Janitor solo instala versiones publicadas: espera a la siguiente. Guía de actualización:' +\n" +
        '      `\\n\\n${UPDATES_GUIDE}`'
    ]
  ],
  // «What's in this update»: release notes of the fork.
  'src/lib/update-notes.ts': [["const REPOSITORY = 'NousResearch/hermes-agent'", "const REPOSITORY = 'reck74/Janitor-Agent'"]],
  // The wing of the empty chat, as screen readers announce it.
  'src/components/chat/wing.tsx': [['aria-label="Hermes Agent"', 'aria-label="Janitor"']],
  // Settings ▸ Model / Advanced (redesign): link rows and summaries.
  'src/app/settings/model-settings-unified.tsx': [
    ["  return custom > 0 ? `${custom} custom` : 'Auto'", "  return custom > 0 ? `${custom} personalizados` : 'Auto'"],
    ["'Inherits main'", "'Hereda el principal'", 2],
    ["    return 'Off'\n", "    return 'Desactivado'\n", 2],
    [
      'description="Specialized models for background tasks, delegation, and synthesis."',
      'description="Modelos especializados para tareas en segundo plano, delegación y síntesis."'
    ],
    ['title="More model settings"', 'title="Más ajustes de modelo"'],
    [
      'description="Vision, compression, web extraction, and background tasks"',
      'description="Visión, compresión, extracción web y tareas en segundo plano"'
    ],
    [
      'description="Model, provider, and routing rules for delegated subagents"',
      'description="Modelo, proveedor y reglas de enrutado de los subagentes delegados"'
    ],
    [
      'description="Combine multiple reference models and an aggregator preset"',
      'description="Combina varios modelos de referencia con un preajuste agregador"'
    ],
    [
      '<SettingsGroup description="Additional workspace-wide tools and plugin configuration." title="More settings">',
      '<SettingsGroup description="Herramientas y configuración de plugins para todo el espacio de trabajo." title="Más ajustes">'
    ],
    [
      'description="Back up or transfer your Hermes setup and agents"',
      'description="Haz una copia de seguridad de tu configuración de Janitor y de tus agentes"'
    ],
    [
      'description="Tool credentials, provider keys, and custom environment variables"',
      'description="Credenciales de herramientas, claves de proveedores y variables de entorno propias"'
    ],
    ['description="Configure installed desktop and agent plugins"', 'description="Configura los plugins instalados de la app y del agente"'],
    [
      '`${selectedProviderRow.name} needs an API key — set it up to choose a model.`',
      '`${selectedProviderRow.name} necesita una clave API: configúrala para elegir un modelo.`'
    ],
    [
      '`${selectedProviderRow.name} signs in through your browser — Hermes runs the flow for you.`',
      '`${selectedProviderRow.name} inicia sesión en tu navegador: Janitor se encarga del proceso.`'
    ]
  ],
  // Capabilities ▸ Computer Use: the cua-driver preflight card.
  'src/app/settings/computer-use-panel.tsx': [
    [
      "  linux: 'Drives your desktop via the X11/XWayland accessibility stack — no permission prompt.',",
      "  linux: 'Controla tu escritorio mediante la accesibilidad de X11/XWayland, sin pedir permisos.',"
    ],
    [
      "  win32: 'First run may trigger a Windows SmartScreen prompt for the cua-driver UIAccess worker — allow it.'",
      "  win32: 'La primera vez, Windows SmartScreen puede preguntar por el proceso UIAccess de cua-driver: permítelo.'"
    ],
    [
      "{granted === true ? 'Granted' : granted === false ? 'Not granted' : 'Unknown'}",
      "{granted === true ? 'Concedido' : granted === false ? 'No concedido' : 'Desconocido'}"
    ],
    ["notifyError(err, 'Could not read Computer Use status')", "notifyError(err, 'No se pudo leer el estado del uso del ordenador')"],
    ["'Could not request permissions')", "'No se pudieron pedir los permisos')", 2],
    ["        title: 'Approve in System Settings',", "        title: 'Apruébalo en Ajustes del Sistema',"],
    [
      "        message: 'macOS will show a permission dialog attributed to CuaDriver. Approve it, then return here.'",
      "        message: 'macOS mostrará un diálogo de permisos a nombre de CuaDriver. Apruébalo y vuelve aquí.'"
    ],
    ['        Checking Computer Use status…\n', '        Comprobando el uso del ordenador…\n'],
    [
      '        Computer Use isn&apos;t supported on this platform ({status.platform}).\n',
      '        El uso del ordenador no está disponible en esta plataforma ({status.platform}).\n'
    ],
    [
      '        Install the cua-driver backend below to drive this machine.\n',
      '        Instala abajo el backend cua-driver para controlar este equipo.\n'
    ],
    [
      "{status.can_grant && ' Then grant Accessibility and Screen Recording here.'}",
      "{status.can_grant && ' Después concede aquí Accesibilidad y Grabación de pantalla.'}"
    ],
    [
      '              Grants attach to CuaDriver&apos;s own identity (com.trycua.driver), not Hermes — so the dialog is\n' +
        '              attributed to the process that drives your Mac.\n',
      '              Los permisos van a la identidad propia de CuaDriver (com.trycua.driver), no a Janitor: por eso el\n' +
        '              diálogo nombra al proceso que controla tu Mac.\n'
    ],
    ['          Recheck\n', '          Volver a comprobar\n'],
    [
      'hint="Lets cua-driver post clicks, keystrokes, and read the accessibility tree."',
      'hint="Permite a cua-driver hacer clics, pulsar teclas y leer el árbol de accesibilidad."'
    ],
    ['hint="Lets cua-driver capture screenshots of app windows."', 'hint="Permite a cua-driver capturar las ventanas de las apps."'],
    [
      "{status.ready === true ? 'Ready' : status.ready === false ? 'Not ready' : 'Unknown'}",
      "{status.ready === true ? 'Listo' : status.ready === false ? 'No está listo' : 'Desconocido'}"
    ],
    [
      '          Computer Use is ready. Ask the agent to capture an app and click around.\n',
      '          El uso del ordenador está listo. Pide al agente que capture una app y haga clic en ella.\n'
    ],
    ["{granting ? 'Waiting for approval…' : 'Grant permissions'}", "{granting ? 'Esperando la aprobación…' : 'Conceder permisos'}"]
  ]
}

// Files with brand text that stay as they are, and why.
export const ALLOWLISTED_FILES = {
  'electron/portal-session.ts': 'Hermes Cloud / Nous Portal sign-in: third-party service names (plan 2.8).'
}

// Literals with "Hermes" that were reviewed and intentionally left.
export const KEPT_LITERALS = [
  ['electron/main.ts', "process.env.HERMES_DESKTOP_APP_NAME", 'env var name (core, directive #1)'],
  ['electron/main.ts', "label: `Hermes source at ${...}`", 'dev-checkout backend label, logs only'],
  ['electron/main.ts', "label: `existing Hermes CLI at ${hermesCommand}`", 'PATH adoption is disabled by P3 (only HERMES_DESKTOP_HERMES reaches it)'],
  ['electron/main.ts', "label: 'Hermes Agent not installed yet; bootstrap required'", 'sentinel label, logs only'],
  ['electron/main.ts', "label: `Hermes backend for profile \"${profile}\"`", 'pool backend label, logs only'],
  ['electron/terminal-ipc.ts', "env.TERM_PROGRAM = 'Hermes'", 'environment value read by shells, not shown'],
  ['electron/bootstrap-failure-copy.ts', 'Details:', 'parse marker split by src/components/desktop-install-overlay.tsx'],
  ['src/components/chat/intro.tsx', "headline: 'What should Hermes look at?'", 'headline copy is parsed but never rendered (only the wordmark and the i18n body are)']
]
