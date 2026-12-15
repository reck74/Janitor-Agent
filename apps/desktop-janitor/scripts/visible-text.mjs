// What the user reads outside the i18n catalogs, as the build ships it
// (directive #17). Two scans over the PATCHED sources, both built on the
// literal classifier of ts-literals.mjs (never a text grep):
//
//   - spanishHermes: every string/template literal in apps/desktop/src
//     .ts/.tsx that reads as Spanish and still names Hermes. The catalog guard
//     (brand.test.mjs) only sees the files CATALOG_FILES lists; this one sees
//     the rest, so Spanish copy written by hand next to a component
//     (src/app/capabilities/page-copy.ts, v1.0.4) cannot slip through.
//   - electronHermes: every literal in apps/desktop/electron that names Hermes
//     and sits where Electron shows it: an argument of dialog.show*, a
//     Notification, a window/tray title or tooltip, a menu template, a boot or
//     update progress call, or the value of a key those read (title, message,
//     detail, label, buttons, body, errorDescription…).
//
// Both return { file, line, text, path, calls } records; the tests compare
// them against brand/visible-exceptions.mjs, where each kept literal carries
// its reason.

import fs from 'node:fs'
import path from 'node:path'

import { ALLOWLIST } from '../brand/catalog-rules.mjs'

import { computePatchedFiles } from './patch-engine.mjs'
import { classifyLiterals, literalText } from './ts-literals.mjs'

// "Hermes" as the product name, or `hermes <subcommand>` as a command to type.
export const VISIBLE_HERMES = /\bHermes\b|(?<![\w./~@$-])hermes(?= [a-z][\w-]*)/

// Spanish detection for one literal. The app's Latin-script languages are en,
// es, fr and de: a literal is Spanish when it has a Spanish-only mark (ñ ¿ ¡),
// or a word only Spanish uses among them, or three short words Spanish shares
// with the others (y, o, que, con…) — and no letter or word that only French,
// German or English use. Short Spanish without any of those ("Abrir X") is the
// known blind spot; the catalog guard covers the catalogs whole.
const SPANISH_ONLY_WORDS = new Set(
  (
    'el los las del unos unas para está están puede pueden tus usted estos estas ese esa aquí allí ' +
    'también sólo más cómo qué cuando desde hasta otra otro vuelve inténtalo intenta abre abrir usa ' +
    'usar iniciar sesión ajustes equipo ningún ninguna todavía porque nada algo todo toda todos ' +
    'puedes quieres tienes necesita necesitas instala instalar actualiza actualizar reinicia ' +
    'reiniciar cierra cerrar vuelve volver desde mientras'
  ).split(' ')
)
const SHARED_WORDS = new Set(['y', 'o', 'no', 'es', 'con', 'lo', 'que', 'si', 'solo', 'son', 'sin', 'una', 'pero', 'esta', 'este', 'tu', 'ya', 'hay', 'en', 'de', 'la', 'a', 'se'])
const NOT_SPANISH =
  /[àâèêëîïôùûçœæßäöÄÖÜ]|(?<!\p{L})(?:vous|votre|vos|les|des|est|et|une|du|au|aux|ne|pas|il|elle|cette|cet|quand|autre|été|sur|dans|avec|pour|puis|und|der|die|das|ist|nicht|sie|ihr|the|and|your|you|is|are|with|to)(?!\p{L})/iu

export function looksSpanish(text) {
  if (/[ñÑ¿¡]/.test(text)) return true
  if (NOT_SPANISH.test(text)) return false

  const words = text.toLowerCase().match(/[a-záéíóúüñ]+/g) ?? []

  return words.some(w => SPANISH_ONLY_WORDS.has(w)) || words.filter(w => SHARED_WORDS.has(w)).length >= 3
}

