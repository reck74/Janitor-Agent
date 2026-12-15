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
import { checkPatches, planPatches } from './patch-engine.mjs'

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

  // electron-builder 27 does not export ./package.json: walk up from its entry.
  try {
    builderPkg = path.dirname(require.resolve('electron-builder'))
  } catch {
    return { skip: `electron-builder ${pinned} not installed (pnpm install --frozen-lockfile)` }
  }

  while (!fs.existsSync(path.join(builderPkg, 'package.json'))) builderPkg = path.dirname(builderPkg)
  builderPkg = path.join(builderPkg, 'package.json')

  const installed = readJson(builderPkg).version

  if (installed !== pinned) return { skip: `electron-builder ${installed} installed, apps/desktop pins ${pinned}` }

  // electron-builder 26 ships out/, 27 dist/ (prepare-packaging-tools.mjs loads dist/).
  // 27 exports only its entry points, so an internal module is loaded by file.
  const lib = module.createRequire(builderPkg)
  const tried = []

  if (!subpath) return { module: lib(name) }

  let root = path.dirname(lib.resolve(name))

  while (!fs.existsSync(path.join(root, 'package.json'))) root = path.dirname(root)

  for (const dir of ['dist', 'out']) {
    const file = path.join(root, dir, `${subpath}.js`)

    try {
      return { module: lib(file) }
    } catch (error) {
      tried.push(`${name}/${dir}/${subpath}: ${error.code ?? error.message}`)
    }
  }

  throw new Error(`electron-builder ${pinned} is installed but ${tried.join('; ')}`)
}
const overlaySourceFor = target => OVERLAY_FILES.find(([, t]) => t === target)?.[0]

// `file` as the build writes it (upstream's text when nothing patches it):
// every registered patch for that file, in
// allPatches() order. P20 must resolve there; a patch of another group that
// does not resolve yet is left out here and reported by build.mjs --check and
// brand.test.mjs.
const P20_IDS = new Set(platformPatches().map(p => p.id))
const patchedCache = new Map()
const patched = file => {
  if (!patchedCache.has(file)) {
    const { files, results } = planPatches(APP_DIR, allPatches().filter(p => p.file === file))

    assert.deepEqual(results.filter(r => P20_IDS.has(r.id) && !r.ok), [], `${file}: P20 patches do not resolve`)
    patchedCache.set(file, files.get(file)?.patched ?? fs.readFileSync(path.join(APP_DIR, file), 'utf8'))
  }

  return patchedCache.get(file)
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
  // electron-builder 27 reads the identity only from a `sign` options object: with
  // upstream's signer function (mac.sign = createMacSigner) and no certificate it
  // finds no identity and leaves the app unsigned. So Janitor's mac.sign is the
  // options object, with the hardened runtime and upstream's entitlement files.
  assert.equal(merged.mac.identity, undefined, 'electron-builder 27 rejects mac.identity')
  assert.equal(merged.mac.sign.identity, '-')
  assert.equal(merged.mac.sign.hardenedRuntime, true)
  assert.equal(typeof base.mac.sign, 'function', 'upstream still signs with its own function')

  for (const key of ['entitlements', 'entitlementsInherit']) {
    assert.ok(fs.existsSync(path.join(APP_DIR, merged.mac.sign[key])), `${key}: ${merged.mac.sign[key]}`)
  }

  // D4: Apple Silicon only; Janitor updates itself, so no zip for electron-updater.
  assert.deepEqual(merged.mac.target, [{ target: 'dmg', arch: ['arm64'] }])
  assert.equal(merged.afterSign, base.afterSign, 'notarize.mjs stays; it skips itself without Apple credentials')
  assert.match(fs.readFileSync(path.join(APP_DIR, 'electron-builder.config.cjs'), 'utf8'), /entitlements: path\.join\(__dirname, 'electron\/entitlements\.mac\.plist'\)/)

  // An ad-hoc signature has no Team ID: under the hardened runtime Electron's
  // frameworks only load with library validation disabled.
  const entitlements = fs.readFileSync(path.join(APP_DIR, merged.mac.sign.entitlements), 'utf8')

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
  // The exe is stamped by rcedit in afterExtract (set-exe-identity.mjs) and is not
  // signed. electron-builder 27 dropped signAndEditExecutable (it rejects the key):
  // `sign: false` turns signing off; its own resource editing always runs now.
  assert.equal(merged.win.signAndEditExecutable, undefined, 'electron-builder 27 rejects win.signAndEditExecutable')
  assert.equal(merged.win.sign, false)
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

// The patched electron/data-paths.mjs, the one home resolver every caller uses since v1.0.
let dataPathsModule
async function dataPaths() {
  if (!dataPathsModule) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-data-paths-'))

    try {
      fs.writeFileSync(path.join(dir, 'data-paths.mjs'), patched('electron/data-paths.mjs'))
      dataPathsModule = await import(pathToFileURL(path.join(dir, 'data-paths.mjs')).href)
    } finally {
      fs.rmSync(dir, { recursive: true, force: true })
    }
  }

  return dataPathsModule
}

