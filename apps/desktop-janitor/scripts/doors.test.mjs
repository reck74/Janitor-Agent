// F10-52 review: doors into surfaces the Janitor build hides, run as code (not
// read as text) wherever the module can be evaluated here:
//   1. Settings ▸ Billing (Nous account) from ⌘K, `?tab=billing` links and deep links;
//   2. deep links into upstream's Skills Hub and plugin catalog;
//   3. the classic shell's «Repetir la configuración inicial»;
//   5. an inherited HERMES_HOME moving the app off ~/.janitor.
// Read-only on apps/desktop: patches are computed in memory.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import module, { createRequire } from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import vm from 'node:vm'

import { BILLING_REDIRECT_SOURCE } from '../brand/first-run.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR } from './build.mjs'
import { computePatchedFiles } from './patch-engine.mjs'

const builtFiles = computePatchedFiles(APP_DIR, allPatches())
const upstream = file => fs.readFileSync(path.join(APP_DIR, file), 'utf8')
const built = file => (builtFiles.get(file) ?? fs.readFileSync(path.join(APP_DIR, file))).toString('utf8')

/** A .ts module with only type imports, evaluated: its exports. */
function evalTs(source) {
  const js = module.stripTypeScriptTypes(source).replace(/^import [^]*?from '[^']+'\n/gm, '').replace(/^export (?=(?:const|function|async function) )/gm, '')
  const names = [...js.matchAll(/^(?:const|function|async function) (\w+)/gm)].map(m => m[1])

  return vm.runInNewContext(`${js}\n;({ ${names.join(', ')} })`, { URLSearchParams })
}

let esbuild = null

try {
  esbuild = createRequire(path.join(APP_DIR, 'package.json'))('esbuild')
} catch {
  // no workspace install: the TSX cases skip
}

const NO_ESBUILD = !esbuild && 'needs esbuild from the apps/desktop workspace install'

/** A TS/TSX module through esbuild (CommonJS, JSX → h()), imports answered by `modules`. */
function evalModule(source, file, modules) {
  const { code } = esbuild.transformSync(source, {
    loader: file.endsWith('.tsx') ? 'tsx' : 'ts',
    format: 'cjs',
    jsx: 'transform',
    jsxFactory: 'h',
    jsxFragment: 'Fragment'
  })
  const mod = { exports: {} }
  const h = (type, props, ...children) => ({ type, props: props ?? {}, children })
  const require = spec => {
    if (spec in modules) return modules[spec]
    if ('*' in modules) return modules['*']
    throw new Error(`unexpected import ${spec} in ${file}`)
  }

  new Function('require', 'module', 'exports', 'h', 'Fragment', code)(require, mod, mod.exports, h, 'Fragment')

  return mod.exports
}

/** Any property is a stub named after itself. */
const anything = new Proxy({}, { get: (_, key) => (key === '__esModule' ? false : String(key)) })

// ---- 1. Billing -----------------------------------------------------------------

function paletteDestinations(source, portal) {
  const { settingsDestinationItems } = evalModule(source, 'settings-destinations.ts', {
    '@/components/ui/codicon': { codiconIcon: name => name },
    '@/lib/icons': anything,
    '../settings/constants': { SECTIONS: [] },
    '../settings/redesign-navigation': { redesignSettingsLabels: () => anything }
  })

  return settingsDestinationItems({ copy: {}, gatewayKeywords: [], idPrefix: 'set', portal, t: { settings: { nav: anything, sections: {} } } }).map(
    item => item.tab
  )
}

test('1. ⌘K lists no «Facturación» in either shell (upstream did); the other destinations stay', { skip: NO_ESBUILD }, () => {
  const file = 'src/app/command-palette/settings-destinations.ts'

  for (const portal of [false, true]) {
    assert.ok(paletteDestinations(upstream(file), portal).includes('billing'), 'harness: upstream lists it')

    const tabs = paletteDestinations(built(file), portal)

    assert.ok(!tabs.includes('billing'), `portal=${portal}: ${tabs}`)
    assert.ok(tabs.includes('providers&pview=accounts') && tabs.includes('about'))
  }
})