/** `text` with the catalog's allowlisted substrings (Hermes Cloud, HERMES_*, hermes://…) blanked. */
export function maskAllowlisted(text) {
  return ALLOWLIST.reduce((out, entry) => out.replace(entry.pattern, m => ' '.repeat(m.length)), text)
}

// Callees whose arguments Electron puts on screen (last segment of the call chain).
export const DISPLAY_CALLS = new Set([
  'showMessageBox',
  'showMessageBoxSync',
  'showErrorBox',
  'showSaveDialog',
  'showSaveDialogSync',
  'showOpenDialog',
  'showOpenDialogSync',
  'new Notification',
  'setTitle',
  'setToolTip',
  'buildFromTemplate',
  // Boot progress (the onboarding overlay prints its message verbatim) and
  // update progress (the updates overlay).
  'advanceBootProgress',
  'progress',
  'emitProgress',
  'emitUpdateProgress',
  'onProgress'
])

// Keys whose value those surfaces read: dialog/notification options, menu
// items, BrowserWindow titles, progress payloads, the renderer error page.
export const DISPLAY_KEYS = new Set(['title', 'message', 'detail', 'label', 'buttons', 'body', 'errorDescription', 'checkboxLabel', 'toolTip', 'tooltip'])

const leafKey = literalPath => {
  const segments = literalPath.replace(/~\d+$/, '').replace(/\[\d+\]/g, '').split('.')

  return segments[segments.length - 1] ?? ''
}

export function isDisplaySink(literal) {
  return literal.calls.some(call => DISPLAY_CALLS.has(call.startsWith('new ') ? call : call.split('.').pop())) || DISPLAY_KEYS.has(leafKey(literal.path))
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

// Shipped code only: no tests, test helpers, fixtures or non-Spanish catalogs.
export function isShippedSource(rel) {
  if (!/\.(ts|tsx|mts|mjs)$/.test(rel)) return false
  if (/\.(test|spec|test-helpers)\.|\.test-d\./.test(rel) || rel.split('/').some(part => ['__tests__', 'fixtures', 'test'].includes(part))) return false
  if (rel.includes('-native-fixture/')) return false

  return true
}

/** Every literal of the shipped `root` (src or electron) of `appDir`, after `patches`. */
export function builtLiterals(appDir, patches, root) {
  const patched = computePatchedFiles(appDir, patches)
  const out = []

  for (const full of walk(path.join(appDir, root)).sort()) {
    const file = path.relative(appDir, full).split(path.sep).join('/')

    if (!isShippedSource(file)) continue
    const source = (patched.get(file) ?? fs.readFileSync(full)).toString('utf8')

    for (const literal of classifyLiterals(source, { jsx: file.endsWith('.tsx') }).values) {
      out.push({
        file,
        line: source.slice(0, literal.start).split('\n').length,
        text: literalText(source, literal),
        path: literal.path,
        calls: literal.calls
      })
    }
  }

  return out
}

/** Spanish literals of src/ that still name Hermes once the allowlisted names are masked. */
export function spanishHermes(literals) {
  return literals.filter(l => looksSpanish(l.text) && VISIBLE_HERMES.test(maskAllowlisted(l.text)))
}

/** electron/ literals that name Hermes where Electron shows them. */
export function electronHermes(literals) {
  return literals.filter(l => isDisplaySink(l) && VISIBLE_HERMES.test(maskAllowlisted(l.text)))
}

/** Split `found` against `exceptions` ({ file, text, reason }): what is new, and which exceptions match nothing. */
export function againstExceptions(found, exceptions) {
  const key = item => `${item.file}\t${item.text}`
  const allowed = new Set(exceptions.map(key))
  const seen = new Set(found.map(key))

  return {
    unexpected: found.filter(item => !allowed.has(key(item))).map(item => `${item.file}:${item.line}  ${JSON.stringify(item.text)}`),
    stale: exceptions.filter(item => !seen.has(key(item))).map(item => `${item.file}  ${JSON.stringify(item.text)}`)
  }
}
