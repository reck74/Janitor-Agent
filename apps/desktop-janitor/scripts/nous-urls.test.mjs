// Nous / upstream-Hermes links in the app as the Janitor build ships it
// (F1-21b, directive #17). Every match of NOUS_URL in apps/desktop src/ and
// electron/ AFTER all build patches must be a row of
// brand/inventory/nous-urls.tsv with in_build = sí (decision c, or b when the
// element is hidden but its code stays). A new upstream link fails here with
// its file; a reapointed/removed one (in_build = no) must stay gone.
// Read-only on apps/desktop.

import assert from 'node:assert/strict'
import fs from 'node:fs'
import module from 'node:module'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import vm from 'node:vm'

import { ENGLISH_FALLBACK } from '../brand/catalog-overrides.mjs'
import { HIDDEN_SURFACE_PATCHES } from '../brand/hidden-surfaces.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR } from './build.mjs'
import { computePatchedFiles } from './patch-engine.mjs'

const INVENTORY = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'brand', 'inventory', 'nous-urls.tsv')

// nousresearch.com (any host or path), NousResearch/<repo> (GitHub or bare),
// the Nous Discord invite, and since v1.0 the GitHub Pages feed
// (nousresearch.github.io) and Hermes' own domain (hermesagent.com).
export const NOUS_URL =
  /(?:https?:\/\/)?[\w.-]*(?:nousresearch\.com|nousresearch\.github\.io|hermesagent\.com)(?:\/[^\s'"`<>)\\]*)?|(?:https?:\/\/)?(?:github\.com[:/]|raw\.githubusercontent\.com\/)?NousResearch\/[\w.-]+(?:[/#][^\s'"`<>)\\]*)?|discord\.gg\/NousResearch/gi

// Shipped sources: code and data under src/ and electron/, and apps/shared/src
// (as ../shared/src/…: the renderer and main bundle it), minus tests, test
// fixtures (src/test/) and the non-Spanish catalogs, whole (xx.ts) or split by
// topic since v1.0 (xx_topic.ts); the app runs in Spanish (directive #17).
export const SCANNED_ROOTS = ['src', 'electron', '../shared/src']

export function isScanned(rel) {
  if (!/^(src|electron|\.\.\/shared\/src)\//.test(rel)) return false
  if (!/\.(ts|tsx|js|mjs|cjs|json|html)$/.test(rel)) return false
  if (/\.(test|spec)[.-]/.test(rel) || rel.split('/').includes('__tests__')) return false
  if (rel.startsWith('src/test/')) return false
  if (/^src\/i18n\/(intro-)?[a-z]{2}(-[a-z]+)?(_\w+)?\.ts$/.test(rel) && !/\/(intro-)?es(_\w+)?\.ts$/.test(rel)) return false

  return true
}

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name.startsWith('.')) continue
    const full = path.join(dir, entry.name)

    if (entry.isDirectory()) walk(full, out)
    else out.push(full)
  }

  return out
}

export function nousUrls(text) {
  return [...text.matchAll(NOUS_URL)].map(m => m[0])
}

/** Every NOUS_URL match in the shipped sources of `appDir` after `patches`, as "path\turl" keys. */
export function builtNousUrls(appDir, patches) {
  const patched = computePatchedFiles(appDir, patches)
  const hits = []

  for (const root of SCANNED_ROOTS) {
    if (!fs.existsSync(path.join(appDir, root))) continue

    for (const file of walk(path.join(appDir, root)).sort()) {
      const rel = path.relative(appDir, file).split(path.sep).join('/')

      if (!isScanned(rel)) continue
      const text = (patched.get(rel) ?? fs.readFileSync(file)).toString('utf8')

      for (const url of nousUrls(text)) hits.push(`${rel}\t${url}`)
    }
  }

  return hits.sort()
}

export function readInventory(file = INVENTORY) {
  const [header, ...lines] = fs.readFileSync(file, 'utf8').split('\n').filter(Boolean)
  const columns = header.split('\t')

  return lines.map(line => {
    const cells = line.split('\t')

    assert.equal(cells.length, columns.length, `malformed inventory row: ${line}`)

    return Object.fromEntries(columns.map((c, i) => [c, cells[i]]))
  })
}

const rows = readInventory()
const patches = allPatches()

