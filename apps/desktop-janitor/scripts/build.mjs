// Build Janitor Desktop from the untouched upstream apps/desktop.
//
//   node apps/desktop-janitor/scripts/build.mjs [--install] [--skip-build] [electron-builder args...]
//   node apps/desktop-janitor/scripts/build.mjs --check            # verify every patch, write nothing
//   node apps/desktop-janitor/scripts/build.mjs --typecheck        # upstream's typecheck over the patched tree
//   node apps/desktop-janitor/scripts/build.mjs --print-config     # the merged electron-builder config, as JSON
//   node apps/desktop-janitor/scripts/build.mjs --restore [--force] # undo an interrupted build
//   node apps/desktop-janitor/scripts/build.mjs --force-unlock [--restore] # drop a lock no build holds (reused pid)
//   e.g. node apps/desktop-janitor/scripts/build.mjs --install --linux AppImage
//
// apps/desktop stays byte-identical to upstream. For the duration of the build
// this script copies the Janitor assets over it, applies the brand patches
// (brand/: P1-P22, directive #17) and swaps upstream's electron-builder.config.cjs
// for a wrapper that deep-merges electron-builder.janitor.json into it, inside
// one journaled transaction (scripts/patch-engine.mjs); then it runs upstream's
// own build (`pnpm run build`) and packaging (scripts/run-electron-builder.mjs),
// and restores every file it touched — in `finally`, on SIGINT/SIGTERM/SIGHUP
// (exit 130; the build steps are asynchronous children, so the handler runs at
// once and forwards the signal to them), or on the next run / `--restore` if the
// process was killed outright (SIGKILL, power loss).
//
// One build at a time per apps/desktop (F10-52): an exclusive lock file
// (.janitor-build.lock, created atomically before any patch is computed) is held
// from the first write to the last restore; a lock whose pid is dead is an
// orphan and is cleared. `--check` refuses while a journal is pending, so a
// half-patched tree is never mistaken for upstream.
//
// Since Hermes v1.0 the whole builder config is the .cjs module (no `build`
// field in package.json any more) and run-electron-builder.mjs always packages
// with that file, so the merge has to happen in place: the wrapper requires
// the original, copied for the build to electron-builder.upstream.cjs.
//
// Dependencies: the repo is one pnpm workspace (pnpm-workspace.yaml). `--install`
// runs `pnpm install --frozen-lockfile` at the repo root first; without it the
// build expects that install (upstream's assert-root-install.mjs says so if not).
//
// Platforms (plan Fase 10, D4/D4b): Linux AppImage (and the Arch package, from
// it: arch-package.mjs), macOS dmg for Apple Silicon only, Windows NSIS x64.
// Upstream's prepared packaging does not admit NSIS (prepare-packaging-tools.mjs
// offers dir/msix/zip on win32), so Windows calls electron-builder directly.
//
// extraMetadata.productName is "Janitor" (plan 4.3/4.4): Electron derives the
// userData directory from it, so the app keeps its state in ~/.config/Janitor
// and never shares single-instance lock, window state or connection settings
// with a real Hermes Desktop install.
//
// extraMetadata.version is Janitor's version in its display form
// (pyproject.toml → janitor/version.py, brand/app-version.mjs), read without
// Python: app.getVersion(), the Windows installer/.exe and the macOS bundle
// carry it instead of upstream's apps/desktop/package.json version. The same
// value reaches the build stamp (build/install-stamp.json → displayVersion,
// baseVersion) through HERMES_PAYLOAD_VERSION, which write-build-stamp.mjs reads.

import fs from 'node:fs'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { createRequire } from 'node:module'
import { fileURLToPath, pathToFileURL } from 'node:url'

import { janitorAppVersion } from '../brand/app-version.mjs'
import { COMPAT_FILE, readDesktopContract } from '../brand/compat.mjs'

import { allPatches } from './brand-patches.mjs'
import {
  beginTransaction,
  checkPatches,
  computePatchedFiles,
  defaultJournalDir,
  processAlive,
  readJournal,
  recoverInterrupted,
  restoreJournal
} from './patch-engine.mjs'
import { checkTranspiles } from './transpile-check.mjs'

