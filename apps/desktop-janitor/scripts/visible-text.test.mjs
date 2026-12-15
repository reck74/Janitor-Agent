// F10-49: Hermes outside the catalogs, as the build ships it (directive #17).
// The scans and the exception list are scripts/visible-text.mjs and
// brand/visible-exceptions.mjs; this file runs them over the PATCHED
// apps/desktop and proves they catch what they claim to. Read-only on
// apps/desktop: planted sources go to temp dirs.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import module from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import vm from 'node:vm'

import { ELECTRON_HERMES_EXCEPTIONS, SPANISH_HERMES_EXCEPTIONS } from '../brand/visible-exceptions.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR } from './build.mjs'
import { computePatchedFiles } from './patch-engine.mjs'
import { againstExceptions, builtLiterals, electronHermes, looksSpanish, spanishHermes } from './visible-text.mjs'

const patches = allPatches()
const builtFiles = computePatchedFiles(APP_DIR, patches)
const built = file => (builtFiles.get(file) ?? fs.readFileSync(path.join(APP_DIR, file))).toString('utf8')

// ---- the two scans over the real tree ----------------------------------------

test('no Spanish literal in apps/desktop/src names Hermes once the build has run, outside the declared exceptions', () => {
  const { unexpected, stale } = againstExceptions(spanishHermes(builtLiterals(APP_DIR, patches, 'src')), SPANISH_HERMES_EXCEPTIONS)

  assert.deepEqual(
    unexpected,
    [],
    'Spanish copy with Hermes outside the catalogs — add the file to brand/catalog-rules.mjs (if it is per-language copy) or a literal to brand/literals.mjs'
  )
  assert.deepEqual(stale, [], 'SPANISH_HERMES_EXCEPTIONS entries that match nothing — remove them')
})

test('no literal Electron shows (dialog, notification, title, menu, progress) names Hermes, outside the declared exceptions', () => {
  const { unexpected, stale } = againstExceptions(electronHermes(builtLiterals(APP_DIR, patches, 'electron')), ELECTRON_HERMES_EXCEPTIONS)

  assert.deepEqual(
    unexpected,
    [],
    'Electron text with Hermes the user can see — translate it in brand/literals.mjs, or declare it in brand/visible-exceptions.mjs with the switch that hides it'
  )
  assert.deepEqual(stale, [], 'ELECTRON_HERMES_EXCEPTIONS entries that match nothing — remove them')
})

test('every exception names its file and gives a reason', () => {
  for (const entry of [...SPANISH_HERMES_EXCEPTIONS, ...ELECTRON_HERMES_EXCEPTIONS]) {
    assert.ok(fs.existsSync(path.join(APP_DIR, entry.file)), entry.file)
    assert.ok(entry.reason && entry.reason.length > 30, `${entry.file}: ${entry.text}`)
  }

  const keys = ELECTRON_HERMES_EXCEPTIONS.map(e => `${e.file}\t${e.text}`)

  assert.equal(new Set(keys).size, keys.length, 'one exception per literal')
})

// ---- the scans catch what they claim to --------------------------------------

function withTree(files, fn) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-visible-'))

  try {
    for (const [file, text] of Object.entries(files)) {
      fs.mkdirSync(path.dirname(path.join(dir, file)), { recursive: true })
      fs.writeFileSync(path.join(dir, file), text)
    }

    return fn(dir)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
}

test('a new Spanish Hermes string in a component fails with its path: plain literal, JSX text and JSX attribute', () => {
  const found = withTree(
    {
      'src/app/nueva/copy.ts': [
        'const COPY = {',
        "  en: ['Everything Hermes can use.'],",
        "  fr: ['Tout ce que Hermes peut utiliser.'],",
        "  es: ['Todo lo que Hermes puede usar.']",
        '}',
        "export const hint = 'Abre Hermes para continuar'",
        "export const cloud = 'Inicia sesión en Hermes Cloud para ver tus máquinas'"
      ].join('\n'),
      'src/app/nueva/panel.tsx': [
        'export function Panel() {',
        '  return (',
        '    <div',
        '      // a comment inside the tag',
        '      title="Reinicia Hermes ahora"',
        '    >',
        '      <Select<Kind> value={x} />',
        "      {ok ? <span>Hermes está listo</span> : 'Not ready'}",
        '    </div>',
        '  )',
        '}'
      ].join('\n'),
      'src/app/nueva/panel.test.tsx': "export const t = 'Abre Hermes'"
    },
    dir => spanishHermes(builtLiterals(dir, [], 'src'))
  )

  assert.deepEqual(
    found.map(f => `${f.file}:${f.line} ${f.text}`),
    [
      'src/app/nueva/copy.ts:4 Todo lo que Hermes puede usar.',
      'src/app/nueva/copy.ts:6 Abre Hermes para continuar',
      'src/app/nueva/panel.tsx:5 Reinicia Hermes ahora',
      'src/app/nueva/panel.tsx:8 Hermes está listo'
    ]
  )
})