test('every inventory row is complete and classified', () => {
  for (const row of rows) {
    assert.match(row.decision, /^[abc]$/, row.url)
    assert.match(row.in_build, /^(sí|no)$/, row.url)
    assert.ok(row.what.length > 5 && row.reason.length > 10, `${row.path}: ${row.url}`)
    // Reapointed or removed links never ship; kept ones always do.
    if (row.decision === 'a') assert.equal(row.in_build, 'no', `${row.path}: ${row.url}`)
    if (row.decision === 'c') assert.equal(row.in_build, 'sí', `${row.path}: ${row.url}`)
    assert.deepEqual(nousUrls(row.url), [row.url], `inventory url must be exactly one NOUS_URL match: ${row.url}`)
  }
})

test('the built app carries exactly the Nous/Hermes links the inventory keeps, no other', () => {
  const kept = rows.filter(r => r.in_build === 'sí').map(r => `${r.path}\t${r.url}`).sort()
  const built = builtNousUrls(APP_DIR, patches)
  const unexpected = [...built]
  const stale = []

  for (const key of kept) {
    const at = unexpected.indexOf(key)

    if (at < 0) stale.push(key)
    else unexpected.splice(at, 1)
  }

  assert.deepEqual(
    unexpected,
    [],
    'Nous/Hermes link(s) not in apps/desktop-janitor/brand/inventory/nous-urls.tsv — reapoint (a), hide (b) or keep with a reason (c)'
  )
  assert.deepEqual(stale, [], 'inventory rows kept (in_build = sí) that the build no longer contains — update the inventory')
})

test('links reapointed or removed (in_build = no) are gone from the built file', () => {
  const patched = computePatchedFiles(APP_DIR, patches)

  for (const row of rows.filter(r => r.in_build === 'no')) {
    const text = (patched.get(row.path) ?? fs.readFileSync(path.join(APP_DIR, row.path))).toString('utf8')

    assert.ok(!text.includes(row.url), `${row.path} still ships ${row.url}`)
  }
})

test('a new upstream Nous link fails the scan with its file', () => {
  const planted = "const SUPPORT = 'https://portal.nousresearch.com/new-page'; const DOCS = 'https://github.com/NousResearch/hermes-agent/wiki'"

  assert.deepEqual(nousUrls(planted), ['https://portal.nousresearch.com/new-page', 'https://github.com/NousResearch/hermes-agent/wiki'])
  assert.deepEqual(nousUrls("appId 'com.nousresearch.hermes' and https://github.com/reck74/Janitor-Agent/releases"), [])
  assert.ok(isScanned('src/app/new-thing.tsx'))
  assert.ok(isScanned('src/i18n/es.ts'))
  assert.ok(isScanned('src/i18n/es_first_run.ts'))
  assert.ok(!isScanned('src/i18n/de.ts'))
  assert.ok(!isScanned('src/i18n/zh-hant_settings.ts'))
  assert.ok(!isScanned('src/test/fixtures/thing.ts'))
  assert.ok(!isScanned('src/app/new-thing.test.tsx'))
  // apps/shared is bundled into both processes (F10-49); its tests are not.
  assert.ok(isScanned('../shared/src/hermes-cloud.ts'))
  assert.ok(!isScanned('../shared/src/hermes-cloud.test.ts'))
  assert.ok(!isScanned('../shared/node_modules/x/index.js'))
  assert.deepEqual(nousUrls("fetch('https://nousresearch.github.io/hermes-agent/docs/api/skills.json') and https://hermesagent.com/docs"), [
    'https://nousresearch.github.io/hermes-agent/docs/api/skills.json',
    'https://hermesagent.com/docs'
  ])
})

// ---- other brand leftovers fixed in the same task ---------------------------

const builtFiles = computePatchedFiles(APP_DIR, patches)
/** A file as the build ships it: patched, or upstream's when no patch touches it. */
const built = file => (builtFiles.get(file) ?? fs.readFileSync(path.join(APP_DIR, file))).toString('utf8')

test('download and release-notes buttons point at the fork releases', () => {
  // Since v1.0 both buttons read one module (src/components/update-status.tsx), which the
  // updates overlay and Settings ▸ About share.
  const status = built('src/components/update-status.tsx')

  assert.match(status, /const INSTALLER_URL = 'https:\/\/github\.com\/reck74\/Janitor-Agent\/releases\/latest'/)
  assert.match(status, /const RELEASE_NOTES_URL = 'https:\/\/github\.com\/reck74\/Janitor-Agent\/releases'/)
})

