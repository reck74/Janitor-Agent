// P18 (task F1-30, plan decision 2.10): the Janitor app does not offer Hermes'
// Skills Hub nor its plugin catalog, nor the one-click list of upstream's
// optional skills on the same tab (same reason: directive #19).
//
// Both are pages served by hermes-agent.nousresearch.com and embedded in an
// iframe, so the build cannot rebrand them (directive #17), and the Skills Hub
// installs skills from outside the Janitor catalog (directive #19). The iframes
// are never mounted, so the app makes no request to that host for them. Skills
// are chosen on the Skills page; a plugin can still be installed from a Git URL.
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
//   - the ⌘K «Proyectos» group, whose only job is entering that tree, is gone.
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

export const HIDDEN_SURFACE_PATCHES = [
  {
    id: 'P18-no-skills-hub',
    purpose: 'Capabilities → Skills: the embedded Hermes Skills Hub picker is never mounted',
    file: 'src/app/capabilities/index.tsx',
    find: '          {hubMounted && (\n            <EmbeddedHubPicker\n',
    replace: '          {false && hubMounted && (\n            <EmbeddedHubPicker\n',
    count: 1
  },
  {
    id: 'P18-no-official-skill-list',
    purpose: 'Capabilities → Skills: the «Disponibles para instalar» list (upstream optional skills, one-click install) stays empty',
    file: 'src/app/capabilities/skills/skills-tab.tsx',
    find: '    return filteredOfficial(catalog, query)\n  }, [installedSkillNames, officialData, query])\n',
    replace:
      '    return filteredOfficial(catalog, query).filter(() => false) // Janitor build: skills come from the Janitor catalog only\n' +
      '  }, [installedSkillNames, officialData, query])\n',
    count: 1
  },
  {
    id: 'P18-no-plugin-catalog-section',
    purpose: 'Capabilities → Plugins: the catalog section (title, browse button, sash) is hidden',
    file: 'src/app/capabilities/plugins/plugins-tab.tsx',
    find:
      '      <section\n        className="relative flex min-h-9 flex-col overflow-hidden border-t border-(--ui-stroke-secondary)"\n        ref={sectionRef}\n      >\n',
    replace: '      <section className="hidden" ref={sectionRef}>\n',
    count: 1
  },
  {
    id: 'P18-no-plugin-catalog-frame',
    purpose: 'Capabilities → Plugins: the embedded Hermes plugin catalog iframe is never mounted',
    file: 'src/app/capabilities/plugins/plugins-tab.tsx',
    find: '        {pickerMounted && (\n',
    replace: '        {false && pickerMounted && (\n',
    count: 1
  },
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
    find: '      projectGroup,\n      // Registry-contributed rows',
    replace: '      ...(false ? [projectGroup] : []), // Janitor build: no upstream project tree\n      // Registry-contributed rows',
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
  }
]
