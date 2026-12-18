// F10-52: the build transaction survives Ctrl-C / SIGTERM / SIGHUP, admits one
// build at a time, and `--check` refuses a tree with a pending journal. Every
// build here is SIMULATED in a temp app tree (a patch on one file plus the
// overlay assets, and a sleeping child as the build step); nothing touches the
// real apps/desktop.

import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

import {
  acquireBuildLock,
  applyOverlay,
  buildLockPath,
  forceUnlock,
  INTERRUPT_SIGNALS,
  LOCK_FILENAME,
  OVERLAY_DIR,
  OVERLAY_FILES,
  pendingBuild,
  processStartTime,
  restoreInterrupted,
  runCheck
} from './build.mjs'
import { JOURNAL_DIRNAME, processAlive } from './patch-engine.mjs'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const BUILD = pathToFileURL(path.join(HERE, 'build.mjs')).href
const PATCH = { id: 'PT-sim', file: 'src/a.ts', find: "'upstream'", replace: "'janitor'", count: 1 }

/** An app tree with one patchable file and the directories the overlay assets land in. */
function simulatedApp() {
  const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-build-sim-'))

  fs.mkdirSync(path.join(appDir, 'src'))
  fs.writeFileSync(path.join(appDir, 'src', 'a.ts'), "export const who = 'upstream'\n")

  for (const [, target] of OVERLAY_FILES) fs.mkdirSync(path.dirname(path.join(appDir, target)), { recursive: true })

  return appDir
}

/** Every file of the tree, so «restored» means byte-identical and nothing left over. */
function listing(dir) {
  const out = {}
  const visit = current => {
    for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
      const full = path.join(current, entry.name)

      if (entry.isDirectory()) visit(full)
      else out[path.relative(dir, full)] = fs.readFileSync(full, 'utf8')
    }
  }

  visit(dir)

  return out
}

/**
 * Start a simulated build: withOverlay() over `appDir`, whose step is a child
 * that records its pid and sleeps. Resolves once the tree is patched.
 */
function startBuild(appDir) {
  const pidFile = path.join(appDir, '..', `${path.basename(appDir)}.step-pid`)
  const driver = [
    `const { withOverlay, runAsync } = await import(${JSON.stringify(BUILD)})`,
    `await withOverlay(async () => {`,
    `  process.stdout.write('READY\\n')`,
    `  await runAsync(process.execPath, ['-e', ${JSON.stringify(`require('fs').writeFileSync(${JSON.stringify(pidFile)}, String(process.pid)); setTimeout(() => {}, 60000)`)}], { cwd: ${JSON.stringify(appDir)}, stdio: 'ignore' })`,
    `}, { appDir: ${JSON.stringify(appDir)}, overlayDir: ${JSON.stringify(OVERLAY_DIR)}, patches: [${JSON.stringify(PATCH)}], log: m => process.stderr.write(m + '\\n') })`
  ].join('\n')
  const child = spawn(process.execPath, ['--input-type=module', '-e', driver], { stdio: ['ignore', 'pipe', 'pipe'] })
  let stderr = ''

  child.stderr.on('data', chunk => (stderr += chunk))

  const exited = new Promise(resolve => child.once('exit', (code, signal) => resolve({ code, signal, stderr })))
  const ready = new Promise((resolve, reject) => {
    let stdout = ''

    child.stdout.on('data', chunk => {
      stdout += chunk

      if (stdout.includes('READY')) {
        // The step child writes its pid right after spawning.
        const wait = () => (fs.existsSync(pidFile) ? resolve(Number(fs.readFileSync(pidFile, 'utf8'))) : setTimeout(wait, 20))
        wait()
      }
    })
    exited.then(result => reject(new Error(`the simulated build exited early: ${JSON.stringify(result)}`)))
  })

  return { child, ready, exited, pidFile }
}

const gone = async pid => {
  for (let i = 0; i < 100 && processAlive(pid); i += 1) await new Promise(r => setTimeout(r, 20))

  return !processAlive(pid)
}

for (const signal of INTERRUPT_SIGNALS) {
  test(`(a) ${signal} during a build restores the tree, stops the step and exits 130`, { skip: process.platform === 'win32' && 'no POSIX signals on Windows' }, async () => {
    const appDir = simulatedApp()
    const before = listing(appDir)
    const build = startBuild(appDir)

    try {
      const stepPid = await build.ready

      // Proof the build really patched the tree before the signal.
      assert.match(fs.readFileSync(path.join(appDir, 'src', 'a.ts'), 'utf8'), /'janitor'/)
      assert.ok(fs.existsSync(path.join(appDir, JOURNAL_DIRNAME)))
      assert.ok(fs.existsSync(path.join(appDir, LOCK_FILENAME)))

      build.child.kill(signal)
      const { code, signal: killedBy, stderr } = await build.exited

      assert.equal(killedBy, null, stderr)
      assert.equal(code, 130, stderr)
      assert.match(stderr, new RegExp(`${signal}: stopping the build`))
      assert.deepEqual(listing(appDir), before, 'tree restored byte for byte, no journal, no lock, no overlay assets left')
      assert.ok(await gone(stepPid), 'the running build step received the signal too')
    } finally {
      build.child.kill('SIGKILL')
      fs.rmSync(build.pidFile, { force: true })
      fs.rmSync(appDir, { recursive: true, force: true })
    }
  })
}

