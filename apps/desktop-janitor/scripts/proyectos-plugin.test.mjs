// F8-06 and F8-07: the "Proyectos" tab of the Janitor desktop plugin (next to
// Sesiones and Bots) and the page of one project (adoption, card, sessions). Same harness as servicios-plugin.test.mjs: the module is imported for
// real and only the specifiers the app's runtime loader provides resolve.

import assert from 'node:assert/strict'
import module from 'node:module'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const PLUGIN_FILE = path.resolve(HERE, '..', '..', '..', 'janitor', 'desktop_plugin', 'assets', 'desktop-plugins', 'janitor', 'plugin.js')
const PLUGIN_URL = pathToFileURL(PLUGIN_FILE).href

const dataUrl = source => `data:text/javascript,${encodeURIComponent(source)}`

// A tiny React stand-in: components are called as plain functions and the tree
// is walked for its text, so a pane can be rendered per state without a DOM.
const STUBS = {
  '@hermes/plugin-sdk': dataUrl(`
    export const world = { queries: {}, rest: [], picked: null, cache: {}, profile: 'default', connectionId: null, visible: true, cancelled: [], calls: [], invalidatedAll: [], titleFailures: 0 }
    export const host = {
      state: { profile: { get: () => world.profile }, connectionId: { get: () => world.connectionId } },
      paneVisibility: id => ((world.visibilityId = id), { get: () => world.visible }),
      navigate: p => { world.navigated = p }, newChat: () => { world.calls.push(['newChat']) }, notify: n => { world.calls.push(['notify', n]) },
      request: async (method, params) => {
        world.calls.push(['request', method, params])
        if (method === 'session.title' && world.titleFailures > 0) {
          world.titleFailures -= 1
          throw new Error('4022: title already in use')
        }
        return method === 'session.create' ? { session_id: 'run-1', stored_session_id: 'stored-1' } : {}
      },
      openSession: async (id, options) => { world.calls.push(['openSession', id, options]) },
      composer: {
        getDraft: async () => null,
        setDraft: async (id, text) => (world.calls.push(['setDraft', id, text]), true),
        insertText: async () => true,
        focus: id => { world.calls.push(['focus', id]) }
      }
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
      invalidateQueries: ({ queryKey }) => { world.invalidated = queryKey.join('/'); world.invalidatedAll.push(world.invalidated) },
      cancelQueries: async ({ queryKey }) => { world.cancelled.push(queryKey.join('/') + '@' + world.rest.length) },
      setQueryData: (queryKey, data) => { world.cache[queryKey.join('/')] = { data } }
    })
    export const useValue = atom => atom.get()
  `),
  // State that really changes: one slot per useState call, in call order, kept between
  // renders of the same screen (the test resets it when it mounts a new one).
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

const PROJECTS_KEY = 'plugin:janitor/proyectos'
const connectionKey = () => `plugin:janitor/conexion/${sdk.world.connectionId ?? ''}/${sdk.world.profile}`

/** Expand function components and collect { text, buttons } of a rendered tree. */
function render(node, out = { text: [], buttons: [], inputs: [], switches: [], selects: [] }) {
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

  if (node.t?.displayName === 'Input' || node.t === 'textarea') {
    out.inputs.push(node.p)
  }

  if (node.t?.displayName === 'Switch') {
    out.switches.push(node.p)
  }

  if (node.t === 'select') {
    out.selects.push(node.p)
  }

  render(node.p?.children, out)

  return out
}

function registered() {
  const contributions = []
  const ctx = {
    register: c => contributions.push(c),
    registerMany: cs => contributions.push(...cs),
    // Only the hand-off to a new chat waits; here it waits for nothing.
    setTimeout: fn => (setImmediate(fn), () => {}),
    os: { pickOpenPath: async options => ((sdk.world.pickOptions = options), sdk.world.picked) },
    rest: async (pathname, options = {}) => {
      sdk.world.rest.push({ pathname, ...options })

      if (sdk.world.restError) {
        throw new Error(sdk.world.restError)
      }

      const answer = sdk.world.restByPath?.[pathname] ?? sdk.world.restResult

      return typeof answer === 'function' ? answer(options) : answer
    }
  }

  plugin.default.register(ctx)

  return contributions
}

/** `connection`: a resolved connection object, or 'pendiente' / 'fallida'. */
function pane({ connection = { mode: 'local' }, projects } = {}) {
  globalThis.__hooks = { slots: [], cursor: 0 }
  sdk.world.cache = {
    [connectionKey()]:
      connection === 'pendiente'
        ? { isPending: true }
        : connection === 'fallida'
          ? { isError: true, error: new Error('x') }
          : { data: connection, isSuccess: true }
  }

  if (projects !== undefined) {
    sdk.world.cache[PROJECTS_KEY] = projects
  }

  const contribution = registered().find(c => c.area === sdk.PANES_AREA)
  const rendered = render(contribution.render())

  return { ...rendered, all: rendered.text.join(' | ') }
}

const PROJECT = {
  nombre: 'tienda',
  titulo: 'Tienda en línea',
  descripcion: 'Backend de pedidos.',
  ruta: '/p/tienda',
  git: { rama: 'main', commit: null },
  tiene_ficha: true,
  situacion: 'adoptado',
  sesiones: 3,
  ultima_actividad: 1_000_000
}

test('Proyectos is a pane docked into the sessions zone, like Bots, with a Spanish tab title', () => {
  const panes = registered().filter(c => c.area === sdk.PANES_AREA)

  assert.equal(panes.length, 1)
  const [tab] = panes
  assert.equal(tab.id, plugin.PROJECTS_PANE_ID)
  assert.equal(tab.title, 'Proyectos')
  assert.equal(tab.data.tabTitle(), 'Proyectos')
  assert.equal(tab.data.tabTitleText(), 'Proyectos')
  // The standing invariant that keeps it in the SESIONES | BOTS strip at every boot.
  assert.deepEqual(tab.data.dock, { pane: 'sessions', pos: 'center', enforce: true })
  assert.equal(tab.data.placement, 'left')
  assert.equal(typeof tab.render, 'function')
})

test('each backend answer maps to one screen of the tab', () => {
  const state = plugin.projectsPaneState

  assert.equal(state({ remote: true, payload: { carpeta: '/p', proyectos: [PROJECT] } }), 'remoto')
  assert.equal(state({ pending: true }), 'cargando')
  assert.equal(state({ connection: 'pendiente', payload: { carpeta: '/p', proyectos: [PROJECT] } }), 'cargando')
  assert.equal(state({ connection: 'fallida', payload: { carpeta: '/p', proyectos: [PROJECT] } }), 'error')
  assert.equal(state({ failed: true }), 'error')
  assert.equal(state({ payload: { carpeta: null, proyectos: [] } }), 'sin_carpeta')
  assert.equal(state({ payload: { carpeta: '/p', proyectos: [], error: 'La carpeta ya no existe' } }), 'carpeta_perdida')
  assert.equal(state({ payload: { carpeta: '/p', proyectos: [] } }), 'vacia')
  assert.equal(state({ payload: { carpeta: '/p', proyectos: [PROJECT] } }), 'lista')
  // A refetch that fails keeps showing the last list instead of an error screen.
  assert.equal(state({ failed: true, payload: { carpeta: '/p', proyectos: [PROJECT] } }), 'lista')
})

test('with no folder chosen the tab explains what a project is and offers the picker', async () => {
  sdk.world.rest = []
  const view = pane({ projects: { data: { carpeta: null, proyectos: [] } } })

  assert.match(view.all, /Cada carpeta que haya dentro será un proyecto/)
  assert.deepEqual(view.buttons.map(b => b.children), ['Elegir carpeta…'])

  // Picking a folder asks for a DIRECTORY and sends exactly that path to the backend.
  sdk.world.picked = '/home/yo/Proyectos'
  sdk.world.restResult = { carpeta: '/home/yo/Proyectos', proyectos: [PROJECT] }
  await view.buttons[0].onClick()
  await new Promise(resolve => setImmediate(resolve))

  assert.equal(sdk.world.pickOptions.directories, true)
  assert.deepEqual(sdk.world.rest, [{ pathname: '/proyectos/carpeta', method: 'PUT', body: { carpeta: '/home/yo/Proyectos' } }])
  // A refresh in flight is cancelled BEFORE the save, so it cannot bring the old folder back.
  assert.deepEqual(sdk.world.cancelled.slice(-1), ['plugin:janitor/proyectos@0'])
  assert.deepEqual(sdk.world.cache[PROJECTS_KEY].data, sdk.world.restResult)
})

test('cancelling the picker changes nothing', async () => {
  sdk.world.rest = []
  sdk.world.picked = null
  const view = pane({ projects: { data: { carpeta: null, proyectos: [] } } })

  await view.buttons[0].onClick()
  await new Promise(resolve => setImmediate(resolve))

  assert.deepEqual(sdk.world.rest, [])
})

test('the list shows each project with its title, folder, branch, sessions and state', () => {
  const other = { ...PROJECT, nombre: 'sin-ficha', titulo: '', descripcion: '', git: null, situacion: 'sin_adoptar', sesiones: 0, ultima_actividad: null }
  const view = pane({ projects: { data: { carpeta: '/home/yo/Proyectos', proyectos: [PROJECT, other], omitidos: [], avisos: [] } } })

  for (const expected of ['/home/yo/Proyectos', 'Tienda en línea', 'tienda', 'Backend de pedidos.', 'Adoptado', 'sin-ficha', 'Sin adoptar', 'sin sesiones']) {
    assert.ok(view.text.includes(expected), expected)
  }

  assert.ok(view.text.some(t => t.startsWith('main · 3 sesiones')))
  assert.deepEqual(view.buttons.map(b => b.children), ['Cambiar carpeta…', 'Nuevo proyecto'])
})

test('a project line reads branch, sessions and last activity; a card title never hides the folder name', () => {
  const now = 2_000_000

  assert.equal(plugin.projectMeta({ ...PROJECT, ultima_actividad: now - 7200 }, now), 'main · 3 sesiones · hace 2 h')
  assert.equal(plugin.projectMeta({ git: { rama: null, commit: '0123456789ab' }, sesiones: 1 }, now), 'commit 0123456789ab · 1 sesión')
  assert.equal(plugin.projectMeta({ git: null, sesiones: 0, ultima_actividad: null }, now), 'sin sesiones')
  assert.equal(plugin.projectTitle(PROJECT), 'Tienda en línea')
  assert.equal(plugin.projectTitle({ nombre: 'solo-carpeta', titulo: '  ' }), 'solo-carpeta')
})

test('relative time is in Spanish and never goes negative', () => {
  const now = 1_800_000_000
  const ago = seconds => plugin.relativeTime(now - seconds, now)

  assert.equal(ago(10), 'ahora')
  assert.equal(ago(-500), 'ahora')
  assert.equal(ago(600), 'hace 10 min')
  assert.equal(ago(3 * 3600), 'hace 3 h')
  assert.equal(ago(2 * 86_400), 'hace 2 d')
  assert.equal(ago(45 * 86_400), 'hace 1 mes')
  assert.equal(ago(100 * 86_400), 'hace 3 meses')
  assert.equal(ago(400 * 86_400), 'hace 1 año')
  assert.equal(ago(800 * 86_400), 'hace 2 años')
  assert.equal(plugin.relativeTime(null, now), '')
  assert.equal(plugin.relativeTime(0, now), '')
})

test('every project state has a label; an unknown one reads as not adopted', () => {
  assert.deepEqual(['adoptado', 'por_revisar', 'sin_adoptar'].map(s => plugin.situacionView(s).label), ['Adoptado', 'Por revisar', 'Sin adoptar'])
  assert.equal(plugin.situacionView('algo-nuevo').label, 'Sin adoptar')
})

test('what the list cannot show is said in Spanish', () => {
  const payload = {
    avisos: ['La carpeta de proyectos es ella misma un repositorio; quizá querías elegir la que lo contiene.'],
    omitidos: [{ nombre: 'atajo', motivo: 'es un enlace a otra carpeta' }, { nombre: 'x', motivo: 'no hay permiso para leerla' }],
    huerfanas: ['/p/borrado']
  }

  assert.deepEqual(plugin.projectsNotices(payload), [
    payload.avisos[0],
    '2 carpetas no se muestran: atajo (es un enlace a otra carpeta), x (no hay permiso para leerla).',
    'Hay un proyecto adoptado que ya no está en esta carpeta.'
  ])
  assert.deepEqual(plugin.projectsNotices({}), [])

  const view = pane({ projects: { data: { carpeta: '/p', proyectos: [PROJECT], ...payload } } })
  assert.ok(view.all.includes('2 carpetas no se muestran'))
})

test('a folder that disappeared and an empty folder are states, with a way out', () => {
  const lost = pane({ projects: { data: { carpeta: '/p', proyectos: [], error: 'La carpeta de proyectos /p ya no existe' } } })

  assert.ok(lost.text.includes('La carpeta de proyectos /p ya no existe'))
  // A folder that is gone gets no «Nuevo proyecto»: the skill would refuse it.
  assert.deepEqual(lost.buttons.map(b => b.children), ['Cambiar carpeta…'])

  const empty = pane({ projects: { data: { carpeta: '/p', proyectos: [] } } })

  assert.match(empty.all, /no tiene ninguna subcarpeta/)
  assert.deepEqual(empty.buttons.map(b => b.children), ['Cambiar carpeta…', 'Nuevo proyecto'])
})

test('against a backend on another machine the tab says why it does not work and asks nothing of it', () => {
  const view = pane({ connection: { mode: 'remote' }, projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } })

  assert.match(view.all, /solo funciona cuando Janitor corre en este mismo equipo/)
  assert.deepEqual(view.buttons, [])
  assert.ok(!view.text.includes('Tienda en línea'))
  // The list query is not even enabled: the remote backend is never asked about local folders.
  assert.equal(sdk.world.queries[PROJECTS_KEY].enabled, false)
  assert.equal(plugin.isRemoteConnection({ mode: 'local' }), false)
  assert.equal(plugin.isRemoteConnection(null), false)
})

test('nothing is asked of the backend until the connection is known to be local', () => {
  const waiting = pane({ connection: 'pendiente', projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } })

  assert.equal(sdk.world.queries[PROJECTS_KEY].enabled, false)
  assert.ok(!waiting.text.includes('Tienda en línea'))
  assert.deepEqual(waiting.buttons, [])

  const failed = pane({ connection: 'fallida' })

  assert.equal(sdk.world.queries[PROJECTS_KEY].enabled, false)
  assert.match(failed.all, /el motor de Janitor no respondió/)

  pane({ projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } })
  assert.equal(sdk.world.queries[PROJECTS_KEY].enabled, true)
})

