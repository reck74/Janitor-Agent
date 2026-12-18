// Minimal, dependency-free TypeScript/JavaScript lexer used by the brand layer.
//
// It does not build an AST. It finds every string and template literal, tells
// object keys apart from values, and gives each value a key path
// (`settings.updates.title`, `slash./quit`, `list[2]`). That is enough to
// rewrite only the text inside literals and to prove nothing else changed.
// The desktop-overlay CI job has no node_modules, so this cannot lean on
// typescript or esbuild.

const IDENT_START = /[A-Za-z_$À-￿]/
const IDENT_PART = /[A-Za-z0-9_$À-￿]/
const REGEX_PREFIX_KEYWORDS = new Set(['return', 'typeof', 'case', 'do', 'else', 'in', 'of', 'new', 'delete', 'void', 'throw', 'yield', 'await'])

/**
 * Tokenize `source`. Tokens: { type, start, end, value? }.
 *   type 'string'   — quoted literal; `inner` = [start, end) of its body
 *   type 'template' — template literal; `chunks` = [[start, end), ...] of its
 *                     literal text, `exprs` = tokens inside each `${}`
 *   type 'ident' | 'number' | 'punct' | 'regex'
 *   type 'jsx'      — only with { jsx: true } (.tsx): one JSX element;
 *                     `inner` = its attribute strings, its text children (as
 *                     'string' tokens with quote null) and the tokens of every
 *                     `{…}` it holds, in source order; each attribute value
 *                     is a 'jsxattr' token { name, inner }
 * Comments and whitespace are skipped.
 */