test('(b) a second build on the same tree is refused while the first runs; its journal and files stay', { skip: process.platform === 'win32' && 'no POSIX signals on Windows' }, async () => {
  const appDir = simulatedApp()
  const before = listing(appDir)
  const build = startBuild(appDir)

  try {
    await build.ready

    const patched = listing(appDir)
    const lockHolder = build.child.pid

    // The lock is taken before any patch is computed: even a patch that would fail reports the lock.
    const broken = { ...PATCH, id: 'PT-broken', find: 'not there' }

    assert.throws(() => applyOverlay(appDir, OVERLAY_DIR, { patches: [broken] }), new RegExp(`another Janitor desktop build \\(pid ${lockHolder}\\)`))
    assert.throws(() => applyOverlay(appDir, OVERLAY_DIR, { patches: [PATCH] }), /another Janitor desktop build/)
    // `--restore` waits its turn too: it never puts upstream back underneath a running build.
    assert.throws(() => restoreInterrupted(appDir), /another Janitor desktop build/)
    assert.deepEqual(listing(appDir), patched, 'the refused builds touched nothing')

    // `--check` says why the tree is not upstream's.
    const lines = []

    assert.equal(runCheck(appDir, [], line => lines.push(line)), false)
    assert.match(lines.join('\n'), /^FAIL apps\/desktop has a pending build journal .*build pid \d+ is running/m)
    assert.ok(pendingBuild(appDir))

    build.child.kill('SIGTERM')
    assert.equal((await build.exited).code, 130)
    assert.deepEqual(listing(appDir), before)
    assert.equal(pendingBuild(appDir), null)
  } finally {
    build.child.kill('SIGKILL')
    fs.rmSync(build.pidFile, { force: true })
    fs.rmSync(appDir, { recursive: true, force: true })
  }
})

test('(b) a lock left by a dead build is an orphan: the next build clears it and runs', () => {
  const appDir = simulatedApp()
  const before = listing(appDir)
  const dead = spawnSync(process.execPath, ['-e', 'process.stdout.write(String(process.pid))'], { encoding: 'utf8' })
  const deadPid = Number(dead.stdout)

  assert.equal(processAlive(deadPid), false)
  fs.writeFileSync(buildLockPath(appDir), JSON.stringify({ pid: deadPid }))

  try {
    const logs = []
    const restore = applyOverlay(appDir, OVERLAY_DIR, { patches: [PATCH], log: m => logs.push(m) })

    assert.match(logs.join('\n'), new RegExp(`clearing an orphaned build lock \\(pid ${deadPid} is gone\\)`))
    assert.equal(JSON.parse(fs.readFileSync(buildLockPath(appDir), 'utf8')).pid, process.pid)
    restore()
    assert.deepEqual(listing(appDir), before, 'restore releases the lock')

    // An unreadable lock (a crash while writing) is an orphan too.
    fs.writeFileSync(buildLockPath(appDir), '{')
    acquireBuildLock(appDir)()
    assert.deepEqual(listing(appDir), before)
  } finally {
    fs.rmSync(appDir, { recursive: true, force: true })
  }
})

test('(c) --check fails with a clear message while a killed build left its journal', () => {
  const appDir = simulatedApp()

  try {
    // A killed build: the transaction is written, its process is gone (SIGKILL: no handler runs).
    const crash = spawnSync(
      process.execPath,
      [
        '--input-type=module',
        '-e',
        `const { applyOverlay } = await import(${JSON.stringify(BUILD)});
         applyOverlay(${JSON.stringify(appDir)}, ${JSON.stringify(OVERLAY_DIR)}, { patches: [${JSON.stringify(PATCH)}] });
         process.kill(process.pid, 'SIGKILL')`
      ],
      { encoding: 'utf8' }
    )

    if (process.platform !== 'win32') assert.equal(crash.signal, 'SIGKILL', crash.stderr)

    const lines = []

    assert.equal(runCheck(appDir, [], line => lines.push(line)), false)
    assert.match(lines.join('\n'), /pending build journal .*its build is gone\)/)
    assert.match(lines.join('\n'), /build\.mjs --restore/)

    restoreInterrupted(appDir)
    assert.equal(pendingBuild(appDir), null)
    assert.equal(fs.existsSync(buildLockPath(appDir)), false)
  } finally {
    fs.rmSync(appDir, { recursive: true, force: true })
  }
})

