// P10: Spanish for catalog leaves upstream left in English (or got wrong),
// plus the enforced "Spanish everywhere" check over the final catalog. Pure
// functions over source text; the patch engine decides when to write.
//
// Since v1.0 the Spanish catalog is a partial overlay: es.ts composes ~35
// es_*.ts modules and defineLocale() merges the result over English, so a key
// es lacks renders in English without any error. P10 therefore does not edit
// the module that owns a key: it appends one object with every override to
// es.ts and merges it over `esOverrides` (`export const es = …`). Each
// override is checked against the composed catalogs (ts-literals.mjs
// linkCatalog), wherever upstream keeps the key.

import fs from 'node:fs'
import path from 'node:path'

import { ENGLISH_FALLBACK, ES_OVERRIDES, IDENTICAL_PATHS } from '../brand/catalog-overrides.mjs'

import { linkCatalog } from './ts-literals.mjs'

const IDENT = /^[A-Za-z_$][\w$]*$/

export const ES_FILE = 'src/i18n/es.ts'
export const EN_FILE = 'src/i18n/en.ts'
export const OVERRIDES_CONST = 'janitorEsOverrides'

// The line P10 replaces; the merge keeps upstream's defineLocale() call.
export const ES_EXPORT = 'export const es = defineLocale(esOverrides)'

export function quoteTs(value) {
  return `'${value.replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/\n/g, '\\n')}'`
}

/** readSource for apps/desktop on disk, with some files replaced by `texts`. */
export function sourceReader(appDir, texts = {}) {
  return file => {
    if (file in texts) return texts[file]
    const full = path.join(appDir, file)

    return fs.existsSync(full) ? fs.readFileSync(full, 'utf8') : null
  }
}

const basePath = p => p.replace(/~\d+$/, '')

/** Text of one leaf: its literals in order, joined with ' | ' (functions with a ternary have several). */
function leafTexts(values) {
  const map = new Map()

  for (const value of values) {
    const key = basePath(value.path)

    map.set(key, map.has(key) ? `${map.get(key)} | ${value.text}` : value.text)
  }

  return map
}

export function linkEnglish(readSource) {
  return linkCatalog(readSource, EN_FILE, 'en')
}

export function linkSpanish(readSource) {
  return linkCatalog(readSource, ES_FILE, 'esOverrides')
}

/** The text an override's `es` renders to, as the catalog shows it (functions: their literals). */
export function overrideText(override) {
  if (typeof override.es === 'string') return override.es

  const source = `const x = { v: ${override.es.toString()} }`

  return linkCatalog(() => source, 'x.ts', 'x')
    .values.map(v => v.text)
    .join(' | ')
}

// Split an override path into its real keys: a key may hold a dot
// ('composer.dictate'), so the split follows the key paths English has.
function splitPath(full, keySet) {
  const parts = full.split('.')

  const search = (from, prefix) => {
    if (from === parts.length) return []

    for (let to = from + 1; to <= parts.length; to++) {
      const key = parts.slice(from, to).join('.')
      const here = prefix ? `${prefix}.${key}` : key

      if (!keySet.has(here)) continue
      const rest = search(to, here)

      if (rest) return [key, ...rest]
    }

    return null
  }

  return search(0, '')
}

function renderValue(value) {
  return typeof value === 'string' ? quoteTs(value) : value.toString()
}

function renderTree(tree, indent) {
  const pad = '  '.repeat(indent)
  const lines = Object.entries(tree).map(([key, value]) => {
    const name = IDENT.test(key) ? key : quoteTs(key)

    return value && typeof value === 'object' && !value.__leaf
      ? `${pad}${name}: ${renderTree(value, indent + 1)}`
      : `${pad}${name}: ${renderValue(value.__leaf ? value.value : value)}`
  })

  return `{\n${lines.join(',\n')}\n${'  '.repeat(indent - 1)}}`
}

/**
 * Apply `overrides` to `source` (es.ts as the build has it so far). Throws
 * one error listing every override whose anchor no longer holds:
 *   - English (composed en.ts) must still read `en` at `path`;
 *   - Spanish (composed es.ts) must lack the key, or read `from` (defaults to
 *     `en`: an untranslated copy). Anything else means upstream translated or
 *     changed it: drop or revise the override.
 */
