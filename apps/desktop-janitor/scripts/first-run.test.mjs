// F1-08 first-run patches (P9), redone on Hermes v1.0.4 by F10-44: behaviour of
// the patched sources, evaluated in memory against the current apps/desktop.
// Read-only on apps/desktop.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { test } from 'node:test'
import vm from 'node:vm'

import { FIRST_RUN_PATCHES, MINIMAX_PITCH, MISSING_KEY_NOTICE, MISSING_KEY_PATTERN } from '../brand/first-run.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR } from './build.mjs'
import { computePatchedFiles } from './patch-engine.mjs'
import { evaluateLiteral, objectLiteralAfter } from './plugin-locales.mjs'
import { classifyLiterals, literalText } from './ts-literals.mjs'

const patched = computePatchedFiles(APP_DIR, allPatches())
const text = file => {
  assert.ok(patched.has(file), `${file} is not patched`)

  return patched.get(file).toString('utf8')
}
/** As built: the patched text, or the upstream file when no patch touches it. */
const source = file => (patched.has(file) ? text(file) : fs.readFileSync(path.join(APP_DIR, file), 'utf8'))

test('P9 patches are exact literals and never write "Hermes"', () => {
  for (const patch of FIRST_RUN_PATCHES) {
    assert.equal(typeof patch.find, 'string', patch.id)
    assert.ok(patch.id.startsWith('P9-'), patch.id)
    assert.doesNotMatch(patch.replace, /Hermes/, patch.id)
  }
})

// Since v1.0 the Nous free tier is the backend's (`free_tier.status`): with
// `nous.guest: false` (hermes_cli/anon_auth.py guest_allowed) no guest identity
// is minted and the welcome trial is blocked (hermes_cli/welcome_trial.py), so
// every free-tier surface of the app stays down; `tools.connectors.enabled:
// false` keeps the hosted connectors off. The seed carries both.
test('the seed switches the Nous free tier and the hosted connectors off', () => {
  const seed = fs.readFileSync(path.join(APP_DIR, '..', '..', 'assets', 'janitor', 'config.yaml'), 'utf8')

  assert.match(seed, /^nous:\n {2}guest: false$/m)
  assert.match(seed, /^tools:\n {2}connectors:\n {4}enabled: false$/m)
})

test('first run never opens the guided setup chat, in either shell', () => {
  const run = text('src/store/onboarding-run.ts')
  const start = run.slice(run.indexOf('export async function startOnboarding('))

  // The first statement after the generation capture returns before anything is shown.
  assert.match(start, /^[^]*?const currentMode = modeGeneration\n\n {2}\/\/ [^\n]*\n {2}if \(\(true as boolean\) \|\| \$setupGuideOnboarding\.get\(\)\) \{\n {4}return false\n {2}\}/)
  assert.ok(start.indexOf('return false') < start.indexOf("$onboardingPhase.set('shown')"))
})

test('MiniMax is the first API-key option and the featured row opens its key form', () => {
  const source = text('src/components/onboarding/index.tsx')
  const options = evaluateLiteral(objectLiteralAfter(source, 'const API_KEY_OPTIONS: ApiKeyOption[] = '))

  assert.equal(options[0].envKey, 'MINIMAX_API_KEY')
  // saveOnboardingApiKey derives the backend slug from the env key.
  assert.equal(options[0].envKey.replace(/_API_KEY$/, '').toLowerCase(), 'minimax')
  assert.equal(new Set(options.map(o => o.envKey)).size, options.length)

  const pickerStart = source.indexOf('export function Picker(')
  const picker = source.slice(pickerStart, source.indexOf('\n}\n', pickerStart))
  const minimaxRow = picker.indexOf("onClick={() => openKeyForm('MINIMAX_API_KEY')}")

  assert.ok(minimaxRow > 0, 'featured MiniMax row missing')
  assert.ok(minimaxRow < picker.indexOf('{showRest ? ('), 'MiniMax must come before the other providers')
  assert.doesNotMatch(picker, /<FeaturedProviderRow /)
  assert.match(source, /export const FEATURED_ID = 'minimax'/)

  // The key form ("I have an API key") draws its featured row only from `nous`, which is always null.
  const keyFormStart = source.indexOf('function KeyFormStep(')
  const keyForm = source.slice(keyFormStart, source.indexOf('\n}\n', keyFormStart))

  assert.match(keyForm, /\n {2}const nous = localEndpoint \|\| true \? null : /)
  assert.deepEqual([...keyForm.matchAll(/<FeaturedProviderRow [^>]*provider=\{(\w+)\}/g)].map(m => m[1]), ['nous'])
})

test('honest MiniMax copy, and Nous is no longer promoted anywhere in the picker or catalog', () => {
  assert.match(MINIMAX_PITCH, /clave API/)
  assert.doesNotMatch(MINIMAX_PITCH, /suscripci|300|gratis/i)

  const order = evaluateLiteral(objectLiteralAfter(text('src/components/onboarding/providers.tsx'), 'const PROVIDER_ORDER: Record<string, number> = '))

  assert.equal(order['minimax-oauth'], Math.min(...Object.values(order)))
  assert.equal(order.nous, Math.max(...Object.values(order)))

  // No Spanish value may call Nous the recommended way to use the app.
  const es = text('src/i18n/es.ts')

  for (const literal of classifyLiterals(es).values) {
    const value = literalText(es, literal)

    assert.doesNotMatch(value, /forma recomendada/i, `${literal.path} = ${value}`)
  }
})

