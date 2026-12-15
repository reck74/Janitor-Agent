// F8-09 sidebar patches (P18, plan proyectos.md decisions 7.3 and 7.15): one
// «Proyectos» and Sessions showing every agent by default; redone on Hermes
// v1.0.4 by F10-44, which adds the redesign's own upstream projects. Behaviour
// of the patched store code, evaluated in memory with upstream's own
// nanostores, persistentAtom, persistStore and localStorage helpers; read-only
// on apps/desktop.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import module from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'
import vm from 'node:vm'

import { HIDDEN_SURFACE_PATCHES } from '../brand/hidden-surfaces.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR } from './build.mjs'
import { checkPatches, computePatchedFiles } from './patch-engine.mjs'

const patched = computePatchedFiles(APP_DIR, allPatches())
const text = file => {
  assert.ok(patched.has(file), `${file} is not patched`)

  return patched.get(file).toString('utf8')
}
const upstream = file => fs.readFileSync(path.join(APP_DIR, file), 'utf8')

const F8_09_IDS = [
  'P18-no-project-grouping-option',
  'P18-project-grouping-off',
  'P18-no-palette-projects',
  'P18-no-palette-open-folder-path',
  'P18-no-agent-new-project',
  'P18-no-move-to-project-open',
  'P18-no-move-to-project-close',
  'P18-all-agents-by-default',
  'P18-open-session-keeps-scope'
]

// ── upstream's own store helpers, run against a fake localStorage ──────────

let hooksRegistered = false

function registerTsHooks() {
  if (hooksRegistered) return
  hooksRegistered = true
  module.registerHooks({
    resolve(specifier, context, next) {
      if (context.parentURL?.endsWith('.ts') && (specifier.startsWith('./') || specifier.startsWith('../'))) {
        const base = fileURLToPath(new URL(specifier, context.parentURL))
        const found = [`${base}.ts`, base].find(c => fs.existsSync(c) && fs.statSync(c).isFile())

        if (found) specifier = pathToFileURL(found).href
      }

      return next(specifier, context)
    }
  })
}

const storage = new Map()

globalThis.window = {
  // persistentAtom follows machine-level preferences across windows (src/lib/persisted.ts).
  addEventListener: () => {},
  localStorage: {
    getItem: key => (storage.has(key) ? storage.get(key) : null),
    removeItem: key => void storage.delete(key),
    setItem: (key, value) => void storage.set(key, String(value))
  }
}

async function helpers() {
  registerTsHooks()
  const lib = path.join(APP_DIR, 'src', 'lib')

  return {
    // The copy src/lib resolves (apps/desktop's): pnpm hoists nothing to the
    // repo root, and a second copy would be another store registry.
    nanostores: await import(pathToFileURL(module.createRequire(path.join(APP_DIR, 'package.json')).resolve('nanostores')).href),
    persisted: await import(pathToFileURL(path.join(lib, 'persisted.ts')).href),
    persistStoreLib: await import(pathToFileURL(path.join(lib, 'persist-store.ts')).href),
    storageLib: await import(pathToFileURL(path.join(lib, 'storage.ts')).href)
  }
}

/** Source from `start` up to (not including) the next blank line, or through a `\n}\n` block end. */
function grab(source, start, { block = false } = {}) {
  const i = source.indexOf(start)
  assert.ok(i >= 0, `not found: ${start}`)
  const end = block ? '\n}\n' : '\n\n'
  const j = source.indexOf(end, i)
  assert.ok(j > i, `no end for: ${start}`)

  return source.slice(i, block ? j + end.length : j)
}

function run(tsSource, globals, names) {
  const js = module.stripTypeScriptTypes(tsSource).replace(/^export /gm, '')

  return vm.runInNewContext(`${js}\n;({ ${names.join(', ')} })`, globals)
}

const SHOW_ALL_KEY = 'hermes.desktop.showAllProfiles'

