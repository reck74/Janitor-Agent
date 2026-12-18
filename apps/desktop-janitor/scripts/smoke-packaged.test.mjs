import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'

import { buildSmokeEnv, checkFirstScreen, keepSandboxLogs, launchArgs, prepareSandbox } from './smoke-packaged.mjs'

const INSTALL_SCREEN = 'Configurar Janitor\nInstalar Janitor localmente\nSe instalará en /tmp/x/home/.janitor/hermes-agent'

test('smoke env drops inherited HERMES_*/JANITOR_* and isolates home and userData in the sandbox', () => {
  const sandbox = path.join(path.sep, 'sb')
  const env = buildSmokeEnv(
    { HERMES_HOME: '/real/home', JANITOR_SKILLS_ROOT: '/x', hermes_foo: 'y', SystemRoot: 'C:\\Windows', HOME: '/real' },
    sandbox,
    'linux'
  )

  for (const [key, value] of Object.entries(env)) {
    if (/^(HERMES|JANITOR)_/i.test(key)) assert.ok(value.startsWith(sandbox) || value === '1', `${key}=${value}`)
  }
  assert.ok(env.HOME.startsWith(sandbox))
  assert.ok(env.HERMES_HOME.startsWith(env.HOME))
  assert.ok(env.HERMES_DESKTOP_USER_DATA_DIR.startsWith(sandbox))
  assert.equal(env.hermes_foo, undefined)
  assert.equal(env.SystemRoot, 'C:\\Windows')

  const win = buildSmokeEnv({ USERPROFILE: 'C:\\Users\\real', LOCALAPPDATA: 'C:\\real' }, sandbox, 'win32')
  for (const key of ['USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TEMP']) assert.ok(win[key].startsWith(sandbox), key)
})

test('only Linux gets the headless flags', () => {
  assert.ok(launchArgs('linux').includes('--ozone-platform=headless'))
  assert.deepEqual(launchArgs('win32'), [])
  assert.deepEqual(launchArgs('darwin'), [])
})

test('with a log file, Chromium writes its own log from the first instant on every system', () => {
  for (const platform of ['linux', 'win32', 'darwin']) {
    const args = launchArgs(platform, '/out/electron.log')
    assert.deepEqual(args.slice(-2), ['--enable-logging=file', '--log-file=/out/electron.log'], platform)
  }
})

test('a failed launch keeps the logs the app wrote in the sandbox, and only those', () => {
  const sandbox = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-smoke-test-'))
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-smoke-out-'))

  try {
    fs.mkdirSync(path.join(sandbox, 'user-data', 'logs'), { recursive: true })
    fs.writeFileSync(path.join(sandbox, 'user-data', 'logs', 'main'), 'arranque\n')
    fs.mkdirSync(path.join(sandbox, 'home', '.janitor', 'logs'), { recursive: true })
    fs.writeFileSync(path.join(sandbox, 'home', '.janitor', 'logs', 'gateway.log'), 'x'.repeat(3 * 1024 * 1024))
    fs.writeFileSync(path.join(sandbox, 'home', '.janitor', 'config.yaml'), 'secreto: no\n')

    const kept = keepSandboxLogs(sandbox, out).map(rel => rel.split(path.sep).join('/')).sort()

    assert.deepEqual(kept, ['home/.janitor/logs/gateway.log', 'user-data/logs/main'])
    assert.equal(fs.readFileSync(path.join(out, 'sandbox-logs', 'user-data', 'logs', 'main'), 'utf8'), 'arranque\n')
    assert.equal(fs.statSync(path.join(out, 'sandbox-logs', 'home', '.janitor', 'logs', 'gateway.log')).size, 2 * 1024 * 1024)
    assert.equal(fs.existsSync(path.join(out, 'sandbox-logs', 'home', '.janitor', 'config.yaml')), false)
  } finally {
    fs.rmSync(sandbox, { recursive: true, force: true })
    fs.rmSync(out, { recursive: true, force: true })
  }
})

test('first screen: branded Spanish install screen passes; paths with hermes are accepted', () => {
  assert.deepEqual(checkFirstScreen({ title: 'Janitor', lang: 'es', text: INSTALL_SCREEN }), [])
  assert.deepEqual(
    checkFirstScreen({ title: 'Janitor', lang: 'es-ES', text: 'El backend de Janitor no pudo iniciarse: boom' }),
    []
  )
})

test('first screen: Hermes in visible text, English, wrong title or no first screen fail', () => {
  const fails = screen => checkFirstScreen({ title: 'Janitor', lang: 'es', text: INSTALL_SCREEN, ...screen })

  assert.equal(fails({ text: `${INSTALL_SCREEN}\nInstalar Hermes` }).length, 1)
  assert.equal(fails({ lang: 'en' }).length, 1)
  assert.equal(fails({ title: 'Hermes' }).length, 1)
  assert.equal(fails({ text: 'Cargando…' }).length, 1)
})

// Windows: Electron resolves userData from the shell's known folders, expanded from the
// environment; an AppData folder that does not exist made the packaged app die at load with
// «Failed to get 'userData' path» (F10-57, Windows smoke). Every folder the sandbox env names
// exists before the app starts.
test('the sandbox profile exists on disk before the app starts, AppData included on Windows', () => {
  for (const platform of ['win32', 'linux']) {
    const sandbox = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-smoke-sandbox-'))

    try {
      const env = buildSmokeEnv({ PATH: '/usr/bin' }, sandbox, platform)
      prepareSandbox(env, platform)
      const keys = ['HOME', 'HERMES_DESKTOP_USER_DATA_DIR', 'TMPDIR']
      if (platform === 'win32') keys.push('USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP')
      for (const key of keys) assert.ok(fs.statSync(env[key]).isDirectory(), `${platform}: ${key}=${env[key]}`)
    } finally {
      fs.rmSync(sandbox, { recursive: true, force: true })
    }
  }
})