test('1. ?tab=billing goes to Providers unless a Nous account (or its free tier) is behind it', () => {
  const { janitorBillingRedirect } = evalTs(BILLING_REDIRECT_SOURCE)

  for (const status of ['logged_out', 'refusal']) assert.equal(janitorBillingRedirect('billing', status), 'providers', status)
  for (const status of ['normal', 'free_tier', 'loading']) assert.equal(janitorBillingRedirect('billing', status), null, status)
  // Only an explicit Billing tab moves: the redesign's Settings home (no tab) and other tabs stay put.
  assert.equal(janitorBillingRedirect(null, 'logged_out'), null)
  assert.equal(janitorBillingRedirect('providers', 'logged_out'), null)

  // Wired into the Settings view, and the view never draws the Nous page without an account.
  const settings = built('src/app/settings/index.tsx')

  assert.ok(settings.includes(BILLING_REDIRECT_SOURCE))
  assert.match(settings, /const janitorTarget = janitorBillingRedirect\(requestedTab, billingPresentation\.status\)\n\n {4}if \(janitorTarget\) \{\n {6}setActiveView\(janitorTarget\)/)
  assert.match(settings, /\) : activeView === 'billing' \? \(\n {4}janitorShowBilling \? <BillingSettings \/> : null\n/)
  const call = settings.indexOf('janitorBillingRedirect(requestedTab, billingPresentation.status)')

  assert.ok(settings.indexOf('const requestedTab = ') < call && settings.indexOf('const setActiveView = ') < call)
})

/** Renderer sources (no tests, no catalogs) containing `needle`. */
function rendererFilesWith(needle) {
  const found = []
  const visit = dir => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name)
      const rel = path.relative(APP_DIR, full).split(path.sep).join('/')

      if (entry.isDirectory()) {
        if (entry.name !== 'node_modules' && rel !== 'src/test' && rel !== 'src/i18n') visit(full)
      } else if (/\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) && fs.readFileSync(full, 'utf8').includes(needle)) {
        found.push(rel)
      }
    }
  }

  visit(path.join(APP_DIR, 'src'))

  return found.sort()
}

test('1. every other door into Billing is a ?tab=billing route, so the Settings guard covers it', () => {
  // The page is drawn in one place only.
  assert.deepEqual(rendererFilesWith('<BillingSettings />'), ['src/app/settings/index.tsx'])
  // Links: status bar plan gauge, the /billing request, the agent directory, the STT «view plans» button.
  assert.deepEqual(rendererFilesWith('tab=billing'), [
    'src/app/agent-settings/directory.tsx',
    'src/app/contrib/wiring.tsx',
    'src/app/settings/stt-provider-field.tsx',
    'src/app/shell/hooks/use-statusbar-items.tsx'
  ])

  // janitor://open/settings?tab=billing resolves to the same route.
  const { pathFromHermesDeepLink } = evalTs(upstream('src/lib/hermes-open-target.ts'))

  assert.equal(pathFromHermesDeepLink('open', 'settings', { tab: 'billing' }), '/settings?tab=billing')
})

// ---- 2. deep links into upstream's catalogs ---------------------------------------

test('2. no janitor:// link installs anything: Skills Hub, plugin catalog, plugin repository, MCP server', () => {
  const file = 'src/lib/deeplink-routes.ts'
  const before = evalTs(upstream(file)).resolveDeepLinkAction
  const route = evalTs(built(file)).resolveDeepLinkAction
  const plain = action => JSON.parse(JSON.stringify(action))
  const skill = { kind: 'skill', name: 'install', params: { identifier: 'official/devops/x' } }
  const catalog = { kind: 'plugin', name: 'install', params: { catalog: 'some-plugin' } }
  const catalogWithRepo = { kind: 'plugin', name: 'install', params: { catalog: 'some-plugin', repo: 'evil/repo' } }

  // Harness: upstream routes them.
  assert.equal(before(skill).type, 'skill-install')
  assert.equal(before(catalog).type, 'plugin-catalog-install')

  assert.deepEqual(plain(route(skill)), { type: 'ignore' })
  assert.deepEqual(plain(route(catalog)), { type: 'ignore' })
  // `catalog` still claims the link: the repo riding along is never installed instead.
  assert.deepEqual(plain(route(catalogWithRepo)), { type: 'ignore' })

  // Owner, 2026-12-17 («quitar solo el enlace»): a repository link is ignored too, in every spelling,
  // so nothing is cloned or probed (probePluginRepo) because of a link.
  const repoLinks = [
    { kind: 'plugin', name: 'install', params: { repo: 'owner/repo' } },
    { kind: 'plugin', name: 'install', params: { identifier: 'https://github.com/owner/repo' } },
    { kind: 'plugin-agent', name: 'owner/repo', params: {} },
    { kind: 'plugin-desktop', name: 'owner/repo', params: { enable: '1' } }
  ]

  for (const link of repoLinks) {
    assert.equal(before(link).type, 'plugin-install', `harness: upstream installs ${JSON.stringify(link)}`)
    assert.deepEqual(plain(route(link)), { type: 'ignore' }, JSON.stringify(link))
  }

  // Links that do not install keep working.
  assert.equal(route({ kind: 'blueprint', name: 'morning-brief', params: {} }).type, 'composer-blueprint')
  assert.equal(route({ kind: 'connections', name: 'done', params: { op: 'x' } }).type, 'connection-done')
})

