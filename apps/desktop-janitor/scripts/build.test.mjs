import assert from 'node:assert/strict'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'

import { janitorAppVersion } from '../brand/app-version.mjs'

import {
  APP_DIR,
  BUILDER_CONFIG,
  FORK_ONLY_TARGETS,
  OVERLAY_DIR,
  OVERLAY_FILES,
  RELEASE_TARGETS,
  UPSTREAM_BUILDER_CONFIG,
  applyOverlay,
  asciiCopyright,
  buildEnv,
  builderConfigWrapper,
  describeTargets,
  janitorBuilderConfig,
  janitorBuilderOverrides,
  mergeBuilderConfig,
  nsisBuilderArgs,
  packageAuthor,
  packagingPlan,
  printableConfig,
  readJson,
  upstreamBuilderConfig,
  WIN_AFTER_SIGN
} from './build.mjs'
import { loadResedit, setCompanyName } from './win-exe-company.mjs'
import { EXE_IDENTITY } from '../brand/platforms.mjs'

// The desktop-overlay CI job runs only this file; the brand layer suites
// register their tests on import. A suite that cannot even load (e.g. a
// top-level computePatchedFiles over a patch upstream broke) becomes one
// failing test here instead of taking every other suite down with it.
const SUITES = [
  './patch-engine.test.mjs',
  './brand.test.mjs',
  './first-run.test.mjs',
  './spanish.test.mjs',
  './theme.test.mjs',
  './servicios-plugin.test.mjs',
  './obreros-plugin.test.mjs',
  './tareas-plugin.test.mjs',
  './nous-urls.test.mjs',
  './compat.test.mjs',
  './palette.test.mjs',
  './install-boot.test.mjs',
  './arch-package.test.mjs',
  './platforms.test.mjs',
  './smoke-packaged.test.mjs',
  './app-update.test.mjs',
  './app-update-patches.test.mjs',
  './release-channel.test.mjs',
  './app-version.test.mjs'
]

for (const suite of SUITES) {
  try {
    await import(suite)
  } catch (error) {
    test(`suite ${suite} loads`, () => {
      throw error
    })
  }
}

test('overrides deep-merge into the upstream config without dropping keys', () => {
  const upstream = upstreamBuilderConfig()
  const merged = janitorBuilderConfig()

  for (const key of Object.keys(upstream)) {
    assert.ok(key in merged, `upstream key ${key} lost`)
  }

  assert.equal(merged.productName, 'Janitor')
  assert.equal(merged.electronVersion, upstream.electronVersion)
  assert.deepEqual(merged.files, upstream.files)
  assert.deepEqual(merged.extraResources, upstream.extraResources)
  assert.deepEqual(merged.asar, upstream.asar)

  for (const hook of ['beforeBuild', 'beforePack', 'afterExtract', 'afterPack']) {
    assert.equal(merged[hook], upstream[hook], hook)
  }

  // upstream signs with a function, which under electron-builder 27 finds no
  // identity on a host without certificates and leaves the app unsigned; Janitor
  // replaces it with the options object that signs ad hoc (platforms.test.mjs F6-03).
  assert.equal(typeof upstream.mac.sign, 'function')
  assert.deepEqual(merged.mac.sign, janitorBuilderOverrides().mac.sign)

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
  assert.equal(merged.extraMetadata.name, 'Janitor')
  // Linux: the .desktop file the Arch package installs (packaging/arch/Janitor.desktop).
  assert.equal(merged.extraMetadata.desktopName, 'Janitor.desktop')
  assert.ok(fs.existsSync(path.join(OVERLAY_DIR, 'packaging', 'arch', merged.extraMetadata.desktopName)))
})

test('the package.json inside app.asar points at the fork; the author (upstream attribution) is left as upstream wrote it', () => {
  const pkg = readJson(path.join(APP_DIR, 'package.json'))
  const merged = janitorBuilderConfig()

  // F10-49: electron-builder writes extraMetadata over apps/desktop/package.json into the asar.
  assert.deepEqual(merged.extraMetadata.repository, { type: 'git', url: 'git+https://github.com/reck74/Janitor-Agent.git' })
  assert.equal(merged.extraMetadata.homepage, 'https://github.com/reck74/Janitor-Agent')
  // `author` is upstream's attribution (LICENSE, Nous Research); changing it is the owner's call.
  assert.ok(!('author' in merged.extraMetadata))
  assert.equal(pkg.author, 'Nous Research')
})

