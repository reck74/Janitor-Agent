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
//   - Bot Screen (the agent's own desktop, whose managed variant is Hermes
//     Cloud's): every entry point reads its tone, which is «unsupported» here,
//     and the two «Screen» menu items and the ⌘K row go with it;
//   - the «Documentation» links to Hermes' docs site (Settings);
//   - About → channel row: the download of upstream's canary/stable builds.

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

  // ---- Upstream project grouping ---------------------------------------------
  {
    id: 'P18-no-project-grouping-option',
    purpose: 'Sessions sidebar: «Proyecto» is not offered as a grouping (filter menu, cycle keybind)',
    file: 'src/store/layout.ts',
    find: "export const SIDEBAR_GROUPING_ORDER = ['date', 'project', 'status', 'profile'] as const\n",
    replace:
      "export const SIDEBAR_GROUPING_ORDER = (['date', 'project', 'status', 'profile'] as const).filter(\n" +
      "  id => id !== 'project' // Janitor build: the only «Proyectos» is Janitor's tab\n" +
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

  // ---- D6: upstream release downloads ----------------------------------------
  {
    id: 'P18-no-upstream-channel-download',
    purpose:
      'Settings → About (packaged build): the channel row keeps its badge but offers no download of upstream canary/stable builds',
    file: 'src/app/settings/update-channel-row.tsx',
    find:
      '      action={\n' +
      '        <Button\n' +
      '          asChild\n' +
      "          className={redesign ? 'text-[length:var(--portal-type-ui-size)]' : undefined}\n",
    replace:
      '      action={\n' +
      "        // Janitor build: those downloads are upstream's builds, not Janitor's (decision D6).\n" +
      '        false && <Button\n' +
      '          asChild\n' +
      "          className={redesign ? 'text-[length:var(--portal-type-ui-size)]' : undefined}\n",
    count: 1
  },

  // ---- D6: Bot Screen --------------------------------------------------------
  {
    id: 'P18-no-bot-screen',
    purpose:
      'Bot Screen: every surface reads the screen as unsupported (sidebar portal, overview, hero, live row render nothing)',
    file: 'src/plugins/hermes-bots/screen-portal.tsx',
    find: "  if (unavailable) {\n    return 'unavailable'\n  }\n",
    replace:
      '  // Janitor build: Bot Screen is not offered (decision D6).\n' +
      '  if (true || unavailable) {\n' +
      "    return 'unsupported'\n" +
      '  }\n',
    count: 1
  },
  {
    id: 'P18-no-bot-screen-menu-open',
    purpose: 'Bots pane (classic): a bot\'s menu has no «Screen» item nor its auto-open toggle',
    file: 'src/plugins/hermes-bots/bot-row.tsx',
    find: '        <ContextMenuItem onSelect={() => openBotScreen(bot, meta)}>{b.screen.menu}</ContextMenuItem>\n',
    replace:
      '        {/* Janitor build: Bot Screen is not offered (decision D6). */}\n' +
      '        {false && (<>\n' +
      '        <ContextMenuItem onSelect={() => openBotScreen(bot, meta)}>{b.screen.menu}</ContextMenuItem>\n',
    count: 1
  },
  {
    id: 'P18-no-bot-screen-menu-close',
    purpose: 'Closing half of P18-no-bot-screen-menu-open',
    file: 'src/plugins/hermes-bots/bot-row.tsx',
    find: '          {b.screen.autoOpenMenu}\n        </ContextMenuCheckboxItem>\n',
    replace: '          {b.screen.autoOpenMenu}\n        </ContextMenuCheckboxItem>\n        </>)}\n',
    count: 1
  },
  {
    id: 'P18-no-agent-screen-menu-open',
    purpose: 'Redesign sidebar: an agent\'s menu has no «Screen» item nor its auto-open toggle',
    file: 'src/app/chat/sidebar/portal/portal-bot-agent-items.tsx',
    find: '      <kit.Item onSelect={() => void openAgentScreen(owner.connectionId, owner.profile)}>\n',
    replace:
      '      {/* Janitor build: Bot Screen is not offered (decision D6). */}\n' +
      '      {false && (<>\n' +
      '      <kit.Item onSelect={() => void openAgentScreen(owner.connectionId, owner.profile)}>\n',
    count: 1
  },
  {
    id: 'P18-no-agent-screen-menu-close',
    purpose: 'Closing half of P18-no-agent-screen-menu-open',
    file: 'src/app/chat/sidebar/portal/portal-bot-agent-items.tsx',
    find: '        {b.screen.autoOpenMenu}\n      </kit.CheckboxItem>\n',
    replace: '        {b.screen.autoOpenMenu}\n      </kit.CheckboxItem>\n      </>)}\n',
    count: 1
  },
  {
    id: 'P18-no-bot-screen-palette',
    purpose: '⌘K: no «Screen» row for the focused agent',
    file: 'src/plugins/hermes-bots/plugin.tsx',
    find: '      if (!route) {\n        return\n      }\n\n      disposeScreenCommand = ctx.register({\n',
    replace:
      '      // Janitor build: Bot Screen is not offered (decision D6).\n' +
      '      if (true || !route) {\n' +
      '        return\n' +
      '      }\n\n' +
      '      disposeScreenCommand = ctx.register({\n',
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
  }
]
