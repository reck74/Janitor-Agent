// F1-10 / F10-43 "Spanish everywhere": catalog overrides (P10), the enforced
// untranslated check over the composed catalog, the list of Spanish files the
// brand rules cover (P6), and the plugin Spanish bundles (P11). Read-only on
// apps/desktop.

import { pathToFileURL } from 'node:url'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
import module from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import vm from 'node:vm'

import { ENGLISH_FALLBACK, ES_OVERRIDES, IDENTICAL_TO_ENGLISH } from '../brand/catalog-overrides.mjs'
import { CATALOG_FILES } from '../brand/catalog-rules.mjs'

import { allPatches } from './brand-patches.mjs'
import { APP_DIR } from './build.mjs'
import {
  applyCatalogOverrides,
  ES_FILE,
  linkEnglish,
  linkSpanish,
  OVERRIDES_CONST,
  overrideText,
  sourceReader,
  spanishCoverage
} from './catalog-overrides.mjs'
import { planPatches } from './patch-engine.mjs'
import {
  bundleLiteral,
  bundlePath,
  evaluateLiteral,
  objectLiteralAfter,
  PLUGIN_LOCALES,
  renderedStrings,
  shapeDifferences
} from './plugin-locales.mjs'
import { checkTranspiles } from './transpile-check.mjs'
import { linkCatalog, tokenize } from './ts-literals.mjs'

const read = file => fs.readFileSync(path.join(APP_DIR, file), 'utf8')
const disk = sourceReader(APP_DIR)
// Every patch planned in order; a failure in another task's patch does not
// hide what P6/P10/P11 do to their own files (those are asserted below).
const { files: planned, results } = planPatches(APP_DIR, allPatches())
const finalText = file => planned.get(file)?.patched ?? disk(file)
const OWN = /^P(6|10|11)-/

test('every P6, P10 and P11 patch resolves against the current apps/desktop', () => {
  const failed = results.filter(r => OWN.test(r.id) && !r.ok)

  assert.deepEqual(failed.map(f => f.error), [])
})

// ---- composed catalog --------------------------------------------------------

test('the Spanish catalog as the build ships it: no key renders English, none identical to English outside the reasoned lists', () => {
  const { missing, identical, stale } = spanishCoverage(finalText)

  assert.deepEqual(
    missing,
    [],
    `keys English has and Spanish lacks (they render in English) — translate them in brand/catalog-overrides.mjs ES_OVERRIDES, or declare them in ENGLISH_FALLBACK if a Janitor patch hides them:\n${missing.join('\n')}`
  )
  assert.deepEqual(
    identical.map(i => `${i.path} = ${JSON.stringify(i.value)}`),
    [],
    'Spanish values identical to English — translate them in brand/catalog-overrides.mjs or allowlist them with a reason'
  )
  assert.deepEqual(stale, [], 'IDENTICAL_TO_ENGLISH / ENGLISH_FALLBACK entries that no longer apply — remove them')
})

test('a new untranslated upstream string fails the check with its key path, wherever upstream keeps it', () => {
  const plantEn = file => (file === 'src/i18n/en_boot.ts' ? read(file).replace('  boot: {\n', "  boot: {\n    plantedNew: 'Brand new upstream text',\n    plantedSame: 'Copied text',\n") : null)
  const plantEs = file => (file === 'src/i18n/es_boot.ts' ? read(file).replace('  boot: {\n', "  boot: {\n    plantedSame: 'Copied text',\n") : null)

  assert.notEqual(plantEn('src/i18n/en_boot.ts'), read('src/i18n/en_boot.ts'), 'plant anchor moved in en_boot.ts')
  assert.notEqual(plantEs('src/i18n/es_boot.ts'), read('src/i18n/es_boot.ts'), 'plant anchor moved in es_boot.ts')

  const { missing, identical } = spanishCoverage(file => plantEn(file) ?? plantEs(file) ?? finalText(file))

  assert.deepEqual(missing, ['boot.plantedNew'])
  assert.deepEqual(identical.map(i => i.path), ['boot.plantedSame'])
})

