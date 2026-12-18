// P18 (task F1-30, plan decision 2.10; redone on Hermes v1.0.4 by F10-44): the
// Janitor app does not offer Hermes' Skills Hub nor its plugin catalog, nor the
// one-click list of upstream's optional skills (same reason: directive #19).
//
// Up to v0.x both were pages of hermes-agent.nousresearch.com in an iframe.
// Since v1.0 the Capabilities pages draw them natively from the public feed
// (capabilities/catalog/catalog-data.ts: nousresearch.github.io/hermes-agent/
// docs/api/{skills,plugins}.json), with a «submit a mod» banner that links to
// Hermes' docs. The build makes that feed empty without asking the network, so
// the pages list what is installed and nothing from outside the Janitor
// catalog; the official-skill rows (backend `skills.official`) are dropped too.
// Installing a plugin from a Git URL stays (the banner's management actions).
//
// P18 (task F8-09, plan proyectos.md decisions 7.3 and 7.15): one «Proyectos».
// Janitor's Proyectos tab (desktop plugin) is the only thing with that name, so
// upstream's way of grouping the Sessions sidebar by project is hidden:
//   - the «Proyecto» grouping is no longer offered (filter menu and the
//     `view.cycleSidebarGrouping` keybind both walk SIDEBAR_GROUPING_ORDER);
//   - the project tree is never drawn, whatever is stored: a user who had picked
//     it (localStorage `hermes.desktop.agentsGroupedByWorkspace` and its
//     all-profiles twin) lands on the plain list with their date/status grouping,
//     and the paths that flip it on (⌘K, open folder, a repo scan) cannot trap
//     anyone in a mode the menu no longer offers;
//   - the ⌘K «Proyectos» group, whose only job is entering that tree, is gone;
//   - v1.0 adds upstream projects to the redesign sidebar, created from an
//     agent's menu («New project») or a session's «Move to project» submenu:
//     neither entry is offered. Projects that already exist in the agent's
//     upstream list (Janitor's reflejo writes adopted projects there) still show
//     under the agent; whether they should is an open question for the owner.
// The tree's disk scan for Git repos is switched off in the seed
// (assets/janitor/config.yaml: desktop.repo_scan_enabled: false).
//
// Sessions shows every agent's sessions by default (decision 15). Only the
// fallback for «nothing stored» changes: storedBoolean returns the stored value
// when there is one, so whoever already chose one agent (or all) keeps it.
// Upstream's host.openSession({profile}) also forced «todos» on every plugin open
// (sdk/plugin-open-session-plan.ts); the Janitor build only widens the list when
// the session belongs to an agent other than the active one (the Proyectos page
// says so), so opening the active agent's session keeps «solo un agente».
//
// D6 (owner decision for the v1.0.4 sync, task F10-44): what needs a Nous
// account or shows the Hermes brand is hidden. Most of it is switched off by the
// seed config, not by a patch (`nous.guest: false`: free tier, guest sign-in,
// terms bar, connector nudge; `tools.connectors.enabled: false`: hosted
// connectors). The patches below cover what has no config switch:
//   - Backup → «Transfer to Hermes Cloud» (card, ⌘K row, nav label);
//   - the «Hermes Bench» link in the model picker's task-rankings help;
//   - Bot Screen's Nous-managed variant (Hermes Cloud runtimes); the local
//     screen («Pantalla», TigerVNC + Xfce on the gateway host) stays (owner
//     decision 2026-12-14);
//   - the «Documentation» links to Hermes' docs site (Settings);
//   - About → the update-channel row, whole (owner decision 2026-12-14);
//   - shared metrics, all of it (owner decision 2026-12-14).

