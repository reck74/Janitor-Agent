// Windows / macOS packaging (F6-02 icons, F6-03 builder config, F6-04 P20
// patches). Behaviour over the merged config, the overlay transaction and the
// patched functions run in a sandbox; read-only on apps/desktop.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import module from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import vm from 'node:vm'

import { EXE_IDENTITY, MENU_ROLE_LABELS, janitorAppId, platformPatches } from '../brand/platforms.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR, FORK_ONLY_TARGETS, OVERLAY_DIR, OVERLAY_FILES, applyOverlay, janitorBuilderConfig, readJson, upstreamBuilderConfig } from './build.mjs'
import { checkPatches, computePatchedFiles } from './patch-engine.mjs'

const upstream = () => upstreamBuilderConfig()

/**
 * A module of the electron-builder apps/desktop pins (package.json
 * devDependencies), or null: a stale or hoisted install of another version
 * would validate against the wrong schema.
 */
function pinnedBuilderModule(name, subpath) {
  const require = module.createRequire(path.join(APP_DIR, 'package.json'))
  const pinned = readJson(path.join(APP_DIR, 'package.json')).devDependencies['electron-builder']
  let builderPkg

  try {
    builderPkg = require.resolve('electron-builder/package.json')
  } catch {
    return { skip: `electron-builder ${pinned} not installed (pnpm install --frozen-lockfile)` }
  }

  const installed = readJson(builderPkg).version

  if (installed !== pinned) return { skip: `electron-builder ${installed} installed, apps/desktop pins ${pinned}` }

  // electron-builder 26 ships out/, 27 dist/ (prepare-packaging-tools.mjs loads dist/).
  const lib = module.createRequire(builderPkg)
  const tried = []

  for (const dir of ['dist', 'out']) {
    const id = subpath ? `${name}/${dir}/${subpath}` : name

    try {
      return { module: lib(id) }
    } catch (error) {
      tried.push(`${id}: ${error.code ?? error.message}`)
    }
  }

  throw new Error(`electron-builder ${pinned} is installed but ${tried.join('; ')}`)
}
const overlaySourceFor = target => OVERLAY_FILES.find(([, t]) => t === target)?.[0]

let patchedCache
const patched = file => {
  patchedCache ??= computePatchedFiles(APP_DIR, allPatches())

  return patchedCache.get(file).toString('utf8')
}

// A top-level `function name(` … `\n}\n` of a patched source, types stripped.
function topLevelFunction(source, name) {
  const start = source.indexOf(`\nfunction ${name}(`)

  assert.ok(start >= 0, `${name} not found`)

  const end = source.indexOf('\n}\n', start)

  return module.stripTypeScriptTypes(source.slice(start, end + 3))
}

// ---- F6-02 icons --------------------------------------------------------------

function icoEntries(buffer) {
  assert.equal(buffer.readUInt16LE(0), 0, 'ICO reserved')
  assert.equal(buffer.readUInt16LE(2), 1, 'ICO type must be icon')

  const entries = []

  for (let i = 0; i < buffer.readUInt16LE(4); i += 1) {
    const at = 6 + i * 16
    const size = buffer.readUInt32LE(at + 8)
    const offset = buffer.readUInt32LE(at + 12)

    assert.ok(offset + size <= buffer.length, `ICO entry ${i} out of bounds`)
    entries.push({ width: buffer[at] || 256, height: buffer[at + 1] || 256 })
  }

  return entries
}

function icnsChunks(buffer) {
  assert.equal(buffer.toString('latin1', 0, 4), 'icns')
  assert.equal(buffer.readUInt32BE(4), buffer.length, 'icns length header')

  const chunks = []

  for (let at = 8; at < buffer.length; ) {
    const length = buffer.readUInt32BE(at + 4)

    assert.ok(length >= 8 && at + length <= buffer.length, `bad icns chunk at ${at}`)
    chunks.push(buffer.toString('latin1', at, at + 4))
    at += length
  }

  return chunks
}

test('F6-02: the Windows icon is a valid .ico with every size up to 256 px', () => {
  const entries = icoEntries(fs.readFileSync(path.join(OVERLAY_DIR, 'assets/janitor-icon.ico')))
  const sizes = entries.map(e => e.width).sort((a, b) => a - b)

  assert.deepEqual(sizes, [16, 32, 48, 64, 128, 256])
  assert.ok(entries.every(e => e.width === e.height))
})