export const OVERLAY_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
export const APP_DIR = path.resolve(OVERLAY_DIR, '..', 'desktop')
export const REPO_ROOT = path.resolve(APP_DIR, '..', '..')

// upstream's run-electron-builder.mjs always packages with this file; during a
// build it is the Janitor wrapper and the original lives next to it.
export const BUILDER_CONFIG = 'electron-builder.config.cjs'
export const UPSTREAM_BUILDER_CONFIG = 'electron-builder.upstream.cjs'

// [overlay source, apps/desktop target]. The banner is the J4NITOR-AGENT lettering of the
// empty chat (F1-18, brand/theme.mjs P12-look-banner).
//
// Windows (F6-02): upstream's assets/icon.ico is stamped onto the .exe by
// scripts/set-exe-identity.mjs (afterExtract), shipped as resources/icon.ico
// (extraResources) and used as the window icon (electron/app-icon.ts), so the
// Janitor .ico replaces it for the build and is restored afterwards. The .icns
// is fork-only: electron-builder.janitor.json points mac.icon at it.
export const OVERLAY_FILES = [
  ['assets/janitor-mark.png', 'assets/janitor-icon.png'],
  ['assets/janitor-icon.ico', 'assets/icon.ico'],
  ['assets/janitor-icon.icns', 'assets/janitor-icon.icns'],
  // after-pack.mjs (restoreLegacyMacIcon) copies assets/icon.icns into every
  // macOS bundle whatever mac.icon says: it has to be Janitor's too.
  ['assets/janitor-icon.icns', 'assets/icon.icns'],
  ['assets/janitor-mark.png', 'public/apple-touch-icon.png'],
  // The brand badge of the app (src/components/brand-mark.tsx), light and dark.
  ['assets/janitor-mark.png', 'public/nous-girl.png'],
  ['assets/janitor-mark.png', 'public/nous-girl-dark.png'],
  ['assets/filler-bg0.jpg', 'public/ds-assets/filler-bg0.jpg'],
  ['assets/janitor-logo-banner.png', 'public/janitor-logo-banner.png'],
  // P22 (Fase 9): the signed-update logic, byte for byte what the tests import.
  ['brand/app-update.mjs', 'electron/janitor-app-update.mjs']
]

// Targets upstream does not ship: the build creates them and restore() removes them.
export const FORK_ONLY_TARGETS = new Set([
  'assets/janitor-icon.png',
  'assets/janitor-icon.icns',
  'public/janitor-logo-banner.png',
  'electron/janitor-app-update.mjs'
])

const isPlainObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)

export function mergeBuilderConfig(base, overrides) {
  const merged = { ...base }

  for (const [key, value] of Object.entries(overrides)) {
    merged[key] = isPlainObject(value) && isPlainObject(base[key]) ? mergeBuilderConfig(base[key], value) : value
  }

  return merged
}

export function readJson(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'))
}

/** upstream's builder config, evaluated now (it reads process.env at require time). */
export function upstreamBuilderConfig(appDir = APP_DIR, file = BUILDER_CONFIG) {
  const require = createRequire(path.join(appDir, 'package.json'))
  const resolved = require.resolve(path.join(appDir, file))

  delete require.cache[resolved]

  return require(resolved)
}

/**
 * What Janitor merges over upstream's config: electron-builder.janitor.json plus
 * the values computed at build time (version; desktopName from productName).
 * Plain JSON: the wrapper embeds it.
 */
/** The package author electron-builder takes the copyright holder and Windows' company name from. */
export function packageAuthor(appDir = APP_DIR) {
  const author = readJson(path.join(appDir, 'package.json')).author

  return typeof author === 'string' ? author : author?.name ?? ''
}

/**
 * electron-builder's default copyright is `Copyright © <year> <author>`; on Windows it reaches
 * makensis on its command line (VIAddVersionKey LegalCopyright). Kept to printable ASCII, same
 * holder (the package author). The NSIS build failure first blamed on the «©» was the toolset's
 * makensis.cmd (electron-builder.janitor.json `toolsets.nsis`, see build.test.mjs).
 */
export function asciiCopyright(author, year = new Date().getFullYear()) {
  return `Copyright (C) ${year} ${author}`.trim()
}