test('the connection checked is the one the REST calls go through', async () => {
  const calls = []
  const bridge = {
    getConnection: async profile => (calls.push(['getConnection', profile]), { mode: 'local' }),
    getConnectionFor: async target => (calls.push(['getConnectionFor', target]), { mode: 'remote' })
  }

  // A registered connection (an agent of another machine in Bot Mode) is resolved by its id…
  assert.deepEqual(await plugin.resolveActiveConnection(bridge, 'ssh-casa', 'inv'), { mode: 'remote' })
  // …the local topology by the profile alone, like the app's own REST door.
  assert.deepEqual(await plugin.resolveActiveConnection(bridge, null, 'inv'), { mode: 'local' })
  assert.deepEqual(await plugin.resolveActiveConnection(bridge, 'local', undefined), { mode: 'local' })
  assert.deepEqual(calls, [
    ['getConnectionFor', { connectionId: 'ssh-casa', profile: 'inv' }],
    ['getConnection', 'inv'],
    ['getConnection', undefined]
  ])
  assert.equal(await plugin.resolveActiveConnection(undefined, 'ssh-casa', 'inv'), null)

  // The pane re-checks when either the connection or the profile changes.
  sdk.world.connectionId = 'ssh-casa'
  const remote = pane({ connection: { mode: 'remote' }, projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } })
  sdk.world.connectionId = null

  assert.match(remote.all, /solo funciona cuando Janitor corre en este mismo equipo/)
  assert.ok('plugin:janitor/conexion/ssh-casa/default' in sdk.world.queries)
})

test('the list is only refreshed while the tab is the one on screen', () => {
  const data = { projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } }

  sdk.world.visible = true
  pane(data)
  assert.equal(sdk.world.queries[PROJECTS_KEY].refetchInterval, plugin.PROJECTS_REFRESH_MS)
  assert.equal(sdk.world.visibilityId, `janitor:${plugin.PROJECTS_PANE_ID}`)

  sdk.world.visible = false
  pane(data)
  assert.equal(sdk.world.queries[PROJECTS_KEY].refetchInterval, false)
  sdk.world.visible = true
})

test('a backend error shows its own Spanish message, and a silent failure a generic one', () => {
  assert.equal(plugin.restDetail(new Error('400: {"detail":"La carpeta de proyectos debe ser una ruta absoluta"}')), 'La carpeta de proyectos debe ser una ruta absoluta')
  assert.equal(plugin.restDetail(new Error('500: Internal Server Error')), '')
  assert.equal(plugin.restDetail(new Error('Hermes desktop bridge unavailable')), '')
  assert.equal(plugin.restDetail(new Error('422: {"detail":[{"msg":"Input should be a valid dictionary"}]}')), '')
  // In the app the call crosses Electron's IPC, which wraps the message.
  const ipc = text => new Error(`Error invoking remote method 'hermes:api': Error: ${text}`)
  assert.equal(plugin.restStatus(ipc('409: {"detail":"x"}')), 409)
  assert.equal(
    plugin.restDetail(ipc('400: {"detail":"La carpeta de proyectos no puede ser la raíz del disco"}')),
    'La carpeta de proyectos no puede ser la raíz del disco'
  )
  // What the web server says by itself (an older engine without the route) is not Janitor's text.
  for (const own of [
    '404: {"detail":"Not Found"}',
    '405: {"detail":"Method Not Allowed"}',
    '404: {"detail":"No such API endpoint: /x"}',
    // Hermes v1.0's plugin host, when the call goes to another agent's backend.
    `504: {"detail":"plugin 'janitor' did not answer within 60s"}`,
    `502: {"detail":"plugin 'janitor' could not run in this profile's plugin host"}`
  ]) {
    assert.equal(plugin.restDetail(ipc(own)), '', own)
  }

  // Since v1.0 `ctx.rest` goes to the focused chat's agent: one without Janitor in plugins.enabled
  // refuses, and that one the user can fix, so it is said in Spanish.
  const refused = plugin.restDetail(ipc(`404: {"detail":"plugin 'janitor' is not enabled in this profile"}`))
  assert.equal(refused, plugin.NOT_ENABLED_TEXT)
  assert.match(refused, /plugins\.enabled/)
  assert.doesNotMatch(refused, /hermes/i)

  const failed = pane({ projects: { isError: true, error: new Error('500: {"detail":"/raiz/proyectos.yaml tiene un error de formato; corrígelo o bórralo"}') } })
  assert.ok(failed.text.includes('/raiz/proyectos.yaml tiene un error de formato; corrígelo o bórralo'))
  assert.deepEqual(failed.buttons.map(b => b.children), ['Reintentar'])

  const silent = pane({ projects: { isError: true, error: new Error('timeout') } })
  assert.match(silent.all, /el motor de Janitor no respondió/)
})

test('nothing the tab can show says Hermes or is left in English', () => {
  const screens = [
    pane({ connection: { mode: 'remote' } }),
    pane({ connection: 'fallida' }),
    pane({ projects: { isError: true, error: new Error("Error invoking remote method 'hermes:api': Error: 404: {\"detail\":\"Not Found\"}") } }),
    pane({}),
    pane({ projects: { isError: true, error: new Error('x') } }),
    pane({ projects: { data: { carpeta: null, proyectos: [] } } }),
    pane({ projects: { data: { carpeta: '/p', proyectos: [], error: 'La carpeta de proyectos /p ya no existe' } } }),
    pane({ projects: { data: { carpeta: '/p', proyectos: [] } } }),
    pane({ projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } })
  ]

  for (const screen of screens) {
    assert.ok(screen.text.length > 0)
    assert.doesNotMatch(screen.all, /hermes/i)
    assert.doesNotMatch(screen.all, /\b(loading|retry|choose|folder|projects?|sessions?|error|not found|failed)\b/i)
  }
})


// --- F10-45: the classic shell and the v1.0 redesign -----------------------------

/** A document whose <html data-shell> can change, and the MutationObserver the app would give. */
function fakeShell(shell) {
  const observers = []
  const doc = { documentElement: { getAttribute: name => (name === 'data-shell' ? shell : null) } }
  class Observer {
    constructor(callback) {
      this.callback = callback
      observers.push(this)
    }
    observe(target, options) {
      this.target = target
      this.options = options
    }
    disconnect() {
      this.disconnected = true
    }
  }
  const flip = next => {
    shell = next
    observers.filter(o => !o.disconnected).forEach(o => o.callback([]))
  }

  return { doc, Observer, observers, flip }
}

/** register() with a real-looking ctx: disposers that remove, and onDispose. */
function registeredLive() {
  const live = new Map()
  const disposers = []
  let next = 0
  const add = cs => {
    const keys = cs.map(c => {
      const key = next++
      live.set(key, c)
      return key
    })

    return () => keys.forEach(key => live.delete(key))
  }
  const ctx = {
    register: c => add([c]),
    registerMany: add,
    onDispose: fn => disposers.push(fn),
    setTimeout: () => () => {},
    os: {},
    rest: async () => ({})
  }

  plugin.default.register(ctx)

  return { now: () => [...live.values()], dispose: () => disposers.forEach(fn => fn()) }
}

function withDocument(shell, run) {
  const saved = { document: globalThis.document, MutationObserver: globalThis.MutationObserver }
  globalThis.document = shell.doc
  globalThis.MutationObserver = shell.Observer

  try {
    return run()
  } finally {
    globalThis.document = saved.document
    globalThis.MutationObserver = saved.MutationObserver
  }
}

test('the shell is read from <html data-shell>, and without a DOM it is the classic one', () => {
  assert.equal(plugin.isPortalShell(fakeShell('portal').doc), true)
  assert.equal(plugin.isPortalShell(fakeShell(null).doc), false)
  assert.equal(plugin.isPortalShell(undefined), false)

  const shell = fakeShell(null)
  const disposed = []
  const atom = plugin.shellAtom(fn => disposed.push(fn), shell.doc, shell.Observer)
  const seen = []
  atom.listen(value => seen.push(value))

  assert.equal(atom.get(), false)
  assert.deepEqual(shell.observers[0].options, { attributeFilter: ['data-shell'], attributes: true })
  shell.flip('portal')
  assert.equal(atom.get(), true)
  assert.equal(atom.value, true)
  shell.flip('portal')
  assert.deepEqual(seen, [true], 'an unrelated mutation is not a switch')
  disposed.forEach(fn => fn())
  assert.equal(shell.observers[0].disconnected, true)
})

test('«Proyectos» is a docked tab in the classic shell and a page with its navigation row in the redesign, never both', () => {
  const classic = plugin.projectsPlacement(false, { pane: () => 'pane', page: () => 'page' })
  assert.deepEqual(classic.map(c => c.area), [sdk.PANES_AREA])
  assert.deepEqual(classic[0].data.dock, { pane: 'sessions', pos: 'center', enforce: true })
  assert.equal(classic[0].render(), 'pane')

  const portal = plugin.projectsPlacement(true, { pane: () => 'pane', page: () => 'page' })
  assert.deepEqual(portal.map(c => c.area), [sdk.ROUTES_AREA, sdk.SIDEBAR_NAV_AREA])
  const [route, nav] = portal
  assert.equal(route.data.path, plugin.PROJECTS_PATH)
  assert.equal(route.render(), 'page')
  assert.deepEqual(nav.data, { codicon: 'project', label: 'Proyectos', path: plugin.PROJECTS_PATH })
  // A contributed path is one segment and never one of the app's own routes.
  assert.match(plugin.PROJECTS_PATH, /^\/[a-z]+$/)
  assert.notEqual(plugin.PROJECTS_PATH, plugin.PROJECT_PATH)
})

test('register() places «Proyectos» for the shell on screen and moves it when the user switches', () => {
  const shell = fakeShell('portal')
  const { now, dispose } = withDocument(shell, registeredLive)
  const projects = () =>
    now()
      .filter(c => c.id === plugin.PROJECTS_PANE_ID || c.id.startsWith('proyectos-'))
      .filter(c => c.area !== sdk.PALETTE_AREA)
      .map(c => c.area)

  assert.deepEqual(projects(), [sdk.ROUTES_AREA, sdk.SIDEBAR_NAV_AREA])
  assert.deepEqual(
    now().filter(c => c.area === sdk.SIDEBAR_NAV_AREA).map(c => c.data.label),
    ['Proyectos', 'Servicios', 'Skills', 'Plantillas', 'Obreros']
  )

  shell.flip(null)
  assert.deepEqual(projects(), [sdk.PANES_AREA])
  assert.ok(!now().some(c => c.data?.path === plugin.PROJECTS_PATH))

  shell.flip('portal')
  assert.deepEqual(projects(), [sdk.ROUTES_AREA, sdk.SIDEBAR_NAV_AREA])

  // Unloading the plugin stops following the shell.
  dispose()
  assert.equal(shell.observers.every(o => o.disconnected), true)
})

test('«Abrir Proyectos» in the palette goes to the page in the redesign and reveals the tab in classic', () => {
  for (const [value, expected] of [
    ['portal', { navigated: plugin.PROJECTS_PATH, revealed: undefined }],
    [null, { navigated: undefined, revealed: `janitor:${plugin.PROJECTS_PANE_ID}` }]
  ]) {
    const { now } = withDocument(fakeShell(value), registeredLive)
    const command = now().find(c => c.area === sdk.PALETTE_AREA && c.data.id === 'janitor.proyectos.open')

    sdk.world.navigated = undefined
    sdk.host.revealPane = id => {
      sdk.world.revealed = id
    }
    sdk.world.revealed = undefined
    command.data.run()
    assert.deepEqual({ navigated: sdk.world.navigated, revealed: sdk.world.revealed }, expected, String(value))
    delete sdk.host.revealPane
  }
})

test('the redesign\'s list page has its own title, needs no pane visibility and never says Hermes', () => {
  const { now } = withDocument(fakeShell('portal'), registeredLive)
  const route = now().find(c => c.area === sdk.ROUTES_AREA && c.data.path === plugin.PROJECTS_PATH)

  globalThis.__hooks = { slots: [], cursor: 0 }
  sdk.world.cache = {
    [connectionKey()]: { data: { mode: 'local' }, isSuccess: true },
    [PROJECTS_KEY]: { data: { carpeta: '/p', proyectos: [PROJECT] } }
  }
  sdk.world.visible = false
  const view = render(route.render())
  sdk.world.visible = true

  assert.equal(view.text[0], 'Proyectos')
  assert.ok(view.text.includes('Tienda en línea'))
  // A page is on screen while mounted: it refreshes even if the classic tab would be hidden.
  assert.equal(sdk.world.queries[PROJECTS_KEY].refetchInterval, plugin.PROJECTS_REFRESH_MS)
  assert.doesNotMatch(view.text.join(' | '), /hermes/i)
})

test('a project\'s page in the redesign leads back to the list, and says where to pick one', () => {
  const { now } = withDocument(fakeShell('portal'), registeredLive)
  const route = now().find(c => c.area === sdk.ROUTES_AREA && c.data.path === plugin.PROJECT_PATH)

  globalThis.__hooks = { slots: [], cursor: 0 }
  sdk.world.cache = {}
  const view = render(route.render())
  const back = view.buttons.find(b => b.children === '← Proyectos')

  assert.ok(back)
  sdk.world.navigated = undefined
  back.onClick()
  assert.equal(sdk.world.navigated, plugin.PROJECTS_PATH)
  assert.match(plugin.pickProjectText(true), /barra de navegación/)
  assert.match(plugin.pickProjectText(false), /pestaña Proyectos/)

  // Classic keeps the tab beside the page: no back button.
  const classic = withDocument(fakeShell(null), registeredLive).now()
  globalThis.__hooks = { slots: [], cursor: 0 }
  const plain = render(classic.find(c => c.area === sdk.ROUTES_AREA && c.data.path === plugin.PROJECT_PATH).render())
  assert.ok(!plain.buttons.some(b => b.children === '← Proyectos'))
})

