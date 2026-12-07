// F7-09: the "Obreros" screen of the Janitor desktop plugin (backend:
// janitor/desktop_plugin/obreros.py). Same harness as proyectos-plugin.test.mjs:
// the module is imported for real and only the specifiers the app's runtime
// loader provides resolve.

import assert from 'node:assert/strict'
import module from 'node:module'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const PLUGIN_FILE = path.resolve(HERE, '..', '..', '..', 'janitor', 'desktop_plugin', 'assets', 'desktop-plugins', 'janitor', 'plugin.js')
// Its own module instance (query string): build.test.mjs imports this file after
// servicios-plugin.test.mjs, whose harness already loaded plugin.js with its stubs.
const PLUGIN_URL = `${pathToFileURL(PLUGIN_FILE).href}?obreros`

const dataUrl = source => `data:text/javascript,${encodeURIComponent(source)}`

const STUBS = {
  '@hermes/plugin-sdk': dataUrl(`
    export const world = { queries: {}, rest: [], cache: {}, profile: 'default', connectionId: null }
    export const host = {
      state: { profile: { get: () => world.profile }, connectionId: { get: () => world.connectionId } },
      paneVisibility: () => ({ get: () => true }),
      navigate: p => { world.navigated = p }, newChat: () => {}, notify: () => {},
      composer: { getDraft: async () => null, setDraft: async () => true, insertText: async () => true, focus: () => {} }
    }
    export const ROUTES_AREA = 'routes'
    export const PANES_AREA = 'panes'
    export const SIDEBAR_NAV_AREA = 'sidebar.nav'
    export const PALETTE_AREA = 'palette'
    const tag = name => { const c = props => ({ t: name, p: props }); c.displayName = name; return c }
    export const Badge = tag('Badge')
    export const Button = tag('Button')
    export const ErrorState = tag('ErrorState')
    export const Input = tag('Input')
    export const Switch = tag('Switch')
    export const useQuery = options => {
      const key = options.queryKey.join('/')
      world.queries[key] = options
      return world.cache[key] ?? { isPending: true }
    }
    export const useQueryClient = () => ({
      invalidateQueries: ({ queryKey }) => { world.invalidated = queryKey.join('/') },
      cancelQueries: async () => {},
      setQueryData: (queryKey, data) => { world.cache[queryKey.join('/')] = { data, isSuccess: true } }
    })
    export const useValue = atom => atom.get()
  `),
  react: dataUrl(`
    export const useState = initial => {
      const hooks = globalThis.__hooks
      const slot = hooks.cursor++
      if (!(slot in hooks.slots)) hooks.slots[slot] = initial
      return [hooks.slots[slot], next => { hooks.slots[slot] = typeof next === 'function' ? next(hooks.slots[slot]) : next }]
    }
    export default {}
  `),
  'react/jsx-runtime': dataUrl('export const jsx = (t, p, key) => ({ t, p, key }); export const jsxs = jsx')
}

module.registerHooks({
  resolve(specifier, context, nextResolve) {
    if (context.parentURL === PLUGIN_URL) {
      if (!(specifier in STUBS)) {
        throw new Error(`plugin imports ${specifier}: the desktop runtime loader refuses it`)
      }

      return { shortCircuit: true, url: STUBS[specifier] }
    }

    return nextResolve(specifier, context)
  },
  load(url, context, nextLoad) {
    return url === PLUGIN_URL ? { ...nextLoad(url, context), format: 'module' } : nextLoad(url, context)
  }
})

globalThis.__hooks = { slots: [], cursor: 0 }

const plugin = await import(PLUGIN_URL)
const sdk = await import(STUBS['@hermes/plugin-sdk'])

const OBREROS_KEY = profile => `plugin:janitor/obreros/${profile}`
const PROGRAMS_KEY = 'plugin:janitor/obreros-programas'
const JOB_KEY = (profile, id) => `plugin:janitor/obreros-trabajo/${profile}/${id}`
const connectionKey = () => `plugin:janitor/conexion/${sdk.world.connectionId ?? ''}/${sdk.world.profile}`

