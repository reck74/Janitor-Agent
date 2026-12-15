// P24 (task F10-48, owner decisions D6b/D6c of the v1.0.4 sync): the Webapp —
// the same renderer as the app, served by the gateway for a browser — stays
// VISIBLE but OFF by default, for this computer and the local network only.
//
// What governs it (Hermes v1.0.4, read in the engine, not here):
//   - `webapp.enabled` in the gateway home's config.yaml, default false
//     (hermes_cli/config_defaults.py `webapp` block; gateway/webapp_listener.py
//     WebappSettings). The Janitor seed carries only Janitor's differences, so a
//     home inherits upstream's `false`: nothing to seed.
//   - `webapp.host` (127.0.0.1), `webapp.port` (9120), `webapp.public_url` ("").
//   - Settings ▸ Acceso web (src/app/settings/web-access-settings.tsx) is the
//     switch: Start writes the `webapp:` block and restarts the gateway
//     (hermes_cli/webapp_access.py). It offers two places: «Esta red» (a LAN
//     bind behind sign-in) and «Mi propia URL» (an HTTPS address of the user's
//     own, Tailscale Serve or a tunnel, written to `webapp.public_url`).
//
// D6c: access through a public URL is hidden until reviewed apart. The build
// drops «Mi propia URL» (the choice and its address field), never shows the
// place picker for a Webapp already served through a URL set by hand (the row
// would describe the LAN while the gateway serves that URL; Stop still works),
// and drops the link of the multi-account warning to Hermes' docs (D6: no page
// with the Hermes brand; the warning itself stays).
//
// NOT done here, because it is not a build patch (see the F10-48 report):
//   - upstream's Start refuses both places without a Nous account
//     (webapp_access.plan); the card says so in Spanish («Primero inicia sesión
//     en tu cuenta de Nous en Proveedores»);
//   - the bundle the gateway serves is compiled on the user's machine from the
//     checkout (hermes_cli/webapp.py → apps/desktop/scripts/build-webapp.mjs),
//     without these brand rules;
//   - `janitor webapp` / `janitor config set webapp.public_url` still reach the
//     engine's own public-URL path from a terminal.

const FILE = 'src/app/settings/web-access-settings.tsx'

export const WEBAPP_PATCHES = [
  {
    id: 'P24-webapp-no-public-url-choice',
    purpose: 'Acceso web: only «Esta red»; no «Mi propia URL» choice nor its address field (D6c)',
    file: FILE,
    find: `      action={
        <SegmentedControl
          disabled={locked}
          onChange={onMode}
          options={[
            { id: 'lan', label: w.modeLan },
            { id: 'public', label: w.modePublic }
          ]}
          value={mode}
        />
      }
      below={
        mode === 'public' && (
          <Input
            className={\`\${CONTROL_TEXT} mt-3 max-w-sm\`}
            disabled={locked}
            onChange={event => onPublicUrl(event.target.value)}
            placeholder="https://hermes.example.com"
            value={publicUrl}
          />
        )
      }
`,
    replace: '',
    count: 1
  },
  {
    id: 'P24-webapp-draft-is-lan',
    purpose: 'Acceso web: a Start always plans the local network, whatever URL the config names (D6c)',
    file: FILE,
    find: "  return status.mode === 'public' ? 'public' : 'lan'\n",
    replace: "  return 'lan'\n",
    count: 1
  },
  {
    id: 'P24-webapp-no-picker-when-public',
    purpose: 'Acceso web: a Webapp served through a URL set by hand shows its address, not the LAN picker (D6c)',
    file: FILE,
    find: "      {status.mode !== 'local' && (\n",
    replace: "      {status.mode !== 'local' && status.mode !== 'public' && (\n",
    count: 1
  },
  {
    id: 'P24-webapp-no-hermes-docs-link',
    purpose: "Acceso web: the multi-account warning keeps its text, without the link to Hermes' docs (D6)",
    file: FILE,
    find: `          {w.multiAccount(providers.join(', '))}{' '}
          <ExternalLink href={ONE_OWNER_DOCS_URL} showExternalIcon>
            {w.multiAccountDocs}
          </ExternalLink>
`,
    replace: "          {w.multiAccount(providers.join(', '))}\n",
    count: 1
  }
]