test('the remote check follows the agent ctx.rest goes to: the focused chat\'s owner first', () => {
  assert.deepEqual(plugin.restRoute({ connectionId: 'srv-2', profile: 'inv' }, 'local', 'default'), { connectionId: 'srv-2', profile: 'inv' })
  assert.deepEqual(plugin.restRoute(null, 'local', 'default'), { connectionId: 'local', profile: 'default' })
  assert.deepEqual(plugin.restRoute({ connectionId: '', profile: 'inv' }, null, 'default'), { connectionId: null, profile: 'default' })

  sdk.host.state.focusedSessionOwner = { get: () => ({ connectionId: 'srv-2', profile: 'inv' }) }

  try {
    pane({ connection: { mode: 'remote' } })
    assert.ok(Object.keys(sdk.world.queries).includes('plugin:janitor/conexion/srv-2/inv'))
  } finally {
    delete sdk.host.state.focusedSessionOwner
  }
})


// --- F8-14: «Nuevo proyecto» -----------------------------------------------------

const skillsPayload = row => ({
  perfil: 'default',
  propositos: [{ id: 'proyectos', nombre: 'Proyectos', skills: row ? [{ id: 'janitor-project-create', activa: false, ...row }] : [] }]
})

/** The same pane drawn again with the state it kept (useState slots), as React would. */
function rerenderPane() {
  globalThis.__hooks.cursor = 0

  return render(registered().find(c => c.area === sdk.PANES_AREA).render())
}

async function clickNewProject(view) {
  const button = view.buttons.find(b => b.children === 'Nuevo proyecto')
  assert.ok(button, 'there is a «Nuevo proyecto» button')
  await button.onClick()
  // The hand-off retries on timers that fire on the next turns of the loop.
  for (let i = 0; i < 5; i += 1) {
    await new Promise(resolve => setImmediate(resolve))
  }
}

test('«Nuevo proyecto» activates the create skill in the active agent and leaves the request in a new chat, like Servicios', async () => {
  for (const profile of ['inv', 'default', 'inv']) {
    sdk.world.profile = profile
    sdk.world.rest = []
    sdk.world.calls = []
    sdk.world.restByPath = {
      [`/perfiles/${profile}/skills`]: skillsPayload({ disponible: true, otra_plataforma: false }),
      [`/perfiles/${profile}/skills/janitor-project-create`]: { ok: true, perfil: profile, skill: 'janitor-project-create' }
    }
    const view = pane({ projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } })

    await clickNewProject(view)

    assert.deepEqual(sdk.world.rest.map(r => [r.pathname, r.method ?? 'GET']), [
      [`/perfiles/${profile}/skills`, 'GET'],
      [`/perfiles/${profile}/skills/janitor-project-create`, 'POST']
    ])
    assert.deepEqual(sdk.world.calls, [['newChat'], ['setDraft', 'new', plugin.newProjectRequest()], ['focus', 'new']])
  }
  sdk.world.profile = 'default'
  sdk.world.restByPath = undefined

  // The request names the skill, asks for the plan before anything is created, and keeps adoption with the user.
  const request = plugin.newProjectRequest()
  assert.match(request, /janitor-project-create/)
  assert.match(request, /plan completo, ficha incluida/)
  assert.match(request, /pídeme confirmación antes de crear nada/)
  assert.match(request, /No lo adoptes/)
  assert.doesNotMatch(request, /\/p\b|hermes/i)
})

test('where the create skill cannot run, «Nuevo proyecto» says why and opens no chat', async () => {
  const cases = [
    [skillsPayload({ disponible: false, otra_plataforma: true }), /solo funciona en Linux/],
    [skillsPayload({ disponible: false, otra_plataforma: false }), /no está en esta instalación/],
    [skillsPayload(null), /no está en esta instalación/]
  ]

  for (const [payload, message] of cases) {
    sdk.world.rest = []
    sdk.world.calls = []
    sdk.world.restByPath = { '/perfiles/default/skills': payload }
    const view = pane({ projects: { data: { carpeta: '/p', proyectos: [] } } })

    await clickNewProject(view)

    assert.deepEqual(sdk.world.rest.map(r => r.method ?? 'GET'), ['GET'], 'nothing is activated')
    assert.deepEqual(sdk.world.calls, [])
    const again = rerenderPane()
    assert.ok(again.text.some(t => message.test(t)), String(message))
  }
  sdk.world.restByPath = undefined
})

test('a skill that cannot be activated, or a mute engine, opens no chat and says so in Spanish', async () => {
  for (const [setup, message] of [
    [() => { sdk.world.restByPath = { '/perfiles/default/skills': skillsPayload({ disponible: true }), '/perfiles/default/skills/janitor-project-create': { ok: false } } }, /No se pudo activar/],
    [() => { sdk.world.restError = 'timeout' }, /No se pudo contactar con el motor de Janitor/]
  ]) {
    sdk.world.rest = []
    sdk.world.calls = []
    setup()
    const view = pane({ projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } })

    await clickNewProject(view)
    sdk.world.restError = undefined
    sdk.world.restByPath = undefined

    assert.deepEqual(sdk.world.calls, [])
    const again = rerenderPane()
    assert.ok(again.text.some(t => message.test(t)), String(message))
  }
})

test('while «Nuevo proyecto» is on its way its buttons wait, so a double click opens one chat', async () => {
  let answer
  const pending = new Promise(resolve => { answer = resolve })
  sdk.world.rest = []
  sdk.world.calls = []
  sdk.world.restByPath = {
    '/perfiles/default/skills': () => pending,
    '/perfiles/default/skills/janitor-project-create': { ok: true }
  }
  // Like the DOM: a click reaches onClick only when the button on screen is not disabled.
  const clickOnScreen = async () => {
    const button = rerenderPane().buttons.find(b => b.children === 'Nuevo proyecto')
    return button.disabled ? undefined : button.onClick()
  }
  pane({ projects: { data: { carpeta: '/p', proyectos: [PROJECT] } } })
  const first = clickOnScreen()
  const second = clickOnScreen()

  const during = rerenderPane()
  assert.deepEqual(during.buttons.map(b => [b.children, b.disabled]), [['Cambiar carpeta…', true], ['Nuevo proyecto', true]])

  answer(skillsPayload({ disponible: true }))
  await first
  await second
  for (let i = 0; i < 5; i += 1) {
    await new Promise(resolve => setImmediate(resolve))
  }
  const after = rerenderPane()
  assert.deepEqual(after.buttons.map(b => b.disabled), [false, false])
  assert.equal(sdk.world.calls.filter(c => c[0] === 'newChat').length, 1)
  assert.deepEqual(sdk.world.rest.map(r => r.method ?? 'GET'), ['GET', 'POST'], 'one check and one activation')
  sdk.world.restByPath = undefined
})

test('availability of the create skill is read from the agent\'s skills screen', () => {
  assert.equal(plugin.projectCreateAvailability(skillsPayload({ disponible: true, otra_plataforma: false })), 'disponible')
  assert.equal(plugin.projectCreateAvailability(skillsPayload({ disponible: false, otra_plataforma: true })), 'otra_plataforma')
  assert.equal(plugin.projectCreateAvailability(skillsPayload({ disponible: false })), 'no_disponible')
  assert.equal(plugin.projectCreateAvailability(skillsPayload(null)), 'no_disponible')
  assert.equal(plugin.projectCreateAvailability(undefined), 'no_disponible')
  for (const code of ['otra_plataforma', 'no_disponible', 'activation_failed', 'unreachable', 'otro']) {
    assert.doesNotMatch(plugin.newProjectErrorText(code), /hermes|\b(skill not|failed|error|not found|projects?)\b/i)
  }
})


// --- F8-07: the page of one project --------------------------------------------

const DETAIL = {
  nombre: 'tienda',
  ruta: '/p/tienda',
  situacion: 'sin_adoptar',
  git: { rama: 'main', commit: null },
  ficha: { nombre: 'Tienda en línea', descripcion: 'Backend de pedidos.', instrucciones: 'Usa uv.', roles: ['principal'], skills: [], obrero: 'codex' },
  error_ficha: '',
  huella: 'h-adopcion',
  huella_edicion: 'h-edicion',
  instrucciones: [
    { etiqueta: 'AGENTS.md', ruta: '/p/tienda/AGENTS.md', tamano: 2048, heredado: false, apunta_fuera: false, legible: true },
    { etiqueta: '../AGENTS.md', ruta: '/p/AGENTS.md', tamano: 300, heredado: true, apunta_fuera: false, legible: true }
  ]
}
const SESSIONS = {
  sesiones: [
    { agente: 'default', id: 's1', titulo: 'Arreglo del carrito', vista_previa: '', ultima_actividad: 1_000 },
    { agente: 'inv', id: 's2', titulo: '', vista_previa: 'mira los logs', ultima_actividad: 900 }
  ],
  sin_leer: []
}

function page(detail, { sessions = SESSIONS, selected = 'tienda' } = {}) {
  const contributions = registered()
  const tab = contributions.find(c => c.area === sdk.PANES_AREA)

  globalThis.__hooks = { slots: [], cursor: 0 }
  sdk.world.cache = {
    [connectionKey()]: { data: { mode: 'local' }, isSuccess: true },
    [PROJECTS_KEY]: { data: { carpeta: '/p', proyectos: [PROJECT] } }
  }

  if (selected) {
    // Pick the project the way the user does: a click on its row in the tab.
    const row = find(tab.render(), node => node.p?.role === 'button')
    row.p.onClick()
  }

  if (detail) {
    sdk.world.cache['plugin:janitor/proyecto/tienda'] = { data: detail }
    sdk.world.cache['plugin:janitor/proyecto-sesiones/tienda'] = { data: sessions }
    sdk.world.cache['plugin:janitor/agentes'] = { data: { perfiles: [{ nombre: 'default', principal: true }, { nombre: 'inv' }] } }
  }

  const route = contributions.find(c => c.area === sdk.ROUTES_AREA && c.data.path === plugin.PROJECT_PATH)
  // The page mounts with fresh state; `again()` re-renders it keeping what changed since.
  const draw = () => {
    globalThis.__hooks.cursor = 0
    const rendered = render(route.render())

    const isRole = input => String(input['aria-label'] ?? '').startsWith('Rol de')
    const isTask = input => ['Nueva tarea', 'Título de la tarea'].includes(input['aria-label'])

    return {
      ...rendered,
      // The card editor's fields; the team's role fields and the task fields go apart.
      inputs: rendered.inputs.filter(input => !isRole(input) && !isTask(input)),
      roles: rendered.inputs.filter(isRole),
      taskInputs: rendered.inputs.filter(isTask),
      all: rendered.text.join(' | '),
      labels: rendered.buttons.map(b => b.children),
      button: label => rendered.buttons.find(b => b.children === label),
      again: draw
    }
  }

  globalThis.__hooks = { slots: [], cursor: 0 }

  return draw()
}

const settle = () => new Promise(resolve => setImmediate(resolve))

/** First node of a tree (function components expanded) that matches. */
function find(node, match) {
  if (!node || typeof node !== 'object') {
    return null
  }

  if (Array.isArray(node)) {
    for (const child of node) {
      const hit = find(child, match)

      if (hit) {
        return hit
      }
    }

    return null
  }

  if (typeof node.t === 'function' && !node.t.displayName) {
    return find(node.t(node.p ?? {}), match)
  }

  return match(node) ? node : find(node.p?.children, match)
}

test('with no project picked the page says where to pick one and asks the backend nothing', () => {
  // Runs before any row is clicked in this file: it is what a reload of the app leaves.
  sdk.world.cache = {}
  sdk.world.queries = {}
  const route = registered().find(c => c.area === sdk.ROUTES_AREA && c.data.path === plugin.PROJECT_PATH)
  const view = render(route.render())

  assert.match(view.text.join(' '), /Elige un proyecto en la pestaña Proyectos/)
  assert.deepEqual(Object.keys(sdk.world.queries), ['plugin:janitor/proyecto-elegido'])
})

test('a row of the list opens that project on its own page', () => {
  sdk.world.navigated = null
  const view = page(DETAIL)

  assert.equal(sdk.world.navigated, plugin.PROJECT_PATH)
  assert.equal(sdk.world.cache['plugin:janitor/proyecto-elegido'].data, 'tienda')
  assert.ok(view.text.includes('Tienda en línea'))
  // The page's own queries ask for THAT project, with its name encoded for the URL.
  assert.ok('plugin:janitor/proyecto/tienda' in sdk.world.queries)
  assert.equal(plugin.projectPath('notas sueltas ñ', '/sesiones'), '/proyectos/notas%20sueltas%20%C3%B1/sesiones')
  assert.equal(plugin.projectPath('a/b'), '/proyectos/a%2Fb')
})

test('before adopting, the user sees what the card declares and which instruction files the engine may load', () => {
  const view = page(DETAIL)

  for (const expected of ['Backend de pedidos.', 'Usa uv.', 'Roles que sugiere: principal', 'Programa de código que prefiere: codex']) {
    assert.ok(view.text.includes(expected), expected)
  }

  assert.match(view.all, /la ficha no elige agentes ni autoriza nada/)
  assert.match(view.all, /el motor puede cargar estos archivos como instrucciones en cualquier chat/)
  assert.ok(view.text.includes('AGENTS.md · 2,0 KB'))
  assert.ok(view.text.includes('/p/AGENTS.md · 300 B · llega de una carpeta de encima del proyecto'))
  assert.ok(view.labels.includes('Adoptar este proyecto'))
})

test('adopting sends the fingerprint of exactly what was shown', async () => {
  sdk.world.rest = []
  sdk.world.restByPath = { '/proyectos/tienda/adoptar': { ...DETAIL, situacion: 'adoptado' } }
  const view = page(DETAIL)

  await view.buttons.find(b => b.children === 'Adoptar este proyecto').onClick()
  await new Promise(resolve => setImmediate(resolve))

  assert.deepEqual(sdk.world.rest, [{ pathname: '/proyectos/tienda/adoptar', method: 'POST', body: { huella: 'h-adopcion' } }])
  assert.equal(sdk.world.cache['plugin:janitor/proyecto/tienda'].data.situacion, 'adoptado')
  sdk.world.restByPath = null
})

test('a project that is not adopted offers no way to open a chat', () => {
  for (const situacion of ['sin_adoptar', 'por_revisar']) {
    const view = page({ ...DETAIL, situacion })

    assert.ok(!view.labels.includes('Nueva sesión en este proyecto'), situacion)
    assert.ok(!view.labels.includes('Abrir'), situacion)
    // Its sessions are still listed, to look at.
    assert.ok(view.text.includes('Arreglo del carrito'), situacion)
    assert.match(view.all, /para abrir sesiones desde aquí/)
  }

  assert.equal(plugin.canOpenChat('adoptado'), true)
  assert.equal(plugin.canOpenChat('algo-nuevo'), false)
})