export function tokenize(source, { jsx = false } = {}) {
  let i = 0

  class NotJsx extends Error {}

  // Whitespace and comments inside a JSX tag.
  function skipSpace() {
    for (;;) {
      while (i < source.length && /\s/.test(source[i])) i++

      if (source.startsWith('//', i)) {
        const nl = source.indexOf('\n', i)
        i = nl === -1 ? source.length : nl
      } else if (source.startsWith('/*', i)) {
        const close = source.indexOf('*/', i + 2)

        if (close === -1) throw new NotJsx()
        i = close + 2
      } else return
    }
  }

  // At `<`. Throws NotJsx when this `<` opens no element (a generic `<T,>(`).
  function readJsx() {
    const start = i
    const inner = []

    element(inner)

    return { type: 'jsx', start, end: i, inner }
  }

  function element(inner) {
    i++
    skipSpace()

    if (source[i] === '>') {
      i++
      children(inner)

      return
    }

    const nameStart = i

    while (i < source.length && /[\w$.:-]/.test(source[i])) i++
    if (i === nameStart || !/[A-Za-z_$]/.test(source[nameStart])) throw new NotJsx()

    // Type arguments of a generic component: `<Select<Kind> …>`.
    if (source[i] === '<') {
      let depth = 0

      do {
        if (source[i] === '<') depth++
        else if (source[i] === '>') depth--
        i++
      } while (depth > 0 && i < source.length)
    }

    for (;;) {
      skipSpace()
      const ch = source[i]

      if (ch === '/' && source[i + 1] === '>') {
        i += 2

        return
      }

      if (ch === '>') {
        i++
        children(inner)

        return
      }

      if (ch === '{') {
        i++
        inner.push(...readUntilClosingBrace())
        continue
      }

      const attrStart = i

      while (i < source.length && /[\w:-]/.test(source[i])) i++
      if (i === attrStart) throw new NotJsx()
      const name = source.slice(attrStart, i)
      skipSpace()

      if (source[i] !== '=') continue
      i++
      skipSpace()
      const quote = source[i]
      // The value's tokens, wrapped so the classifier knows which attribute holds them.
      const value = { type: 'jsxattr', name, start: i, end: i, inner: [] }

      if (quote === '"' || quote === "'") {
        const s = i
        const close = source.indexOf(quote, i + 1)

        if (close < 0) throw new NotJsx()
        i = close + 1
        value.inner.push({ type: 'string', start: s, end: i, quote, inner: [s + 1, close] })
      } else if (quote === '{') {
        i++
        value.inner.push(...readUntilClosingBrace())
      } else if (quote === '<') {
        element(value.inner)
      } else throw new NotJsx()

      value.end = i
      inner.push(value)
    }
  }

  function children(inner) {
    for (;;) {
      if (i >= source.length) throw new NotJsx()
      const ch = source[i]

      if (ch === '<' && source[i + 1] === '/') {
        const close = source.indexOf('>', i)

        if (close < 0) throw new NotJsx()
        i = close + 1

        return
      }

      if (ch === '<') {
        element(inner)
        continue
      }

      if (ch === '{') {
        i++
        inner.push(...readUntilClosingBrace())
        continue
      }

      const s = i

      while (i < source.length && source[i] !== '<' && source[i] !== '{') i++
      if (source.slice(s, i).trim()) inner.push({ type: 'string', start: s, end: i, quote: null, jsxText: true, inner: [s, i] })
    }
  }

  function readTemplate() {
    // At the opening backtick.
    const start = i
    const chunks = []
    const exprs = []
    i++
    let chunkStart = i

    while (i < source.length) {
      const ch = source[i]

      if (ch === '\\') {
        i += 2
        continue
      }

      if (ch === '`') {
        chunks.push([chunkStart, i])
        i++

        return { type: 'template', start, end: i, chunks, exprs }
      }

      if (ch === '$' && source[i + 1] === '{') {
        chunks.push([chunkStart, i])
        i += 2
        exprs.push(readUntilClosingBrace())
        chunkStart = i
        continue
      }

      i++
    }

    throw new Error(`unterminated template literal at offset ${start}`)
  }

  function readUntilClosingBrace() {
    // Inside `${ ... }`: lex tokens until the matching `}`.
    const tokens = []
    let depth = 0

    for (;;) {
      const token = next(tokens)

      if (!token) {
        throw new Error('unterminated template expression')
      }

      if (token.type === 'punct' && token.value === '{') depth++

      if (token.type === 'punct' && token.value === '}') {
        if (depth === 0) {
          return tokens
        }

        depth--
      }

      tokens.push(token)
    }
  }

  function regexAllowed(prev) {
    if (!prev) return true
    if (prev.type === 'ident') return REGEX_PREFIX_KEYWORDS.has(prev.value)
    if (prev.type === 'punct') return !/^[)\]}]$/.test(prev.value)

    return false
  }

  function next(context) {
    for (;;) {
      if (i >= source.length) return null
      const ch = source[i]

      if (/\s/.test(ch)) {
        i++
        continue
      }

      if (ch === '/' && source[i + 1] === '/') {
        const nl = source.indexOf('\n', i)
        i = nl === -1 ? source.length : nl
        continue
      }

      if (ch === '/' && source[i + 1] === '*') {
        const close = source.indexOf('*/', i + 2)

        if (close === -1) throw new Error(`unterminated comment at offset ${i}`)
        i = close + 2
        continue
      }

      break
    }

    const start = i
    const ch = source[i]

    if (ch === '"' || ch === "'") {
      i++

      while (i < source.length && source[i] !== ch) {
        if (source[i] === '\\') i++
        if (source[i] === '\n') throw new Error(`unterminated string literal at offset ${start}`)
        i++
      }

      i++

      return { type: 'string', start, end: i, quote: ch, inner: [start + 1, i - 1] }
    }

    if (ch === '`') {
      return readTemplate()
    }

    if (IDENT_START.test(ch)) {
      while (i < source.length && IDENT_PART.test(source[i])) i++

      return { type: 'ident', start, end: i, value: source.slice(start, i) }
    }

    if (/[0-9]/.test(ch) || (ch === '.' && /[0-9]/.test(source[i + 1] || ''))) {
      while (i < source.length && /[0-9A-Za-z_.]/.test(source[i])) i++

      return { type: 'number', start, end: i, value: source.slice(start, i) }
    }

    const prev = context[context.length - 1]

    if (jsx && ch === '<' && regexAllowed(prev) && /[A-Za-z_$>]/.test(source[i + 1] || '')) {
      try {
        return readJsx()
      } catch (error) {
        if (!(error instanceof NotJsx)) throw error
        i = start
      }
    }

    if (ch === '/' && regexAllowed(prev)) {
      i++
      let inClass = false

      while (i < source.length) {
        const c = source[i]

        if (c === '\\') {
          i += 2
          continue
        }

        if (c === '\n') throw new Error(`unterminated regex at offset ${start}`)
        if (c === '[') inClass = true
        else if (c === ']') inClass = false
        else if (c === '/' && !inClass) break
        i++
      }

      i++
      while (i < source.length && /[a-z]/.test(source[i])) i++

      return { type: 'regex', start, end: i, value: source.slice(start, i) }
    }

    for (const op of ['...', '=>', '?.', '??', '&&', '||', '===', '!==', '==', '!=', '<=', '>=']) {
      if (source.startsWith(op, i)) {
        i += op.length

        return { type: 'punct', start, end: i, value: op }
      }
    }

    i++

    return { type: 'punct', start, end: i, value: ch }
  }

  const tokens = []

  for (;;) {
    const token = next(tokens)

    if (!token) return tokens
    tokens.push(token)
  }
}