test('the packaged identity is Janitor\'s on every platform', () => {
  const merged = janitorBuilderConfig()

  assert.equal(merged.appId, 'ai.janitor.desktop')
  assert.equal(merged.executableName, 'Janitor')
  // upstream names the Windows binary from its own identity (product-identity.cjs).
  assert.equal(merged.win.executableName, 'Janitor')
  assert.equal(merged.mac.extendInfo.CFBundleExecutable, 'Janitor')

  // Nothing the packages show says Hermes or Nous, the URL scheme included
  // (janitor://, P23). Accepted: upstream's MSIX block, which a Janitor build
  // never packages (Windows is NSIS, D4b).
  const offenders = []
  const visit = (value, at) => {
    if (typeof value === 'string' && /hermes|nous/i.test(value)) offenders.push(`${at}=${value}`)
    else if (value && typeof value === 'object') for (const [k, v] of Object.entries(value)) visit(v, `${at}.${k}`)
  }

  for (const [key, value] of Object.entries(merged)) {
    if (key !== 'msix') visit(value, key)
  }

  // Accepted, and only with exactly this value: the copyright names the package author, as
  // electron-builder's default did implicitly (it is written out only to drop the «©» that
  // makensis.cmd cannot take); the holder, like Windows' CompanyName, is the owner's call.
  const accepted = `copyright=${asciiCopyright(packageAuthor())}`
  assert.deepEqual(offenders.filter(entry => entry !== accepted), [])
  assert.deepEqual(merged.protocols, [{ name: 'Protocolo de Janitor', schemes: ['janitor'] }])
})

test('no build publishes through electron-updater: Janitor updates itself (P22)', () => {
  const merged = janitorBuilderConfig()

  assert.equal(merged.publish, null)
  assert.equal(merged.mac.publish, null)
  assert.equal(merged.linux.publish, null)
})

test('D4 targets: Linux AppImage, macOS dmg for Apple Silicon only, Windows NSIS x64', () => {
  const merged = janitorBuilderConfig()

  assert.deepEqual(merged.linux.target, ['AppImage'])
  assert.deepEqual(merged.mac.target, [{ target: 'dmg', arch: ['arm64'] }])
  assert.deepEqual(merged.win.target, [{ target: 'nsis', arch: ['x64'] }])
  assert.equal(describeTargets(merged), 'linux AppImage; mac dmg arm64; win nsis x64')

  for (const [platform, key] of [['linux', 'linux'], ['darwin', 'mac'], ['win32', 'win']]) {
    const targets = merged[key].target.map(t => (typeof t === 'string' ? t : t.target))

    assert.deepEqual(targets, RELEASE_TARGETS[platform].formats, platform)
  }
})

test('the build carries Janitor\'s version from pyproject.toml', () => {
  assert.equal(janitorBuilderConfig().extraMetadata.version, janitorAppVersion())
  assert.equal(janitorBuilderOverrides(OVERLAY_DIR, '9.9.9-janitor.3').extraMetadata.version, '9.9.9-janitor.3')
})