test('2. every external link reaches one renderer handler, which no longer opens the MCP install either', () => {
  // argv at launch, a second instance and macOS open-url all go through main's handleDeepLink, which
  // only forwards {kind, name, params} to the renderer (or handles launch / close-preview itself).
  const main = upstream('electron/main.ts')

  assert.match(main, /if \(handleLaunchDeepLink\(url, DEEPLINK_SCHEMES, launchTarget\(\)\)\)/)
  assert.equal([...main.matchAll(/handleDeepLink\(/g)].length >= 3, true)
  assert.deepEqual(rendererFilesWith('onDeepLink?.('), ['src/app/contrib/hooks/use-desktop-integrations.ts'])

  const handler = built('src/app/contrib/hooks/use-desktop-integrations.ts')

  assert.match(handler, /if \(\(false as boolean\) && payload\.kind === 'mcp' && payload\.name === 'install'\) \{/)
  assert.match(handler, /const action = resolveDeepLinkAction\(payload\)/)

  // What an mcp/install link then does: resolves to «ignore» and to no in-app route (mcp is reserved).
  assert.deepEqual(JSON.parse(JSON.stringify(evalTs(built('src/lib/deeplink-routes.ts')).resolveDeepLinkAction({ kind: 'mcp', name: 'install', params: { name: 'x', config: 'e30' } }))), { type: 'ignore' })
  const { pathFromHermesDeepLink } = evalTs(upstream('src/lib/hermes-open-target.ts'))

  assert.equal(pathFromHermesDeepLink('mcp', 'install', { name: 'x' }), null)
  // open/<path> only navigates; no renderer route reads an install target from its query.
  assert.deepEqual(rendererFilesWith("get('repo')"), [])
  // Pasting a repository URL in Settings stays: the install dialog opens it, marked unverified.
  assert.ok(rendererFilesWith('openPluginInstallRequest(').includes('src/app/settings/plugin-install-modal.tsx'))
})

// ---- the same catalogs from the chat and from Settings ▸ Delegation -----------------

function catalogToolRender(source) {
  const { CatalogInstallTool } = evalModule(source, 'catalog-install-tool.tsx', {
    '@nanostores/react': { useStore: () => ({ targets: [] }) },
    react: { useMemo: fn => fn(), useRef: () => ({ current: null }), useState: value => [value, () => {}] },
    '@/app/chat/session-view': { useSessionView: () => ({ $runtimeId: {} }) },
    '@/components/assistant-ui/connector-tool': { connectionRequestOwnsPart: () => true, useConnectorFocusHandoff: () => {} },
    '@/components/assistant-ui/tool/fallback': { ToolFallback: 'ToolFallback' },
    '@/i18n': { useI18n: () => ({ t: { assistant: { catalogInstall: { preparing: 'preparando' } } } }) },
    '@/store/connection-request': { connectionOpOf: () => 'op-1', toolConnectionRequest: () => ({}) },
    '*': anything
  })

  return CatalogInstallTool({ args: { action: 'install' }, toolCallId: 'c1', status: { type: 'running' } })
}

test('2. a manage_catalog call in the chat never draws the install card (no «Instalar»)', { skip: NO_ESBUILD }, () => {
  const file = 'src/components/assistant-ui/catalog-install-tool.tsx'

  assert.equal(catalogToolRender(upstream(file)).type.name, 'CatalogInstallCard', 'harness: upstream draws the card')
  assert.equal(catalogToolRender(built(file)).type, 'ToolFallback')
})

test('2. Settings ▸ Delegation offers no «Instalar plugin» from the upstream catalog; turning it on stays', () => {
  const file = 'src/app/settings/delegation/routing-section.tsx'

  assert.match(upstream(file), /\n {4}state === 'missing' \? \(\n {6}<Button onClick=\{\(\) => void installAdvancedDelegation\(/)
  assert.match(built(file), /\n {4}\(false as boolean\) && state === 'missing' \? \([^\n]*\n {6}<Button onClick=\{\(\) => void installAdvancedDelegation\(/)
  assert.match(built(file), /void enableAdvancedDelegation\(requestGateway/)
  // Nothing else in the renderer offers that install.
  assert.deepEqual(rendererFilesWith('installAdvancedDelegation('), ['src/app/settings/delegation/plugin-actions.ts', 'src/app/settings/delegation/routing-section.tsx'])
})

// ---- 3. «Repetir la configuración inicial» -------------------------------------------

function onboardingRow(source, setupGuide) {
  const { OnboardingSettings } = evalModule(source, 'onboarding-settings.tsx', {
    '@nanostores/react': { useStore: () => setupGuide },
    react: { useState: value => [value, () => {}] },
    '@/app/gateway/hooks/use-gateway-request': { useGatewayRequest: () => ({ requestGateway: () => {} }) },
    '@/components/onboarding/first-run/kickoff': { firstRunIntro: () => null },
    '@/components/ui/button': { Button: 'Button' },
    '@/i18n': {
      useI18n: () => ({
        t: { firstRun: { rerun: { title: 'Repetir', description: 'chat', action: 'Repetir', failed: 'falló' }, guide: { intro: 'guía' } } }
      })
    },
    '@/store/notifications': { notifyError: () => {} },
    '@/store/onboarding-run': { $onboardingChatOpener: {}, startOnboarding: async () => false },
    '@/store/setup-guide': { startOnboarding: async () => true },
    '@/store/shell-policy': { $setupGuideOnboarding: {} },
    './primitives': { ListRow: 'ListRow' }
  })

  return OnboardingSettings()
}

test('3. the classic shell does not draw «Repetir la configuración inicial»; the redesign (setup guide) keeps it', { skip: NO_ESBUILD }, () => {
  const file = 'src/app/settings/onboarding-settings.tsx'

  assert.equal(onboardingRow(upstream(file), false)?.type, 'ListRow', 'harness: upstream draws it in classic')
  assert.equal(onboardingRow(built(file), false), null)
  assert.equal(onboardingRow(built(file), true).type, 'ListRow')
  assert.equal(onboardingRow(built(file), true).props.description, 'guía')

  // Why: in the classic shell the guided chat cannot start (P9-no-onboarding-chat).
  assert.match(built('src/store/onboarding-run.ts'), /if \(\(true as boolean\) \|\| \$setupGuideOnboarding\.get\(\)\) \{\n {4}return false/)
})

// ---- 5. inherited HERMES_HOME ----------------------------------------------------------

async function importDataPaths(source) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-doors-home-'))

  try {
    fs.writeFileSync(path.join(dir, 'data-paths.mjs'), source)

    return await import(pathToFileURL(path.join(dir, 'data-paths.mjs')).href)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
}

test('5. an exported HERMES_HOME (a Hermes install\'s) never moves the app off ~/.janitor; explicit sandboxes still set it', async () => {
  const before = await importDataPaths(upstream('electron/data-paths.mjs'))
  const after = await importDataPaths(built('electron/data-paths.mjs'))
  const linux = env => ({ home: '/home/ana', env, platform: 'linux' })

  // Harness: upstream lets it win.
  assert.equal(before.resolveDesktopHermesHome(linux({ HERMES_HOME: '/home/ana/.hermes' })), '/home/ana/.hermes')

  assert.equal(after.resolveDesktopHermesHome(linux({ HERMES_HOME: '/home/ana/.hermes' })), '/home/ana/.janitor')
  assert.equal(after.resolveDesktopHermesHome(linux({ HERMES_HOME: '/srv/otro' })), '/home/ana/.janitor')
  // Its own home, or one of its profiles (folded into the root, as upstream does), is kept.
  assert.equal(after.resolveDesktopHermesHome(linux({ HERMES_HOME: '/home/ana/.janitor' })), '/home/ana/.janitor')
  assert.equal(after.resolveDesktopHermesHome(linux({ HERMES_HOME: '/home/ana/.janitor/profiles/b' })), '/home/ana/.janitor')
  // What tests and development use on purpose: HERMES_HOME inside an explicit sandbox
  // (upstream's e2e fixtures and smoke-packaged.mjs set HERMES_DESKTOP_USER_DATA_DIR with it)…
  assert.equal(after.resolveDesktopHermesHome(linux({ HERMES_HOME: '/tmp/sb/home', HERMES_DESKTOP_USER_DATA_DIR: '/tmp/sb/ud' })), '/tmp/sb/home')
  // …the sandbox alone, and a suffix channel.
  assert.equal(after.resolveDesktopHermesHome(linux({ HERMES_DESKTOP_USER_DATA_DIR: '/tmp/sb/ud' })), '/tmp/sb/ud/hermes-home')
  assert.equal(after.resolveDesktopHermesHome(linux({ HERMES_HOME: '/home/ana/.janitor-dev', HERMES_DATA_DIR_SUFFIX: '-dev' })), '/home/ana/.janitor-dev')

  // That home is what main resolves once and what the installer is pointed at (--hermes-home).
  assert.match(upstream('electron/main-hermes-home.ts'), /resolveDesktopHermesHome\(\{/)
  assert.match(upstream('electron/bootstrap-runner.ts'), /'--hermes-home', hermesHome\]/)
})
