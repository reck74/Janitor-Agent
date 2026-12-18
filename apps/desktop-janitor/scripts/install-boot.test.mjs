// F1-26 (first real install): P15 boot wait during an install, P16 probe home,
// P17 Spanish stage labels; F10-41: the boot patches P2 (installer pinned on a
// repair too) and P3 (backend through Janitor). The injected code is evaluated
// as shipped (after type stripping); read-only on apps/desktop.
//
// Each patched source is the composition of every registered patch for that
// file (allPatches() order); a patch of another group that does not resolve
// yet is left out of the composition here and reported by build.mjs --check
// and brand.test.mjs, while this file's own groups must all resolve.

import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
import module from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import vm from 'node:vm'

import {
  BOOT_TIMEOUT_ES,
  INSTALL_BOOT_PATCHES,
  RECONNECT_TIMEOUT_ES,
  RESTART_LABEL,
  bootWaitSource,
  janitorBootWaitVerdict,
  janitorRetryBootAfterInstall,
  janitorStageLabel
} from '../brand/install-boot.mjs'
import { STRUCTURAL_PATCHES } from '../brand/patches.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR } from './build.mjs'
import { planPatches } from './patch-engine.mjs'

const REPO_ROOT = path.resolve(APP_DIR, '..', '..')

// The boot patches this file covers (brand/patches.mjs P2/P3, brand/install-boot.mjs).
const BOOT_PATCH_IDS = new Set([
  ...INSTALL_BOOT_PATCHES.map(p => p.id),
  ...STRUCTURAL_PATCHES.filter(p => /^P[23]-/.test(p.id)).map(p => p.id)
])

const patchedCache = new Map()

/** `file` as the build writes it; this file's own patches on it must resolve. */
function patchedSource(file) {
  if (!patchedCache.has(file)) {
    const { files, results } = planPatches(APP_DIR, allPatches().filter(p => p.file === file))
    const mine = results.filter(r => BOOT_PATCH_IDS.has(r.id) && !r.ok)

    assert.deepEqual(mine, [], `${file}: boot patches do not resolve`)
    patchedCache.set(file, files.get(file)?.patched ?? fs.readFileSync(path.join(APP_DIR, file), 'utf8'))
  }

  return patchedCache.get(file)
}