const ADOPTED = { ...DETAIL, situacion: 'adoptado' }

test('an adopted project lists its sessions of every agent, opens them and starts new ones', async () => {
  sdk.world.restByPath = { '/proyectos/tienda': ADOPTED }
  const view = page(ADOPTED)

  assert.ok(view.labels.includes('Nueva sesión en este proyecto'))
  assert.equal(view.labels.filter(l => l === 'Abrir').length, 2)
  assert.ok(view.text.includes('mira los logs'))
  assert.ok(view.labels.includes('Retirar la adopción') && !view.labels.includes('Adoptar este proyecto'))

  // Every session is opened naming its agent, the main one too.
  sdk.world.calls = []
  await view.buttons.filter(b => b.children === 'Abrir')[1].onClick()
  await view.buttons.filter(b => b.children === 'Abrir')[0].onClick()
  await settle()
  assert.deepEqual(sdk.world.calls, [['openSession', 's2', { profile: 'inv' }], ['openSession', 's1', { profile: 'default' }]])

  sdk.world.calls = []
  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()
  assert.deepEqual(sdk.world.calls.map(c => c[1]), ['session.create', 'session.title', 'stored-1'])
  sdk.world.restByPath = null
})

test('the page says what opening another agent\'s session does, only when one is involved (F8-09)', () => {
  const said = view => view.text.find(t => /agente activo de la app/.test(t))

  // The list has a session of «inv»: the notice names the active agent and the other one.
  sdk.world.profile = 'default'
  const withOther = said(page(ADOPTED))
  assert.match(withOther, /El agente activo de la app es Janitor \(principal\)\./)
  assert.match(withOther, /sesión de inv no lo cambia/)
  assert.match(withOther, /«Sesiones» .* pasará a mostrar los de todos/)
  assert.doesNotMatch(withOther, /Hermes/)

  // Only the active agent's sessions, and the active agent picked for a new one: nothing to say.
  const own = { sesiones: [SESSIONS.sesiones[0]], sin_leer: [] }
  assert.equal(said(page(ADOPTED, { sessions: own })), undefined)

  // With «inv» active, the main agent is the other one.
  sdk.world.profile = 'inv'
  assert.match(said(page(ADOPTED, { sessions: own })), /activo de la app es inv\. .*sesión de Janitor \(principal\)/)
  sdk.world.profile = 'default'

  // A project that cannot open chats has nothing to warn about.
  assert.equal(said(page({ ...DETAIL, situacion: 'sin_adoptar' })), undefined)
  assert.equal(plugin.otherAgentNotice('default', ['default', undefined, '../x'], []), null)
})

test('a new session is born in the project folder, with the chosen agent named, titled and then opened', async () => {
  // cwd_explicit: since Hermes v1.0 a named agent's terminal.cwd replaces a cwd sent without it.
  const date = new Date(2026, 10, 30, 9, 5, 7)

  sdk.world.calls = []
  assert.deepEqual(await plugin.startProjectSession(ADOPTED, 'inv', date), { id: 'stored-1', titled: true })
  assert.deepEqual(sdk.world.calls, [
    ['request', 'session.create', { cwd: '/p/tienda', cwd_explicit: true, profile: 'inv' }],
    ['request', 'session.title', { session_id: 'run-1', title: 'Tienda en línea · 30/11 09:05:07', profile: 'inv' }],
    ['openSession', 'stored-1', { profile: 'inv' }]
  ])
  assert.ok(sdk.world.calls.every(call => !('hidden' in (call[2] ?? {}))))
})

test('the agent picked is the agent used, whatever agent the app had active (A→B→A)', async () => {
  // Opening a session of another agent makes it the app's active one: an unnamed
  // "main agent" would then silently be that other agent.
  const date = new Date(2026, 10, 30, 9, 5, 7)

  sdk.world.calls = []
  for (const agent of ['default', 'inv', 'default']) {
    sdk.world.profile = agent === 'default' ? 'inv' : 'default' // the app is on the OTHER one
    await plugin.startProjectSession({ ...ADOPTED, ficha: null }, agent, date)
  }
  sdk.world.profile = 'default'

  const used = sdk.world.calls.map(call => (call[0] === 'request' ? call[2].profile : call[2].profile))
  assert.deepEqual(used, ['default', 'default', 'default', 'inv', 'inv', 'inv', 'default', 'default', 'default'])
  assert.deepEqual(plugin.sessionScope(undefined), { profile: 'default' })
  assert.deepEqual(plugin.sessionScope('../x'), { profile: 'default' })
})

test('a taken title is retried with a number, and a session that cannot be titled is still opened', async () => {
  const date = new Date(2026, 10, 30, 9, 5, 7)

  sdk.world.calls = []
  sdk.world.titleFailures = 2
  assert.deepEqual(await plugin.startProjectSession(ADOPTED, 'default', date), { id: 'stored-1', titled: true })
  assert.deepEqual(
    sdk.world.calls.filter(c => c[1] === 'session.title').map(c => c[2].title),
    ['Tienda en línea · 30/11 09:05:07', 'Tienda en línea · 30/11 09:05:07 (2)', 'Tienda en línea · 30/11 09:05:07 (3)']
  )

  sdk.world.calls = []
  sdk.world.titleFailures = 99
  assert.deepEqual(await plugin.startProjectSession(ADOPTED, 'default', date), { id: 'stored-1', titled: false })
  assert.deepEqual(sdk.world.calls.at(-1), ['openSession', 'stored-1', { profile: 'default' }])
  assert.equal(sdk.world.calls.filter(c => c[1] === 'session.create').length, 1)
  sdk.world.titleFailures = 0

  // The page says so instead of claiming the engine did not answer.
  sdk.world.titleFailures = 99
  sdk.world.restByPath = { '/proyectos/tienda': ADOPTED }
  const view = page(ADOPTED)
  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()
  assert.match(view.again().all, /se abrió, pero no se le pudo poner título/)
  sdk.world.titleFailures = 0
  sdk.world.restByPath = null
})

test('an error that is not a taken title is not retried four times', async () => {
  const request = sdk.host.request

  sdk.world.calls = []
  sdk.host.request = async (method, params) => {
    sdk.world.calls.push(['request', method, params])

    if (method === 'session.title') {
      throw new Error('4007: session not found')
    }

    return { session_id: 'run-1', stored_session_id: 'stored-1' }
  }

  try {
    assert.deepEqual(await plugin.startProjectSession(ADOPTED, 'default', new Date(2026, 10, 30, 9, 5, 7)), { id: 'stored-1', titled: false })
    assert.equal(sdk.world.calls.filter(c => c[1] === 'session.title').length, 1)
  } finally {
    sdk.host.request = request
  }
})

test('a session that cannot be created or opened says so on the page', async () => {
  const request = sdk.host.request

  sdk.world.restByPath = { '/proyectos/tienda': ADOPTED }
  sdk.host.request = async () => {
    throw new Error('5000: backend down')
  }

  try {
    const view = page(ADOPTED)

    await view.button('Nueva sesión en este proyecto').onClick()
    await settle()
    assert.ok(view.again().text.includes('No se pudo crear la sesión en este proyecto.'))
  } finally {
    sdk.host.request = request
    sdk.world.restByPath = null
  }
})

test('two sessions started in the same minute get different titles, and no title is too long for the engine', () => {
  const first = plugin.sessionTitle('Tienda', new Date(2026, 10, 30, 9, 5, 7))
  const second = plugin.sessionTitle('Tienda', new Date(2026, 10, 30, 9, 5, 8))

  assert.notEqual(first, second)
  const long = plugin.sessionTitle('x'.repeat(400), new Date(2026, 10, 30, 9, 5, 7))
  assert.ok((long + ' (4)').length <= 100, String(long.length))
  assert.ok(long.endsWith(' · 30/11 09:05:07'))
})

test('a chat is not opened in a project whose card changed since the page was drawn', async () => {
  // The page still says "adoptado"; on disk a git pull already changed the card.
  const changed = { ...DETAIL, situacion: 'por_revisar', huella: 'h-otra' }

  sdk.world.restByPath = { '/proyectos/tienda': changed }
  const view = page(ADOPTED)

  sdk.world.calls = []
  await view.button('Nueva sesión en este proyecto').onClick()
  await view.buttons.find(b => b.children === 'Abrir').onClick()
  await settle()

  assert.deepEqual(sdk.world.calls, [])
  assert.equal(sdk.world.cache['plugin:janitor/proyecto/tienda'].data.situacion, 'por_revisar')
  const after = view.again()
  assert.match(after.all, /La ficha de este proyecto cambió: revísala y acéptala antes de abrir sesiones/)
  assert.ok(!after.labels.includes('Nueva sesión en este proyecto') && !after.labels.includes('Abrir'))
  sdk.world.restByPath = null
})

test('withdrawing an adoption takes two steps and says it deletes nothing', async () => {
  sdk.world.rest = []
  sdk.world.restByPath = { '/proyectos/tienda/adopcion': { retirado: true } }
  const view = page(ADOPTED)

  view.button('Retirar la adopción').onClick()
  assert.deepEqual(sdk.world.rest, [])
  const asking = view.again()
  assert.ok(asking.labels.includes('Sí, retirar (no borra nada del disco)') && asking.labels.includes('Cancelar'))

  asking.button('Cancelar').onClick()
  assert.ok(!view.again().labels.includes('Sí, retirar (no borra nada del disco)'))
  assert.deepEqual(sdk.world.rest, [])

  view.again().button('Retirar la adopción').onClick()
  await view.again().button('Sí, retirar (no borra nada del disco)').onClick()
  await settle()
  assert.deepEqual(sdk.world.rest, [{ pathname: '/proyectos/tienda/adopcion', method: 'DELETE' }])
  assert.ok(sdk.world.invalidatedAll.includes('plugin:janitor/proyecto/tienda'))
  sdk.world.restByPath = null
})

test('an adoption refused because the card changed shows why and reads the project again', async () => {
  sdk.world.invalidatedAll = []
  sdk.world.restByPath = {
    '/proyectos/tienda/adoptar': () => {
      throw new Error(`Error invoking remote method 'hermes:api': Error: 409: {"detail":"El proyecto cambió mientras lo revisabas; vuelve a mirarlo"}`)
    }
  }
  const view = page(DETAIL)

  await view.button('Adoptar este proyecto').onClick()
  await settle()

  assert.ok(view.again().text.includes('El proyecto cambió mientras lo revisabas; vuelve a mirarlo'))
  assert.ok(sdk.world.invalidatedAll.includes('plugin:janitor/proyecto/tienda'))
  sdk.world.restByPath = null
})

const type = (view, index, value) => view.inputs[index].onChange({ target: { value } })
const PREVIEW = { ruta: '/p/tienda/.janitor/proyecto.yaml', texto: 'nombre: Tienda en línea\n', vista: 'v-1', crea_carpeta: false, sustituye: true, guardada: false }

test('the card is saved only after its exact file was shown, and editing again hides that preview', async () => {
  sdk.world.rest = []
  sdk.world.restByPath = { '/proyectos/tienda/ficha': options => (options.body.confirmar ? { ...PREVIEW, guardada: true, aviso: '', proyecto: ADOPTED } : PREVIEW) }
  let view = page(ADOPTED)

  assert.equal(view.button('Ver lo que se va a guardar').disabled, true)
  assert.deepEqual(view.inputs.map(i => i.value), ['Tienda en línea', 'Backend de pedidos.', 'Usa uv.'])
  assert.ok(!view.labels.includes('Guardar la ficha'))

  type(view, 1, 'Backend de pedidos y cobros.')
  view = view.again()
  assert.equal(view.inputs[1].value, 'Backend de pedidos y cobros.')
  assert.equal(view.button('Ver lo que se va a guardar').disabled, false)

  await view.button('Ver lo que se va a guardar').onClick()
  await settle()
  view = view.again()
  // Nothing is written by asking to see it: the request carries no confirmation.
  assert.deepEqual(sdk.world.rest.map(r => [r.method, r.body.confirmar, r.body.vista]), [['PUT', undefined, undefined]])
  assert.match(view.all, /Se va a sustituir \/p\/tienda\/\.janitor\/proyecto\.yaml con este contenido/)
  assert.ok(view.text.includes('nombre: Tienda en línea\n'))
  assert.ok(view.labels.includes('Guardar la ficha') && view.labels.includes('Seguir editando'))

  // Typing again invalidates what was shown: there is nothing to save until it is shown again.
  type(view, 2, 'Usa uv, nunca pip.')
  view = view.again()
  assert.ok(!view.labels.includes('Guardar la ficha'))

  await view.button('Ver lo que se va a guardar').onClick()
  await settle()
  view = view.again()
  await view.button('Guardar la ficha').onClick()
  await settle()
  view = view.again()

  const saved = sdk.world.rest.at(-1)
  assert.deepEqual([saved.pathname, saved.method, saved.body.confirmar, saved.body.vista], ['/proyectos/tienda/ficha', 'PUT', true, 'v-1'])
  // What the editor does not show (roles, preferred worker) is kept.
  assert.deepEqual(saved.body.ficha, {
    nombre: 'Tienda en línea', descripcion: 'Backend de pedidos y cobros.', instrucciones: 'Usa uv, nunca pip.', obrero: 'codex', roles: ['principal']
  })
  assert.ok(view.text.includes('Ficha guardada.'))
  assert.equal(view.button('Ver lo que se va a guardar').disabled, true)
  sdk.world.restByPath = null
})

test('the card being edited is the one the editor started from, even if the page refreshed underneath', async () => {
  sdk.world.rest = []
  sdk.world.restByPath = { '/proyectos/tienda/ficha': PREVIEW }
  let view = page(ADOPTED)

  type(view, 1, 'Mi descripción.')
  // A refresh brings a card that someone else changed (a git pull): new fingerprint, new text.
  sdk.world.cache['plugin:janitor/proyecto/tienda'] = {
    data: { ...ADOPTED, huella_edicion: 'h-de-otro', ficha: { ...DETAIL.ficha, instrucciones: 'Cambiadas por otro.' } }
  }
  view = view.again()
  await view.button('Ver lo que se va a guardar').onClick()
  await settle()

  // The backend is told which card was being edited, so IT can refuse to overwrite the other one.
  assert.equal(sdk.world.rest.at(-1).body.huella_edicion, 'h-edicion')
  assert.equal(sdk.world.rest.at(-1).body.ficha.instrucciones, 'Usa uv.')
  sdk.world.restByPath = null
})

