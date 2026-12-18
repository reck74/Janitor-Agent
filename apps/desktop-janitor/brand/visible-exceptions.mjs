// Literals that still say Hermes where scripts/visible-text.mjs looks, and why
// they stay (directive #17, task F10-49). Each entry is the file (relative to
// apps/desktop) and the literal's text exactly as visible-text.mjs reports it
// (interpolations as `${…}`), plus the reason. spanish.test.mjs fails on a new
// literal that is not here AND on an entry that no longer matches anything,
// so this list cannot rot.
//
// The rule for adding one: the surface is unreachable in a Janitor build (say
// which switch hides it), or the text is compared by code that would break if
// it changed (name the comparison). Anything a Janitor user can read gets a
// literal in brand/literals.mjs instead.

// Spanish literals in apps/desktop/src (outside the catalog guard) that keep Hermes.
export const SPANISH_HERMES_EXCEPTIONS = []

const UNUSED_UPDATER =
  'Strategy of a packaged-update mechanism Janitor does not use: the install stamp of every Janitor build says ' +
  'updateMechanism "self" (scripts/build.test.mjs), which resolveUpdaterMechanism (electron/updater/index.ts) turns ' +
  'into posix-handoff / windows-handoff, so the electron-updater, App Installer, MSIX and Microsoft Store strategies never run.'
const SSH_ONLY =
  'Desktop SSH mode (update of a remote host over SSH): Janitor does not offer SSH connections ' +
  '(brand/inventory/nous-urls.tsv, remote-lifecycle rows).'

// Literals in apps/desktop/electron that name Hermes where Electron shows text
// (dialog, notification, title, menu, boot/update progress; scripts/visible-text.mjs DISPLAY_*).
export const ELECTRON_HERMES_EXCEPTIONS = [
  {
    file: 'electron/appimage-payload.ts',
    text: 'Preparing this Hermes version (first launch only)…',
    reason:
      'Only shown while copying an agent payload bundled inside the AppImage (runnablePayloadResources needs stamp.payload "bundled"); Janitor packages ship payload "bootstrap" and install the engine with scripts/install.sh.'
  },
  {
    file: 'electron/challenge-window.ts',
    text: 'Hermes — quick check',
    reason:
      'Browser challenge of the Nous free tier for anonymous installs (hermes_cli/anon_challenge.py); the Janitor seed turns guests off (nous.guest: false, first-run.test.mjs) and the Nous account flows are hidden (plan 2.2).'
  },
  {
    file: 'electron/main.ts',
    text: 'existing Hermes CLI at ${…}',
    reason: 'Backend label of a `hermes` named by the developer variable HERMES_DESKTOP_HERMES; PATH adoption is disabled by P3.'
  },
  {
    file: 'electron/main.ts',
    text: 'Hermes Agent not installed yet; bootstrap required',
    reason: 'Sentinel label of the bootstrap-needed backend: the boot runs the installer instead and only the log records it.'
  },
  ...[
    'Skipped: this connection uses the Hermes gateway running on the remote (${…}), ',
    'and Desktop does not stop or restart it. Run `hermes update` on the remote; Desktop reconnects when its gateway is back.',
    'Skipped: Desktop cannot safely stop its running Hermes serve on this macOS remote (${…}). ',
    'Disconnect it, or run `hermes update` on the remote, then retry.'
  ].map(text => ({ file: 'electron/managed-ssh-update.ts', text, reason: SSH_ONLY })),
  {
    file: 'electron/source-backend.ts',
    text: 'Hermes source at ${…}',
    reason:
      'Backend of a developer override (createSourcePythonBackend, «Developer overrides retain their interpreter»; it runs hermes_cli.main); a packaged Janitor runs ~/.janitor/hermes-agent, labelled `Janitor en …` (literals.mjs).'
  },
  {
    file: 'electron/windows-hermes-path.ts',
    text: 'existing Hermes Python at ${…}',
    reason: 'Reached only through HERMES_DESKTOP_HERMES (developer override), the same path as `existing Hermes CLI at …`.'
  },
  ...[
    'Automatic relaunch could not be registered. Reopen Hermes after App Installer finishes.',
    'Downloading and staging the Hermes update.',
    'Restarting Hermes to finish installing the update.',
    'Applying the Hermes update — the window will close and the App Installer will finish.'
  ].map(text => ({ file: 'electron/updater/app-installer.ts', text, reason: UNUSED_UPDATER })),
  ...[
    'Downloading the Hermes update.',
    'Restarting Hermes to install the update.',
    'Hermes ${…} can\'t be installed here because ${…} is not writable. '
  ].map(text => ({ file: 'electron/updater/appimage.ts', text, reason: UNUSED_UPDATER })),
  ...['Downloading the Hermes update.', 'Restarting Hermes to install the update.'].map(text => ({
    file: 'electron/updater/mac.ts',
    text,
    reason: UNUSED_UPDATER
  })),
  { file: 'electron/updater/msix-stage.ts', text: 'Downloading and staging the Hermes update.', reason: UNUSED_UPDATER },
  { file: 'electron/updater/store.ts', text: 'Microsoft Store is installing the update. Hermes will reopen.', reason: UNUSED_UPDATER }
]