const IMPORT_RE = /(\bfrom\s+|\bimport\s+)(['"])(\.{1,2}\/[^'"]+)\2/g

/**
 * Import `entry` (relative to apps/desktop) with its relative imports, every
 * file type-stripped into `dir`: patched (the build's text) or, with
 * patched=false, upstream's own text.
 */
async function importGraph(entry, dir, { patched = true } = {}) {
  const written = new Map()

  const emit = absolute => {
    if (written.has(absolute)) return written.get(absolute)

    const name = `${path.relative(REPO_ROOT, absolute).replace(/[\\/]/g, '__')}.mjs`

    written.set(absolute, name)

    const relative = path.relative(APP_DIR, absolute)
    const inApp = !relative.startsWith('..')
    let text = patched && inApp ? patchedSource(relative.split(path.sep).join('/')) : fs.readFileSync(absolute, 'utf8')

    if (absolute.endsWith('.ts')) text = module.stripTypeScriptTypes(text)

    text = text.replace(IMPORT_RE, (match, keyword, quote, spec) => {
      const base = path.resolve(path.dirname(absolute), spec)
      const target = [`${base}.ts`, `${base}.mjs`, base].find(candidate => fs.existsSync(candidate) && fs.statSync(candidate).isFile())

      assert.ok(target, `${relative}: cannot resolve ${spec}`)

      return `${keyword}${quote}./${emit(target)}${quote}`
    })
    fs.writeFileSync(path.join(dir, name), text)

    return name
  }

  return import(pathToFileURL(path.join(dir, emit(path.join(APP_DIR, entry)))).href)
}
const BUDGET = 45_000
const NOW = 1_000_000

const snapshot = overrides => ({
  active: false,
  manifest: null,
  stages: {},
  error: null,
  log: [],
  startedAt: null,
  completedAt: null,
  setupChoice: null,
  unsupportedPlatform: null,
  ...overrides
})

// ---- (a) is the boot failure shown? -----------------------------------------

test('boot wait: an install running, a pending setup choice or a fresh install keep waiting', () => {
  const cases = [
    [snapshot({ active: true, startedAt: NOW - 200_000 }), 'instalando'],
    [snapshot({ setupChoice: { platform: 'linux', activeRoot: '/x' } }), 'eligiendo'],
    [snapshot({ completedAt: NOW - 1_000 }), 'recien-instalado']
  ]

  for (const [state, reason] of cases) {
    assert.deepEqual(janitorBootWaitVerdict(state, NOW, BUDGET), { wait: true, reason })
  }
})

test('boot wait: without an install, after a failed one or an old one, the failure is real', () => {
  const cases = [
    [null, 'sin-estado'],
    [undefined, 'sin-estado'],
    [snapshot(), 'sin-instalacion'],
    [snapshot({ completedAt: NOW - BUDGET }), 'sin-instalacion'],
    [snapshot({ error: 'Falló la etapa repository' }), 'instalacion-fallida'],
    [snapshot({ active: true, error: 'x' }), 'instalacion-fallida']
  ]

  for (const [state, reason] of cases) {
    assert.deepEqual(janitorBootWaitVerdict(state, NOW, BUDGET), { wait: false, reason }, String(reason))
  }
})

test('a latched boot failure re-runs only on a completed install of an unfinished, current boot', () => {
  const latched = { bootFailed: true, bootCompleted: false, cancelled: false, switching: false }

  assert.equal(janitorRetryBootAfterInstall('complete', latched), true)

  for (const type of ['manifest', 'stage', 'log', 'failed', 'setup-choice', 'dismissed', undefined]) {
    assert.equal(janitorRetryBootAfterInstall(type, latched), false, String(type))
  }

  assert.equal(janitorRetryBootAfterInstall('complete', { ...latched, bootFailed: false }), false, 'boot still in flight')
  assert.equal(janitorRetryBootAfterInstall('complete', { ...latched, bootCompleted: true }), false, 'boot already done')
  assert.equal(janitorRetryBootAfterInstall('complete', { ...latched, cancelled: true }), false, 'unmounted')
  assert.equal(janitorRetryBootAfterInstall('complete', { ...latched, switching: true }), false, 'connection switch')
  assert.equal(janitorRetryBootAfterInstall('complete', null), false)
})

// The injected module-level code, run against a stubbed withTimeout/bridge.
function loadBootWait(getBootstrapState) {
  class TimeoutError extends Error {
    constructor(message) {
      super(message)
      this.name = 'TimeoutError'
    }
  }

  const withTimeout = (promise, ms, message) =>
    new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new TimeoutError(message)), ms)

      Promise.resolve(promise).then(
        value => {
          clearTimeout(timer)
          resolve(value)
        },
        error => {
          clearTimeout(timer)
          reject(error)
        }
      )
    })

  const context = {
    Date,
    Number,
    Object,
    Promise,
    setTimeout,
    clearTimeout,
    withTimeout,
    RECONNECT_ATTEMPT_TIMEOUT_MS: 50,
    window: { hermesDesktop: getBootstrapState === undefined ? undefined : { getBootstrapState } }
  }

  const js = module.stripTypeScriptTypes(bootWaitSource())
  const { janitorAwaitBackend } = vm.runInNewContext(`${js}\n;({ janitorAwaitBackend })`, context)

  // As P15-boot-wait-call ships it: every arm is upstream's bounded wait over the same dial.
  return (promise, budgetMs, message) => {
    const armed = { count: 0 }
    const result = janitorAwaitBackend(
      () => {
        armed.count += 1

        return withTimeout(promise, budgetMs, message)
      },
      budgetMs,
      message
    )

    return Object.assign(result, { armed })
  }
}

const later = (ms, value) => new Promise(resolve => setTimeout(() => resolve(value), ms))

test('injected boot wait: a backend that arrives after a long install connects, no failure', async () => {
  let installing = true
  const awaitBackend = loadBootWait(async () => snapshot({ active: installing }))
  const backend = later(120, 'conn').then(value => {
    installing = false

    return value
  })

  const waiting = awaitBackend(backend, 20, BOOT_TIMEOUT_ES)

  assert.equal(await waiting, 'conn', 'six budgets elapse, the install keeps the wait open')
  assert.equal(installing, false)
  assert.ok(waiting.armed.count > 1, 'the bounded wait was re-armed')
})