test('a save refused because the card changed keeps what was typed and lets the user continue on the new card', async () => {
  const theirs = { ...ADOPTED, huella_edicion: 'h-de-otro', ficha: { ...DETAIL.ficha, instrucciones: 'Cambiadas por otro.' } }

  sdk.world.rest = []
  sdk.world.invalidatedAll = []
  sdk.world.restByPath = {
    '/proyectos/tienda/ficha': options => {
      if (options.body.huella_edicion !== 'h-de-otro') {
        throw new Error(`Error invoking remote method 'hermes:api': Error: 409: {"detail":"La ficha cambió en el disco mientras la editabas; revisa los cambios antes de guardar"}`)
      }

      return PREVIEW
    }
  }
  let view = page(ADOPTED)

  type(view, 1, 'Mi descripción.')
  view = view.again()
  await view.button('Ver lo que se va a guardar').onClick()
  await settle()
  // The page reads the project again and now shows the other card.
  assert.ok(sdk.world.invalidatedAll.includes('plugin:janitor/proyecto/tienda'))
  sdk.world.cache['plugin:janitor/proyecto/tienda'] = { data: theirs }
  view = view.again()

  assert.ok(view.text.includes('La ficha cambió en el disco mientras la editabas; revisa los cambios antes de guardar'))
  assert.ok(view.text.includes('Cambiadas por otro.'))
  assert.equal(view.inputs[1].value, 'Mi descripción.')
  assert.equal(view.button('Ver lo que se va a guardar').disabled, true)

  view.button('Continuar sobre la ficha del disco').onClick()
  view = view.again()
  assert.equal(view.inputs[2].value, 'Cambiadas por otro.')
  assert.equal(view.inputs[1].value, 'Mi descripción.')
  await view.button('Ver lo que se va a guardar').onClick()
  await settle()

  assert.deepEqual(
    [sdk.world.rest.at(-1).body.huella_edicion, sdk.world.rest.at(-1).body.ficha.descripcion, sdk.world.rest.at(-1).body.ficha.instrucciones],
    ['h-de-otro', 'Mi descripción.', 'Cambiadas por otro.']
  )
  sdk.world.restByPath = null
})

test('a card that changed since it was accepted must be accepted again, and can be withdrawn', () => {
  const pending = page({ ...DETAIL, situacion: 'por_revisar' })

  assert.match(pending.all, /La ficha cambió desde que la aceptaste/)
  assert.ok(pending.labels.includes('Aceptar la ficha como está ahora'))
  assert.ok(pending.labels.includes('Retirar la adopción'))
})

test('a card that cannot be used is explained and cannot be adopted', () => {
  const broken = { ...DETAIL, ficha: null, error_ficha: '«roles» debe ser una lista de textos', huella: '' }
  const view = page(broken)

  assert.ok(view.text.includes('La ficha no se puede usar: «roles» debe ser una lista de textos'))
  assert.ok(!view.labels.includes('Adoptar este proyecto'))
  assert.deepEqual(plugin.adoptionView(broken).action, null)
  assert.deepEqual(plugin.adoptionView({ ...broken, situacion: 'por_revisar' }).action, null)
  assert.equal(plugin.adoptionView({ ...broken, situacion: 'por_revisar' }).canRetire, true)
  assert.equal(plugin.adoptionView({ situacion: 'adoptado' }).action, null)
  // The editor is there to fix it.
  assert.ok(view.text.includes('Editar la ficha'))
})

test('a project without a card can be adopted as it is, and gets an editor to write one', () => {
  const view = page({ ...DETAIL, ficha: null, instrucciones: [] })

  assert.match(view.all, /no tiene ficha/)
  assert.match(view.all, /no hay archivos de instrucciones/)
  assert.ok(view.labels.includes('Adoptar este proyecto'))
  assert.ok(view.text.includes('Escribir una ficha'))
  // Nothing to review until something is typed.
  assert.equal(view.buttons.find(b => b.children === 'Ver lo que se va a guardar').disabled, true)
})

test('an instruction file that could not be checked or leads outside the project says so', () => {
  assert.equal(
    plugin.instructionLine({ etiqueta: 'AGENTS.md', ruta: '/p/t/AGENTS.md', tamano: 0, heredado: false, apunta_fuera: true, legible: false }),
    'AGENTS.md · es un enlace a un archivo de fuera del proyecto · no se pudo comprobar su contenido'
  )
  assert.equal(plugin.sizeText(0), '')
  assert.equal(plugin.sizeText(1536), '1,5 KB')
})

test('saving the card keeps what the editor does not show and drops what was emptied', () => {
  const current = DETAIL.ficha

  assert.deepEqual(plugin.fichaPayload(current, { descripcion: '  Otra.  ', instrucciones: '' }), {
    nombre: 'Tienda en línea',
    descripcion: 'Otra.',
    obrero: 'codex',
    roles: ['principal']
  })
  assert.deepEqual(plugin.fichaPayload(null, { nombre: 'Nuevo' }), { nombre: 'Nuevo' })
  assert.deepEqual(plugin.fichaPayload(null, {}), {})
})

test('a card that cannot be read starts the editor empty and says it will be replaced', () => {
  const view = page({ ...DETAIL, ficha: null, error_ficha: 'La ficha tiene un error de formato YAML', huella: '' })

  assert.deepEqual(view.inputs.map(i => i.value), ['', '', ''])
  assert.match(view.all, /el editor empieza vacío\. Lo que guardes lo sustituye/)
  assert.match(view.all, /los comentarios y lo que no sea de la ficha se pierden/)
})

test('nothing the project page can show says Hermes or is left in English', () => {
  const screens = [
    page(DETAIL),
    page({ ...DETAIL, situacion: 'adoptado' }),
    page({ ...DETAIL, situacion: 'por_revisar' }),
    page({ ...DETAIL, ficha: null, error_ficha: 'La ficha tiene un error de formato YAML', huella: '' }),
    page({ ...DETAIL, ficha: null, instrucciones: [] }, { sessions: { sesiones: [], sin_leer: ['roto'] } })
  ]

  for (const screen of screens) {
    assert.ok(screen.text.length > 0)
    assert.doesNotMatch(screen.all, /hermes/i)
    assert.doesNotMatch(screen.all, /\b(loading|retry|save|open|new session|adopt|card|folder|sessions?|failed|not found)\b/i)
  }
})


// --- F8-08: the team of a project ----------------------------------------------

const TEAM = [{ agente: 'default', rol: 'principal' }, { agente: 'inv', rol: 'investigador' }]
const PROFILES = [{ nombre: 'default', principal: true }, { nombre: 'inv' }, { nombre: 'cons', plantilla: 'creador-proyectos' }]

test('without a written team the team is the main agent, and only the team can start a session', () => {
  assert.deepEqual(plugin.teamOf({}), [{ agente: 'default', rol: 'principal' }])
  assert.deepEqual(plugin.teamOf({ equipo: [] }), [{ agente: 'default', rol: 'principal' }])
  assert.deepEqual(plugin.teamOf({ equipo: TEAM }), TEAM)
  assert.deepEqual(
    plugin.teamOptions({ equipo: TEAM }, PROFILES).map(o => [o.nombre, o.etiqueta]),
    [['default', 'Janitor (principal) — principal'], ['inv', 'inv — investigador']]
  )
})

test('the team section lists every agent with whether it is in and its role', () => {
  const rows = plugin.teamRows({ equipo: [...TEAM, { agente: 'borrado', rol: 'viejo' }] }, PROFILES, null)

  assert.deepEqual(
    rows.map(r => [r.agente, r.label, r.en, r.rol, r.missing]),
    [
      ['default', 'Janitor (principal)', true, 'principal', false],
      ['inv', 'inv', true, 'investigador', false],
      ['cons', 'cons · Creador de proyectos', false, '', false],
      ['borrado', 'borrado', true, 'viejo', true]
    ]
  )
  // An agent that no longer exists is never dropped in silence: the user takes it out.
  assert.equal(plugin.teamPayload(rows).error, 'borrado ya no existe: quítalo del equipo para poder guardar.')
  const without = plugin.teamRows({ equipo: [...TEAM, { agente: 'borrado', rol: 'viejo' }] }, PROFILES, { borrado: { en: false, rol: 'viejo' } })
  assert.deepEqual(plugin.teamPayload(without), { equipo: TEAM })
})

test('a team that cannot be saved says why before asking the engine', () => {
  const rows = (draft) => plugin.teamRows({ equipo: TEAM }, PROFILES, draft)

  assert.equal(plugin.teamPayload(rows({ default: { en: false, rol: '' }, inv: { en: false, rol: '' } })).error, 'El equipo necesita al menos un agente.')
  assert.equal(plugin.teamPayload(rows({ cons: { en: true, rol: '  ' } })).error, 'Escribe el rol de cons · Creador de proyectos.')
  assert.match(plugin.teamPayload(rows({ inv: { en: true, rol: 'x'.repeat(61) } })).error, /demasiado largo/)
  // Counted by characters, like the engine: 31 emoji are 31, not 62.
  assert.equal(plugin.teamPayload(rows({ inv: { en: true, rol: '🔧'.repeat(31) } })).error, undefined)
  assert.deepEqual(plugin.teamPayload(rows({ inv: { en: true, rol: '  constructor  ' } })).equipo[1], { agente: 'inv', rol: 'constructor' })
})

test('the page shows the team of an adopted project, saves it, and offers only team members for a new session', async () => {
  const detail = { ...ADOPTED, equipo: [{ agente: 'default', rol: 'principal' }] }

  sdk.world.rest = []
  sdk.world.restByPath = { '/proyectos/tienda/equipo': options => ({ ...detail, equipo: options.body.equipo }) }
  let view = page(detail)

  assert.ok(view.text.includes('Equipo'))
  assert.match(view.all, /La ficha sugiere estos roles: principal\./)
  assert.match(view.all, /Un agente que no está en el equipo trabaja sin la ficha/)
  assert.deepEqual(view.switches.map(sw => [sw['aria-label'], sw.checked]), [['Janitor (principal) en el equipo', true], ['inv en el equipo', false]])
  assert.equal(view.button('Guardar el equipo').disabled, true)
  // The role of an agent that is not in the team cannot be typed.
  assert.deepEqual(view.roles.map(r => r.disabled), [false, true])

  // Putting an agent in proposes a role, which can be typed over.
  view.switches[1].onCheckedChange(true)
  view = view.again()
  assert.deepEqual(view.roles.map(r => [r.value, r.disabled]), [['principal', false], ['principal', false]])
  view.roles[1].onChange({ target: { value: 'investigador' } })
  view = view.again()

  await view.button('Guardar el equipo').onClick()
  await settle()
  view = view.again()

  assert.deepEqual(sdk.world.rest, [{ pathname: '/proyectos/tienda/equipo', method: 'PUT', body: { equipo: TEAM } }])
  assert.match(view.all, /Equipo guardado/)
  assert.ok(view.text.includes('inv — investigador') && view.text.includes('Janitor (principal) — principal'))
  // Saved: nothing is left pending to save again.
  assert.equal(view.button('Guardar el equipo').disabled, true)
  sdk.world.restByPath = null
})

test('while the agents are not known the team cannot be edited, so no real member is taken for a deleted one', () => {
  const detail = { ...ADOPTED, equipo: TEAM }
  const draw = agents => {
    const view = page(detail)

    sdk.world.cache['plugin:janitor/agentes'] = agents

    return view.again()
  }

  for (const [agents, message] of [[{ isPending: true }, /Leyendo los agentes/], [{ isError: true, error: new Error('x') }, /No se pudieron leer los agentes/]]) {
    const view = draw(agents)

    assert.match(view.all, message)
    assert.deepEqual(view.switches, [])
    assert.equal(view.button('Guardar el equipo').disabled, true)
    assert.doesNotMatch(view.all, /ya no existe/)
  }

  // With the list, an agent that really is gone is marked, and saving says so instead of dropping it.
  const gone = draw({ data: { perfiles: [{ nombre: 'default', principal: true }] } })
  assert.match(gone.all, /inv \(este agente ya no existe\)/)
})

test('taking the main agent out of the team warns that it will work without the card', () => {
  let view = page({ ...ADOPTED, equipo: TEAM })

  assert.doesNotMatch(view.all, /principal queda fuera del equipo/)
  view.switches[0].onCheckedChange(false)
  view = view.again()
  assert.match(view.all, /El Janitor principal queda fuera del equipo: en este proyecto trabajará sin la ficha/)
})

test('the team is also shown for a project waiting to be accepted again', () => {
  const view = page({ ...DETAIL, situacion: 'por_revisar', equipo: TEAM })

  assert.deepEqual(view.switches.map(sw => sw.checked), [true, true])
  assert.ok(view.labels.includes('Guardar el equipo'))
})

test('the session list names each agent the way the rest of the app does', () => {
  sdk.world.restByPath = null
  const view = page({ ...ADOPTED, equipo: TEAM })

  assert.ok(view.text.some(t => t.startsWith('Janitor (principal) · ')))
  assert.ok(view.text.some(t => t.startsWith('inv · ')))
})

// Read from the same render pass: walking the tree again would run the components (and their state) twice.
const select = view => ({ p: view.selects[0] })

test('a new session goes to the team member picked, and an agent out of the team is never used', async () => {
  const detail = { ...ADOPTED, equipo: TEAM }

  sdk.world.restByPath = { '/proyectos/tienda': detail }
  let view = page(detail)

  // First of the team by default; picking the second one uses the second one.
  assert.equal(select(view).p.value, 'default')
  select(view).p.onChange({ target: { value: 'inv' } })
  view = view.again()
  assert.equal(select(view).p.value, 'inv')
  sdk.world.calls = []
  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()
  assert.deepEqual(sdk.world.calls[0], ['request', 'session.create', { cwd: '/p/tienda', cwd_explicit: true, profile: 'inv' }])

  // The picked agent leaves the team while the page is open: the pick falls back to who is left.
  const without = { ...ADOPTED, equipo: [{ agente: 'default', rol: 'principal' }] }
  sdk.world.cache['plugin:janitor/proyecto/tienda'] = { data: without }
  sdk.world.restByPath = { '/proyectos/tienda': without }
  view = view.again()
  assert.equal(select(view).p.value, 'default')
  assert.ok(!view.text.includes('inv — investigador'))
  sdk.world.restByPath = null
})