test('F6-04a: the app home is ~/.janitor on Windows too, whatever upstream Hermes left behind', async () => {
  const { platformDefaultHermesHome, resolveDesktopHermesHome } = await dataPaths()
  const winHome = 'C:\\Users\\ana'
  const resolveWin = (env = {}) =>
    resolveDesktopHermesHome({
      home: winHome,
      env: { LOCALAPPDATA: `${winHome}\\AppData\\Local`, ...env },
      platform: 'win32',
      // %LOCALAPPDATA%\hermes, ~/.hermes and a registry HERMES_HOME are upstream's.
      directoryExists: () => true,
      readWindowsHome: () => `${winHome}\\AppData\\Local\\hermes`
    })

  assert.equal(resolveWin(), `${winHome}\\.janitor`)
  assert.equal(
    resolveDesktopHermesHome({ home: winHome, env: {}, platform: 'win32', directoryExists: dir => dir.endsWith('.hermes') }),
    `${winHome}\\.janitor`,
    'no legacy ~/.hermes fallback while ~/.janitor does not exist yet'
  )
  assert.equal(resolveDesktopHermesHome({ home: '/users/ana', env: {}, platform: 'linux' }), '/users/ana/.janitor')
  assert.equal(resolveDesktopHermesHome({ home: '/Users/ana', env: {}, platform: 'darwin' }), '/Users/ana/.janitor')
  // Every caller that asks for the platform default (updater, ssh, fs guard) gets it too.
  assert.equal(platformDefaultHermesHome(winHome, { LOCALAPPDATA: 'D:\\Local' }, 'win32'), `${winHome}\\.janitor`)
  assert.equal(platformDefaultHermesHome('/users/ana', { HERMES_DATA_DIR_SUFFIX: '-canal' }, 'linux'), '/users/ana/.janitor-canal')
  // Overrides checked before the platform default are untouched.
  assert.equal(resolveWin({ HERMES_DESKTOP_USER_DATA_DIR: 'D:\\fresh' }), 'D:\\fresh\\hermes-home')
  // F10-52 (P1-inherited-home): an inherited HERMES_HOME is a Hermes install's and is ignored,
  // unless an explicit sandbox (HERMES_DESKTOP_USER_DATA_DIR) sets it or it names ~/.janitor.
  assert.equal(resolveWin({ HERMES_HOME: 'D:\\x' }), `${winHome}\\.janitor`)
  assert.equal(resolveWin({ HERMES_HOME: 'D:\\x', HERMES_DESKTOP_USER_DATA_DIR: 'D:\\fresh' }), 'D:\\x')
  assert.equal(resolveWin({ HERMES_HOME: `${winHome}\\.JANITOR` }), `${winHome}\\.JANITOR`)
  assert.equal(resolveDesktopHermesHome({ home: '/users/ana', env: { HERMES_HOME: '/users/ana/.janitor/profiles/b' }, platform: 'linux' }), '/users/ana/.janitor')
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

// windowMenuTemplate (electron/window-menu.ts) as the build writes it.
function windowMenuTemplate(isMac) {
  const source = module.stripTypeScriptTypes(patched('electron/window-menu.ts')).replace(/^export \{[^}]*\}\s*$/m, '')

  return vm.runInNewContext(`${source}\nwindowMenuTemplate(${JSON.stringify(isMac)})`, {})
}

function buildMenu(isMac) {
  const noop = () => {}
  const context = {
    windowMenuTemplate,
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

// F6-04 git home: scripts/install.ps1 puts Git in pm's store of the Janitor home,
// <home>\\tools\\git-<version>-<target>. The patched resolveGitBinary (main.ts)
// runs over upstream's windowsGitCandidates (git-binary-candidates.ts) on a
// simulated Windows disk.
const WIN_HOME = 'C:\\Users\\ana\\.janitor'
const WIN_ENV = { LOCALAPPDATA: 'C:\\Users\\ana\\AppData\\Local', ProgramFiles: 'C:\\Program Files' }

function gitCandidatesModule() {
  const source = module
    .stripTypeScriptTypes(patched('electron/git-binary-candidates.ts'))
    .replace(/^import path from 'node:path'$/m, '')
    .replace(/^export /gm, '')

  return vm.runInNewContext(`${source}\n;({ windowsGitCandidates, windowsGitEnv })`, { path: path.win32 })
}

function gitBinaryWith(existing, env = WIN_ENV) {
  const children = dir => {
    const prefix = `${dir}\\`
    const names = existing.filter(file => file.startsWith(prefix)).map(file => file.slice(prefix.length).split('\\')[0])

    if (names.length === 0) throw Object.assign(new Error(`ENOENT ${dir}`), { code: 'ENOENT' })

    return [...new Set(names)]
  }

  const context = {
    ...gitCandidatesModule(),
    _gitBinaryCache: null,
    path: path.win32,
    HERMES_HOME: WIN_HOME,
    IS_WINDOWS: true,
    process: { env, resourcesPath: 'C:\\Program Files\\Janitor\\resources' },
    bundledPayload: () => null,
    fs: { readdirSync: children },
    fileExists: file => existing.includes(file),
    findOnPath: () => null
  }

  return vm.runInNewContext(`${topLevelFunction(patched('electron/main.ts'), 'resolveGitBinary')}\nresolveGitBinary()`, context)
}

test('F6-04 git home: update checks use git.exe from the Janitor pm store before upstream\'s locations', () => {
  const janitor = `${WIN_HOME}\\tools\\git-2.56.1-win32-x64\\cmd\\git.exe`
  const newer = `${WIN_HOME}\\tools\\git-2.57.0-win32-x64\\cmd\\git.exe`
  const upstreamStore = 'C:\\Users\\ana\\AppData\\Local\\hermes\\tools\\git-2.56.1-win32-x64\\cmd\\git.exe'
  const upstreamPortable = 'C:\\Users\\ana\\AppData\\Local\\hermes\\git\\cmd\\git.exe'
  const system = 'C:\\Program Files\\Git\\cmd\\git.exe'

  assert.equal(gitBinaryWith([janitor]), janitor)
  assert.equal(gitBinaryWith([upstreamStore, upstreamPortable, system, janitor]), janitor)
  assert.equal(gitBinaryWith([janitor, newer]), newer, 'newest pm Git first')
  // HERMES_RUNTIME_DIR moves pm's store, as in scripts/install.ps1 (Get-PmStoreRoot).
  const moved = 'D:\\store\\git-2.56.1-win32-x64\\cmd\\git.exe'

  assert.equal(gitBinaryWith([janitor, moved], { ...WIN_ENV, HERMES_RUNTIME_DIR: 'D:\\store' }), moved)
  // Every upstream candidate stays, in its order.
  assert.equal(gitBinaryWith([upstreamStore, upstreamPortable]), upstreamStore)
  assert.equal(gitBinaryWith([system]), system)
  assert.equal(gitBinaryWith([]), 'git')
})
