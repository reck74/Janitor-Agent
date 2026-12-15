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
  {
    file: 'electron/main.ts',
    text: 'hermes gateway restart',
    reason:
      'Command label of runGatewayEnsure, used only in its internal errors (`Could not run ${label}`); the sibling label `hermes gateway ensure` heads the messages src/lib/local-gateway-ensure-failure.ts recognises by text.'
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