test('the raw "No usable credentials" backend error becomes a Spanish prompt', () => {
  const pattern = vm.runInNewContext(MISSING_KEY_PATTERN)

  // Both backend forms (hermes_cli/runtime_provider.py, tui_gateway/methods_config.py).
  assert.ok(pattern.test("No usable credentials found for provider 'minimax'. Set MINIMAX_API_KEY."))
  assert.ok(pattern.test('No usable credentials found for minimax.'))
  assert.ok(!pattern.test('Connection refused'))
  assert.ok(text('src/components/onboarding/index.tsx').includes(`? '${MISSING_KEY_NOTICE}'`))
})

test('neither Hermes Cloud nor SSH is offered for a new connection; local and remote are', () => {
  const kinds = text('src/app/settings/connection-editor.tsx').match(/\(\[('local'[^\]]*)\] as const\)/)[1]

  assert.deepEqual(kinds.split(',').map(s => s.trim().replace(/'/g, '')), ['local', 'remote'])

  // Both shells draw the mode cards from one render function; every mode keeps its slot in
  // both orders, and the render drops Cloud and SSH unless that mode is the active one.
  const section = text('src/app/settings/gateway-mode-section.tsx')
  const order = name => evaluateLiteral(section.match(new RegExp(`const ${name}: readonly GatewayMode\\[\\] = (\\[[^\\]]*\\])`))[1])

  assert.deepEqual([...order('CLASSIC_MODE_ORDER')].sort(), ['cloud', 'local', 'remote', 'ssh'])
  assert.deepEqual([...order('REDESIGN_MODE_ORDER')].sort(), ['cloud', 'local', 'remote', 'ssh'])

  const render = section.match(/ {2}const render = \(id: GatewayMode\) =>\n(?: {4}\/\/[^\n]*\n)* {4}(.+) \? null : \(\n {4}<ModeCard\n/)

  assert.ok(render, 'mode-card render filter missing')

  const hidden = (id, mode) => vm.runInNewContext(render[1], { id, mode })

  for (const mode of ['local', 'cloud', 'remote', 'ssh']) {
    assert.equal(hidden('local', mode), false, `local card with ${mode} active`)
    assert.equal(hidden('remote', mode), false, `remote card with ${mode} active`)
    assert.equal(hidden('cloud', mode), mode !== 'cloud', `cloud card with ${mode} active`)
    assert.equal(hidden('ssh', mode), mode !== 'ssh', `ssh card with ${mode} active`)
  }

  // The classic grid is sized for the two offered cards.
  assert.match(section, /<div className="grid auto-rows-fr grid-cols-1 gap-2 sm:grid-cols-2">\n\s+\{CLASSIC_MODE_ORDER\.map\(render\)\}/)

  // The cloud and SSH panels and the saved-connection logic stay intact for existing setups.
  const gateway = source('src/app/settings/gateway-settings.tsx')

  assert.match(gateway, /\{state\.mode === 'cloud' && !state\.envOverride \? \(/)
  assert.match(gateway, /\{state\.mode === 'ssh' && !state\.envOverride \? \(/)
})

test('an existing SSH setup that finds no engine reads an honest Spanish message, without a Hermes install link', () => {
  const es = text('src/i18n/es.ts')
  const value = classifyLiterals(es).values.find(v => v.path === 'settings.gateway.sshErrNotInstalled')

  assert.ok(value, 'settings.gateway.sshErrNotInstalled missing from es.ts')
  assert.match(literalText(es, value), /no está soportada todavía en Janitor/)
  assert.doesNotMatch(literalText(es, value), /hermes|nousresearch|install\.sh/i)
})

test('no surface offers to upload diagnostics to Nous', () => {
  for (const file of ['src/components/error-boundary.tsx', 'src/components/assistant-ui/thread/assistant-message.tsx']) {
    assert.doesNotMatch(text(file), /requestSendDiagnostics/, file)
  }

  // Copy diagnostics and Open logs remain on the failed-turn card.
  assert.match(text('src/components/assistant-ui/thread/assistant-message.tsx'), /text=\{diagnosticsText\}/)
  assert.match(text('src/components/assistant-ui/thread/assistant-message.tsx'), /copy\.errorOpenLogs/)

  // A failed app update shows its output but offers no upload: the only call left is the
  // retry of an upload already under way, which nothing can start any more.
  const update = text('src/app/update-error-report.tsx')

  assert.doesNotMatch(update, /t\.errors\.sendDiagnostics/)
  assert.match(update, /\{!report \? null /)
})

test('the Nous billing entry only appears with a Nous account behind it, in both shells', () => {
  const settings = text('src/app/settings/index.tsx')

  assert.match(settings, /const janitorShowBilling = billingPresentation\.status === 'normal' \|\| billingPresentation\.status === 'free_tier'/)
  assert.match(settings, /\.\.\.\(janitorShowBilling\s+\?\s+\[\s+\{\s+active: activeView === 'billing'/)
  assert.match(settings, /\n\s+janitorShowBilling,\n\s+keysView,/)

  // The redesign's Settings home: same rule on its «Cuenta» row.
  const home = text('src/app/settings/settings-home.tsx')

  assert.match(home, /const janitorShowBilling = billingStatus === 'normal' \|\| billingStatus === 'free_tier'/)
  assert.match(home, /\.\.\.\(janitorShowBilling\s+\?\s+\[\s+\{\s+id: 'billing' as const,/)
  assert.equal([...home.matchAll(/id: 'billing'/g)].length, 1)
})