/** Expand function components and collect what a rendered tree shows. */
function render(node, out = { text: [], buttons: [], inputs: [], pres: [], raw: [] }) {
  if (node === null || node === undefined || node === false) {
    return out
  }

  if (typeof node === 'string' || typeof node === 'number') {
    out.text.push(String(node))

    return out
  }

  if (Array.isArray(node)) {
    node.forEach(child => render(child, out))

    return out
  }

  if (typeof node.t === 'function' && !node.t.displayName) {
    return render(node.t(node.p ?? {}), out)
  }

  if (node.p && 'dangerouslySetInnerHTML' in node.p) {
    out.raw.push(node.p)
  }

  if (node.t?.displayName === 'Button') {
    out.buttons.push(node.p)
  }

  if (node.t?.displayName === 'Input') {
    out.inputs.push(node.p)
  }

  if (node.t === 'pre') {
    out.pres.push(node.p.children)
  }

  render(node.p?.children, out)

  return out
}

function registered() {
  const contributions = []
  const ctx = {
    register: c => contributions.push(c),
    registerMany: cs => contributions.push(...cs),
    setTimeout: fn => (setImmediate(fn), () => {}),
    os: {},
    rest: async (pathname, options = {}) => {
      sdk.world.rest.push({ pathname, ...options })

      if (sdk.world.restError) {
        throw new Error(sdk.world.restError)
      }

      const answer = sdk.world.restByPath?.[pathname]

      return typeof answer === 'function' ? answer(options) : answer
    }
  }

  plugin.default.register(ctx)

  return contributions
}

/** Buttons call `void action()`: let the action's awaits finish. */
async function click(view, label) {
  const button = view.buttons.find(b => b.children === label)
  assert.ok(button, `there is a «${label}» button`)
  button.onClick()

  for (let i = 0; i < 5; i += 1) {
    await new Promise(resolve => setImmediate(resolve))
  }
}

function draw() {
  globalThis.__hooks.cursor = 0
  const page = registered().find(c => c.area === sdk.ROUTES_AREA && c.data.path === plugin.OBREROS_PATH)
  const rendered = render(page.render())

  return { ...rendered, all: rendered.text.join(' | ') }
}

/** A fresh screen. `connection`: a resolved connection, or 'pendiente' / 'fallida'. */
function screen({ connection = { mode: 'local' }, obreros, programs, jobs = {} } = {}) {
  globalThis.__hooks = { slots: [], cursor: 0 }
  sdk.world.rest = []
  sdk.world.restError = null
  sdk.world.queries = {}
  sdk.world.cache = {
    [connectionKey()]:
      connection === 'pendiente'
        ? { isPending: true }
        : connection === 'fallida'
          ? { isError: true, error: new Error('x') }
          : { data: connection, isSuccess: true }
  }

  if (obreros !== undefined) {
    sdk.world.cache[OBREROS_KEY(sdk.world.profile)] = obreros
  }

  if (programs !== undefined) {
    sdk.world.cache[PROGRAMS_KEY] = programs
  }

  for (const [key, value] of Object.entries(jobs)) {
    sdk.world.cache[key] = value
  }

  return draw()
}

const ID = '20261207-101500-0a1b2c3d'
const NOW = '2026-12-07T10:15:00+00:00'

const PROGRAMS = {
  data: {
    comprobado: NOW,
    programas: [
      { nombre: 'claude', instalado: true, version: '2.1.337', sesion: true, disponible: true, detalle: 'Instalado y con sesión iniciada (claude.ai).' },
      { nombre: 'codex', instalado: true, version: '0.174.0', sesion: false, disponible: false, detalle: 'Instalado, pero sin sesión: ejecuta «codex login».' }
    ]
  },
  isSuccess: true
}

const JOB = {
  id: ID,
  programa: 'codex',
  modo: 'revision',
  estado: 'terminado',
  creado: '2026-12-07T10:15:00+00:00',
  inicio: '2026-12-07T10:15:01+00:00',
  fin: '2026-12-07T10:19:06+00:00',
  copia: null,
  anterior: null,
  detalle: 'Se le negaron permisos',
  negadas: ['Bash'],
  pregunta: '¿Borro la tabla vieja?'
}

const STATE = {
  perfil: 'default',
  perfiles: [{ nombre: 'default', principal: true }, { nombre: 'obra', plantilla: 'creador-proyectos' }],
  activo: false,
  topes: { trabajos_a_la_vez: 2, minutos_por_trabajo: 30, tope_tokens_dia: null, tokens_ultimas_24h: 0 },
  carpetas: ['/home/u/proyectos/tienda'],
  copias: [{ id: '20261207-090000-aaaabbbb', origen: '/home/u/proyectos/tienda', base: 'a'.repeat(40), rama: 'janitor-obrero/x', arbol: '/home/u/.janitor/obreros-copias/x/arbol', programa: 'claude' }],
  trabajos: [JOB],
  total_trabajos: 1
}

