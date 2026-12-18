// Spanish descriptions of the plugins Capacidades lists (brand/plugin-descriptions.mjs,
// owner decision 2026-12-18). Read-only on apps/desktop and plugins/.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import module from 'node:module'
import path from 'node:path'
import { test } from 'node:test'
import vm from 'node:vm'

import { PLUGIN_DESCRIPTIONS } from '../brand/plugin-descriptions.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR, REPO_ROOT } from './build.mjs'
import { computePatchedFiles } from './patch-engine.mjs'
import { looksSpanish } from './visible-text.mjs'

const read = file => fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n')
const built = file => (computePatchedFiles(APP_DIR, allPatches()).get(file) ?? fs.readFileSync(path.join(APP_DIR, file))).toString('utf8')

/** `name:` of every top-level bundled plugin (plugins/<dir>/plugin.yaml); nested categories are providers and backends. */
function bundledPluginNames() {
  const root = path.join(REPO_ROOT, 'plugins')

  return fs
    .readdirSync(root, { withFileTypes: true })
    .filter(entry => entry.isDirectory() && fs.existsSync(path.join(root, entry.name, 'plugin.yaml')))
    .map(entry => read(path.join(root, entry.name, 'plugin.yaml')).match(/^name:\s*["']?([\w.-]+)/m)?.[1] ?? entry.name)
    .sort()
}

/** The bundled keys the app lists in Capacidades (src/store/agent-plugins.ts MANAGEABLE_BUNDLED_KEYS). */
function appListedBundledKeys() {
  const source = read(path.join(APP_DIR, 'src/store/agent-plugins.ts'))
  const set = source.match(/const MANAGEABLE_BUNDLED_KEYS = new Set\(\[([^\]]*)\]\)/)

  assert.ok(set, 'MANAGEABLE_BUNDLED_KEYS moved in src/store/agent-plugins.ts — update this test')

  return [...set[1].matchAll(/'([^']+)'/g)].map(m => m[1]).sort()
}

test('every bundled plugin upstream ships, and every one the app lists, has a Spanish description', () => {
  const ids = new Set([...bundledPluginNames(), ...appListedBundledKeys(), 'janitor'])
  const missing = [...ids].filter(id => !PLUGIN_DESCRIPTIONS[id])
  const stale = Object.keys(PLUGIN_DESCRIPTIONS).filter(id => !ids.has(id))

  assert.deepEqual(missing, [], 'plugins without an entry in apps/desktop-janitor/brand/plugin-descriptions.mjs (they would show upstream\'s English)')
  assert.deepEqual(stale, [], 'entries in plugin-descriptions.mjs for plugins upstream no longer ships — remove or rename them')
})

test('no description names Hermes or Nous, and each is real Spanish prose', () => {
  for (const [id, text] of Object.entries(PLUGIN_DESCRIPTIONS)) {
    assert.doesNotMatch(text, /hermes|nous/i, id)
    assert.ok(text.length > 40 && looksSpanish(text), id)
  }
})

test('the app swaps the description by id and keeps the backend text for any other id', () => {
  const source = built('src/store/agent-plugins.ts')
  const start = source.indexOf('const JANITOR_PLUGIN_DESCRIPTIONS')
  const end = source.indexOf('\n})', source.indexOf('export const normalizeAgentPluginRow')) + 3

  assert.ok(start > 0 && end > start, 'normalizeAgentPluginRow patch missing')

  const js = module.stripTypeScriptTypes(source.slice(start, end)).replace(/^export /gm, '')
  const { normalizeAgentPluginRow } = vm.runInNewContext(`${js}\n;({ normalizeAgentPluginRow })`)

  assert.equal(normalizeAgentPluginRow({ key: 'disk-cleanup', name: 'disk-cleanup', description: 'Auto-track…' }).description, PLUGIN_DESCRIPTIONS['disk-cleanup'])
  assert.equal(normalizeAgentPluginRow({ name: 'janitor', description: 'The self-improving AI agent' }).description, PLUGIN_DESCRIPTIONS.janitor)
  assert.equal(normalizeAgentPluginRow({ key: 'acme/thing', name: 'thing', description: 'Own text' }).description, 'Own text')
  assert.equal(JSON.stringify(normalizeAgentPluginRow({ name: 'x', description: '' }).servers), '[]')
})