export function janitorBuilderOverrides(overlayDir = OVERLAY_DIR, version = janitorAppVersion(), appDir = APP_DIR) {
  const overrides = readJson(path.join(overlayDir, 'electron-builder.janitor.json'))

  // Linux: the .desktop file Electron announces (Wayland app_id, launcher
  // grouping) is the one the Arch package installs, Janitor.desktop with
  // StartupWMClass=Janitor (packaging/arch). Upstream sets its own appId here.
  return mergeBuilderConfig(
    { copyright: asciiCopyright(packageAuthor(appDir)) },
    mergeBuilderConfig(overrides, { extraMetadata: { version, desktopName: `${overrides.productName}.desktop` } })
  )
}

export function janitorBuilderConfig(appDir = APP_DIR, overlayDir = OVERLAY_DIR, version = janitorAppVersion()) {
  return mergeBuilderConfig(upstreamBuilderConfig(appDir), janitorBuilderOverrides(overlayDir, version, appDir))
}

/** The electron-builder.config.cjs written for the build: upstream's config with Janitor's merged in. */
export function builderConfigWrapper(overrides) {
  return [
    '// Written by apps/desktop-janitor/scripts/build.mjs for one Janitor build and',
    `// restored afterwards; upstream's config is ${UPSTREAM_BUILDER_CONFIG} meanwhile.`,
    "'use strict'",
    '',
    '/** @param {unknown} value @returns {value is Record<string, any>} */',
    `const isPlainObject = ${isPlainObject.toString()}`,
    '',
    '/** @param {Record<string, any>} base @param {Record<string, any>} overrides @returns {Record<string, any>} */',
    mergeBuilderConfig.toString(),
    '',
    `module.exports = mergeBuilderConfig(require('./${UPSTREAM_BUILDER_CONFIG}'), ${JSON.stringify(overrides, null, 2)})`,
    ''
  ].join('\n')
}

// ---- one build at a time ----------------------------------------------------------

export const LOCK_FILENAME = '.janitor-build.lock'

export function buildLockPath(appDir = APP_DIR) {
  return path.join(appDir, LOCK_FILENAME)
}

/**
 * When a process started, as the system records it, or null where it cannot be
 * read (Linux: /proc/<pid>/stat field 22, clock ticks since boot). A lock keeps
 * its holder's, so a pid the system handed to another process later is not
 * taken for the build that wrote the lock.
 */
export function processStartTime(pid) {
  try {
    const stat = fs.readFileSync(`/proc/${pid}/stat`, 'utf8')
    // The command name (field 2) may hold spaces and parentheses: count after the last «)».
    const fields = stat.slice(stat.lastIndexOf(')') + 2).split(' ')

    return fields[19] ?? null
  } catch {
    return null
  }
}

/** What a build lock says: { pid, start } (start null when unknown), or null when it is missing or unreadable. */
export function readBuildLock(lock) {
  try {
    const { pid, start = null } = JSON.parse(fs.readFileSync(lock, 'utf8'))

    return Number.isInteger(pid) && pid > 0 ? { pid, start: typeof start === 'string' ? start : null } : null
  } catch {
    return null
  }
}

/** Is the process that wrote `holder` still running? A live pid with another start time is a reused pid. */
export function lockHolderAlive(holder) {
  if (!holder || !processAlive(holder.pid)) return false

  const start = holder.start === null ? null : processStartTime(holder.pid)

  return start === null || start === holder.start
}

const forceUnlockHint = '; if no build is running (the system reused that pid), run `node apps/desktop-janitor/scripts/build.mjs --force-unlock`'

const sleepSync = ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)

// A takeover guard left by a process that died while clearing an orphan is
// itself cleared once it is this old (clearing takes milliseconds).
const TAKEOVER_STALE_MS = 10_000

/**
 * Take the exclusive build lock of appDir. The lock is created atomically with
 * its content (hard link of a written temp file), so it is never seen half
 * written. A lock held by a live process refuses; one whose process is gone (or
 * whose pid now belongs to a process started later) is an orphan of a killed
 * build. Clearing it is serialised by a second exclusive file (the takeover
 * guard): only its holder may delete the lock, after reading it again, so two
 * builds that both found the orphan never both end up holding the lock, and a
 * fresh lock is never deleted for a stale one. Returns release(), idempotent.
 */