test('F6-02: the macOS icon is a valid .icns with a 1024 px (512@2x) image', () => {
  const chunks = icnsChunks(fs.readFileSync(path.join(OVERLAY_DIR, 'assets/janitor-icon.icns')))

  assert.ok(chunks.includes('ic10'), chunks.join(','))
  assert.ok(chunks.includes('ic09') || chunks.includes('ic14'), chunks.join(','))
})

test('F6-02: during a build assets/icon.ico is Janitor\'s and restore puts upstream\'s back; the .icns is fork-only', () => {
  assert.ok(fs.existsSync(path.join(APP_DIR, 'assets/icon.ico')), 'upstream ships assets/icon.ico')
  assert.equal(FORK_ONLY_TARGETS.has('assets/icon.ico'), false)
  assert.equal(FORK_ONLY_TARGETS.has('assets/janitor-icon.icns'), true)

  const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-icons-app-'))

  try {
    for (const [, target] of OVERLAY_FILES) {
      fs.mkdirSync(path.dirname(path.join(appDir, target)), { recursive: true })
      if (!FORK_ONLY_TARGETS.has(target)) fs.copyFileSync(path.join(APP_DIR, target), path.join(appDir, target))
    }

    const restore = applyOverlay(appDir)

    assert.deepEqual(fs.readFileSync(path.join(appDir, 'assets/icon.ico')), fs.readFileSync(path.join(OVERLAY_DIR, 'assets/janitor-icon.ico')))
    assert.deepEqual(fs.readFileSync(path.join(appDir, 'assets/janitor-icon.icns')), fs.readFileSync(path.join(OVERLAY_DIR, 'assets/janitor-icon.icns')))
    // after-pack.mjs copies assets/icon.icns into every macOS bundle (restoreLegacyMacIcon).
    assert.deepEqual(fs.readFileSync(path.join(appDir, 'assets/icon.icns')), fs.readFileSync(path.join(OVERLAY_DIR, 'assets/janitor-icon.icns')))

    restore()

    assert.deepEqual(fs.readFileSync(path.join(appDir, 'assets/icon.ico')), fs.readFileSync(path.join(APP_DIR, 'assets/icon.ico')))
    assert.deepEqual(fs.readFileSync(path.join(appDir, 'assets/icon.icns')), fs.readFileSync(path.join(APP_DIR, 'assets/icon.icns')))
    assert.equal(fs.existsSync(path.join(appDir, 'assets/janitor-icon.icns')), false)
  } finally {
    fs.rmSync(appDir, { recursive: true, force: true })
  }
})

// ---- F6-03 electron-builder ---------------------------------------------------

test('F6-03: every platform icon is a file the overlay writes, in the format that platform needs', () => {
  const merged = janitorBuilderConfig()

  for (const [platform, ext] of [['mac', '.icns'], ['win', '.ico'], ['linux', '.png']]) {
    const icon = merged[platform].icon

    assert.equal(path.extname(icon), ext, platform)
    assert.ok(overlaySourceFor(icon), `${platform}.icon ${icon} is not written by the overlay`)
  }

  // The .exe stamp (set-exe-identity.mjs) and resources/icon.ico read assets/icon.ico.
  assert.equal(merged.win.icon, 'assets/icon.ico')
  assert.ok(merged.extraResources.some(r => r.from === 'assets/icon.ico'))
})

test('F6-03: macOS is an ad-hoc signed Apple Silicon dmg whose hardened runtime keeps library validation off', () => {
  const merged = janitorBuilderConfig()
  const base = upstream()

  // "-" signs ad hoc; null would skip signing and arm64 would refuse the app as damaged.
  assert.equal(merged.mac.identity, '-')
  // D4: Apple Silicon only; Janitor updates itself, so no zip for electron-updater.
  assert.deepEqual(merged.mac.target, [{ target: 'dmg', arch: ['arm64'] }])
  // upstream's signer carries the hardened runtime and electron/entitlements.mac.plist.
  assert.equal(merged.mac.sign.toString(), base.mac.sign.toString())
  assert.equal(merged.afterSign, base.afterSign, 'notarize.mjs stays; it skips itself without Apple credentials')
  assert.match(fs.readFileSync(path.join(APP_DIR, 'electron-builder.config.cjs'), 'utf8'), /entitlements: path\.join\(__dirname, 'electron\/entitlements\.mac\.plist'\)/)

  // An ad-hoc signature has no Team ID: under the hardened runtime Electron's
  // frameworks only load with library validation disabled.
  const entitlements = fs.readFileSync(path.join(APP_DIR, 'electron/entitlements.mac.plist'), 'utf8')

  assert.match(entitlements, /<key>com\.apple\.security\.cs\.disable-library-validation<\/key>\s*<true\/>/)
  assert.doesNotMatch(merged.dmg.title, /Hermes/)
  // The volume icon and the background art are upstream's brand: Janitor's icon, no background.
  assert.equal(merged.dmg.icon, 'assets/janitor-icon.icns')
  assert.equal(merged.dmg.background, null)
})