const local = (state = STATE) => ({ obreros: { data: state, isSuccess: true }, programs: PROGRAMS })

// ---------------------------------------------------------------------------

test('Obreros is a page with its own sidebar entry and palette command, named in Spanish', () => {
  const contributions = registered()
  const page = contributions.find(c => c.area === sdk.ROUTES_AREA && c.data.path === plugin.OBREROS_PATH)
  const nav = contributions.find(c => c.area === sdk.SIDEBAR_NAV_AREA && c.data.path === plugin.OBREROS_PATH)
  const palette = contributions.find(c => c.area === sdk.PALETTE_AREA && c.data.id === 'janitor.obreros.open')

  assert.equal(plugin.OBREROS_PATH, '/obreros')
  assert.ok(page)
  assert.equal(nav.data.label, 'Obreros')
  assert.equal(palette.data.label, 'Abrir Obreros')
  palette.data.run()
  assert.equal(sdk.world.navigated, '/obreros')
})

test('paths built from a profile or a job id never leave their namespace', () => {
  assert.equal(plugin.obrerosPath('default'), '/perfiles/default/obreros')
  assert.equal(plugin.jobPath('obra', ID), `/perfiles/obra/obreros/trabajos/${ID}`)

  for (const bad of ['..', '../x', 'a/b', '', null, 'Default', '%2e%2e']) {
    assert.throws(() => plugin.obrerosPath(bad))
  }

  for (const bad of ['..', '../../config.yaml', `${ID}/..`, `${ID}x`, '20261207-101500-0A1B2C3D', '', null, 7]) {
    assert.equal(plugin.isValidJobId(bad), false, String(bad))
    assert.throws(() => plugin.jobPath('default', bad))
  }
})

test('each detection result has a badge, and the programs keep their own names', () => {
  assert.deepEqual(plugin.programBadge({ instalado: true, sesion: true, disponible: true }), { label: 'Se puede usar', variant: 'success' })
  assert.equal(plugin.programBadge({ instalado: true, sesion: false, disponible: false }).label, 'Sin sesión')
  assert.equal(plugin.programBadge({ instalado: true, sesion: null, disponible: false }).label, 'Sin comprobar la sesión')
  assert.equal(plugin.programBadge({ instalado: false, sesion: null, disponible: false }).label, 'No instalado')
  assert.equal(plugin.programLabel('claude'), 'Claude Code')
  assert.equal(plugin.programLabel('codex'), 'Codex')
})

test('every job state of the record has a Spanish label, and an unknown one says so', () => {
  // janitor/obreros/registro.py: ACTIVOS + FINALES.
  for (const state of ['en_cola', 'en_curso', 'terminado', 'fallido', 'bloqueado', 'cancelado', 'caducado', 'perdido']) {
    assert.notEqual(plugin.jobStateView(state).label, 'Desconocido', state)
  }

  assert.equal(plugin.jobStateView('otro').label, 'Desconocido')
  assert.equal(plugin.modeLabel('construccion'), 'Construcción')
})

test('a job line reads program, mode, when and how long it took or has been running', () => {
  const now = Date.parse('2026-12-07T10:30:00Z') / 1000

  assert.equal(plugin.durationText(JOB, now), '4 min 05 s')
  assert.equal(plugin.jobMeta(JOB, now), 'Codex · Revisión · hace 15 min · duró 4 min 05 s')

  const running = { ...JOB, estado: 'en_curso', fin: null }

  assert.equal(plugin.durationText(running, now), '14 min 59 s')
  assert.match(plugin.jobMeta(running, now), /lleva 14 min 59 s$/)
  assert.equal(plugin.durationText({ ...JOB, inicio: null, creado: 'no es fecha', fin: null }, now), '')
  assert.equal(plugin.durationText({ ...JOB, inicio: '2026-12-07T08:00:00Z', fin: '2026-12-07T10:05:00Z' }, now), '2 h 05 min')
})