export function acquireBuildLock(appDir = APP_DIR, { log = () => {}, waitMs = 5_000 } = {}) {
  const lock = buildLockPath(appDir)
  const guard = `${lock}.takeover`
  const unique = `${process.pid}.${Date.now()}.${Math.random().toString(36).slice(2)}`
  const temp = `${lock}.${unique}.tmp`
  const deadline = Date.now() + waitMs
  const refuse = holder => new Error(`another Janitor desktop build (pid ${holder.pid}) holds ${lock}: wait for it to finish${forceUnlockHint}`)

  fs.writeFileSync(temp, JSON.stringify({ pid: process.pid, start: processStartTime(process.pid), createdAt: new Date().toISOString() }))

  try {
    for (;;) {
      try {
        fs.linkSync(temp, lock)

        let released = false

        return () => {
          if (released) return
          released = true

          if (readBuildLock(lock)?.pid === process.pid) fs.rmSync(lock, { force: true })
        }
      } catch (error) {
        if (error.code !== 'EEXIST') throw error
      }

      const holder = readBuildLock(lock)

      if (holder?.pid === process.pid) throw new Error(`this process already holds ${lock}`)
      if (lockHolderAlive(holder)) throw refuse(holder)
      if (Date.now() > deadline) throw new Error(`could not take ${lock}: another build keeps clearing it`)

      // An orphan. Only the holder of the takeover guard may delete it.
      try {
        fs.linkSync(temp, guard)
      } catch (error) {
        if (error.code !== 'EEXIST') throw error

        const age = Date.now() - (fs.statSync(guard, { throwIfNoEntry: false })?.mtimeMs ?? Date.now())

        if (age > TAKEOVER_STALE_MS && !lockHolderAlive(readBuildLock(guard))) fs.rmSync(guard, { force: true })
        sleepSync(10)
        continue
      }

      try {
        // Read again under the guard: nobody else may delete the lock now, and nobody can
        // create one while the orphan occupies its name.
        const again = readBuildLock(lock)

        if (lockHolderAlive(again)) throw refuse(again)

        log(`clearing an orphaned build lock (pid ${again?.pid ?? 'unknown'} is gone)`)
        fs.rmSync(lock, { force: true })
      } finally {
        if (readBuildLock(guard)?.pid === process.pid) fs.rmSync(guard, { force: true })
      }
    }
  } finally {
    fs.rmSync(temp, { force: true })
  }
}

/**
 * `--force-unlock`: drop the build lock whoever holds it, for a lock the
 * system cannot prove stale (a reused pid where start times are unknown).
 * Returns what the lock said, or null when there was none.
 */
export function forceUnlock(appDir = APP_DIR, { log = () => {} } = {}) {
  const lock = buildLockPath(appDir)
  const holder = readBuildLock(lock)

  if (!fs.existsSync(lock)) return null

  fs.rmSync(lock, { force: true })
  log(
    `removed ${lock} (pid ${holder?.pid ?? 'unknown'}${holder && lockHolderAlive(holder) ? ', still running: make sure it is not a build' : ''})`
  )

  return holder ?? { pid: null, start: null }
}

/**
 * Copy the overlay assets and apply `patches` to appDir in one journaled
 * transaction, under the build lock (taken before anything is computed). Every
 * anchor is verified before anything is written. With `builderOverrides`,
 * electron-builder.config.cjs becomes the Janitor wrapper. Returns restore(),
 * which puts every touched file back and releases the lock.
 */
export function applyOverlay(appDir = APP_DIR, overlayDir = OVERLAY_DIR, { patches = [], builderOverrides, journalDir, log } = {}) {
  const release = acquireBuildLock(appDir, { log })

  try {
    recoverInterrupted(appDir, { journalDir, log, ownerChecked: true })
    const writes = computePatchedFiles(appDir, patches)

    for (const [source, target] of OVERLAY_FILES) {
      writes.set(target, fs.readFileSync(path.join(overlayDir, source)))
    }

    if (builderOverrides) {
      const config = path.join(appDir, BUILDER_CONFIG)

      if (!fs.existsSync(config)) throw new Error(`${config} not found: upstream moved its electron-builder config`)

      writes.set(UPSTREAM_BUILDER_CONFIG, fs.readFileSync(config))
      writes.set(BUILDER_CONFIG, Buffer.from(builderConfigWrapper(builderOverrides), 'utf8'))
    }

    const restore = beginTransaction(appDir, writes, { journalDir, log, ownerChecked: true })

    return () => {
      try {
        return restore()
      } finally {
        release()
      }
    }
  } catch (error) {
    release()
    throw error
  }
}