test('injected boot wait: right after the install the backend gets a fresh budget', async () => {
  const awaitBackend = loadBootWait(async () => snapshot({ completedAt: Date.now() }))

  assert.equal(await awaitBackend(later(30, 'conn'), 20, BOOT_TIMEOUT_ES), 'conn')
})

test('injected boot wait: with no install (or an unreadable bridge) the timeout fails as upstream', async () => {
  const bridges = [
    async () => snapshot(),
    async () => snapshot({ error: 'instalación fallida' }),
    async () => {
      throw new Error('ipc down')
    },
    () => new Promise(() => {}), // wedged IPC: bounded by RECONNECT_ATTEMPT_TIMEOUT_MS
    undefined // no bridge at all
  ]

  for (const bridge of bridges) {
    const awaitBackend = loadBootWait(bridge)

    await assert.rejects(awaitBackend(new Promise(() => {}), 20, BOOT_TIMEOUT_ES), error => {
      assert.equal(error.name, 'TimeoutError')
      assert.equal(error.message, BOOT_TIMEOUT_ES)

      return true
    })
  }
})

test('injected boot wait: a real connection error is not swallowed', async () => {
  const awaitBackend = loadBootWait(async () => snapshot({ active: true }))

  await assert.rejects(awaitBackend(Promise.reject(new Error('backend exited')), 20, BOOT_TIMEOUT_ES), /backend exited/)
})