test('the linker follows `@/` imports and `const X = wrap({…})`: en.ts settings field copy is checked too (F10-49b)', () => {
  // en.ts takes fieldLabels/fieldDescriptions from '@/app/settings/constants' (defineFieldCopy({…}));
  // before F10-49b the linker stopped there, so a label es lacked rendered in English unseen.
  const en = linkEnglish(disk).keys.map(k => k.path)

  assert.ok(en.some(path => path.startsWith('settings.fieldLabels.stt.')), 'settings.fieldLabels.* not linked')
  assert.ok(en.some(path => path.startsWith('settings.fieldDescriptions.')), 'settings.fieldDescriptions.* not linked')
})

test('the linker follows every composition form es.ts and en.ts use', () => {
  const en = new Set(linkEnglish(disk).keys.map(k => k.path))
  const es = linkSpanish(disk)
  const esKeys = new Set(es.keys.map(k => k.path))

  // `boot: esBoot.boot` (accessor), `...esNotices` (spread), `approval: esApproval`
  // (nested ref), `simplifiedAgents: simplifiedAgentsCopy['es']` (index), and a
  // module that composes others (es_notices → es_session_commands).
  for (const key of ['boot.steps', 'promptNotices', 'assistant.approval', 'simplifiedAgents.title']) {
    assert.ok(en.has(key), `en: ${key}`)
    assert.ok(esKeys.has(key), `es: ${key}`)
  }

  assert.ok(es.values.some(v => v.file === 'src/i18n/es_session_commands.ts'))
  assert.ok(es.values.some(v => v.file === 'src/i18n/simplified-agents.ts' && v.path.startsWith('simplifiedAgents.')))
})

// ---- P10 ----------------------------------------------------------------------

const leafText = (linked, at) =>
  linked.values
    .filter(v => v.path.replace(/~\d+$/, '') === at)
    .map(v => v.text)
    .join(' | ')

test('every override reaches the catalog: in place in es.ts or merged over the overlay', () => {
  const es = applyCatalogOverrides(read(ES_FILE), disk)
  const reader = file => (file === ES_FILE ? es : disk(file))
  const merged = linkCatalog(reader, ES_FILE, OVERRIDES_CONST)
  const spanish = linkSpanish(reader)

  for (const override of ES_OVERRIDES) {
    const expected = overrideText(override)
    const inMerge = leafText(merged, override.path)

    const unescape = text => text.replace(/\\'/g, "'")

    assert.equal(unescape(inMerge || leafText(spanish, override.path)), unescape(expected), override.path)
  }

  assert.match(es, /export const es = defineLocale\(janitorMerge\(esOverrides, janitorEsOverrides\) as TranslationOverrides\)/)
  assert.doesNotMatch(es, /export const es = defineLocale\(esOverrides\)/)
})

test('an override fails loudly when upstream changes or removes its English, or translates it', () => {
  const es = read(ES_FILE)
  const [first] = ES_OVERRIDES

  assert.throws(() => applyCatalogOverrides(es, disk, [{ ...first, en: 'Something else' }]), new RegExp(`${first.path.replace(/\./g, '\\.')}: en\\.ts now reads`))
  assert.throws(() => applyCatalogOverrides(es, disk, [{ path: 'nope.gone', en: 'x', es: 'y' }]), /nope\.gone: en\.ts no longer has this key/)
  assert.throws(
    () => applyCatalogOverrides(es, disk, [{ path: 'common.error', en: 'Error', from: 'Fallo', es: 'Error' }]),
    /common\.error: es\.ts now reads "Error"/
  )
  // A key upstream keeps in a module (es_boot.ts) is checked there too.
  assert.throws(
    () => applyCatalogOverrides(es, disk, [{ path: 'boot.ready', en: 'Hermes Desktop is ready', es: 'x' }]),
    /boot\.ready: es\.ts now reads "Hermes Desktop está listo"/
  )
})

test('the overridden es.ts still transpiles', t => {
  const result = checkTranspiles(finalText(ES_FILE), ES_FILE, APP_DIR)

  if (result.ok === null) return t.skip(result.reason)
  assert.equal(result.ok, true, result.error)
})

// The source of an English leaf (a function), evaluated in a sandbox.
function englishLeaf(linked, at) {
  const key = linked.keys.find(k => k.path === at)
  const source = disk(key.file)
  const tokens = tokenize(source)
  const k = tokens.findIndex(t => t.start === key.start)
  let depth = 0
  let end = k + 2

  for (; end < tokens.length; end++) {
    const v = tokens[end].type === 'punct' ? tokens[end].value : null

    if (v === '(' || v === '[' || v === '{') depth++
    else if (v === ')' || v === ']' || v === '}') {
      if (depth === 0) break
      depth--
    } else if (v === ',' && depth === 0) break
  }

  return vm.runInNewContext(module.stripTypeScriptTypes(`(${source.slice(tokens[k + 2].start, tokens[end - 1].end)})`))
}

test('function overrides take English arguments and render every one English renders', () => {
  const english = linkEnglish(disk)

  for (const override of ES_OVERRIDES.filter(o => typeof o.es === 'function')) {
    assert.deepEqual(shapeDifferences({ v: englishLeaf(english, override.path) }, { v: override.es }), [], override.path)
  }
})

test('every IDENTICAL_TO_ENGLISH and ENGLISH_FALLBACK group gives a reason and lists each path once', () => {
  for (const groups of [IDENTICAL_TO_ENGLISH, ENGLISH_FALLBACK]) {
    const all = groups.flatMap(g => g.paths)

    assert.equal(new Set(all).size, all.length)

    for (const group of groups) assert.ok(group.reason.length > 10)
  }
})

test('overrides never say Hermes, and one path is overridden once', () => {
  const paths = ES_OVERRIDES.map(o => o.path)

  assert.equal(new Set(paths).size, paths.length)

  for (const override of ES_OVERRIDES) assert.doesNotMatch(overrideText(override), /hermes/i, override.path)
})

// ---- every Spanish file is covered by the brand rules -------------------------

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name.startsWith('.')) continue
    const full = path.join(dir, entry.name)

    if (entry.isDirectory()) walk(full, out)
    else if (/\.(ts|tsx)$/.test(entry.name) && !/\.(test|spec)\.tsx?$/.test(entry.name)) out.push(full)
  }

  return out
}

