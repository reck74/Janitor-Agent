// P23 (owner decision 2026-12-14, F10 «remate de escritorio»): the app's URL
// scheme is janitor://, not hermes://.
//
// The packaged app registers janitor:// with the OS (electron-builder.janitor.json
// `protocols`, the Arch package's Janitor.desktop `x-scheme-handler/janitor`, and
// at runtime app.setAsDefaultProtocolClient(HERMES_PROTOCOL) in main.ts) and only
// accepts janitor:// links from argv, `open-url` and second-instance. hermes:// is
// no longer registered: a Hermes install keeps it, and third-party «Add to Hermes»
// buttons (hermes://mcp/install, hermes://plugin/install) no longer open Janitor
// (accepted by the owner). A dev build answers janitor-dev:// as upstream's
// answers hermes-dev://.
//
// deep-link-protocol.ts itself is scheme-agnostic (it registers and parses the
// scheme main.ts hands it), so nothing there is patched. The renderer's
// hermes-open-target.ts keeps `hermes://open/…` as the syntax plugins use for
// in-app navigation targets (plugin SDK `HermesOpenTarget`): it never reaches
// the OS, so it is an API string, not the registered scheme.

export const DEEP_LINK_SCHEME = 'janitor'
export const DEEP_LINK_DEV_SCHEME = 'janitor-dev'

export const DEEP_LINK_PATCHES = [
  {
    id: 'P23-deep-link-protocol',
    purpose: 'Scheme registered with the OS at every launch: hermes:// → janitor:// (dev: janitor-dev://)',
    file: 'electron/main.ts',
    find: "const HERMES_PROTOCOL = DEV_SERVER ? 'hermes-dev' : 'hermes'\n",
    replace: `const HERMES_PROTOCOL = DEV_SERVER ? '${DEEP_LINK_DEV_SCHEME}' : '${DEEP_LINK_SCHEME}' // Janitor build (P23)\n`,
    count: 1
  },
  {
    id: 'P23-deep-link-schemes',
    purpose: 'Schemes accepted from argv / open-url / second-instance: janitor:// only (dev also janitor-dev://)',
    file: 'electron/main.ts',
    find: "const DEEPLINK_SCHEMES = DEV_SERVER ? ['hermes-dev', 'hermes'] : ['hermes']\n",
    replace: `const DEEPLINK_SCHEMES = DEV_SERVER ? ['${DEEP_LINK_DEV_SCHEME}', '${DEEP_LINK_SCHEME}'] : ['${DEEP_LINK_SCHEME}'] // Janitor build (P23)\n`,
    count: 1
  },
  {
    id: 'P23-deep-link-launch-handoff',
    purpose: 'A launch carrying a janitor:// link counts as a delivery for the bundle hand-off (same schemes as main.ts)',
    file: 'electron/bundle-launch-handoff.ts',
    find: "const LAUNCH_DEEP_LINK_SCHEMES = ['hermes', 'hermes-dev'] as const\n",
    replace: `const LAUNCH_DEEP_LINK_SCHEMES = ['${DEEP_LINK_SCHEME}', '${DEEP_LINK_DEV_SCHEME}'] as const // Janitor build (P23)\n`,
    count: 1
  },
  {
    id: 'P23-deep-link-close-preview',
    purpose: '--close-preview goes through the same handler as janitor://close-preview (a hermes:// one is now ignored)',
    file: 'electron/main-window-lifecycle.ts',
    find: "    deps.handleDeepLink('hermes://close-preview')\n",
    replace: `    deps.handleDeepLink('${DEEP_LINK_SCHEME}://close-preview') // Janitor build (P23)\n`,
    count: 1
  }
]
