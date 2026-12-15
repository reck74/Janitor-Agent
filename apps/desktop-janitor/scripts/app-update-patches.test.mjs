// node --test apps/desktop-janitor/scripts/app-update-patches.test.mjs
//
// P22 (plan Fase 9: F9-04, F9-05, F9-08): the build wires the signed-update
// logic into the app. Read-only on apps/desktop: patched sources are computed
// in memory.

import assert from 'node:assert/strict'
import crypto from 'node:crypto'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'

import { APP_UPDATE_PATCHES, NOTICE, RUNTIME_MODULE, appUpdateGlueSource, appUpdatePatches, readUpdatePublicKey } from '../brand/app-update-patches.mjs'

import { APP_DIR, FORK_ONLY_TARGETS, OVERLAY_DIR, OVERLAY_FILES } from './build.mjs'
import { computePatchedFiles } from './patch-engine.mjs'
import { checkTranspiles } from './transpile-check.mjs'

// P22 alone: its anchors do not overlap any other patch (build.mjs --check and
// brand.test.mjs apply the whole set together).
const patched = computePatchedFiles(APP_DIR, APP_UPDATE_PATCHES)
const text = file => patched.get(file).toString('utf8')
const upstream = file => fs.readFileSync(path.join(APP_DIR, file), 'utf8')

test('the logic the tests import is the file the build ships, and the build removes it afterwards', () => {
  assert.deepEqual(OVERLAY_FILES.find(([, target]) => target === RUNTIME_MODULE), ['brand/app-update.mjs', RUNTIME_MODULE])
  assert.ok(FORK_ONLY_TARGETS.has(RUNTIME_MODULE))
  assert.ok(!fs.existsSync(path.join(APP_DIR, RUNTIME_MODULE)), 'apps/desktop must stay upstream')
  assert.match(text('electron/main.ts'), /import \* as janitorAppUpdate from '\.\/janitor-app-update\.mjs'/)
})