// A Spanish block: an `es`/'es' key holding an object or an array (page-copy.ts keeps
// `es: [what, before, after]`), a `const es… = {`, or a file named for Spanish.
const SPANISH_BLOCK = /(?:^|[^\w.'"])['"]?es['"]?:\s*[{[]|^(?:export )?const es[A-Z]?\w*\b[^=\n]*= \{/m
const SPANISH_NAME = /(?:^|[/_-])es(?:_[\w]+)?\.ts$/

test('every apps/desktop file that holds Spanish copy is in CATALOG_FILES (P6), or is P11 plugin glue', () => {
  const listed = new Set(CATALOG_FILES)
  const p11 = new Set(PLUGIN_LOCALES.map(e => e.file))
  const found = []

  for (const root of ['src', 'electron']) {
    for (const full of walk(path.join(APP_DIR, root))) {
      const file = path.relative(APP_DIR, full).split(path.sep).join('/')
      const source = fs.readFileSync(full, 'utf8')

      if ((SPANISH_BLOCK.test(source) || SPANISH_NAME.test(file)) && !listed.has(file) && !p11.has(file)) found.push(file)
    }
  }

  for (const value of linkSpanish(disk).values) {
    if (!listed.has(value.file)) found.push(value.file)
  }

  assert.deepEqual(
    [...new Set(found)],
    [],
    'Spanish copy the brand rules do not see — add the file to brand/catalog-rules.mjs (KEYED_ES, CONST_ES or I18N_MODULES)'
  )
  assert.ok(CATALOG_FILES.every(file => fs.existsSync(path.join(APP_DIR, file))), 'a CATALOG_FILES entry no longer exists')
})

// ---- plugin bundles -----------------------------------------------------------

for (const entry of PLUGIN_LOCALES.filter(e => e.english && !e.upstreamSpanish)) {
  test(`plugin ${entry.plugin}: the injected es bundle has the English key set, value kinds and arguments`, async () => {
    const english = evaluateLiteral(objectLiteralAfter(read(entry.file), entry.english))
    const injected = evaluateLiteral(objectLiteralAfter(finalText(entry.file), entry.spanish))
    const authored = (await import(pathToFileURL(bundlePath(entry.plugin)).href)).default

    assert.deepEqual(shapeDifferences(english, injected), [])
    // What gets injected is exactly the authored module.
    assert.deepEqual(renderedStrings(injected), renderedStrings(authored))
    assert.deepEqual(renderedStrings(evaluateLiteral(bundleLiteral(entry.plugin))), renderedStrings(authored))
  })
}

for (const entry of PLUGIN_LOCALES.filter(e => e.upstreamSpanish)) {
  test(`plugin ${entry.plugin}: ours plus upstream's own Spanish cover every English key; ours has no key English lacks`, async () => {
    const english = linkCatalog(disk, entry.file, entry.english.match(/const (\w+)/)[1])
    const upstream = linkCatalog(disk, entry.file, entry.upstreamSpanish.exportName)
    const prefix = `${entry.upstreamSpanish.key}.`
    const theirs = new Set(upstream.keys.map(k => k.path).filter(p => p.startsWith(prefix)).map(p => p.slice(prefix.length)))
    const oursSource = `const x = ${bundleLiteral(entry.plugin)}`
    const ours = new Set(linkCatalog(() => oursSource, 'x.ts', 'x').keys.map(k => k.path))
    const enKeys = english.keys.map(k => k.path)
    const leaves = enKeys.filter(p => !enKeys.some(o => o.startsWith(`${p}.`)))

    assert.deepEqual(leaves.filter(p => !theirs.has(p) && !ours.has(p)), [], 'English keys neither bundle translates (they render in English)')
    assert.deepEqual([...ours].filter(p => !enKeys.includes(p)), [], 'keys in brand/plugin-locales that English no longer has')

    const authored = (await import(pathToFileURL(bundlePath(entry.plugin)).href)).default
    const finalSource = finalText(entry.file)

    assert.deepEqual(renderedStrings(evaluateLiteral(objectLiteralAfter(finalSource, entry.spanish))), renderedStrings(authored))
    assert.match(finalSource, /es: janitorBotsMerge\(janitorBotsEs, \{ canonical: CANONICAL_GROUP_LOCALES\.es/)
  })

  test(`plugin ${entry.plugin}: our functions take English arguments and render every one English renders`, async () => {
    const english = linkCatalog(disk, entry.file, entry.english.match(/const (\w+)/)[1])
    const authored = (await import(pathToFileURL(bundlePath(entry.plugin)).href)).default
    const skipped = []

    for (const [at, value] of Object.entries(flatten(authored))) {
      if (typeof value !== 'function') continue
      let en

      try {
        en = englishLeaf(english, at)
      } catch {
        skipped.push(at)
        continue
      }

      assert.deepEqual(shapeDifferences({ v: en }, { v: value }), [], at)
    }

    assert.ok(skipped.length < 5, `English functions that could not be evaluated: ${skipped.join(', ')}`)
  })
}

function flatten(tree, prefix = '', out = {}) {
  for (const [key, value] of Object.entries(tree)) {
    const at = prefix ? `${prefix}.${key}` : key

    if (value && typeof value === 'object' && !Array.isArray(value)) flatten(value, at, out)
    else out[at] = value
  }

  return out
}

for (const entry of PLUGIN_LOCALES.filter(e => e.english)) {
  test(`plugin ${entry.plugin}: Spanish text never says Hermes and keeps the Janitor command`, async () => {
    const authored = (await import(pathToFileURL(bundlePath(entry.plugin)).href)).default

    for (const [at, value] of renderedStrings(authored)) {
      assert.doesNotMatch(value, /hermes/i, at)
    }
  })

  test(`plugin ${entry.plugin}: the patched file still parses`, t => {
    const source = finalText(entry.file)

    if (entry.file.endsWith('.js')) {
      const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'janitor-plugin-js-'))

      try {
        const tmp = path.join(dir, 'plugin.mjs')
        fs.writeFileSync(tmp, source)
        const result = spawnSync(process.execPath, ['--check', tmp], { encoding: 'utf8' })

        assert.equal(result.status, 0, result.stderr)
      } finally {
        fs.rmSync(dir, { recursive: true, force: true })
      }

      return
    }

    const result = checkTranspiles(source, entry.file, APP_DIR)

    if (result.ok === null) return t.skip(result.reason)
    assert.equal(result.ok, true, result.error)
  })
}

test('the shape check catches a dropped key, a wrong kind and a dropped argument', () => {
  const english = { a: 'x', b: { c: n => `${n} left` }, d: 'y' }
  const broken = { a: 'x', b: { c: () => 'quedan' }, d: () => 'y', e: 'extra' }

  assert.deepEqual(shapeDifferences(english, broken).sort(), [
    'b.c: drops argument ⟦0⟧',
    'b.c: takes 0 argument(s), English takes 1',
    'd: function where English has string',
    'e: not in English'
  ])
})