/**
 * Why apps/desktop is not upstream's right now, or null: a journal (a build in
 * progress, or one that was killed) or a lock held by a live build.
 */
export function pendingBuild(appDir = APP_DIR, journalDir = defaultJournalDir(appDir)) {
  if (fs.existsSync(journalDir)) {
    const manifest = readJournal(journalDir)
    const owner = manifest && processAlive(manifest.pid) && manifest.pid !== process.pid ? `build pid ${manifest.pid} is running` : 'its build is gone'

    return (
      `apps/desktop has a pending build journal (${journalDir}; ${owner}): the tree is patched, not upstream's. ` +
      'Wait for that build to finish, or run `node apps/desktop-janitor/scripts/build.mjs --restore`.'
    )
  }

  const holder = readBuildLock(buildLockPath(appDir))

  if (holder && holder.pid !== process.pid && lockHolderAlive(holder)) {
    return `a Janitor desktop build (pid ${holder.pid}) holds ${buildLockPath(appDir)}: wait for it to finish${forceUnlockHint}.`
  }

  return null
}

/**
 * `--restore`: undo an interrupted build under the lock, so the files of a build
 * that is still running are never put back underneath it (an orphaned lock is
 * cleared). Returns the restored targets, or null when there was no journal.
 */
export function restoreInterrupted(appDir = APP_DIR, { force = false, log = () => {} } = {}) {
  const release = acquireBuildLock(appDir, { log })

  try {
    return restoreJournal(appDir, { force })
  } finally {
    release()
  }
}

// ---- interruption ---------------------------------------------------------------

export const INTERRUPT_SIGNALS = ['SIGINT', 'SIGTERM', 'SIGHUP']
export const INTERRUPTED_EXIT_CODE = 130

// Children of the build steps still running, so a signal reaches them too.
const activeChildren = new Set()

/** Run one build step as an asynchronous child (the signal handlers keep running meanwhile). */
export function runAsync(command, args, { cwd = APP_DIR, env, stdio = 'inherit' } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { cwd, env, stdio })

    activeChildren.add(child)
    child.once('error', error => {
      activeChildren.delete(child)
      reject(error)
    })
    child.once('exit', (code, signal) => {
      activeChildren.delete(child)

      if (code === 0) resolve()
      else reject(new Error(`${command} ${args.join(' ')} exited with ${code ?? signal}`))
    })
  })
}

/**
 * Apply the overlay, run `steps`, restore. On SIGINT/SIGTERM/SIGHUP the signal
 * is forwarded to the running step, apps/desktop is restored and the process
 * exits with 130 (1 if the restore itself refused: the journal then stays for
 * `--restore`).
 */
export async function withOverlay(steps, { appDir = APP_DIR, overlayDir = OVERLAY_DIR, patches = [], builderOverrides, journalDir, log = () => {}, exit = code => process.exit(code) } = {}) {
  const restore = applyOverlay(appDir, overlayDir, { patches, builderOverrides, journalDir, log })
  let interrupted = false

  const onSignal = signal => {
    if (interrupted) return
    interrupted = true
    log(`${signal}: stopping the build and restoring ${appDir}`)

    for (const child of activeChildren) {
      try {
        child.kill(signal)
      } catch {
        // already gone
      }
    }

    let code = INTERRUPTED_EXIT_CODE

    try {
      restore()
      log(`restored ${appDir}`)
    } catch (error) {
      console.error(`[janitor-desktop] ${error.message}`)
      code = 1
    }

    exit(code)
  }

  for (const signal of INTERRUPT_SIGNALS) process.on(signal, onSignal)

  try {
    return await steps()
  } finally {
    for (const signal of INTERRUPT_SIGNALS) process.off(signal, onSignal)
    restore()
  }
}

