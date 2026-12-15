// The Webapp as the Janitor build ships it (task F10-48, owner decisions
// D6b/D6c): its Settings card stays, in Spanish and without «Hermes»; the
// public-URL choice is gone. The Webapp is the same renderer as the app, so the
// catalog guard (brand.test.mjs) and the Spanish coverage (spanish.test.mjs)
// already cover every screen it draws when its bundle is built from the patched
// tree; this file pins that and checks the Webapp's own keys by name.
// Read-only on apps/desktop.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { test } from 'node:test'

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
    assert.equal(patch.file, FILE, patch.id)
    assert.ok(patch.replace.split(/hermes/i).length <= patch.find.split(/hermes/i).length, patch.id)
  }
})

test('Acceso web stays in Settings: nav entry, card and its Start/Stop', () => {
  const index = built('src/app/settings/index.tsx')

  assert.match(index, /id: 'web-access',/)
  assert.match(index, /label: t\.settings\.gateway\.webAccess\.title,/)

  const card = built(FILE)

  assert.match(card, /export function WebAccessSettings\(\)/)
  assert.match(card, /startWebAccess\(mode, mode === 'public' \? publicUrl\.trim\(\) : undefined\)/)
  assert.match(card, /stopWebAccess/)
})

test('no public-URL choice: no «Mi propia URL», no address field, Start always plans the local network', () => {
  const card = built(FILE)

  assert.doesNotMatch(card, /id: 'public'/)
  assert.doesNotMatch(card, /label: w\.modePublic\b/)
  assert.doesNotMatch(card, /hermes\.example\.com/)
  assert.doesNotMatch(card, /onPublicUrl\(event/)
  assert.match(card, /function draftModeOf\(status: WebAccessStatus\): WebAccessMode \{\n {2}return 'lan'\n\}/)
  // A Webapp served through a URL set by hand (terminal) shows that address and Stop, never the LAN picker.
  assert.match(card, /\{status\.mode !== 'local' && status\.mode !== 'public' && \(\n\s+<WhereRow/)
})

test("the multi-account warning keeps its text and drops the link to Hermes' docs", () => {
  const card = built(FILE)

  assert.match(card, /\{w\.multiAccount\(providers\.join\(', '\)\)\}\n/)
  assert.doesNotMatch(card, /href=\{ONE_OWNER_DOCS_URL\}/)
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