test('arrays are replaced, nested objects merged, null clears', () => {
  const merged = mergeBuilderConfig({ a: { b: 1, c: 2 }, list: [1, 2], gone: { x: 1 } }, { a: { c: 3 }, list: [9], gone: null })

  assert.deepEqual(merged, { a: { b: 1, c: 3 }, list: [9], gone: null })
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

  assert.ok(fs.existsSync(path.join(APP_DIR, BUILDER_CONFIG)), `upstream no longer ships ${BUILDER_CONFIG}`)
  assert.equal(fs.existsSync(path.join(APP_DIR, UPSTREAM_BUILDER_CONFIG)), false, `${UPSTREAM_BUILDER_CONFIG} left in apps/desktop`)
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

test('during a build electron-builder.config.cjs is the Janitor wrapper; restore puts upstream\'s back', t => {
  const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-overlay-builder-'))
  t.after(() => fs.rmSync(appDir, { recursive: true, force: true }))

  for (const [, target] of OVERLAY_FILES) {
    fs.mkdirSync(path.dirname(path.join(appDir, target)), { recursive: true })
    if (!FORK_ONLY_TARGETS.has(target)) fs.writeFileSync(path.join(appDir, target), `upstream:${target}`)
  }

  // A stand-in upstream config: functions, nested objects and arrays, read through
  // a relative require exactly like the real one (./product-identity.cjs …).
  const upstreamSource =
    "'use strict'\nconst id = require('./identity.cjs')\n" +
    'module.exports = { appId: id.appId, productName: id.name, files: ["dist/**"], publish: [{ provider: "github" }],\n' +
    '  mac: { target: ["dmg", "zip"], sign: function sign() {}, extendInfo: { CFBundleName: id.name, LSRequiresNativeExecution: true } },\n' +
    '  extraMetadata: { name: id.name, desktopName: id.appId }, artifactBuildCompleted: function hook() {} }\n'

  fs.writeFileSync(path.join(appDir, 'identity.cjs'), "module.exports = { appId: 'com.nousresearch.hermes', name: 'Hermes' }\n")
  fs.writeFileSync(path.join(appDir, 'package.json'), '{"name":"hermes"}\n')
  fs.writeFileSync(path.join(appDir, BUILDER_CONFIG), upstreamSource)

  const overrides = janitorBuilderOverrides()
  const restore = applyOverlay(appDir, OVERLAY_DIR, { builderOverrides: overrides })

  try {
    assert.equal(fs.readFileSync(path.join(appDir, UPSTREAM_BUILDER_CONFIG), 'utf8'), upstreamSource)

    const merged = createRequire(path.join(appDir, 'package.json'))(path.join(appDir, BUILDER_CONFIG))

    assert.equal(merged.appId, 'ai.janitor.desktop')
    assert.equal(merged.publish, null)
    assert.deepEqual(merged.files, ['dist/**'])
    assert.deepEqual(merged.mac.target, [{ target: 'dmg', arch: ['arm64'] }])
    // An upstream function Janitor does not override survives the wrapper; one it
    // overrides (mac.sign) is replaced whole by Janitor's options object.
    assert.equal(typeof merged.artifactBuildCompleted, 'function')
    assert.deepEqual(merged.mac.sign, overrides.mac.sign)
    assert.equal(merged.mac.extendInfo.CFBundleName, 'Janitor')
    assert.equal(merged.mac.extendInfo.LSRequiresNativeExecution, true)
    assert.equal(merged.extraMetadata.version, janitorAppVersion())
    assert.equal(merged.extraMetadata.desktopName, 'Janitor.desktop')
  } finally {
    restore()
  }

  assert.equal(fs.readFileSync(path.join(appDir, BUILDER_CONFIG), 'utf8'), upstreamSource)
  assert.equal(fs.existsSync(path.join(appDir, UPSTREAM_BUILDER_CONFIG)), false)
  assert.equal(fs.existsSync(path.join(appDir, '.janitor-build-journal')), false)
})

test('the wrapper over the real upstream config yields exactly janitorBuilderConfig()', () => {
  const require = createRequire(path.join(APP_DIR, 'package.json'))
  const source = builderConfigWrapper(janitorBuilderOverrides())
  const module = { exports: {} }
  const upstream = upstreamBuilderConfig()

  new Function('require', 'module', 'exports', source)(
    id => (id === `./${UPSTREAM_BUILDER_CONFIG}` ? upstream : require(id)),
    module,
    module.exports
  )

  assert.equal(printableConfig(module.exports), printableConfig(janitorBuilderConfig()))
  assert.deepEqual(module.exports.mac.sign, janitorBuilderOverrides().mac.sign)
})

test('applyOverlay refuses to wrap a builder config upstream no longer ships', () => {
  const appDir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-overlay-nocfg-'))

  try {
    for (const [, target] of OVERLAY_FILES) fs.mkdirSync(path.dirname(path.join(appDir, target)), { recursive: true })

    assert.throws(() => applyOverlay(appDir, OVERLAY_DIR, { builderOverrides: {} }), /electron-builder\.config\.cjs not found/)
    assert.deepEqual(fs.readdirSync(path.join(appDir, 'assets')), [])
  } finally {
    fs.rmSync(appDir, { recursive: true, force: true })
  }
})

test('packaging plan: each system defaults to its D4 package and CPU', () => {
  assert.deepEqual(packagingPlan([], 'linux'), {
    platform: 'linux', install: false, skipBuild: false, builderArgs: ['--linux', 'AppImage', '--x64'], route: 'prepared'
  })
  assert.deepEqual(packagingPlan(['--mac'], 'linux').builderArgs, ['--mac', 'dmg', '--arm64'])
  assert.deepEqual(packagingPlan(['--win'], 'linux'), {
    platform: 'win32', install: false, skipBuild: false, builderArgs: ['--win', 'nsis', '--x64'], route: 'nsis'
  })

  const plan = packagingPlan(['--install', '--skip-build', '--linux', 'AppImage', '--publish', 'never'], 'darwin')

  assert.equal(plan.install, true)
  assert.equal(plan.skipBuild, true)
  assert.deepEqual(plan.builderArgs, ['--linux', 'AppImage', '--publish', 'never', '--x64'])
  assert.deepEqual(packagingPlan(['--linux', '--dir'], 'linux').builderArgs, ['--linux', '--dir', '--x64'])
})

test('packaging plan refuses what D4 dropped: macOS Intel, MSIX, deb/rpm, two systems at once', () => {
  assert.throws(() => packagingPlan(['--mac', '--x64'], 'darwin'), /arm64 only, not --x64/)
  assert.throws(() => packagingPlan(['--win', 'msix'], 'win32'), /nsis, not msix/)
  assert.throws(() => packagingPlan(['--linux', 'deb'], 'linux'), /AppImage, not deb/)
  assert.throws(() => packagingPlan(['--linux', '--win'], 'linux'), /one platform per build/)
  assert.throws(() => packagingPlan([], 'freebsd'), /not built for freebsd/)
  assert.throws(() => packagingPlan(['--mac', 'zip'], 'darwin'), /dmg, not zip/)
})

test('build environment: the stamp gets Janitor\'s version; upstream variants and release tags are refused', () => {
  const env = buildEnv({ PATH: '/bin' }, '1.0.4-janitor.1')

  assert.equal(env.HERMES_PAYLOAD_VERSION, '1.0.4-janitor.1')
  assert.equal(env.PATH, '/bin')

  for (const name of ['HERMES_DESKTOP_VARIANT', 'HERMES_PAYLOAD_TAG', 'HERMES_BUILD_COMMIT']) {
    assert.throws(() => buildEnv({ [name]: 'x' }, '1.0.4-janitor.1'), new RegExp(name))
  }

  assert.doesNotThrow(() => buildEnv({ HERMES_DESKTOP_VARIANT: '' }, '1.0.4-janitor.1'))
})

test('upstream\'s build stamp shows Janitor\'s version and keeps the app self-updating', async () => {
  const { buildStampPayload } = await import(pathToFileURL(path.join(APP_DIR, 'scripts', 'write-build-stamp.mjs')).href)
  const env = buildEnv({}, janitorAppVersion())
  const stamp = buildStampPayload({ commit: 'a'.repeat(40), branch: 'stable', dirty: false, source: 'ci' }, env, 'linux')

  assert.equal(stamp.displayVersion, janitorAppVersion())
  assert.equal(stamp.baseVersion, janitorAppVersion().split('-')[0])
  assert.equal(stamp.payload, 'bootstrap')
  assert.equal(stamp.updateMechanism, 'self')
  assert.equal(stamp.tag, null)
})

test('--typecheck refuses clearly without upstream\'s typecheck script or without the workspace install', async () => {
  const { runTypecheck } = await import('./build.mjs')
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-typecheck-'))

  try {
    assert.throws(() => runTypecheck({ appDir: dir }), /scripts[\\/]typecheck\.mjs not found/)
    fs.mkdirSync(path.join(dir, 'scripts'))
    fs.writeFileSync(path.join(dir, 'scripts', 'typecheck.mjs'), '')
    assert.throws(() => runTypecheck({ appDir: dir }), /pnpm install --frozen-lockfile/)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

// Windows NSIS (D4b). electron-builder 27's default NSIS toolset (bundle 1.2.1, NSIS 3.12) runs
// makensis through the bundle's makensis.cmd. cross-spawn (7.1.x) quotes a batch file's arguments
// with doubled double quotes (`""`), and makensis.exe splits `-XVIAddVersionKey … "a value with
// spaces"` at the first space after a `""`: the 5th -X, LegalCopyright, arrived as
// `…LegalCopyright "Copyright` («unterminated string parsing line at <command line>:43»), with or
// without «©». The legacy toolset ("0.0.0", what electron-builder ≤ 26 and Janitor 0.21.5 used)
// calls makensis.exe itself, which node quotes the C-runtime way.
test('Windows builds with the NSIS toolset that runs makensis.exe directly, not through makensis.cmd', () => {
  assert.deepEqual(janitorBuilderConfig().toolsets, { nsis: '0.0.0' })
})

// The same values cross a command line in any case: printable ASCII, nothing cmd.exe reads as an
// operator, no double quote, no trailing backslash.
test('every value makensis gets on its command line survives cmd.exe', () => {
  const config = janitorBuilderConfig()
  const meta = config.extraMetadata ?? {}
  const values = {
    productName: config.productName,
    'extraMetadata.productName': meta.productName,
    'extraMetadata.description': meta.description,
    'extraMetadata.version': meta.version,
    copyright: config.copyright,
    'win.legalTrademarks': config.win?.legalTrademarks,
    'package author (CompanyName)': packageAuthor(),
    'nsis.shortcutName': config.nsis?.shortcutName,
    'nsis.uninstallDisplayName': config.nsis?.uninstallDisplayName
  }

  for (const [name, value] of Object.entries(values)) {
    if (value == null) continue
    assert.match(String(value), /^[\x20-\x7e]*$/, `${name} is not printable ASCII: ${JSON.stringify(value)}`)
    assert.doesNotMatch(String(value), /["&|<>^%!]|\\$/, `${name} has a double quote, a cmd.exe operator or a trailing backslash: ${JSON.stringify(value)}`)
  }

  assert.ok(config.copyright, 'the build sets its own copyright (electron-builder\'s default carries a «©»)')
})

test('the ASCII copyright keeps the package author as holder', () => {
  assert.equal(asciiCopyright('Nous Research', 2026), 'Copyright (C) 2026 Nous Research')
  assert.ok(janitorBuilderConfig().copyright.endsWith(packageAuthor()))
})

// The NSIS route calls electron-builder itself; its resource edit writes CompanyName from the
// package author over the Janitor identity afterExtract stamped (the first NSIS build shipped a
// Janitor.exe from «Nous Research»): Janitor's afterSign puts EXE_IDENTITY.CompanyName back.
test('the NSIS route runs Janitor\'s afterSign, publishes nothing and signs nothing', () => {
  const args = nsisBuilderArgs(['--win', 'nsis', '--x64', '--publish', 'always'])

  assert.deepEqual(args.slice(0, 3), ['--win', 'nsis', '--x64'])
  assert.equal(args.filter(arg => arg === '--publish').length, 1)
  assert.deepEqual(args.slice(-2), ['--publish', 'never'])
  assert.ok(args.includes(`-c.afterSign=${WIN_AFTER_SIGN}`))
  assert.ok(fs.existsSync(WIN_AFTER_SIGN))
  // The hook edits after electron-builder's signing step: only valid while Windows is unsigned.
  assert.equal(janitorBuilderConfig().win.sign, false)
})

test('the afterSign hook changes only CompanyName, to Janitor\'s', async t => {
  let resedit

  try {
    resedit = await loadResedit()
  } catch (error) {
    return t.skip(`resedit (electron-builder 27) is not installed here: ${error.message}`)
  }

  const { NtExecutable, NtExecutableResource, Resource } = resedit
  const executable = NtExecutable.createEmpty()
  const res = NtExecutableResource.from(executable)
  const info = Resource.VersionInfo.createEmpty()
  const lang = { lang: 3082, codepage: 1200 }
  info.setStringValues(lang, { ProductName: 'Janitor', FileDescription: 'Janitor', LegalTrademarks: 'Janitor', CompanyName: 'Nous Research' })
  info.outputToResourceEntries(res.entries)
  res.outputResource(executable)

  const edited = setCompanyName(Buffer.from(executable.generate()), EXE_IDENTITY.CompanyName, resedit)
  const [after] = Resource.VersionInfo.fromEntries(NtExecutableResource.from(NtExecutable.from(edited)).entries)

  assert.deepEqual(after.getStringValues(lang), {
    ProductName: 'Janitor',
    FileDescription: 'Janitor',
    LegalTrademarks: 'Janitor',
    CompanyName: 'Janitor Agent'
  })
})