test('if the team changed elsewhere, a session is not started with an agent that left it', async () => {
  const drawn = { ...ADOPTED, equipo: TEAM }

  // The page still offers inv; the engine already has a team without it.
  sdk.world.restByPath = { '/proyectos/tienda': { ...ADOPTED, equipo: [{ agente: 'default', rol: 'principal' }] } }
  let view = page(drawn)
  select(view).p.onChange({ target: { value: 'inv' } })
  view = view.again()

  sdk.world.calls = []
  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()

  assert.deepEqual(sdk.world.calls, [])
  assert.match(view.again().all, /Ese agente ya no está en el equipo de este proyecto/)
  sdk.world.restByPath = null
})

test('a team of one that is not the main agent offers and uses only that agent', async () => {
  const detail = { ...ADOPTED, equipo: [{ agente: 'inv', rol: 'investigador' }] }

  sdk.world.restByPath = { '/proyectos/tienda': detail }
  const view = page(detail)

  assert.ok(!view.text.includes('Janitor (principal) — principal'))
  sdk.world.calls = []
  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()
  assert.deepEqual(sdk.world.calls[0], ['request', 'session.create', { cwd: '/p/tienda', cwd_explicit: true, profile: 'inv' }])
  sdk.world.restByPath = null
})

test('a team the engine refuses shows its reason, and a project that is not adopted has no team to edit', async () => {
  sdk.world.restByPath = {
    '/proyectos/tienda/equipo': () => {
      throw new Error(`Error invoking remote method 'hermes:api': Error: 400: {"detail":"En el equipo solo pueden estar agentes que ya existen"}`)
    }
  }
  let view = page({ ...ADOPTED, equipo: [{ agente: 'default', rol: 'principal' }] })

  view.roles[0].onChange({ target: { value: 'jefe' } })
  view = view.again()
  await view.button('Guardar el equipo').onClick()
  await settle()
  assert.ok(view.again().text.includes('En el equipo solo pueden estar agentes que ya existen'))
  sdk.world.restByPath = null

  const unadopted = page({ ...DETAIL, equipo: [] })
  assert.ok(!unadopted.labels.includes('Guardar el equipo'))
  assert.deepEqual(unadopted.switches, [])
})

// --- F8-12: the project noted in the agent's own list of projects -------------------

test('a new session notes the project in the chosen agent\'s list of projects first, then opens', async () => {
  const detail = { ...ADOPTED, equipo: [{ agente: 'inv', rol: 'investigador' }] }

  sdk.world.rest = []
  sdk.world.calls = []
  sdk.world.restByPath = {
    '/proyectos/tienda': detail,
    '/proyectos/tienda/reflejo': options => {
      sdk.world.calls.push(['reflejo', options.method, options.body])

      return { id: 'p_1', nombre: 'Tienda en línea', creado: true, archivado: false }
    }
  }
  const view = page(detail)

  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()
  assert.deepEqual(sdk.world.calls.slice(0, 2), [
    ['reflejo', 'POST', { agente: 'inv' }],
    ['request', 'session.create', { cwd: '/p/tienda', cwd_explicit: true, profile: 'inv' }]
  ])
  const after = view.again()
  assert.doesNotMatch(after.all, /no se pudo anotar/)
  assert.ok(!after.labels.includes('Abrir la sesión igualmente'))
  sdk.world.restByPath = null
})

test('a project that cannot be noted waits on the page, and opens only when the user says so', async () => {
  sdk.world.calls = []
  sdk.world.restByPath = {
    '/proyectos/tienda': ADOPTED,
    '/proyectos/tienda/reflejo': () => {
      throw new Error(`Error invoking remote method 'hermes:api': Error: 503: {"detail":"No se pudo leer ni escribir la lista de proyectos del agente «default»"}`)
    }
  }
  let view = page(ADOPTED)

  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()
  view = view.again()
  assert.deepEqual(sdk.world.calls, [])
  assert.match(view.all, /El proyecto no se pudo anotar en la lista de proyectos del agente \(No se pudo leer ni escribir la lista de proyectos del agente «default»\)/)

  await view.button('Abrir la sesión igualmente').onClick()
  await settle()
  assert.deepEqual(sdk.world.calls.map(c => c[1]), ['session.create', 'session.title', 'stored-1'])
  assert.ok(!view.again().labels.includes('Abrir la sesión igualmente'))
  sdk.world.restByPath = null
})

test('noting a project names the agent the way a session does, and a mute backend still gives a reason', async () => {
  const ctx = { rest: async (pathname, options) => ((sdk.world.noted = [pathname, options]), {}) }

  for (const [profile, expected] of [['inv', 'inv'], [undefined, 'default'], ['../x', 'default']]) {
    assert.equal(await plugin.reflectProject(ctx, 'mi blog', profile), '')
    assert.deepEqual(sdk.world.noted, ['/proyectos/mi%20blog/reflejo', { method: 'POST', body: { agente: expected } }])
  }

  const mute = { rest: async () => { throw new Error('500: Internal Server Error') } }
  assert.match(await plugin.reflectProject(mute, 'tienda', 'inv'), /no se pudo anotar en la lista de proyectos del agente \(el motor no respondió\)/)
})

test('a project the user archived in the agent\'s list is left archived, and the session waits until the user has read why', async () => {
  let noted = 0
  sdk.world.rest = []
  sdk.world.restByPath = {
    '/proyectos/tienda': ADOPTED,
    '/proyectos/tienda/reflejo': () => ((noted += 1), { id: 'p_1a2b', nombre: 'Viejo', creado: false, creado_por_janitor: false, archivado: true })
  }
  let view = page(ADOPTED)

  sdk.world.calls = []
  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()
  view = view.again()
  // Nothing opened: the app would move to the chat and the notice would never be seen.
  assert.deepEqual(sdk.world.calls, [])
  const said = view.all
  assert.match(said, /Este proyecto está archivado en la lista de proyectos del agente/)
  assert.match(said, /el agente no lo verá por su nombre/)
  assert.match(said, /janitor project restore p_1a2b/)
  assert.doesNotMatch(said, /Hermes/)

  // Opening anyway does not ask again and opens with the same agent.
  await view.button('Abrir la sesión igualmente').onClick()
  await settle()
  assert.equal(noted, 1)
  assert.deepEqual(sdk.world.calls.map(c => c[1]), ['session.create', 'session.title', 'stored-1'])
  assert.deepEqual(sdk.world.calls.at(-1), ['openSession', 'stored-1', { profile: 'default' }])
  sdk.world.restByPath = null

  // For another agent the command names it; an id that is not one is not pasted into a command.
  assert.match(plugin.archivedNote('inv', 'p_1a2b'), /janitor -p inv project restore p_1a2b/)
  assert.match(plugin.archivedNote('inv', '$(rm -rf ~)'), /janitor -p inv project restore <id>/)
})

test('with a team of two, the held notice and its button belong to the agent held, and open with that agent', async () => {
  const detail = { ...ADOPTED, equipo: TEAM }

  sdk.world.restByPath = {
    '/proyectos/tienda': detail,
    '/proyectos/tienda/reflejo': options =>
      options.body.agente === 'inv'
        ? { id: 'p_1a2b', nombre: 'Viejo', creado: false, creado_por_janitor: false, archivado: true }
        : { id: 'p_9', nombre: 'Tienda', creado: true, creado_por_janitor: true, archivado: false }
  }
  let view = page(detail)

  select(view).p.onChange({ target: { value: 'inv' } })
  view = view.again()
  sdk.world.calls = []
  await view.button('Nueva sesión en este proyecto').onClick()
  await settle()
  view = view.again()
  assert.deepEqual(sdk.world.calls, [])
  assert.match(view.all, /janitor -p inv project restore p_1a2b/)
  assert.ok(view.labels.includes('Abrir la sesión igualmente'))

  // Picking the other agent hides what was said for «inv»; picking «inv» again shows it.
  select(view).p.onChange({ target: { value: 'default' } })
  view = view.again()
  assert.doesNotMatch(view.all, /está archivado en la lista de proyectos del agente/)
  assert.ok(!view.labels.includes('Abrir la sesión igualmente'))
  select(view).p.onChange({ target: { value: 'inv' } })
  view = view.again()
  assert.match(view.all, /está archivado en la lista de proyectos del agente/)

  await view.button('Abrir la sesión igualmente').onClick()
  await settle()
  assert.deepEqual(sdk.world.calls[0], ['request', 'session.create', { cwd: '/p/tienda', cwd_explicit: true, profile: 'inv' }])
  assert.deepEqual(sdk.world.calls.at(-1), ['openSession', 'stored-1', { profile: 'inv' }])
  sdk.world.restByPath = null
})

// --- F8-13: the tasks of a project, a plain list nobody runs ---------------------------

const TASKS_KEY = 'plugin:janitor/proyecto-tareas/tienda'
const COLUMNS = [{ id: 'por_hacer', titulo: 'Por hacer' }, { id: 'en_curso', titulo: 'En curso' }, { id: 'hecha', titulo: 'Hecha' }]
const card = (id, titulo, columna = 'por_hacer', archivada = false) => ({ id, titulo, columna, archivada, creada: 1, actualizada: 1 })
const TASKS = {
  proyecto: 'tienda',
  columnas: COLUMNS,
  tarjetas: [card('t_000000000001', 'Arreglar el carrito'), card('t_000000000002', 'Revisar pagos', 'en_curso'), card('t_000000000003', 'Viejo', 'hecha', true)]
}

/** The page of an adopted project with its task list already read. */
function tasksPage(tasks = TASKS, detail = ADOPTED) {
  const view = page(detail)

  sdk.world.cache[TASKS_KEY] = { data: tasks }

  return view.again()
}

test('F8-20: the task list of the page polls only while one of its cards has a job running', () => {
  tasksPage()
  const interval = sdk.world.queries[TASKS_KEY].refetchInterval

  assert.equal(typeof interval, 'function')
  const running = { ...TASKS, trabajos: { t_000000000002: [{ id: 'j', estado: 'en_curso' }] } }
  const idle = { ...TASKS, trabajos: { t_000000000002: [{ id: 'j', estado: 'terminado' }] } }

  assert.equal(interval({ state: { data: running } }), plugin.PROJECTS_REFRESH_MS)
  assert.equal(interval({ state: { data: idle } }), false)
  assert.equal(interval({ state: { data: TASKS } }), false)
  assert.equal(interval(undefined), false)
})

test('an adopted project shows its tasks by column, and the archived ones only when asked', () => {
  const view = tasksPage()

  for (const expected of ['Tareas', 'Por hacer (1)', 'En curso (1)', 'Hecha (0)', 'Arreglar el carrito', 'Revisar pagos', 'Ninguna.']) {
    assert.ok(view.text.includes(expected), expected)
  }

  // F8-20: a task only runs when the user assigns it (plan first); the page says so.
  assert.match(view.all, /Ninguna tarea se ejecuta sola: solo si la asignas a un agente del equipo/)
  assert.ok(!view.text.includes('Viejo'))
  assert.ok(view.labels.includes('Ver las archivadas (1)'))
  // The list is read from this project's own route.
  assert.equal(sdk.world.queries[TASKS_KEY].enabled, true)
  // Each card moves to the OTHER columns only, and nothing offers an agent.
  assert.deepEqual(
    view.labels.filter(l => String(l).startsWith('Mover a')),
    ['Mover a «En curso»', 'Mover a «Hecha»', 'Mover a «Por hacer»', 'Mover a «Hecha»']
  )
  // «Crear agente para este proyecto» (F8-17) belongs to the team. The only way an agent gets a
  // task is «Asignar a un agente…» (F8-20), which first shows a plan: nothing runs from the list.
  const others = view.labels.filter(l => l !== 'Crear agente para este proyecto' && l !== 'Asignar a un agente…')
  assert.doesNotMatch(others.join(' | '), /asignar|agente|ejecutar|lanzar/i)
})

test('a task is added with its title cleaned, and an empty one is refused before asking the engine', async () => {
  sdk.world.rest = []
  const after = { ...TASKS, tarjetas: [...TASKS.tarjetas, card('t_000000000004', 'Probar en móvil')] }
  sdk.world.restByPath = { '/proyectos/tienda/tareas': () => after }
  let view = tasksPage()

  view.taskInputs[0].onChange({ target: { value: '   ' } })
  view = view.again()
  await view.button('Añadir tarea').onClick()
  await settle()
  assert.deepEqual(sdk.world.rest, [])
  assert.ok(view.again().text.includes('Escribe el título de la tarea.'))

  view.taskInputs[0].onChange({ target: { value: '  Probar\n en   móvil ' } })
  view = view.again()
  await view.button('Añadir tarea').onClick()
  await settle()
  assert.deepEqual(sdk.world.rest, [{ pathname: '/proyectos/tienda/tareas', method: 'POST', body: { titulo: 'Probar en móvil' } }])
  view = view.again()
  assert.ok(view.text.includes('Probar en móvil'))
  assert.equal(view.taskInputs[0].value, '')
  sdk.world.restByPath = null
})

test('moving a task sends only its new column, and the page shows what the engine answered', async () => {
  sdk.world.rest = []
  const moved = { ...TASKS, tarjetas: [TASKS.tarjetas[1], { ...TASKS.tarjetas[0], columna: 'hecha' }, TASKS.tarjetas[2]] }
  sdk.world.restByPath = { '/proyectos/tienda/tareas/t_000000000001': () => moved }
  let view = tasksPage()

  await view.button('Mover a «Hecha»').onClick()
  await settle()
  assert.deepEqual(sdk.world.rest, [{ pathname: '/proyectos/tienda/tareas/t_000000000001', method: 'PUT', body: { columna: 'hecha' } }])
  view = view.again()
  assert.ok(view.text.includes('Hecha (1)') && view.text.includes('Por hacer (0)'))
  sdk.world.restByPath = null
})