// ---- F10-49b: the renderer (scripts/visible-text.mjs rendererEnglish / rendererBrand) ----

// English in a display position of apps/desktop/src that stays, and why. A
// `file` ending in `/` covers the folder; `text: '*'` every literal of it.
export const RENDERER_ENGLISH_EXCEPTIONS = [
  {
    file: 'src/app/redesign/design-system/',
    text: '*',
    reason:
      'Developer reference of the redesign components with sample copy; its only door, the ⌘K «Sistema de diseño» row, is hidden (P18-no-design-system-row).'
  },
  {
    file: 'src/app/chat/sidebar/portal/portal-agent-menu.tsx',
    text: 'New project',
    reason: 'Inside the agent-menu item that P18 hides (upstream projects are not offered; directive #19); the P18 anchor needs the English.'
  },
  {
    file: 'src/app/chat/composer/trigger-popover.tsx',
    text: '@folder:',
    reason: 'Composer reference syntax the user types, not prose.'
  },
  {
    file: 'src/app/chat/sidebar/section-states.tsx',
    text: 'janitor sessions recover --source &lt;state.db&gt; --inspect-only',
    reason: 'A command line to type (already rebranded to `janitor` by literals.mjs).'
  },
  {
    file: 'src/app/settings/billing/index.tsx',
    text: 'Billing preview fixture (dev only)',
    reason: 'Rendered only under import.meta.env.DEV (billing preview fixtures); never in a packaged app, and Billing needs a Nous account.'
  },
  {
    file: 'src/app/settings/custom-endpoints-settings.tsx',
    text: 'Anthropic Messages',
    reason: 'Name of a wire protocol (the Anthropic Messages API), like «Chat Completions» next to it.'
  },
  {
    file: 'src/lib/realtime-socket-vendors.ts',
    text: 'Grok Voice',
    reason: 'Product name of xAI\'s live voice, as the Spanish catalog already writes it.'
  },
  {
    file: 'src/components/desktop-install-overlay.tsx',
    text: '%LOCALAPPDATA%\\hermes\\logs\\',
    reason: 'A Windows path shown as is (core paths keep their name, directive #17).'
  },
  {
    file: 'src/lib/tour/engine.ts',
    text: "The DOM may have re-rendered — re-scan with 'targets' and prefer targets marked stable.",
    reason: 'Hint in a tool result for the agent driving the app tour, never rendered.'
  },
  {
    file: 'src/lib/voice-speech-failure.ts',
    text: 'text_to_speech unavailable',
    reason: 'Technical detail code of a voice failure, logged and attached to diagnostics.'
  }
]

// «Hermes» / «Nous» in a display position or a short name-like literal of src/.
export const RENDERER_BRAND_EXCEPTIONS = []

const FREE_TIER = 'Nous free tier: the seed turns guests off (nous.guest: false) and the free tier is hidden (plan 2.2, P9).'
const NOUS_PROVIDER =
  'Only with Nous Portal chosen as the model or tool provider, which stays visible as one more provider (directive #8; toolsets, Pro models and the credits notice confirmed visible by the owner, 2026-12-18).'