test('the daily token cap must be a positive whole number', () => {
  assert.equal(plugin.parseTokenCap(' 200000 '), 200000)

  for (const bad of ['0', '-5', '1.5', '1e6', 'mucho', '', '   ', '9'.repeat(13)]) {
    assert.equal(plugin.parseTokenCap(bad), null, bad)
  }
})

test('against a backend on another machine the screen says why and asks nothing', () => {
  const view = screen({ connection: { mode: 'remote' }, ...local() })

  assert.match(view.all, /solo funciona cuando Janitor corre en este mismo equipo/)
  assert.equal(sdk.world.queries[OBREROS_KEY('default')].enabled, false)
  // The programs of another machine are never run: the detection is not even mounted.
  assert.equal(PROGRAMS_KEY in sdk.world.queries, false)
  assert.ok(!view.all.includes('Claude Code |'))
  assert.deepEqual(view.buttons, [])
})

test('nothing is asked of the backend until the connection is known to be local', () => {
  screen({ connection: 'pendiente' })
  assert.equal(sdk.world.queries[OBREROS_KEY('default')].enabled, false)
  assert.equal(PROGRAMS_KEY in sdk.world.queries, false)

  const failed = screen({ connection: 'fallida' })
  assert.equal(sdk.world.queries[OBREROS_KEY('default')].enabled, false)
  assert.match(failed.all, /No se pudo contactar con el motor de Janitor/)

  screen(local())
  assert.equal(sdk.world.queries[OBREROS_KEY('default')].enabled, true)
  assert.equal(sdk.world.queries[PROGRAMS_KEY].enabled, true)
})

test('the programs are detected when the screen asks and on the button, never on a timer', async () => {
  screen(local())
  const detection = sdk.world.queries[PROGRAMS_KEY]

  assert.equal(detection.refetchInterval, undefined)
  assert.equal(detection.staleTime, Infinity)
  // The job list only reads the record, so it may follow running jobs.
  assert.equal(sdk.world.queries[OBREROS_KEY('default')].refetchInterval, plugin.REFRESH_MS)

  sdk.world.restByPath = { '/obreros/programas': () => PROGRAMS.data }
  const view = draw()
  await click(view, 'Comprobar de nuevo')

  assert.deepEqual(sdk.world.rest.map(r => [r.pathname, r.method]), [['/obreros/programas', 'POST']])
})

test('the screen shows each program, the function, the jobs, folders and copies', () => {
  const view = screen(local())

  for (const expected of [
    'Claude Code', 'Codex', 'Se puede usar', 'Sin sesión', 'versión 2.1.337',
    'Instalado, pero sin sesión: ejecuta «codex login».',
    'Desactivada', ID, 'Terminado', 'Pide una decisión tuya', 'Se le negaron permisos: Bash.',
    '/home/u/proyectos/tienda', '20261207-090000-aaaabbbb'
  ]) {
    assert.ok(view.all.includes(expected), expected)
  }

  // Read-only: the only actions are checking the programs, the function switch and opening a result.
  const labels = view.buttons.map(b => b.children)
  assert.deepEqual(labels.sort(), ['Activar…', 'Comprobar de nuevo', 'Ver el resultado'].sort())
})

test('activating takes two steps: the notice of the command first, then exactly what was shown', async () => {
  const notice = 'Antes de activar los obreros, lee esto:\n\n- aviso de prueba'
  sdk.world.restByPath = {
    '/perfiles/default/obreros/activar': options =>
      options.body?.confirmar
        ? { ...STATE, activo: true, activado: true, topes: { ...STATE.topes, tope_tokens_dia: 5000 } }
        : { aviso: notice, tope_tokens_dia: 5000, vista: 'v-1', activado: false }
  }
  let view = screen(local())

  // Without a cap typed (and none saved) nothing is asked of the backend.
  await click(view, 'Activar…')
  assert.deepEqual(sdk.world.rest, [])
  view = draw()
  assert.match(view.all, /Escribe el tope de tokens al día/)

  view.inputs.find(i => i['aria-label'] === 'Tope de tokens al día').onChange({ target: { value: '5000' } })
  view = draw()
  await click(view, 'Activar…')
  assert.deepEqual(sdk.world.rest.at(-1), { pathname: '/perfiles/default/obreros/activar', method: 'POST', body: { tope_tokens_dia: 5000 } })

  view = draw()
  // The notice is on screen as plain text, with the cap, before anything is switched on.
  assert.ok(view.pres.includes(notice))
  assert.match(view.all, /Tope: 5000 tokens/)
  await click(view, 'He leído el aviso: activar')

  assert.deepEqual(sdk.world.rest.at(-1).body, { tope_tokens_dia: 5000, vista: 'v-1', confirmar: true })
  assert.equal(sdk.world.cache[OBREROS_KEY('default')].data.activo, true)
})

