// Patch engine + journal tests. Read the real apps/desktop sources, write only
// in temp dirs.

import assert from 'node:assert/strict'
import crypto from 'node:crypto'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { spawnSync } from 'node:child_process'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR, OVERLAY_FILES, applyOverlay, restoreInterrupted } from './build.mjs'
import {
  applyPatch,
  beginTransaction,
  checkPatches,
  computePatchedFiles,
  readJournal,
  restoreJournal
} from './patch-engine.mjs'

const HERE = path.dirname(fileURLToPath(import.meta.url))

const sha = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex')

// The engine tests run the real brand patches over a copy of the real sources,
// but only those that resolve today: whether EVERY patch resolves is the brand
// layer's contract (brand.test.mjs, `build.mjs --check`), and a sync that breaks
// some anchors must not hide whether the transaction itself still works.
let resolving

function enginePatches() {
  if (!resolving) {
    const { results } = checkPatches(APP_DIR, allPatches())
    resolving = new Set(results.filter(r => r.ok).map(r => r.id))
  }

  return allPatches().filter(p => resolving.has(p.id))
}

/** Temp copy of every apps/desktop file the build touches. */
function tempAppCopy() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-patch-app-'))
  const targets = new Set(enginePatches().map(p => p.file))

  for (const [, target] of OVERLAY_FILES) {
    if (fs.existsSync(path.join(APP_DIR, target))) targets.add(target)
  }

  for (const target of targets) {
    fs.mkdirSync(path.dirname(path.join(dir, target)), { recursive: true })
    fs.copyFileSync(path.join(APP_DIR, target), path.join(dir, target))
  }

  fs.mkdirSync(path.join(dir, 'assets'), { recursive: true })

  return dir
}

function snapshot(dir) {
  const out = {}

  const visit = current => {
    for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
      const full = path.join(current, entry.name)

      if (entry.isDirectory()) visit(full)
      else out[path.relative(dir, full).split(path.sep).join('/')] = sha(full)
    }
  }

  visit(dir)

  return out
}

test('an anchor that is missing fails with the patch id and file', () => {
  const patch = { id: 'PX-demo', file: 'electron/demo.ts', find: 'not here', replace: 'x', count: 1 }

  assert.throws(() => applyPatch('some text', patch), /\[patch PX-demo\] electron\/demo\.ts: anchor "not here" matched 0 time\(s\), expected 1/)
})

test('an anchor matching a different number of times fails instead of patching', () => {
  const patch = { id: 'PX-count', file: 'a.ts', find: 'Hermes', replace: 'Janitor', count: 1 }

  assert.throws(() => applyPatch('Hermes and Hermes', patch), /PX-count.*matched 2 time\(s\), expected 1/)
  assert.equal(applyPatch('Hermes and Hermes', { ...patch, count: 2 }), 'Janitor and Janitor')
})

test('regex anchors must be global and are counted', () => {
  assert.throws(() => applyPatch('a', { id: 'PX-re', file: 'a.ts', find: /a/, replace: 'b', count: 1 }), /must use the g flag/)
  assert.equal(applyPatch('a1 a2', { id: 'PX-re', file: 'a.ts', find: /a(\d)/g, replace: 'b$1', count: 2 }), 'b1 b2')
})

test('a failing anchor aborts the build before any file is written', () => {
  const appDir = tempAppCopy()
  const before = snapshot(appDir)
  const broken = [...enginePatches(), { id: 'PX-drift', file: 'electron/main.ts', find: 'upstream removed this', replace: '', count: 1 }]

  assert.throws(() => applyOverlay(appDir, undefined, { patches: broken }), /1 build patch\(es\) failed:\n {2}\[patch PX-drift\] electron\/main\.ts/)
  assert.deepEqual(snapshot(appDir), before)
  fs.rmSync(appDir, { recursive: true, force: true })
})

test('checkPatches reports every failure and writes nothing', () => {
  const appDir = tempAppCopy()
  const before = snapshot(appDir)
  const patches = enginePatches()
  // A file only anchor patches touch, rewritten the way upstream drift would.
  const byFile = Map.groupBy(patches, p => p.file)
  const [file, onFile] = [...byFile].find(([, ps]) => ps.every(p => !p.transform))
  const drifted = 'export const SOMETHING_ELSE = "upstream rewrote this file"\n'
  fs.writeFileSync(path.join(appDir, file), drifted)

  const { ok, results } = checkPatches(appDir, patches)
  const failed = results.filter(r => !r.ok)

  assert.equal(ok, false)
  assert.deepEqual(
    failed.map(r => r.id),
    onFile.map(p => p.id)
  )
  for (const failure of failed) assert.ok(failure.error.includes(file), failure.error)
  assert.equal(fs.readFileSync(path.join(appDir, file), 'utf8'), drifted)
  delete before[file]
  const after = snapshot(appDir)
  delete after[file]
  assert.deepEqual(after, before)
  fs.rmSync(appDir, { recursive: true, force: true })
})

test('apply → restore round-trips byte-identical on a copy of the real sources', () => {
  const appDir = tempAppCopy()
  const before = snapshot(appDir)
  const patches = enginePatches()
  const expected = computePatchedFiles(APP_DIR, patches)
  const restore = applyOverlay(appDir, undefined, { patches })

  assert.ok(expected.size > 0, 'no resolving patch changes anything')
  for (const [file, content] of expected) {
    assert.deepEqual(fs.readFileSync(path.join(appDir, file)), content, `${file} is not what the patches compute`)
  }
  assert.ok(readJournal(path.join(appDir, '.janitor-build-journal')), 'journal exists while the build runs')
  assert.notDeepEqual(snapshot(appDir), before)

  const restored = restore()

  assert.equal(restored.length, expected.size + OVERLAY_FILES.length)
  assert.deepEqual(snapshot(appDir), before)
  assert.equal(fs.existsSync(path.join(appDir, '.janitor-build-journal')), false)
  fs.rmSync(appDir, { recursive: true, force: true })
})

