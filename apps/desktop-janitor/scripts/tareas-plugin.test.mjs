// F8-20: assigning a project task to an agent of its team, in the Janitor desktop plugin
// (backend: janitor/proyectos/ejecucion.py through janitor/desktop_plugin/proyectos.py).
// Same harness as obreros-plugin.test.mjs: the module is imported for real and only the
// specifiers the app's runtime loader provides resolve. Imported by build.test.mjs, so it
// runs in CI.

import assert from 'node:assert/strict'
import module from 'node:module'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const PLUGIN_FILE = path.resolve(HERE, '..', '..', '..', 'janitor', 'desktop_plugin', 'assets', 'desktop-plugins', 'janitor', 'plugin.js')
// Its own module instance (query string): other harnesses load plugin.js with their own stubs.
const PLUGIN_URL = `${pathToFileURL(PLUGIN_FILE).href}?tareas`

const dataUrl = source => `data:text/javascript,${encodeURIComponent(source)}`

const STUBS = {
  '@hermes/plugin-sdk': dataUrl(`
    export const world = { calls: [] }
    export const host = {
      state: { profile: { get: () => 'default' }, connectionId: { get: () => null } },
      paneVisibility: () => ({ get: () => true }),
      navigate: () => {}, newChat: () => {}, notify: () => {},
      openSession: async (id, options) => { world.calls.push(['openSession', id, options]) },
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
    export const useQuery = () => ({ isPending: true })
    export const useQueryClient = () => ({ invalidateQueries: () => {}, cancelQueries: async () => {}, setQueryData: () => {} })
    export const useValue = atom => atom.get()
  `),
  react: dataUrl(`
    export const useState = initial => {
      const hooks = globalThis.__tareasHooks
      const slot = hooks.cursor++
      if (!(slot in hooks.slots)) hooks.slots[slot] = typeof initial === 'function' ? initial() : initial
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

globalThis.__tareasHooks = { slots: [], cursor: 0 }

const plugin = await import(PLUGIN_URL)
const sdk = await import(STUBS['@hermes/plugin-sdk'])

function render(node, out = { text: [], buttons: [], fields: [], pres: [], notes: [] }) {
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

  if (node.t?.displayName === 'Button') {
    out.buttons.push(node.p)
  }

  if (node.t === 'textarea' || node.t === 'select') {
    out.fields.push(node.p)
  }

  if (node.t === 'pre') {
    out.pres.push(String(node.p.children))
  }

  if (node.p?.role === 'note') {
    out.notes.push(String(node.p.children))
  }

  render(node.p?.children, out)

  return out
}

/** Mounts a component with fresh state; `again()` re-renders it keeping its state. */
function mount(component, props) {
  globalThis.__tareasHooks = { slots: [], cursor: 0 }
  const draw = () => {
    globalThis.__tareasHooks.cursor = 0
    const out = render({ t: component, p: props })

    return {
      ...out,
      all: out.text.join(' | '),
      labels: out.buttons.map(b => b.children),
      button: label => out.buttons.find(b => b.children === label),
      field: label => out.fields.find(f => f['aria-label'] === label),
      again: draw
    }
  }

  return draw()
}

function fakeCtx(answers) {
  const calls = []

  return {
    calls,
    rest: async (pathname, options = {}) => {
      calls.push({ pathname, ...options })
      const answer = answers[`${options.method ?? 'GET'} ${pathname}`]

      if (answer instanceof Error) {
        throw answer
      }

      return typeof answer === 'function' ? answer(options) : answer
    }
  }
}

const settle = () => new Promise(resolve => setImmediate(resolve))

/** Buttons run `() => void action()`: nothing to await, so the test waits for the work to settle. */
async function click(view, label) {
  const button = view.button(label)

  assert.ok(button, `no button «${label}»`)
  button.onClick()
  await settle()
}
const CARD = { id: 't_00000000000a', titulo: 'Arreglar el carrito', columna: 'por_hacer', archivada: false }
const OPTIONS = [
  { nombre: 'default', principal: true, etiqueta: 'Janitor (principal) — principal' },
  { nombre: 'obra', etiqueta: 'obra — constructor' }
]
const ASSIGN = '/proyectos/tienda/tareas/t_00000000000a/asignar'
const PLAN = {
  proyecto: 'tienda',
  tarea: { id: CARD.id, titulo: CARD.titulo },
  indicaciones: 'Empieza por el test que falla.',
  agente: { nombre: 'obra', rol: 'constructor', modelo: 'modelo-x', proveedor: 'minimax', clave: 'configurada' },
  aprobaciones: { modo: 'manual', permitidos: [] },
  copia: { id: '20261208-101010-0a0b0c0d', carpeta: '/j/proyectos-trabajos/copias/20261208-101010-0a0b0c0d/arbol', base: 'a'.repeat(40), rama: 'janitor-tarea/20261208-101010-0a0b0c0d', repositorio: '/p/tienda' },
  topes: { turnos: 60, minutos: 30, tope_tokens_dia: 200000, a_la_vez_proyecto: 2 },
  uso: { tokens_ultimas_24h: 1500, en_marcha: 0, sin_leer: [] },
  encargo: 'Eres «obra», un agente de Janitor…',
  avisos: [
    'Esto llama a tu proveedor de IA y gasta tokens; cuántos, no se sabe hasta que termine.',
    'La copia es la carpeta de trabajo del agente, no una jaula: tiene terminal y puede leer y escribir fuera de ella si se lo propone.',
    'Nadie le contesta mientras trabaja: los comandos que el motor marca como peligrosos se deniegan directamente.',
    'Al terminar, Janitor guarda lo que haya en la copia en un commit suyo sobre la rama janitor-tarea/20261208-101010-0a0b0c0d.'
  ],
  vista: 'v'.repeat(64),
  asignada: false
}
const conflict = message => new Error(`409: ${JSON.stringify({ detail: message })}`)

test('assigning shows the plan first and confirms exactly that plan: same agent, copy and view', async () => {
  const done = []
  const ctx = fakeCtx({ [`POST ${ASSIGN}`]: options => (options.body.confirmar ? { asignada: true, tareas: { trabajos: {} } } : PLAN) })
  let view = mount(plugin.TaskAssign, { card: CARD, ctx, name: 'tienda', onClose: () => {}, onDone: d => done.push(d), options: OPTIONS })

  // Only the team is offered, and nothing is sent before the user asks for the plan.
  assert.deepEqual(view.field('Agente').children.map(o => o.p.value), ['default', 'obra'])
  assert.equal(ctx.calls.length, 0)
  view.field('Agente').onChange({ target: { value: 'obra' } })
  view = view.again()
  view.field('Indicaciones para el agente').onChange({ target: { value: PLAN.indicaciones } })
  view = view.again()
  assert.ok(!view.labels.includes('Asignar y empezar'), 'no confirmation before a plan')
  await click(view, 'Ver el plan')
  view = view.again()

  assert.deepEqual(ctx.calls[0].body, { agente: 'obra', indicaciones: PLAN.indicaciones })
  assert.equal(ctx.calls[0].method, 'POST')
  // What will happen, before it happens: agent, model, provider, copy, base, branch, caps, spend.
  assert.match(view.all, /obra \(constructor\), con el modelo modelo-x de minimax/)
  assert.match(view.all, /copias\/20261208-101010-0a0b0c0d\/arbol/)
  assert.match(view.all, /Desde el commit aaaaaaaaaaaa, en la rama janitor-tarea\/20261208-101010-0a0b0c0d, que queda en tu repositorio/)
  assert.match(view.all, /60 turnos y 30 minutos por tarea; 2 trabajos a la vez en el proyecto/)
  // The spend shown is the one count of the project: assigned tasks and the team's obreros.
  assert.match(view.all, /con tareas asignadas y obreros del equipo: 1\.?500 tokens; trabajos en marcha: 0\./)
  assert.ok(view.notes.some(n => /gasta tokens/.test(n)))
  assert.ok(view.notes.some(n => /no una jaula/.test(n)))
  assert.ok(view.notes.some(n => /se deniegan directamente/.test(n)))
  assert.deepEqual(view.pres, [PLAN.encargo])

  await click(view, 'Asignar y empezar')
  assert.deepEqual(ctx.calls[1].body, { agente: 'obra', indicaciones: PLAN.indicaciones, copia: PLAN.copia.id, vista: PLAN.vista, confirmar: true })
  assert.equal(done.length, 1)
})

test('a plan that went stale is not confirmed again: the engine reason shows and the plan is gone', async () => {
  const ctx = fakeCtx({
    [`POST ${ASSIGN}`]: options => {
      if (options.body.confirmar) {
        throw conflict('Algo cambió desde que se enseñó el plan (el proyecto, la tarea, el agente o su commit): vuelve a revisarlo')
      }

      return PLAN
    }
  })
  const done = []
  let view = mount(plugin.TaskAssign, { card: CARD, ctx, name: 'tienda', onClose: () => {}, onDone: d => done.push(d), options: OPTIONS })

  await click(view, 'Ver el plan')
  view = view.again()
  await click(view, 'Asignar y empezar')
  view = view.again()

  assert.equal(done.length, 0)
  assert.match(view.all, /Algo cambió desde que se enseñó el plan/)
  assert.ok(!view.labels.includes('Asignar y empezar'), 'the stale plan cannot be confirmed')
  assert.ok(view.labels.includes('Ver el plan'))
})

test('instructions over the limit are refused before asking the engine', async () => {
  const ctx = fakeCtx({})
  let view = mount(plugin.TaskAssign, { card: CARD, ctx, name: 'tienda', onClose: () => {}, onDone: () => {}, options: OPTIONS })

  view.field('Indicaciones para el agente').onChange({ target: { value: 'x'.repeat(plugin.ASSIGN_TEXT_MAX + 1) } })
  view = view.again()
  await click(view, 'Ver el plan')
  view = view.again()

  assert.equal(ctx.calls.length, 0)
  assert.match(view.all, /no pueden pasar de 4000 caracteres/)
})

test('a running job can be cancelled, and its copy cannot be read or retired while the agent writes', async () => {
  const job = { id: '20261208-101010-0a0b0c0d', agente: 'obra', estado: 'en_curso', tokens: 12000, tokens_en_curso: true, copia: { existe: true, rama: 'janitor-tarea/x' } }
  const changed = []
  const path = `/proyectos/tienda/trabajos/${job.id}/cancelar`
  const ctx = fakeCtx({ [`POST ${path}`]: { trabajo: { ...job, estado: 'cancelado' }, tareas: { trabajos: {} } } })
  const view = mount(plugin.TaskJob, { ctx, job, name: 'tienda', now: 0, onChanged: t => changed.push(t), profiles: [] })

  assert.match(view.all, /Trabajando/)
  assert.match(view.all, /12\.000 tokens hasta ahora/)
  assert.ok(!view.labels.includes('Ver el cambio'))
  assert.ok(!view.labels.includes('Retirar la copia'))
  await click(view, 'Cancelar el trabajo')
  assert.deepEqual(ctx.calls.map(c => [c.method, c.pathname]), [['POST', path]])
  assert.equal(changed.length, 1)
})

test('a finished job shows its change read-only, opens its session and retires its copy in two steps', async () => {
  const job = {
    id: '20261208-101010-0a0b0c0d', agente: 'obra', estado: 'terminado', tokens: 2020, sesion: 's-1', respuesta: 'Arreglé el carrito.',
    copia: { existe: true, rama: 'janitor-tarea/20261208-101010-0a0b0c0d', carpeta: '/j/copia' }
  }
  const base = `/proyectos/tienda/trabajos/${job.id}`
  const ctx = fakeCtx({
    [`GET ${base}`]: { ...job, registro: '' },
    [`GET ${base}/cambio`]: { rama: job.copia.rama, archivos: [{ estado: 'A', ruta: 'carrito.py' }], parche: '+print(1)\n', recortado: false },
    [`DELETE ${base}/copia`]: { papelera: '/j/papelera/x', rama: job.copia.rama, rama_borrada: false, avisos: ['La rama se queda.'], tareas: {} }
  })
  let view = mount(plugin.TaskJob, { ctx, job, name: 'tienda', now: 0, onChanged: () => {}, profiles: [{ nombre: 'obra' }] })

  assert.match(view.all, /Terminada/)
  assert.ok(!view.labels.includes('Cancelar el trabajo'))
  await click(view, 'Ver el trabajo')
  view = view.again()
  assert.match(view.all, /Arreglé el carrito\./)
  assert.match(view.all, /Nada se aplica a tu carpeta/)
  // The engine's own log is labelled as such: it may be in English and it is not translated.
  assert.ok(!view.pres.length)
  await click(view, 'Abrir la sesión del trabajo')
  assert.deepEqual(sdk.world.calls.at(-1), ['openSession', 's-1', { profile: 'obra' }])

  await click(view, 'Ver el cambio')
  view = view.again()
  assert.ok(view.pres.includes('+print(1)\n'))
  assert.match(view.all, /A carrito\.py/)
  assert.match(view.all, /Es el cambio de la rama janitor-tarea\/20261208-101010-0a0b0c0d desde su commit base\. Solo para leer: Janitor no lo aplica a tu proyecto/)
  // Nothing on the page applies, merges or pushes the change.
  assert.doesNotMatch(view.labels.join(' | '), /aplicar|integrar|fusionar|merge|push/i)

  view.button('Retirar la copia').onClick()
  view = view.again()
  assert.ok(!ctx.calls.some(c => c.method === 'DELETE'), 'retiring asks first')
  assert.match(view.all, /papelera de Janitor/)
  await click(view, 'Sí, a la papelera de Janitor')
  view = view.again()
  assert.deepEqual(ctx.calls.filter(c => c.method === 'DELETE').map(c => c.pathname), [`${base}/copia`])
  assert.match(view.all, /La rama se queda\./)
})

test('a card is offered for assignment only when it is live and has nothing running', () => {
  const live = { ...CARD }
  const running = [{ id: 'j1', estado: 'en_curso' }]

  assert.equal(plugin.canAssign(live, []), true)
  assert.equal(plugin.canAssign(live, [{ id: 'j0', estado: 'terminado' }]), true)
  assert.equal(plugin.canAssign(live, running), false)
  assert.equal(plugin.canAssign({ ...CARD, archivada: true }, []), false)
  assert.equal(plugin.anyActiveAssignment({ trabajos: { a: [{ id: 'j0', estado: 'terminado' }], b: running } }), true)
  assert.equal(plugin.anyActiveAssignment({ trabajos: { a: [{ id: 'j0', estado: 'fallido' }] } }), false)
  assert.deepEqual(plugin.cardAssignments({ trabajos: { [CARD.id]: running } }, CARD.id), running)
  assert.deepEqual(plugin.cardAssignments({}, CARD.id), [])
})

test('nothing the assignment shows says Hermes or is left in English', async () => {
  const ctx = fakeCtx({ [`POST ${ASSIGN}`]: PLAN })
  let view = mount(plugin.TaskAssign, { card: CARD, ctx, name: 'tienda', onClose: () => {}, onDone: () => {}, options: OPTIONS })
  const seen = [view.all, view.labels.join(' ')]

  await click(view, 'Ver el plan')
  view = view.again()
  seen.push(view.all, view.labels.join(' '))

  for (const state of ['en_cola', 'en_curso', 'terminado', 'fallido', 'cancelado', 'caducado', 'perdido']) {
    const job = { id: 'j', agente: 'obra', estado: state, detalle: 'x', tokens: 1, copia: { existe: true } }
    const shown = mount(plugin.TaskJob, { ctx: fakeCtx({}), job, name: 'tienda', now: 0, onChanged: () => {}, profiles: [] })

    seen.push(shown.all, shown.labels.join(' '))
  }

  const text = seen.join(' | ')

  assert.doesNotMatch(text, /hermes/i)
  assert.doesNotMatch(text, /\b(the|cancel|retry|running|failed|done|assign|plan view|tokens so far)\b/i)
})

test('the task list polls only while a job runs', () => {
  assert.equal(plugin.tasksRefetchInterval({ trabajos: { a: [{ id: 'j0', estado: 'terminado' }] } }), false)
  assert.equal(plugin.tasksRefetchInterval(undefined), false)
  assert.equal(typeof plugin.tasksRefetchInterval({ trabajos: { a: [{ id: 'j1', estado: 'en_cola' }] } }), 'number')
})

test('a finished job says which branch holds the change, in a Janitor commit, and that integrating it is up to the user', async () => {
  const rama = 'janitor-tarea/20261208-101010-0a0b0c0d'
  const sha = 'b'.repeat(40)

  assert.deepEqual(plugin.branchLines({ rama: { nombre: rama, punta: sha, commit_janitor: sha, con_cambio: true, aviso: '' } }), [
    `La rama ${rama} queda en tu repositorio con el cambio en un commit de Janitor (bbbbbbbbbbbb). Integrarla es cosa tuya: Janitor no la aplica a ninguna otra rama.`
  ])
  assert.match(plugin.branchLines({ rama: { nombre: rama, punta: 'a'.repeat(40), con_cambio: false } })[0], /no tiene cambios/)
  // Everything the agent left was kept out of the commit: the lines must not say it left nothing.
  const leftOut = plugin.branchLines({
    rama: { nombre: rama, punta: 'a'.repeat(40), con_cambio: false, omitidos: ['enorme.bin'], aviso: '1 archivo(s) de más de 50 MiB no entraron en el commit y se quedan solo en la copia: enorme.bin' }
  })
  assert.ok(!leftOut.join(' ').includes('no dejó nada'), leftOut.join(' '))
  assert.match(leftOut[0], /se queda solo en la copia/)
  assert.match(leftOut.at(-1), /enorme\.bin/)
  assert.deepEqual(plugin.branchLines({ rama: { nombre: rama, con_cambio: true, punta: sha, aviso: 'Un archivo grande se quedó fuera.' } }).at(-1), 'Un archivo grande se quedó fuera.')

  // With the copy already retired, the change is still read from the branch.
  const job = { id: 'j2', agente: 'obra', estado: 'fallido', detalle: 'x', copia: { existe: false, rama }, rama: { nombre: rama, punta: sha, con_cambio: true } }
  const ctx = fakeCtx({
    [`GET /proyectos/tienda/trabajos/j2`]: { ...job, registro: 'Traceback: provider error', tokens_cuentan: 'El tope cuenta todo.' },
    [`GET /proyectos/tienda/trabajos/j2/cambio`]: { rama, archivos: [], parche: '', pendiente: '' }
  })
  let view = mount(plugin.TaskJob, { ctx, job, name: 'tienda', now: 0, onChanged: () => {}, profiles: [] })

  assert.ok(view.labels.includes('Ver el cambio'))
  await click(view, 'Ver el trabajo')
  view = view.again()
  assert.match(view.all, /Registro del motor, tal cual lo escribió \(puede estar en inglés\)/)
  assert.match(view.all, /El tope cuenta todo\./)
  await click(view, 'Ver el cambio')
  view = view.again()
  assert.match(view.all, /no tiene cambios sobre su commit base/)
})

test('a spend that did not come from the agent record says so next to the tokens', () => {
  const job = { agente: 'default', tokens: 2020, tokens_en_curso: false, fin: null, inicio: null, creado: null }
  assert.doesNotMatch(plugin.assignmentLine(job, [], 0), /no se pudo comprobar/)
  const line = plugin.assignmentLine({ ...job, gasto_sin_comprobar: true }, [], 0)
  assert.match(line, /2[.\s ]?020 tokens · no se pudo comprobar el gasto en el registro del agente/)
})
