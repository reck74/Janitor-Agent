// Spanish catalog overrides (patch P10, tasks F1-10 and F10-43; directive #17).
//
// Since v1.0 the Spanish catalog is a partial overlay (es.ts + the es_*.ts
// modules it composes, merged over English by defineLocale), so a key es
// lacks renders in English silently. P10 writes these Spanish values into
// es.ts at build time, BEFORE the P6 brand rules (so the guard sees them too):
// a value es.ts itself holds is replaced in place, everything else goes into
// one object merged over the overlay (scripts/catalog-overrides.mjs). Each
// entry pins the English text it translates:
//   - the composed English catalog must still hold `en` at `path` — if
//     upstream rewrites or removes it, the build fails naming the path, so the
//     Spanish is reviewed instead of silently going stale;
//   - the composed Spanish catalog either lacks the key or holds `from`
//     (defaults to `en`: an untranslated copy). Any other current value means
//     upstream translated or changed it: the build fails so the override is
//     dropped or revised.
//
// `es` is a string, or a function with English's arguments for leaves that
// are functions (`en` then pins every literal of the leaf, joined with ' | ').
// Terms follow the Spanish catalog (Configuración, Atajos de teclado,
// navegador integrado, dictado, Correo electrónico, gateway, backend).

export const ES_OVERRIDES = [
  // F10-49b: live voice copy without the Nous account route, which the build hides
  // (P18-no-nous-voice-route; plan 2.2). The other routes are named as they are.
  {
    path: 'composer.voiceEngineLiveNeedsKey',
    en: 'GPT-Live: sign in to Nous or ChatGPT, or add an OpenAI API key',
    from: 'GPT-Live: inicia sesión en Nous o ChatGPT, o añade una clave API de OpenAI',
    es: 'GPT-Live: inicia sesión con ChatGPT o añade una clave API de OpenAI'
  },
  {
    path: 'composer.voiceEngineNotInNous',
    en: 'GPT-Live runs on your Nous account (paid access), your ChatGPT sign-in or an OpenAI key; the other live voices run on your own xAI, Google or ElevenLabs account. Speech-to-text + Hermes voice works with Nous.',
    from: 'GPT-Live usa tu cuenta de Nous (acceso de pago), tu sesión de ChatGPT o una clave de OpenAI; las demás voces en vivo usan tu propia cuenta de xAI, Google o ElevenLabs. La transcripción + la voz de Hermes funcionan con Nous.',
    es: 'GPT-Live usa tu sesión de ChatGPT o una clave de OpenAI; las demás voces en vivo usan tu propia cuenta de xAI, Google o ElevenLabs. La voz a texto con la voz de Janitor funciona con los proveedores que configures.'
  },
  {
    path: 'composer.voiceAccessDescription',
    en: "Live voices run on your subscription sign-in, your own API key or (GPT-Live) your Nous account. Under Auto your own sign-in goes first, then your API key, then Nous credits, each used when the one before can\\'t take the call.",
    from: 'Las voces en vivo usan tu suscripción, tu propia clave API o (GPT-Live) tu cuenta de Nous. En Auto va primero tu propia suscripción, luego tu clave API y luego los créditos de Nous, cada uno cuando el anterior no puede atender la llamada.',
    es: 'Las voces en vivo usan tu suscripción o tu propia clave API. En Auto va primero tu propia suscripción y luego tu clave API, cada una cuando la anterior no puede atender la llamada.'
  },
  {
    path: 'settings.config.alwaysExternalLinksTitle',
    en: 'Always open links in external browser',
    es: 'Abrir siempre los enlaces en el navegador externo'
  },
  {
    path: 'settings.config.alwaysExternalLinksDesc',
    en: 'Open every link you click in your system browser instead of the in-app browser. "Open in in-app browser" in the right-click menu still works.',
    es: 'Abre cada enlace en el navegador del sistema en lugar del navegador integrado. “Abrir en el navegador integrado” del menú contextual sigue funcionando.'
  },
  {
    path: 'cron.deliveryLabels.email',
    en: 'Email',
    es: 'Correo electrónico'
  },
  {
    path: 'settings.subpages.modelMoa',
    en: 'Mixture of Agents',
    es: 'Mezcla de agentes (MoA)'
  },
  {
    path: 'settings.model.moaTitle',
    en: 'Mixture of Agents',
    es: 'Mezcla de agentes (MoA)'
  },
  {
    // F1-08: no visible string may call Nous "the recommended way" to use
    // Janitor. The featured Nous row is gone (P9-featured-id); this keeps the
    // copy honest if anything still renders it.
    path: 'onboarding.featuredPitch',
    en: 'One subscription, 300+ frontier models — the recommended way to run Hermes',
    from: 'Una suscripción, más de 300 modelos frontier: la forma recomendada de usar Hermes',
    es: 'Inicia sesión con una cuenta de Nous Portal para usar sus modelos.'
  },
  {
    // SSH mode looks for an upstream `hermes` executable on the remote and
    // runs it with the remote's ~/.hermes (electron/remote-lifecycle.ts,
    // locateHermes / buildSpawnCommand); the fork's installer only creates
    // `janitor`. New SSH connections are not offered (P9-ssh-mode-card); this
    // is what an existing SSH setup reads instead of "install Hermes from
    // hermes-agent.nousresearch.com".
    path: 'settings.gateway.sshErrNotInstalled',
    en: 'Hermes is not installed on the remote host. Install it there (curl -fsSL https://hermes-agent.nousresearch.com/install.sh | sh) or set the Hermes path.',
    from: 'Hermes no está instalado en el host remoto. Instálalo allí (curl -fsSL https://hermes-agent.nousresearch.com/install.sh | sh) o indica la ruta de Hermes.',
    es: 'La conexión por SSH no está soportada todavía en Janitor: no hay en el host remoto un motor que la app sepa arrancar. Usa la conexión local.'
  },
  {
    // F1-19: SSH (P9-ssh-mode-card) and Cloud (P9-cloud-*) are not offered in
    // the Janitor build; the header of Saved connections must not promise them.
    path: 'settings.connections.intro',
    en: 'Manage this device and every Hermes gateway it can reach through remote, SSH, or Cloud connections.',
    from: 'Gestiona este dispositivo y cada gateway de Hermes al que puede llegar mediante conexiones remotas, SSH o Cloud.',
    es: 'Gestiona este equipo y cada gateway de Janitor al que llega por conexión remota.'
  },
  // F1-19: palette descriptions that repeated the usage hint in English
  // (`<level>`, `[name...]`); the Spanish hint now follows from brand/palette.mjs.
  {
    path: 'composer.commandDescs./reasoning',
    en: 'Reasoning effort or display [<level> [--global]|show|hide|full|clamp]',
    from: 'Esfuerzo o visualización del razonamiento [<level> [--global]|show|hide|full|clamp]',
    es: 'Esfuerzo del razonamiento o cómo se muestra'
  },
  {
    path: 'composer.commandDescs./wake',
    en: 'Control the desktop wake-word listener [on|off|status]',
    from: 'Controlar la escucha de la palabra de activación del escritorio [on|off|status]',
    es: 'Controlar la escucha de la palabra de activación'
  },
  {
    path: 'composer.commandDescs./tools',
    en: 'Manage tools: /tools [list|disable|enable] [name...]',
    from: 'Gestionar herramientas: /tools [list|disable|enable] [name...]',
    es: 'Gestionar herramientas: listar, activar o desactivar'
  },
  {
    path: 'composer.commandDescs./browser',
    en: 'Manage the agent browser [connect|disconnect|status]',
    from: 'Gestionar el navegador del agente [connect|disconnect|status]',
    es: 'Gestionar el navegador del agente'
  },
  {
    // Same term as settings.model.moaTitle above.
    path: 'composer.commandDescs./moa',
    en: 'Run one prompt through the default Mixture of Agents preset, then restore your model',
    from: 'Ejecutar un prompt con el preajuste predeterminado de Mixture of Agents y luego restaurar tu modelo',
    es: 'Ejecutar un prompt con el preajuste predeterminado de Mezcla de agentes (MoA) y luego restaurar tu modelo'
  },
  // F10-43 (v1.0.4): keys upstream's es overlay lacks (its overlay-gaps.json
  // lists them), so they rendered in English. Functions keep English's
  // arguments; `en` pins every literal of the leaf, joined with ' | '.
  // settings.backup.intro drops the Hermes Cloud half: that transfer is
  // hidden (D6) and stays in ENGLISH_FALLBACK below.
  {
    path: 'externalOpenFailed.title',
    en: 'Couldn’t open this link',
    es: 'No se pudo abrir este enlace'
  },
  {
    path: 'externalOpenFailed.message',
    en: 'No browser is registered to open this address. Copy the link and open it manually.',
    es: 'No hay ningún navegador registrado para abrir esta dirección. Copia el enlace y ábrelo a mano.'
  },
  {
    path: 'externalOpenFailed.copyUrl',
    en: 'Copy link',
    es: 'Copiar enlace'
  },
  {
    path: 'externalOpenFailed.close',
    en: 'Close',
    es: 'Cerrar'
  },
  {
    path: 'externalOpenFailed.missing.title',
    en: 'File not found',
    es: 'Archivo no encontrado'
  },
  {
    path: 'externalOpenFailed.missing.message',
    en: 'This file does not exist — it may have been deleted or moved, or it lives on another machine.',
    es: 'Este archivo no existe: puede que se haya borrado o movido, o que esté en otra máquina.'
  },
  {
    path: 'sandbox.starting',
    en: 'Starting sandbox…',
    es: 'Iniciando el sandbox…'
  },
  {
    path: 'sandbox.stopping',
    en: 'Stopping sandbox…',
    es: 'Deteniendo el sandbox…'
  },
  {
    path: 'sandbox.restarting',
    en: 'Restarting sandbox…',
    es: 'Reiniciando el sandbox…'
  },
  {
    path: 'gatewayAutostart.sectionTitle',
    en: 'Startup',
    es: 'Inicio'
  },
  {
    path: 'gatewayAutostart.title',
    en: 'Run Hermes in the background at login',
    es: 'Ejecutar Janitor en segundo plano al iniciar sesión'
  },
  {
    path: 'gatewayAutostart.tooltip',
    en: 'Routines and phone connections work without opening the app. If this is off, open Hermes after you log in to use them.',
    es: 'Las rutinas y las conexiones con el móvil funcionan sin abrir la app. Si está desactivado, abre Janitor después de iniciar sesión para usarlas.'
  },
  {
    path: 'gatewayAutostart.changeLater',
    en: 'You can change this anytime in Settings → Gateway.',
    es: 'Puedes cambiarlo cuando quieras en Configuración → Gateway.'
  },
  {
    path: 'gatewayAutostart.infoLabel',
    en: 'About running Hermes in the background',
    es: 'Sobre ejecutar Janitor en segundo plano'
  },
  {
    path: 'gatewayAutostart.status.updating',
    en: 'Updating…',
    es: 'Actualizando…'
  },
  {
    path: 'gatewayAutostart.status.activeLaunchd',
    en: 'Active · macOS LaunchAgent',
    es: 'Activo · LaunchAgent de macOS'
  },
  {
    path: 'gatewayAutostart.status.activeSystemd',
    en: 'Active · systemd user service',
    es: 'Activo · servicio de usuario de systemd'
  },
  {
    path: 'gatewayAutostart.status.activeWindows',
    en: 'Active · Windows login startup',
    es: 'Activo · inicio de sesión de Windows'
  },
  {
    path: 'gatewayAutostart.status.activeGeneric',
    en: 'Active · login service installed',
    es: 'Activo · servicio de inicio de sesión instalado'
  },
  {
    path: 'gatewayAutostart.applyFailed',
    en: 'Couldn\'t turn on running in the background. You can change this later in Settings.',
    es: 'No se pudo activar la ejecución en segundo plano. Puedes cambiarlo más tarde en Configuración.'
  },
  {
    path: 'gatewayAutostart.loadFailed',
    en: 'Couldn\'t read the background setting',
    es: 'No se pudo leer el ajuste de segundo plano'
  },
  {
    path: 'gatewayAutostart.saveFailed',
    en: 'Couldn\'t change the background setting',
    es: 'No se pudo cambiar el ajuste de segundo plano'
  },
  {
    path: 'gatewayAutostart.unavailable.managed',
    en: 'Your system configuration manages this, so Hermes cannot change it here.',
    es: 'Lo gestiona la configuración de tu sistema, así que Janitor no puede cambiarlo aquí.'
  },
  {
    path: 'gatewayAutostart.unavailable.aliasUnavailable',
    en: 'Turn on the Hermes app execution alias in Windows Settings > Apps > Advanced app settings > App execution aliases, then try again.',
    es: 'Activa el alias de ejecución de la app Janitor en Configuración de Windows > Aplicaciones > Configuración avanzada de aplicaciones > Alias de ejecución de aplicaciones y vuelve a intentarlo.'
  },
  {
    path: 'gatewayAutostart.unavailable.container',
    en: 'Not available when Hermes runs in a container.',
    es: 'No está disponible cuando Janitor se ejecuta en un contenedor.'
  },
  {
    path: 'gatewayAutostart.unavailable.unsupported',
    en: 'This computer can\'t run Hermes in the background at login.',
    es: 'Este equipo no puede ejecutar Janitor en segundo plano al iniciar sesión.'
  },
  {
    path: 'appTour.sessions.title',
    en: 'Your chats',
    es: 'Tus chats'
  },
  {
    path: 'appTour.sessions.text',
    en: 'Every conversation lives here. Search, pin or reopen any of them.',
    es: 'Aquí vive cada conversación. Busca, fija o vuelve a abrir cualquiera.'
  },
  {
    path: 'appTour.composer.title',
    en: 'Ask here',
    es: 'Pregunta aquí'
  },
  {
    path: 'appTour.composer.text',
    en: 'Say what you want done. Type @ to bring in a file.',
    es: 'Di lo que quieres que se haga. Escribe @ para añadir un archivo.'
  },
  {
    path: 'appTour.newSession.title',
    en: 'Start fresh',
    es: 'Empieza de cero'
  },
  {
    path: 'appTour.newSession.text',
    en: 'A new session gets its own context. Use one per job.',
    es: 'Una sesión nueva tiene su propio contexto. Usa una por tarea.'
  },
  {
    path: 'appTour.model.title',
    en: 'Model picker',
    es: 'Selector de modelo'
  },
  {
    path: 'appTour.model.text',
    en: 'Chooses which model answers you.',
    es: 'Elige qué modelo te responde.'
  },
  {
    path: 'appTour.modelLocal',
    en: 'This computer can run one locally: Settings > Providers > Local Models.',
    es: 'Este equipo puede ejecutar uno en local: Configuración > Proveedores > Modelos locales.'
  },
  {
    path: 'appTour.capabilities.title',
    en: 'Capabilities',
    es: 'Capacidades'
  },
  {
    path: 'appTour.capabilities.text',
    en: 'Skills, tools and plugins Hermes can use. Add more here.',
    es: 'Skills, herramientas y plugins que Janitor puede usar. Añade más aquí.'
  },
  {
    path: 'appTour.messaging.title',
    en: 'Messaging',
    es: 'Mensajería'
  },
  {
    path: 'appTour.messaging.text',
    en: 'Reach Hermes from Telegram, Slack, Discord and more.',
    es: 'Habla con Janitor desde Telegram, Slack, Discord y más.'
  },
  {
    path: 'appTour.rightPane.title',
    en: 'The working pane',
    es: 'El panel de trabajo'
  },
  {
    path: 'appTour.rightPane.text',
    en: 'Opens files, terminal, review and the in-app browser on the right.',
    es: 'Abre a la derecha archivos, terminal, revisión y el navegador integrado.'
  },
  {
    path: 'boot.failure.webappTitle',
    en: 'Sign in to Hermes',
    es: 'Inicia sesión en Janitor'
  },
  {
    path: 'boot.failure.webappDescription',
    en: 'Run hermes webapp on this computer to sign this browser in.',
    es: 'Ejecuta janitor webapp en este equipo para iniciar sesión en este navegador.'
  },
  {
    path: 'boot.failure.bundledReinstallHint',
    en: 'This bundled install can’t repair itself from inside the app — reinstall the app to restore its backend.',
    es: 'Esta instalación integrada no puede repararse desde dentro de la app: reinstala la app para recuperar su backend.'
  },
  {
    path: 'boot.failure.reinstallApp',
    en: 'Reinstall the app',
    es: 'Reinstalar la app'
  },
  {
    path: 'notifications.compressDeferredDone',
    en: 'Context compression finished',
    es: 'Terminó la compresión del contexto'
  },
  {
    path: 'notifications.updateReadyMessageAppInstaller',
    en: 'A new version of Hermes is ready. Update now and Windows will finish it for you.',
    es: 'Hay una nueva versión de Janitor lista. Actualiza ahora y Windows la terminará de instalar.'
  },
  {
    path: 'keybinds.clear',
    en: 'Clear',
    es: 'Borrar'
  },
  {
    path: 'keybinds.actions.conversation.scrollPageUp',
    en: 'Scroll conversation up one page',
    es: 'Subir una página en la conversación'
  },
  {
    path: 'keybinds.actions.conversation.scrollPageDown',
    en: 'Scroll conversation down one page',
    es: 'Bajar una página en la conversación'
  },
  {
    path: 'settings.nav.plugins',
    en: 'Plugins',
    es: 'Plugins'
  },
  {
    path: 'settings.uninstallSection.managedBody',
    en: 'This install is managed by your system, so Hermes cannot remove itself.',
    es: 'Tu sistema gestiona esta instalación, así que Janitor no puede desinstalarse solo.'
  },
  {
    path: 'settings.uninstallSection.dataKept',
    en: 'Your config, chats, and secrets live in ${…}. Removing the app does not delete them.',
    es: path => `Tu configuración, chats y secretos están en ${path}. Quitar la app no los borra.`
  },
  {
    path: 'settings.uninstallSection.openAppsSettings',
    en: 'Open Apps settings',
    es: 'Abrir la configuración de aplicaciones'
  },
  {
    path: 'settings.localModels.downloadStatusRunning',
    en: 'Downloading',
    es: 'Descargando'
  },
  {
    path: 'settings.localModels.downloadSpeed',
    en: '${…}',
    es: rate => `${rate}`
  },
  {
    path: 'settings.localModels.downloadEta',
    en: '~${…} left',
    es: time => `quedan ~${time}`
  },
  {
    path: 'settings.localModels.downloadEtaSeconds',
    en: '${…} sec',
    es: count => `${count} s`
  },
  {
    path: 'settings.localModels.downloadEtaMinutes',
    en: '${…} min',
    es: count => `${count} min`
  },
  {
    path: 'settings.localModels.downloadEtaHours',
    en: '${…} h ${…} min | ${…} h',
    es: (hours, minutes) => (minutes ? `${hours} h ${minutes} min` : `${hours} h`)
  },
  {
    path: 'settings.localModels.downloadPausedLabel',
    en: 'Paused',
    es: 'En pausa'
  },
  {
    path: 'settings.localModels.downloadPauseAction',
    en: 'Pause',
    es: 'Pausar'
  },
  {
    path: 'settings.localModels.downloadResumeAction',
    en: 'Resume',
    es: 'Reanudar'
  },
  {
    path: 'settings.localModels.downloadPauseFailed',
    en: 'Couldn’t pause the download of ${…}',
    es: model => `No se pudo pausar la descarga de ${model}`
  },
  {
    path: 'settings.localModels.downloadResumeFailed',
    en: 'Couldn’t resume the download of ${…}',
    es: model => `No se pudo reanudar la descarga de ${model}`
  },
  {
    path: 'settings.billing.buyCredits.portalAction',
    en: 'Buy credits',
    es: 'Comprar créditos'
  },
  {
    path: 'settings.billing.state.paymentMethod.manageAction',
    en: 'Manage',
    es: 'Gestionar'
  },
  {
    path: 'settings.billing.state.paymentMethod.managePaymentMethodAction',
    en: 'Manage payment method',
    es: 'Gestionar el método de pago'
  },
  {
    path: 'skillDeepLink.installTitle',
    en: 'Install “${…}”?',
    es: (name) => `¿Instalar «${name}»?`
  },
  {
    path: 'skillDeepLink.installDescription',
    en: 'This skill will be available in new sessions. Only install sources you trust.',
    es: 'Esta skill estará disponible en las sesiones nuevas. Instala solo fuentes en las que confíes.'
  },
  {
    path: 'skillDeepLink.installTo',
    en: 'Install to',
    es: 'Instalar en'
  },
  {
    path: 'skillDeepLink.thisComputer',
    en: 'This computer',
    es: 'Este equipo'
  },
  {
    path: 'skillDeepLink.installing',
    en: 'Installing…',
    es: 'Instalando…'
  },
  {
    path: 'skillDeepLink.installComplete',
    en: '“${…}” installed',
    es: (name) => `«${name}» instalada`
  },
  {
    path: 'skillDeepLink.destinationChanged',
    en: 'The destination changed. Close this dialog and open the install link again.',
    es: 'El destino cambió. Cierra este diálogo y vuelve a abrir el enlace de instalación.'
  },
  {
    path: 'skillDeepLink.installed',
    en: 'Installed',
    es: 'Instalada'
  },
  {
    path: 'skillDeepLink.source',
    en: 'Source',
    es: 'Origen'
  },
  {
    path: 'skills.plugins.pluginOptions',
    en: 'Plugin options',
    es: 'Opciones del plugin'
  },
  {
    path: 'skills.plugins.updatesSection',
    en: 'Updates',
    es: 'Actualizaciones'
  },
  {
    path: 'skills.plugins.autoUpdateHint',
    en: 'Updates automatically on launch',
    es: 'Se actualiza automáticamente al abrir la app'
  },
  {
    path: 'skills.plugins.localFilesSection',
    en: 'Local Files',
    es: 'Archivos locales'
  },
  {
    path: 'skills.plugins.reloadLocalPlugins',
    en: 'Reload local plugins',
    es: 'Recargar plugins locales'
  },
  {
    path: 'skills.plugins.reloadLocalPluginsHint',
    en: 'Re-read manual edits from disk',
    es: 'Vuelve a leer del disco los cambios hechos a mano'
  },
  {
    path: 'skills.plugins.settingsForm.optional',
    en: '(optional)',
    es: '(opcional)'
  },
  {
    path: 'profiles.soulMissing',
    en: 'No SOUL.md file exists for this profile yet. Add instructions below and save to create one. Personality presets in config.yaml are managed separately.',
    es: 'Este perfil aún no tiene un archivo SOUL.md. Añade instrucciones abajo y guarda para crearlo. Los preajustes de personalidad de config.yaml se gestionan aparte.'
  },
  {
    path: 'composer.terminalSelectionMissingTitle',
    en: 'Terminal selection unavailable',
    es: 'Selección de terminal no disponible'
  },
  {
    path: 'composer.terminalSelectionMissingBody',
    en: 'Re-select the terminal lines (Ctrl/Cmd+L) before sending — this chip has no original text.',
    es: 'Vuelve a seleccionar las líneas de la terminal (Ctrl/Cmd+L) antes de enviar: este chip no tiene el texto original.'
  },
  {
    path: 'composer.queuedTerminalSelectionExpiredBody',
    en: 'This queued terminal selection is no longer available. Re-select the lines (Ctrl/Cmd+L) and queue the message again.',
    es: 'Esta selección de terminal en cola ya no está disponible. Vuelve a seleccionar las líneas (Ctrl/Cmd+L) y pon el mensaje en cola otra vez.'
  },
  {
    path: 'statusStack.coding.readOnlyScope',
    en: 'Read-only view — stage, revert, and commit apply to Uncommitted',
    es: 'Vista de solo lectura: preparar, revertir y hacer commit se aplican a Sin confirmar'
  },
  {
    path: 'updates.applyStatus.owed',
    en: 'Backend updated, but still owed: ${…}. Re-run \\`hermes update\\` to finish them.',
    es: steps => `El backend se actualizó, pero falta: ${steps}. Vuelve a ejecutar \`janitor update\` para terminarlo.`
  },
  {
    path: 'install.setupChoiceDescLocal',
    en: 'Install Hermes on this computer, or connect to a Hermes gateway you already run.',
    es: 'Instala Janitor en este equipo o conéctate a un gateway de Janitor que ya tengas en marcha.'
  },
  {
    path: 'install.useLocalTitle',
    en: 'Use Hermes on this computer',
    es: 'Usar Janitor en este equipo'
  },
  {
    path: 'install.useLocalDesc',
    en: 'A Hermes runtime is already installed here — start it with one click. Nothing downloads.',
    es: 'Ya hay un motor de Janitor instalado aquí: arráncalo con un clic. No se descarga nada.'
  },
  {
    path: 'install.bundledLocalDesc',
    en: 'Use the Hermes runtime included with this app — the bundled backend is the local install.',
    es: 'Usa el motor de Janitor incluido en esta app: el backend integrado es la instalación local.'
  },
  {
    path: 'shell.statusbar.releaseAvailable',
    en: 'Version ${…} is available.',
    es: (tag) => `La versión ${tag} está disponible.`
  },
  {
    path: 'shell.statusbar.backend',
    en: 'Backend',
    es: 'Backend'
  },
  {
    path: 'shell.statusbar.messagingStopped',
    en: 'messaging stopped',
    es: 'mensajería detenida'
  },
  {
    path: 'shell.statusbar.messagingDegraded',
    en: '${…} down',
    es: name => `${name} caído`
  },
  {
    path: 'shell.statusbar.togglePlanUsage',
    en: 'Plan usage',
    es: 'Uso del plan'
  },
  {
    path: 'shell.statusbar.planUsageTitle',
    en: '${…} of your plan\'s usage used${…} · open Billing |  · resets in ${…} | ',
    es: (used, resetsIn) => `${used} del uso de tu plan consumido${resetsIn ? ` · se reinicia en ${resetsIn}` : ''} · abrir Facturación`
  },
  {
    path: 'shell.statusbar.compressions',
    en: 'Compressions: ${…}',
    es: count => `Compresiones: ${count}`
  },
  {
    path: 'rightSidebar.terminalReadOnly',
    en: 'Read-only output',
    es: 'Salida de solo lectura'
  },
  {
    path: 'rightSidebar.terminalReadOnlyHelp',
    en: 'To answer prompts, stop the background command and run it in a new terminal. The new terminal opens a separate shell; it does not connect to this process.',
    es: 'Para responder a lo que pida, detén el comando en segundo plano y ejecútalo en una terminal nueva. La terminal nueva abre otro shell; no se conecta a este proceso.'
  },
  {
    path: 'rightSidebar.terminalOpenInteractive',
    en: 'Open new terminal',
    es: 'Abrir una terminal nueva'
  },
  {
    path: 'rightSidebar.terminalDropUploadFailed',
    en: 'Could not upload ${…}',
    es: name => `No se pudo subir ${name}`
  },
  {
    path: 'rightSidebar.terminalDropTooLargeTitle',
    en: 'Too large to upload',
    es: 'Demasiado grande para subirlo'
  },
  {
    path: 'rightSidebar.terminalDropTooLarge',
    en: 'Each file can be up to ${…}. Not uploaded: ${…}',
    es: (names, limit) => `Cada archivo puede ocupar hasta ${limit}. No se subió: ${names}`
  },
  {
    path: 'rightSidebar.terminalDropControlTitle',
    en: 'Not typed into the terminal',
    es: 'No se escribió en la terminal'
  },
  {
    path: 'rightSidebar.terminalDropControl',
    en: 'These names hold control characters the shell would act on as keys: ${…}',
    es: paths => `Estos nombres contienen caracteres de control que el shell interpretaría como teclas: ${paths}`
  },
  {
    path: 'preview.missingTarget',
    en: 'That path does not exist on this computer',
    es: 'Esa ruta no existe en este equipo'
  },
  {
    path: 'preview.missingTitle',
    en: 'File no longer exists',
    es: 'El archivo ya no existe'
  },
  {
    path: 'preview.missingBody',
    en: '${…} was deleted, moved, or its temporary location was cleared. This tab will not be restored on the next launch.',
    es: label => `${label} se borró, se movió o se vació su ubicación temporal. Esta pestaña no se restaurará en el próximo inicio.`
  },
  {
    path: 'assistant.thread.errorCodes.SESSION_OWNER_BUSY.title',
    en: 'Hermes is busy in this chat',
    es: 'Janitor está ocupado en este chat'
  },
  {
    path: 'assistant.thread.errorCodes.SESSION_OWNER_BUSY.body',
    en: 'Another turn is running here and your message could not join its queue. Nothing was sent. Retry once that turn ends.',
    es: 'Hay otro turno en marcha aquí y tu mensaje no pudo entrar en su cola. No se envió nada. Vuelve a intentarlo cuando termine ese turno.'
  },
  {
    path: 'assistant.thread.errorCodes.SESSION_OWNER_UNCONFIRMED.title',
    en: 'Your message may already be queued',
    es: 'Puede que tu mensaje ya esté en cola'
  },
  {
    path: 'assistant.thread.errorCodes.SESSION_OWNER_UNCONFIRMED.body',
    en: 'The gateway did not confirm your message in time. If it was queued, it runs once the earlier turn finishes or is resolved. Check the chat before sending it again.',
    es: 'El gateway no confirmó tu mensaje a tiempo. Si quedó en cola, se ejecutará cuando el turno anterior termine o se resuelva. Revisa el chat antes de enviarlo de nuevo.'
  },
  {
    path: 'assistant.approval.commandDetails',
    en: 'Command details',
    es: 'Detalles del comando'
  },
  {
    path: 'assistant.catalogInstall.requiresHermes',
    en: 'Hermes ${…}',
    es: range => `Janitor ${range}`
  },
  {
    path: 'assistant.catalogInstall.envVar',
    en: '${…} environment variable',
    es: name => `variable de entorno ${name}`
  },
  {
    path: 'assistant.catalogInstall.phase.downloading',
    en: 'Downloading…',
    es: 'Descargando…'
  },
  {
    path: 'assistant.catalogInstall.phase.python_packages',
    en: 'Installing Python packages…',
    es: 'Instalando paquetes de Python…'
  },
  {
    path: 'assistant.catalogInstall.phase.loading_tools',
    en: 'Loading its tools…',
    es: 'Cargando sus herramientas…'
  },
  {
    path: 'assistant.catalogInstall.serverNotConnected',
    en: 'MCP server ${…} not connected${…} | : ${…} | ',
    es: (server, reason) => `El servidor MCP ${server} no está conectado${reason ? `: ${reason}` : ''}`
  },
  {
    path: 'assistant.catalogInstall.notEnabled',
    en: 'Installed but not turned on',
    es: 'Instalado, pero sin activar'
  },
  {
    path: 'assistant.catalogInstall.missingEnv',
    en: 'Set ${…} to finish setup',
    es: names => `Define ${names} para terminar la configuración`
  },
  {
    path: 'assistant.catalogInstall.alreadyInstalled',
    en: 'Already installed; left as it is',
    es: 'Ya estaba instalado; se deja como está'
  },
  {
    path: 'desktop.slashCommandIgnoredTitle',
    en: 'Command not sent',
    es: 'Comando no enviado'
  },
  {
    path: 'desktop.slashCommandIgnoredBody',
    en: 'Slash commands cannot be combined with attachments. Remove the attachment or send the command separately.',
    es: 'Los comandos con barra no se pueden combinar con adjuntos. Quita el adjunto o envía el comando por separado.'
  },
  {
    path: 'desktop.zoomIn',
    en: 'Zoom in',
    es: 'Acercar'
  },
  {
    path: 'desktop.zoomOut',
    en: 'Zoom out',
    es: 'Alejar'
  },
  {
    path: 'desktop.resetZoom',
    en: 'Reset zoom',
    es: 'Restablecer zoom'
  },
  {
    path: 'catalog.add',
    en: 'Add',
    es: 'Añadir'
  },
  {
    path: 'catalog.added',
    en: 'Added',
    es: 'Añadido'
  },
  {
    path: 'catalog.discover',
    en: 'Discover',
    es: 'Descubrir'
  },
  {
    path: 'catalog.featured',
    en: 'Featured',
    es: 'Destacados'
  },
  {
    path: 'catalog.explorePlugins',
    en: 'Explore plugins',
    es: 'Explorar plugins'
  },
  {
    path: 'catalog.exploreSkills',
    en: 'Explore skills',
    es: 'Explorar skills'
  },
  {
    path: 'catalog.mostStarred',
    en: 'Most starred',
    es: 'Más estrellas'
  },
  {
    path: 'catalog.newest',
    en: 'Newest',
    es: 'Más recientes'
  },
  {
    path: 'catalog.recentlyUpdated',
    en: 'Recently updated',
    es: 'Actualizados hace poco'
  },
  {
    path: 'catalog.mostUsed',
    en: 'Most used',
    es: 'Más usados'
  },
  {
    path: 'catalog.updateAvailable',
    en: 'Update',
    es: 'Actualizar'
  },
  {
    path: 'catalog.updatesAvailable',
    en: 'Updates · ${…}',
    es: (count) => `Actualizaciones · ${count}`
  },
  {
    path: 'catalog.alphabetical',
    en: 'Name',
    es: 'Nombre'
  },
  {
    path: 'catalog.sortBy',
    en: 'Sort by',
    es: 'Ordenar por'
  },
  {
    path: 'catalog.seeAll',
    en: 'See all',
    es: 'Ver todo'
  },
  {
    path: 'catalog.related',
    en: 'More like this',
    es: 'Más como este'
  },
  {
    path: 'catalog.tags',
    en: 'Tags',
    es: 'Etiquetas'
  },
  {
    path: 'catalog.screenshots',
    en: 'Screenshots',
    es: 'Capturas'
  },
  {
    path: 'catalog.listView',
    en: 'List view',
    es: 'Vista de lista'
  },
  {
    path: 'catalog.cardView',
    en: 'Card view',
    es: 'Vista de tarjetas'
  },
  {
    path: 'catalog.installTitle',
    en: 'Install “${…}”?',
    es: (name) => `¿Instalar «${name}»?`
  },
  {
    path: 'catalog.installDescription',
    en: 'This skill will be available in new sessions. Only install sources you trust.',
    es: 'Esta skill estará disponible en las sesiones nuevas. Instala solo fuentes en las que confíes.'
  },
  {
    path: 'catalog.installTo',
    en: 'Install to',
    es: 'Instalar en'
  },
  {
    path: 'catalog.thisComputer',
    en: 'This computer',
    es: 'Este equipo'
  },
  {
    path: 'catalog.installing',
    en: 'Installing…',
    es: 'Instalando…'
  },
  {
    path: 'catalog.installComplete',
    en: '“${…}” installed',
    es: (name) => `«${name}» instalado`
  },
  {
    path: 'catalog.destinationChanged',
    en: 'The destination changed. Close this dialog and open the install link again.',
    es: 'El destino cambió. Cierra este diálogo y vuelve a abrir el enlace de instalación.'
  },
  {
    path: 'catalog.install',
    en: 'Install',
    es: 'Instalar'
  },
  {
    path: 'catalog.installed',
    en: 'Installed',
    es: 'Instalado'
  },
  {
    path: 'catalog.searchSkills',
    en: 'Search skills',
    es: 'Buscar skills'
  },
  {
    path: 'catalog.searchPlugins',
    en: 'Search plugins',
    es: 'Buscar plugins'
  },
  {
    path: 'catalog.allSources',
    en: 'All sources',
    es: 'Todos los orígenes'
  },
  {
    path: 'catalog.allCategories',
    en: 'All categories',
    es: 'Todas las categorías'
  },
  {
    path: 'catalog.about',
    en: 'About',
    es: 'Acerca de'
  },
  {
    path: 'catalog.author',
    en: 'Author',
    es: 'Autor'
  },
  {
    path: 'catalog.source',
    en: 'Source',
    es: 'Origen'
  },
  {
    path: 'catalog.category',
    en: 'Category',
    es: 'Categoría'
  },
  {
    path: 'catalog.version',
    en: 'Version',
    es: 'Versión'
  },
  {
    path: 'catalog.platforms',
    en: 'Platforms',
    es: 'Plataformas'
  },
  {
    path: 'catalog.requires',
    en: 'Requires',
    es: 'Requiere'
  },
  {
    path: 'catalog.tools',
    en: 'Tools',
    es: 'Herramientas'
  },
  {
    path: 'catalog.hooks',
    en: 'Hooks',
    es: 'Hooks'
  },
  {
    path: 'catalog.middleware',
    en: 'Middleware',
    es: 'Middleware'
  },
  {
    path: 'catalog.commands',
    en: 'Commands',
    es: 'Comandos'
  },
  {
    path: 'catalog.license',
    en: 'License',
    es: 'Licencia'
  },
  {
    path: 'catalog.addedDate',
    en: 'Added',
    es: 'Añadido'
  },
  {
    path: 'catalog.updatedDate',
    en: 'Updated',
    es: 'Actualizado'
  },
  {
    path: 'catalog.repository',
    en: 'Repository',
    es: 'Repositorio'
  },
  {
    path: 'catalog.documentation',
    en: 'Documentation',
    es: 'Documentación'
  },
  {
    path: 'catalog.noResults',
    en: 'No matches',
    es: 'Sin coincidencias'
  },
  {
    path: 'catalog.tryAnother',
    en: 'Try another search or clear your filters.',
    es: 'Prueba otra búsqueda o quita los filtros.'
  },
  {
    path: 'catalog.clearFilters',
    en: 'Clear filters',
    es: 'Quitar filtros'
  },
  {
    path: 'catalog.filters',
    en: 'Filters',
    es: 'Filtros'
  },
  {
    path: 'catalog.filtersActive',
    en: 'Filters (${…} active)',
    es: (count) => `Filtros (${count} activos)`
  },
  {
    path: 'catalog.sortedBy',
    en: 'Sort: ${…}',
    es: (label) => `Orden: ${label}`
  },
  {
    path: 'catalog.updatesFilter',
    en: 'Updates ${…}',
    es: (count) => `Actualizaciones ${count}`
  },
  {
    path: 'catalog.updateAllCount',
    en: 'Update all (${…})',
    es: (count) => `Actualizar todo (${count})`
  },
  {
    path: 'catalog.loadFailed',
    en: 'Could not load the catalog',
    es: 'No se pudo cargar el catálogo'
  },
  {
    path: 'catalog.retry',
    en: 'Try again',
    es: 'Reintentar'
  },
  {
    path: 'catalog.more',
    en: 'Show more',
    es: 'Mostrar más'
  },
  {
    path: 'catalog.pinned',
    en: 'Reviewed commit',
    es: 'Commit revisado'
  },
  {
    path: 'catalog.snapshotHint',
    en: 'From the Hermes catalog. Browsing never contacts source repositories.',
    es: 'Del catálogo de Janitor. Explorarlo nunca contacta con los repositorios de origen.'
  },
  {
    path: 'catalog.installHint',
    en: 'Review the source before installing. Changes apply to new sessions.',
    es: 'Revisa el origen antes de instalar. Los cambios se aplican a las sesiones nuevas.'
  },
  {
    path: 'catalog.results',
    en: '${…} result${…} |  | s',
    es: (count) => `${count.toLocaleString()} ${count === 1 ? 'resultado' : 'resultados'}`
  },
  {
    path: 'catalog.back',
    en: 'Back to results',
    es: 'Volver a los resultados'
  },
  {
    path: 'catalog.tier',
    en: 'Tier',
    es: 'Nivel'
  },
  {
    path: 'catalog.previousSlide',
    en: 'Previous featured',
    es: 'Destacado anterior'
  },
  {
    path: 'catalog.nextSlide',
    en: 'Next featured',
    es: 'Destacado siguiente'
  },
  {
    path: 'catalog.slideOf',
    en: '${…} of ${…}',
    es: (index, count) => `${index} de ${count}`
  },
  {
    path: 'catalog.tierLabels.official',
    en: 'Official',
    es: 'Oficial'
  },
  {
    path: 'catalog.tierLabels.verified',
    en: 'Verified',
    es: 'Verificado'
  },
  {
    path: 'catalog.tierLabels.community',
    en: 'Community',
    es: 'Comunidad'
  },
  {
    path: 'catalog.tiers.official.title',
    en: 'Official Plugins',
    es: 'Plugins oficiales'
  },
  {
    path: 'catalog.tiers.official.blurb',
    en: 'Built and maintained by Nous Research.',
    // F10-49b: the official plugins ship with the engine; the vendor is not a name the user meets.
    es: 'Vienen con el motor de Janitor y los mantiene su proyecto de origen.'
  },
  {
    path: 'catalog.tiers.verified.title',
    en: 'Verified Plugins',
    es: 'Plugins verificados'
  },
  {
    path: 'catalog.tiers.verified.blurb',
    en: 'From the company behind the integration, verified by Nous.',
    es: 'De la empresa que está detrás de la integración, verificados por el proyecto de origen.'
  },
  {
    path: 'catalog.moreToExplore',
    en: 'More to explore',
    es: 'Más para explorar'
  },
  {
    path: 'catalog.moreToExploreBlurb',
    en: 'Smaller corners of the catalog, all in one place.',
    es: 'Rincones más pequeños del catálogo, todos en un sitio.'
  },
  {
    path: 'catalog.skillsFor',
    en: 'Skills for ${…}.',
    es: (category) => `Skills de ${category.toLowerCase()}.`
  },
  {
    path: 'catalog.discoverKind',
    en: 'Discover ${…}',
    es: (kind) => `Descubrir ${kind}`
  },
  {
    path: 'catalog.developer.heading',
    en: 'Developer Mode',
    es: 'Modo desarrollador'
  },
  {
    path: 'catalog.developer.title',
    en: 'Build for Hermes',
    es: 'Desarrolla para Janitor'
  },
  {
    path: 'catalog.developer.pitch',
    en: 'Built a tool, connector, plugin, or Mod?',
    es: '¿Has creado una herramienta, un conector, un plugin o un mod?'
  },
  {
    path: 'catalog.developer.pitchFollowUp',
    en: 'Want to but don’t know how?',
    es: '¿Quieres hacerlo pero no sabes cómo?'
  },
  {
    path: 'catalog.developer.submit',
    en: 'Submit Mod',
    es: 'Enviar mod'
  },
  {
    path: 'catalog.developer.docs',
    en: 'Developer Docs',
    es: 'Documentación para desarrolladores'
  },
  {
    path: 'catalog.toolsets.mostUsed',
    en: 'Most used',
    es: 'Más usados'
  },
  {
    path: 'catalog.toolsets.mostUsedBlurb',
    en: 'The toolsets Hermes reaches for most on this profile.',
    es: 'Los conjuntos de herramientas que Janitor usa más en este perfil.'
  },
  {
    path: 'catalog.toolsets.essentials',
    en: 'Essentials',
    es: 'Imprescindibles'
  },
  {
    path: 'catalog.toolsets.essentialsBlurb',
    en: 'What most Hermes work runs on.',
    es: 'Sobre lo que funciona la mayor parte del trabajo de Janitor.'
  },
  {
    path: 'catalog.toolsets.toolCount',
    en: '${…} ${…} | tool | tools',
    es: (count) => `${count} ${count === 1 ? 'herramienta' : 'herramientas'}`
  },
  {
    path: 'catalog.toolsets.callCount',
    en: '${…} ${…} | call | calls',
    es: (count, calls) => `${count} ${calls === 1 ? 'llamada' : 'llamadas'}`
  },
  {
    path: 'catalog.toolsets.themes.work.label',
    en: 'Browse, work and automate',
    es: 'Navegar, trabajar y automatizar'
  },
  {
    path: 'catalog.toolsets.themes.work.blurb',
    en: 'Drive the browser and desktop, edit files, run code and schedule work.',
    es: 'Maneja el navegador y el escritorio, edita archivos, ejecuta código y programa tareas.'
  },
  {
    path: 'catalog.toolsets.themes.create.label',
    en: 'See, hear and create',
    es: 'Ver, oír y crear'
  },
  {
    path: 'catalog.toolsets.themes.create.blurb',
    en: 'Look at images and video, transcribe voice and generate media.',
    es: 'Mira imágenes y vídeo, transcribe voz y genera contenido multimedia.'
  },
  {
    path: 'catalog.toolsets.themes.recall.label',
    en: 'Memory and knowledge',
    es: 'Memoria y conocimiento'
  },
  {
    path: 'catalog.toolsets.themes.recall.blurb',
    en: 'What Hermes remembers, and the skills and history it can search.',
    es: 'Lo que Janitor recuerda, y las skills y el historial en los que puede buscar.'
  },
  {
    path: 'catalog.toolsets.themes.connect.label',
    en: 'Connect and reach out',
    es: 'Conectar y comunicarse'
  },
  {
    path: 'catalog.toolsets.themes.connect.blurb',
    en: 'Accounts, other agents, the smart home and search beyond the web.',
    es: 'Cuentas, otros agentes, la casa inteligente y búsquedas más allá de la web.'
  },
  {
    path: 'catalog.toolsets.themes.more.label',
    en: 'More tools',
    es: 'Más herramientas'
  },
  {
    path: 'catalog.toolsets.themes.more.blurb',
    en: 'Everything else this profile can switch on.',
    es: 'Todo lo demás que este perfil puede activar.'
  },
  {
    path: 'settings.backup.intro',
    en: 'Save this agent to a file, or carry it over to a Hermes Cloud agent.',
    es: 'Guarda este agente en un archivo.'
  },
  {
    path: 'settings.backup.backupCommand',
    en: 'Back up this agent',
    es: 'Hacer copia de seguridad de este agente'
  },
  {
    path: 'settings.backup.backupTitle',
    en: 'Back up this agent',
    es: 'Copia de seguridad de este agente'
  },
  {
    path: 'settings.backup.backupHelp',
    en: 'One file with everything: every profile, settings, memory, skills, schedules, chat history and keys. Keep it private.',
    es: 'Un archivo con todo: cada perfil, ajustes, memoria, skills, tareas programadas, historial de chats y claves. Guárdalo en privado.'
  },
  {
    path: 'settings.backup.backup',
    en: 'Back up',
    es: 'Hacer copia'
  },
  {
    path: 'settings.backup.backupRunning',
    en: 'Backing up…',
    es: 'Haciendo la copia…'
  },
  {
    path: 'settings.backup.backupSaved',
    en: 'Saved.',
    es: 'Guardada.'
  },
  {
    path: 'settings.backup.backupKept',
    en: 'Kept on the agent at ${…}',
    es: path => `Guardada en el agente, en ${path}`
  },
  {
    path: 'settings.backup.backupFailed',
    en: 'The backup did not finish',
    es: 'La copia de seguridad no terminó'
  },
  {
    path: 'settings.backup.cancel',
    en: 'Cancel',
    es: 'Cancelar'
  },
  {
    path: 'settings.backup.retry',
    en: 'Retry',
    es: 'Reintentar'
  }
]