test('a title can be changed and a task archived and recovered, never deleted', async () => {
  sdk.world.rest = []
  sdk.world.restByPath = { '/proyectos/tienda/tareas/t_000000000001': () => TASKS, '/proyectos/tienda/tareas/t_000000000003': () => TASKS }
  let view = tasksPage()

  await view.buttons.find(b => b.children === 'Cambiar el título').onClick()
  view = view.again()
  view.taskInputs.find(i => i['aria-label'] === 'Título de la tarea').onChange({ target: { value: 'Arreglar  el carro' } })
  view = view.again()
  await view.button('Guardar el título').onClick()
  await settle()
  await view.again().buttons.find(b => b.children === 'Archivar').onClick()
  await settle()
  view = view.again()
  await view.button('Ver las archivadas (1)').onClick()
  view = view.again()
  assert.ok(view.text.includes('Viejo'))
  await view.button('Recuperar').onClick()
  await settle()

  assert.deepEqual(sdk.world.rest.map(r => [r.pathname, r.method, r.body]), [
    ['/proyectos/tienda/tareas/t_000000000001', 'PUT', { titulo: 'Arreglar el carro' }],
    ['/proyectos/tienda/tareas/t_000000000001', 'PUT', { archivada: true }],
    ['/proyectos/tienda/tareas/t_000000000003', 'PUT', { archivada: false }]
  ])
  assert.ok(!sdk.world.rest.some(r => r.method === 'DELETE'))
  assert.ok(!view.labels.some(l => /borrar|eliminar/i.test(String(l))))
  sdk.world.restByPath = null
})

test('a task the engine no longer has shows its reason and reads the list again', async () => {
  sdk.world.invalidatedAll = []
  sdk.world.restByPath = {
    '/proyectos/tienda/tareas/t_000000000001': () => {
      throw new Error(`Error invoking remote method 'hermes:api': Error: 404: {"detail":"Esa tarea ya no existe en este proyecto"}`)
    }
  }
  const view = tasksPage()

  await view.button('Mover a «Hecha»').onClick()
  await settle()
  assert.ok(view.again().text.includes('Esa tarea ya no existe en este proyecto'))
  assert.ok(sdk.world.invalidatedAll.includes(TASKS_KEY))
  sdk.world.restByPath = null
})

test('a project that is not adopted, or waits to be accepted again, has no task list to read or change', () => {
  for (const situacion of ['sin_adoptar', 'por_revisar']) {
    sdk.world.rest = []
    const view = tasksPage(TASKS, { ...DETAIL, situacion })

    assert.equal(sdk.world.queries[TASKS_KEY].enabled, false, situacion)
    assert.ok(!view.labels.includes('Añadir tarea'), situacion)
    assert.ok(!view.labels.some(l => String(l).startsWith('Mover a')), situacion)
    assert.ok(!view.text.includes('Arreglar el carrito'), situacion)
    assert.ok(view.text.includes(plugin.tasksNote(situacion)), situacion)
    assert.deepEqual(sdk.world.rest, [])
  }
})

test('task titles are checked like the engine does, and a project with accents gets its own route', () => {
  assert.equal(plugin.taskTitle('  a\n b\t c '), 'a b c')
  assert.equal(plugin.taskTitleError(''), 'Escribe el título de la tarea.')
  assert.equal(plugin.taskTitleError('x'.repeat(plugin.TASK_TITLE_MAX)), '')
  assert.match(plugin.taskTitleError('x'.repeat(plugin.TASK_TITLE_MAX + 1)), /no puede pasar de 200 caracteres/)
  assert.equal(plugin.projectPath('Diseño Web', '/tareas'), '/proyectos/Dise%C3%B1o%20Web/tareas')
  // Without columns from the engine the three usual ones are used; unknown columns hide nothing archived.
  assert.deepEqual(plugin.taskBoard({}).columns.map(c => c.titulo), ['Por hacer', 'En curso', 'Hecha'])
})

test('nothing the task list can show says Hermes or is left in English', async () => {
  const view = tasksPage()

  await view.button('Ver las archivadas (1)').onClick()
  await view.again().buttons.find(b => b.children === 'Cambiar el título').onClick()
  const screens = [view.again(), tasksPage({ ...TASKS, tarjetas: [] }), tasksPage(TASKS, { ...DETAIL, situacion: 'por_revisar' })]

  for (const screen of screens) {
    assert.doesNotMatch(screen.all, /hermes/i)
    assert.doesNotMatch(screen.all, /\b(loading|retry|save|open|new|task|tasks|card|move|archive|done|todo|failed|not found)\b/i)
    assert.doesNotMatch(screen.labels.join(' | '), /\b(save|move|archive|cancel|add|new)\b/i)
  }
})

test('the title limit counts characters the way the engine does, so an emoji is one', () => {
  // 200 emoji are 400 UTF-16 units but 200 characters: the engine accepts them.
  assert.equal(plugin.taskTitleError('🙂'.repeat(plugin.TASK_TITLE_MAX)), '')
  assert.match(plugin.taskTitleError('🙂'.repeat(plugin.TASK_TITLE_MAX + 1)), /no puede pasar de 200/)
})

test('while a change is on its way every task button waits, so a double click sends one request', async () => {
  sdk.world.rest = []
  let answer
  sdk.world.restByPath = { '/proyectos/tienda/tareas/t_000000000001': () => new Promise(resolve => { answer = resolve }) }
  let view = tasksPage()

  const pending = view.button('Mover a «Hecha»').onClick()
  view = view.again()
  const taskButtons = view.buttons.filter(b => /^(Mover a|Cambiar el título|Archivar|Añadir tarea|Ver las archivadas)/.test(String(b.children)))
  assert.ok(taskButtons.length > 0 && taskButtons.every(b => b.disabled === true))
  answer(TASKS)
  await pending
  await settle()
  assert.ok(view.again().buttons.filter(b => String(b.children).startsWith('Mover a')).every(b => !b.disabled))
  assert.equal(sdk.world.rest.length, 1)
  sdk.world.restByPath = null
})

test('a failed change reads the project again too, in case it is no longer adopted', async () => {
  sdk.world.invalidatedAll = []
  sdk.world.restByPath = {
    '/proyectos/tienda/tareas/t_000000000001': () => {
      throw new Error(`Error invoking remote method 'hermes:api': Error: 409: {"detail":"Solo un proyecto adoptado y sin cambios por revisar tiene tareas"}`)
    }
  }
  const view = tasksPage()

  await view.button('Archivar').onClick()
  await settle()
  assert.ok(view.again().text.includes('Solo un proyecto adoptado y sin cambios por revisar tiene tareas'))
  assert.ok(sdk.world.invalidatedAll.includes('plugin:janitor/proyecto/tienda'))
  sdk.world.restByPath = null
})

test('with every task archived the archived ones can still be shown and recovered', () => {
  const view = tasksPage({ ...TASKS, tarjetas: [card('t_000000000003', 'Viejo', 'hecha', true)] })

  assert.ok(view.text.includes('Por hacer (0)') && view.text.includes('Hecha (0)'))
  assert.ok(view.labels.includes('Ver las archivadas (1)'))
})

test('saving a new title closes the title editor', async () => {
  sdk.world.restByPath = { '/proyectos/tienda/tareas/t_000000000001': () => TASKS }
  let view = tasksPage()

  await view.buttons.find(b => b.children === 'Cambiar el título').onClick()
  view = view.again()
  view.taskInputs.find(i => i['aria-label'] === 'Título de la tarea').onChange({ target: { value: 'Otro' } })
  await view.again().button('Guardar el título').onClick()
  await settle()
  view = view.again()
  assert.ok(!view.labels.includes('Guardar el título'))
  assert.ok(!view.taskInputs.some(i => i['aria-label'] === 'Título de la tarea'))
  sdk.world.restByPath = null
})

// --- F8-16: the repo's skills, served from a copy the user approved ---------------------

const SKILLS_KEY = 'plugin:janitor/proyecto-skills/tienda'
const skillRow = (nombre, extra = {}) => ({
  nombre,
  origen: '.agents/skills',
  ruta: `.agents/skills/${nombre}`,
  descripcion: `Hace ${nombre}`,
  servido: `janitor:tienda-1a2b3c4d--${nombre}`,
  aprobable: true,
  oculta_por: '',
  rechazos: [],
  archivos: [
    { ruta: 'SKILL.md', tamano: 120, ejecutable: false },
    { ruta: 'scripts/run.sh', tamano: 2048, ejecutable: true }
  ],
  ...extra
})
const SKILLS = {
  proyecto: 'tienda',
  estado: 'sin_aprobar',
  huella: 'h-skills-1',
  skills: [
    skillRow('despliegue'),
    skillRow('enlazada', { servido: '', aprobable: false, rechazos: ['notas.md es un enlace: Janitor no copia enlaces'] })
  ],
  rechazos: [{ ruta: '.agents/skills/atajo', motivo: 'es un enlace: Janitor no lo sigue' }],
  bloqueo: '',
  via_nativa: [],
  aprobadas: [],
  aprobadas_el: null,
  copia_perdida: false
}

/** The page of an adopted project with its skills already read. */
function skillsPage(skills = SKILLS, detail = ADOPTED) {
  const view = page(detail)

  sdk.world.cache[SKILLS_KEY] = { data: skills }

  return view.again()
}

test('an adopted project shows what its repo brings, what would be served and why the rest is not', () => {
  const view = skillsPage()

  for (const expected of ['Skills del proyecto', 'Sin aprobar', 'despliegue', 'En el repositorio (2)']) {
    assert.ok(view.text.includes(expected), expected)
  }

  assert.match(view.all, /Se serviría como janitor:tienda-1a2b3c4d--despliegue/)
  assert.match(view.all, /No se aprueba: notas\.md es un enlace/)
  assert.match(view.all, /\.agents\/skills\/atajo: es un enlace: Janitor no lo sigue/)
  assert.match(view.all, /Un git pull no cambia lo que usan los agentes hasta que vuelvas a aprobar/)
  assert.match(view.all, /ningún otro agente las recibe por ninguna vía/)
  assert.equal(sdk.world.queries[SKILLS_KEY].enabled, true)
  // Before the review nothing can be approved in one click, and no file list is shown yet.
  assert.ok(view.labels.includes('Revisar para aprobar'))
  assert.ok(!view.labels.includes('Sí, aprobar esta versión'))
  assert.ok(!view.text.some(t => t.startsWith('scripts/run.sh')))
})

test('approving shows every file and both warnings first, and sends the fingerprint of exactly that view', async () => {
  sdk.world.rest = []
  const approved = { ...SKILLS, estado: 'aprobadas', aprobadas: [{ nombre: 'despliegue', servido: 'janitor:tienda-1a2b3c4d--despliegue', descripcion: '' }] }
  sdk.world.restByPath = { '/proyectos/tienda/skills/aprobar': () => approved }
  let view = skillsPage()

  await view.button('Revisar para aprobar').onClick()
  view = view.again()
  assert.ok(view.text.includes('Revisa lo que se va a copiar'))
  assert.ok(view.text.includes('scripts/run.sh · 2,0 KB · ejecutable'))
  assert.ok(view.text.includes('SKILL.md · 120 B'))
  assert.ok(view.text.includes('Lo que no se copia'))
  for (const warning of plugin.SKILLS_WARNINGS) {
    assert.ok(view.text.includes(warning), warning)
  }
  // What the guard does not cover is said before approving: other ways a team agent can load the copy.
  assert.match(plugin.SKILLS_WARNINGS[0], /trabajo programado.*precargadas.*canal.*el propio agente.*nunca el repositorio/)
  assert.match(plugin.SKILLS_WARNINGS[1], /otros archivos del repositorio/)
  assert.match(plugin.SKILLS_WARNINGS[2], /proveedor de IA/)
  // What is left out is shown during the review too, with its reason.
  assert.ok(view.text.includes('No se aprueba: notas.md es un enlace: Janitor no copia enlaces'))
  assert.ok(view.text.includes('.agents/skills/atajo: es un enlace: Janitor no lo sigue'))

  // The list is read again underneath (a git pull): what is approved is still what was reviewed.
  sdk.world.cache[SKILLS_KEY] = { data: { ...SKILLS, huella: 'h-skills-2' } }
  view = view.again()
  await view.button('Sí, aprobar esta versión').onClick()
  await settle()
  assert.deepEqual(sdk.world.rest, [{ pathname: '/proyectos/tienda/skills/aprobar', method: 'POST', body: { huella: 'h-skills-1' } }])
  view = view.again()
  assert.ok(view.text.includes('Aprobadas'))
  assert.ok(view.text.includes('Aprobadas ahora (1)'))
  assert.ok(!view.labels.includes('Sí, aprobar esta versión'))
  sdk.world.restByPath = null
})

test('skills that changed in the repo say the approved copy is still the one used, and can be reviewed again', () => {
  const view = skillsPage({
    ...SKILLS,
    estado: 'por_revisar',
    aprobadas: [{ nombre: 'despliegue', servido: 'janitor:tienda-1a2b3c4d--despliegue', descripcion: '' }]
  })

  assert.ok(view.text.includes('Por revisar'))
  assert.match(view.all, /Se sigue usando la copia aprobada, intacta/)
  assert.ok(view.text.includes('janitor:tienda-1a2b3c4d--despliegue'))
  assert.ok(view.labels.includes('Revisar para aprobar'))
  assert.ok(view.labels.includes('Retirar la aprobación'))
})

test('while an agent of the team would load the live repo, nothing can be approved and the page says why', () => {
  const reason = '«inv» tiene encendida la carga de skills de los repositorios: pon «skills.project_discovery: false» en su config.yaml'
  const view = skillsPage({ ...SKILLS, via_nativa: [reason] })

  assert.match(view.all, /No se puede aprobar ni servir ninguna skill de este proyecto mientras/)
  assert.ok(view.text.includes(`· ${reason}`))
  assert.ok(!view.labels.includes('Revisar para aprobar'))
  assert.equal(plugin.skillsReview({ ...SKILLS, bloqueo: 'demasiado' }).canApprove, false)
  assert.equal(plugin.skillsReview({ ...SKILLS, skills: [SKILLS.skills[1]] }).canApprove, false)
})

test('withdrawing the approval takes two steps and says the copy goes to the trash', async () => {
  sdk.world.rest = []
  const withdrawn = { ...SKILLS, retiradas: true }
  sdk.world.restByPath = { '/proyectos/tienda/skills/aprobacion': () => withdrawn }
  let view = skillsPage({ ...SKILLS, estado: 'aprobadas', aprobadas: [{ nombre: 'despliegue', servido: 'janitor:x--despliegue', descripcion: '' }] })

  await view.button('Retirar la aprobación').onClick()
  assert.deepEqual(sdk.world.rest, [])
  view = view.again()
  await view.button('Sí, retirar (la copia va a la papelera de Janitor)').onClick()
  await settle()
  assert.deepEqual(sdk.world.rest, [{ pathname: '/proyectos/tienda/skills/aprobacion', method: 'DELETE' }])
  assert.ok(!view.again().text.includes('Aprobadas ahora (1)'))
  sdk.world.restByPath = null
})

