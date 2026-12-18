// First-run patches P9 (task F1-08, plan 2.2 and 4.4; directive #17).
//
// MiniMax is the recommended, preconfigured provider (not mandatory); the Nous
// free tier and Nous account flows are hidden; "Hermes Cloud" (Nous's hosted
// backend) is not offered on a fresh install; Janitor users are not invited to
// upload diagnostics to Nous. Same contract as brand/patches.mjs: exact anchor,
// exact count, a miss fails the build naming the patch id.
//
// Upstream first-run flow these patches act on (v1.0.4, task F10-44):
//   boot overlay (install / "Preparing") → DesktopOnboardingOverlay
//   (components/onboarding/index.tsx) → Picker: featured provider row (Nous),
//   optional local-models row, "Other providers" disclosure (Fireworks, the
//   OAuth providers sorted by providers.tsx PROVIDER_ORDER, OpenRouter),
//   "choose later" and "I have an API key" (KeyFormStep: a Nous row above
//   ApiKeyForm, curated API_KEY_OPTIONS first) → model confirm → app. In the
//   redesign shell (upstream's default) first run then offers the setup guide
//   dialog (onboarding/guide.tsx: appearance, model, optional metrics); in the
//   classic shell it opened the conversational onboarding chat
//   (store/onboarding-run.ts), which P9-no-onboarding-chat switches off.
//
// The Nous free tier is driven by the backend since v1.0: `nous.guest: false`
// in the seed (assets/janitor/config.yaml) keeps `free_tier.status` disabled,
// so the free-model panel, the guest sign-in chips, the connector nudge and the
// terms bar never show. The old electron/guest-onboarding.ts switch is gone
// upstream; there is nothing left to patch for it in the renderer.

// Honest copy: MiniMax needs the user's own key; no subscription, no model count.
export const MINIMAX_PITCH = 'Proveedor recomendado para Janitor. Necesita tu propia clave API de MiniMax.'
// Matches both backend forms: hermes_cli/runtime_provider.py ("…for provider
// 'minimax'. Set MINIMAX_API_KEY…") and tui_gateway/methods_config.py ("…for minimax.").
export const MISSING_KEY_PATTERN = '/No usable credentials found for /i'
export const MISSING_KEY_NOTICE =
  'El proveedor configurado todavía no tiene clave API. Pega tu clave de MiniMax (recomendado) o elige otro proveedor.'

// F10-52: every door into Settings ▸ Billing (⌘K, `?tab=billing` links from the
// status bar, the agent directory, the STT «view plans» button, a slash command
// or a janitor://open/settings?tab=billing deep link) lands on the same view; it
// shows the Nous billing page only with a Nous account (or its free tier) behind
// it, like the nav. Without one the view goes to Providers, the way upstream
// sends a hidden Web Access tab to Gateways; while the state is still loading
// nothing is drawn (never the Nous sign-in pitch). Injected as its own source.
export const BILLING_REDIRECT_SOURCE = [
  '/** Janitor build (F10-52): where `?tab=billing` goes when the Nous billing page has nothing to show. */',
  "function janitorBillingRedirect(requestedTab: string | null, status: string): 'providers' | null {",
  "  if (requestedTab !== 'billing' || status === 'loading') {",
  '    return null',
  '  }',
  '',
  "  return status === 'normal' || status === 'free_tier' ? null : 'providers'",
  '}',
  ''
].join('\n')