// es.ts leaves whose value is legitimately identical to en.ts after the brand
// rules. Anything else identical to English (or missing from es.ts) fails the
// "Spanish everywhere" test with its key path. An entry that stops being
// identical also fails, so the list never rots.
export const IDENTICAL_TO_ENGLISH = [
  {
    reason: 'Same word in Spanish',
    paths: [
      'promptNotices.desktopCommands.error',
      'settings.appearance.redesign.product',
      'settings.model.subagents.routing.tierNormal',
      'settings.localModels.downloadEtaMinutes',
      'settings.localModels.downloadEtaHours',
      'common.error',
      'connectorsPage.card.state.serverError',
      'settings.mcp.statusError',
      'messaging.states.fatal',
      'install.error',
      'assistant.tool.statusError',
      'settings.subpages.appearanceGeneral',
      'settings.billing.summary.plan',
      'settings.billing.sections.plan',
      'profiles.colorFor',
      'sidebar.filter.manual',
      'shell.approvalMode.manual',
      'sidebar.terminal',
      'rightSidebar.terminal',
      'shell.statusbar.toggleTerminal',
      'sidebar.projects.ideaLabel',
      'settings.connections.kindLocal',
      'modelPicker.localDownloadsHeading',
      'interfaceMode.simple.label',
      'settings.uninstallSection.appLabel'
    ]
  },
  {
    reason: 'Term es.ts deliberately keeps in English (used the same way in its own prose)',
    paths: [
      'sidebar.filter.pullRequest', // es.ts prose: "abre un pull request"
      'simplifiedAgents.chats',
      'simplifiedAgents.chatCount',
      'simplifiedAgents.chatCount~2',
      'simplifiedAgents.chatCountAtLeast',
      'firstRun.beats.connectors',
      'firstRun.beats.plugins',
      'settings.nav.plugins',
      'settings.model.subagents.routing.plugin',
      'settings.model.subagents.routing.baseUrlRoute',
      'cron.scriptLabel',
      'cron.scriptBadge',
      'updates.versionDetailsCommit',
      'shell.gatewayMenu.machineSettings',
      'shell.statusbar.backend',
      'catalog.hooks',
      'catalog.middleware',
      'linearIssueLink.stateBacklog',
      'updates.channels.canary',
      'common.docs', // es.ts: "Abrir docs", "Docs de ${provider}"
      'settings.envActions.docs',
      'statusStack.coding.worktrees', // es.ts: "Nuevo worktree"
      'settings.mcp.capabilitySummary~3', // es.ts: "${prompts} prompts"
      'webhooks.fieldPrompt',
      'cron.promptLabel',
      'statusStack.control.loopPromptLabel',
      'skills.tabSkills',
      'webhooks.fieldSkills',
      'profiles.skillsLabel',
      'profiles.skills~3',
      'profiles.skills~2',
      'shell.statusbar.contextUsagePanel.categories.skills',
      'assistant.catalogInstall.skill',
      'assistant.catalogInstall.kind.skill',
      'skills.tabPlugins',
      'assistant.catalogInstall.kind.plugin',
      'connectorsPage.card.kindPlugin',
      'common.bots',
      'commandCenter.sharedGatewayRestarted~2',
      'commandCenter.sharedGatewayRestarted~3',
      'shell.gatewayMenu.gateway',
      'shell.statusbar.gateway',
      'shell.statusbar.backendLabel',
      'shell.statusbar.commit',
      'assistant.catalogInstall.commitLabel',
      'sidebar.filter.tokens',
      'agents.tokens',
      'artifacts.chat',
      'settings.sections.chat',
      'sidebar.row.untitledChat',
      'profiles.env',
      'assistant.tool.prefixes.web'
    ]
  },
  {
    reason: 'Acronyms and protocol names',
    paths: [
      'connectorsPage.add.typeStdio',
      'connectorsPage.add.url',
      'connectorsPage.add.authOauth',
      'settings.nav.mcp',
      'settings.model.tasks.mcp.label',
      'shell.statusbar.contextUsagePanel.categories.mcp',
      'settings.connections.kindSsh',
      'shell.statusbar.connectionSsh',
      'shell.statusbar.connectionSshTooltip',
      'artifacts.colLocationLink',
      'composer.url',
      'settings.vault.cvcField',
      'shell.statusbar.systemResources.ram',
      'updates.pidLabel',
      'shell.statusbar.cron',
      'shell.statusbar.webhooks',
      'desktop.yoloTitle',
      'settings.gateway.sshHostTitle',
      'settings.gateway.sshHostPickTitle'
    ]
  },
  {
    reason: 'Product, service or model names',
    paths: [
      'settings.model.subagents.routing.daybreakLabel',
      'shell.modelOptions.daybreak',
      'shell.modelOptions.ultrafast',
      'messaging.relayLink.title',
      'webhooks.signatureOptions.github',
      'webhooks.signatureOptions.gitlab',
      'webhooks.signatureOptions.linear',
      'composer.voiceEngineGeminiLiveShort',
      'composer.voiceEngineElevenLabsLiveShort',
      'composer.voiceEngineGrokLiveShort',
      'updates.versionDetailsDistributionStore',
      'sendDiagnostics.links.discord',
      'webhooks.deliverOptions.telegram',
      'webhooks.deliverOptions.discord',
      'webhooks.deliverOptions.slack',
      'cron.deliveryLabels.telegram',
      'cron.deliveryLabels.discord',
      'cron.deliveryLabels.slack',
      'skills.provenance.hub',
      'composer.voiceEngineLiveShort',
      'freeTier.providerName',
      'freeTier.statusLabel',
      'onboarding.pro',
      'modelPicker.pro',
      'shell.modelOptions.ultra',
      // Third-party service, allowlisted by the brand rules (plan 2.8); its
      // entry points are hidden by P9-cloud-*.
      'settings.connections.kindCloud',
      'settings.gateway.cloudTitle',
      'shell.statusbar.connectionCloudTooltip'
    ]
  },
  {
    reason: 'Placeholders and example values (hostnames, ids, URLs)',
    paths: [
      'settings.gateway.webappOauthPaste.placeholder',
      'settings.vault.originPlaceholder',
      'settings.appearance.installPlaceholder',
      'settings.customEndpoints.namePlaceholder',
      'settings.connections.labelPlaceholder',
      'messaging.fieldCopy.MATTERMOST_URL.placeholder',
      'messaging.fieldCopy.MATRIX_HOMESERVER.placeholder',
      'messaging.fieldCopy.MATRIX_USER_ID.placeholder',
      'messaging.fieldCopy.SIGNAL_HTTP_URL.placeholder',
      'profiles.remoteOverride.urlPlaceholder',
      'composer.urlPlaceholder',
      'install.remoteUrlPlaceholder'
    ]
  },
  {
    reason: '"Auto" is the Spanish UI word too',
    paths: [
      'settings.appearance.tabStripAuto',
      'settings.appearance.textDirection.auto',
      'settings.customEndpoints.contextPlaceholder',
      'profiles.autoColor'
    ]
  }
]