function keyName(source, token) {
  if (token.type === 'string') return source.slice(token.inner[0], token.inner[1])

  return token.value
}

/**
 * Walk the tokens and classify every literal.
 * Returns { keys: [{ path, start, end }], values: [literal] } where a literal
 * is { path, kind, start, end, segments: [[start, end), ...] } and `segments`
 * are the raw source ranges holding user text (string body / template chunks).
 */
export function classifyLiterals(source, options = {}) {
  const tokens = tokenize(source, options)
  const keys = []
  const values = []
  const seen = new Map()

  function uniquePath(path) {
    const n = seen.get(path) ?? 0
    seen.set(path, n + 1)

    return n === 0 ? path : `${path}~${n + 1}`
  }

  function join(parts) {
    return parts.filter(Boolean).join('.').replace(/\.\[/g, '[')
  }

  function walk(list, basePath, baseCalls = []) {
    // frames: { kind: '{' | '[' | '(', key: string|null, index: number, path: string[], calls: string[] }
    // `calls` are the callees whose argument lists enclose this point
    // (`dialog.showMessageBox`, `new Notification`), outermost first.
    const frames = [{ kind: 'root', key: null, index: 0, path: basePath, calls: baseCalls }]

    const current = () => frames[frames.length - 1]

    const pathHere = () => {
      const frame = current()

      if (frame.kind === '{') return [...frame.path, frame.key]
      if (frame.kind === '[') return [...frame.path, `[${frame.index}]`]

      return frame.path
    }

    for (let k = 0; k < list.length; k++) {
      const token = list[k]
      const prev = list[k - 1]
      const nextToken = list[k + 1]
      const frame = current()

      if (token.type === 'punct') {
        if (token.value === '{' || token.value === '[' || token.value === '(') {
          const callee = token.value === '(' ? calleeBefore(list, k) : null

          frames.push({ kind: token.value, key: null, index: 0, path: pathHere(), calls: callee ? [...frame.calls, callee] : frame.calls })
        } else if (token.value === '}' || token.value === ']' || token.value === ')') {
          if (frames.length > 1) frames.pop()
        } else if (token.value === ',') {
          if (frame.kind === '{') frame.key = null
          if (frame.kind === '[') frame.index++
        }

        continue
      }

      const isKey =
        frame.kind === '{' &&
        (token.type === 'ident' || token.type === 'string' || token.type === 'number') &&
        nextToken?.type === 'punct' &&
        nextToken.value === ':' &&
        prev?.type === 'punct' &&
        (prev.value === '{' || prev.value === ',')

      if (isKey) {
        frame.key = keyName(source, token)
        keys.push({ path: join([...frame.path, frame.key]), start: token.start, end: token.end })
        continue
      }

      const isModuleSpecifier =
        token.type === 'string' &&
        ((prev?.type === 'ident' && (prev.value === 'from' || prev.value === 'import')) ||
          (prev?.type === 'punct' && prev.value === '(' && list[k - 2]?.type === 'ident' && ['import', 'require'].includes(list[k - 2].value)))

      if (isModuleSpecifier) continue

      if (token.type === 'string') {
        values.push({
          path: uniquePath(join(pathHere())),
          kind: 'string',
          start: token.start,
          end: token.end,
          segments: [token.inner],
          calls: frame.calls,
          ...(token.jsxText ? { jsxText: true } : {})
        })
      } else if (token.type === 'template') {
        const path = uniquePath(join(pathHere()))
        values.push({ path, kind: 'template', start: token.start, end: token.end, segments: token.chunks, calls: frame.calls })

        for (const expr of token.exprs) {
          walk(expr, pathHere(), frame.calls)
        }
      } else if (token.type === 'jsx') {
        walk(token.inner, pathHere(), frame.calls)
      } else if (token.type === 'jsxattr') {
        // `<X aria-label="…">`: the attribute is the literal's key (`@aria-label`).
        walk(token.inner, [...pathHere(), `@${token.name}`], frame.calls)
      }
    }
  }

  // `a.b?.c(` → 'a.b.c', `new X(` → 'new X', `cond ? f(` → 'f'; null for `(` that is
  // not a call (grouping, arrow parameters, `if (`).
  function calleeBefore(list, k) {
    const parts = []
    // `f?.(` (optional call) names `f`.
    let j = list[k - 1]?.value === '?.' ? k - 2 : k - 1

    while (list[j]?.type === 'ident') {
      parts.unshift(list[j].value)

      if (list[j - 1]?.value !== '.' && list[j - 1]?.value !== '?.') break
      j -= 2
    }

    j--

    if (!parts.length || ['if', 'for', 'while', 'switch', 'catch', 'return', 'function', 'typeof', 'await'].includes(parts[parts.length - 1])) {
      return null
    }

    return list[j]?.value === 'new' ? `new ${parts.join('.')}` : parts.join('.')
  }

  walk(tokens, [])

  return { keys, values, tokens }
}

/** The user-visible text of a literal, with `${…}` standing in for interpolations. */
export function literalText(source, literal) {
  return literal.segments.map(([s, e]) => source.slice(s, e)).join('${…}')
}

/**
 * Every non-literal token as text. Two sources whose skeletons are equal
 * differ only inside literal text: same keys, identifiers, imports, structure.
 */
export function skeleton(source, options = {}) {
  const out = []

  function emit(list) {
    for (const token of list) {
      if (token.type === 'string') out.push('<str>')
      else if (token.type === 'template') {
        out.push('<tpl>')
        for (const expr of token.exprs) emit(expr)
        out.push('</tpl>')
      } else if (token.type === 'jsx' || token.type === 'jsxattr') {
        out.push(`<${token.type}${token.name ? ` ${token.name}` : ''}>`)
        emit(token.inner)
        out.push(`</${token.type}>`)
      } else out.push(source.slice(token.start, token.end))
    }
  }

  emit(tokenize(source, options))

  return out
}

/**
 * Rewrite the text segments of selected literals. `rewrite(text, literal)`
 * returns the new raw text for one segment. Segments never overlap, so a
 * right-to-left splice keeps every offset valid.
 */
export function rewriteLiterals(source, literals, rewrite) {
  const edits = []

  for (const literal of literals) {
    for (const [s, e] of literal.segments) {
      const before = source.slice(s, e)
      const after = rewrite(before, literal)

      if (after !== before) edits.push([s, e, after])
    }
  }

  edits.sort((a, b) => b[0] - a[0])
  let out = source

  for (const [s, e, text] of edits) {
    out = out.slice(0, s) + text + out.slice(e)
  }

  return out
}

// ---- catalog linker ---------------------------------------------------------
//
// Since v1.0 a desktop locale is a root module (es.ts, en.ts) that composes
// many sibling modules (`boot: esBoot.boot`, `...esNotices`,
// `approval: esApproval`, `simplifiedAgents: simplifiedAgentsCopy['es']`).
// linkCatalog follows those references statically and returns the catalog as
// the app sees it: every key path and every literal, each with the file that
// holds it. Relative and `@/` (src alias) imports are followed; package
// imports stay opaque.

const posixDirname = file => file.split('/').slice(0, -1).join('/')

function resolveImport(fromFile, specifier, exists) {
  // `@/x` is the app's alias for `src/x` (tsconfig paths): en.ts takes its
  // settings field copy from '@/app/settings/constants'.
  const from = specifier.startsWith('@/') ? ['src'] : posixDirname(fromFile).split('/')
  const rest = specifier.startsWith('@/') ? specifier.slice(2) : specifier
  const base = [...from, ...rest.split('/')].reduce((parts, part) => {
    if (part === '..') parts.pop()
    else if (part !== '.' && part !== '') parts.push(part)

    return parts
  }, [])
  const stem = base.join('/')

  return [`${stem}.ts`, `${stem}.tsx`, `${stem}/index.ts`].find(exists) ?? null
}

function importsOf(tokens, source) {
  // import { a, b as c } from './x'  →  local name → { specifier, imported }
  const map = new Map()

  for (let k = 0; k < tokens.length; k++) {
    if (tokens[k].type !== 'ident' || tokens[k].value !== 'import' || tokens[k + 1]?.value !== '{') continue
    const names = []
    let j = k + 2

    while (j < tokens.length && tokens[j].value !== '}') {
      if (tokens[j].type === 'ident' && tokens[j].value !== 'type' && tokens[j].value !== 'as') {
        if (tokens[j - 1]?.value === 'as') names[names.length - 1].local = tokens[j].value
        else names.push({ imported: tokens[j].value, local: tokens[j].value })
      }
      j++
    }

    const from = tokens[j + 1]
    const spec = tokens[j + 2]

    if (from?.value === 'from' && spec?.type === 'string') {
      const specifier = source.slice(spec.inner[0], spec.inner[1])

      for (const n of names) map.set(n.local, { specifier, imported: n.imported })
    }
  }

  return map
}

function matchingClose(tokens, open) {
  let depth = 0

  for (let k = open; k < tokens.length; k++) {
    const v = tokens[k].type === 'punct' ? tokens[k].value : null

    if (v === '{' || v === '[' || v === '(') depth++
    else if (v === '}' || v === ']' || v === ')') {
      depth--
      if (depth === 0) return k
    }
  }

  throw new Error('unbalanced brackets')
}

/** Index of the `{` that opens `const NAME … = {` in `tokens`, or -1. */
function constObjectStart(tokens, name) {
  for (let k = 0; k < tokens.length - 1; k++) {
    if (tokens[k].value !== 'const' || tokens[k + 1].value !== name) continue
    let j = k + 2
    let depth = 0

    for (; j < tokens.length; j++) {
      const v = tokens[j].value

      if (v === '(' || v === '[' || v === '{' || v === '<') depth++
      else if (v === ')' || v === ']' || v === '}' || v === '>') depth--
      else if (v === '=' && depth === 0) break
    }

    if (tokens[j + 1]?.value === '{') return j + 1

    // `const X = wrap({…})` (defineFieldCopy, defineLocale): the object is the call's argument.
    return tokens[j + 1]?.type === 'ident' && tokens[j + 2]?.value === '(' && tokens[j + 3]?.value === '{' ? j + 3 : -1
  }

  return -1
}

/**
 * Link the object literal `exportName` of `rootFile`. `readSource(file)`
 * returns the text of a file relative to the app dir, or null.
 * Returns { keys: [{ path, file }], values: [{ path, file, kind, start, end, segments, text }] }.
 * Value paths are unique (`path~2` for the second literal of one leaf), in
 * composition order, so they are stable for a given tree.
 */
export function linkCatalog(readSource, rootFile, exportName) {
  const cache = new Map()
  const keys = []
  const values = []
  const seen = new Map()

  const load = file => {
    if (!cache.has(file)) {
      const source = readSource(file)
      const tokens = source === null ? null : tokenize(source)

      cache.set(file, source === null ? null : { source, tokens, imports: importsOf(tokens, source) })
    }

    return cache.get(file)
  }

  const exists = file => load(file) !== null

  const unique = p => {
    const n = seen.get(p) ?? 0
    seen.set(p, n + 1)

    return n === 0 ? p : `${p}~${n + 1}`
  }

  const join = parts => parts.filter(Boolean).join('.')

  // Link const `name` of `file`, then keep the sub-tree under `accessors`,
  // re-rooted at `base`.
  function linkRef(file, name, accessors, base, stack, scratch) {
    const unit = load(file)
    let target = { file, name }

    if (constObjectStart(unit.tokens, name) < 0) {
      const imported = unit.imports.get(name)

      if (!imported || !(imported.specifier.startsWith('.') || imported.specifier.startsWith('@/'))) return
      const resolved = resolveImport(file, imported.specifier, exists)

      if (!resolved) return
      target = { file: resolved, name: imported.imported }
    }

    const id = `${target.file}#${target.name}`

    if (stack.includes(id)) throw new Error(`circular catalog reference ${[...stack, id].join(' → ')}`)
    const sub = load(target.file)
    const open = constObjectStart(sub.tokens, target.name)

    if (open < 0) return
    const prefix = accessors.length ? `${accessors.join('.')}.` : ''

    if (!prefix) {
      walkObject(target.file, open, base, [...stack, id], scratch)

      return
    }

    // Select the sub-tree: link into scratch lists, then re-root.
    const outer = { keys: keys.length, values: values.length }

    walkObject(target.file, open, [], [...stack, id], true)

    const newKeys = keys.splice(outer.keys)
    const newValues = values.splice(outer.values)

    for (const key of newKeys) {
      if (key.path.startsWith(prefix)) keys.push({ ...key, path: join([...base, key.path.slice(prefix.length)]) })
    }

    for (const value of newValues) {
      if (value.rawPath.startsWith(prefix)) {
        const rawPath = join([...base, value.rawPath.slice(prefix.length)])

        values.push({ ...value, rawPath, path: scratch ? rawPath : unique(rawPath) })
      }
    }
  }

  function readChain(file, tokens, k) {
    // ident (. ident | [ 'str' ])*  followed by , } or )
    if (tokens[k]?.type !== 'ident') return null
    const chain = [tokens[k].value]
    let j = k + 1

    for (;;) {
      if (tokens[j]?.value === '.' && tokens[j + 1]?.type === 'ident') {
        chain.push(tokens[j + 1].value)
        j += 2
      } else if (tokens[j]?.value === '[' && tokens[j + 1]?.type === 'string' && tokens[j + 2]?.value === ']') {
        const t = tokens[j + 1]

        chain.push(load(file).source.slice(t.inner[0], t.inner[1]))
        j += 3
      } else break
    }

    const end = tokens[j]?.value

    return end === ',' || end === '}' ? { chain, next: j } : null
  }

  function pushValue(file, token, base, scratch) {
    const unit = load(file)
    const segments = token.type === 'string' ? [token.inner] : token.chunks
    const rawPath = join(base)

    values.push({
      rawPath,
      path: scratch ? rawPath : unique(rawPath),
      file,
      kind: token.type,
      start: token.start,
      end: token.end,
      segments,
      text: segments.map(([s, e]) => unit.source.slice(s, e)).join('${…}')
    })

    if (token.type === 'template') {
      for (const expr of token.exprs) walkExpression(file, expr, 0, expr.length, base, scratch)
    }
  }

  // Any expression that is not an object literal or a reference: collect its
  // literals at `base`; object literals passed as call arguments add keys.
  function walkExpression(file, tokens, from, to, base, scratch) {
    for (let k = from; k < to; k++) {
      const token = tokens[k]

      if (token.type === 'string' || token.type === 'template') pushValue(file, token, base, scratch)
      else if (token.value === '{' && ['(', ',', '['].includes(tokens[k - 1]?.value)) {
        const close = matchingClose(tokens, k)

        walkObjectTokens(file, tokens, k, close, base, [], scratch)
        k = close
      }
    }
  }

  function walkObject(file, open, base, stack, scratch = false) {
    const { tokens } = load(file)

    walkObjectTokens(file, tokens, open, matchingClose(tokens, open), base, stack, scratch)
  }

  function walkObjectTokens(file, tokens, open, close, base, stack, scratch) {
    const unit = load(file)
    let k = open + 1

    while (k < close) {
      const token = tokens[k]

      if (token.value === ',') {
        k++
        continue
      }

      if (token.value === '...') {
        const ref = readChain(file, tokens, k + 1)

        if (ref) {
          linkRef(file, ref.chain[0], ref.chain.slice(1), base, stack, scratch)
          k = ref.next
        } else k = skipExpression(tokens, k + 1, close)
        continue
      }

      const key = token.type === 'string' ? unit.source.slice(token.inner[0], token.inner[1]) : token.value

      if (token.type === 'ident' && (tokens[k + 1]?.value === ',' || k + 1 === close)) {
        // Shorthand `{ en }`: a reference to the binding of that name.
        const path = [...base, key]

        keys.push({ path: join(path), file, start: token.start, end: token.end })
        linkRef(file, key, [], path, stack, scratch)
        k++
        continue
      }

      if (tokens[k + 1]?.value !== ':') {
        // Something this linker does not model (computed key, method).
        k = skipExpression(tokens, k, close)
        continue
      }

      const path = [...base, key]
      keys.push({ path: join(path), file, start: token.start, end: token.end })

      const v = k + 2

      if (tokens[v]?.value === '{') {
        const end = matchingClose(tokens, v)

        walkObjectTokens(file, tokens, v, end, path, stack, scratch)
        k = end + 1
        continue
      }

      const ref = readChain(file, tokens, v)

      if (ref) {
        linkRef(file, ref.chain[0], ref.chain.slice(1), path, stack, scratch)
        k = ref.next
        continue
      }

      const end = skipExpression(tokens, v, close)

      walkExpression(file, tokens, v, end, path, scratch)
      k = end
    }
  }

  // Index of the `,` or closing token that ends the expression at `k`.
  function skipExpression(tokens, k, close) {
    for (; k < close; k++) {
      const v = tokens[k].value

      if (v === ',') return k
      if (tokens[k].type === 'punct' && (v === '{' || v === '[' || v === '(')) k = matchingClose(tokens, k)
    }

    return close
  }

  const root = load(rootFile)

  if (!root) throw new Error(`${rootFile} not found`)
  const open = constObjectStart(root.tokens, exportName)

  if (open < 0) throw new Error(`${rootFile}: no \`const ${exportName} = {\``)
  walkObject(rootFile, open, [], [`${rootFile}#${exportName}`])

  return { keys, values: values.map(({ rawPath, ...rest }) => rest) }
}

/** Source offsets [start, end) of the object literal of `const name = {…}`, or null. */
export function constRange(source, name, options = {}) {
  const tokens = tokenize(source, options)
  const open = constObjectStart(tokens, name)

  return open < 0 ? null : [tokens[open].start, tokens[matchingClose(tokens, open)].end]
}

const ES_SEGMENT = /(?:^|\.)es(?:$|[.~[])/

/**
 * The value literals of `source` that `scope` selects: { key: 'es' } — under
 * an object key `es` at any depth; { const: 'es' } — inside `const es = {…}`;
 * no scope — all of them. `jsx: true` in the scope lexes a .tsx file.
 */
export function scopedValues(source, scope) {
  const { values } = classifyLiterals(source, { jsx: Boolean(scope?.jsx) })

  if (!scope) return values

  if (scope.key) {
    const segment = scope.key === 'es' ? ES_SEGMENT : new RegExp(`(?:^|\\.)${scope.key}(?:$|[.~[])`)

    return values.filter(v => segment.test(v.path))
  }

  const range = constRange(source, scope.const, { jsx: Boolean(scope.jsx) })

  if (!range) throw new Error(`no \`const ${scope.const} = {\` in this file`)

  return values.filter(v => v.start >= range[0] && v.end <= range[1])
}
