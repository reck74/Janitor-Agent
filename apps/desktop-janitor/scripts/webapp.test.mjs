// The Webapp as the Janitor build ships it (task F10-48; owner decision
// 2026-12-15): the app offers no way to start it — Settings ▸ Acceso web is
// hidden whole — and it is turned on only with `janitor webapp` from a terminal.
// Its copy still ships (the Webapp is the same renderer as the app), so its
// Spanish keys are checked by name here, besides the catalog guard
// (brand.test.mjs) and the Spanish coverage (spanish.test.mjs).
// Read-only on apps/desktop.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { test } from 'node:test'
import vm from 'node:vm'

import { ENGLISH_FALLBACK } from '../brand/catalog-overrides.mjs'
import { WEBAPP_PATCHES } from '../brand/webapp.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR, REPO_ROOT } from './build.mjs'
import { linkEnglish, linkSpanish, OVERRIDES_CONST, ES_FILE } from './catalog-overrides.mjs'
import { linkCatalog } from './ts-literals.mjs'
import { checkPatches, computePatchedFiles } from './patch-engine.mjs'

const FILE = 'src/app/settings/web-access-settings.tsx'
const patches = allPatches()
const builtFiles = computePatchedFiles(APP_DIR, patches)
/** A file as the build ships it: patched, or upstream's when no patch touches it. */
const built = file => (builtFiles.get(file) ?? fs.readFileSync(path.join(APP_DIR, file))).toString('utf8')

test('P24 patches resolve, are exact literals and add no "Hermes"', () => {
  const { results } = checkPatches(APP_DIR, WEBAPP_PATCHES)

  assert.deepEqual(results.filter(r => !r.ok).map(r => r.error), [])

  for (const patch of WEBAPP_PATCHES) {
    assert.ok(patch.id.startsWith('P24-webapp-'), patch.id)
    assert.equal(typeof patch.find, 'string', patch.id)
    assert.ok(patch.replace.split(/hermes/i).length <= patch.find.split(/hermes/i).length, patch.id)
  }
})

test('Acceso web is never available, on the native app on its own computer either', () => {
  const hook = built(FILE).match(/export function useWebAccessAvailable\(\): boolean \{\n[^]*?\n\}\n/)?.[0]

  assert.ok(hook, 'useWebAccessAvailable moved: every entry point of Acceso web asks it')

  const js = hook.replace('export ', '').replace('(): boolean', '()')

  for (const mode of ['local', 'remote', undefined]) {
    const available = vm.runInNewContext(`${js}\n;useWebAccessAvailable()`, {
      hostHas: () => true,
      useStore: () => (mode ? { mode } : null),
      $connection: {}
    })

    assert.equal(available, false, `connection ${mode}`)
  }
})