test('the Telegram QR flow names the bot Janitor instead of letting the backend default to "Hermes Agent"', () => {
  const source = built('src/app/messaging/telegram-qr-setup.tsx')

  assert.match(source, /startTelegramOnboarding\('Janitor', scopeProfile\)/)
  assert.doesNotMatch(source, /startTelegramOnboarding\(undefined/)
})

test('Nous account commands /login and /billing are not offered in the slash palette or /help', () => {
  const registry = JSON.parse(built('src/lib/desktop-slash-registry.json'))

  // A non-null row is an unavailable spec the live catalog never overrides
  // (desktop-slash-commands.ts: resolveDesktopCommand / REGISTRY_OFFERED_NAMES).
  assert.equal(registry['/login'], 'settings')
  assert.equal(registry['/billing'], 'settings')
  // Since v1.0 /topup, /subscription and /upgrade are retired upstream (hermes_cli/commands.py
  // RETIRED_COMMANDS: they only point at /billing) and the registry no longer lists them.
  for (const retired of ['/topup', '/subscription', '/upgrade']) {
    assert.ok(!Object.hasOwn(registry, retired), retired)
  }
})

test('the update hand-off progress and the corrupt-store notice speak Janitor', () => {
  // Since v1.0 the hand-off text lives in the updater's checkout module, not in main.ts.
  const checkout = built('electron/updater/checkout.ts')

  assert.doesNotMatch(checkout, /Updating Hermes/)
  assert.equal(checkout.split("'Actualizando Janitor: esta ventana se cerrará").length - 1, 2)
  assert.match(built('src/app/chat/sidebar/section-states.tsx'), /janitor sessions recover --source &lt;state\.db&gt; --inspect-only/)
})

// ---- D6: what needs a Nous account or shows the Hermes brand (F10-44) -------

/** Run an ESM .ts source in a sandbox: imports dropped (supply them in `globals`), exports returned. */
function runTs(source, globals, names) {
  const js = module
    .stripTypeScriptTypes(source)
    .replace(/^import [^]*?from '[^']+'\n/gm, '')
    .replace(/^export (?=(?:const|function) )/gm, '')

  return vm.runInNewContext(`${js}\n;({ ${names.join(', ')} })`, globals)
}

test('P18 patches are exact literals and introduce no "Hermes" of their own', () => {
  for (const patch of HIDDEN_SURFACE_PATCHES) {
    assert.equal(typeof patch.find, 'string', patch.id)
    assert.ok(patch.id.startsWith('P18-'), patch.id)
    // Upstream identifiers such as servedByHermesCloud() may stay; nothing adds the word.
    assert.ok(patch.replace.split('Hermes').length <= patch.find.split('Hermes').length, patch.id)
  }
})

test('backup offers no transfer to the Nous cloud: card, ⌘K row and labels', () => {
  const cloudAgents = built('src/lib/hermes-cloud-agents.ts').match(/^export const transferAvailable = .*$/m)[0]

  // Even outside a cloud-served Webapp, where upstream offers it.
  assert.equal(runTs(cloudAgents, { servedByHermesCloud: () => false }, ['transferAvailable']).transferAvailable(), false)

  const palette = runTs(built('src/app/settings/backup-palette.ts'), { Archive: 'Archive', CloudUpload: 'CloudUpload', servedByHermesCloud: () => false }, ['backupPaletteEntries'])
  const t = { settings: { backup: { backupCommand: 'Copia', transferCommand: 'Transfer' } } }

  assert.deepEqual([...palette.backupPaletteEntries(t)].map(entry => entry.id), ['backup-agent'])

  // The page renders the transfer card only through `transfer`, which is transferAvailable().
  const page = built('src/app/settings/backup-settings.tsx')

  assert.match(page, /\n {2}const transfer = transferAvailable\(\)\n/)
  assert.match(page, /\n {2}const transferSection = transfer\n {4}\?/)
  assert.equal(page.split('<TransferCard ').length, 2)

  // Labels say backup only, in both shells.
  assert.match(built('src/app/settings/index.tsx'), /label: true \|\| servedByHermesCloud\(\) \? t\.settings\.nav\.backupOnly/)
  assert.match(built('src/app/settings/settings-home.tsx'), /const cloudServed = true \|\| servedByHermesCloud\(\)/)
  assert.match(built('src/app/settings/model-settings-unified.tsx'), /title=\{t\.settings\.nav\.backupOnly/)
})

test('the catalog keys left in English (ENGLISH_FALLBACK) are only used by surfaces the build hides', () => {
  const leaves = ENGLISH_FALLBACK.flatMap(group => group.paths)
  const backup = leaves.filter(p => p.startsWith('settings.backup.')).map(p => p.slice('settings.backup.'.length))
  const others = leaves.filter(p => !p.startsWith('settings.backup.'))

  assert.deepEqual(others.sort(), ['connectorOffer.body', 'connectorOffer.heading'])

  // settings.backup.* travels as a `copy` object into these files only (maintenance.tsx reads one
  // other key by its full path).
  const page = built('src/app/settings/backup-settings.tsx')
  const views = fs.readFileSync(path.join(APP_DIR, 'src/app/settings/backup-transfer-views.tsx'), 'utf8')
  const transferStart = page.indexOf('\nfunction doneBody(')
  const transferEnd = page.indexOf('\nexport function BackupSettings(')

  assert.ok(transferStart > 0 && transferEnd > transferStart)

  for (const leaf of backup) {
    const use = new RegExp(`\\bcopy\\.${leaf}\\b`, 'g')

    for (const match of page.matchAll(use)) {
      const inTransfer = match.index > transferStart && match.index < transferEnd
      const inSection = match.index > page.indexOf('\n  const transferSection = transfer\n')

      assert.ok(inTransfer || inSection, `settings.backup.${leaf} used outside the transfer card`)
    }
  }

  // backup-transfer-views only draws pieces of the transfer card.
  assert.ok(views.length > 0)
  assert.match(page, /^import \{ AgentList, ConfirmPanel, OrgPicker, Outcome, ProgressSteps \} from '\.\/backup-transfer-views'$/m)
  assert.deepEqual(
    callersOf('./backup-transfer-views').sort(),
    ['src/app/settings/backup-settings.tsx'],
    'backup-transfer-views drawn from somewhere other than the transfer card'
  )

  // connectorOffer: the sign-in dialog's «connector» face, opened only by the backend's connector
  // nudge, which needs a guest identity (hermes_cli/free_tier_offer.py _eligible → guest_allowed),
  // and the seed turns guests off (nous.guest: false; first-run.test.mjs).
  const dialog = fs.readFileSync(path.join(APP_DIR, 'src/components/free-tier/sign-in-dialog.tsx'), 'utf8')

  for (const key of ['heading', 'body']) {
    assert.match(dialog, new RegExp(`state\\.kind === 'connector' \\? t\\.connectorOffer\\.${key} :`))
  }

  assert.deepEqual(callersOf('connectorOffer'), ['src/components/free-tier/sign-in-dialog.tsx'])
  assert.match(
    fs.readFileSync(path.join(APP_DIR, 'src/store/free-tier-sign-in.ts'), 'utf8'),
    /const connector = status\?\.connector_nudge_due_in \?\? null\n\n {2}return connector === null \? null : \{ dueIn: connector, kind: 'connector' \}/
  )
})

/** Renderer sources (no tests, no catalogs) whose text contains `needle`. */
function callersOf(needle) {
  const found = []

  for (const file of walk(path.join(APP_DIR, 'src'))) {
    const rel = path.relative(APP_DIR, file).split(path.sep).join('/')

    if (!/\.tsx?$/.test(rel) || /\.test\.tsx?$/.test(rel) || rel.startsWith('src/i18n/')) continue
    if (fs.readFileSync(file, 'utf8').includes(needle)) found.push(rel)
  }

  return found
}

test('the model picker links no Nous benchmark page; its explanation stays', () => {
  const popover = built('src/app/shell/model-picker/benchmark-help-popover.tsx')
  const open = popover.indexOf('{false && (\n        <a\n')
  const close = popover.indexOf('        </a>\n        )}\n      </ModelPickerPortal>')

  assert.ok(open > 0 && close > open, 'bench link not wrapped')
  assert.ok(popover.slice(open, close).includes('portal.nousresearch.com/bench'))
  assert.ok(popover.indexOf('{copy.taskRankingsBody}') < open)
})

test('Bot Screen stays local: only the Nous-managed variant is hidden (decision D6, 2026-12-14)', () => {
  const portal = built('src/plugins/hermes-bots/screen-portal.tsx')
  const start = portal.indexOf('export function portalTone(')
  const portalTone = runTs(portal.slice(start, portal.indexOf('\n}\n', start) + 3), { leaseHeldBy: () => false }, ['portalTone']).portalTone

  // A self-managed host keeps upstream's answers (the F10-44 «always unsupported» is gone).
  assert.equal(portalTone({ installed: true, running: true, supported: true }, null), 'live')
  assert.equal(portalTone({ installed: false, running: false, supported: true }, null), 'missing')
  assert.equal(portalTone({ installed: true, running: false, supported: true }, null), 'off')

  // Every surface reads its tone here: a managed bot's is «unsupported», which each draws as nothing.
  assert.match(
    portal,
    /tone: isManagedBackend\(bot\) \? \('unsupported' as PortalTone\) : portalTone\(status, state\?\.lease \?\? null, state\?\.viewer \?\? null, state\?\.unavailable\)/
  )
  for (const file of [
    'src/plugins/hermes-bots/screen-hero.tsx',
    'src/app/agent-settings/overview.tsx',
    'src/app/chat/sidebar/portal/portal-agent-screen.tsx'
  ]) {
    assert.match(fs.readFileSync(path.join(APP_DIR, file), 'utf8'), /tone === 'unsupported'/, file)
  }

  // Every door (menus, ⌘K, hero, auto-open) opens through openBotScreen, which refuses a managed bot.
  const open = built('src/plugins/hermes-bots/screen-open.tsx')
  assert.match(open, /export function openBotScreen\(bot: RosterRow, meta\?: BotMeta \| null\): void \{\n[^\n]*\n {2}if \(isManagedBackend\(bot\)\) \{\n[^\n]*portalUnsupported[^\n]*\n\n {4}return\n {2}\}\n/)
  assert.match(open, /import \{ displayRequest, type DisplayStatus, isManagedBackend \} from '\.\/screen-connection'/)

  // The two «Abrir pantalla» menus skip a managed bot only; the ⌘K row is upstream's again.
  assert.match(built('src/plugins/hermes-bots/bot-row.tsx'), /\{!isManagedBackend\(bot\) && \(<>\n\s+<ContextMenuItem onSelect=\{\(\) => openBotScreen\(bot, meta\)\}>/)
  assert.match(built('src/app/chat/sidebar/portal/portal-bot-agent-items.tsx'), /\{!isManagedBackend\(bot\) && \(<>\n\s+<kit\.Item onSelect=\{\(\) => void openAgentScreen\(/)
  assert.match(built('src/plugins/hermes-bots/plugin.tsx'), /\n {6}if \(!route\) \{\n {8}return\n {6}\}\n\n {6}disposeScreenCommand = ctx\.register\(\{\n/)

  // The local screen's Spanish names the feature «Pantalla» and never Hermes.
  const screenEs = fs.readFileSync(path.resolve(path.dirname(INVENTORY), '..', 'plugin-locales', 'hermes-bots.es.mjs'), 'utf8')
  const block = screenEs.slice(screenEs.indexOf('\n  screen: {'), screenEs.indexOf('\n  },', screenEs.indexOf('\n  screen: {')))
  assert.match(block, /title: 'Pantalla'/)
  assert.doesNotMatch(block, /Hermes/)
})

test('shared metrics are hidden everywhere and the app can never switch them on (decision D6, 2026-12-14)', async () => {
  const store = runTs(built('src/store/shared-metrics.ts').replace(/^export (?=async function )/gm, ''), { atom: value => ({ value }) }, [
    'sharedMetricsOfferPending',
    'saveSharedMetricsConsent',
    'SHARED_METRICS_CHOICES'
  ])

  // Nothing ever counts as an open offer: strip, dialog, redesign card and tray all ask this.
  for (const consent of [null, { decided: false, enabled: false, send: false }, { decided: true, enabled: false, send: false }]) {
    assert.equal(store.sharedMetricsOfferPending(consent), false, JSON.stringify(consent))
  }

  for (const file of [
    'src/components/shared-metrics/consent-strip.tsx',
    'src/components/shared-metrics/consent-dialog.tsx',
    'src/store/usage-stats-offer.ts'
  ]) {
    assert.match(fs.readFileSync(path.join(APP_DIR, file), 'utf8'), /sharedMetricsOfferPending\(/, file)
  }

  // Every write the app makes (each answer goes through saveSharedMetricsConsent) is «off».
  const sent = []
  const request = async (method, params) => {
    sent.push([method, params])

    return { decided: true, enabled: params.enabled, send: params.send }
  }

  await store.saveSharedMetricsConsent(request, store.SHARED_METRICS_CHOICES.share, { firstRun: true })
  await store.saveSharedMetricsConsent(request, { enabled: true, send: true })
  assert.deepEqual(JSON.parse(JSON.stringify(sent)), [
    ['shared_metrics.set', { enabled: false, send: false, first_run: true }],
    ['shared_metrics.set', { enabled: false, send: false, first_run: false }]
  ])
  assert.deepEqual(
    callersOf("'shared_metrics.set'").concat(callersOf('"shared_metrics.set"')),
    ['src/store/shared-metrics.ts'],
    'another renderer path writes the opt-ins'
  )

  // First-run guide: no question and no «es opcional» line; Settings ▸ Privacy: no switch.
  const guide = built('src/components/onboarding/guide.tsx')
  assert.match(guide, /\{false && <p className="text-sm text-muted-foreground">\{copy\.privacy\}<\/p>\}/)
  assert.match(guide, /\{false && consent\?\.decided === false && \(/)
  assert.match(built('src/app/settings/config-settings.tsx'), /showSharedMetrics: false && !hasOwner/)
  assert.deepEqual(callersOf('<SharedMetricsSettings />').sort(), ['src/app/settings/config-settings.tsx', 'src/app/settings/portal-safety-fields.tsx'])
  assert.match(built('src/app/settings/config-settings.tsx'), /usageStats=\{showSharedMetrics\}/)
})

test('Settings links neither Hermes docs nor upstream builds', () => {
  const home = built('src/app/settings/settings-home.tsx')

  assert.match(home, /\.\.\.\(false\n\s+\? \[\n\s+\{\n\s+id: 'documentation' as const,/)
  assert.match(built('src/app/settings/index.tsx'), /false && <Button onClick=\{\(\) => openExternalLink\(DOCS_URL\)\}/)
})

test('Settings ▸ About offers no update channel: no selector, no badge, no upstream download (decision D6, 2026-12-14)', () => {
  const row = built('src/app/settings/update-channel-row.tsx')

  assert.match(row, /export function UpdateChannelRow\(_props: UpdateChannelRowProps = \{\}\): ReactElement \| null \{\n[^\n]*\n {2}return null\n\}\n/)
  // Upstream's selector (stable / canary / main) and its downloads survive only in the renamed body.
  assert.equal(row.split('export function UpstreamUpdateChannelRow(').length - 1, 1)
  for (const [file, content] of builtFiles) {
    if (file !== 'src/app/settings/update-channel-row.tsx') assert.ok(!content.toString('utf8').includes('UpstreamUpdateChannelRow'), file)
  }

  // About still mounts UpdateChannelRow (now empty) and keeps Janitor's own update rows.
  const about = built('src/app/settings/about-settings.tsx')
  assert.equal(about.split('<JanitorAutoUpdateRow />').length - 1, 2)
  assert.match(about, /<UpdateChannelRow \/>/)
})

test('Capabilities lists no upstream catalog: no feed download, no official skills, no «submit a mod»', () => {
  const data = built('src/app/capabilities/catalog/catalog-data.ts')

  assert.match(data, /queryFn: async \(\): Promise<CatalogEntry\[\]> => \[\],/)
  assert.doesNotMatch(data, /queryFn: \(\) => fetchCatalog\(kind\)/)
  assert.match(built('src/app/capabilities/catalog/skill-catalog.tsx'), /\.filter\(\(\) => false\) \/\/ Janitor build/)

  const developer = built('src/app/capabilities/catalog/catalog-developer.tsx')
  const open = developer.indexOf('{false && (<>')
  const close = developer.indexOf('</>)}')

  assert.ok(open > 0 && close > open)
  assert.ok(developer.slice(open, close).includes('SUBMIT_MOD_URL'))
  // The management actions (install from a Git URL) stay outside the hidden banner.
  assert.ok(developer.indexOf('{actions && ') > close)
})