export function applyCatalogOverrides(source, readSource, overrides = ES_OVERRIDES) {
  const read = file => (file === ES_FILE ? source : readSource(file))
  const english = linkEnglish(read)
  const spanish = linkSpanish(read)
  const englishText = leafTexts(english.values)
  const spanishText = leafTexts(spanish.values)
  const spanishKeys = new Set(spanish.keys.map(k => k.path))
  const englishKeys = new Set(english.keys.map(k => k.path))
  const problems = []
  const tree = {}
  const edits = []

  for (const override of overrides) {
    const currentEnglish = englishText.get(override.path)

    if (!englishKeys.has(override.path)) {
      problems.push(`${override.path}: en.ts no longer has this key`)
      continue
    }

    if (currentEnglish !== override.en) {
      problems.push(
        `${override.path}: en.ts now reads ${JSON.stringify(currentEnglish)} (override pinned ${JSON.stringify(override.en)}) — review the Spanish`
      )
      continue
    }

    if (spanishKeys.has(override.path)) {
      const expected = override.from ?? override.en
      const current = spanishText.get(override.path)

      if (current !== expected) {
        problems.push(
          `${override.path}: es.ts now reads ${JSON.stringify(current)} (override expected ${JSON.stringify(expected)}) — upstream changed or translated it; drop or revise the override`
        )
        continue
      }
    }

    // An untranslated value es.ts itself holds is rewritten in place, so the
    // P6 guard never sees dead English (or "Hermes") under the merged copy.
    const own = spanish.values.filter(v => basePath(v.path) === override.path)

    if (own.length === 1 && own[0].file === ES_FILE && own[0].kind === 'string' && typeof override.es === 'string') {
      edits.push([own[0].start, own[0].end, quoteTs(override.es)])
      continue
    }

    const keys = splitPath(override.path, englishKeys)

    if (!keys) {
      problems.push(`${override.path}: cannot split it into en.ts keys`)
      continue
    }

    let node = tree

    for (const key of keys.slice(0, -1)) node = node[key] ??= {}
    node[keys.at(-1)] = { __leaf: true, value: override.es }
  }

  if (source.split(ES_EXPORT).length !== 2) {
    problems.push(`${ES_FILE}: expected exactly one \`${ES_EXPORT}\``)
  }

  if (problems.length > 0) {
    throw new Error(`catalog override(s) no longer apply (apps/desktop-janitor/brand/catalog-overrides.mjs):\n${problems.map(p => `  ${p}`).join('\n')}`)
  }

  const block = [
    '// Janitor build (P10, apps/desktop-janitor/brand/catalog-overrides.mjs): Spanish for',
    '// the leaves upstream left in English, merged over the Spanish overlay.',
    `const ${OVERRIDES_CONST} = ${renderTree(tree, 1)} satisfies TranslationOverrides`,
    '',
    'const janitorMerge = (base: Record<string, unknown>, over: Record<string, unknown>): Record<string, unknown> => {',
    '  const out: Record<string, unknown> = { ...base }',
    '',
    '  for (const [key, value] of Object.entries(over)) {',
    '    const prev = out[key]',
    '    const nested = (v: unknown) => typeof v === \'object\' && v !== null && !Array.isArray(v)',
    '',
    '    out[key] = nested(prev) && nested(value) ? janitorMerge(prev as Record<string, unknown>, value as Record<string, unknown>) : value',
    '  }',
    '',
    '  return out',
    '}',
    '',
    `export const es = defineLocale(janitorMerge(esOverrides, ${OVERRIDES_CONST}) as TranslationOverrides)`
  ].join('\n')

  let out = source

  for (const [start, end, text] of edits.sort((a, b) => b[0] - a[0])) out = out.slice(0, start) + text + out.slice(end)

  return Object.keys(tree).length ? out.replace(ES_EXPORT, block) : out
}

/** Patch-engine transform for es.ts; reads the rest of the catalog from the same app dir. */
export function catalogOverridesTransform(appDir) {
  return source => applyCatalogOverrides(source, sourceReader(appDir))
}

const ENGLISH_FALLBACK_PATHS = new Set(ENGLISH_FALLBACK.flatMap(group => group.paths))

/**
 * The enforced check over the FINAL Spanish catalog (overrides + brand rules
 * applied). `finalSpanish` is the final es.ts text, or a readSource that
 * returns the final text of every catalog file; `englishSource` optionally
 * replaces en.ts. Returns:
 *   missing   — leaf keys English has and Spanish lacks (they render in
 *               English), not declared in ENGLISH_FALLBACK
 *   identical — values identical to English and not in IDENTICAL_TO_ENGLISH
 *   stale     — IDENTICAL_TO_ENGLISH / ENGLISH_FALLBACK entries that no longer apply
 */
export function spanishCoverage(finalSpanish, englishSource, { appDir, allowed = IDENTICAL_PATHS, fallback = ENGLISH_FALLBACK_PATHS } = {}) {
  let read = finalSpanish

  if (typeof finalSpanish === 'string') {
    read = sourceReader(appDir ?? path.resolve(path.dirname(new URL(import.meta.url).pathname), '..', '..', 'desktop'), { [ES_FILE]: finalSpanish })
  }

  if (typeof englishSource === 'string') {
    const inner = read

    read = file => (file === EN_FILE ? englishSource : inner(file))
  }

  const english = linkEnglish(read)
  const spanish = linkSpanish(read)
  const extra = read(ES_FILE).includes(`const ${OVERRIDES_CONST} = `) ? linkCatalog(read, ES_FILE, OVERRIDES_CONST) : { keys: [], values: [] }
  const overridden = new Set(extra.values.map(v => basePath(v.path)))

  const esKeys = new Set([...spanish.keys, ...extra.keys].map(k => k.path))
  const enKeys = english.keys.map(k => k.path).filter(p => p !== 'intro' && !p.startsWith('intro.'))
  const isLeaf = p => !enKeys.some(other => other.startsWith(`${p}.`))
  const absent = enKeys.filter(p => !esKeys.has(p) && isLeaf(p))
  const missing = absent.filter(p => !fallback.has(p))

  const englishValues = new Map(english.values.map(v => [v.path, v.text]))
  const effective = [...spanish.values.filter(v => !overridden.has(basePath(v.path))), ...extra.values]
  const same = effective.filter(v => englishValues.get(v.path) === v.text && /[A-Za-z]{3,}/.test(v.text)).map(v => ({ path: v.path, value: v.text }))
  const samePaths = new Set(same.map(s => s.path))
  const absentSet = new Set(absent)

  return {
    missing,
    identical: same.filter(s => !allowed.has(s.path)),
    stale: [...[...allowed].filter(p => !samePaths.has(p)), ...[...fallback].filter(p => !absentSet.has(p))]
  }
}
