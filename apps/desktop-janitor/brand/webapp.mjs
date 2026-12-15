// P24 (task F10-48; owner decision 2026-12-15, replacing D6c's «visible but
// off»): the app offers no way to turn the Webapp on. The Webapp — the same
// renderer as the app, served by the gateway for a browser — stays off and is
// not official in this sync: it is turned on only from a terminal with
// `janitor webapp`, on this computer, with no account. Shipping it with the
// Janitor brand is a later task.
//
// What governs it (Hermes v1.0.4, read in the engine, not here):
//   - `webapp.enabled` in the gateway home's config.yaml, default false
//     (hermes_cli/config_defaults.py `webapp` block; gateway/webapp_listener.py
//     WebappSettings). The Janitor seed carries only Janitor's differences, so a
//     home inherits upstream's `false`: nothing to seed.
//   - `webapp.host` (127.0.0.1), `webapp.port` (9120), `webapp.public_url` ("").
//   - The app's only switch is Settings ▸ Acceso web
//     (src/app/settings/web-access-settings.tsx): Start writes the `webapp:`
//     block, LAN or a public URL of the user's own, and restarts the gateway
//     (hermes_cli/webapp_access.py; both need a Nous account). The `webapp.*`
//     keys are not in the app's curated config pages (src/app/settings/constants.ts
//     SECTIONS), so this card is the only way in.
//
// One patch hides all of it: useWebAccessAvailable() is what every entry point
// asks — the Settings nav row (src/app/settings/index.tsx, which also sends a
// `?tab=web-access` link back to the default page), the pane itself (renders
// nothing) and the redesign's link row under Gateway (gateway-settings.tsx).
// The ⌘K settings search reads the curated sections, which never list it.

const FILE = 'src/app/settings/web-access-settings.tsx'

export const WEBAPP_PATCHES = [
  {
    id: 'P24-webapp-no-web-access',
    purpose: 'Settings ▸ Acceso web hidden whole: nav row, pane and Gateway link; the app cannot start the Webapp',
    file: FILE,
    find: "  return hostHas('webAccessHost') && connection?.mode !== 'remote'\n",
    replace: "  return false && hostHas('webAccessHost') && connection?.mode !== 'remote'\n",
    count: 1
  }
]
