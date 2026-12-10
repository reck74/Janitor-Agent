import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'

import {
  APP_DIR,
  FORK_ONLY_TARGETS,
  OVERLAY_DIR,
  OVERLAY_FILES,
  applyOverlay,
  janitorBuilderConfig,
  mergeBuilderConfig,
  readJson
} from './build.mjs'

// The desktop-overlay CI job runs only this file; the brand layer suites
// register their tests on import.
import './patch-engine.test.mjs'
import './brand.test.mjs'
import './first-run.test.mjs'
import './spanish.test.mjs'
import './theme.test.mjs'
import './servicios-plugin.test.mjs'
import './obreros-plugin.test.mjs'
import './tareas-plugin.test.mjs'
import './nous-urls.test.mjs'
import './compat.test.mjs'
import './palette.test.mjs'
import './install-boot.test.mjs'
import './arch-package.test.mjs'
import './platforms.test.mjs'
import './smoke-packaged.test.mjs'
import './app-update.test.mjs'
import './app-update-patches.test.mjs'
import './release-channel.test.mjs'
import './app-version.test.mjs'

test('overrides deep-merge into the upstream config without dropping keys', () => {
  const upstream = readJson(path.join(APP_DIR, 'package.json')).build
  const merged = janitorBuilderConfig()

  for (const key of Object.keys(upstream)) {
    assert.ok(key in merged, `upstream key ${key} lost`)
  }

  assert.equal(merged.productName, 'Janitor')
  assert.deepEqual(merged.files, upstream.files)
  assert.deepEqual(merged.extraResources, upstream.extraResources)

  // Every upstream Info.plist key survives; the ones macOS shows (bundle name,
  // permission prompts) are Janitor's, in Spanish (F6-03).
  for (const [key, value] of Object.entries(upstream.mac.extendInfo)) {
    assert.ok(key in merged.mac.extendInfo, `mac.extendInfo.${key} lost`)

    if (/^NS\w+UsageDescription$/.test(key)) {
      assert.notEqual(merged.mac.extendInfo[key], value, `${key} still upstream's`)
    }
  }
})

test('the packaged productName is Janitor, so userData is ~/.config/Janitor (plan 4.3)', () => {
  const pkg = readJson(path.join(APP_DIR, 'package.json'))
  const merged = janitorBuilderConfig()

  // extraMetadata.productName is what Electron reads at runtime for app.name /
  // userData; it must match the packaged product so neither state nor the
  // single-instance lock is shared with a real Hermes Desktop.
  assert.equal(merged.extraMetadata.productName, merged.productName)
  assert.notEqual(merged.extraMetadata.productName, pkg.productName)
})

test('arrays are replaced, nested objects merged', () => {
  const merged = mergeBuilderConfig({ a: { b: 1, c: 2 }, list: [1, 2] }, { a: { c: 3 }, list: [9] })

  assert.deepEqual(merged, { a: { b: 1, c: 3 }, list: [9] })
})

test('every overlay source exists; a target is either still shipped upstream or declared fork-only', () => {
  for (const [source, target] of OVERLAY_FILES) {
    assert.ok(fs.existsSync(path.join(OVERLAY_DIR, source)), `missing overlay asset ${source}`)

    if (FORK_ONLY_TARGETS.has(target)) {
      assert.equal(fs.existsSync(path.join(APP_DIR, target)), false, `${target} is declared fork-only but exists in apps/desktop`)
    } else {
      assert.ok(fs.existsSync(path.join(APP_DIR, target)), `upstream no longer ships ${target}`)
    }
  }

  for (const target of FORK_ONLY_TARGETS) {
    assert.ok(OVERLAY_FILES.some(([, t]) => t === target), `${target} is fork-only but nothing writes it`)
  }
})

// F1-21f: the release page links one file name for every version
// (…/releases/latest/download/<name>), so the name cannot carry a version.
test('the packaged artifact name is the same for every version', () => {
  const name = janitorBuilderConfig().artifactName

  assert.ok(name.startsWith('Janitor-'), name)
  assert.doesNotMatch(name, /\$\{(version|buildVersion|buildNumber)\}/)
  assert.match(name, /\$\{os\}/)
  assert.match(name, /\$\{arch\}/)
})

test('applyOverlay restores every touched file', () => {
  const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-overlay-app-'))

  for (const [, target] of OVERLAY_FILES) {
    fs.mkdirSync(path.dirname(path.join(appDir, target)), { recursive: true })
    if (FORK_ONLY_TARGETS.has(target)) continue
    fs.writeFileSync(path.join(appDir, target), `upstream:${target}`)
  }

  fs.mkdirSync(path.join(appDir, 'assets'), { recursive: true })

  const restore = applyOverlay(appDir)

  const icon = fs.readFileSync(path.join(appDir, 'assets/janitor-icon.png'))

  assert.deepEqual(icon, fs.readFileSync(path.join(OVERLAY_DIR, 'assets/janitor-mark.png')))

  restore()

  assert.equal(fs.existsSync(path.join(appDir, '.janitor-build-journal')), false)

  for (const [, target] of OVERLAY_FILES) {
    if (FORK_ONLY_TARGETS.has(target)) {
      assert.equal(fs.existsSync(path.join(appDir, target)), false, `${target} left behind`)
      continue
    }

    assert.equal(fs.readFileSync(path.join(appDir, target), 'utf8'), `upstream:${target}`)
  }
})