// «Nous» in the Spanish catalogs (scripts/visible-text.mjs catalogNous), by key prefix.
export const CATALOG_NOUS_EXCEPTIONS = [
  ...['connectorsPage.page.', 'connectorsPage.dialog.', 'connectorsPage.tools.', 'connectorsPage.accounts.'].map(prefix => ({
    file: prefix === 'connectorsPage.accounts.' ? 'src/i18n/redesign/es.ts' : 'src/i18n/es.ts',
    prefix,
    reason: 'Nous-hosted connectors: off in the seed (tools.connectors.enabled: false) and their surfaces hidden (directive #17).'
  })),
  { file: 'src/i18n/redesign/es.ts', prefix: 'connectorsPage.dialog.', reason: 'Nous-hosted connectors: off in the seed (tools.connectors.enabled: false).' },
  {
    file: 'src/i18n/es.ts',
    prefix: 'notifications.voice.authFallbackToNous',
    reason: 'Fires only when a live call falls back to Nous credits; the Nous route is hidden (P18-no-nous-voice-route).'
  },
  { file: 'src/i18n/es.ts', prefix: 'sendDiagnostics.', reason: 'Send diagnostics to Nous: hidden (P9-no-diagnostics-*).' },
  { file: 'src/i18n/redesign/es.ts', prefix: 'sendDiagnostics.', reason: 'Send diagnostics to Nous: hidden (P9-no-diagnostics-*).' },
  { file: 'src/i18n/es.ts', prefix: 'settings.plugins.installModal.reviewedByNous', reason: 'Install from upstream\'s catalog: not offered (P18-no-public-catalog, directive #19).' },
  { file: 'src/i18n/es.ts', prefix: 'settings.billing.', reason: 'Settings ▸ Billing shows only with a Nous account behind it (P9-billing-flag).' },
  { file: 'src/i18n/es.ts', prefix: 'settings.toolsets.nous', reason: NOUS_PROVIDER },
  { file: 'src/i18n/es.ts', prefix: 'commandCenter.maintenance.debugShare', reason: 'Debug bundle upload to Nous: hidden (P18-no-debug-share-nous).' },
  { file: 'src/i18n/es.ts', prefix: 'composer.voiceAccess', reason: 'Nous credits route of live voices: hidden (P18-no-nous-voice-route).' },
  { file: 'src/i18n/es.ts', prefix: 'freeTier.', reason: FREE_TIER },
  { file: 'src/i18n/redesign/es.ts', prefix: 'freeTier.', reason: FREE_TIER },
  { file: 'src/i18n/es.ts', prefix: 'assistant.thread.errorCodes.free_tier_', reason: FREE_TIER },
  { file: 'src/app/discovery/first-time-copy.ts', prefix: 'recovery.accountLine', reason: FREE_TIER },
  { file: 'src/i18n/es.ts', prefix: 'modelPicker.proNeedsSubscription', reason: NOUS_PROVIDER },
  { file: 'src/i18n/es_notices.ts', prefix: 'billingBlock.titleNous', reason: NOUS_PROVIDER },
  { file: 'src/app/agent-settings/settings-copy.ts', prefix: 'es.sttNotEntitled', reason: NOUS_PROVIDER },
  { file: 'src/i18n/es_boot.ts', prefix: 'boot.failure.cloudDown', reason: 'A Nous-managed cloud agent backend: Hermes Cloud is hidden (decision D6).' },
  { file: 'src/i18n/redesign/es.ts', prefix: 'boot.failure.cloudDown', reason: 'A Nous-managed cloud agent backend: Hermes Cloud is hidden (decision D6).' },
  { file: 'src/i18n/es_gateway_host.ts', prefix: 'webAccess.', reason: 'Settings ▸ Acceso web is hidden; the Webapp only starts with `janitor webapp` (F10-48).' },
  { file: 'src/i18n/es_shared_metrics.ts', prefix: '', reason: 'Shared metrics are never offered (decision D6, P18-no-metrics-*).' },
  { file: 'src/i18n/redesign/es.ts', prefix: 'sharedMetrics.', reason: 'Shared metrics are never offered (decision D6, P18-no-metrics-*).' },
  { file: 'src/app/discovery/usage-stats-copy.ts', prefix: 'card.share', reason: 'Shared metrics are never offered (decision D6, P18-no-metrics-*).' },
  { file: 'src/app/settings/settings-home-copy.ts', prefix: 'es.rows.billing', reason: 'Settings ▸ Billing shows only with a Nous account behind it (P9-billing-flag).' },
  { file: 'src/app/settings/settings-pages-copy.ts', prefix: 'es.intro.account', reason: 'Settings ▸ Billing shows only with a Nous account behind it (P9-billing-flag).' },
  { file: 'src/app/shell/model-picker/copy.ts', prefix: 'es.viewBench', reason: 'The model benchmark link to the Nous portal is hidden (P18 bench); only its explanation stays.' },
  { file: 'src/app/settings/cloud-machines-copy.ts', prefix: '', reason: 'Settings ▸ Máquinas de Hermes Cloud: hidden (decision D6).' }
]