/** profile.ts's $showAllProfiles as the app boots it (atom + its persisting subscribe). */
async function bootShowAllProfiles(source, stored) {
  const { nanostores, persistStoreLib, storageLib } = await helpers()
  storage.clear()

  if (stored !== undefined) storage.set(SHOW_ALL_KEY, stored)

  const decl = source.match(/^export const \$showAllProfiles = .*$/m)[0]
  const persist = source.match(/^persistStore\(\$showAllProfiles, .*$/m)[0]

  const { $showAllProfiles } = run(
    `const SHOW_ALL_PROFILES_STORAGE_KEY = ${JSON.stringify(SHOW_ALL_KEY)}\n${decl}\n${persist}`,
    {
      atom: nanostores.atom,
      persistBoolean: storageLib.persistBoolean,
      persistStore: persistStoreLib.persistStore,
      storedBoolean: storageLib.storedBoolean
    },
    ['$showAllProfiles']
  )

  return { shown: $showAllProfiles.get(), storedAfterBoot: storage.get(SHOW_ALL_KEY) }
}

const LAYOUT_KEYS = {
  allProfilesGrouped: 'hermes.desktop.sidebarAgentsGrouped.allProfiles',
  allProfilesGrouping: 'hermes.desktop.sidebarGrouping.allProfiles',
  flatGrouped: 'hermes.desktop.agentsGroupedByWorkspace',
  flatGrouping: 'hermes.desktop.sidebarGrouping'
}

/** layout.ts's grouping atoms and setters, booted against `stored` localStorage. */
async function bootGrouping(source, { showAll = false, stored = {} } = {}) {
  const { nanostores, persisted } = await helpers()
  storage.clear()

  for (const [name, value] of Object.entries(stored)) storage.set(LAYOUT_KEYS[name], value)

  const $showAllProfiles = nanostores.atom(showAll)

  const pieces = [
    `const SIDEBAR_AGENTS_GROUPED_STORAGE_KEY = ${JSON.stringify(LAYOUT_KEYS.flatGrouped)}`,
    `const SIDEBAR_ALL_PROFILES_AGENTS_GROUPED_STORAGE_KEY = ${JSON.stringify(LAYOUT_KEYS.allProfilesGrouped)}`,
    `const SIDEBAR_GROUPING_STORAGE_KEY = ${JSON.stringify(LAYOUT_KEYS.flatGrouping)}`,
    `const SIDEBAR_ALL_PROFILES_GROUPING_STORAGE_KEY = ${JSON.stringify(LAYOUT_KEYS.allProfilesGrouping)}`,
    grab(source, 'const $sidebarFlatAgentsGrouped = '),
    grab(source, 'const $sidebarAllProfilesAgentsGrouped = '),
    grab(source, 'export const $sidebarAgentsGrouped'),
    grab(source, 'export const SIDEBAR_GROUPING_ORDER'),
    grab(source, 'function oneOf<', { block: true }),
    grab(source, 'const $sidebarFlatGrouping = '),
    grab(source, 'const $sidebarAllProfilesGrouping = '),
    grab(source, 'export const $sidebarGrouping: '),
    grab(source, 'export function setSidebarAgentsGrouped(', { block: true }),
    grab(source, 'export function setSidebarGrouping(', { block: true }),
    grab(source, 'export function cycleSidebarGrouping(', { block: true })
  ]

  return {
    $showAllProfiles,
    ...run(
      pieces.join('\n\n'),
      {
        $showAllProfiles,
        Codecs: persisted.Codecs,
        computed: nanostores.computed,
        persistentAtom: persisted.persistentAtom,
        setShowAllProfiles: value => $showAllProfiles.set(value)
      },
      ['$sidebarGrouping', 'SIDEBAR_GROUPING_ORDER', 'setSidebarAgentsGrouped', 'setSidebarGrouping', 'cycleSidebarGrouping']
    )
  }
}

// ── decision 15: Sessions shows every agent by default ──────────────────────

test('a fresh install shows every agent, and a stored choice either way is kept', async () => {
  const profile = text('src/store/profile.ts')

  assert.deepEqual(await bootShowAllProfiles(profile, undefined), { shown: true, storedAfterBoot: 'true' })
  assert.deepEqual(await bootShowAllProfiles(profile, 'false'), { shown: false, storedAfterBoot: 'false' })
  assert.deepEqual(await bootShowAllProfiles(profile, 'true'), { shown: true, storedAfterBoot: 'true' })

  // The harness is the real boot: unpatched upstream starts on one agent.
  assert.equal((await bootShowAllProfiles(upstream('src/store/profile.ts'), undefined)).shown, false)
})

/** sdk/plugin-open-session-plan.ts (no imports) as a module. */
function openSessionPlan(source) {
  return run(source, {}, ['planPluginOpenSession']).planPluginOpenSession
}

test('opening the active agent\'s session from a plugin keeps «solo un agente»; another agent widens the list', () => {
  const plan = openSessionPlan(text('src/sdk/plugin-open-session-plan.ts'))

  // null = leave $showAllProfiles as the user stored it.
  assert.equal(plan({ activeProfile: 'default', profile: 'default' }).showAllProfiles, null)
  assert.equal(plan({ activeProfile: 'default', profile: 'inv' }).showAllProfiles, true)
  assert.equal(plan({ activeProfile: 'inv', profile: 'default' }).showAllProfiles, true)
  // Nothing else of the plan moves: no workspace switch, the other agent is only dialled.
  assert.deepEqual({ ...plan({ activeProfile: 'default', profile: 'inv' }) }, {
    dialWithoutSwitching: 'inv',
    requireActiveProfileForHydration: false,
    showAllProfiles: true,
    switchWorkspace: null
  })
  assert.equal(plan({ activeProfile: 'default', keepAllProfilesScope: false, profile: 'inv' }).showAllProfiles, false)

  // Upstream forced «todos» even for the active agent.
  assert.equal(openSessionPlan(upstream('src/sdk/plugin-open-session-plan.ts'))({ activeProfile: 'default', profile: 'default' }).showAllProfiles, true)
})

// ── decision 7.3: upstream's project grouping is gone ───────────────────────

test('«Proyecto» is never offered as a grouping, nor reached by cycling', async () => {
  const sidebar = await bootGrouping(text('src/store/layout.ts'))

  assert.ok(!sidebar.SIDEBAR_GROUPING_ORDER.includes('project'))
  assert.deepEqual([...sidebar.SIDEBAR_GROUPING_ORDER].sort(), ['date', 'profile', 'status'])

  const seen = new Set()

  for (let i = 0; i < 8; i++) {
    sidebar.cycleSidebarGrouping()
    seen.add(sidebar.$sidebarGrouping.get())
  }

  assert.ok(!seen.has('project'))
  assert.ok(seen.has('status') && seen.has('date'))
})

test('a user who had picked the project tree lands on their plain grouping, in both scopes', async () => {
  const stored = { allProfilesGrouped: 'true', allProfilesGrouping: 'profile', flatGrouped: 'true', flatGrouping: 'status' }

  // The harness reproduces upstream: with this storage the sidebar is the project tree.
  assert.equal((await bootGrouping(upstream('src/store/layout.ts'), { stored })).$sidebarGrouping.get(), 'project')

  const flat = await bootGrouping(text('src/store/layout.ts'), { stored })
  assert.equal(flat.$sidebarGrouping.get(), 'status')

  flat.$showAllProfiles.set(true)
  assert.equal(flat.$sidebarGrouping.get(), 'profile')
})

test('the paths that switch the tree on (⌘K, open folder, a repo scan) leave the list as it was', async () => {
  for (const showAll of [false, true]) {
    const sidebar = await bootGrouping(text('src/store/layout.ts'), { showAll })
    const before = sidebar.$sidebarGrouping.get()

    sidebar.setSidebarAgentsGrouped(true)
    assert.equal(sidebar.$sidebarGrouping.get(), before)

    sidebar.setSidebarGrouping('project')
    assert.notEqual(sidebar.$sidebarGrouping.get(), 'project')
  }
})

// ── decision 7.3: ⌘K has no way into upstream's project tree ────────────────

const PALETTE = 'src/app/command-palette/index.tsx'

/** The palette's root group list, from the «Ir a» group's end to the registry rows, with `projectGroup` as a marker. */
function paletteGroupsAfterGoTo(source) {
  const marker = source.indexOf('      commandPaletteGroup(interfaceMode, t, contributedItems),\n')
  assert.ok(marker > 0, 'registry rows marker not found')
  const start = source.lastIndexOf('\n      },\n', marker)
  assert.ok(start > 0, '«Ir a» group end not found')
  const projectGroup = { heading: 'Proyectos' }
  const groups = run(`const groups = [${source.slice(start + '\n      },\n'.length, marker)}]`, { projectGroup }, ['groups']).groups

  return { groups, projectGroup }
}

test('⌘K lists no «Proyectos» group', () => {
  const { groups, projectGroup } = paletteGroupsAfterGoTo(text(PALETTE))
  assert.ok(!groups.includes(projectGroup))

  // Upstream lists it right after «Ir a».
  const raw = paletteGroupsAfterGoTo(upstream(PALETTE))
  assert.equal(raw.groups.length, 1)
  assert.equal(raw.groups[0], raw.projectGroup)
})

/** searchGroups' folder-path block run on `typed`: the rows it adds. */
function paletteFolderRows(source, typed) {
  const regex = source.match(/^const FOLDER_PATH_RE = .*$/m)[0]
  const i = source.search(/^ {4}if \(.*FOLDER_PATH_RE\.test\(directId\)\) \{$/m)
  assert.ok(i > 0, 'folder-path block not found')
  const j = source.indexOf('\n    }\n', i)
  assert.ok(j > i, 'folder-path block end not found')
  const opened = []
  const { result } = run(
    `${regex}\nconst result = []\nconst directId = ${JSON.stringify(typed)}\n${source.slice(i, j + 6)}`,
    {
      codiconIcon: name => name,
      openFolderAsProject: dir => void opened.push(dir),
      t: { commandCenter: { openFolderAt: dir => `Abrir ${dir}` } }
    },
    ['result']
  )

  return [...result]
}

test('typing a folder path in ⌘K offers no «abrir carpeta como proyecto»', () => {
  for (const typed of ['/home/usuario/proyecto', 'C:\\proyectos\\web']) {
    assert.equal(paletteFolderRows(text(PALETTE), typed).length, 0, typed)
    // Upstream offers the row for the same text.
    assert.equal(paletteFolderRows(upstream(PALETTE), typed).length, 1, typed)
  }
})

// ── decision 7.3: the redesign's own upstream projects cannot be created ────

/** Renderer files (tests aside) that call `name(`, relative to the app dir. */
function callers(name) {
  const found = []
  const walk = dir => {
    for (const entry of fs.readdirSync(path.join(APP_DIR, dir), { withFileTypes: true })) {
      const rel = path.join(dir, entry.name)

      if (entry.isDirectory()) walk(rel)
      else if (/\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) && upstream(rel).includes(`${name}(`)) found.push(rel)
    }
  }

  walk('src')

  return found.sort()
}

test('neither an agent\'s menu nor a session\'s menu offers upstream projects', () => {
  // Every way into the create-project dialog, plus the store that defines it. A new upstream
  // entry point fails here until it is hidden too.
  assert.deepEqual(callers('openPortalCreateProjectDialog'), [
    'src/app/chat/sidebar/portal/portal-agent-menu.tsx',
    'src/app/chat/sidebar/session-actions-menu.tsx',
    'src/store/portal-projects.ts'
  ])

  const agentMenu = text('src/app/chat/sidebar/portal/portal-agent-menu.tsx')

  assert.match(agentMenu, /\{false && \(\n\s+<kit\.Item onSelect=\{\(\) => openPortalCreateProjectDialog\(/)
  assert.doesNotMatch(upstream('src/app/chat/sidebar/portal/portal-agent-menu.tsx'), /\{false && \(/)

  // The «Move to project» submenu (classic projects and, in the redesign, «New project…») is
  // the only door of the session menu into either kind of project.
  const sessionMenu = text('src/app/chat/sidebar/session-actions-menu.tsx')
  const open = sessionMenu.indexOf('{false && (\n      <kit.Sub>\n')
  const trigger = sessionMenu.indexOf('{t.sidebar.projects.moveToProject}')
  const close = sessionMenu.indexOf('      </kit.Sub>\n      )}\n')

  assert.ok(open > 0 && open < trigger && trigger < close, 'Move to project submenu is not wrapped')
  assert.ok(sessionMenu.slice(open, close).includes('<PortalMoveToProjectItems'))
  assert.ok(sessionMenu.slice(open, close).includes('<MoveToProjectItems'))
  assert.equal(sessionMenu.split('{t.sidebar.projects.moveToProject}').length, 2)
})

// ── drift: `build.mjs --check` names each of these rules ────────────────────

test('each F8-09 rule fails --check by id when upstream moves its anchor', () => {
  const rules = HIDDEN_SURFACE_PATCHES.filter(patch => F8_09_IDS.includes(patch.id))
  assert.deepEqual(rules.map(patch => patch.id).sort(), [...F8_09_IDS].sort())

  for (const rule of rules) {
    assert.doesNotMatch(rule.replace, /Hermes/, rule.id)
    const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-f809-'))

    try {
      for (const file of new Set(rules.map(patch => patch.file))) {
        fs.mkdirSync(path.dirname(path.join(appDir, file)), { recursive: true })
        fs.copyFileSync(path.join(APP_DIR, file), path.join(appDir, file))
      }

      assert.equal(checkPatches(appDir, rules).ok, true)

      const target = path.join(appDir, rule.file)
      // Upstream rewrites the anchored line: the rule must fail, not silently skip.
      fs.writeFileSync(target, fs.readFileSync(target, 'utf8').replace(rule.find, '// rewritten upstream\n'))

      const { ok, results } = checkPatches(appDir, rules)
      assert.equal(ok, false, rule.id)
      assert.deepEqual(
        results.filter(result => !result.ok).map(result => result.id),
        [rule.id]
      )
    } finally {
      fs.rmSync(appDir, { recursive: true, force: true })
    }
  }
})