/** --check: anchors, transforms (catalog guard) and transpilation; never writes. */
export function runCheck(appDir = APP_DIR, patches = allPatches(appDir), out = console.log) {
  const pending = pendingBuild(appDir)

  if (pending) {
    out(`FAIL ${pending}`)

    return false
  }

  const { ok, results } = checkPatches(appDir, patches)

  for (const result of results) {
    out(`${result.ok ? 'ok  ' : 'FAIL'} ${result.id}${result.ok ? '' : `\n     ${result.error.replace(/\n/g, '\n     ')}`}`)
  }

  let transpileOk = true

  if (ok) {
    for (const [file, content] of computePatchedFiles(appDir, patches)) {
      const result = checkTranspiles(content.toString('utf8'), file, appDir)

      if (result.ok === false) {
        transpileOk = false
        out(`FAIL transpile ${file} (${result.via}): ${result.error}`)
      } else if (result.ok === null && !file.endsWith('.html')) {
        out(`skip transpile ${file}: ${result.reason}`)
      }
    }
  }

  const failed = results.filter(r => !r.ok).length
  out(`${results.length - failed}/${results.length} patches resolve against ${appDir}${transpileOk ? '' : '; transpile FAILED'}`)
  out(`app↔engine contract baked into this build: ${readDesktopContract()} (${COMPAT_FILE}, P13)`)
  out(`app version (extraMetadata.version, from pyproject.toml): ${janitorAppVersion()}`)

  let configOk = true

  try {
    const config = janitorBuilderConfig(appDir)
    out(`builder config: ${config.productName} (${config.appId}); ${describeTargets(config)}`)
  } catch (error) {
    configOk = false
    out(`FAIL builder config (${BUILDER_CONFIG} + electron-builder.janitor.json): ${error.message}`)
  }

  return ok && transpileOk && configOk
}

const targetNames = targets =>
  (Array.isArray(targets) ? targets : [targets])
    .map(t => (typeof t === 'string' ? t : `${t.target}${t.arch ? ` ${[t.arch].flat().join('+')}` : ''}`))
    .join(', ')

/** "linux AppImage; mac dmg arm64; win nsis x64" */
export function describeTargets(config) {
  return ['linux', 'mac', 'win'].map(platform => `${platform} ${targetNames(config[platform]?.target ?? [])}`).join('; ')
}

/** The merged config as JSON; the functions upstream keeps (mac.sign, …) are named, not dropped. */
export function printableConfig(config) {
  return JSON.stringify(config, (key, value) => (typeof value === 'function' ? `[function ${value.name || key}]` : value), 2)
}

// ---- packaging ------------------------------------------------------------------

const PLATFORM_FLAGS = new Map([
  ['--linux', 'linux'], ['-l', 'linux'],
  ['--mac', 'darwin'], ['--macos', 'darwin'], ['-m', 'darwin'], ['-o', 'darwin'],
  ['--win', 'win32'], ['--windows', 'win32'], ['-w', 'win32']
])
const ARCH_FLAGS = ['--x64', '--arm64', '--ia32', '--armv7l', '--universal']
const FORMATS = ['AppImage', 'deb', 'rpm', 'dmg', 'zip', 'msix', 'nsis', 'appx', 'pkg', 'mas', 'snap', 'tar.gz', '7z']

// D4/D4b: what a Janitor release packages on each system, and for which CPUs.
export const RELEASE_TARGETS = {
  linux: { formats: ['AppImage'], arch: ['x64'] },
  darwin: { formats: ['dmg'], arch: ['arm64'] },
  win32: { formats: ['nsis'], arch: ['x64'] }
}

// Upstream build switches Janitor does not ship: each one changes identity,
// payload or release manifests behind the merged config's back.
export const REFUSED_ENV = ['HERMES_DESKTOP_VARIANT', 'HERMES_PAYLOAD_TAG', 'HERMES_BUILD_COMMIT', 'HERMES_CHANNEL_BUILD']

/**
 * Turn build.mjs arguments into one packaging run. Pure.
 * Returns { platform, install, skipBuild, builderArgs, route }: route
 * 'prepared' is upstream's run-electron-builder.mjs, 'nsis' the direct
 * electron-builder call (Windows).
 */