test('a build killed with SIGKILL is restored by --restore and by the next build', () => {
  const appDir = tempAppCopy()
  const before = snapshot(appDir)
  const engine = pathToFileURL(path.join(HERE, 'build.mjs')).href
  const patches = pathToFileURL(path.join(HERE, 'brand-patches.mjs')).href
  // The patch ids go through a file: hundreds of them overflow Windows' 32 767-character
  // command line, and the child then never starts (ENAMETOOLONG).
  const idsFile = path.join(appDir, '..', `${path.basename(appDir)}-ids.json`)
  fs.writeFileSync(idsFile, JSON.stringify(enginePatches().map(p => p.id)))

  const crash = () =>
    spawnSync(
      process.execPath,
      [
        '--input-type=module',
        '-e',
        `const fs = await import('node:fs');
         const { applyOverlay } = await import(${JSON.stringify(engine)});
         const { allPatches } = await import(${JSON.stringify(patches)});
         const ids = new Set(JSON.parse(fs.readFileSync(${JSON.stringify(idsFile)}, 'utf8')));
         applyOverlay(${JSON.stringify(appDir)}, undefined, { patches: allPatches().filter(p => ids.has(p.id)) });
         process.kill(process.pid, 'SIGKILL')`
      ],
      { encoding: 'utf8' }
    )

  const first = crash()
  assert.equal(first.error, undefined, String(first.error))
  // Windows has no signals: process.kill(pid, 'SIGKILL') terminates the
  // process with exit code 1 and the parent sees no signal.
  if (process.platform === 'win32') assert.equal(first.status, 1, first.stderr)
  else assert.equal(first.signal, 'SIGKILL', first.stderr)
  assert.notDeepEqual(snapshot(appDir), before, 'the killed build left the tree patched')

  // `build.mjs --restore` (clears the dead build's lock too)
  const restored = restoreInterrupted(appDir)
  assert.ok(restored.length > 0)
  assert.deepEqual(snapshot(appDir), before)

  // Next build: recovers the leftover journal first, then patches cleanly.
  crash()
  const logs = []
  const restore = applyOverlay(appDir, undefined, { patches: enginePatches(), log: m => logs.push(m) })
  assert.match(logs.join('\n'), /recovered an interrupted build/)
  restore()
  assert.deepEqual(snapshot(appDir), before)
  fs.rmSync(appDir, { recursive: true, force: true })
  fs.rmSync(idsFile, { force: true })
})

test('a journal held by a live build is not touched', () => {
  const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-patch-live-'))
  const journalDir = path.join(appDir, '.janitor-build-journal')
  fs.mkdirSync(journalDir)
  fs.writeFileSync(path.join(journalDir, 'manifest.json'), JSON.stringify({ pid: process.ppid, entries: [] }))

  assert.throws(() => beginTransaction(appDir, new Map()), new RegExp(`another Janitor desktop build \\(pid ${process.ppid}\\)`))
  assert.ok(fs.existsSync(path.join(journalDir, 'manifest.json')))
  fs.rmSync(appDir, { recursive: true, force: true })
})

test('restore refuses to clobber a file changed after the crash, unless forced', () => {
  const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-patch-conflict-'))
  fs.writeFileSync(path.join(appDir, 'a.ts'), 'original')
  beginTransaction(appDir, new Map([['a.ts', Buffer.from('patched')]]))

  // e.g. an upstream merge landed on the dirty tree after the crash
  fs.writeFileSync(path.join(appDir, 'a.ts'), 'merged upstream change')

  assert.throws(() => restoreJournal(appDir), /changed after the build patched them:\n {2}a\.ts/)
  assert.equal(fs.readFileSync(path.join(appDir, 'a.ts'), 'utf8'), 'merged upstream change')

  restoreJournal(appDir, { force: true })
  assert.equal(fs.readFileSync(path.join(appDir, 'a.ts'), 'utf8'), 'original')
  fs.rmSync(appDir, { recursive: true, force: true })
})

test('a crash before the manifest was written leaves nothing to restore', () => {
  const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-patch-early-'))
  fs.writeFileSync(path.join(appDir, 'a.ts'), 'original')
  fs.mkdirSync(path.join(appDir, '.janitor-build-journal', 'files'), { recursive: true })
  fs.writeFileSync(path.join(appDir, '.janitor-build-journal', 'files', '0'), 'stale backup')

  assert.equal(restoreJournal(appDir), null)
  assert.equal(fs.existsSync(path.join(appDir, '.janitor-build-journal')), false)
  assert.equal(fs.readFileSync(path.join(appDir, 'a.ts'), 'utf8'), 'original')
  fs.rmSync(appDir, { recursive: true, force: true })
})

test('computePatchedFiles only lists files that actually change', () => {
  const writes = computePatchedFiles(APP_DIR, enginePatches())

  for (const [file, content] of writes) {
    assert.notEqual(content.toString('utf8'), fs.readFileSync(path.join(APP_DIR, file), 'utf8'), file)
  }
})
