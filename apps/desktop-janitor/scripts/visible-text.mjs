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

import { ALLOWLIST, CATALOG_FILES, CATALOG_SCOPES } from '../brand/catalog-rules.mjs'

import { computePatchedFiles } from './patch-engine.mjs'
import { classifyLiterals, constRange, literalText, scopedValues } from './ts-literals.mjs'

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
    'reiniciar cierra cerrar vuelve volver desde mientras cargando'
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
  if (rel.includes('-native-fixture/') || /test-harness|\.fixture\./.test(rel)) return false

  return true
}

/** Every literal of the shipped `root` (src or electron) of `appDir`, after `patches`. */
export function builtLiterals(appDir, patches, root) {
  const patched = computePatchedFiles(appDir, patches)
  const out = []

  for (const full of walk(path.join(appDir, root)).sort()) {
    const file = path.relative(appDir, full).split(path.sep).join('/')

    if (!isShippedSource(file)) continue
    const source = (patched.get(file) ?? fs.readFileSync(full)).toString('utf8').replace(/\r\n/g, '\n')

    for (const literal of classifyLiterals(source, { jsx: file.endsWith('.tsx') }).values) {
      out.push({
        file,
        line: source.slice(0, literal.start).split('\n').length,
        start: literal.start,
        text: literalText(source, literal),
        path: literal.path,
        calls: literal.calls,
        ...(literal.jsxText ? { jsxText: true } : {})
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

/**
 * Split `found` against `exceptions` ({ file, text, reason }): what is new, and
 * which exceptions match nothing. An exception whose `file` ends in `/` covers
 * every file under that folder; `text: '*'` covers every literal of the file(s).
 * Texts are compared trimmed (JSX text keeps its indentation in the source).
 */
export function againstExceptions(found, exceptions) {
  const covers = (exception, item) =>
    (exception.file.endsWith('/') ? item.file.startsWith(exception.file) : item.file === exception.file) &&
    (exception.text === '*' || exception.text.trim() === item.text.trim())

  return {
    unexpected: found
      .filter(item => !exceptions.some(exception => covers(exception, item)))
      .map(item => `${item.file}:${item.line}  ${JSON.stringify(item.text.trim())}`),
    stale: exceptions
      .filter(exception => !found.some(item => covers(exception, item)))
      .map(exception => `${exception.file}  ${JSON.stringify(exception.text)}`)
  }
}

// ---- renderer: brand words and English where the user reads them (F10-49b) ----
//
// The catalogs are guarded by key (spanish.test.mjs). What a first launch still
// showed in English or with Hermes was text written straight into components:
// JSX text, `aria-label`/`title`/`placeholder` attributes, `label`/`title`/
// `description` fields of option lists, palette rows and theme presets, and
// default names held in constants. These scans see exactly that.

// JSX attributes that are read by the user or by a screen reader.
export const VISIBLE_ATTRS = new Set([
  'aria-label',
  'aria-description',
  'aria-valuetext',
  'title',
  'placeholder',
  'label',
  'alt',
  'description',
  'tooltip',
  'hint',
  'heading',
  'subtitle',
  'meta',
  'detail',
  'emptyText',
  'emptyLabel',
  'confirmLabel',
  'cancelLabel'
])

// Object fields that option lists, palette rows, menus, toasts and presets render.
export const VISIBLE_FIELDS = new Set([
  'label',
  'title',
  'description',
  'placeholder',
  'tooltip',
  'hint',
  'heading',
  'subtitle',
  'meta',
  'detail',
  'ariaLabel',
  'emptyLabel',
  'emptyText',
  'actionLabel',
  'buttonLabel',
  'confirmLabel',
  'cancelLabel'
])

const LOCALES = '(?:en|fr|de|ja|zh|zh-hant|zhHant|zhhant|zh-CN|zh-TW|zh-Hant|ru|ar|it|pt|ko)'
// A path segment that names another language: `fr.title`, `copy.de[0]`.
const OTHER_LOCALE_PATH = new RegExp(`(?:^|\\.)${LOCALES}(?:$|[.~[])`)
// `const fr: Copy = {…}` / `export const zhHant = {…}` in per-language copy files.
const OTHER_LOCALE_CONST = new RegExp(`^${LOCALES}(?:[A-Z]\\w*)?$`)

/** Non-Spanish whole-file catalogs (`src/i18n/fr.ts`, `fr_settings.ts`, `redesign/de.ts`). */
export function isOtherLocaleCatalog(file) {
  return /^src\/i18n\/(?:[\w-]+\/)?(?:intro-)?[a-z]{2}(?:-[a-z]+)?(?:_\w+)?\.ts$/.test(file) && !/\/(?:intro-)?es(?:_\w+)?\.ts$/.test(file)
}

/** [start, end) ranges of `const <other locale> … = {…}` objects in `source`. */
export function otherLocaleRanges(source, options = {}) {
  const ranges = []

  for (const match of source.matchAll(/^(?:export )?const (\w+)\b[^=\n]*= \{/gm)) {
    if (!OTHER_LOCALE_CONST.test(match[1])) continue
    const range = constRange(source, match[1], options)

    if (range) ranges.push(range)
  }

  return ranges
}

const leafOf = literalPath => {
  const segments = literalPath.replace(/~\d+$/, '').replace(/\[\d+\]/g, '').split('.')

  return segments[segments.length - 1] ?? ''
}

/** Where a renderer literal sits: 'jsx-text', 'attr', 'field' or null (not a display position). */
export function rendererPosition(literal) {
  if (literal.jsxText) return 'jsx-text'

  const leaf = leafOf(literal.path)

  if (leaf.startsWith('@')) return VISIBLE_ATTRS.has(leaf.slice(1)) ? 'attr' : null

  return VISIBLE_FIELDS.has(leaf) ? 'field' : null
}

// English words a UI string is made of. A literal reads as English when it has
// one of them, no Spanish (looksSpanish) and is not a key, an id or code.
const ENGLISH_WORDS = new Set(
  (
    'the an and or of to in on off for with from by at as is are be been was were it its this that these those ' +
    'your you our we my all any not none more less new open close show hide add remove delete edit save cancel ' +
    'create rename move copy paste cut undo redo reset reload refresh retry back next done ok yes skip continue ' +
    'search find filter sort select choose pick clear clean enable disable enabled disabled toggle collapse expand ' +
    'minimize maximize restore resize scroll left right up down top bottom start stop run pause resume send share ' +
    'import export install uninstall update upgrade sign signed login logout connect connected disconnected ' +
    'loading failed warning unknown default custom settings setting agent agents session sessions ' +
    'message messages window windows sidebar tab tabs layout mode status bar logs profile profiles ' +
    'theme themes model models memory provider providers voice keyboard shortcuts shortcut ' +
    'account accounts keys key managed shared view views random artwork invert orange yellow green cyan blue ' +
    'purple red pink white black gray grey light dark contrast deep warm cool pure clean neon slate soothing ' +
    'pastels glass gold navy original look focused minimal developer imported files folder folders context ' +
    'actions action options option more reaction reference diagram tasks task running ready available ' +
    'unavailable overview here there now later today never always only also just than then when while how what ' +
    'which who why where'
  ).split(' ')
)

export function looksEnglish(text) {
  const t = text.replace(/\$\{…\}/g, ' ').replace(/&[a-z]+;/g, ' ').trim()

  if (!/[a-z]{2}/.test(t) || looksSpanish(t)) return false
  // i18n keys (`settings.mcp.reloadFailed`), ids and slugs, URLs, paths, CSS, code.
  if (/^[\w$-]+(?:[.:/][\w$-]+)+$/.test(t) || /^[a-z0-9_-]+$/.test(t)) return false
  if (/^(?:https?:|mailto:|#|\.{0,2}\/|--|var\()/.test(t) || /[{};=<>]/.test(t)) return false

  const words = t.toLowerCase().match(/[a-z]+/g) ?? []

  return words.some(w => ENGLISH_WORDS.has(w))
}

// Brand words a user must not read: the product name and the vendor. «Nous
// Portal» is a provider Janitor keeps visible (decision, plan 2.8).
export const VISIBLE_BRAND = /\bHermes\b|\bNous\b/

export function maskBrandAllowlist(text) {
  return maskAllowlisted(text).replace(/Nous Portal/g, m => ' '.repeat(m.length))
}

/** Renderer literals of the shipped src/, minus other languages' copy, with their position. */
export function rendererLiterals(appDir, patches) {
  const patched = computePatchedFiles(appDir, patches)
  const out = []
  const ranges = new Map()

  for (const literal of builtLiterals(appDir, patches, 'src')) {
    if (isOtherLocaleCatalog(literal.file) || OTHER_LOCALE_PATH.test(literal.path)) continue

    if (!ranges.has(literal.file)) {
      const source = (patched.get(literal.file) ?? fs.readFileSync(path.join(appDir, literal.file))).toString('utf8').replace(/\r\n/g, '\n')

      ranges.set(literal.file, { source, list: otherLocaleRanges(source, { jsx: literal.file.endsWith('.tsx') }) })
    }

    const { list } = ranges.get(literal.file)

    if (list.some(([s, e]) => literal.start >= s && literal.start < e)) continue
    out.push({ ...literal, position: rendererPosition(literal) })
  }

  return out
}

/** Brand words in a display position, or in any short literal (a default name, an app name). */
export function rendererBrand(literals) {
  // Catalog files: Hermes is the P6 guard's (brand.test.mjs), Nous is catalogNous's.
  const catalogs = new Set(CATALOG_FILES)

  return literals.filter(l => {
    if (catalogs.has(l.file)) return false

    const text = maskBrandAllowlist(l.text)

    if (!VISIBLE_BRAND.test(text)) return false
    if (l.position) return true

    // Outside a display position only a short, name-like literal counts: logs, ids and
    // sentences in thrown errors are other inventories' business.
    return text.trim().split(/\s+/).length <= 3 && !/[_/:.]/.test(text) && !/^\S*-\S*$/.test(text.trim()) && !l.calls.some(c => /(?:^|\.)(?:log|warn|debug|info|error)$|Error$/.test(c))
  })
}

/** English in a display position. */
export function rendererEnglish(literals) {
  // Catalog files are checked key by key against English (spanish.test.mjs).
  const catalogs = new Set(CATALOG_FILES)

  return literals.filter(l => l.position && !catalogs.has(l.file) && looksEnglish(l.text))
}

/**
 * «Nous» in the Spanish catalogs as the build ships them (every CATALOG_FILES
 * value in its Spanish scope), «Nous Portal» aside: { file, path, text }.
 * The catalog guard only forbids Hermes; Nous account, credits and support
 * flows must be hidden (plan 2.2), so each remaining mention is either
 * reworded by a build rule or declared, by key prefix, with the switch that
 * hides its surface (brand/visible-exceptions.mjs CATALOG_NOUS_EXCEPTIONS).
 */
export function catalogNous(appDir, patches) {
  const patched = computePatchedFiles(appDir, patches)
  const out = []

  for (const file of CATALOG_FILES) {
    const source = (patched.get(file) ?? fs.readFileSync(path.join(appDir, file))).toString('utf8').replace(/\r\n/g, '\n')
    const scope = CATALOG_SCOPES[file]

    for (const literal of scopedValues(source, scope)) {
      const text = literalText(source, literal)

      if (/\bNous\b/.test(text.replace(/Nous Portal/g, ''))) {
        out.push({ file, path: literal.path.replace(/~\d+$/, ''), line: source.slice(0, literal.start).split('\n').length, text })
      }
    }
  }

  return out
}

/** Split catalogNous hits against { file, prefix, reason } exceptions (prefix of the key path). */
export function nousAgainstExceptions(found, exceptions) {
  const covers = (exception, item) => exception.file === item.file && (item.path === exception.prefix || item.path.startsWith(exception.prefix))

  return {
    unexpected: found
      .filter(item => !exceptions.some(exception => covers(exception, item)))
      .map(item => `${item.file}:${item.line}  ${item.path} = ${JSON.stringify(item.text)}`),
    stale: exceptions
      .filter(exception => !found.some(item => covers(exception, item)))
      .map(exception => `${exception.file}  ${exception.prefix}`)
  }
}