export function packagingPlan(argv, hostPlatform = process.platform) {
  const own = new Set(['--install', '--skip-build'])
  const builderArgs = argv.filter(arg => !own.has(arg))
  const platforms = [...new Set(builderArgs.filter(arg => PLATFORM_FLAGS.has(arg)).map(arg => PLATFORM_FLAGS.get(arg)))]

  if (platforms.length > 1) throw new Error('one platform per build (--linux, --mac or --win)')

  const platform = platforms[0] ?? hostPlatform
  const release = RELEASE_TARGETS[platform]

  if (!release) throw new Error(`Janitor Desktop is not built for ${platform}`)

  const formats = builderArgs.filter(arg => FORMATS.includes(arg))
  const arches = builderArgs.filter(arg => ARCH_FLAGS.includes(arg))
  const wrong = formats.filter(format => !release.formats.includes(format))

  if (wrong.length) throw new Error(`${platform}: Janitor packages ${release.formats.join(', ')}, not ${wrong.join(', ')} (D4)`)

  const wrongArch = arches.filter(arch => !release.arch.includes(arch.slice(2)))

  if (wrongArch.length) throw new Error(`${platform}: Janitor packages ${release.arch.join(', ')} only, not ${wrongArch.join(', ')} (D4)`)

  if (!platforms.length) builderArgs.unshift([...PLATFORM_FLAGS].find(([, p]) => p === platform)[0])
  // --dir: an unpacked app, no package (upstream's runner admits it as is).
  if (!formats.length && !builderArgs.includes('--dir')) builderArgs.push(...release.formats)
  if (!arches.length) builderArgs.push(`--${release.arch[0]}`)

  return {
    platform,
    install: argv.includes('--install'),
    skipBuild: argv.includes('--skip-build'),
    builderArgs,
    route: platform === 'win32' ? 'nsis' : 'prepared'
  }
}

/** The environment of every build step: Janitor's version for the stamp; refused upstream switches. */
export function buildEnv(env = process.env, version = janitorAppVersion()) {
  const set = REFUSED_ENV.filter(name => env[name])

  if (set.length) throw new Error(`unset ${set.join(', ')}: Janitor builds only upstream's default desktop variant`)

  return { ...env, HERMES_PAYLOAD_VERSION: version }
}

const node = (script, args, options) => runAsync(process.execPath, [script, ...args], options)

/**
 * Windows NSIS (D4b). Upstream's prepared packaging refuses the format, so this
 * stages the native modules the way run-electron-builder.mjs does and calls
 * electron-builder itself, which fetches its Electron and NSIS toolsets.
 */
// afterSign of the Windows NSIS build: Janitor.exe's CompanyName after electron-builder's own
// resource edit (see win-exe-company.mjs). Windows-only: upstream's afterSign is macOS notarization.
export const WIN_AFTER_SIGN = path.join(OVERLAY_DIR, 'scripts', 'win-exe-company.mjs')

/** electron-builder's arguments for the NSIS route: `--publish never` once, Janitor's afterSign. */
export function nsisBuilderArgs(builderArgs) {
  // `--publish never` once: electron-builder reads a repeated flag as a list.
  const args = builderArgs.filter((arg, i) => !['--publish', '-p'].includes(arg) && !['--publish', '-p'].includes(builderArgs[i - 1]))

  return [...args, '--config', BUILDER_CONFIG, `-c.afterSign=${WIN_AFTER_SIGN}`, '--publish', 'never']
}

async function packageNsis(builderArgs, env) {
  const desktop = path.join(APP_DIR, 'scripts')
  const { builderNodeOptions } = await import(pathToFileURL(path.join(desktop, 'run-electron-builder.mjs')).href)
  // electron-builder 27 does not export ./package.json: upstream's lookup walks up from its entry.
  const { pinnedPackageRoot } = await import(pathToFileURL(path.join(desktop, 'prepare-packaging-tools.mjs')).href)
  const native = path.join(APP_DIR, 'build', 'native-deps-win32-x64')
  const builderRoot = pinnedPackageRoot(REPO_ROOT, 'electron-builder')
  const cli = path.join(builderRoot, readJson(path.join(builderRoot, 'package.json')).bin['electron-builder'])

  await node(path.join(desktop, 'stage-native-deps.mjs'), ['--source', REPO_ROOT, '--out', native, '--platform', 'win32', '--arch', 'x64'], { env })
  await runAsync(
    process.execPath,
    ['--import', pathToFileURL(path.join(desktop, 'patch-electron-builder-copy.mjs')).href, cli, ...nsisBuilderArgs(builderArgs)],
    { env: { ...env, NODE_OPTIONS: builderNodeOptions(env.NODE_OPTIONS ?? ''), HERMES_PREPARED_NATIVE_DEPS: native } }
  )
}