test('a notice shown for one agent cannot be confirmed for another', async () => {
  sdk.world.restByPath = { '/perfiles/default/obreros/activar': () => ({ aviso: 'aviso', tope_tokens_dia: 5, vista: 'v', activado: false }) }
  let view = screen(local({ ...STATE, topes: { ...STATE.topes, tope_tokens_dia: 5 } }))

  await click(view, 'Activar…')
  view = draw()
  assert.ok(view.buttons.some(b => b.children === 'He leído el aviso: activar'))

  // The user switches the agent in the selector: the notice of «default» is gone.
  globalThis.__hooks.slots[0] = 'obra'
  sdk.world.cache[OBREROS_KEY('obra')] = { data: { ...STATE, perfil: 'obra' }, isSuccess: true }
  view = draw()
  assert.ok(!view.buttons.some(b => b.children === 'He leído el aviso: activar'))
})

test('a refused activation shows the backend\'s Spanish reason', async () => {
  sdk.world.restByPath = {}
  let view = screen(local({ ...STATE, topes: { ...STATE.topes, tope_tokens_dia: 5 } }))

  sdk.world.restError = '409: {"detail":"Lo que se iba a activar ya no es lo que se enseñó; vuelve a leer el aviso"}'
  await click(view, 'Activar…')
  view = draw()
  assert.match(view.all, /ya no es lo que se enseñó/)
})

test('an active function can be switched off, and says the jobs in progress go on', async () => {
  sdk.world.restByPath = { '/perfiles/default/obreros/desactivar': () => ({ ...STATE, activo: false }) }
  const view = screen(local({ ...STATE, activo: true }))

  assert.match(view.all, /Desactivar no detiene los trabajos en curso/)
  await click(view, 'Desactivar')
  assert.deepEqual(sdk.world.rest.at(-1), { pathname: '/perfiles/default/obreros/desactivar', method: 'POST', body: undefined })
  assert.equal(sdk.world.cache[OBREROS_KEY('default')].data.activo, false)
})

test('a result is read only when opened, and what the worker wrote is plain text', async () => {
  const hostile = '<img src=x onerror=alert(1)> **negrita** [enlace](javascript:alert(1))'
  let view = screen(local())

  assert.equal(sdk.world.queries[JOB_KEY('default', ID)].enabled, false)
  await click(view, 'Ver el resultado')
  sdk.world.cache[JOB_KEY('default', ID)] = { data: { ...JOB, respuesta: hostile, tokens_entrada: 10, tokens_salida: 3, coste_usd: 0.051, carpeta: '/home/u/proyectos/tienda' }, isSuccess: true }
  view = draw()

  assert.equal(sdk.world.queries[JOB_KEY('default', ID)].enabled, true)
  assert.ok(view.pres.includes(hostile), 'the answer travels as one text child of a <pre>')
  assert.deepEqual(view.raw, [], 'nothing is injected as HTML')
  assert.match(view.all, /Tokens: 10 de entrada, 3 de salida · coste estimado 0\.05 USD\./)
})

test('a job whose id does not have the record\'s shape is never asked for', () => {
  const view = screen(local({ ...STATE, trabajos: [{ ...JOB, id: '../../config' }] }))

  assert.ok(!view.buttons.some(b => b.children === 'Ver el resultado'))
  assert.equal(sdk.world.queries['plugin:janitor/obreros-trabajo/default/'].enabled, false)
})

test('nothing the screen can show says Hermes or is left in English', async () => {
  const screens = [
    screen({ connection: { mode: 'remote' } }),
    screen({ connection: 'fallida' }),
    screen({ connection: 'pendiente' }),
    screen({}),
    screen({ obreros: { isError: true, error: new Error("Error invoking remote method 'hermes:api': Error: 404: {\"detail\":\"Not Found\"}") }, programs: PROGRAMS }),
    screen({ obreros: { isError: true, error: new Error('x') }, programs: { isError: true, error: new Error('x') } }),
    screen(local()),
    screen(local({ ...STATE, activo: true, trabajos: [], copias: [], carpetas: [] }))
  ]

  for (const view of screens) {
    assert.ok(view.text.length > 0)
    assert.doesNotMatch(view.all, /hermes/i)
    assert.doesNotMatch(view.all, /\b(loading|retry|error|failed|not found|jobs?|workers?|enable|disable)\b/i)
  }
})

