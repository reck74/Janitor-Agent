// P23: the app's URL scheme is janitor:// (owner decision 2026-12-14). Read-only
// on apps/desktop: patches are computed in memory.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import module from 'node:module'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import vm from 'node:vm'

import { DEEP_LINK_DEV_SCHEME, DEEP_LINK_PATCHES, DEEP_LINK_SCHEME } from '../brand/deep-link.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR } from './build.mjs'
import { computePatchedFiles } from './patch-engine.mjs'

const OVERLAY_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const built = computePatchedFiles(APP_DIR, allPatches())
const text = file => (built.get(file) ?? fs.readFileSync(path.join(APP_DIR, file))).toString('utf8')

/** The value of `const NAME = …` (one line) in `source`, evaluated with `globals`. */
function constValue(source, name, globals = {}) {
  const line = source.split('\n').find(l => l.startsWith(`const ${name} = `))

  assert.ok(line, `${name} not found`)

  return vm.runInNewContext(module.stripTypeScriptTypes(`${line.replace(/\s*\/\/.*$/, '')}\n;${name}`), globals)
}

/** extractDeepLink / handleLaunchDeepLink as upstream wrote them (deep-link-protocol.ts is not patched). */
function deepLinkProtocol() {
  const source = fs.readFileSync(path.join(APP_DIR, 'electron/deep-link-protocol.ts'), 'utf8').replace(/^export /gm, '')

  return vm.runInNewContext(`${module.stripTypeScriptTypes(source)}\n;({ extractDeepLink, handleLaunchDeepLink })`, { URL })
}

test('P23 patches are exact literals in the files that register or parse the scheme', () => {
  assert.equal(DEEP_LINK_SCHEME, 'janitor')
  assert.equal(DEEP_LINK_DEV_SCHEME, 'janitor-dev')

  for (const patch of DEEP_LINK_PATCHES) {
    assert.equal(typeof patch.find, 'string', patch.id)
    assert.match(patch.find, /hermes/, patch.id)
    assert.doesNotMatch(patch.replace, /hermes/, patch.id)
  }
})

test('the packaged app registers and accepts janitor:// only; a dev build janitor-dev:// too', () => {
  const main = text('electron/main.ts')

  assert.equal(constValue(main, 'HERMES_PROTOCOL', { DEV_SERVER: false }), 'janitor')
  assert.equal(constValue(main, 'HERMES_PROTOCOL', { DEV_SERVER: true }), 'janitor-dev')
  assert.deepEqual([...constValue(main, 'DEEPLINK_SCHEMES', { DEV_SERVER: false })], ['janitor'])
  assert.deepEqual([...constValue(main, 'DEEPLINK_SCHEMES', { DEV_SERVER: true })], ['janitor-dev', 'janitor'])
  // The registration call is upstream's, fed the patched constant.
  assert.match(main, /registerDeepLinkProtocolWith\(\{[\s\S]{0,200}protocol: HERMES_PROTOCOL/)

  const { extractDeepLink, handleLaunchDeepLink } = deepLinkProtocol()
  const schemes = constValue(main, 'DEEPLINK_SCHEMES', { DEV_SERVER: false })
  const activated = []

  assert.equal(extractDeepLink(['/opt/janitor/Janitor', 'janitor://open/proyectos'], schemes), 'janitor://open/proyectos')
  assert.equal(extractDeepLink(['/opt/janitor/Janitor', 'hermes://mcp/install?name=x&config=e30'], schemes), null)
  assert.equal(handleLaunchDeepLink('janitor://launch', schemes, { ready: true, activate: () => activated.push(1) }), true)
  assert.equal(handleLaunchDeepLink('hermes://launch', schemes, { ready: true, activate: () => activated.push(2) }), false)
  assert.deepEqual(activated, [1])
})

test('the bundle hand-off and --close-preview speak the same scheme', () => {
  const handoff = text('electron/bundle-launch-handoff.ts')

  assert.deepEqual([...constValue(handoff, 'LAUNCH_DEEP_LINK_SCHEMES')], ['janitor', 'janitor-dev'])

  const lifecycle = text('electron/main-window-lifecycle.ts')

  assert.match(lifecycle, /deps\.handleDeepLink\('janitor:\/\/close-preview'\)/)
  assert.doesNotMatch(lifecycle, /hermes:\/\/close-preview'\)/)
})

test('the packages register janitor:// with the OS, never hermes://', () => {
  const builder = JSON.parse(fs.readFileSync(path.join(OVERLAY_DIR, 'electron-builder.janitor.json'), 'utf8'))

  assert.deepEqual(builder.protocols, [{ name: 'Protocolo de Janitor', schemes: ['janitor'] }])

  const entry = fs.readFileSync(path.join(OVERLAY_DIR, 'packaging', 'arch', 'Janitor.desktop'), 'utf8')

  assert.match(entry, /^MimeType=x-scheme-handler\/janitor;$/m)
  assert.doesNotMatch(entry, /x-scheme-handler\/hermes/)
})
