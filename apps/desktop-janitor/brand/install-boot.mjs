// First real install fixes (task F1-26, bitácora 2026-11-23; directive #17).
//
// P15 — false boot failure during the first-launch install (F1-26a). The
//   renderer's cold boot bounds desktop.getConnection() with
//   BACKEND_BOOT_WAIT_TIMEOUT_MS (180 s since Hermes v1.0, shared/src/desktop-wait-budgets.ts,
//   through withPausableTimeout, which only pauses for the default-plugins
//   phase), started when the window loads. On a first launch main's getConnection() does not settle
//   until the user picks «Instalar Janitor localmente» AND the installer
//   finishes (minutes), so 45 s after the window opened the renderer latched
//   "Timed out connecting to Hermes backend" (use-gateway-boot.ts boot()) and
//   BootFailureOverlay covered the install overlay. The latch (bootFailed)
//   then drops main's later progress, so the screen stayed failed after the
//   backend came up until «Reintentar». Upstream defect, still in v1.0.4:
//   upstream candidate.
//   Fix: the boot wait re-arms its budget while main reports an install in
//   progress, a pending setup choice, or an install that finished less than
//   one budget ago (janitorBootWaitVerdict); and a boot that still latched a
//   failure re-runs itself when the install completes
//   (janitorRetryBootAfterInstall).
// P16 — the runtime probes run the engine with HERMES_HOME (F1-26b).
//   backend-probes.ts execProbe spawns `python -c "import hermes_cli.config"`,
//   `<hermes> --version` and the installed launcher's --version probe
//   (source-backend.ts) with process.env, which has no HERMES_HOME, and the
//   engine then creates upstream's default ~/.hermes (SOUL.md included).
//   main.ts hands the probes the home it resolved, once, at startup; every
//   execProbe spawn carries it.
// P17 — Spanish install stage labels (F1-26d): the install overlay printed
//   the manifest's stage `name` ("python-deps" → "Python deps"). The labels
//   are the titles scripts/install.sh gives each stage in its manifest
//   (install-boot.test.mjs holds them equal); install.ps1 uses the same names.
// Plus Spanish for the renderer's boot timeouts and the cause classifier that
// reads them.
//
// The functions below are injected as their own source text
// (Function#toString), so what the tests call is byte-for-byte what ships:
// they must stay self-contained (no imports, no module constants).

/**
 * Should the renderer keep waiting for the backend after a boot budget ran
 * out? `bootstrap` is main's install snapshot (hermes:bootstrap:get), or null
 * when it could not be read. Returns { wait, reason }.
 */
export function janitorBootWaitVerdict(bootstrap, now, budgetMs) {
  if (!bootstrap || typeof bootstrap !== 'object') return { wait: false, reason: 'sin-estado' }
  // A failed install has its own screen; the boot failure is real.
  if (bootstrap.error) return { wait: false, reason: 'instalacion-fallida' }
  if (bootstrap.active) return { wait: true, reason: 'instalando' }
  // Main is waiting for the user to choose local install or remote.
  if (bootstrap.setupChoice) return { wait: true, reason: 'eligiendo' }

  const completedAt = bootstrap.completedAt

  // The backend starts right after the install: give it one full budget.
  if (typeof completedAt === 'number' && Number.isFinite(completedAt) && now - completedAt < budgetMs) {
    return { wait: true, reason: 'recien-instalado' }
  }

  return { wait: false, reason: 'sin-instalacion' }
}

/**
 * Should a boot that already concluded in failure run again because of this
 * install event? Only a completed install, only while the failure is the
 * current state of an unfinished boot, never during a connection switch.
 */
export function janitorRetryBootAfterInstall(eventType, state) {
  return (
    eventType === 'complete' &&
    Boolean(state) &&
    state.bootFailed === true &&
    state.bootCompleted !== true &&
    state.cancelled !== true &&
    state.switching !== true
  )
}

