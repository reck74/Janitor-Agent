// F1-28 release-channel patches (P19): the app installs and updates along the
// release channel (janitor/release_channel.py), never along main. Behaviour of
// the patched sources, evaluated in memory / against temp copies; read-only on
// apps/desktop.

import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import vm from 'node:vm'

import { REPO_ROOT, RELEASE_CHANNEL_PATCHES, readReleaseBranch } from '../brand/release-channel.mjs'

import { APP_DIR } from './build.mjs'
import { computePatchedFiles } from './patch-engine.mjs'

// P19 alone: what these patches do does not depend on the rest of the build's
// patches (build.mjs --check and brand.test.mjs cover the whole set together).
const patched = computePatchedFiles(APP_DIR, RELEASE_CHANNEL_PATCHES)
const text = file => {
  assert.ok(patched.has(file), `${file} is not patched`)

  return patched.get(file).toString('utf8')
}

const channel = readReleaseBranch()

test('the build reads the same channel Python does (janitor/release_channel.py)', t => {
  const python = spawnSync(
    'python3',
    ['-I', '-c', 'import runpy, sys; print(runpy.run_path(sys.argv[1])["RELEASE_BRANCH"])', path.join(REPO_ROOT, 'janitor', 'release_channel.py')],
    { encoding: 'utf8' }
  )

  if (python.error) {
    t.skip('python3 not available')

    return
  }

  assert.equal(python.status, 0, python.stderr)
  assert.equal(python.stdout.trim(), channel)
  assert.notEqual(channel, 'main')

  for (const patch of RELEASE_CHANNEL_PATCHES) {
    assert.ok(patch.id.startsWith('P19-'), patch.id)
  }
})

test('the default update branch is the channel', () => {
  const main = text('electron/main.ts')

  assert.equal(main.match(/^const DEFAULT_UPDATE_BRANCH = '([^']+)'/m)?.[1], channel)
})

/** The patched buildManualUpdateCommand (electron/updater/checkout.ts), run as JS. */
function manualCommand() {
  const source = text('electron/updater/checkout.ts')
  const body = source.match(/export function buildManualUpdateCommand\(currentBranch[^)]*\): string \{\n([\s\S]*?)\n\}\n/)

  assert.ok(body, 'buildManualUpdateCommand not found')
  const context = vm.createContext({})
  vm.runInContext(`this.build = function (currentBranch) {\n${body[1]}\n}`, context)

  return context.build
}

test('the manual update command is `janitor update`, pinned only off the channel', () => {
  const build = manualCommand()

  assert.equal(build(channel), 'janitor update')
  assert.equal(build(null), 'janitor update')
  assert.equal(build('HEAD'), 'janitor update')
  assert.equal(build('main'), 'janitor update --branch main')
  assert.equal(build('janitor-app/dev'), 'janitor update --branch janitor-app/dev')
})

test('the backend\'s commits-behind line names the channel', () => {
  const source = text('src/lib/version-status.ts')

  assert.ok(source.includes(`branch: client ? branch : '${channel}',`), 'version-status.ts does not fall back to the channel')
  assert.ok(!source.includes("branch: client ? branch : 'main'"))
})

test('a non-git build stamps the channel as the install branch', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-stamp-'))

  try {
    // The patched script beside links to the real files it imports (../product-identity.cjs,
    // ../../../scripts/msix-shared.mjs, ./utils.mjs, ./bundle-env.mjs): Node resolves those by real path.
    const scripts = path.join(dir, 'apps', 'desktop', 'scripts')
    fs.mkdirSync(scripts, { recursive: true })
    fs.mkdirSync(path.join(dir, 'scripts'))
    for (const name of ['utils.mjs', 'bundle-env.mjs']) {
      fs.symlinkSync(path.join(APP_DIR, 'scripts', name), path.join(scripts, name))
    }
    fs.symlinkSync(path.join(APP_DIR, 'product-identity.cjs'), path.join(dir, 'apps', 'desktop', 'product-identity.cjs'))
    fs.symlinkSync(path.join(REPO_ROOT, 'scripts', 'msix-shared.mjs'), path.join(dir, 'scripts', 'msix-shared.mjs'))
    fs.writeFileSync(path.join(scripts, 'write-build-stamp.mjs'), text('scripts/write-build-stamp.mjs'))

    const stamp = await import(pathToFileURL(path.join(scripts, 'write-build-stamp.mjs')).href)
    const resolved = stamp.resolveStamp({ env: {}, execFn: () => null, repoRoot: dir })

    assert.equal(resolved.source, 'fallback')
    assert.equal(resolved.branch, channel)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})