test('the logic loads on its own, away from the repo: nothing for the bundler to miss', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-app-update-'))

  try {
    fs.copyFileSync(path.join(OVERLAY_DIR, 'brand', 'app-update.mjs'), path.join(dir, 'solo.mjs'))

    const loaded = await import(pathToFileURL(path.join(dir, 'solo.mjs')).href)

    assert.equal(typeof loaded.createDesktopUpdater, 'function')
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('every patched file still transpiles', () => {
  for (const patch of APP_UPDATE_PATCHES) {
    const result = checkTranspiles(text(patch.file), patch.file, APP_DIR)

    assert.notEqual(result.ok, false, `${patch.file}: ${result.error}`)
  }
})

test('the checkout check also asks about the app, forced when the check is', () => {
  const main = text('electron/main.ts')

  assert.match(main, /  return janitorUpdater\.augmentStatus\(await \(await resolveCheckoutUpdateStrategy\(\)\)\.check\(opts\), opts\)\n\}\n/)
  // The updater is built before checkUpdates, from module-scope names main.ts defines earlier.
  assert.ok(main.indexOf('const janitorUpdater = janitorAppUpdate.createDesktopUpdater(') < main.indexOf('async function checkUpdates('))
  assert.ok(main.indexOf('const DEFAULT_UPDATE_BRANCH') < main.indexOf('const janitorUpdater ='))
})

test('the hand-off verifies and downloads before the relay is spawned, and a refusal returns first', () => {
  const main = text('electron/main.ts')
  const checkout = text('electron/updater/checkout.ts')
  const start = checkout.indexOf('async function applyPosixHandoff(')
  const prepare = checkout.indexOf('await deps.janitorPrepareHandoff(handoff.scriptPath)', start)
  const refusal = checkout.indexOf('return janitorDelivery.failure', start)
  const preflight = checkout.indexOf('await deps.preflightStateDb(', start)
  const spawnRelay = checkout.indexOf('const child = spawnUpdaterProcess(handoff.command, args, {', start)
  const quit = checkout.indexOf('deps.markQuittingForHandoff()', spawnRelay)

  assert.ok(start > 0 && start < prepare && prepare < refusal && refusal < preflight && preflight < spawnRelay && spawnRelay < quit)
  assert.match(checkout, /      String\(process\.pid\),\n      \.\.\.janitorDelivery\.args\n    \]\n/)
  // Without the dependency (upstream tests, other strategies) the hand-off is upstream's.
  assert.match(checkout, /janitorPrepareHandoff\?: \(scriptPath: string\)/)
  // main.ts wires it: the relay text decides, the forced engine check gives the commit.
  assert.match(main, /janitorPrepareHandoff: \(scriptPath: string\) => \{/)
  assert.match(main, /return janitorUpdater\.prepareHandoff\(\{ freshStatus: \(\) => checkUpdates\(\{ force: true \}\), relayScriptText \}\)/)
})

test('the public key is baked from brand/update-key.pem; without it the app never updates itself', t => {
  assert.match(appUpdateGlueSource(null), /JANITOR_UPDATE_PUBLIC_KEY: string \| null = null\n/)

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-key-'))

  t.after(() => fs.rmSync(dir, { recursive: true, force: true }))

  assert.equal(readUpdatePublicKey(path.join(dir, 'missing.pem')), null)

  const pem = crypto.generateKeyPairSync('ed25519').publicKey.export({ type: 'spki', format: 'pem' })
  const file = path.join(dir, 'update-key.pem')

  fs.writeFileSync(file, pem)
  assert.equal(readUpdatePublicKey(file), pem)
  assert.ok(appUpdateGlueSource(pem).includes(JSON.stringify(pem)))
  assert.equal(appUpdatePatches(pem).length, APP_UPDATE_PATCHES.length)

  fs.writeFileSync(file, crypto.generateKeyPairSync('rsa', { modulusLength: 2048 }).publicKey.export({ type: 'spki', format: 'pem' }))
  assert.throws(() => readUpdatePublicKey(file), /Ed25519/)

  // A private key must never be what gets committed and baked.
  fs.writeFileSync(file, crypto.generateKeyPairSync('ed25519').privateKey.export({ type: 'pkcs8', format: 'pem' }))
  assert.doesNotMatch(readUpdatePublicKey(file), /PRIVATE/)
})

test('no private key is committed anywhere in the overlay', () => {
  const walk = dir =>
    fs.readdirSync(dir, { withFileTypes: true }).flatMap(entry => {
      if (entry.name === 'node_modules') return []

      const full = path.join(dir, entry.name)

      return entry.isDirectory() ? walk(full) : [full]
    })

  const marker = ['BEGIN', 'PRIVATE KEY'].join(' ')

  for (const file of walk(OVERLAY_DIR).filter(name => /\.(pem|key|mjs|json|sh|in|policy)$/.test(name) || !path.extname(name))) {
    assert.ok(!fs.readFileSync(file, 'utf8').includes(marker), `${file} holds a private key`)
  }
})

test('one notice for engine and app: «Actualizar ahora» / «Más tarde», in Spanish', () => {
  const store = text('src/store/updates.ts')

  for (const phrase of [NOTICE.title, NOTICE.now, NOTICE.later]) {
    assert.ok(store.includes(JSON.stringify(phrase)), phrase)
  }

  // «Actualizar ahora» starts the update; «Más tarde» only postpones the notice.
  assert.match(store, /label: "Actualizar ahora",\n      onClick: \(\) => \{\n        recordIaAction\('ia\.update\.opened'\)\n        snoozeUpdateToast\(\)\n        startActiveUpdate\(target\)/)
  assert.match(store, /label: "Más tarde",\n      onClick: \(\) => snoozeUpdateToast\(\)/)
  assert.ok(!upstream('src/store/updates.ts').includes('startActiveUpdate(target)\n      }\n    },\n    secondaryAction'))
})

test('«Actualizar siempre sin preguntar» is off by default, lives in Ajustes and starts at most once per run', () => {
  const store = text('src/store/updates.ts')
  const settings = text('src/app/settings/about-settings.tsx')

  assert.match(store, /atom<boolean>\(storedString\(JANITOR_AUTO_UPDATE_KEY\) === '1'\)/)
  assert.match(store, /\$janitorAutoUpdate\.get\(\) && !janitorAutoUpdateStarted\) \{\n    janitorAutoUpdateStarted = true\n    startActiveUpdate\('client'\)/)
  // The unattended start sits before the «Más tarde» snooze: a postponed notice does not disable it.
  const notice = store.indexOf('  notify({\n    action: {\n      label: "Actualizar ahora"')

  assert.ok(notice > 0)
  assert.ok(store.indexOf('janitorAutoUpdateStarted = true') < store.lastIndexOf('if (isUpdateToastSnoozed()) {', notice))
  assert.ok(settings.includes(`label=${JSON.stringify(NOTICE.autoTitle)}`))
  assert.ok(settings.includes(`description=${JSON.stringify(NOTICE.autoDescription)}`))
  assert.match(settings, /onChange=\{on => setJanitorAutoUpdate\(on\)\}/)
  // Both layouts of Acerca de show the row, beside upstream's other update toggle.
  assert.equal(settings.split('<JanitorAutoUpdateRow />').length - 1, 2)
})