/** Spanish label for an installer stage name; null for an unknown stage (upstream formatting). */
export function janitorStageLabel(name) {
  // The stages of scripts/install.sh and scripts/install.ps1 (the same names on both).
  const labels = {
    prerequisites: 'Requisitos del sistema',
    repository: 'Descargar Janitor',
    venv: 'Preparar Python',
    'python-deps': 'Instalar dependencias de Python',
    config: 'Preparar el home de Janitor',
    products: 'Instalar el comando janitor y el TUI',
    setup: 'Elegir el proveedor de IA',
    gateway: 'Servicio en segundo plano',
    complete: 'Terminar la instalación'
  }

  return Object.prototype.hasOwnProperty.call(labels, name) ? labels[name] : null
}

export const BOOT_TIMEOUT_ES = 'Se agotó el tiempo de espera al conectar con el backend de Janitor'
export const RECONNECT_TIMEOUT_ES = 'Se agotó el tiempo de espera al reconectar con el backend de Janitor'

/**
 * Module-level TypeScript injected into use-gateway-boot.ts. Free names, all
 * module scope there: withTimeout, RECONNECT_ATTEMPT_TIMEOUT_MS, window.
 * janitorAwaitBackend(arm, …) re-arms upstream's own bounded wait (`arm`, the
 * withPausableTimeout call over the same dial) while an install keeps it open.
 */
/**
 * `fn`'s source with TypeScript parameter types, for a .ts/.tsx target: the
 * helpers stay plain JS here (the tests call them), the injected copy typechecks.
 */
export function typedSource(fn, signature, extra = []) {
  const source = fn.toString()
  const header = source.slice(0, source.indexOf(')') + 1)
  let typed = source.replace(header, `function ${fn.name}${signature}`)

  for (const [from, to] of extra) typed = typed.replace(from, to)

  return typed
}

export function bootWaitSource() {
  return [
    '// Janitor build (F1-26a): the cold-boot wait outlasts a first-launch install',
    '// (apps/desktop-janitor/brand/install-boot.mjs).',
    typedSource(janitorBootWaitVerdict, '(bootstrap: any, now: number, budgetMs: number): { wait: boolean; reason: string }'),
    '',
    typedSource(janitorRetryBootAfterInstall, '(eventType: string, state: any): boolean'),
    '',
    'async function janitorAwaitBackend<T>(arm: () => Promise<T>, budgetMs: number, message: string): Promise<T> {',
    '  for (;;) {',
    '    try {',
    '      return await arm()',
    '    } catch (error) {',
    "      if ((error as Error | null)?.name !== 'TimeoutError') {",
    '        throw error',
    '      }',
    '',
    '      // Bounded like every main-process round-trip (#93454); unreadable means no install.',
    '      const bootstrap = await withTimeout(',
    '        Promise.resolve(window.hermesDesktop?.getBootstrapState?.()),',
    '        RECONNECT_ATTEMPT_TIMEOUT_MS,',
    '        message',
    '      ).catch(() => null)',
    '',
    '      if (!janitorBootWaitVerdict(bootstrap, Date.now(), budgetMs).wait) {',
    '        throw error',
    '      }',
    '    }',
    '  }',
    '}',
    ''
  ].join('\n')
}

/** TypeScript injected into backend-probes.ts after PROBE_TIMEOUT_MS. */
export function probeHomeSource() {
  return [
    '',
    '// Janitor build (F1-26b): an engine probe without HERMES_HOME creates upstream\'s',
    '// default home. main.ts hands over the home it resolved at startup; every probe',
    '// spawn (execProbe) carries it.',
    'let janitorProbeHermesHome: string | null = null',
    '',
    'function janitorSetProbeHermesHome(home: string | null | undefined) {',
    '  janitorProbeHermesHome = home || null',
    '}',
    '',
    'function janitorProbeEnv(base: NodeJS.ProcessEnv | undefined): NodeJS.ProcessEnv {',
    '  const env: NodeJS.ProcessEnv = base ?? process.env',
    '',
    '  return janitorProbeHermesHome ? { ...env, HERMES_HOME: janitorProbeHermesHome } : env',
    '}',
    ''
  ].join('\n')
}