export const IDENTICAL_PATHS = new Set(IDENTICAL_TO_ENGLISH.flatMap(group => group.paths))

// English leaves Spanish deliberately leaves to the English fallback: keys
// es lacks that render only on surfaces the Janitor build hides. Each group
// says which patch hides them; an entry whose key es gains (or English drops)
// fails as stale.
export const ENGLISH_FALLBACK = [
  {
    reason:
      'Transfer of this agent to a Hermes Cloud agent (Nous account): decision D6 of the v1.0.4 plan hides Cloud and Nous sign-in (task F10-44) instead of translating it; the local backup half of the page is translated above.',
    paths: [
      'settings.backup.transferCommand',
      'settings.backup.transferTitle',
      'settings.backup.transferHelp',
      'settings.backup.signInTitle',
      'settings.backup.signInHelp',
      'settings.backup.signIn',
      'settings.backup.signInWebappHelp',
      'settings.backup.openProviders',
      'settings.backup.pickOrg',
      'settings.backup.chooseAgent',
      'settings.backup.provisioning',
      'settings.backup.down',
      'settings.backup.noAgentsTitle',
      'settings.backup.noAgentsHelp',
      'settings.backup.openPortal',
      'settings.backup.newAgentTitle',
      'settings.backup.newAgentHelp',
      'settings.backup.confirmTitle',
      'settings.backup.replacesTitle',
      'settings.backup.replaces',
      'settings.backup.keepsTitle',
      'settings.backup.keeps',
      'settings.backup.botNote',
      'settings.backup.undoNote',
      'settings.backup.acknowledge',
      'settings.backup.replace',
      'settings.backup.stepBackup',
      'settings.backup.stepUpload',
      'settings.backup.stepRestore',
      'settings.backup.doneTitle',
      'settings.backup.doneHelp',
      'settings.backup.botsOff',
      'settings.backup.routinesPaused',
      'settings.backup.gatewayDown',
      'settings.backup.undo',
      'settings.backup.undoing',
      'settings.backup.openAgent',
      'settings.backup.undoneTitle',
      'settings.backup.undoneHelp',
      'settings.backup.startAgain',
      'settings.backup.errorTitle',
      'settings.backup.partialHelp'
    ]
  },
  {
    reason: 'Offer to keep connected apps by creating a free Nous account: D6 hides account creation (F10-44).',
    paths: ['connectorOffer.heading', 'connectorOffer.body']
  }
]