test('a project that is not adopted, or whose card waits, reads no skills and offers nothing', () => {
  for (const situacion of ['sin_adoptar', 'por_revisar']) {
    sdk.world.rest = []
    const view = skillsPage(SKILLS, { ...DETAIL, situacion })

    assert.equal(sdk.world.queries[SKILLS_KEY].enabled, false, situacion)
    assert.ok(view.text.includes(plugin.skillsNote(situacion)), situacion)
    assert.ok(!view.labels.includes('Revisar para aprobar'), situacion)
    assert.ok(!view.text.includes('despliegue'), situacion)
    assert.deepEqual(sdk.world.rest, [])
  }
})

test('an approval the engine refuses shows its reason, closes the review and reads the skills again', async () => {
  sdk.world.invalidatedAll = []
  sdk.world.restByPath = {
    '/proyectos/tienda/skills/aprobar': () => {
      throw new Error(`Error invoking remote method 'hermes:api': Error: 409: {"detail":"Las skills del repositorio cambiaron mientras las revisabas; vuelve a mirarlas"}`)
    }
  }
  let view = skillsPage()

  await view.button('Revisar para aprobar').onClick()
  await view.again().button('Sí, aprobar esta versión').onClick()
  await settle()
  view = view.again()
  assert.ok(view.text.includes('Las skills del repositorio cambiaron mientras las revisabas; vuelve a mirarlas'))
  assert.ok(!view.labels.includes('Sí, aprobar esta versión'))
  assert.ok(sdk.world.invalidatedAll.includes(SKILLS_KEY))
  sdk.world.restByPath = null
})

test('a lost copy, or one touched outside Janitor, is said plainly: nothing of this project is served', () => {
  const view = skillsPage({ ...SKILLS, estado: 'aprobadas', copia_perdida: true })

  assert.match(view.all, /La copia aprobada ya no está en el disco: no se sirve ninguna skill de este proyecto/)
  const touched = skillsPage({ ...SKILLS, estado: 'aprobadas', copia_alterada: true })

  assert.match(touched.all, /La copia aprobada ya no coincide con lo que aprobaste: Janitor deja de anunciar y de servir en el chat/)
  assert.match(touched.all, /detecta descuidos, no protege de quien escribe a propósito/)
})

test('nothing the skills section can show says Hermes or is left in English (paths apart)', async () => {
  const hidden = { ...SKILLS, skills: [skillRow('despliegue', { oculta_por: '.otra/skills/despliegue', aprobable: false, servido: '' }), ...SKILLS.skills] }
  const view = skillsPage(hidden)

  await view.button('Revisar para aprobar').onClick()
  const screens = [
    view.again(),
    skillsPage({ ...SKILLS, estado: 'por_revisar', aprobadas: [{ nombre: 'd', servido: 'janitor:x--d', descripcion: '' }] }),
    skillsPage({ ...SKILLS, estado: 'sin_skills', skills: [], rechazos: [] }),
    skillsPage(SKILLS, { ...DETAIL, situacion: 'por_revisar' })
  ]

  for (const screen of screens) {
    const prose = screen.text.filter(t => !t.startsWith('.') && !t.includes('/')).join(' | ')

    assert.doesNotMatch(prose, /hermes/i)
    assert.doesNotMatch(prose, /\b(loading|retry|save|open|new|approve|approved|review|withdraw|files?|rejected|hidden|failed|not found|cancel)\b/i)
    assert.doesNotMatch(screen.labels.join(' | '), /\b(approve|review|cancel|withdraw|reload)\b/i)
  }

  assert.match(plugin.skillRejection(hidden.skills[0]), /Oculta: \.otra\/skills\/despliegue tiene el mismo nombre y gana/)
})

// --- F8-17: «Crear agente para este proyecto» -------------------------------------

const AGENT_PLAN = {
  proyecto: 'tienda',
  agente: 'obra',
  rol: 'constructor web',
  plantilla: 'constructor',
  nombre_plantilla: 'Constructor',
  descripcion_plantilla: 'Trabaja dentro de tus proyectos ya creados; código, pruebas y arreglos.',
  skills: ['janitor-obreros', 'github', 'systematic-debugging', 'test-driven-development'],
  modelo: { modelo: 'MiniMax-M3', proveedor: 'minimax', origen: 'principal', proveedor_no_copiado: '' },
  memoria: 'vacia',
  credenciales: false,
  equipo: [{ agente: 'default', rol: 'principal' }, { agente: 'obra', rol: 'constructor web' }],
  vista: 'v-agente',
  creado: false
}
const AGENT_PATH = '/proyectos/tienda/agente'
const agentInput = (view, label) => view.inputs.find(i => i['aria-label'] === label)

/** Opens the form and types a name and a role, the way the user does. */
function agentForm(detail = ADOPTED, name = 'obra', role = 'constructor web') {
  let view = page(detail)

  view.button('Crear agente para este proyecto').onClick()
  view = view.again()
  agentInput(view, 'Nombre del agente nuevo').onChange({ target: { value: name } })
  agentInput(view, 'Papel del agente nuevo en este proyecto').onChange({ target: { value: role } })

  return view.again()
}

test('the new agent form checks the name and role like the engine before asking it', () => {
  assert.equal(plugin.projectAgentInputError('obra', 'constructor', ['default']), '')
  assert.match(plugin.projectAgentInputError('Obra', 'x'), /Nombre no válido/)
  assert.match(plugin.projectAgentInputError('default', 'x'), /Nombre no válido/)
  assert.match(plugin.projectAgentInputError('inv', 'x', ['default', 'inv']), /Ya hay un agente llamado «inv» y no se toca.*«Equipo»/)
  assert.equal(plugin.projectAgentInputError('obra', '   '), 'Escribe el rol del agente en este proyecto.')
  assert.match(plugin.projectAgentInputError('obra', 'x'.repeat(61)), /demasiado largo/)
  assert.equal(plugin.projectAgentInputError('obra', '🔧'.repeat(60)), '')
})

test('before creating, the plan says template, skills, empty memory, role, team and that no key is copied', () => {
  const lines = plugin.projectAgentPlanLines(AGENT_PLAN)
  const all = lines.join('\n')

  assert.match(all, /«obra» desde la plantilla Constructor/)
  assert.match(all, /Skills del catálogo que tendrá: Obreros, GitHub, Depuración sistemática, Desarrollo guiado por pruebas\. Crearlo no activa ni quita nada en los demás agentes\./)
  assert.match(all, /memoria vacía: no hereda recuerdos, datos tuyos ni sesiones/)
  assert.match(all, /rol «constructor web» y recibe la ficha con ese rol\. El equipo queda: Janitor \(principal\) — principal; obra — constructor web\./)
  assert.match(all, /Del principal copia solo el nombre del modelo «MiniMax-M3» y el del proveedor «minimax»\. Ninguna clave, cabecera ni dirección/)
  const custom = plugin.projectAgentPlanLines({ ...AGENT_PLAN, modelo: { modelo: 'MiniMax-M3', proveedor: 'minimax', origen: 'personalizado', proveedor_no_copiado: 'gw' } }).join('\n')
  assert.match(custom, /proveedor personalizado \(«gw»\) y su definición no se copia: este agente arranca con el modelo que Janitor trae preconfigurado, «MiniMax-M3» de «minimax», sin clave/)
  const none = plugin.projectAgentPlanLines({ ...AGENT_PLAN, modelo: { modelo: 'MiniMax-M3', proveedor: 'minimax', origen: 'sin_modelo', proveedor_no_copiado: '' } }).join('\n')
  assert.match(none, /El principal no tiene un modelo que se pueda copiar: este agente arranca con el que Janitor trae preconfigurado, «MiniMax-M3» de «minimax»/)
  assert.doesNotMatch(custom + none, /Del principal copia/)
  for (const line of [...lines, ...custom.split('\n'), ...none.split('\n'), plugin.projectAgentCreatedText(AGENT_PLAN)]) {
    assert.doesNotMatch(line, /hermes|undefined|\b(agent|skills? will|memory|team|key)\b/i)
  }
})

test('only an adopted project whose card is accepted offers to create an agent for it', () => {
  assert.ok(page(ADOPTED).labels.includes('Crear agente para este proyecto'))
  for (const situacion of ['sin_adoptar', 'por_revisar']) {
    assert.ok(!page({ ...DETAIL, situacion, equipo: TEAM }).labels.includes('Crear agente para este proyecto'), situacion)
  }
})

test('the agent is created only after its plan was shown, joins the team and is offered for a new session', async () => {
  sdk.world.rest = []
  sdk.world.invalidatedAll = []
  const after = { ...ADOPTED, equipo: AGENT_PLAN.equipo }
  sdk.world.restByPath = {
    [AGENT_PATH]: options => (options.body.confirmar ? { ...AGENT_PLAN, creado: true, detalle: after } : AGENT_PLAN)
  }
  let view = agentForm()

  assert.ok(!view.labels.includes('Crear el agente'), 'nothing to confirm before the plan is shown')
  await view.button('Ver qué se va a crear').onClick()
  await settle()
  view = view.again()
  assert.match(view.all, /Esto es lo que se va a hacer:/)
  assert.match(view.all, /Nace con la memoria vacía/)

  await view.button('Crear el agente').onClick()
  await settle()
  view = view.again()

  assert.deepEqual(sdk.world.rest.map(r => [r.pathname, r.method, r.body]), [
    [AGENT_PATH, 'POST', { nombre: 'obra', rol: 'constructor web' }],
    [AGENT_PATH, 'POST', { nombre: 'obra', rol: 'constructor web', vista: 'v-agente', confirmar: true }]
  ])
  assert.match(view.all, /Listo: «obra» existe y está en el equipo con el rol «constructor web»/)
  assert.ok(sdk.world.invalidatedAll.includes('plugin:janitor/agentes'), 'the list of agents is read again')
  // The page now has the new team: «Nueva sesión con…» offers the new agent with its role.
  assert.deepEqual(select(view).p.children.map(o => o.p.children), ['Janitor (principal) — principal', 'obra — constructor web'])
  assert.ok(view.labels.includes('Crear agente para este proyecto'), 'the form closed')
  sdk.world.restByPath = null
})

test('changing the name or the role after the plan hides it, so what is created is what was shown', async () => {
  sdk.world.restByPath = { [AGENT_PATH]: AGENT_PLAN }
  let view = agentForm()

  await view.button('Ver qué se va a crear').onClick()
  await settle()
  view = view.again()
  assert.ok(view.labels.includes('Crear el agente'))
  agentInput(view, 'Papel del agente nuevo en este proyecto').onChange({ target: { value: 'otro' } })
  view = view.again()
  assert.ok(!view.labels.includes('Crear el agente'))
  assert.doesNotMatch(view.all, /Esto es lo que se va a hacer/)
  sdk.world.restByPath = null
})

test('a bad name is refused on the page, and the engine is not asked', async () => {
  sdk.world.rest = []
  const view = agentForm(ADOPTED, 'inv')

  await view.button('Ver qué se va a crear').onClick()
  assert.deepEqual(sdk.world.rest, [])
  assert.match(view.again().all, /Ya hay un agente llamado «inv» y no se toca/)
})

test('a creation that stopped half-way shows the engine reason and reads agents and project again', async () => {
  const reason = 'El agente «obra» se creó, pero no entró en el equipo: Adopta el proyecto antes de crearle un agente. Sigue en la pantalla Plantillas'
  sdk.world.restByPath = {
    [AGENT_PATH]: options => {
      if (!options.body.confirmar) {
        return AGENT_PLAN
      }
      throw new Error(`Error invoking remote method 'hermes:api': Error: 409: {"detail":"${reason}"}`)
    }
  }
  sdk.world.invalidatedAll = []
  let view = agentForm()

  await view.button('Ver qué se va a crear').onClick()
  await settle()
  view = view.again()
  await view.button('Crear el agente').onClick()
  await settle()
  view = view.again()

  assert.ok(view.text.includes(reason))
  assert.ok(!view.labels.includes('Crear el agente'), 'the plan is gone: it has to be asked again')
  assert.ok(sdk.world.invalidatedAll.includes('plugin:janitor/agentes'))
  assert.ok(sdk.world.invalidatedAll.includes('plugin:janitor/proyecto/tienda'))
  sdk.world.restByPath = null
})

test('while the agent is being created its buttons wait, so a double click creates one', async () => {
  let answer
  const pending = new Promise(resolve => { answer = resolve })
  sdk.world.restByPath = { [AGENT_PATH]: options => (options.body.confirmar ? pending : AGENT_PLAN) }
  let view = agentForm()

  await view.button('Ver qué se va a crear').onClick()
  await settle()
  view = view.again()
  sdk.world.rest = []
  const clickOnScreen = () => {
    const button = view.again().button('Crear el agente')
    return button && !button.disabled ? button.onClick() : undefined
  }
  const first = clickOnScreen()
  const second = clickOnScreen()

  const during = view.again()
  assert.match(during.all, /Creando el agente…/)
  assert.deepEqual(during.buttons.filter(b => ['Crear el agente', 'Cancelar'].includes(b.children)).map(b => b.disabled), [true, true])
  assert.ok(agentInput(during, 'Nombre del agente nuevo').disabled)

  answer({ ...AGENT_PLAN, creado: true, detalle: { ...ADOPTED, equipo: AGENT_PLAN.equipo } })
  await first
  await second
  await settle()
  assert.equal(sdk.world.rest.filter(r => r.body?.confirmar).length, 1)
  sdk.world.restByPath = null
})

test('nothing the new agent form can show says Hermes or is left in English', async () => {
  sdk.world.restByPath = { [AGENT_PATH]: AGENT_PLAN }
  let view = agentForm()

  await view.button('Ver qué se va a crear').onClick()
  await settle()
  view = view.again()
  assert.doesNotMatch(view.all, /hermes/i)
  assert.doesNotMatch(view.labels.join(' | '), /\b(create|cancel|agent|preview|new)\b/i)
  sdk.world.restByPath = null
})

test('the new agent button waits until the list of agents is read', () => {
  for (const agents of [{ isPending: true }, { isError: true, error: new Error('x') }]) {
    const view = page(ADOPTED)

    sdk.world.cache['plugin:janitor/agentes'] = agents
    assert.equal(view.again().button('Crear agente para este proyecto').disabled, true)
  }
  assert.equal(page(ADOPTED).button('Crear agente para este proyecto').disabled, false)
})
