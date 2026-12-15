// Brand rules for the Spanish desktop copy (patch P6, directive #17).
//
// Applied at build time to every file of apps/desktop that holds Spanish text
// and reverted after the build. The rules only ever see the TEXT inside string
// and template literals that are object VALUES (scripts/ts-literals.mjs) —
// never object keys, identifiers or imports, so keys such as `restartHermes`
// keep working. In a file that holds every language, only its Spanish block is
// touched (CATALOG_SCOPES).
//
// Order matters: protect (allowlist) → rules in order → restore.

// Since v1.0 the Spanish catalog is es.ts plus the modules it composes
// (scripts/ts-literals.mjs linkCatalog follows them), and many screens keep
// their own per-language copy next to the component. spanish.test.mjs fails
// when upstream adds a Spanish file this list does not name.
const I18N_MODULES = [
  'es',
  'es_approval',
  'es_aux_tasks',
  'es_boot',
  'es_clarify',
  'es_cloud_sign_in',
  'es_connector_accounts',
  'es_connector_card',
  'es_cron_control',
  'es_delegation_routing',
  'es_desktop_commands',
  'es_desktop_half',
  'es_error_card',
  'es_error_codes',
  'es_first_run',
  'es_gateway_host',
  'es_inbox',
  'es_local_models',
  'es_memory_layers',
  'es_model_menu',
  'es_model_settings',
  'es_notices',
  'es_notifications',
  'es_onboarding',
  'es_personalities',
  'es_plugin_preview_access',
  'es_plugin_update',
  'es_plugin_update_all',
  'es_preview_web',
  'es_projects',
  'es_session_commands',
  'es_shared_metrics',
  'es_theme_picker',
  'es_update_channel',
  'es_update_wait',
  'intro-es',
  'redesign/es'
]

// Files whose Spanish lives under an `es` key (`{ en: {…}, es: {…} }`).
const KEYED_ES = [
  'src/i18n/portal-composer-copy.ts',
  'src/i18n/simplified-agents.ts',
  'src/app/agent-settings/copy.ts',
  'src/app/agent-settings/directory-copy.ts',
  'src/app/agent-settings/overview-actions-copy.ts',
  'src/app/agent-settings/overview-copy.ts',
  'src/app/agent-settings/settings-copy.ts',
  'src/app/agent-settings/settings-layout-copy.ts',
  // v1.0.4: the redesigned Capabilities heading keeps its per-language text
  // as arrays (`es: [what, before, after]`), next to the component.
  'src/app/capabilities/page-copy.ts',
  'src/app/capabilities/ui/agent-capability-copy.ts',
  'src/app/chat/sidebar/hidden-agent-copy.ts',
  // v1.0.4: copy kept as per-language arrays inside a component (.tsx, lexed with JSX).
  'src/app/chat/sidebar/portal/portal-pinned-empty.tsx',
  'src/app/chat/sidebar/portal/portal-branch-copy.ts',
  'src/app/chat/sidebar/portal/portal-projects-copy.ts',
  'src/app/chat/sidebar/simplified-new-session-copy.ts',
  'src/app/overlays/page-frame-copy.ts',
  'src/app/redesign/portal-status-bar-copy.ts',
  'src/app/settings/appearance-advanced-copy.ts',
  'src/app/settings/appearance-overview-copy.ts',
  'src/app/settings/appearance-theme-copy.ts',
  'src/app/settings/redesign-navigation-copy.ts',
  'src/app/settings/settings-home-copy.ts',
  'src/app/settings/settings-pages-copy.ts',
  'src/app/settings/voice-kinds-copy.ts',
  'src/app/shell/model-picker/copy.ts',
  'src/plugins/hermes-bots/canonical-group-locales.ts',
  'src/plugins/hermes-bots/cross-gateway-locales.ts',
  'src/plugins/hermes-bots/group-chat-locales.ts',
  'src/plugins/hermes-bots/group-chrome-locales.ts',
  'src/plugins/hermes-bots/group-error-locales.ts',
  'src/plugins/hermes-bots/group-reason-locales.ts',
  'src/plugins/hermes-bots/roster-chrome-locales.ts'
]

// Files whose Spanish is one `const es… = {…}` among the other languages.
const CONST_ES = {
  'src/app/capabilities/connectors/redesign/connections-copy-latin.ts': 'es',
  'src/app/chat/items/chat-items-copy.ts': 'es',
  'src/app/discovery/discovery-copy.ts': 'es',
  'src/app/discovery/first-time-copy.ts': 'es',
  'src/app/discovery/usage-stats-copy.ts': 'es',
  'src/app/library/library-copy.ts': 'es',
  'src/app/redesign/design-system/design-system-copy.ts': 'es',
  'src/app/routines/routines-copy.ts': 'es',
  'src/app/settings/cloud-machines-copy.ts': 'es',
  'src/app/settings/machine-version-copy.ts': 'es',
  'src/plugins/hermes-bots/redesign-wording.ts': 'es'
}

// Whole files that are Spanish only.
const SPANISH_FILES = [...I18N_MODULES.map(m => `src/i18n/${m}.ts`), 'src/plugins/hermes-bots/group-surface-es.ts']