test('every way into Acceso web goes through useWebAccessAvailable: nav row, deep link, pane, Gateway link', () => {
  const index = built('src/app/settings/index.tsx')

  assert.match(index, /const webAccessAvailable = useWebAccessAvailable\(\)\n/)
  assert.match(index, /if \(activeView === 'web-access' && !webAccessAvailable\) \{\n\s+setActiveView\('gateway'\)/)
  assert.match(index, /\.\.\.\(webAccessAvailable\n\s+\? \[\n\s+\{\n\s+active: activeView === 'web-access',/)
  assert.equal(index.split("id: 'web-access'").length, 2, 'a second nav row for web-access')

  const card = built(FILE)

  assert.match(card, /const available = useWebAccessAvailable\(\)\n[^]*?if \(!available\) \{\n\s+return null\n\s+\}/)

  const gateway = built('src/app/settings/gateway-settings.tsx')

  assert.equal(gateway.split("requestRoute('/settings?tab=web-access')").length, 2)
  assert.match(gateway, /\{webAccessAvailable && \(\n\s+<SettingsCard>\n\s+<SettingsLinkRow[^]*?requestRoute\('\/settings\?tab=web-access'\)/)
})

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name.startsWith('.')) continue
    const full = path.join(dir, entry.name)

    if (entry.isDirectory()) walk(full, out)
    else if (/\.(ts|tsx)$/.test(entry.name) && !/\.(test|spec)\.tsx?$/.test(entry.name)) out.push(full)
  }

  return out
}

test('nothing else in the app starts the Webapp or sets its address', () => {
  const callers = []
  const keys = []

  for (const full of walk(path.join(APP_DIR, 'src'))) {
    const rel = path.relative(APP_DIR, full).split(path.sep).join('/')

    if (rel.startsWith('src/test/')) continue
    const text = built(rel)

    if (rel !== 'src/api/webapp-access.ts' && /\b(startWebAccess|restartWebAccess)\(/.test(text)) callers.push(rel)
    // The config pages show curated keys only; none of them may be a webapp.* key.
    if (/['"]webapp\.(enabled|host|port|public_url)['"]/.test(text)) keys.push(rel)
  }

  assert.deepEqual(callers, [FILE])
  assert.deepEqual(keys, [])
})

// ---- the Webapp's own copy, as the build ships it ----------------------------

const WEBAPP_KEY = /(^|\.)(webapp\w*|webAccess|signInWebapp\w*)(\.|$)/

/** Spanish leaves the build renders (P10 overrides replace upstream's), as {path, text}. */
function builtSpanish() {
  const spanish = linkSpanish(built)
  const source = built(ES_FILE)
  const extra = source.includes(`const ${OVERRIDES_CONST} = `) ? linkCatalog(built, ES_FILE, OVERRIDES_CONST).values : []
  const base = p => p.replace(/~\d+$/, '')
  const overridden = new Set(extra.map(v => base(v.path)))

  return [...spanish.values.filter(v => !overridden.has(base(v.path))), ...extra]
}

test("the Webapp's own catalog keys render Spanish without Hermes", () => {
  const read = file => (fs.existsSync(path.join(APP_DIR, file)) ? fs.readFileSync(path.join(APP_DIR, file), 'utf8') : null)
  const english = new Set(linkEnglish(read).keys.map(k => k.path).filter(p => WEBAPP_KEY.test(p)))
  const spanish = builtSpanish().filter(v => WEBAPP_KEY.test(v.path))
  const spanishPaths = new Set(spanish.map(v => v.path.replace(/~\d+$/, '')))

  // Boot copy of the browser tab, sign-in, the host card, Acceso web: if the linker stops seeing them, this fails.
  assert.ok(english.size >= 40, `only ${english.size} Webapp keys in en: the linker or upstream moved them`)
  // Left in English only where a Janitor patch hides the surface (spanish.test.mjs enforces the list).
  const fallback = new Set(ENGLISH_FALLBACK.flatMap(group => group.paths))
  const untranslated = [...english].filter(p => !spanishPaths.has(p) && !fallback.has(p) && ![...english].some(o => o.startsWith(`${p}.`)))

  assert.deepEqual(untranslated, [])

  const hermes = spanish.filter(v => /hermes/i.test(v.text)).map(v => `${v.path} = ${JSON.stringify(v.text)}`)

  assert.deepEqual(hermes, [], 'a Webapp string still says Hermes in Spanish: add a brand rule (catalog-rules.mjs) or an override')
})

test('the Webapp bundle is the app renderer: rules over apps/desktop reach it when it is built from the patched tree', () => {
  // Upstream's browser build compiles apps/desktop itself (scripts/build/webapp.mjs) from the same
  // index.html and src/; a separate source tree would leave the Webapp outside every rule above.
  const builder = fs.readFileSync(path.join(REPO_ROOT, 'scripts/build/webapp.mjs'), 'utf8')

  assert.match(builder, /const app = 'apps\/desktop'\n/)
  assert.ok(fs.existsSync(path.join(APP_DIR, 'index.html')))
})