// F10-52: the Models page's «Reiniciar» (hermes:backend:recycle) restarts the
// local gateway through runGatewayEnsure with a 120 s client deadline. A client
// that outlives that deadline and its force-kill rejects with `${label} timed out`
// (label `hermes gateway restart`), and the renderer printed that English text
// (model-settings.tsx readableError, wiring.tsx notifyError). The label becomes
// Janitor's command and the rejection is said in Spanish. No classifier reads
// these messages: src/lib/local-gateway-ensure-failure.ts recognises only the
// `hermes gateway ensure` ones, which keep their label.
export const RESTART_LABEL = 'janitor gateway restart'

/** The Spanish message of a failed gateway restart (`label` is RESTART_LABEL). */
export function janitorRestartFailure(message, label) {
  if (message === `${label} timed out`) {
    return 'El gateway de Janitor no terminó de reiniciarse en 2 minutos. Vuelve a intentarlo; si se repite, cierra y abre la app.'
  }

  if (message === `${label} output exceeded limit`) {
    return 'El reinicio del gateway de Janitor devolvió una respuesta demasiado larga y se detuvo. Vuelve a intentarlo.'
  }

  if (message === `Could not run ${label}`) {
    return 'No se pudo ejecutar el reinicio del gateway de Janitor. Comprueba la instalación en Ajustes ▸ Acerca de.'
  }

  return message
}