export const HIDDEN_SURFACE_PATCHES = [
  // ---- Skills Hub and plugin catalog -----------------------------------------
  {
    id: 'P18-no-public-catalog',
    purpose:
      'Capabilities → Skills / Plugins: the public Hermes catalog feed is never downloaded (empty library, installed rows stay)',
    file: 'src/app/capabilities/catalog/catalog-data.ts',
    find: '    queryFn: () => fetchCatalog(kind),\n',
    replace:
      '    // Janitor build: skills and plugins come from the Janitor catalog only (directive #19).\n' +
      '    queryFn: async (): Promise<CatalogEntry[]> => [],\n',
    count: 1
  },
  {
    id: 'P18-no-official-skill-list',
    purpose: 'Capabilities → Skills: upstream optional skills (one-click install) are not listed',
    file: 'src/app/capabilities/catalog/skill-catalog.tsx',
    find: '    ...officialEntries.filter(entry => !installedByIdentifier.has(entry.identifier) && !skillsByName.has(entry.name))\n',
    replace:
      '    ...officialEntries\n' +
      '      .filter(entry => !installedByIdentifier.has(entry.identifier) && !skillsByName.has(entry.name))\n' +
      '      .filter(() => false) // Janitor build: skills come from the Janitor catalog only\n',
    count: 1
  },
  {
    id: 'P18-no-catalog-developer-open',
    purpose: 'Capabilities: the «submit a mod» banner (Hermes docs and catalog links) is hidden; its management actions stay',
    file: 'src/app/capabilities/catalog/catalog-developer.tsx',
    find:
      '    <section data-catalog-section="developer">\n' +
      '      <header className="catalog-section-heading"><h2>{d.heading}</h2></header>\n',
    replace:
      '    <section data-catalog-section="developer">\n' +
      '      {/* Janitor build: no invitation to publish in the upstream catalog (directive #19). */}\n' +
      '      {false && (<>\n' +
      '      <header className="catalog-section-heading"><h2>{d.heading}</h2></header>\n',
    count: 1
  },
  {
    id: 'P18-no-catalog-developer-close',
    purpose: 'Closing half of P18-no-catalog-developer-open',
    file: 'src/app/capabilities/catalog/catalog-developer.tsx',
    find: '      </div>\n      {actions && <div className="catalog-developer-management">{actions}</div>}\n',
    replace: '      </div>\n      </>)}\n      {actions && <div className="catalog-developer-management">{actions}</div>}\n',
    count: 1
  },

  // F10-52: the same Skills Hub and plugin catalog reached by deep link. A
  // janitor://skill/install?identifier=… link installed from upstream's Skills
  // Hub (installHubSkill) and janitor://plugin/install?catalog=… resolved a name
  // in upstream's curated catalog (backend plugins.catalog.lookup): both are
  // ignored now. A `catalog` param still claims the link outright, so a `repo`
  // riding along is never installed instead.
  //
  // Owner decision 2026-12-17 («quitar solo el enlace»): no janitor:// link
  // installs anything. plugin/install?repo=… and its legacy plugin-agent/ and
  // plugin-desktop/ forms are ignored too, so a link never makes the app clone or
  // probe a repository (probePluginRepo), and mcp/install?… no longer opens the
  // MCP install dialog. Every external link (argv at launch, second instance,
  // macOS open-url) reaches the renderer through the same handler
  // (use-desktop-integrations.ts → resolveDeepLinkAction); `open/<path>` only
  // navigates to an in-app route, and no route installs from its parameters.
  // Installing a plugin by pasting a repository URL in Settings (marked
  // «sin verificar») stays.
  {
    id: 'P18-no-catalog-deep-link',
    purpose: 'Deep link plugin/install?catalog=…: ignored (upstream curated catalog, directive #19)',
    file: 'src/lib/deeplink-routes.ts',
    find: "    return { type: 'plugin-catalog-install', name: payload.params.catalog.trim() }\n",
    replace: "    return { type: 'ignore' } // Janitor build (F10-52): no upstream plugin catalog (directive #19)\n",
    count: 1
  },
  {
    id: 'P18-no-skill-hub-deep-link',
    purpose: 'Deep link skill/install?identifier=…: ignored (upstream Skills Hub, directive #19)',
    file: 'src/lib/deeplink-routes.ts',
    find:
      "    return payload.name === 'install' && identifier && identifier === identifier.trim()\n" +
      "      ? { type: 'skill-install', identifier }\n" +
      "      : { type: 'ignore' }\n",
    replace:
      '    // Janitor build (F10-52): skills come from the Janitor catalog only (directive #19).\n' +
      "    return (false as boolean) && payload.name === 'install' && identifier && identifier === identifier.trim()\n" +
      "      ? { type: 'skill-install', identifier }\n" +
      "      : { type: 'ignore' }\n",
    count: 1
  },

  {
    id: 'P18-no-plugin-repo-deep-link',
    purpose: 'Deep link plugin/install?repo=…: ignored (owner, 2026-12-17: no link installs; pasting a URL in Settings stays)',
    file: 'src/lib/deeplink-routes.ts',
    find: "  if (payload.kind === 'plugin' && payload.name === 'install' && repo) {\n",
    replace:
      '  // Janitor build (owner, 2026-12-17): no janitor:// link installs a plugin.\n' +
      "  if ((false as boolean) && payload.kind === 'plugin' && payload.name === 'install' && repo) {\n",
    count: 1
  },
  {
    id: 'P18-no-plugin-agent-deep-link',
    purpose: 'Legacy deep link plugin-agent/<repo>: ignored (owner, 2026-12-17)',
    file: 'src/lib/deeplink-routes.ts',
    find: "  if (payload.kind === 'plugin-agent' && repo) {\n",
    replace: "  if ((false as boolean) && payload.kind === 'plugin-agent' && repo) { // Janitor build: no link installs\n",
    count: 1
  },
  {
    id: 'P18-no-plugin-desktop-deep-link',
    purpose: 'Legacy deep link plugin-desktop/<repo>: ignored (owner, 2026-12-17)',
    file: 'src/lib/deeplink-routes.ts',
    find: "  if (payload.kind === 'plugin-desktop' && repo) {\n",
    replace: "  if ((false as boolean) && payload.kind === 'plugin-desktop' && repo) { // Janitor build: no link installs\n",
    count: 1
  },
  {
    id: 'P18-no-mcp-install-deep-link',
    purpose: 'Deep link mcp/install?…: no MCP install dialog from a link (no janitor:// link installs anything)',
    file: 'src/app/contrib/hooks/use-desktop-integrations.ts',
    find: "      if (payload.kind === 'mcp' && payload.name === 'install') {\n",
    replace:
      '      // Janitor build (F10-52): no janitor:// link installs anything; `mcp` is a reserved kind,\n' +
      '      // so the link then resolves to «ignore» and no navigation.\n' +
      "      if ((false as boolean) && payload.kind === 'mcp' && payload.name === 'install') {\n",
    count: 1
  },

  // ---- the same catalogs from the chat (F10-52) ------------------------------
  // The seed switches the desktop chat's `catalog` toolset off (manage_catalog:
  // search + install from upstream's Skills Hub and plugin catalog;
  // assets/janitor/config.yaml agent.disabled_toolsets, layout v3 for existing
  // homes). Should a home still have it, its approval card is never drawn: the
  // call shows as a plain tool row, with no «Instalar».
  {
    id: 'P18-no-catalog-install-card',
    purpose: 'Chat: a manage_catalog call never draws the install approval card (no «Instalar» from upstream catalogs)',
    file: 'src/components/assistant-ui/catalog-install-tool.tsx',
    find: '  if (opens && request && connectionRequestOwnsPart(props, request)) {\n',
    replace:
      '  // Janitor build (F10-52): no install from upstream\'s catalogs from the chat (directive #19).\n' +
      '  if ((false as boolean) && opens && request && connectionRequestOwnsPart(props, request)) {\n',
    count: 1
  },
  {
    id: 'P18-no-catalog-install-spinner',
    purpose: 'Chat: a running manage_catalog call is a plain tool row too (no «preparing» card waiting for an approval)',
    file: 'src/components/assistant-ui/catalog-install-tool.tsx',
    find: "  if (props.result !== undefined || props.status?.type !== 'running') {\n    return <ToolFallback {...props} />\n",
    replace:
      "  if ((true as boolean) || props.result !== undefined || props.status?.type !== 'running') {\n" +
      '    return <ToolFallback {...props} />\n',
    count: 1
  },

  // ---- Settings ▸ Delegation: «Instalar plugin» (F10-52) -----------------------
  // It looked Advanced Delegation up in upstream's plugin catalog and opened its
  // install. Turning it on (installed but off) and restarting stay.
  {
    id: 'P18-no-delegation-catalog-install',
    purpose: 'Settings ▸ Delegation: no «Instalar plugin» button (it installs from upstream\'s plugin catalog)',
    file: 'src/app/settings/delegation/routing-section.tsx',
    find: "    state === 'missing' ? (\n      <Button onClick={() => void installAdvancedDelegation(owner, r.installUnavailable)} size=\"sm\" variant=\"outline\">\n",
    replace:
      "    (false as boolean) && state === 'missing' ? ( // Janitor build: no install from upstream's catalog\n" +
      '      <Button onClick={() => void installAdvancedDelegation(owner, r.installUnavailable)} size="sm" variant="outline">\n',
    count: 1
  },

  // ---- Upstream project grouping ---------------------------------------------
  {
    id: 'P18-no-project-grouping-option',
    purpose: 'Sessions sidebar: «Proyecto» is not offered as a grouping (filter menu, cycle keybind)',
    file: 'src/store/layout.ts',
    find: "export const SIDEBAR_GROUPING_ORDER = ['date', 'project', 'status', 'profile'] as const\n",
    replace:
      "export const SIDEBAR_GROUPING_ORDER = (['date', 'project', 'status', 'profile'] as const).filter(\n" +
      // `: boolean` keeps 'project' in SidebarGrouping: a stored or upstream-sent value still typechecks.
      "  (id): boolean => id !== 'project' // Janitor build: the only «Proyectos» is Janitor's tab\n" +
      ')\n',
    count: 1
  },
  {
    id: 'P18-project-grouping-off',
    purpose: 'Sessions sidebar: the project tree is never drawn, even for a user who had it stored',
    file: 'src/store/layout.ts',
    find: '  (showAll, flat, allProfiles) => (showAll ? allProfiles : flat)\n',
    replace: '  () => false // Janitor build: upstream project grouping hidden (stored choice ignored)\n',
    count: 1
  },
  {
    id: 'P18-no-palette-projects',
    purpose: '⌘K: the «Proyectos» group (enters the hidden project tree) is not listed',
    file: 'src/app/command-palette/index.tsx',
    find: '      projectGroup,\n      commandPaletteGroup(interfaceMode, t, contributedItems),\n',
    replace:
      '      ...(false ? [projectGroup] : []), // Janitor build: no upstream project tree\n' +
      '      commandPaletteGroup(interfaceMode, t, contributedItems),\n',
    count: 1
  },
  {
    id: 'P18-no-palette-open-folder-path',
    purpose: '⌘K: typing a folder path no longer offers «Abrir carpeta como proyecto»',
    file: 'src/app/command-palette/index.tsx',
    find: '    if (FOLDER_PATH_RE.test(directId)) {\n',
    replace: '    if (false && FOLDER_PATH_RE.test(directId)) {\n',
    count: 1
  },
  {
    id: 'P18-no-agent-new-project',
    purpose: 'Redesign sidebar: an agent\'s menu does not offer «New project» (upstream projects)',
    file: 'src/app/chat/sidebar/portal/portal-agent-menu.tsx',
    find:
      '      <kit.Item onSelect={() => openPortalCreateProjectDialog({ agentLabel: agent.label, owner })}>\n' +
      '        <Codicon aria-hidden name="folder" size="1rem" />\n' +
      '        New project\n' +
      '      </kit.Item>\n',
    replace:
      "      {/* Janitor build: the only «Proyectos» is Janitor's tab (decision 7.3). */}\n" +
      '      {false && (\n' +
      '        <kit.Item onSelect={() => openPortalCreateProjectDialog({ agentLabel: agent.label, owner })}>\n' +
      '          <Codicon aria-hidden name="folder" size="1rem" />\n' +
      '          New project\n' +
      '        </kit.Item>\n' +
      '      )}\n',
    count: 1
  },
  {
    id: 'P18-no-move-to-project-open',
    purpose: 'Session menu: no «Move to project» submenu (upstream projects, both shells)',
    file: 'src/app/chat/sidebar/session-actions-menu.tsx',
    find:
      '      <kit.Sub>\n' +
      '        <kit.SubTrigger disabled={!sessionId || (!portal && !actionScope.ambient)}>\n',
    replace:
      "      {/* Janitor build: the only «Proyectos» is Janitor's tab (decision 7.3). */}\n" +
      '      {false && (\n' +
      '      <kit.Sub>\n' +
      '        <kit.SubTrigger disabled={!sessionId || (!portal && !actionScope.ambient)}>\n',
    count: 1
  },
  {
    id: 'P18-no-move-to-project-close',
    purpose: 'Closing half of P18-no-move-to-project-open',
    file: 'src/app/chat/sidebar/session-actions-menu.tsx',
    find: '        </kit.SubContent>\n      </kit.Sub>\n      {tabItems.length > 0 && (\n',
    replace: '        </kit.SubContent>\n      </kit.Sub>\n      )}\n      {tabItems.length > 0 && (\n',
    count: 1
  },
  {
    id: 'P18-all-agents-by-default',
    purpose: 'Sessions sidebar: with nothing stored, it lists every agent\'s sessions; a stored choice is kept',
    file: 'src/store/profile.ts',
    find: 'export const $showAllProfiles = atom<boolean>(storedBoolean(SHOW_ALL_PROFILES_STORAGE_KEY, false))\n',
    replace: 'export const $showAllProfiles = atom<boolean>(storedBoolean(SHOW_ALL_PROFILES_STORAGE_KEY, true))\n',
    count: 1
  },
  {
    id: 'P18-open-session-keeps-scope',
    purpose:
      'A plugin opening a session of the ACTIVE agent (Proyectos page) leaves the «un agente / todos» choice alone; only another agent widens it',
    file: 'src/sdk/plugin-open-session-plan.ts',
    find:
      '      dialWithoutSwitching: profile !== activeProfile ? profile : null,\n' +
      '      requireActiveProfileForHydration: false,\n' +
      '      showAllProfiles: true,\n',
    replace:
      '      dialWithoutSwitching: profile !== activeProfile ? profile : null,\n' +
      '      requireActiveProfileForHydration: false,\n' +
      '      showAllProfiles: profile !== activeProfile ? true : null, // Janitor build: keep a stored choice when it already shows the session\n',
    count: 1
  },

  // ---- D6: transfer to Hermes Cloud ------------------------------------------
  {
    id: 'P18-no-cloud-transfer',
    purpose: 'Settings → Backup: the «Transfer to Hermes Cloud» card is never offered (backup and restore stay)',
    file: 'src/lib/hermes-cloud-agents.ts',
    find: 'export const transferAvailable = (): boolean => !servedByHermesCloud()\n',
    replace:
      '// Janitor build: the Nous cloud needs a Nous account; no transfer to it (decision D6).\n' +
      'export const transferAvailable = (): boolean => false && !servedByHermesCloud()\n',
    count: 1
  },
  {
    id: 'P18-no-cloud-transfer-palette',
    purpose: '⌘K: no «transfer to the cloud» row; the backup row stays',
    file: 'src/app/settings/backup-palette.ts',
    find: '    ...(servedByHermesCloud()\n      ? []\n',
    replace: '    ...(true || servedByHermesCloud() // Janitor build: no transfer to the Nous cloud (decision D6)\n      ? []\n',
    count: 1
  },
  {
    id: 'P18-backup-only-nav',
    purpose: 'Settings nav (classic): the entry is «Copia de seguridad», without «y transferencia» or the cloud icon',
    file: 'src/app/settings/index.tsx',
    find:
      "            icon: servedByHermesCloud() ? Archive : CloudUpload,\n" +
      "            id: 'backup',\n" +
      '            label: servedByHermesCloud() ? t.settings.nav.backupOnly : t.settings.nav.backup,\n',
    replace:
      '            // Janitor build: backup only, no transfer to the Nous cloud (decision D6).\n' +
      "            icon: true || servedByHermesCloud() ? Archive : CloudUpload,\n" +
      "            id: 'backup',\n" +
      '            label: true || servedByHermesCloud() ? t.settings.nav.backupOnly : t.settings.nav.backup,\n',
    count: 1
  },
  {
    id: 'P18-backup-only-home',
    purpose: 'Settings home (redesign): the row is «Copia de seguridad», without «y transferencia» or the cloud icon',
    file: 'src/app/settings/settings-home.tsx',
    find: '  const cloudServed = servedByHermesCloud()\n',
    replace: '  const cloudServed = true || servedByHermesCloud() // Janitor build: backup only (decision D6)\n',
    count: 1
  },
  {
    id: 'P18-backup-only-advanced',
    purpose: 'Settings → Advanced (redesign): the backup link is titled «Copia de seguridad»',
    file: 'src/app/settings/model-settings-unified.tsx',
    find: '          onClick={() => void navigate(`${SETTINGS_ROUTE}?tab=backup`)}\n          title={t.settings.nav.backup}\n',
    replace:
      '          onClick={() => void navigate(`${SETTINGS_ROUTE}?tab=backup`)}\n' +
      '          title={t.settings.nav.backupOnly /* Janitor build: no transfer (decision D6) */}\n',
    count: 1
  },

  // ---- D6: Hermes Bench ------------------------------------------------------
  {
    id: 'P18-no-bench-link-open',
    purpose: 'Model picker → task rankings help: no «Hermes Bench» link to the Nous portal (the explanation stays)',
    file: 'src/app/shell/model-picker/benchmark-help-popover.tsx',
    find:
      '        <p className="mp-help-body">{copy.taskRankingsBody}</p>\n' +
      '        <a\n' +
      '          aria-label={`${copy.viewBench}${copy.opensInNewTab}`}\n',
    replace:
      '        <p className="mp-help-body">{copy.taskRankingsBody}</p>\n' +
      '        {/* Janitor build: the benchmark page lives on the Nous portal (decision D6). */}\n' +
      '        {false && (\n' +
      '        <a\n' +
      '          aria-label={`${copy.viewBench}${copy.opensInNewTab}`}\n',
    count: 1
  },
  {
    id: 'P18-no-bench-link-close',
    purpose: 'Closing half of P18-no-bench-link-open',
    file: 'src/app/shell/model-picker/benchmark-help-popover.tsx',
    find: '          <ExternalLink aria-hidden size={14} />\n        </a>\n      </ModelPickerPortal>\n',
    replace: '          <ExternalLink aria-hidden size={14} />\n        </a>\n        )}\n      </ModelPickerPortal>\n',
    count: 1
  },

  // ---- D6: upstream update channel -------------------------------------------
  // Owner decision 2026-12-14: Janitor's channel is fixed (`stable`, directive 13),
  // so Settings ▸ About shows no channel row at all: neither the stable/canary/main
  // selector of a source checkout (client or remote backend) nor the packaged
  // build's badge with its download of upstream's canary/stable builds. The
  // «Actualizaciones» group keeps Janitor's own rows (P22 auto-update, prestage).
  {
    id: 'P18-no-update-channel-row',
    purpose: 'Settings ▸ About (both shells): no update-channel row (selector, badge, upstream downloads); the channel is fixed',
    file: 'src/app/settings/update-channel-row.tsx',
    find: "export function UpdateChannelRow({ target = 'client', title }: UpdateChannelRowProps = {}): ReactElement | null {\n",
    replace:
      'export function UpdateChannelRow(_props: UpdateChannelRowProps = {}): ReactElement | null {\n' +
      "  // Janitor build: the release channel is fixed (stable, directive 13; decision D6, 2026-12-14).\n" +
      '  return null\n' +
      '}\n' +
      '\n' +
      '/** Upstream\'s row, kept for the sync diff; nothing renders it in the Janitor build. */\n' +
      "export function UpstreamUpdateChannelRow({ target = 'client', title }: UpdateChannelRowProps = {}): ReactElement | null {\n",
    count: 1
  },

  // ---- D6: Bot Screen, only its Nous-managed variant --------------------------
  // Owner decision 2026-12-14: the agent's own desktop («Pantalla»: TigerVNC + Xfce
  // on the gateway host) stays; what is hidden is the variant a Hermes Cloud
  // runtime serves (`isManagedBackend`: a `cloud` connection or a window served by
  // the Nous cloud), whose copy pitches the Nous plans («8 GB de memoria o más»).
  // Every surface reads its tone from useScreenPortalState and every door opens
  // through openBotScreen, so those two gates cover sidebar portal, hero, live row,
  // pane, auto-open and ⌘K; the two «Abrir pantalla» menus skip a managed bot.
  {
    id: 'P18-no-managed-screen-tone',
    purpose: 'Bot Screen: a Nous-managed bot\'s screen reads as unsupported on every surface (portal, hero, live row render nothing)',
    file: 'src/plugins/hermes-bots/screen-portal.tsx',
    find: '    tone: portalTone(status, state?.lease ?? null, state?.viewer ?? null, state?.unavailable)\n',
    replace:
      '    // Janitor build: the Nous-managed variant of Screen is not offered (decision D6, 2026-12-14).\n' +
      "    tone: isManagedBackend(bot) ? ('unsupported' as PortalTone) : portalTone(status, state?.lease ?? null, state?.viewer ?? null, state?.unavailable)\n",
    count: 1
  },
  {
    id: 'P18-no-managed-screen-open-import',
    purpose: 'Bot Screen: openBotScreen needs isManagedBackend (see P18-no-managed-screen-open)',
    file: 'src/plugins/hermes-bots/screen-open.tsx',
    find: "import { displayRequest, type DisplayStatus } from './screen-connection'\n",
    replace: "import { displayRequest, type DisplayStatus, isManagedBackend } from './screen-connection'\n",
    count: 1
  },
  {
    id: 'P18-no-managed-screen-open',
    purpose: 'Bot Screen: no pane opens for a Nous-managed bot (menus, ⌘K, auto-open, hero all go through openBotScreen)',
    file: 'src/plugins/hermes-bots/screen-open.tsx',
    find: 'export function openBotScreen(bot: RosterRow, meta?: BotMeta | null): void {\n',
    replace:
      'export function openBotScreen(bot: RosterRow, meta?: BotMeta | null): void {\n' +
      '  // Janitor build: the Nous-managed variant of Screen is not offered (decision D6, 2026-12-14).\n' +
      '  if (isManagedBackend(bot)) {\n' +
      "    host.notify({ kind: 'info', message: botsText().screen.portalUnsupported })\n" +
      '\n' +
      '    return\n' +
      '  }\n' +
      '\n',
    count: 1
  },
  {
    id: 'P18-no-managed-screen-menu-import',
    purpose: 'Bots pane (classic): bot-row needs isManagedBackend (see P18-no-managed-screen-menu-open)',
    file: 'src/plugins/hermes-bots/bot-row.tsx',
    find: "import { openBotScreen, toggleBotScreenAutoOpen } from './screen-open'\n",
    replace:
      "import { isManagedBackend } from './screen-connection'\n" +
      "import { openBotScreen, toggleBotScreenAutoOpen } from './screen-open'\n",
    count: 1
  },
  {
    id: 'P18-no-managed-screen-menu-open',
    purpose: 'Bots pane (classic): a Nous-managed bot\'s menu has no «Abrir pantalla» item nor its auto-open toggle',
    file: 'src/plugins/hermes-bots/bot-row.tsx',
    find: '        <ContextMenuItem onSelect={() => openBotScreen(bot, meta)}>{b.screen.menu}</ContextMenuItem>\n',
    replace:
      '        {/* Janitor build: the Nous-managed variant of Screen is not offered (decision D6, 2026-12-14). */}\n' +
      '        {!isManagedBackend(bot) && (<>\n' +
      '        <ContextMenuItem onSelect={() => openBotScreen(bot, meta)}>{b.screen.menu}</ContextMenuItem>\n',
    count: 1
  },
  {
    id: 'P18-no-managed-screen-menu-close',
    purpose: 'Closing half of P18-no-managed-screen-menu-open',
    file: 'src/plugins/hermes-bots/bot-row.tsx',
    find: '          {b.screen.autoOpenMenu}\n        </ContextMenuCheckboxItem>\n',
    replace: '          {b.screen.autoOpenMenu}\n        </ContextMenuCheckboxItem>\n        </>)}\n',
    count: 1
  },
  {
    id: 'P18-no-managed-agent-screen-import',
    purpose: 'Redesign sidebar: the agent menu needs isManagedBackend (see P18-no-managed-agent-screen-open)',
    file: 'src/app/chat/sidebar/portal/portal-bot-agent-items.tsx',
    find: "import { toggleBotScreenAutoOpen } from '@/plugins/hermes-bots/screen-open'\n",
    replace:
      "import { isManagedBackend } from '@/plugins/hermes-bots/screen-connection'\n" +
      "import { toggleBotScreenAutoOpen } from '@/plugins/hermes-bots/screen-open'\n",
    count: 1
  },
  {
    id: 'P18-no-managed-agent-screen-open',
    purpose: 'Redesign sidebar: a Nous-managed agent\'s menu has no «Abrir pantalla» item nor its auto-open toggle',
    file: 'src/app/chat/sidebar/portal/portal-bot-agent-items.tsx',
    find: '      <kit.Item onSelect={() => void openAgentScreen(owner.connectionId, owner.profile)}>\n',
    replace:
      '      {/* Janitor build: the Nous-managed variant of Screen is not offered (decision D6, 2026-12-14). */}\n' +
      '      {!isManagedBackend(bot) && (<>\n' +
      '      <kit.Item onSelect={() => void openAgentScreen(owner.connectionId, owner.profile)}>\n',
    count: 1
  },
  {
    id: 'P18-no-managed-agent-screen-close',
    purpose: 'Closing half of P18-no-managed-agent-screen-open',
    file: 'src/app/chat/sidebar/portal/portal-bot-agent-items.tsx',
    find: '        {b.screen.autoOpenMenu}\n      </kit.CheckboxItem>\n',
    replace: '        {b.screen.autoOpenMenu}\n      </kit.CheckboxItem>\n      </>)}\n',
    count: 1
  },

  // ---- D6: shared metrics ---------------------------------------------------
  // Owner decision 2026-12-14: hide it all. The opt-ins stay as the engine
  // defaults ship them (telemetry.shared_metrics.enabled/send: false) and the app
  // has no way left to switch them on: the offer never counts as pending (strip,
  // dialog, redesign card and tray all read sharedMetricsOfferPending), the
  // first-run guide drops the question and its «es opcional» line, Settings ▸
  // Privacy drops the switch with its docs link, and every write the app could
  // still make (saveSharedMetricsConsent, behind every answer) is forced to «off».
  {
    id: 'P18-no-metrics-offer',
    purpose: 'Shared metrics: the consent offer is never pending (strip, dialog, redesign card and tray never show)',
    file: 'src/store/shared-metrics.ts',
    find: 'export function sharedMetricsOfferPending(consent: SharedMetricsConsent | null): boolean {\n  return consent?.decided === false\n}\n',
    replace:
      'export function sharedMetricsOfferPending(consent: SharedMetricsConsent | null): boolean {\n' +
      '  // Janitor build: shared metrics are never offered (decision D6, 2026-12-14).\n' +
      '  return false && consent?.decided === false\n' +
      '}\n',
    count: 1
  },
  {
    id: 'P18-metrics-never-on',
    purpose: 'Shared metrics: whatever answer reaches the backend from the app writes enabled/send false',
    file: 'src/store/shared-metrics.ts',
    find: "  const consent = await request<SharedMetricsConsent>('shared_metrics.set', { ...flags, first_run: firstRun })\n",
    replace:
      '  // Janitor build: the app never switches shared metrics on (decision D6, 2026-12-14).\n' +
      '  void flags\n' +
      "  const consent = await request<SharedMetricsConsent>('shared_metrics.set', { enabled: false, send: false, first_run: firstRun })\n",
    count: 1
  },
  {
    id: 'P18-no-metrics-guide',
    purpose: 'First-run guide: no shared-metrics question nor its «Compartir métricas de uso es opcional» line',
    file: 'src/components/onboarding/guide.tsx',
    find:
      '            <p className="text-sm text-muted-foreground">{copy.privacy}</p>\n' +
      '            {consent?.decided === false && (\n',
    replace:
      '            {/* Janitor build: shared metrics are never offered (decision D6, 2026-12-14). */}\n' +
      '            {false && <p className="text-sm text-muted-foreground">{copy.privacy}</p>}\n' +
      '            {false && consent?.decided === false && (\n',
    count: 1
  },
  {
    id: 'P18-no-metrics-settings',
    purpose: 'Settings ▸ Privacy (both shells): no usage-statistics switch nor its «Qué se cuenta» docs link',
    file: 'src/app/settings/config-settings.tsx',
    find: "    showSharedMetrics: !hasOwner && activeSectionId === 'safety' && (portalSafety || subpage === 'privacy')\n",
    replace:
      '    // Janitor build: shared metrics are never offered (decision D6, 2026-12-14).\n' +
      "    showSharedMetrics: false && !hasOwner && activeSectionId === 'safety' && (portalSafety || subpage === 'privacy')\n",
    count: 1
  },

  // ---- D6: Hermes docs site --------------------------------------------------
  {
    id: 'P18-no-docs-home-row',
    purpose: 'Settings home (redesign): no «Documentación» row to the Hermes docs site',
    file: 'src/app/settings/settings-home.tsx',
    find:
      '        {\n' +
      "          id: 'documentation',\n" +
      '          label: t.catalog.documentation,\n' +
      '          description: copy.rows.documentation,\n' +
      '          icon: Book,\n' +
      '          onSelect: () => void openExternalLink(DOCS_URL),\n' +
      '          external: true\n' +
      '        },\n',
    replace:
      '        // Janitor build: the docs site is upstream\'s, not Janitor\'s (decision D6).\n' +
      '        ...(false\n' +
      '          ? [\n' +
      '              {\n' +
      "                id: 'documentation' as const,\n" +
      '                label: t.catalog.documentation,\n' +
      '                description: copy.rows.documentation,\n' +
      '                icon: Book,\n' +
      '                onSelect: () => void openExternalLink(DOCS_URL),\n' +
      '                external: true\n' +
      '              }\n' +
      '            ]\n' +
      '          : []),\n',
    count: 1
  },
  {
    id: 'P18-no-docs-nav-footer',
    purpose: 'Settings (redesign) nav footer: no «Documentación» button to the Hermes docs site',
    file: 'src/app/settings/index.tsx',
    find: '    <Button onClick={() => openExternalLink(DOCS_URL)} size="sm" type="button" variant="ghost">\n',
    replace:
      '    // Janitor build: the docs site is upstream\'s, not Janitor\'s (decision D6).\n' +
      '    false && <Button onClick={() => openExternalLink(DOCS_URL)} size="sm" type="button" variant="ghost">\n',
    count: 1
  },

  // ---- F10-49b: Nous account, credits and support seen on a first launch ----
  {
    id: 'P18-no-debug-share-nous',
    purpose: 'Settings ▸ Sistema ▸ Mantenimiento: no «Enviar a Nous» (a debug bundle uploaded to Nous staff storage; plan 2.2)',
    file: 'src/app/command-center/maintenance.tsx',
    find:
      '        <OpRow\n' +
      '          description={mm.debugShareDesc}\n' +
      '          disabled={sharing}\n' +
      '          label={sharing ? mm.debugShareRunning : mm.debugShare}\n' +
      '          onRun={() => void shareDebug()}\n' +
      '        />\n',
    replace:
      '        {/* Janitor build: debug bundles are not uploaded to Nous (plan 2.2); `janitor debug share --local` stays. */}\n' +
      '        {false && (<OpRow\n' +
      '          description={mm.debugShareDesc}\n' +
      '          disabled={sharing}\n' +
      '          label={sharing ? mm.debugShareRunning : mm.debugShare}\n' +
      '          onRun={() => void shareDebug()}\n' +
      '        />)}\n',
    count: 1
  },
  {
    id: 'P18-no-usage-portal-billing',
    purpose: 'Settings ▸ Uso: no «La facturación y los créditos se gestionan en el portal» link to the Nous portal',
    file: 'src/app/settings/usage/index.tsx',
    find:
      '            <Button\n' +
      '              className="mt-3 text-(--portal-text-brand)"\n' +
      '              onClick={() => openExternal(billingUrl)}\n' +
      '              size="xs"\n' +
      '              type="button"\n' +
      '              variant="text"\n' +
      '            >\n' +
      '              {cc.portalBilling}\n' +
      '              <ExternalLink className="size-3.5" />\n' +
      '            </Button>\n',
    replace:
      '            {/* Janitor build: billing and credits are Nous account flows (plan 2.2). */}\n' +
      '            {false && (<Button\n' +
      '              className="mt-3 text-(--portal-text-brand)"\n' +
      '              onClick={() => openExternal(billingUrl)}\n' +
      '              size="xs"\n' +
      '              type="button"\n' +
      '              variant="text"\n' +
      '            >\n' +
      '              {cc.portalBilling}\n' +
      '              <ExternalLink className="size-3.5" />\n' +
      '            </Button>)}\n',
    count: 1
  },
  {
    id: 'P18-no-nous-voice-route',
    purpose:
      'Settings ▸ Voz: live voices never offer the Nous route (no «Solo créditos de Nous», no Nous credits row, no «Necesita iniciar sesión en Nous»)',
    file: 'src/app/settings/live-voice-access.tsx',
    find: "  const nousRoute = Boolean(signIn?.nous) && typeof held.nous === 'boolean'\n",
    replace:
      '  // Janitor build: Nous account and credits are hidden (plan 2.2); the subscription and API key routes stay.\n' +
      "  const nousRoute = false && Boolean(signIn?.nous) && typeof held.nous === 'boolean'\n",
    count: 1
  },
  {
    id: 'P18-no-design-system-row',
    purpose: '⌘K: no «Sistema de diseño» row (a developer reference page of components with English sample copy)',
    file: 'src/app/redesign/design-system/palette.ts',
    find: '    dispose = $portalShell.get()\n',
    replace: '    // Janitor build: the component reference is a developer page, not part of the product.\n    dispose = false && $portalShell.get()\n',
    count: 1
  }
]