test('F6-03: every permission prompt macOS shows is Janitor\'s, in Spanish', () => {
  const info = janitorBuilderConfig().mac.extendInfo
  const prompts = Object.keys(upstream().mac.extendInfo).filter(key => /^NS\w+UsageDescription$/.test(key))

  assert.ok(prompts.length > 0)

  for (const key of prompts) {
    assert.match(info[key], /^Janitor /, key)
    assert.doesNotMatch(info[key], /Hermes|\b(uses|needs|when|the|your)\b/, key)
  }

  for (const [key, value] of Object.entries(info)) {
    assert.doesNotMatch(String(value), /Hermes/, key)
  }
})

test('F6-03: Windows is a per-user, assisted NSIS installer for x64 only, in Spanish', t => {
  const merged = janitorBuilderConfig()

  assert.deepEqual(merged.win.target, [{ target: 'nsis', arch: ['x64'] }])
  assert.equal(merged.win.executableName, 'Janitor')
  // The exe is stamped by rcedit in afterExtract (set-exe-identity.mjs); with
  // this on, electron-builder would also fetch winCodeSign to sign it.
  assert.equal(merged.win.signAndEditExecutable, false)
  assert.equal(merged.afterExtract, upstream().afterExtract)
  assert.equal(merged.nsis.oneClick, false)
  assert.equal(merged.nsis.perMachine, false)
  assert.deepEqual(merged.nsis.installerLanguages, ['es_ES'])
  assert.equal(merged.nsis.shortcutName, 'Janitor')
  assert.equal(merged.nsis.uninstallDisplayName, 'Janitor')
  assert.equal(merged.publish, null, 'no electron-updater feed: the app updates itself (P22)')

  const { module: langs, skip } = pinnedBuilderModule('app-builder-lib', 'util/langs')

  if (skip) return t.skip(skip)

  // The version-info language must be the LCID of the one installer language.
  assert.equal(Number(merged.nsis.language), langs.lcid[merged.nsis.installerLanguages[0]])
})

test('F6-03: the merged config passes electron-builder\'s own schema validation', async t => {
  const config = pinnedBuilderModule('app-builder-lib', 'util/config/config')
  const util = pinnedBuilderModule('builder-util')

  if (config.skip || util.skip) return t.skip(config.skip ?? util.skip)

  const { validateConfiguration } = config.module
  const { DebugLogger } = util.module

  await validateConfiguration(janitorBuilderConfig(), new DebugLogger(false))
  await assert.rejects(validateConfiguration({ ...janitorBuilderConfig(), nsis: { notAnOption: true } }, new DebugLogger(false)))
})

// ---- F6-04 P20 ----------------------------------------------------------------

test('F6-04: every P20 patch resolves with its count and writes no Hermes', () => {
  const patches = platformPatches()
  const { results } = checkPatches(APP_DIR, patches)

  assert.deepEqual(results.filter(r => !r.ok), [])

  for (const patch of patches) {
    assert.doesNotMatch(patch.replace, /Hermes|Nous Research|nousresearch/, patch.id)
  }
})

function resolveHomeWith({ isWindows, env = {}, userDataOverride = null }) {
  const context = {
    path: path.posix,
    process: { env },
    IS_WINDOWS: isWindows,
    USER_DATA_OVERRIDE: userDataOverride,
    app: { getPath: name => (name === 'home' ? '/users/ana' : assert.fail(name)) },
    normalizeHermesHomeRoot: value => `normalized:${value}`,
    readWindowsUserEnvVar: () => 'C:\\Users\\ana\\AppData\\Local\\hermes',
    directoryExists: () => true
  }

  return vm.runInNewContext(`${topLevelFunction(patched('electron/main.ts'), 'resolveHermesHome')}\nresolveHermesHome()`, context)
}