test('a new Electron Hermes string where Electron shows it fails with its path; logs and thrown errors do not', () => {
  const found = withTree(
    {
      'electron/nuevo.ts': [
        'export async function f(dialog, win, tray, v) {',
        "  await dialog.showMessageBox({ type: 'info', message: `Hermes ${v} is ready`, buttons: ['Open Hermes', 'Later'] })",
        "  new Notification({ title: 'Done', body: 'Hermes finished the task' }).show()",
        "  win.setTitle('Hermes — settings')",
        "  tray.setToolTip(v ? 'Hermes is busy' : 'Idle')",
        "  await advanceBootProgress('x', 'Starting Hermes backend', 3)",
        "  await host.progress?.('x', 'Unpacking Hermes', 4)",
        "  const menu = Menu.buildFromTemplate([{ label: 'Quit Hermes', role: 'quit' }])",
        "  log('[boot] Hermes backend started')",
        "  throw new Error('Hermes backend failed to start')",
        '}'
      ].join('\n'),
      'electron/nuevo.test.ts': "dialog.showMessageBox({ message: 'Hermes test' })"
    },
    dir => electronHermes(builtLiterals(dir, [], 'electron'))
  )

  assert.deepEqual(
    found.map(f => `${f.file}:${f.line} ${f.text}`),
    [
      'electron/nuevo.ts:2 Hermes ${…} is ready',
      'electron/nuevo.ts:2 Open Hermes',
      'electron/nuevo.ts:3 Hermes finished the task',
      'electron/nuevo.ts:4 Hermes — settings',
      'electron/nuevo.ts:5 Hermes is busy',
      'electron/nuevo.ts:6 Starting Hermes backend',
      'electron/nuevo.ts:7 Unpacking Hermes',
      'electron/nuevo.ts:8 Quit Hermes'
    ]
  )
})

test('Spanish detection: Spanish yes; French, German and English no', () => {
  for (const es of ['Todo lo que Hermes puede usar', 'Abre Hermes', '¿Reiniciar Hermes?', 'Hermes y la app no se ven con el gateway']) {
    assert.ok(looksSpanish(es), es)
  }

  for (const other of [
    'Tout ce que Hermes peut utiliser : ce qui existe',
    'Où vos agents s’exécutent et si Hermes y fonctionne bien.',
    "Hermes n'a pas cessé de servir l'application web",
    'Alles, was Hermes nutzen kann',
    'Everything Hermes can use: what exists and what is allowed.'
  ]) {
    assert.ok(!looksSpanish(other), other)
  }
})

// ---- what this task changed, checked in the built files ----------------------

test('the Capabilities description (page-copy.ts) says Janitor in Spanish and keeps the other languages', () => {
  const copy = built('src/app/capabilities/page-copy.ts')

  assert.match(copy, /es: \[\n {4}'Todo lo que Janitor puede usar: lo que existe/)
  assert.match(copy, /fr: \[\n {4}'Tout ce que Hermes peut utiliser/)
})

/** Run an ESM .ts source in a sandbox: imports dropped (supply them in `globals`), exports returned. */
function runTs(source, globals, names) {
  const js = module
    .stripTypeScriptTypes(source)
    .replace(/^import [^]*?from '[^']+'\n/gm, '')
    .replace(/^export (?=(?:const|function) )/gm, '')

  return vm.runInNewContext(`${js}\n;({ ${names.join(', ')} })`, globals)
}

test('the translated gateway errors are still classified: the SSH boot screen keeps them raw, connector retries still match', () => {
  const globals = { shellCopy: ({ classic }) => classic, deriveRemoteAuthProviderShape: () => ({}), isSshGatewayAttachErrorKind: () => false }
  const names = ['sshFailureMessage']
  const patched = runTs(built('src/components/boot-failure-reauth.ts'), { ...globals }, names)
  const upstream = runTs(fs.readFileSync(path.join(APP_DIR, 'src/components/boot-failure-reauth.ts'), 'utf8'), { ...globals }, names)
  const ssh = { mode: 'ssh', sshHost: 'box' }
  const copy = { sshErrUnknown: 'GLOSS', sshErrUnreachable: 'GLOSS', sshErrTimeout: 'GLOSS' }
  const spanish = 'Error invoking remote method: Error: El gateway de Janitor no está conectado'

  // A gateway-socket failure names the gateway: no SSH gloss replaces it.
  assert.equal(patched.sshFailureMessage(ssh, spanish, copy), spanish)
  assert.equal(patched.sshFailureMessage(ssh, 'Hermes gateway is not connected', copy), 'Hermes gateway is not connected')
  // Without the build's phrase the Spanish text would fall into the SSH gloss.
  assert.equal(upstream.sshFailureMessage(ssh, spanish, copy), 'GLOSS')

  // Connector queries retry on error.message === GATEWAY_NOT_CONNECTED_MESSAGE: the
  // constant and every literal throw of the same error say the same thing.
  const constant = built('src/api/dial-readiness.ts').match(/export const GATEWAY_NOT_CONNECTED_MESSAGE = '([^']+)'/)[1]

  assert.equal(constant, 'El gateway de Janitor no está conectado')

  for (const file of ['src/store/projects.ts', 'src/store/prompts.ts', 'src/app/gateway/hooks/use-gateway-boot.ts']) {
    assert.ok(built(file).includes(`throw new Error('${constant}')`), file)
    assert.ok(!built(file).includes('Hermes gateway is not connected'), file)
  }
})

test('the seed commit of a folder the app turns into a repo is signed by Janitor', () => {
  const ops = built('electron/git-worktree-ops.ts')

  assert.match(ops, /'-c',\n\s+'user\.email=janitor@localhost',\n\s+'-c',\n\s+'user\.name=Janitor',\n\s+'commit',/)
  assert.doesNotMatch(ops, /user\.(name|email)=hermes/i)
})