export const INSTALL_BOOT_PATCHES = [
  // ---- P15: no false boot failure during the install ------------------------
  {
    id: 'P15-boot-wait-helpers',
    purpose: 'Define the install-aware boot wait (janitorBootWaitVerdict, janitorAwaitBackend) and the recovery rule',
    file: 'src/app/gateway/hooks/use-gateway-boot.ts',
    find: 'const BOOT_RETRY_BASE_DELAY_MS = 2_000\n',
    replace: `const BOOT_RETRY_BASE_DELAY_MS = 2_000\n\n${bootWaitSource()}`,
    count: 1
  },
  {
    id: 'P15-boot-wait-call',
    purpose: 'Cold boot: the getConnection() budget re-arms while an install is running, pending or just finished',
    file: 'src/app/gateway/hooks/use-gateway-boot.ts',
    find:
      '        const conn = await withPausableTimeout(\n' +
      '          first.dial,\n' +
      '          first.budgetMs,\n' +
      "          'Timed out connecting to Hermes backend',\n" +
      '          onChange => $desktopBoot.subscribe(onChange),\n' +
      "          () => $desktopBoot.get().phase === 'backend.default-plugins',\n" +
      '          undefined,\n' +
      '          bootAbort.signal\n' +
      '        )\n',
    replace:
      '        const conn = await janitorAwaitBackend(\n' +
      '          () =>\n' +
      '            withPausableTimeout(\n' +
      '              first.dial,\n' +
      '              first.budgetMs,\n' +
      `              '${BOOT_TIMEOUT_ES}',\n` +
      '              onChange => $desktopBoot.subscribe(onChange),\n' +
      "              () => $desktopBoot.get().phase === 'backend.default-plugins',\n" +
      '              undefined,\n' +
      '              bootAbort.signal\n' +
      '            ),\n' +
      '          first.budgetMs,\n' +
      `          '${BOOT_TIMEOUT_ES}'\n` +
      '        )\n',
    count: 1
  },
  {
    id: 'P15-boot-recover-on-install',
    purpose: 'A boot that latched a failure re-runs itself when the install completes (no «Reintentar» needed)',
    file: 'src/app/gateway/hooks/use-gateway-boot.ts',
    find: '    const offBootProgress = desktop.onBootProgress(payload => {\n',
    replace:
      '    // Janitor build (F1-26a): the install finished after this boot gave up.\n' +
      '    const offJanitorInstallDone = desktop.onBootstrapEvent?.(event => {\n' +
      '      const state = { bootFailed, bootCompleted, cancelled, switching: $gatewaySwitching.get() }\n' +
      '\n' +
      '      if (!janitorRetryBootAfterInstall(event?.type, state)) {\n' +
      '        return\n' +
      '      }\n' +
      '\n' +
      '      bootFailed = false\n' +
      '      bootRetryAttempt = 0\n' +
      '      clearBootRetryTimer()\n' +
      "      resumeDesktopBootForRetry(translateNow('boot.steps.startingDesktopConnection'))\n" +
      '      void boot()\n' +
      '    })\n' +
      '\n' +
      '    const offBootProgress = desktop.onBootProgress(payload => {\n',
    count: 1
  },
  {
    id: 'P15-boot-recover-cleanup',
    purpose: 'Unsubscribe the install listener with the rest of the boot effect',
    file: 'src/app/gateway/hooks/use-gateway-boot.ts',
    find: '      offBootProgress()\n',
    replace: '      offBootProgress()\n      offJanitorInstallDone?.()\n',
    count: 1
  },
  {
    id: 'P15-reconnect-timeout-es',
    purpose: 'Soft switch / reconnect timeout message in Spanish',
    file: 'src/app/gateway/hooks/use-gateway-boot.ts',
    find: "'Timed out reconnecting to Hermes backend'",
    replace: `'${RECONNECT_TIMEOUT_ES}'`,
    count: 2
  },
  {
    id: 'P15-request-timeout-es',
    purpose: 'Request-path reconnect timeout message in Spanish',
    file: 'src/app/gateway/hooks/use-gateway-request.ts',
    find: "'Timed out reconnecting to Hermes backend'",
    replace: `'${RECONNECT_TIMEOUT_ES}'`,
    count: 1
  },
  {
    id: 'P15-timeout-cause-es',
    purpose: 'Boot failure classifier: the Spanish timeout messages still read as «no respondió a tiempo»',
    file: 'src/components/boot-failure-cause.ts',
    find: "  ['timedOut', /timed out|timeout/i],\n",
    replace: "  ['timedOut', /timed out|timeout|tiempo de espera/i],\n",
    count: 1
  },

  // ---- P16: probes carry the Janitor home -----------------------------------
  {
    id: 'P16-probe-home-state',
    purpose: 'backend-probes.ts: probe environment with the home main resolved',
    file: 'electron/backend-probes.ts',
    find: 'const PROBE_TIMEOUT_MS = resolveProbeTimeoutMs()\n',
    replace: `const PROBE_TIMEOUT_MS = resolveProbeTimeoutMs()\n${probeHomeSource()}`,
    count: 1
  },
  {
    id: 'P16-probe-home-spawn',
    purpose:
      'execProbe: every runtime probe (import hermes_cli.config, <hermes> --version, the installed launcher --version) runs with HERMES_HOME',
    file: 'electron/backend-probes.ts',
    find: '      const child = spawn(command, args, options)\n',
    replace: '      const child = spawn(command, args, { ...options, env: janitorProbeEnv(options.env) }) // Janitor build (F1-26b)\n',
    count: 1
  },
  {
    id: 'P16-probe-home-export',
    purpose: 'Export the setter',
    file: 'electron/backend-probes.ts',
    find: 'export {\n  canImportHermesCli,\n',
    replace: 'export {\n  canImportHermesCli,\n  janitorSetProbeHermesHome,\n',
    count: 1
  },
  {
    id: 'P16-probe-home-main-import',
    purpose: 'main.ts imports the setter',
    file: 'electron/main.ts',
    find: "import { canImportHermesCli, PROBE_TIMEOUT_MS, shouldTrustHermesOverride, verifyHermesCli } from './backend-probes'\n",
    replace:
      'import {\n' +
      '  canImportHermesCli,\n' +
      '  janitorSetProbeHermesHome,\n' +
      '  PROBE_TIMEOUT_MS,\n' +
      '  shouldTrustHermesOverride,\n' +
      '  verifyHermesCli\n' +
      "} from './backend-probes'\n",
    count: 1
  },
  {
    id: 'P16-probe-home-main-set',
    purpose: 'main.ts hands the resolved home (~/.janitor after P1) to every runtime probe',
    file: 'electron/main.ts',
    find: "const HERMES_HOME: string = resolveMainHermesHome(app.getPath('home'))\n",
    replace:
      "const HERMES_HOME: string = resolveMainHermesHome(app.getPath('home'))\n" +
      'janitorSetProbeHermesHome(HERMES_HOME) // Janitor build (F1-26b): probes never create ~/.hermes\n',
    count: 1
  },

  // ---- the launcher's install directory, in either language ------------------
  // updater-process.ts reads the installation root from `<launcher> --version`.
  // With HERMES_HOME=~/.janitor the engine prints that line through Janitor's
  // Spanish catalog (janitor/locales/es.yaml version.install_dir, touchpoint in
  // hermes_cli/_startup_fast.py): «Directorio de instalación: <ruta>». The app
  // accepts both spellings, so the engine's language never hides the root
  // (ticket minting for command backends depends on it).
  {
    id: 'P16-install-directory-es',
    purpose: 'Launcher root probe: accept «Directorio de instalación:» as well as «Install directory:» in --version',
    file: 'electron/updater-process.ts',
    find: '  const reported: string | undefined = /^Install directory: (.+)$/m.exec(stdout)?.[1]?.trim()\n',
    replace:
      '  // Janitor build: the engine may print this line in Spanish (janitor/locales/es.yaml version.install_dir).\n' +
      '  const reported: string | undefined = /^(?:Install directory|Directorio de instalación): (.+)$/m.exec(stdout)?.[1]?.trim()\n',
    count: 1
  },

  // ---- P17: install stage labels in Spanish ---------------------------------
  {
    id: 'P17-stage-labels',
    purpose: 'Install overlay: Spanish label per installer stage (stage rows and «ahora: …»)',
    file: 'src/components/desktop-install-overlay.tsx',
    find: "function formatStageName(name: string): string {\n  // 'system-packages' -> 'System packages'; 'uv' stays 'uv'\n",
    replace:
      '// Janitor build (F1-26d): Spanish stage labels (apps/desktop-janitor/brand/install-boot.mjs).\n' +
      `${typedSource(janitorStageLabel, '(name: string): string | null', [['const labels = {', 'const labels: Record<string, string> = {']])}\n\n` +
      'function formatStageName(name: string): string {\n' +
      '  const janitorLabel = janitorStageLabel(name)\n' +
      '\n' +
      '  if (janitorLabel) {\n' +
      '    return janitorLabel\n' +
      '  }\n' +
      '\n' +
      "  // 'system-packages' -> 'System packages'; 'uv' stays 'uv'\n",
    count: 1
  },

  // ---- F10-52: gateway restart failures in Spanish ---------------------------
  {
    id: 'P15-restart-failure-helper',
    purpose: 'main.ts: the Spanish message of a failed gateway restart (brand/install-boot.mjs janitorRestartFailure)',
    file: 'electron/main.ts',
    find: 'const GATEWAY_RESTART_CLIENT_TIMEOUT_MS = 120_000\n',
    replace:
      'const GATEWAY_RESTART_CLIENT_TIMEOUT_MS = 120_000\n\n' +
      '// Janitor build (F10-52): a restart that fails reaches the renderer (Models page), in Spanish.\n' +
      `${typedSource(janitorRestartFailure, '(message: string, label: string): string')}\n`,
    count: 1
  },
  {
    id: 'P15-restart-failure-es',
    purpose: 'Models page «Reiniciar»: a gateway restart that times out, overflows or cannot start rejects in Spanish, labelled janitor',
    file: 'electron/main.ts',
    find:
      '  const result = await runGatewayOwnerRestart(async args => {\n' +
      '    const backend = await ensureRuntime(await resolveHermesBackend(args), () => undefined)\n' +
      '\n' +
      "    return preflightGateway.run(backend, ownerProfile, { once: preflightOnce, recheck: true, ensureOptions: { timeoutMs: GATEWAY_RESTART_CLIENT_TIMEOUT_MS, label: 'hermes gateway restart' } })\n" +
      '  }, ownerProfile)\n',
    replace:
      '  const result = await runGatewayOwnerRestart(async args => {\n' +
      '    const backend = await ensureRuntime(await resolveHermesBackend(args), () => undefined)\n' +
      '\n' +
      `    return preflightGateway.run(backend, ownerProfile, { once: preflightOnce, recheck: true, ensureOptions: { timeoutMs: GATEWAY_RESTART_CLIENT_TIMEOUT_MS, label: '${RESTART_LABEL}' } })\n` +
      `  }, ownerProfile).catch((error: unknown) => {\n` +
      `    throw new Error(janitorRestartFailure(error instanceof Error ? error.message : String(error), '${RESTART_LABEL}'))\n` +
      '  })\n',
    count: 1
  }
]