test('F6-04a: the app home is ~/.janitor on Windows too, whatever upstream Hermes left behind', () => {
  // Registry HERMES_HOME and an existing %LOCALAPPDATA%\hermes or ~/.hermes are upstream's.
  assert.equal(resolveHomeWith({ isWindows: true, env: { LOCALAPPDATA: 'C:\\Users\\ana\\AppData\\Local' } }), '/users/ana/.janitor')
  assert.equal(resolveHomeWith({ isWindows: false }), '/users/ana/.janitor')
  // Overrides checked before the platform default are untouched.
  assert.equal(resolveHomeWith({ isWindows: true, userDataOverride: '/tmp/fresh' }), '/tmp/fresh/hermes-home')
  assert.equal(resolveHomeWith({ isWindows: true, env: { HERMES_HOME: '/x' } }), 'normalized:/x')
})

test('F6-04b: the Windows AppUserModelID is the builder appId (Start Menu shortcut, notifications)', () => {
  const source = patched('electron/main.ts')
  const line = source.split('\n').find(l => l.includes('app.setAppUserModelId('))
  const ids = []

  vm.runInNewContext(line, { app: { setAppUserModelId: id => ids.push(id) } })

  assert.deepEqual(ids, [janitorBuilderConfig().appId])
  assert.equal(janitorAppId(), janitorBuilderConfig().appId)
})

test('F6-04c: the exe stamp writes Janitor\'s identity and the Janitor icon', async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-exe-identity-'))

  try {
    fs.mkdirSync(path.join(root, 'scripts'))
    fs.mkdirSync(path.join(root, 'assets'))
    fs.mkdirSync(path.join(root, 'node_modules', 'rcedit'), { recursive: true })
    fs.writeFileSync(path.join(root, 'scripts', 'set-exe-identity.mjs'), patched('scripts/set-exe-identity.mjs'))
    fs.copyFileSync(path.join(APP_DIR, 'scripts', 'utils.mjs'), path.join(root, 'scripts', 'utils.mjs'))
    fs.writeFileSync(path.join(root, 'node_modules', 'rcedit', 'package.json'), '{"name":"rcedit","type":"module","exports":"./index.js"}')
    fs.writeFileSync(path.join(root, 'node_modules', 'rcedit', 'index.js'), 'export const rcedit = () => { throw new Error("stub") }\n')
    fs.copyFileSync(path.join(OVERLAY_DIR, 'assets', 'janitor-icon.ico'), path.join(root, 'assets', 'icon.ico'))
    fs.writeFileSync(path.join(root, 'Janitor.exe'), '')

    const { stampExeIdentity } = await import(pathToFileURL(path.join(root, 'scripts', 'set-exe-identity.mjs')).href)
    const calls = []

    await stampExeIdentity(path.join(root, 'Janitor.exe'), root, { rcedit: async (exe, options) => calls.push(options) })

    assert.equal(calls.length, 1)

    const [options] = calls

    assert.deepEqual(fs.readFileSync(options.icon), fs.readFileSync(path.join(OVERLAY_DIR, 'assets', 'janitor-icon.ico')))

    for (const [key, value] of Object.entries(EXE_IDENTITY)) {
      assert.equal(options['version-string'][key], value, key)
    }

    assert.doesNotMatch(JSON.stringify([options['version-string'].ProductName, options['version-string'].FileDescription, options['version-string'].CompanyName]), /Hermes|Nous/)
  } finally {
    fs.rmSync(root, { recursive: true, force: true })
  }
})

function buildMenu(isMac) {
  const noop = () => {}
  const context = {
    IS_MAC: isMac,
    APP_NAME: 'Janitor',
    process: { platform: isMac ? 'darwin' : 'linux' },
    Menu: { buildFromTemplate: template => template },
    mainWindow: null,
    DEFAULT_ZOOM_LEVEL: 0,
    ZOOM_STEP: 0.5,
    sendOpenUpdatesRequested: noop,
    showAboutPanelFresh: noop,
    createInstanceWindow: noop,
    sendOpenFolderRequested: noop,
    sendClosePreviewRequested: noop,
    sendPreviewNavCommand: noop,
    toggleDevTools: noop,
    setAndPersistZoomLevel: noop
  }

  return vm.runInNewContext(`${topLevelFunction(patched('electron/main.ts'), 'buildApplicationMenu')}\nbuildApplicationMenu()`, context)
}

function menuItems(template) {
  return template.flatMap(item => [item, ...(Array.isArray(item.submenu) ? menuItems(item.submenu) : [])])
}