// --- Audit, round 1 ---------------------------------------------------------

test('when the engine could not be told after checking again, the screen says so', async () => {
  const aviso = 'La pantalla está al día, pero una conversación nueva de la app puede no verlo hasta que reinicies Janitor.'
  sdk.world.restByPath = { '/obreros/programas': () => ({ ...PROGRAMS.data, aviso }) }
  let view = screen(local())

  await click(view, 'Comprobar de nuevo')
  view = draw()
  assert.ok(view.all.includes(aviso))

  sdk.world.restByPath = { '/obreros/programas': () => PROGRAMS.data }
  await click(view, 'Comprobar de nuevo')
  assert.ok(!draw().all.includes(aviso))
})

test('a typed cap that is not a positive whole number is refused before asking anything', async () => {
  let view = screen(local({ ...STATE, topes: { ...STATE.topes, tope_tokens_dia: 5 } }))

  view.inputs.find(i => i['aria-label'] === 'Tope de tokens al día').onChange({ target: { value: '1.5' } })
  view = draw()
  await click(view, 'Activar…')

  assert.deepEqual(sdk.world.rest, [])
  assert.match(draw().all, /tiene que ser un número entero mayor que 0/)
})

test('while the activation is on its way it cannot be sent twice', async () => {
  let release
  sdk.world.restByPath = {
    '/perfiles/default/obreros/activar': options =>
      options.body?.confirmar ? new Promise(resolve => { release = resolve }) : { aviso: 'aviso', tope_tokens_dia: 5, vista: 'v', activado: false }
  }
  let view = screen(local({ ...STATE, topes: { ...STATE.topes, tope_tokens_dia: 5 } }))

  await click(view, 'Activar…')
  view = draw()
  await click(view, 'He leído el aviso: activar')
  view = draw()

  const confirm = view.buttons.find(b => b.children === 'He leído el aviso: activar')
  assert.equal(confirm.disabled, true)
  assert.equal(view.buttons.find(b => b.children === 'Cancelar').disabled, true)
  release({ ...STATE, activo: true, activado: true })
  await new Promise(resolve => setImmediate(resolve))
})

test('a refused confirmation takes the notice away: it has to be asked and read again', async () => {
  sdk.world.restByPath = {
    '/perfiles/default/obreros/activar': options => {
      if (options.body?.confirmar) {
        throw new Error('409: {"detail":"Lo que se iba a activar ya no es lo que se enseñó; vuelve a leer el aviso"}')
      }

      return { aviso: 'aviso de prueba', tope_tokens_dia: 5, vista: 'v', activado: false }
    }
  }
  let view = screen(local({ ...STATE, topes: { ...STATE.topes, tope_tokens_dia: 5 } }))

  await click(view, 'Activar…')
  view = draw()
  assert.ok(view.pres.includes('aviso de prueba'))
  await click(view, 'He leído el aviso: activar')
  view = draw()

  assert.ok(!view.pres.includes('aviso de prueba'))
  assert.ok(!view.buttons.some(b => b.children === 'He leído el aviso: activar'))
  assert.ok(view.buttons.some(b => b.children === 'Activar…'))
  assert.match(view.all, /vuelve a leer el aviso/)
})

test('refused permissions that are not names are not shown', () => {
  const view = screen(local({ ...STATE, trabajos: [{ ...JOB, negadas: ['Bash', { a: 1 }, 7, null, 'WebFetch'] }] }))

  assert.ok(view.all.includes('Se le negaron permisos: Bash, WebFetch.'))
  assert.doesNotMatch(view.all, /object|null|, 7/)
})

test('a job waiting for a decision says how to answer from a chat and from the terminal', () => {
  const view = screen(local())

  assert.match(view.all, /Si lo encargó Janitor en un chat, contéstale allí/)
  assert.ok(view.all.includes(`janitor obreros reanudar ${ID} --encargo ARCHIVO.json`))
})