export const FIRST_RUN_PATCHES = [
  // ---- MiniMax first -------------------------------------------------------
  {
    id: 'P9-minimax-key-option',
    purpose: 'MiniMax heads the curated API-key options, so the key form can preselect MINIMAX_API_KEY (slug candidates → "minimax")',
    file: 'src/components/onboarding/index.tsx',
    find: "const API_KEY_OPTIONS: ApiKeyOption[] = [\n  {\n    id: 'fireworks',",
    replace:
      "const API_KEY_OPTIONS: ApiKeyOption[] = [\n" +
      '  // Janitor build: MiniMax is the recommended provider (plan 2.2).\n' +
      '  {\n' +
      "    id: 'minimax',\n" +
      "    name: 'MiniMax',\n" +
      "    envKey: 'MINIMAX_API_KEY',\n" +
      "    docsUrl: 'https://www.minimax.io/',\n" +
      "    short: 'recomendado para Janitor',\n" +
      `    description: '${MINIMAX_PITCH}'\n` +
      '  },\n' +
      '  {\n' +
      "    id: 'fireworks',",
    count: 1
  },
  {
    id: 'P9-local-endpoint-name',
    purpose: 'Key-form option label (renderer literal, not in the catalog)',
    file: 'src/components/onboarding/index.tsx',
    find: "    name: 'Local / custom endpoint',",
    replace: "    name: 'Endpoint local o personalizado',",
    count: 1
  },
  {
    id: 'P9-derived-key-description',
    purpose: 'Generic description of backend-listed API-key providers (renderer template, not in the catalog)',
    file: 'src/components/onboarding/index.tsx',
    find: 'description: `Direct API access to ${row.name}.`,',
    replace: 'description: `Acceso directo a la API de ${row.name}.`,',
    count: 1
  },
  {
    id: 'P9-missing-key-notice',
    purpose:
      "First-run notice: the backend's raw English \"No usable credentials found for provider 'x'…\" becomes a plain Spanish prompt",
    file: 'src/components/onboarding/index.tsx',
    find: '        {reason ? <ReasonNotice reason={reason} /> : null}\n',
    replace:
      '        {reason ? (\n' +
      '          <ReasonNotice\n' +
      '            reason={\n' +
      '              // Janitor build: a missing key is the normal first-run state, not an error to quote.\n' +
      `              ${MISSING_KEY_PATTERN}.test(reason)\n` +
      `                ? '${MISSING_KEY_NOTICE}'\n` +
      '                : reason\n' +
      '            }\n' +
      '          />\n' +
      '        ) : null}\n',
    count: 1
  },
  {
    id: 'P9-featured-id',
    purpose: 'No OAuth provider is featured any more (Nous was): onboarding and Settings → Providers stop promoting Nous',
    file: 'src/components/onboarding/index.tsx',
    find: "export const FEATURED_ID = 'nous'",
    // `minimax` is the API-key slug; the OAuth list only knows `minimax-oauth`,
    // so nothing in it matches and Nous falls into the ordinary list.
    replace: "export const FEATURED_ID = 'minimax'",
    count: 1
  },
  {
    id: 'P9-featured-row',
    purpose: 'The featured row of the first-run picker is MiniMax: it opens the API-key form on MINIMAX_API_KEY',
    file: 'src/components/onboarding/index.tsx',
    find: '        {featured ? <FeaturedProviderRow onSelect={select} provider={featured} /> : null}\n',
    replace:
      '        {/* Janitor build: MiniMax is the recommended provider (plan 2.2). */}\n' +
      '        <button\n' +
      '          className="group relative flex w-full items-center justify-between gap-4 rounded-[8px] bg-primary/[0.06] px-3 py-2.5 text-left transition-colors hover:bg-primary/10"\n' +
      "          onClick={() => openKeyForm('MINIMAX_API_KEY')}\n" +
      '          type="button"\n' +
      '        >\n' +
      // Theme tokens, not .arc-nous (hardcoded blue → orange): the arc follows the active theme (F1-13).
      '          <span aria-hidden className="arc-border arc-reverse [--arc-c1:var(--dt-primary)]! [--arc-c2:color-mix(in_srgb,var(--arc-c1)_45%,transparent)]!" />\n' +
      '          <div className="min-w-0">\n' +
      '            <div className="flex items-center gap-2">\n' +
      '              <span className="text-[length:var(--conversation-text-font-size)] font-semibold">MiniMax</span>\n' +
      '              <span className="inline-flex items-center gap-1.5 bg-primary px-2 py-0.5 text-[0.64rem] font-semibold uppercase tracking-[0.16em] text-primary-foreground">\n' +
      '                <span aria-hidden="true" className="dither inline-block size-2 shrink-0" />\n' +
      '                {t.onboarding.recommended}\n' +
      '              </span>\n' +
      '            </div>\n' +
      `            <p className="mt-1 text-xs leading-5 text-muted-foreground">${MINIMAX_PITCH}</p>\n` +
      '          </div>\n' +
      '          <KeyRound className="size-4 shrink-0 text-primary transition group-hover:translate-x-0.5" />\n' +
      '        </button>\n',
    count: 1
  },
  {
    id: 'P9-picker-collapsible',
    purpose: 'Keep the "Other providers" disclosure: MiniMax anchors the choice, everything else (Nous included) sits behind it',
    file: 'src/components/onboarding/index.tsx',
    find: '  const collapsible = Boolean(featured)\n',
    replace: '  const collapsible = true // Janitor build: the MiniMax row anchors the choice\n',
    count: 1
  },
  {
    id: 'P9-provider-order',
    purpose: 'OAuth provider order: MiniMax first, Nous last among the curated ones',
    file: 'src/components/onboarding/providers.tsx',
    find: "  nous: 0,\n  'openai-codex': 1,\n  'minimax-oauth': 2,",
    replace: "  'minimax-oauth': 0,\n  'openai-codex': 1,\n  nous: 98, // Janitor build: Nous is not promoted (plan 2.2)",
    count: 1
  },
  {
    id: 'P9-no-nous-key-form-row',
    purpose: 'Key form ("I have an API key"): no featured Nous Portal row above it; MiniMax heads the curated options',
    file: 'src/components/onboarding/index.tsx',
    find: '  const nous = localEndpoint ? null : (providers.find(p => p.id === FEATURED_ID) ?? NOUS_FALLBACK)\n',
    replace:
      '  // Janitor build: no featured Nous row above the key form (plan 2.2); MiniMax heads the options.\n' +
      '  const nous = localEndpoint || true ? null : (providers.find(p => p.id === FEATURED_ID) ?? NOUS_FALLBACK)\n',
    count: 1
  },

  // ---- No guided setup chat --------------------------------------------------
  {
    id: 'P9-no-onboarding-chat',
    purpose:
      'Classic shell: first run never opens the conversational onboarding chat (decision D6); the redesign already uses the setup guide dialog',
    file: 'src/store/onboarding-run.ts',
    find: '  if ($setupGuideOnboarding.get()) {\n    return false\n  }\n',
    replace:
      '  // Janitor build: no guided setup chat in either shell (decision D6, task F10-44).\n' +
      // `as boolean`: a literal `true` would make TypeScript read the rest as unreachable.
      '  if ((true as boolean) || $setupGuideOnboarding.get()) {\n' +
      '    return false\n' +
      '  }\n',
    count: 1
  },

  // ---- Hermes Cloud not offered --------------------------------------------
  // Since v1.0 both shells draw the mode cards from one render function
  // (settings/gateway-mode-section.tsx); the cards are filtered there.
  {
    id: 'P9-cloud-mode-card',
    purpose:
      'Gateway settings: the Hermes Cloud and SSH mode cards only show while that mode is already active (both shells)',
    file: 'src/app/settings/gateway-mode-section.tsx',
    find: '  const render = (id: GatewayMode) => (\n    <ModeCard\n',
    replace:
      '  const render = (id: GatewayMode) =>\n' +
      "    // Janitor build: Nous's hosted cloud is a third-party service (plan 4.4) and SSH mode starts an\n" +
      '    // upstream `hermes` on the remote: neither is offered, an active one keeps its card.\n' +
      "    (id === 'cloud' || id === 'ssh') && mode !== id ? null : (\n" +
      '    <ModeCard\n',
    count: 1
  },
  {
    id: 'P9-cloud-mode-grid',
    purpose: 'Gateway settings (classic): the two offered mode cards (local, remote) fill the grid',
    file: 'src/app/settings/gateway-mode-section.tsx',
    find: '<div className="grid auto-rows-fr grid-cols-1 gap-2 sm:grid-cols-2 min-[72rem]:grid-cols-4">',
    replace: '<div className="grid auto-rows-fr grid-cols-1 gap-2 sm:grid-cols-2">',
    count: 1
  },
  {
    id: 'P9-cloud-connection-kind',
    purpose: 'Connections: a new connection is local or remote (no Cloud, no SSH); existing cloud/SSH entries still list and edit',
    file: 'src/app/settings/connection-editor.tsx',
    find: "(['local', 'cloud', 'remote', 'ssh'] as const)",
    replace: "(['local', 'remote'] as const)",
    count: 1
  },

  // ---- SSH mode not offered ------------------------------------------------
  // electron/remote-lifecycle.ts looks for a `hermes` executable on the remote
  // (`command -v hermes`, ~/.local/bin/hermes, /usr/local/bin/hermes,
  // ~/.hermes/hermes-agent/venv/bin/hermes), runs `env HERMES_DESKTOP=1 <hermes>
  // [--profile p] serve --isolated …` and keeps its lock, update marker and
  // profiles under the remote ${HERMES_HOME:-$HOME/.hermes}. The fork's
  // installer only creates `janitor` (~/.janitor). So against a Janitor host it
  // cannot start, and against an upstream install it would connect to Hermes,
  // not Janitor. Not verified with Janitor: not offered (settings.gateway.
  // sshErrNotInstalled says so for an existing SSH setup). The SSH card is
  // filtered by P9-cloud-mode-card and the connection kind by
  // P9-cloud-connection-kind.

  // ---- No diagnostics upload to Nous ---------------------------------------
  {
    id: 'P9-no-diagnostics-boundary',
    purpose: 'Crash screen: drop "Send diagnostics to Nous" (logs stay one click away)',
    file: 'src/components/error-boundary.tsx',
    find:
      '        <Button onClick={() => requestSendDiagnostics(error.stack || error.message)} variant="text">\n' +
      '          {t.errors.sendDiagnostics}\n' +
      '        </Button>\n',
    replace: '',
    count: 1
  },
  {
    id: 'P9-no-diagnostics-boundary-import',
    purpose: 'Unused after P9-no-diagnostics-boundary',
    file: 'src/components/error-boundary.tsx',
    find: "import { requestSendDiagnostics } from '@/store/send-diagnostics'\n",
    replace: '',
    count: 1
  },
  {
    id: 'P9-no-diagnostics-turn-error',
    purpose: 'Failed-turn card: drop "Send diagnostics" (Copy diagnostics and Open logs stay)',
    file: 'src/components/assistant-ui/thread/assistant-message.tsx',
    find:
      '        <button\n' +
      '          className="aui-error-details-link"\n' +
      '          onClick={() => requestSendDiagnostics(diagnosticsText())}\n' +
      '          type="button"\n' +
      '        >\n' +
      '          {copy.errorSendDiagnostics}\n' +
      '        </button>\n',
    replace: '',
    count: 1
  },
  {
    id: 'P9-no-diagnostics-turn-error-import',
    purpose: 'Unused after P9-no-diagnostics-turn-error',
    file: 'src/components/assistant-ui/thread/assistant-message.tsx',
    find: "import { requestSendDiagnostics } from '@/store/send-diagnostics'\n",
    replace: '',
    count: 1
  },
  {
    id: 'P9-no-diagnostics-update-error',
    purpose: 'Failed app update: drop "Send diagnostics" (the update output stays visible and copyable)',
    file: 'src/app/update-error-report.tsx',
    find:
      '      {!report ? (\n' +
      '        <Button onClick={startReport} variant="text">\n' +
      '          {t.errors.sendDiagnostics}\n' +
      '        </Button>\n' +
      '      ) : ',
    replace: '      {!report ? null /* Janitor build: no diagnostics upload to Nous */ : ',
    count: 1
  },

  // ---- Nous billing only for a Nous account --------------------------------
  {
    id: 'P9-billing-flag',
    purpose: 'Settings: the Billing entry is shown only when a Nous account (or its free tier) is behind it',
    file: 'src/app/settings/index.tsx',
    find: "  const canViewPlans = billingPresentation.status === 'normal' && Boolean(billingPresentation.plan?.action)\n",
    replace:
      "  const canViewPlans = billingPresentation.status === 'normal' && Boolean(billingPresentation.plan?.action)\n" +
      '  // Janitor build: without a Nous sign-in the page is only a Nous sign-in pitch.\n' +
      "  const janitorShowBilling = billingPresentation.status === 'normal' || billingPresentation.status === 'free_tier'\n",
    count: 1
  },
  {
    id: 'P9-billing-nav-open',
    purpose: 'Settings: wrap the Billing nav entry in janitorShowBilling (opening half)',
    file: 'src/app/settings/index.tsx',
    find: "          {\n            active: activeView === 'billing',\n            children: [",
    replace: "          ...(janitorShowBilling\n            ? [\n          {\n            active: activeView === 'billing',\n            children: [",
    count: 1
  },
  {
    id: 'P9-billing-nav-close',
    purpose: 'Settings: wrap the Billing nav entry in janitorShowBilling (closing half)',
    file: 'src/app/settings/index.tsx',
    find: "            id: 'billing',\n            label: t.settings.nav.billing,\n            onSelect: () => setActiveView('billing')\n          },",
    replace:
      "            id: 'billing',\n            label: t.settings.nav.billing,\n            onSelect: () => setActiveView('billing')\n          }\n              ]\n            : []),",
    count: 1
  },
  {
    id: 'P9-billing-nav-deps',
    purpose: 'Settings: recompute the nav when the billing state resolves',
    file: 'src/app/settings/index.tsx',
    find: '      billingView,\n      canViewPlans,\n      keysView,',
    replace: '      billingView,\n      canViewPlans,\n      janitorShowBilling,\n      keysView,',
    count: 1
  },
  // The redesign (upstream's default shell since v1.0) opens Settings on a home
  // page whose «Cuenta» section always listed Billing: same rule there.
  {
    id: 'P9-billing-home-import',
    purpose: 'Settings home (redesign): read the billing state the classic nav already reads',
    file: 'src/app/settings/settings-home.tsx',
    find: "import { PLUGINS_NAV_ICON, usePluginSettingsEntries } from './plugin-settings'\n",
    replace:
      "import { deriveBillingView, useBillingState, useSubscriptionState } from './billing/use-billing-state'\n" +
      "import { PLUGINS_NAV_ICON, usePluginSettingsEntries } from './plugin-settings'\n",
    count: 1
  },
  {
    id: 'P9-billing-home-flag',
    purpose: 'Settings home (redesign): the Billing row is shown only when a Nous account (or its free tier) is behind it',
    file: 'src/app/settings/settings-home.tsx',
    find: '  const pluginEntries = usePluginSettingsEntries()\n',
    replace:
      '  const pluginEntries = usePluginSettingsEntries()\n' +
      '  // Janitor build: without a Nous sign-in the page is only a Nous sign-in pitch.\n' +
      '  const billingStatus = deriveBillingView(useBillingState().data, useSubscriptionState().data).status\n' +
      "  const janitorShowBilling = billingStatus === 'normal' || billingStatus === 'free_tier'\n",
    count: 1
  },
  {
    id: 'P9-billing-home-row',
    purpose: 'Settings home (redesign): wrap the Billing row in janitorShowBilling',
    file: 'src/app/settings/settings-home.tsx',
    find:
      '        {\n' +
      "          id: 'billing',\n" +
      '          label: labels.billing,\n' +
      '          description: copy.rows.billing,\n' +
      '          icon: Users,\n' +
      "          onSelect: () => openTab('billing')\n" +
      '        },\n',
    replace:
      '        ...(janitorShowBilling\n' +
      '          ? [\n' +
      '              {\n' +
      "                id: 'billing' as const,\n" +
      '                label: labels.billing,\n' +
      '                description: copy.rows.billing,\n' +
      '                icon: Users,\n' +
      "                onSelect: () => openTab('billing')\n" +
      '              }\n' +
      '            ]\n' +
      '          : []),\n',
    count: 1
  },
  {
    id: 'P9-billing-redirect-helper',
    purpose: 'Settings: the rule that sends ?tab=billing to Providers without a Nous account (F10-52)',
    file: 'src/app/settings/index.tsx',
    find: '/** The Settings pages that carry the page hero band',
    replace: `${BILLING_REDIRECT_SOURCE}\n/** The Settings pages that carry the page hero band`,
    count: 1
  },
  {
    id: 'P9-billing-redirect',
    purpose: 'Settings: ?tab=billing from any door (⌘K, links, deep link) goes to Providers when the page would only be a Nous sign-in',
    file: 'src/app/settings/index.tsx',
    find: "  const janitorShowBilling = billingPresentation.status === 'normal' || billingPresentation.status === 'free_tier'\n",
    replace:
      "  const janitorShowBilling = billingPresentation.status === 'normal' || billingPresentation.status === 'free_tier'\n" +
      '\n' +
      '  useEffect(() => {\n' +
      '    const janitorTarget = janitorBillingRedirect(requestedTab, billingPresentation.status)\n' +
      '\n' +
      '    if (janitorTarget) {\n' +
      '      setActiveView(janitorTarget)\n' +
      '    }\n' +
      '  }, [billingPresentation.status, requestedTab, setActiveView])\n',
    count: 1
  },
  {
    id: 'P9-billing-view-guard',
    purpose: 'Settings: the Billing view draws the Nous page only with a Nous account behind it (nothing while loading or redirecting)',
    file: 'src/app/settings/index.tsx',
    find: "  ) : activeView === 'billing' ? (\n    <BillingSettings />\n",
    replace: "  ) : activeView === 'billing' ? (\n    janitorShowBilling ? <BillingSettings /> : null\n",
    count: 1
  },
  {
    id: 'P9-billing-no-palette',
    purpose: '⌘K: no «Facturación» destination (the page is the Nous account\'s; Settings keeps it when one is signed in)',
    file: 'src/app/command-palette/settings-destinations.ts',
    find: '    ...DESTINATIONS.filter(entry => portal || !entry.portalOnly).map(entry => {\n',
    replace:
      '    ...DESTINATIONS.filter(entry => portal || !entry.portalOnly)\n' +
      "      .filter(entry => entry.key !== 'billing') // Janitor build (F10-52): Nous billing is not a ⌘K destination\n" +
      '      .map(entry => {\n',
    count: 1
  },

  // ---- F10-52: «Repetir la configuración inicial» only where it can run -----
  // P9-no-onboarding-chat makes startOnboarding() refuse in the classic shell, so
  // the Settings row (Avanzado) could only fail there. The redesign reruns the
  // setup guide dialog, which works: the row stays in that shell.
  {
    id: 'P9-no-rerun-onboarding-classic',
    purpose: 'Classic shell: Settings does not offer «Repetir la configuración inicial» (the guided chat is off, the button always failed)',
    file: 'src/app/settings/onboarding-settings.tsx',
    find: '  return (\n    <ListRow\n',
    replace:
      '  // Janitor build (F10-52): without the guided chat (P9-no-onboarding-chat) only the setup guide reruns.\n' +
      '  if (!setupGuide) {\n' +
      '    return null\n' +
      '  }\n' +
      '\n' +
      '  return (\n    <ListRow\n',
    count: 1
  }
]