export const CATALOG_FILES = [...SPANISH_FILES, ...KEYED_ES, ...Object.keys(CONST_ES)]

// file → which literals of it are Spanish. Absent: the whole file.
export const CATALOG_SCOPES = {
  ...Object.fromEntries(KEYED_ES.map(file => [file, file.endsWith('.tsx') ? { key: 'es', jsx: true } : { key: 'es' }])),
  ...Object.fromEntries(Object.entries(CONST_ES).map(([file, name]) => [file, { const: name }]))
}

// Substrings that legitimately keep "hermes". Each one is masked before the
// rules run, restored afterwards, and ignored by the guard test.
export const ALLOWLIST = [
  {
    // Only the example URLs es.ts really keeps. A new URL with "hermes" in it
    // (an upstream install or docs link) is no longer masked, so the guard
    // names it; Nous links without "hermes" are caught by
    // scripts/nous-urls.test.mjs (brand/inventory/nous-urls.tsv).
    id: 'url',
    pattern: /https:\/\/(?:hermes\.example\.com|gateway\.example\.com\/hermes)\b[^\s'"`<>)]*/g,
    reason:
      'Placeholder URLs of the remote-gateway form (https://hermes.example.com, https://gateway.example.com/hermes): example values the user replaces, not the product name.'
  },
  {
    id: 'matrix-id-placeholder',
    pattern: /@hermes:example\.org/g,
    reason: 'Matrix user-ID placeholder; an example value of an external system, not the product name.'
  },
  {
    id: 'path-prefix-placeholder',
    pattern: /(?<=\s)\/hermes\b/g,
    reason: 'Example URL path prefix ("por ejemplo /hermes") for a reverse proxy; it must match what the remote gateway really serves.'
  },
  {
    id: 'plans-dir',
    pattern: /\.hermes\/plans\//g,
    reason: '/plan writes into <project>/.hermes/plans/; the core path is not renamed (directive #1).'
  },
  {
    id: 'hermes-cloud',
    pattern: /Hermes Cloud/g,
    reason:
      'Third-party hosted service by Nous Research (plan 2.8); its surfaces are hidden (F1-08; decision D6 of the v1.0.4 plan, task F10-44), never renamed.'
  },
  {
    id: 'portal-page-name',
    pattern: /Hermes Agent del portal/g,
    reason: 'Name of the page on the Nous Portal (third-party site) that billing admins must open.'
  },
  {
    id: 'env-var',
    pattern: /HERMES_[A-Z_]+/g,
    reason: 'Environment variable names are part of the unrenamed core (directive #1).'
  },
  {
    id: 'protocol-scheme',
    pattern: /hermes:\/\//g,
    reason:
      'hermes://open/… stays the in-app navigation syntax of the plugin SDK (hermes-open-target.ts); the scheme the OS hands the app is janitor:// (P23, brand/deep-link.mjs).'
  }
]

// Applied in order to the masked text of every catalog value.
export const RULES = [
  {
    id: 'cli-command',
    pattern: /(?<![\w./~@-])hermes(?= [a-z][\w-]*)/g,
    replace: 'janitor',
    reason: 'CLI invocations (`hermes debug share`, hermes curator restore): the user command is `janitor`.'
  },
  {
    id: 'home-dir',
    pattern: /~\/\.hermes\b/g,
    replace: '~/.janitor',
    reason: 'The app and CLI home is ~/.janitor (plan 4.3).'
  },
  {
    // v1.0.4: the redesign names the Capabilities destination "Hermes Market"
    // (skills, plugins, toolsets); classic and the Janitor build call it
    // Capacidades. Hardcoded copies of the name are P8 literals.
    id: 'market-of',
    pattern: /\bde Hermes Market\b/g,
    replace: 'de la sección Capacidades',
    reason: '"Funciones extra de Hermes Market": the Capabilities page, not a Janitor market.'
  },
  {
    id: 'market',
    pattern: /\bHermes Market\b/g,
    replace: 'Capacidades',
    reason: 'Redesign name of the Capabilities page (skills, plugins, toolsets).'
  },
  {
    id: 'bench',
    pattern: /\bHermes Bench\b/g,
    replace: 'la comparativa de modelos de Nous',
    reason: '"Ver Hermes Bench" opens Nous\' model benchmark site; it is not a Janitor page, so it is named for what it is.'
  },
  {
    id: 'product-compound',
    pattern: /\bHermes (?:Desktop|Agent)\b/g,
    replace: 'Janitor',
    reason: '"Hermes Desktop" / "Hermes Agent" are both just Janitor to the user.'
  },
  {
    id: 'product-name',
    pattern: /\bHermes\b/g,
    replace: 'Janitor',
    reason: 'Product name.'
  },
  {
    id: 'lowercase-prose',
    pattern: /(?<![\w./~@-])hermes\b/g,
    replace: 'janitor',
    reason: 'Lowercase mentions in prose and slash-command help ("salir de hermes").'
  }
]

// What the guard rejects in a transformed catalog value once allowlisted
// substrings are removed.
export const FORBIDDEN = /hermes/i