test('F6-04e: every item of the application menu has a Spanish label, role items included', () => {
  for (const isMac of [true, false]) {
    const items = menuItems(buildMenu(isMac)).filter(item => item.type !== 'separator')

    for (const item of items) {
      assert.equal(typeof item.label, 'string', `${isMac ? 'mac' : 'other'}: ${JSON.stringify(item)} has no label`)
      assert.doesNotMatch(item.label, /Hermes|^(Quit|Hide|Undo|Redo|Cut|Copy|Paste|Delete|Select All|Minimize|Close|Zoom In|Services)\b/)
    }

    assert.ok(items.some(item => item.role === 'quit' && item.label === 'Salir de Janitor'))
  }

  const mac = menuItems(buildMenu(true))

  assert.ok(mac.some(item => item.role === 'hide' && item.label === 'Ocultar Janitor'))
  assert.equal(new Set(MENU_ROLE_LABELS.map(([role]) => role)).size, MENU_ROLE_LABELS.length)
})

// F6-04 git home: scripts/install.ps1 puts PortableGit in <home>\git. The patched
// main.ts wrapper runs over the patched find-git-bash.ts, on a simulated disk.
const WIN_HOME = 'C:\\Users\\ana\\.janitor'
const WIN_ENV = { LOCALAPPDATA: 'C:\\Users\\ana\\AppData\\Local', ProgramFiles: 'C:\\Program Files' }

function patchedFindGitBash() {
  const source = patched('electron/find-git-bash.ts')
  const start = source.indexOf('\nexport function findGitBash(')

  assert.ok(start >= 0, 'findGitBash not found')

  const body = source.slice(start, source.indexOf('\n}\n', start) + 3).replace('\nexport function', '\nfunction')

  return vm.runInNewContext(`${module.stripTypeScriptTypes(body)}\nfindGitBash`, { path })
}

function gitBashWith(existing, env = WIN_ENV) {
  const context = {
    _findGitBash: patchedFindGitBash(),
    HERMES_HOME: WIN_HOME,
    IS_WINDOWS: true,
    process: { env },
    fileExists: file => existing.includes(file),
    findOnPath: () => null
  }

  return vm.runInNewContext(`${topLevelFunction(patched('electron/main.ts'), 'findGitBash')}\nfindGitBash()`, context)
}

test('F6-04 git home: the app finds Git Bash in the Janitor home before upstream\'s location', () => {
  const portable = `${WIN_HOME}\\git\\bin\\bash.exe`
  const minGit = `${WIN_HOME}\\git\\usr\\bin\\bash.exe`
  const upstream = 'C:\\Users\\ana\\AppData\\Local\\hermes\\git\\bin\\bash.exe'

  assert.equal(gitBashWith([portable]), portable)
  assert.equal(gitBashWith([minGit]), minGit)
  assert.equal(gitBashWith([upstream, portable]), portable)
  // Upstream candidates and the env override stay.
  assert.equal(gitBashWith([upstream]), upstream)
  assert.equal(gitBashWith(['C:\\Program Files\\Git\\bin\\bash.exe']), 'C:\\Program Files\\Git\\bin\\bash.exe')
  assert.equal(gitBashWith([portable, 'D:\\git\\bash.exe'], { ...WIN_ENV, HERMES_GIT_BASH_PATH: 'D:\\git\\bash.exe' }), 'D:\\git\\bash.exe')
  assert.equal(gitBashWith([]), null)
})

function gitBinaryWith(existing) {
  const context = {
    _gitBinaryCache: null,
    path: path.win32,
    HERMES_HOME: WIN_HOME,
    IS_WINDOWS: true,
    process: { env: WIN_ENV },
    fileExists: file => existing.includes(file),
    findOnPath: () => null
  }

  return vm.runInNewContext(`${topLevelFunction(patched('electron/main.ts'), 'resolveGitBinary')}\nresolveGitBinary()`, context)
}

test('F6-04 git home: update checks use git.exe from the Janitor home before upstream\'s location', () => {
  const portable = `${WIN_HOME}\\git\\cmd\\git.exe`
  const upstream = 'C:\\Users\\ana\\AppData\\Local\\hermes\\git\\cmd\\git.exe'

  assert.equal(gitBinaryWith([portable]), portable)
  assert.equal(gitBinaryWith([`${WIN_HOME}\\git\\bin\\git.exe`]), `${WIN_HOME}\\git\\bin\\git.exe`)
  assert.equal(gitBinaryWith([upstream, portable]), portable)
  assert.equal(gitBinaryWith([upstream]), upstream)
  assert.equal(gitBinaryWith([]), 'git')
})