test('patched classifier: the Spanish timeouts still read as «no respondió a tiempo»', async () => {
  const source = patchedSource('src/components/boot-failure-cause.ts')
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-cause-'))

  try {
    const file = path.join(dir, 'boot-failure-cause.mjs')

    fs.writeFileSync(file, module.stripTypeScriptTypes(source))

    const { classifyLocalBootFailure } = await import(pathToFileURL(file).href)

    assert.equal(classifyLocalBootFailure(BOOT_TIMEOUT_ES), 'timedOut')
    assert.equal(classifyLocalBootFailure(RECONNECT_TIMEOUT_ES), 'timedOut')
    assert.equal(classifyLocalBootFailure('Timed out connecting to Hermes backend after 45000ms'), 'timedOut')
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

// ---- (b) every runtime probe carries HERMES_HOME -----------------------------

function recorder(dir, name) {
  const out = path.join(dir, `${name}.env`)
  const script = path.join(dir, name)

  // Stands in for the engine's python / hermes: records the environment it got.
  fs.writeFileSync(script, `#!/bin/sh\nprintf '%s|%s' "$HERMES_HOME" "$JANITOR_PROBE_MARK" > '${out}'\nexit 0\n`, { mode: 0o755 })

  return { script, read: () => fs.readFileSync(out, 'utf8').split('|') }
}

test('patched probes: every probe spawn (import, --version, the launcher probe) runs with the Janitor home', async t => {
  if (process.platform === 'win32') return t.skip('POSIX recorder script')

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-probes-'))
  const saved = process.env.HERMES_HOME

  try {
    const probes = await importGraph('electron/backend-probes.ts', dir)
    const home = path.join(dir, 'home', '.janitor')
    const python = recorder(dir, 'python')
    const hermes = recorder(dir, 'hermes')

    // An exported HERMES_HOME names another install (e.g. ~/.hermes): the resolved home wins.
    process.env.HERMES_HOME = path.join(dir, 'home', '.hermes')
    probes.janitorSetProbeHermesHome(home)

    assert.equal(await probes.canImportHermesCli(python.script, { env: { JANITOR_PROBE_MARK: 'caller' } }), true)
    assert.deepEqual(python.read(), [home, 'caller'], 'HERMES_HOME added, caller env kept')

    assert.equal(await probes.verifyHermesCli(hermes.script), true)
    assert.equal(hermes.read()[0], home, '<hermes> --version')

    // source-backend.ts: the installed launcher probe passes its own env.
    await probes.execProbe(hermes.script, ['--version'], {
      env: { ...process.env, JANITOR_PROBE_MARK: 'launcher' },
      stdio: 'ignore',
      timeout: 5_000
    })
    assert.deepEqual(hermes.read(), [home, 'launcher'])
  } finally {
    if (saved === undefined) delete process.env.HERMES_HOME
    else process.env.HERMES_HOME = saved

    fs.rmSync(dir, { recursive: true, force: true })
  }
})

// ---- (c) the backend runs through Janitor (P3) -----------------------------------

function fakeInstall(dir) {
  const root = path.join(dir, 'home', '.janitor', 'hermes-agent')
  const log = path.join(dir, 'launcher.log')

  fs.mkdirSync(path.join(root, 'hermes_cli'), { recursive: true })
  fs.mkdirSync(path.join(root, '.hermes', 'bin'), { recursive: true })
  fs.writeFileSync(path.join(root, 'hermes_cli', 'main.py'), '')
  // pm's installation launcher: records its argv and HERMES_HOME.
  fs.writeFileSync(
    path.join(root, '.hermes', 'bin', 'hermes'),
    `#!/bin/sh\nprintf '%s|%s\\n' "$HERMES_HOME" "$*" >> '${log}'\nexit 0\n`,
    { mode: 0o755 }
  )

  return { root, home: path.dirname(root), calls: () => fs.readFileSync(log, 'utf8').trim().split('\n') }
}

test('P3: the installed runtime runs `gateway ensure` as <launcher> --run-module janitor.cli, probed through Janitor', async t => {
  if (process.platform === 'win32') return t.skip('POSIX launcher script')

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-backend-'))

  try {
    const { root, home, calls } = fakeInstall(dir)
    const sources = await importGraph('electron/source-backend.ts', dir)
    const probes = await importGraph('electron/backend-probes.ts', dir)

    probes.janitorSetProbeHermesHome(home)

    const backend = await sources.resolveSourceInstallationBackend(root, ['--profile', 'ana', 'gateway', 'ensure', '--json'], {
      isWindows: false,
      hermesHome: home
    })

    assert.equal(backend.command, path.join(root, '.hermes', 'bin', 'hermes'))
    assert.deepEqual(backend.args, ['--run-module', 'janitor.cli', '--profile', 'ana', 'gateway', 'ensure', '--json'])
    assert.deepEqual(calls(), [`${home}|--run-module janitor.cli --version`], 'usable only if Janitor answers, with the Janitor home')

    const python = sources.createSourcePythonBackend(root, '/usr/bin/python3', ['gateway', 'ensure', '--json'], { isWindows: false })

    assert.deepEqual(python.args, ['-m', 'janitor.cli', 'gateway', 'ensure', '--json'])
    assert.doesNotMatch(JSON.stringify([backend.args, python.args]), /hermes_cli\.main/)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('P3: an upstream `hermes` in ~/.local/bin is never adopted as the backend', async t => {
  if (process.platform === 'win32') return t.skip('POSIX launcher script')

  // realpath: on macOS os.tmpdir() is /var/..., a link to /private/var/..., and the
  // resolver reports the real path of the install it adopts.
  const dir = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-userbin-')))
  const savedHome = process.env.HOME

  try {
    // A real Hermes next to Janitor: ~/.hermes/hermes-agent behind ~/.local/bin/hermes.
    const user = path.join(dir, 'user')
    const hermesRoot = path.join(user, '.hermes', 'hermes-agent')
    const bin = path.join(user, '.local', 'bin')

    fs.mkdirSync(path.join(hermesRoot, 'hermes_cli'), { recursive: true })
    fs.mkdirSync(path.join(hermesRoot, '.hermes', 'bin'), { recursive: true })
    fs.mkdirSync(bin, { recursive: true })
    fs.writeFileSync(path.join(hermesRoot, 'hermes_cli', 'main.py'), '')
    fs.writeFileSync(path.join(hermesRoot, '.hermes', 'bin', 'hermes'), '#!/bin/sh\nexit 0\n', { mode: 0o755 })
    fs.writeFileSync(path.join(bin, 'hermes'), `#!/bin/sh\necho 'Install directory: ${hermesRoot}'\nexit 0\n`, { mode: 0o755 })
    process.env.HOME = user

    const run = async patched => {
      const out = fs.mkdtempSync(path.join(dir, patched ? 'patched-' : 'upstream-'))
      const { createInstalledRuntimeGate, resolvePublishedLauncherInstall } = await importGraph('electron/backend-resolution.ts', out, { patched })
      const log = []
      const backend = await resolvePublishedLauncherInstall(createInstalledRuntimeGate({}, line => log.push(line)), ['gateway', 'ensure', '--json'], {
        activeRoot: path.join(user, '.janitor', 'hermes-agent'),
        hermesHome: path.join(user, '.janitor'),
        isWindows: false,
        log: line => log.push(line)
      })

      return backend
    }

    assert.equal((await run(false))?.root, hermesRoot, 'fixture: upstream adopts the published launcher')
    assert.equal(await run(true), null)
  } finally {
    process.env.HOME = savedHome
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

// ---- (e) a repair stays on the commit of the app's release (P2) -----------------

test('P2: install.sh gets --commit on a fresh install AND on the repair of an existing checkout', async t => {
  if (process.platform === 'win32') return t.skip('install.sh needs bash')

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-repair-'))

  try {
    const runner = await importGraph('electron/bootstrap-runner.ts', path.join(fs.mkdtempSync(path.join(dir, 'm-'))))
    const source = path.join(dir, 'src')
    const argsLog = path.join(dir, 'install-args.log')

    fs.mkdirSync(path.join(source, 'scripts'), { recursive: true })
    // Stands in for the fork's install.sh (resolveLocalInstallScript): records every invocation.
    fs.writeFileSync(
      path.join(source, 'scripts', 'install.sh'),
      [
        '#!/bin/bash',
        `printf '%s\\n' "$*" >> '${argsLog}'`,
        'if [ "$1" = --manifest ]; then',
        '  echo \'{"protocol_version":1,"stages":[{"name":"repository","title":"Descargar Janitor","category":"runtime","needs_user_input":false}]}\'',
        'else',
        '  echo \'{"ok":true,"stage":"repository"}\'',
        'fi',
        ''
      ].join('\n')
    )

    const install = async ({ existing, commit }) => {
      const home = fs.mkdtempSync(path.join(dir, 'home-'))
      const activeRoot = path.join(home, 'hermes-agent')

      if (existing) fs.mkdirSync(path.join(activeRoot, '.git'), { recursive: true })
      fs.rmSync(argsLog, { force: true })

      const result = await runner.runBootstrap({
        installStamp: { commit, branch: 'stable' },
        activeRoot,
        sourceRepoRoot: source,
        hermesHome: home,
        logRoot: path.join(home, 'logs'),
        onEvent: () => {},
        writeMarker: marker => marker,
        gitBinary: null
      })

      assert.equal(result.ok, true, JSON.stringify(result))

      return fs.readFileSync(argsLog, 'utf8').trim().split('\n')
    }

    const sha = 'a1b2c3d4e5f60718293a4b5c6d7e8f9012345678'

    for (const existing of [false, true]) {
      const calls = await install({ existing, commit: sha })

      assert.equal(calls.length, 2, 'manifest + one stage')

      for (const call of calls) {
        assert.match(call, new RegExp(`--branch stable( |$)`), call)
        assert.match(call, new RegExp(`--commit ${sha}( |$)`), `${existing ? 'repair' : 'fresh install'}: ${call}`)
      }
    }

    // A non-git build (all-zero stamp) has no commit to pin: it follows the branch, as upstream.
    for (const call of await install({ existing: true, commit: '0'.repeat(40) })) {
      assert.doesNotMatch(call, /--commit/)
    }
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

// ---- (d) every installer stage has a Spanish label --------------------------

test('the launcher root is read from --version in English and in Spanish (es.yaml version.install_dir)', () => {
  const source = patchedSource('electron/updater-process.ts')
  const start = source.indexOf('function reportedInstallDirectory(')
  const body = source.slice(start, source.indexOf('\n}\n', start) + 3)
  const resolved = []
  const reportedInstallDirectory = vm.runInNewContext(
    `${module.stripTypeScriptTypes(body)}\n;reportedInstallDirectory`,
    { realpathSync: p => (resolved.push(p), p) }
  )

  assert.equal(reportedInstallDirectory('THE JANITOR v1.0.4\nInstall directory: /home/u/.janitor/hermes-agent\n'), '/home/u/.janitor/hermes-agent')
  assert.equal(reportedInstallDirectory('THE JANITOR v1.0.4\nDirectorio de instalación: /home/u/.janitor/hermes-agent\nAl día\n'), '/home/u/.janitor/hermes-agent')
  assert.equal(reportedInstallDirectory('THE JANITOR v1.0.4\nAl día\n'), null)
  assert.deepEqual(resolved, ['/home/u/.janitor/hermes-agent', '/home/u/.janitor/hermes-agent'])

  // The Spanish text is the engine catalog's own, so a rewording there fails here.
  const catalog = fs.readFileSync(path.join(REPO_ROOT, 'janitor', 'locales', 'es.yaml'), 'utf8')

  assert.match(catalog, /^ {4}install_dir: "Directorio de instalación: \{path\}"$/m)
})

test('a gateway restart that fails reaches the Models page in Spanish, labelled janitor (F10-52)', () => {
  const main = patchedSource('electron/main.ts')
  const start = main.indexOf('function janitorRestartFailure(')
  const failure = vm.runInNewContext(
    `${module.stripTypeScriptTypes(main.slice(start, main.indexOf('\n}\n', start) + 3))}\n;janitorRestartFailure`,
    {}
  )

  assert.equal(RESTART_LABEL, 'janitor gateway restart')
  for (const raw of [`${RESTART_LABEL} timed out`, `${RESTART_LABEL} output exceeded limit`, `Could not run ${RESTART_LABEL}`]) {
    const said = failure(raw, RESTART_LABEL)

    assert.notEqual(said, raw)
    assert.doesNotMatch(said, /Hermes|timed out|exceeded|Could not/i)
    assert.match(said, /gateway de Janitor/)
  }

  // Anything else (a resolver error, already worded) passes through.
  assert.equal(failure('Gateway incompatible (x)', RESTART_LABEL), 'Gateway incompatible (x)')

  // Wired: the restart runs with Janitor's label and its rejection is rethrown in Spanish.
  assert.doesNotMatch(main, /label: 'hermes gateway restart'/)
  assert.match(main, /label: 'janitor gateway restart' \} \}\)\n {2}\}, ownerProfile\)\.catch\(\(error: unknown\) => \{\n {4}throw new Error\(janitorRestartFailure\(/)
  // The ensure messages the boot classifier reads by text keep their label.
  assert.match(fs.readFileSync(path.join(APP_DIR, 'src/lib/local-gateway-ensure-failure.ts'), 'utf8'), /'hermes gateway ensure produced no result'/)
})

test('every stage of the fork installer manifest has a Spanish label', t => {
  if (process.platform === 'win32') return t.skip('install.sh needs bash')

  const run = spawnSync('bash', [path.join(REPO_ROOT, 'scripts', 'install.sh'), '--manifest'], {
    encoding: 'utf8',
    timeout: 30_000
  })

  assert.equal(run.status, 0, run.stderr)

  const { stages } = JSON.parse(run.stdout)

  assert.ok(stages.length > 0)

  for (const { name, title } of stages) {
    const label = janitorStageLabel(name)

    assert.ok(label, `stage "${name}" has no Spanish label (brand/install-boot.mjs janitorStageLabel)`)
    assert.doesNotMatch(label, /Hermes/, name)
    // The overlay shows what the installer's own manifest says (install.sh carries the Spanish).
    assert.equal(label, title, name)
  }
})

test('an unknown stage falls back to upstream formatting', () => {
  assert.equal(janitorStageLabel('etapa-nueva'), null)
  assert.equal(janitorStageLabel('constructor'), null)
  assert.equal(janitorStageLabel('__proto__'), null)
})

// ---- the patches against the real apps/desktop ------------------------------

test('F1-26 and boot patches are registered and resolve against apps/desktop; their visible text is Spanish', () => {
  const structural = new Set(STRUCTURAL_PATCHES.map(p => p.id))
  const all = new Set(allPatches().map(p => p.id))

  for (const patch of INSTALL_BOOT_PATCHES) {
    assert.ok(structural.has(patch.id) && all.has(patch.id), `${patch.id} not registered`)
  }

  // Within the full composition: every patch before them on the same file applied.
  const { results } = planPatches(APP_DIR, allPatches())
  const failed = results.filter(r => BOOT_PATCH_IDS.has(r.id) && !r.ok)

  assert.deepEqual(failed.map(r => r.error), [])
  assert.equal(results.filter(r => BOOT_PATCH_IDS.has(r.id)).length, BOOT_PATCH_IDS.size)
  assert.doesNotMatch(BOOT_TIMEOUT_ES + RECONNECT_TIMEOUT_ES, /Hermes|timed out/i)
})