/**
 * Upstream's own typecheck (apps/desktop/scripts/typecheck.mjs: renderer, main,
 * e2e and builder config) over the PATCHED tree, inside the same journaled
 * transaction as a build, then restore. --check only transpiles each patched
 * file on its own; this proves the patches still type-check against the code
 * around them. Needs the workspace install (`pnpm install --frozen-lockfile`
 * at the repo root, or a previous `--install`).
 */
export function runTypecheck({ appDir = APP_DIR, overlayDir = OVERLAY_DIR, log = () => {}, runStep = runAsync } = {}) {
  const script = path.join(appDir, 'scripts', 'typecheck.mjs')

  if (!fs.existsSync(script)) throw new Error(`${script} not found: upstream moved its typecheck; update runTypecheck`)
  if (!fs.existsSync(path.join(appDir, 'node_modules'))) {
    throw new Error('--typecheck needs the workspace install: run `pnpm install --frozen-lockfile` at the repo root first')
  }

  return withOverlay(() => runStep(process.execPath, [script], { cwd: appDir }), {
    appDir,
    overlayDir,
    patches: allPatches(appDir),
    builderOverrides: janitorBuilderOverrides(),
    log
  }).then(
    () => {
      log('typecheck of the patched tree: 0 errors')

      return 0
    },
    error => {
      log(`typecheck of the patched tree failed (${error.message})`)

      return 1
    }
  )
}

async function main(argv) {
  const log = message => console.log(`[janitor-desktop] ${message}`)

  if (argv.includes('--check')) {
    return runCheck() ? 0 : 1
  }

  if (argv.includes('--typecheck')) {
    return runTypecheck({ log })
  }

  if (argv.includes('--print-config')) {
    console.log(printableConfig(janitorBuilderConfig()))

    return 0
  }

  if (argv.includes('--force-unlock')) {
    if (!forceUnlock(APP_DIR, { log })) log('no build lock to remove')
    if (!argv.includes('--restore')) return 0
  }

  if (argv.includes('--restore')) {
    const restored = restoreInterrupted(APP_DIR, { force: argv.includes('--force'), log })
    log(restored ? `restored ${restored.length} file(s)` : 'no interrupted build to restore')

    return 0
  }

  const plan = packagingPlan(argv)
  const env = buildEnv()

  log(`app↔engine contract baked into this build: ${readDesktopContract()} (${COMPAT_FILE})`)
  log(`app version: ${env.HERMES_PAYLOAD_VERSION} (pyproject.toml)`)
  log(`packaging: ${plan.builderArgs.join(' ')} (${plan.route})`)

  if (plan.install) await runAsync('pnpm', ['install', '--frozen-lockfile'], { cwd: REPO_ROOT, env })

  // Since Electron 42 `pnpm install` leaves node_modules/electron/dist empty and
  // upstream's packaging refuses a lazy download; this explicit step unpacks the
  // lock-pinned binary (a no-op when it is already there), as `just electron-runtime` does.
  await node(path.join(REPO_ROOT, 'scripts', 'build', 'electron-runtime.mjs'), ['--source', REPO_ROOT], { cwd: REPO_ROOT, env })

  await withOverlay(
    async () => {
      if (!plan.skipBuild) await runAsync('pnpm', ['run', 'build'], { env })

      if (plan.route === 'nsis') await packageNsis(plan.builderArgs, env)
      else await node(path.join(APP_DIR, 'scripts', 'run-electron-builder.mjs'), plan.builderArgs, { env })
    },
    { patches: allPatches(), builderOverrides: janitorBuilderOverrides(), log }
  )

  return 0
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    process.exitCode = await main(process.argv.slice(2))
  } catch (error) {
    console.error(`[janitor-desktop] ${error.message}`)
    process.exit(1)
  }
}