test('(b) a lock whose pid the system reused (another start time) is an orphan', { skip: processStartTime(process.pid) === null && 'process start times are not readable here (/proc)' }, () => {
  const appDir = simulatedApp()

  try {
    // process.ppid is alive, but the lock says it started at another moment: a reused pid.
    fs.writeFileSync(buildLockPath(appDir), JSON.stringify({ pid: process.ppid, start: '1' }))
    assert.notEqual(processStartTime(process.ppid), '1')

    const logs = []
    const release = acquireBuildLock(appDir, { log: m => logs.push(m) })

    assert.match(logs.join('\n'), new RegExp(`clearing an orphaned build lock \\(pid ${process.ppid} is gone\\)`))
    assert.equal(JSON.parse(fs.readFileSync(buildLockPath(appDir), 'utf8')).start, processStartTime(process.pid))
    release()

    // The same pid with its real start time is a live build: refused, with the way out named.
    fs.writeFileSync(buildLockPath(appDir), JSON.stringify({ pid: process.ppid, start: processStartTime(process.ppid) }))
    assert.throws(() => acquireBuildLock(appDir), /another Janitor desktop build .*--force-unlock/)
  } finally {
    fs.rmSync(appDir, { recursive: true, force: true })
  }
})

test('(b) --force-unlock drops a lock the system cannot prove stale; then a build (or --restore) runs', () => {
  const appDir = simulatedApp()
  const before = listing(appDir)

  try {
    // A live pid with no start time recorded: indistinguishable from a running build.
    fs.writeFileSync(buildLockPath(appDir), JSON.stringify({ pid: process.ppid }))
    assert.throws(() => applyOverlay(appDir, OVERLAY_DIR, { patches: [PATCH] }), /--force-unlock/)
    assert.throws(() => restoreInterrupted(appDir), /--force-unlock/)
    assert.match(pendingBuild(appDir), /--force-unlock/)

    const logs = []

    assert.equal(forceUnlock(appDir, { log: m => logs.push(m) }).pid, process.ppid)
    assert.match(logs.join('\n'), /still running: make sure it is not a build/)
    assert.equal(forceUnlock(appDir), null)

    applyOverlay(appDir, OVERLAY_DIR, { patches: [PATCH] })()
    assert.deepEqual(listing(appDir), before)
  } finally {
    fs.rmSync(appDir, { recursive: true, force: true })
  }
})

test('(b) builds racing for one orphaned lock never hold it at the same time', async () => {
  const appDir = simulatedApp()
  const dead = Number(spawnSync(process.execPath, ['-e', 'process.stdout.write(String(process.pid))'], { encoding: 'utf8' }).stdout)
  const go = path.join(appDir, '..', `${path.basename(appDir)}.go`)
  const contender = [
    `const fs = await import('node:fs')`,
    `const { acquireBuildLock } = await import(${JSON.stringify(BUILD)})`,
    `while (!fs.existsSync(${JSON.stringify(go)})) await new Promise(r => setTimeout(r, 1))`,
    `let release`,
    `try { release = acquireBuildLock(${JSON.stringify(appDir)}) } catch (e) { process.stdout.write(JSON.stringify({ refused: e.message })); process.exit(0) }`,
    `const from = Date.now()`,
    `await new Promise(r => setTimeout(r, 300))`,
    `const to = Date.now()`,
    `release()`,
    `process.stdout.write(JSON.stringify({ from, to }))`
  ].join('\n')

  try {
    fs.writeFileSync(buildLockPath(appDir), JSON.stringify({ pid: dead }))

    const runs = Array.from({ length: 6 }, () => {
      const child = spawn(process.execPath, ['--input-type=module', '-e', contender], { stdio: ['ignore', 'pipe', 'inherit'] })
      let out = ''

      child.stdout.on('data', chunk => (out += chunk))

      return new Promise(resolve => child.once('exit', () => resolve(JSON.parse(out))))
    })

    await new Promise(r => setTimeout(r, 300))
    fs.writeFileSync(go, '')

    const results = await Promise.all(runs)
    const held = results.filter(r => r.from).sort((a, b) => a.from - b.from)

    assert.ok(held.length >= 1, JSON.stringify(results))
    for (let i = 1; i < held.length; i += 1) assert.ok(held[i].from >= held[i - 1].to, `two builds held the lock at once: ${JSON.stringify(held)}`)
    for (const r of results.filter(r => r.refused)) assert.match(r.refused, /another Janitor desktop build/)
    assert.equal(fs.existsSync(buildLockPath(appDir)), false)
    assert.deepEqual(fs.readdirSync(appDir).filter(name => name.startsWith(LOCK_FILENAME)), [], 'no claimed or temp lock file left')
  } finally {
    fs.rmSync(go, { force: true })
    fs.rmSync(appDir, { recursive: true, force: true })
  }
})
