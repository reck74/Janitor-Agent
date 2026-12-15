/**
 * Janitor desktop plugin — the "Servicios", "Skills", "Agentes" and "Obreros"
 * screens and "Proyectos": a tab next to Sesiones and Bots in the classic shell,
 * a page in the navigation of the v1.0 redesign (see `projectsPlacement`).
 *
 * Seeded into `<home>/desktop-plugins/janitor/plugin.js` by
 * `janitor.desktop_plugin.sync` (source: janitor/desktop_plugin/assets/ in the
 * Janitor fork). Plain ESM loaded uncompiled by the desktop runtime loader:
 * no JSX, and only `@hermes/plugin-sdk`, `react` and `react/jsx-runtime` imports.
 *
 * The backend half is `/api/plugins/janitor/` (janitor/desktop_plugin/api.py
 * and perfiles.py).
 * - Servicios shows state and starts/stops installed applications; installing
 *   one activates its guided skill in the active agent and hands the request
 *   to a new chat, where the agent asks before changing anything.
 * - Skills chooses which catalog skills an agent (profile) uses. The change is
 *   written to that profile's config and applies from its next conversation;
 *   an open conversation keeps its prompt (prompt caching).
 * - Agentes creates specialists from templates (empty memory, Janitor's
 *   persona plus the role, the template's skills). It never deletes a profile.
 * - Proyectos lists the folders of the projects folder the user chose
 *   (backend: janitor/desktop_plugin/proyectos.py). The folder picker opens on
 *   the app's machine and the backend reads its own disk, so the tab only
 *   works against a backend on this computer and says so otherwise.
 * - Obreros (backend: janitor/desktop_plugin/obreros.py) shows whether the
 *   user's Claude Code and Codex can be used, switches the function on or off
 *   per agent after showing the notice of `janitor obreros activar`, and lists
 *   the jobs with their result (read-only). Only against a local backend, like
 *   Proyectos: the programs are the ones of the machine Janitor runs on.
 *
 * The pure helpers are named exports so they can be tested outside the app
 * (apps/desktop-janitor/scripts/servicios-plugin.test.mjs and
 * perfiles-plugin.test.mjs).
 */

import {
  Badge,
  Button,
  ErrorState,
  host,
  Input,
  PANES_AREA,
  ROUTES_AREA,
  SIDEBAR_NAV_AREA,
  PALETTE_AREA,
  Switch,
  useQuery,
  useQueryClient,
  useValue
} from '@hermes/plugin-sdk'
import { jsx, jsxs } from 'react/jsx-runtime'
import { useState } from 'react'

export const PLUGIN_ID = 'janitor'
export const PAGE_PATH = '/servicios'
export const SKILLS_PATH = '/skills'
export const AGENTS_PATH = '/agentes'
export const REFRESH_MS = 10_000
const LIST_TIMEOUT_MS = 45_000
const ACTION_TIMEOUT_MS = 130_000
const QUERY_KEY = ['plugin:janitor', 'servicios']

/** Mirror of the backend's NAME_RE (janitor/desktop_plugin/api.py). */
const NAME_RE = /^[a-z0-9][a-z0-9-]{0,39}$/

export function isValidServiceName(name) {
  return typeof name === 'string' && NAME_RE.test(name)
}

/** Spanish display data per skill id. Unknown applications get a neutral fallback. */
export const APPS = {
  'janitor-honcho': {
    label: 'Honcho',
    description: 'Memoria avanzada: recuerda conversaciones y preferencias entre sesiones.'
  },
  'janitor-holographic': {
    label: 'Memoria holographic',
    description: 'Memoria local opcional, sin Docker ni servidor: instalar, comprobar y deshacer.'
  },
  'janitor-n8n': {
    label: 'n8n',
    description: 'Automatizaciones: flujos de trabajo entre aplicaciones y servicios.'
  },
  'janitor-lightrag': {
    label: 'LightRAG',
    description: 'Base de conocimiento: consultas sobre tus documentos.'
  },
  'janitor-nocodb': {
    label: 'NocoDB',
    description: 'Bases de datos con vista de hoja de cálculo para tus proyectos.'
  },
  'janitor-waha': {
    label: 'WAHA (WhatsApp)',
    description: 'Revisa tu WhatsApp personal y avisa de lo importante u olvidado.',
    note:
      'Privacidad: lee tu WhatsApp personal y las conversaciones llegan al proveedor de IA configurado. ' +
      'Solo lectura: no envía mensajes salvo que se lo ordenes.'
  },
  'janitor-firecrawl': {
    label: 'Firecrawl',
    description: 'Extracción y búsqueda web con Firecrawl en tu equipo. El servicio es local; las páginas se siguen pidiendo a Internet.'
  },
  'janitor-opendesign': {
    label: 'Open Design',
    description: 'Generación de diseños con Janitor como agente.',
    note: 'No funciona con contenedores: esta pantalla no puede ver si está instalado ni en marcha.'
  }
}

export function appInfo(skill, fallbackName) {
  return APPS[skill] ?? { label: fallbackName || skill, description: 'Aplicativo opcional de Janitor.' }
}

const STATES = {
  running: { label: 'Contenedor en marcha', variant: 'success', actions: ['stop'] },
  partial: { label: 'En marcha a medias', variant: 'warn', actions: ['start', 'stop'] },
  stopped: { label: 'Detenido', variant: 'muted', actions: ['start'] },
  not_installed: { label: 'No instalado', variant: 'outline', actions: ['install'] },
  docker_unavailable: { label: 'Docker no disponible', variant: 'destructive', actions: [] },
  unknown: { label: 'Estado desconocido', variant: 'muted', actions: ['install'] }
}

/** A running service, refined by whether its local address answers (backend `health`).
 *  `unchecked` (no address to ask) keeps the plain container state. */
const HEALTH = {
  responding: { label: 'En marcha', variant: 'success', actions: ['stop'], openable: true },
  not_responding: {
    label: 'Contenedor en marcha, no responde',
    variant: 'warn',
    actions: ['stop'],
    openable: false,
    hint:
      'El contenedor está arriba, pero el servicio no contesta en su dirección. Si lo acabas de iniciar, ' +
      'espera un poco; si sigue así, está caído: revisa sus registros o pídeselo a Janitor.'
  }
}

/** Badge label/variant, the buttons a service in `state` offers, whether «Abrir»
 *  makes sense and, when something is off, a line explaining it. */
export function stateView(state, health) {
  if (state === 'running' && HEALTH[health]) {
    return HEALTH[health]
  }

  const view = STATES[state] ?? STATES.unknown

  return { ...view, openable: state === 'running' || state === 'partial' }
}

const PENDING = {
  start: 'Iniciando… Docker puede tardar hasta un par de minutos.',
  stop: 'Deteniendo…'
}

export function pendingText(action) {
  return PENDING[action] ?? 'Trabajando…'
}

const CONTAINER_STATES = {
  running: 'en marcha',
  exited: 'detenido',
  created: 'creado',
  paused: 'en pausa',
  restarting: 'reiniciando',
  removing: 'eliminándose',
  dead: 'con error',
  absent: 'no existe',
  unknown: 'desconocido'
}

export function containerStateLabel(state) {
  return CONTAINER_STATES[state] ?? state
}

export function dockerLine(docker) {
  const status = docker?.status

  if (status === 'ok') {
    return 'Docker está disponible.'
  }

  if (status === 'missing') {
    return 'Docker no está instalado. Janitor te guía para instalarlo cuando instales un aplicativo.'
  }

  if (status === 'timeout') {
    return 'Docker no responde a tiempo.'
  }

  // Same text as janitor/services.py UNSUPPORTED_OS_TEXT: the API payload
  // carries only the status code, not the reason.
  if (status === 'unsupported') {
    return (
      'Los aplicativos opcionales de Janitor necesitan Linux o macOS con Docker; ' +
      'en Windows no se pueden instalar ni administrar desde Janitor.'
    )
  }

  return 'Docker está instalado pero no responde: el servicio está detenido o tu usuario no tiene permiso.'
}

const ERRORS = {
  busy: 'Ya hay una acción en curso para este aplicativo.',
  docker_unavailable: 'Docker no responde, así que no se puede iniciar ni detener nada.',
  not_installed: 'No está instalado. Usa «Instalar con Janitor».',
  timeout: 'Docker tardó demasiado en responder. Revisa el estado y vuelve a intentarlo.',
  docker_failed: 'Docker devolvió un error. Revisa el estado del aplicativo.',
  unknown_service: 'Este aplicativo ya no existe en esta instalación.',
  activation_failed: 'No se pudo activar la skill de instalación en este agente. Revisa la pantalla Skills.',
  unreachable: 'No se pudo contactar con el motor de Janitor.'
}

export function errorText(code) {
  return ERRORS[code] ?? 'No se pudo completar la acción.'
}

/** The request the agent receives for "Instalar con Janitor": it names the guided
 *  skill by its catalog id (activated in the agent first) and asks for
 *  confirmation before changes. No path travels in the request. */
export function installRequest({ label, skill }) {
  return (
    `Quiero instalar ${label}. Usa la skill ${skill} y guíame paso a paso: ` +
    'dime qué vas a hacer y pídeme confirmación antes de cambiar nada.'
  )
}

export function isOpenableUrl(url) {
  return typeof url === 'string' && /^https?:\/\/[^\s]+$/.test(url)
}

/** Services from the backend plus the stateless applications, in display order. */
export function entriesFrom(payload) {
  const services = Array.isArray(payload?.services) ? payload.services : []
  const unmanaged = Array.isArray(payload?.unmanaged) ? payload.unmanaged : []

  return [
    ...services.map(s => ({
      key: s.skill,
      name: s.name,
      skill: s.skill,
      url: s.url,
      state: s.state,
      health: s.health ?? null,
      containers: Array.isArray(s.containers) ? s.containers : [],
      managed: true,
      ...appInfo(s.skill, s.name)
    })),
    ...unmanaged.map(a => ({
      key: a.skill,
      name: a.skill,
      skill: a.skill,
      url: '',
      state: 'unknown',
      health: null,
      containers: [],
      managed: false,
      ...appInfo(a.skill, a.skill)
    }))
  ]
}

// ---------------------------------------------------------------------------
// Skills and Agentes: pure helpers.
// ---------------------------------------------------------------------------

/** Mirror of hermes_constants.PROFILE_ID_RE (the backend checks it again). */
const PROFILE_RE = /^[a-z0-9][a-z0-9_-]{0,63}$/
/** Catalog ids are skill names: lower case, digits and dashes. */
const SKILL_ID_RE = /^[a-z0-9][a-z0-9-]{0,63}$/
/** hermes_cli.profiles._RESERVED_NAMES, plus `default` (the main agent). */
const RESERVED_NAMES = new Set(['hermes', 'default', 'test', 'tmp', 'root', 'sudo'])
export const MAIN_PROFILE = 'default'

export function isValidProfileName(name) {
  return typeof name === 'string' && PROFILE_RE.test(name)
}

export function isValidSkillId(id) {
  return typeof id === 'string' && SKILL_ID_RE.test(id)
}

/** REST path of one agent's skills. Throws on a name that could leave the namespace. */
export function skillsPath(profile) {
  if (!isValidProfileName(profile)) {
    throw new Error('perfil no válido')
  }

  return `/perfiles/${profile}/skills`
}

/** The app's active profile as a backend profile name (`default` when unknown). */
function activeProfile() {
  const current = host.state?.profile?.get?.()

  return isValidProfileName(current) ? current : MAIN_PROFILE
}

/** Spanish name and description per catalog id (upstream's SKILL.md text is in English
 *  and is never shown). An id missing here gets a neutral fallback. */
export const SKILLS = {
  'janitor-onboarding': { label: 'Guía de Janitor', description: 'Explica qué agentes, skills y aplicativos tienes y dónde está cada cosa.' },
  'janitor-system-health': { label: 'Salud del sistema', description: 'Revisa el equipo sin tocar nada y te dice qué está mal, por prioridad.' },
  'janitor-maintenance': { label: 'Mantenimiento programado', description: 'Repite la revisión del equipo cada cierto tiempo y te cuenta qué cambió.' },
  'janitor-cleanup': { label: 'Limpieza del equipo', description: 'Libera disco con un plan que apruebas tú; lo borrado va a la papelera.' },
  'janitor-file-organizer': { label: 'Organizar archivos', description: 'Ordena una carpeta por tipo o fecha, y se puede deshacer.' },
  pdf: { label: 'PDF', description: 'Crea, lee, une, rellena y edita PDF, con reconocimiento de texto.' },
  'microsoft-office': { label: 'Microsoft Office', description: 'Crea, lee y edita documentos de Word, hojas de Excel y presentaciones de PowerPoint.' },
  'document-to-action-items': { label: 'Tareas desde documentos', description: 'Saca obligaciones, plazos y tareas de un documento, citando dónde está cada una.' },
  'weekly-review-planning': { label: 'Revisión semanal', description: 'Repasa compromisos y trabajo parado y arma el plan de la semana.' },
  'grounded-citations': { label: 'Respuestas con fuentes', description: 'Respalda respuestas y documentos con fuentes citadas y comprobables.' },
  'blocked-page-recovery': { label: 'Páginas bloqueadas', description: 'Qué hacer cuando una web no deja leerla: errores 403/429, muros de pago, bloqueos.' },
  arxiv: { label: 'arXiv', description: 'Busca artículos científicos por tema, autor, categoría o identificador.' },
  'llm-wiki': { label: 'Wiki de conocimiento', description: 'Construye y consulta una base de notas enlazadas en markdown.' },
  'competitor-news-monitor': { label: 'Vigilancia de competidores', description: 'Sigue noticias relevantes de empresas concretas, con resúmenes citados.' },
  'youtube-content': { label: 'Contenido de YouTube', description: 'Convierte transcripciones de vídeos en resúmenes, hilos o artículos.' },
  'janitor-repo-research': { label: 'Investigar repositorios', description: 'Analiza un repositorio de GitHub de principio a fin.' },
  'janitor-project-create': { label: 'Crear proyectos', description: 'Monta un proyecto nuevo que compila y pasa sus pruebas.' },
  'janitor-obreros': { label: 'Obreros', description: 'Planifica y revisa proyectos con los programas de código que ya tienes.' },
  github: { label: 'GitHub', description: 'Pull requests, issues, revisiones y repositorios con la CLI gh.' },
  spike: { label: 'Prototipos de prueba', description: 'Experimentos desechables para validar una idea antes de construirla.' },
  'systematic-debugging': { label: 'Depuración sistemática', description: 'Encuentra la causa real de un fallo antes de tocar el código.' },
  'test-driven-development': { label: 'Desarrollo guiado por pruebas', description: 'Primero la prueba que falla, luego el código, luego la limpieza.' },
  'google-workspace': { label: 'Google Workspace', description: 'Gmail, Calendar, Drive, Docs y Sheets.' },
  'email-inbox-triage': { label: 'Ordenar el correo', description: 'Prioriza la bandeja de entrada y prepara borradores sin enviar nada solo.' },
  obsidian: { label: 'Obsidian', description: 'Lee, busca, crea y edita notas de tu bóveda de Obsidian.' },
  'computer-use': { label: 'Manejar el escritorio', description: 'Controla aplicaciones del escritorio cuando no hay otra forma.' },
  'apple-notes': { label: 'Notas de Apple', description: 'Crea, busca y edita Notas de Apple.' },
  'apple-reminders': { label: 'Recordatorios de Apple', description: 'Añade, lista y completa Recordatorios.' },
  findmy: { label: 'Buscar (Apple)', description: 'Localiza tus dispositivos Apple y AirTags.' },
  imessage: { label: 'iMessage', description: 'Envía y recibe iMessage y SMS.' }
}

export function skillInfo(id) {
  if (SKILLS[id]) {
    return SKILLS[id]
  }

  if (APPS[id]) {
    return { label: APPS[id].label, description: `${APPS[id].description} Guía su instalación.` }
  }

  return { label: id, description: 'Skill del catálogo de Janitor.' }
}

const PLATFORM_NAMES = { linux: 'Linux', macos: 'macOS', windows: 'Windows' }

export function platformNote(platforms) {
  const names = (Array.isArray(platforms) ? platforms : []).map(p => PLATFORM_NAMES[p] ?? p)

  return names.length ? `Solo en ${names.join(' y ')}.` : ''
}

/** `ids` with `id` switched on or off, order kept (new ids go last). */
export function toggleSkill(ids, id, on) {
  const without = ids.filter(x => x !== id)

  return on ? [...without, id] : without
}

export function sameSelection(a, b) {
  return a.length === b.length && [...a].sort().join('\n') === [...b].sort().join('\n')
}

/** Purpose groups for the screen, each skill with its Spanish copy and switch state. */
export function skillGroups(payload, selection) {
  const chosen = new Set(selection)
  const groups = Array.isArray(payload?.propositos) ? payload.propositos : []

  return groups.map(group => ({
    id: group.id,
    label: group.nombre || group.id,
    skills: (Array.isArray(group.skills) ? group.skills : []).map(skill => ({
      id: skill.id,
      ...skillInfo(skill.id),
      on: chosen.has(skill.id),
      // A skill of another OS can be switched off but never on.
      locked: !skill.disponible && !chosen.has(skill.id),
      note: skill.otra_plataforma ? platformNote(skill.plataformas) : skill.disponible ? '' : 'No está en esta instalación.'
    }))
  }))
}

const TEMPLATE_NAMES = { investigador: 'Investigador', 'creador-proyectos': 'Creador de proyectos', constructor: 'Constructor', main: 'Janitor' }

/** How an agent (profile) reads in selectors and lists. */
export function profileLabel(profile) {
  if (!profile) {
    return ''
  }

  if (profile.principal || profile.nombre === MAIN_PROFILE) {
    return 'Janitor (principal)'
  }

  const template = profile.plantilla ? TEMPLATE_NAMES[profile.plantilla] ?? profile.plantilla : null

  return template ? `${profile.nombre} · ${template}` : profile.nombre
}

/** Client-side check of a new agent name, same rules as the backend. Returns an error code or null. */
export function newAgentNameError(name, existing = []) {
  if (!isValidProfileName(name) || RESERVED_NAMES.has(name)) {
    return 'nombre_invalido'
  }

  return existing.includes(name) ? 'existe' : null
}

const SKILLS_ERRORS = {
  400: 'El servidor rechazó la lista: solo se aceptan skills del catálogo. Recarga la pantalla.',
  404: 'Ese agente ya no existe. Elige otro.',
  unreachable: 'No se pudo contactar con el motor de Janitor. No se guardó nada.'
}

export function skillsErrorText(error) {
  const status = restStatus(error)

  return SKILLS_ERRORS[status] ?? SKILLS_ERRORS.unreachable
}

const AGENT_ERRORS = {
  nombre_invalido:
    'Nombre no válido: minúsculas, números, «-» o «_», empezando por letra o número, hasta 64 caracteres. ' +
    'Algunos nombres de sistema, como «default», «root» o «test», están reservados.',
  existe: 'Ya hay un agente con ese nombre. No se sobrescribe nada: elige otro.',
  plantilla_desconocida: 'Esa plantilla ya no existe en esta instalación. Recarga la pantalla.',
  tiempo_agotado: 'Crear el agente tardó demasiado. Revisa la lista antes de reintentar.',
  fallo: 'No se pudo crear el agente. Prueba en la terminal: janitor plantillas crear <plantilla> --nombre <nombre>.',
  unreachable: 'No se pudo contactar con el motor de Janitor.'
}

export function agentErrorText(code) {
  return AGENT_ERRORS[code] ?? AGENT_ERRORS.fallo
}

/** The line shown after creating a specialist. */
export function createdText(agent) {
  const credentials = agent?.credenciales
    ? 'Usa las mismas credenciales del proveedor que el principal.'
    : 'No había credenciales del proveedor que copiar: configúralas en ese agente antes de usarlo.'

  return `Listo: «${agent?.nombre}» existe, con memoria vacía y sus propias skills. ${credentials}`
}

// ---------------------------------------------------------------------------
// UI. Inline styles with theme variables only: a disk plugin's class names are
// not seen by the app's Tailwind build, and no colour is hardcoded.
// ---------------------------------------------------------------------------

const S = {
  // Fills a block parent (height) and a flex one (flex/minHeight), whichever the shell gives a page.
  scroll: { flex: '1 1 auto', height: '100%', minHeight: 0, overflowY: 'auto' },
  page: {
    boxSizing: 'border-box',
    display: 'flex',
    flexDirection: 'column',
    gap: '16px',
    margin: '0 auto',
    maxWidth: '880px',
    padding: '28px 32px 40px'
  },
  title: { color: 'var(--ui-text-primary)', fontSize: '1.125rem', fontWeight: 600, margin: 0 },
  lead: { color: 'var(--ui-text-secondary)', fontSize: '0.8125rem', lineHeight: 1.5, margin: 0 },
  help: { color: 'var(--ui-text-tertiary)', fontSize: '0.75rem', lineHeight: 1.5, margin: 0 },
  banner: {
    alignItems: 'center',
    borderBottom: '1px solid var(--ui-stroke-tertiary)',
    borderTop: '1px solid var(--ui-stroke-tertiary)',
    color: 'var(--ui-text-secondary)',
    display: 'flex',
    flexWrap: 'wrap',
    fontSize: '0.8125rem',
    gap: '8px',
    padding: '10px 0'
  },
  list: { display: 'flex', flexDirection: 'column' },
  row: {
    borderBottom: '1px solid var(--ui-stroke-tertiary)',
    display: 'flex',
    flexDirection: 'column',
    gap: '6px',
    padding: '14px 0'
  },
  head: { alignItems: 'center', display: 'flex', flexWrap: 'wrap', gap: '8px' },
  name: { color: 'var(--ui-text-primary)', fontSize: '0.875rem', fontWeight: 600 },
  text: { color: 'var(--ui-text-secondary)', fontSize: '0.8125rem', lineHeight: 1.5, margin: 0 },
  meta: { color: 'var(--ui-text-tertiary)', fontSize: '0.75rem', lineHeight: 1.5, margin: 0, wordBreak: 'break-word' },
  note: {
    borderLeft: '2px solid var(--ui-accent)',
    color: 'var(--ui-text-secondary)',
    fontSize: '0.75rem',
    lineHeight: 1.5,
    margin: 0,
    paddingLeft: '8px'
  },
  error: { color: 'var(--ui-red)', fontSize: '0.75rem', lineHeight: 1.5, margin: 0 },
  actions: { alignItems: 'center', display: 'flex', flexWrap: 'wrap', gap: '8px', marginTop: '4px' },
  spacer: { flex: 1 },
  ok: { color: 'var(--ui-text-secondary)', fontSize: '0.75rem', lineHeight: 1.5, margin: 0 },
  field: { alignItems: 'center', display: 'flex', flexWrap: 'wrap', gap: '8px' },
  label: { color: 'var(--ui-text-secondary)', fontSize: '0.8125rem' },
  select: {
    background: 'transparent',
    border: '1px solid var(--ui-stroke-secondary)',
    borderRadius: '6px',
    color: 'var(--ui-text-primary)',
    fontSize: '0.8125rem',
    padding: '4px 8px'
  },
  group: { color: 'var(--ui-text-primary)', fontSize: '0.9375rem', fontWeight: 600, margin: '12px 0 0' },
  skill: {
    alignItems: 'flex-start',
    borderBottom: '1px solid var(--ui-stroke-tertiary)',
    display: 'flex',
    gap: '12px',
    padding: '10px 0'
  },
  skillText: { display: 'flex', flex: 1, flexDirection: 'column', gap: '2px' },
  sticky: {
    alignItems: 'center',
    // Opaque on purpose: rows scroll underneath this bar.
    background: 'var(--ui-bg-chrome, var(--background, #0b0b0c))',
    borderTop: '1px solid var(--ui-stroke-tertiary)',
    bottom: 0,
    display: 'flex',
    flexWrap: 'wrap',
    gap: '8px',
    padding: '10px 0',
    position: 'sticky',
    zIndex: 1
  },
  input: { maxWidth: '240px' }
}

function sleep(ctx, ms) {
  return new Promise(resolve => ctx.setTimeout(resolve, ms))
}

/** Open a fresh chat and put `text` in its composer for the user to review and
 *  send. Never submits. Falls back to the clipboard + a toast with the text. */
async function handOffToAgent(ctx, text) {
  // Since Hermes v1.0 it resolves once the fresh draft is on screen (older desktops return nothing).
  await host.newChat()

  for (let attempt = 0; attempt < 20; attempt += 1) {
    await sleep(ctx, 150)
    const current = await host.composer.getDraft('new')
    const placed = current?.trim()
      ? await host.composer.insertText('new', text, { mode: 'block' })
      : await host.composer.setDraft('new', text)

    if (placed) {
      host.composer.focus('new')

      return true
    }
  }

  await ctx.os.writeClipboard(text)
  host.notify({
    kind: 'info',
    title: 'Pídeselo a Janitor',
    message: 'No se pudo escribir en el chat. La petición está en el portapapeles: pégala y envíala.',
    detail: text
  })

  return false
}

/** The transport's own message of a failed REST call. In the app the call crosses
 *  Electron's IPC, which wraps it: "Error invoking remote method 'hermes:api': Error: 400: {…}". */
function restMessage(error) {
  return String(error?.message ?? error ?? '')
    .trim()
    .replace(/^Error invoking remote method '[^']*':\s*(?:Error:\s*)?/i, '')
}

/** HTTP status of a failed REST call (the transport's message starts with it), or null. */
export function restStatus(error) {
  const match = /^(\d{3})\b/.exec(restMessage(error))

  return match ? Number(match[1]) : null
}

/** Error code for a failed Servicios REST call. */
export function restErrorCode(error) {
  return restStatus(error) === 404 ? 'unknown_service' : 'unreachable'
}

function ServiceRow({ ctx, entry, onChanged }) {
  const [pending, setPending] = useState(null)
  const [error, setError] = useState(null)
  const view = stateView(entry.state, entry.health)

  const run = async action => {
    if (!isValidServiceName(entry.name)) {
      setError(errorText('unknown_service'))

      return
    }

    setPending(action)
    setError(null)

    try {
      const result = await ctx.rest(`/servicios/${entry.name}/${action}`, {
        method: 'POST',
        timeoutMs: ACTION_TIMEOUT_MS
      })

      if (!result?.ok) {
        setError(errorText(result?.error))
      }
    } catch (failure) {
      setError(errorText(restErrorCode(failure)))
    } finally {
      setPending(null)
      onChanged()
    }
  }

  // The guided skill is activated in the active agent first (it is not in any
  // template), so the new chat — a new conversation — sees it by its id.
  const install = async () => {
    setError(null)

    if (!isValidSkillId(entry.skill)) {
      setError(errorText('activation_failed'))

      return
    }

    try {
      const result = await ctx.rest(`${skillsPath(activeProfile())}/${entry.skill}`, { method: 'POST' })

      if (!result?.ok) {
        setError(errorText('activation_failed'))

        return
      }
    } catch (failure) {
      setError(errorText(restStatus(failure) === null ? 'unreachable' : 'activation_failed'))

      return
    }

    await handOffToAgent(ctx, installRequest(entry))
  }

  const buttons = view.actions.map(action => {
    if (action === 'install') {
      return jsx(
        Button,
        { onClick: () => void install(), size: 'sm', variant: 'default', children: 'Instalar con Janitor' },
        action
      )
    }

    return jsx(
      Button,
      {
        disabled: pending !== null,
        loading: pending === action,
        onClick: () => void run(action),
        size: 'sm',
        variant: action === 'start' ? 'default' : 'secondary',
        children: action === 'start' ? 'Iniciar' : 'Detener'
      },
      action
    )
  })

  const containers = entry.containers.length
    ? 'Contenedores: ' + entry.containers.map(c => `${c.name} (${containerStateLabel(c.state)})`).join(', ')
    : null

  return jsxs('section', {
    style: S.row,
    'aria-label': entry.label,
    children: [
      jsxs('div', {
        style: S.head,
        children: [
          jsx('span', { style: S.name, children: entry.label }),
          jsx(Badge, { variant: view.variant, children: view.label })
        ]
      }),
      jsx('p', { style: S.text, children: entry.description }),
      entry.note ? jsx('p', { style: S.note, children: entry.note }) : null,
      entry.url ? jsx('p', { style: S.meta, children: `Dirección: ${entry.url}` }) : null,
      containers ? jsx('p', { style: S.meta, children: containers }) : null,
      view.hint ? jsx('p', { style: S.note, children: view.hint }) : null,
      pending ? jsx('p', { role: 'status', style: S.meta, children: pendingText(pending) }) : null,
      error ? jsx('p', { role: 'alert', style: S.error, children: error }) : null,
      jsxs('div', {
        style: S.actions,
        children: [
          ...buttons,
          view.openable && isOpenableUrl(entry.url)
            ? jsx(
                Button,
                { onClick: () => void ctx.os.openExternal(entry.url), size: 'sm', variant: 'ghost', children: 'Abrir' },
                'open'
              )
            : null
        ]
      })
    ]
  })
}

function makeServiciosPage(ctx) {
  return function ServiciosPage() {
    const queryClient = useQueryClient()

    const query = useQuery({
      queryKey: QUERY_KEY,
      queryFn: () => ctx.rest('/servicios', { timeoutMs: LIST_TIMEOUT_MS }),
      refetchInterval: REFRESH_MS,
      refetchIntervalInBackground: false
    })

    const refresh = () => void queryClient.invalidateQueries({ queryKey: QUERY_KEY })
    const payload = query.data
    const entries = entriesFrom(payload)

    let body

    if (query.isPending) {
      body = jsx('p', { style: S.help, children: 'Leyendo el estado de los servicios…' })
    } else if (query.isError && !payload) {
      body = jsx(ErrorState, {
        title: 'No se pudo leer el estado de los servicios',
        description:
          'El motor de Janitor no respondió. Si acabas de actualizar, reinicia la app; si sigue igual, abre ' +
          '«janitor» una vez en la terminal para reinstalar esta pantalla.',
        children: jsx(Button, { onClick: refresh, size: 'sm', variant: 'secondary', children: 'Reintentar' })
      })
    } else {
      body = jsx('div', {
        style: S.list,
        children: entries.map(entry => jsx(ServiceRow, { ctx, entry, onChanged: refresh }, entry.key))
      })
    }

    return jsx('div', {
      style: S.scroll,
      children: jsxs('div', {
        style: S.page,
        children: [
          jsx('h1', { style: S.title, children: 'Servicios' }),
          jsx('p', {
            style: S.lead,
            children:
              'Aplicativos opcionales de Janitor. Janitor los instala contigo en el chat; aquí ves su estado y los ' +
              'inicias o detienes.'
          }),
          jsxs('div', {
            style: S.banner,
            role: 'status',
            children: [
              jsx('span', { children: 'Los aplicativos opcionales necesitan Docker.' }),
              payload ? jsx('span', { children: dockerLine(payload.docker) }) : null
            ]
          }),
          body,
          jsx('p', {
            style: S.help,
            children:
              'Para desinstalar un aplicativo usa la terminal: janitor services uninstall <nombre>. ' +
              'Se borran los contenedores y se conservan tus datos.'
          })
        ]
      })
    })
  }
}

// --- Skills (F4-04) ----------------------------------------------------------

const SKILLS_QUERY = ['plugin:janitor', 'skills']
const AGENTS_QUERY = ['plugin:janitor', 'agentes']

function ProfileSelect({ profiles, value, onChange, locked, lockedText = 'Guarda o descarta los cambios antes de cambiar de agente.' }) {
  return jsxs('label', {
    style: S.field,
    children: [
      jsx('span', { style: S.label, children: 'Agente' }),
      jsx('select', {
        'aria-label': 'Agente',
        disabled: locked,
        onChange: event => onChange(event.target.value),
        style: S.select,
        value,
        children: profiles.map(p => jsx('option', { value: p.nombre, children: p.etiqueta ?? profileLabel(p) }, p.nombre))
      }),
      locked && lockedText ? jsx('span', { style: S.meta, children: lockedText }) : null
    ]
  })
}

function SkillRow({ skill, onToggle, disabled }) {
  return jsxs('div', {
    style: S.skill,
    children: [
      jsxs('div', {
        style: S.skillText,
        children: [
          jsx('span', { style: S.name, children: skill.label }),
          jsx('p', { style: S.text, children: skill.description }),
          skill.note ? jsx('p', { style: S.meta, children: skill.note }) : null
        ]
      }),
      jsx(Switch, {
        'aria-label': skill.label,
        checked: skill.on,
        disabled: disabled || skill.locked,
        onCheckedChange: on => onToggle(skill.id, on === true)
      })
    ]
  })
}

function makeSkillsPage(ctx) {
  return function SkillsPage() {
    const queryClient = useQueryClient()
    const appProfile = useValue(host.state.profile)
    const [chosenProfile, setChosenProfile] = useState(null)
    const [draft, setDraft] = useState(null) // { profile, ids } while there are unsaved changes
    const [saving, setSaving] = useState(false)
    const [status, setStatus] = useState(null) // { kind: 'ok' | 'error', text }
    const profile = chosenProfile ?? (isValidProfileName(appProfile) ? appProfile : MAIN_PROFILE)

    const query = useQuery({
      queryKey: [...SKILLS_QUERY, profile],
      queryFn: () => ctx.rest(skillsPath(profile)),
      retry: false
    })

    const payload = query.data
    const saved = Array.isArray(payload?.activas) ? payload.activas : []
    const selection = draft && draft.profile === profile ? draft.ids : saved
    const dirty = !sameSelection(selection, saved)
    const profiles = Array.isArray(payload?.perfiles) ? payload.perfiles : [{ nombre: profile, principal: profile === MAIN_PROFILE }]

    const pickProfile = name => {
      setDraft(null)
      setStatus(null)
      setChosenProfile(name)
    }

    const toggle = (id, on) => {
      setStatus(null)
      setDraft({ profile, ids: toggleSkill(selection, id, on) })
    }

    const save = async () => {
      setSaving(true)
      setStatus(null)

      try {
        const result = await ctx.rest(skillsPath(profile), { method: 'PUT', body: { skills: selection } })
        queryClient.setQueryData([...SKILLS_QUERY, profile], result)
        setDraft(null)
        setStatus({
          kind: 'ok',
          text: 'Guardado. Se aplica en la próxima conversación de este agente; la que tengas abierta sigue igual.'
        })
      } catch (failure) {
        setStatus({ kind: 'error', text: skillsErrorText(failure) })
      } finally {
        setSaving(false)
      }
    }

    let body

    if (query.isPending) {
      body = jsx('p', { style: S.help, children: 'Leyendo las skills de este agente…' })
    } else if (query.isError) {
      body = jsx(ErrorState, {
        title: 'No se pudieron leer las skills',
        description: skillsErrorText(query.error),
        children: jsx(Button, {
          onClick: () => {
            setChosenProfile(MAIN_PROFILE)
            void queryClient.invalidateQueries({ queryKey: SKILLS_QUERY })
          },
          size: 'sm',
          variant: 'secondary',
          children: 'Volver al principal'
        })
      })
    } else {
      const groups = skillGroups(payload, selection)
      const legacy = payload?.gestionado === false
      const outside = Array.isArray(payload?.fuera_del_catalogo) ? payload.fuera_del_catalogo : []

      body = jsxs('div', {
        style: S.list,
        children: [
          legacy
            ? jsx('p', {
                style: S.note,
                children:
                  'Este agente todavía no usa el catálogo. Al guardar, verá solo las skills que marques aquí.'
              })
            : null,
          outside.length
            ? jsx('p', {
                style: S.note,
                children: `Tiene skills que ya no están en el catálogo y se quitarán al guardar: ${outside.join(', ')}.`
              })
            : null,
          ...groups.flatMap(group => [
            jsx('h2', { style: S.group, children: group.label }, `${group.id}-title`),
            ...group.skills.map(skill => jsx(SkillRow, { disabled: saving, onToggle: toggle, skill }, skill.id))
          ]),
          jsxs('div', {
            style: S.sticky,
            children: [
              jsx(Button, {
                disabled: !dirty || saving,
                loading: saving,
                onClick: () => void save(),
                size: 'sm',
                variant: 'default',
                children: 'Guardar'
              }),
              jsx(Button, {
                disabled: !dirty || saving,
                onClick: () => {
                  setDraft(null)
                  setStatus(null)
                },
                size: 'sm',
                variant: 'ghost',
                children: 'Descartar cambios'
              }),
              dirty ? jsx('span', { style: S.meta, children: 'Cambios sin guardar.' }) : null,
              status
                ? jsx('p', {
                    role: status.kind === 'error' ? 'alert' : 'status',
                    style: status.kind === 'error' ? S.error : S.ok,
                    children: status.text
                  })
                : null
            ]
          })
        ]
      })
    }

    return jsx('div', {
      style: S.scroll,
      children: jsxs('div', {
        style: S.page,
        children: [
          jsx('h1', { style: S.title, children: 'Skills' }),
          jsx('p', {
            style: S.lead,
            children:
              'Qué sabe hacer cada agente. Solo aparecen las skills del catálogo de Janitor: lo que no marques aquí, ' +
              'ese agente no lo ve. Los cambios se aplican en la próxima conversación; la que tienes abierta no se toca.'
          }),
          jsx(ProfileSelect, { locked: dirty || saving, onChange: pickProfile, profiles, value: profile }),
          body
        ]
      })
    })
  }
}

// --- Agentes (F4-05) ---------------------------------------------------------

function TemplateCard({ ctx, template, existing, onCreated }) {
  const [name, setName] = useState(template.id)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(null)
  const [created, setCreated] = useState(null)
  const skills = (Array.isArray(template.skills) ? template.skills : []).map(id => skillInfo(id).label)

  const create = async () => {
    const problem = newAgentNameError(name, existing)
    setCreated(null)

    if (problem) {
      setError(agentErrorText(problem))

      return
    }

    setPending(true)
    setError(null)

    try {
      const result = await ctx.rest('/agentes', {
        method: 'POST',
        body: { plantilla: template.id, nombre: name },
        timeoutMs: 150_000
      })

      if (result?.ok) {
        setCreated(result.agente)
        onCreated()
      } else {
        setError(agentErrorText(result?.error))
      }
    } catch {
      setError(agentErrorText('unreachable'))
    } finally {
      setPending(false)
    }
  }

  return jsxs('section', {
    style: S.row,
    'aria-label': template.nombre,
    children: [
      jsx('span', { style: S.name, children: template.nombre }),
      jsx('p', { style: S.text, children: template.descripcion }),
      skills.length ? jsx('p', { style: S.meta, children: `Skills: ${skills.join(', ')}.` }) : null,
      jsxs('div', {
        style: S.actions,
        children: [
          jsx('span', { style: S.label, children: 'Nombre' }),
          jsx(Input, {
            'aria-label': `Nombre del agente ${template.nombre}`,
            disabled: pending,
            onChange: event => {
              setName(event.target.value)
              setError(null)
            },
            style: S.input,
            value: name
          }),
          jsx(Button, {
            disabled: pending,
            loading: pending,
            onClick: () => void create(),
            size: 'sm',
            variant: 'default',
            children: 'Crear'
          })
        ]
      }),
      pending ? jsx('p', { role: 'status', style: S.meta, children: 'Creando el agente…' }) : null,
      error ? jsx('p', { role: 'alert', style: S.error, children: error }) : null,
      created
        ? jsxs('div', {
            style: S.actions,
            children: [
              jsx('p', { role: 'status', style: S.ok, children: createdText(created) }),
              jsx(Button, {
                onClick: () => host.newChat(created.nombre),
                size: 'sm',
                variant: 'secondary',
                children: 'Abrir un chat con él'
              })
            ]
          })
        : null
    ]
  })
}

function makeAgentsPage(ctx) {
  return function AgentsPage() {
    const queryClient = useQueryClient()

    const query = useQuery({
      queryKey: AGENTS_QUERY,
      queryFn: () => ctx.rest('/agentes'),
      retry: false
    })

    const refresh = () => {
      void queryClient.invalidateQueries({ queryKey: AGENTS_QUERY })
      void queryClient.invalidateQueries({ queryKey: SKILLS_QUERY })
    }

    const payload = query.data
    const templates = Array.isArray(payload?.plantillas) ? payload.plantillas : []
    const profiles = Array.isArray(payload?.perfiles) ? payload.perfiles : []
    const existing = profiles.map(p => p.nombre)

    let body

    if (query.isPending) {
      body = jsx('p', { style: S.help, children: 'Leyendo plantillas y agentes…' })
    } else if (query.isError && !payload) {
      body = jsx(ErrorState, {
        title: 'No se pudieron leer los agentes',
        description: agentErrorText('unreachable'),
        children: jsx(Button, { onClick: refresh, size: 'sm', variant: 'secondary', children: 'Reintentar' })
      })
    } else {
      body = jsxs('div', {
        style: S.list,
        children: [
          jsx('h2', { style: S.group, children: 'Plantillas' }),
          ...templates.map(template =>
            jsx(TemplateCard, { ctx, existing, onCreated: refresh, template }, template.id)
          ),
          jsx('h2', { style: S.group, children: 'Agentes que ya tienes' }),
          ...profiles.map(p =>
            jsxs(
              'div',
              {
                style: S.skill,
                children: [
                  jsx('span', { style: { ...S.name, flex: 1 }, children: profileLabel(p) }),
                  typeof p.skills === 'number'
                    ? jsx('span', { style: S.meta, children: `${p.skills} skills` })
                    : jsx('span', { style: S.meta, children: 'sin catálogo' })
                ]
              },
              p.nombre
            )
          )
        ]
      })
    }

    return jsx('div', {
      style: S.scroll,
      children: jsxs('div', {
        style: S.page,
        children: [
          jsx('h1', { style: S.title, children: 'Plantillas' }),
          jsx('p', {
            style: S.lead,
            children:
              'Especialistas creados desde una plantilla. Cada uno nace con la personalidad de Janitor, su rol, ' +
              'sus skills y la memoria vacía: no comparte memoria con el principal, que es quien te conoce.'
          }),
          body,
          jsx('p', {
            style: S.help,
            children:
              'Sus skills se cambian en la pantalla Skills. Esta pantalla no borra agentes: eso se hace desde los ' +
              'perfiles de la app, a propósito.'
          })
        ]
      })
    })
  }
}

// --- Proyectos (F8-06) ---------------------------------------------------------

export const PROJECTS_PANE_ID = 'proyectos'
/** The list of projects as a page: the redesign's navigation only (see `projectsPlacement`). */
export const PROJECTS_PATH = '/proyectos'

// --- Classic shell or the v1.0 redesign ---------------------------------------
//
// Hermes v1.0 ships two shells. The classic one stacks plugin panes into the sessions zone as
// tabs (SESIONES | BOTS | PROYECTOS). The redesign ("portal", the default) draws that zone with
// no tab strip (apps/desktop/src/app/redesign/portal-conversation-header.tsx: zoneKind
// 'sessions'), so a docked tab there can never be reached; its navigation rail lists every
// `sidebar.nav` row instead. Upstream does the same move for its own Bots pane
// (app/contrib/bots-pane-shell.ts). Proyectos follows: a tab in classic, a page with its rail
// row in the redesign, never both, so there is one «Proyectos» on screen either way.

/** The app mirrors the shell it renders onto `<html data-shell="portal">` before its first render
 *  (apps/desktop/src/store/shell-variant.ts); classic leaves it unset. */
export function isPortalShell(doc = globalThis.document) {
  return doc?.documentElement?.getAttribute?.('data-shell') === 'portal'
}

/** The shell as a minimal atom (`get`, `listen`, `value`: what `useValue` reads) that follows a
 *  switch made in Settings without a reload. Without a DOM (tests) it keeps its first answer. */
export function shellAtom(onDispose, doc = globalThis.document, Observer = globalThis.MutationObserver) {
  const listeners = new Set()
  const atom = {
    value: isPortalShell(doc),
    get: () => atom.value,
    listen: fn => (listeners.add(fn), () => listeners.delete(fn))
  }
  atom.subscribe = fn => (fn(atom.value), atom.listen(fn))

  if (doc?.documentElement && typeof Observer === 'function') {
    const observer = new Observer(() => {
      const next = isPortalShell(doc)

      if (next !== atom.value) {
        atom.value = next
        ;[...listeners].forEach(fn => fn(next))
      }
    })

    observer.observe(doc.documentElement, { attributeFilter: ['data-shell'], attributes: true })
    onDispose?.(() => observer.disconnect())
  }

  return atom
}

/** The contributions that place «Proyectos» for one shell. */
export function projectsPlacement(portal, { pane, page }) {
  return portal
    ? [
        { id: 'proyectos-list-page', area: ROUTES_AREA, data: { path: PROJECTS_PATH }, render: page },
        {
          id: 'proyectos-nav',
          area: SIDEBAR_NAV_AREA,
          order: 59,
          data: { codicon: 'project', label: 'Proyectos', path: PROJECTS_PATH }
        }
      ]
    : [
        {
          id: PROJECTS_PANE_ID,
          area: PANES_AREA,
          title: 'Proyectos',
          data: {
            placement: 'left',
            width: '260px',
            collapsible: true,
            hideOnly: true,
            tabTitle: () => 'Proyectos',
            tabTitleText: () => 'Proyectos',
            dock: { pane: 'sessions', pos: 'center', enforce: true }
          },
          render: pane
        }
      ]
}
export const PROJECTS_REFRESH_MS = 15_000
const PROJECTS_QUERY = ['plugin:janitor', 'proyectos']
const CONNECTION_QUERY = ['plugin:janitor', 'conexion']

/** Messages the web server writes by itself (a route an older engine lacks, a
 *  gate): English, and nothing the user can act on. */
const SERVER_OWN_DETAIL = /^(not found|method not allowed|unauthorized|forbidden|internal server error|no such api endpoint|plugin\b)/i

/** Since Hermes v1.0 `ctx.rest` goes to the backend of the focused chat's agent, which serves the
 *  plugin only if that agent's `plugins.enabled` lists it (hermes_cli/web_server_dashboard.py,
 *  `_hosted_plugin_for_request`). An agent created outside Janitor's templates may lack it. */
const NOT_ENABLED_DETAIL = /^plugin '?janitor'? is not enabled in this profile/i

export const NOT_ENABLED_TEXT =
  'El agente del chat que tienes delante no tiene activado el complemento de Janitor, así que esta pantalla no ' +
  'puede usarlo. Abre un chat del agente principal y vuelve, o añade «janitor» a plugins.enabled en la ' +
  'configuración de ese agente.'

/** The Janitor backend's own message for a failed REST call (`409: {"detail":"…"}`), or ''.
 *  It writes them in Spanish; anything else is not shown, except the one engine refusal the user
 *  can fix, said in Spanish. */
export function restDetail(error) {
  const text = restMessage(error)
  const start = text.indexOf('{')

  if (restStatus(error) === null || start < 0) {
    return ''
  }

  try {
    const detail = JSON.parse(text.slice(start))?.detail

    if (typeof detail === 'string' && NOT_ENABLED_DETAIL.test(detail.trim())) {
      return NOT_ENABLED_TEXT
    }

    return typeof detail === 'string' && !SERVER_OWN_DETAIL.test(detail.trim()) ? detail : ''
  } catch {
    return ''
  }
}

/** The connection `ctx.rest` goes through, resolved the way the app resolves it
 *  (apps/desktop/src/api/plugins.ts `activeConnection`): a registered connection
 *  by its id, else the profile's own backend. Null without the desktop bridge. */
export async function resolveActiveConnection(bridge, connectionId, profile) {
  if (!bridge) {
    return null
  }

  if (connectionId && connectionId !== 'local' && typeof bridge.getConnectionFor === 'function') {
    return (await bridge.getConnectionFor({ connectionId, profile })) ?? null
  }

  return typeof bridge.getConnection === 'function' ? ((await bridge.getConnection(profile)) ?? null) : null
}

/** No focused owner (an older desktop without `host.state.focusedSessionOwner`): an atom that stays null. */
const NO_OWNER = { get: () => null, listen: () => () => {}, subscribe: () => () => {}, value: null }

/** The (connection, profile) `ctx.rest` goes to. Since Hermes v1.0 that is the focused chat's owner
 *  (apps/desktop/src/api/plugins.ts `pluginRequestScope`), which can live on another connection than
 *  the window's own; without an owner, the window's connection and the app's profile. */
export function restRoute(owner, connectionId, profile) {
  return owner?.connectionId
    ? { connectionId: owner.connectionId, profile: owner.profile || profile || null }
    : { connectionId: connectionId ?? null, profile: profile || null }
}

/** `restRoute` for a component, and the connection query for it (one key per route). */
function useRestConnection() {
  const route = restRoute(
    useValue(host.state.focusedSessionOwner ?? NO_OWNER),
    useValue(host.state.connectionId),
    useValue(host.state.profile)
  )

  return useQuery({
    queryKey: [...CONNECTION_QUERY, route.connectionId ?? '', route.profile ?? ''],
    queryFn: () => resolveActiveConnection(globalThis.hermesDesktop, route.connectionId, route.profile || undefined),
    retry: false,
    staleTime: 60_000
  })
}

/** A resolved connection is remote when the backend runs on another machine. */
export function isRemoteConnection(connection) {
  return connection?.mode === 'remote'
}

const SITUACIONES = {
  adoptado: { label: 'Adoptado', variant: 'success' },
  por_revisar: { label: 'Por revisar', variant: 'warn' },
  sin_adoptar: { label: 'Sin adoptar', variant: 'outline' }
}

export function situacionView(situacion) {
  return SITUACIONES[situacion] ?? SITUACIONES.sin_adoptar
}

export function sessionsText(count) {
  if (!Number.isInteger(count) || count <= 0) {
    return 'sin sesiones'
  }

  return count === 1 ? '1 sesión' : `${count} sesiones`
}

/** "hace 3 h" for a timestamp in seconds; '' when there is none. */
export function relativeTime(timestamp, nowSeconds) {
  if (typeof timestamp !== 'number' || !Number.isFinite(timestamp) || timestamp <= 0) {
    return ''
  }

  const seconds = Math.max(0, nowSeconds - timestamp)

  if (seconds < 90) {
    return 'ahora'
  }

  const steps = [
    [3600, 60, 'min'],
    [86_400, 3600, 'h'],
    [86_400 * 30, 86_400, 'd'],
    [86_400 * 365, 86_400 * 30, 'mes', 'meses'],
    [Infinity, 86_400 * 365, 'año', 'años']
  ]
  const [, unit, one, many] = steps.find(([limit]) => seconds < limit)
  const amount = Math.max(1, Math.floor(seconds / unit))

  return `hace ${amount} ${amount > 1 && many ? many : one}`
}

/** The card's title wins over the folder name; the folder name is always shown too. */
export function projectTitle(project) {
  return typeof project?.titulo === 'string' && project.titulo.trim() ? project.titulo.trim() : String(project?.nombre ?? '')
}

/** One line under the name: branch, sessions, last activity. */
export function projectMeta(project, nowSeconds) {
  const parts = []
  const git = project?.git

  if (git) {
    parts.push(git.rama || (git.commit ? `commit ${git.commit}` : 'repositorio'))
  }

  parts.push(sessionsText(project?.sesiones))

  const when = relativeTime(project?.ultima_actividad, nowSeconds)

  if (when) {
    parts.push(when)
  }

  return parts.join(' · ')
}

/** Which of the tab's screens applies. */
export function projectsPaneState({ connection, remote, pending, failed, payload }) {
  // Until the connection is known nothing is asked of the backend: a remote one
  // must never be asked about this computer's folders.
  if (connection === 'pendiente') {
    return 'cargando'
  }

  if (connection === 'fallida') {
    return 'error'
  }

  if (remote) {
    return 'remoto'
  }

  if (!payload) {
    return failed ? 'error' : pending ? 'cargando' : 'error'
  }

  if (!payload.carpeta) {
    return 'sin_carpeta'
  }

  if (payload.error) {
    return 'carpeta_perdida'
  }

  return Array.isArray(payload.proyectos) && payload.proyectos.length > 0 ? 'lista' : 'vacia'
}

/** What the list could not show, in Spanish: the backend's notices plus the skipped folders. */
export function projectsNotices(payload) {
  const notices = Array.isArray(payload?.avisos) ? payload.avisos.filter(a => typeof a === 'string') : []
  const skipped = Array.isArray(payload?.omitidos) ? payload.omitidos : []
  const orphans = Array.isArray(payload?.huerfanas) ? payload.huerfanas.length : 0

  if (skipped.length > 0) {
    const names = skipped.map(o => `${o.nombre} (${o.motivo})`).join(', ')

    notices.push(`${skipped.length === 1 ? 'Una carpeta no se muestra' : `${skipped.length} carpetas no se muestran`}: ${names}.`)
  }

  if (orphans > 0) {
    notices.push(
      orphans === 1
        ? 'Hay un proyecto adoptado que ya no está en esta carpeta.'
        : `Hay ${orphans} proyectos adoptados que ya no están en esta carpeta.`
    )
  }

  return notices
}

// --- Nuevo proyecto (F8-14) --------------------------------------------------

/** The skill that creates a project inside the projects folder, with its card. */
export const PROJECT_CREATE_SKILL = 'janitor-project-create'

/** The request «Nuevo proyecto» leaves in a new chat, like «Instalar con Janitor» of
 *  Servicios: it names the skill and carries no path or name; the skill asks the engine
 *  for the projects folder and the user for everything else, and shows its plan first. */
export function newProjectRequest() {
  return (
    `Quiero crear un proyecto nuevo en mi carpeta de proyectos. Usa la skill ${PROJECT_CREATE_SKILL}: ` +
    'pregúntame lo que falte, enséñame el plan completo, ficha incluida, y pídeme confirmación antes de ' +
    'crear nada. No lo adoptes: eso lo decido yo después de leer la ficha.'
  )
}

/** Whether an agent can use the create skill, from its skills screen payload
 *  (GET /perfiles/{perfil}/skills): 'disponible', 'otra_plataforma' or 'no_disponible'. */
export function projectCreateAvailability(payload) {
  const groups = Array.isArray(payload?.propositos) ? payload.propositos : []
  const row = groups
    .flatMap(group => (Array.isArray(group?.skills) ? group.skills : []))
    .find(skill => skill?.id === PROJECT_CREATE_SKILL)

  if (!row) {
    return 'no_disponible'
  }

  if (row.otra_plataforma) {
    return 'otra_plataforma'
  }

  return row.disponible ? 'disponible' : 'no_disponible'
}

const NEW_PROJECT_ERRORS = {
  otra_plataforma: 'Crear proyectos con Janitor solo funciona en Linux por ahora. Crea la carpeta a mano dentro de la carpeta de proyectos.',
  no_disponible: 'La skill para crear proyectos no está en esta instalación de Janitor. Reinstala la app o actualízala.',
  activation_failed: 'No se pudo activar la skill para crear proyectos en este agente. Revisa la pantalla Skills.',
  unreachable: 'No se pudo contactar con el motor de Janitor.'
}

export function newProjectErrorText(code) {
  return NEW_PROJECT_ERRORS[code] ?? NEW_PROJECT_ERRORS.unreachable
}

/** «Nuevo proyecto»: the same hand-off as «Instalar con Janitor» of Servicios. The skill
 *  is activated in the app's active agent first (only the Creador de proyectos template
 *  carries it), so the new chat — a new conversation — sees it; then the request waits
 *  in that chat's composer for the user to send. Returns an error code, or null. */
export async function startNewProject(ctx, profile) {
  const path = skillsPath(isValidProfileName(profile) ? profile : MAIN_PROFILE)

  try {
    const availability = projectCreateAvailability(await ctx.rest(path))

    if (availability !== 'disponible') {
      return availability
    }

    const result = await ctx.rest(`${path}/${PROJECT_CREATE_SKILL}`, { method: 'POST' })

    if (!result?.ok) {
      return 'activation_failed'
    }
  } catch (failure) {
    return restStatus(failure) === null ? 'unreachable' : 'activation_failed'
  }

  await handOffToAgent(ctx, newProjectRequest())

  return null
}

const P = {
  pane: { boxSizing: 'border-box', display: 'flex', flexDirection: 'column', gap: '10px', padding: '10px 12px 16px' },
  folder: { color: 'var(--ui-text-tertiary)', fontSize: '0.6875rem', lineHeight: 1.4, margin: 0, wordBreak: 'break-all' },
  project: {
    borderBottom: '1px solid var(--ui-stroke-tertiary)',
    cursor: 'pointer',
    display: 'flex',
    flexDirection: 'column',
    gap: '3px',
    padding: '8px 0'
  },
  projectHead: { alignItems: 'center', display: 'flex', gap: '6px', justifyContent: 'space-between' },
  projectName: {
    color: 'var(--ui-text-primary)',
    fontSize: '0.8125rem',
    fontWeight: 600,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap'
  }
}

function ProjectRow({ project, now, onOpen }) {
  const view = situacionView(project.situacion)
  const title = projectTitle(project)

  return jsxs('div', {
    'aria-label': `Abrir el proyecto ${title}`,
    onClick: () => onOpen(project.nombre),
    onKeyDown: event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        onOpen(project.nombre)
      }
    },
    role: 'button',
    style: P.project,
    tabIndex: 0,
    children: [
      jsxs('div', {
        style: P.projectHead,
        children: [
          jsx('span', { style: P.projectName, title: project.ruta, children: title }),
          jsx(Badge, { variant: view.variant, children: view.label })
        ]
      }),
      title !== project.nombre ? jsx('p', { style: S.meta, children: project.nombre }) : null,
      project.descripcion ? jsx('p', { style: S.meta, children: project.descripcion }) : null,
      jsx('p', { style: S.meta, children: projectMeta(project, now) })
    ]
  })
}

const ALWAYS_VISIBLE = { get: () => true, listen: () => () => {}, subscribe: () => () => {}, value: true }

/** The list of projects: the tab next to Sesiones in the classic shell, or (`page`) the page the
 *  redesign's navigation opens, where the sessions zone shows no tabs. */
function makeProyectosPane(ctx, { page = false } = {}) {
  // A page is on screen while mounted. Older desktops have no paneVisibility: an always-visible
  // stand-in keeps the hook order.
  const VISIBLE =
    !page && typeof host.paneVisibility === 'function'
      ? host.paneVisibility(`${PLUGIN_ID}:${PROJECTS_PANE_ID}`)
      : ALWAYS_VISIBLE

  return function ProyectosPane() {
    const queryClient = useQueryClient()
    // The tab stays mounted while another one is in front: only refresh the list on screen.
    const visible = useValue(VISIBLE)
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState('')

    const connection = useRestConnection()
    const remote = isRemoteConnection(connection.data)

    const query = useQuery({
      queryKey: PROJECTS_QUERY,
      queryFn: () => ctx.rest('/proyectos', { timeoutMs: LIST_TIMEOUT_MS }),
      enabled: connection.isSuccess === true && !remote,
      refetchInterval: visible ? PROJECTS_REFRESH_MS : false,
      refetchIntervalInBackground: false,
      retry: false
    })

    const refresh = () => void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY })
    const payload = query.data

    const openProject = name => {
      selectProject(queryClient, name)
      host.navigate(PROJECT_PATH)
    }

    const chooseFolder = async () => {
      setError('')
      const picked = await ctx.os.pickOpenPath({ directories: true, title: 'Elige la carpeta de proyectos' })

      if (!picked) {
        return
      }

      setBusy(true)

      try {
        // A refresh already in flight would come back with the old folder and overwrite the new one.
        await queryClient.cancelQueries({ queryKey: PROJECTS_QUERY })
        const result = await ctx.rest('/proyectos/carpeta', { method: 'PUT', body: { carpeta: picked } })

        queryClient.setQueryData(PROJECTS_QUERY, result)
      } catch (failure) {
        setError(restDetail(failure) || 'No se pudo guardar la carpeta: el motor de Janitor no respondió.')
      } finally {
        setBusy(false)
      }
    }

    const chooser = label =>
      jsx(Button, { disabled: busy, onClick: () => void chooseFolder(), size: 'sm', variant: 'secondary', children: label })

    // Only with a folder that is there: without one the tab asks for it first, and the
    // skill would refuse a folder that is gone.
    const newProject = async () => {
      setError('')
      setBusy(true)

      try {
        const code = await startNewProject(ctx, activeProfile())

        if (code) {
          setError(newProjectErrorText(code))
        }
      } finally {
        setBusy(false)
      }
    }

    const creator = () =>
      jsx(Button, { disabled: busy, onClick: () => void newProject(), size: 'sm', variant: 'default', children: 'Nuevo proyecto' })

    const state = projectsPaneState({
      connection: connection.isError ? 'fallida' : connection.isSuccess ? 'lista' : 'pendiente',
      remote,
      pending: query.isPending,
      failed: query.isError,
      payload
    })
    const now = Date.now() / 1000
    let body

    if (state === 'remoto') {
      body = jsx('p', {
        style: S.note,
        children:
          'Proyectos solo funciona cuando Janitor corre en este mismo equipo. Ahora la app está conectada a un ' +
          'Janitor de otra máquina, que no puede ver tus carpetas.'
      })
    } else if (state === 'cargando') {
      body = jsx('p', { style: S.help, children: 'Leyendo la carpeta de proyectos…' })
    } else if (state === 'error') {
      body = jsxs('div', {
        style: S.list,
        children: [
          jsx('p', {
            style: S.error,
            children:
              restDetail(query.error) ||
              'No se pudieron leer los proyectos: el motor de Janitor no respondió. Si acabas de actualizar, reinicia la app.'
          }),
          jsx('div', {
            style: S.actions,
            children: jsx(Button, { onClick: refresh, size: 'sm', variant: 'secondary', children: 'Reintentar' })
          })
        ]
      })
    } else if (state === 'sin_carpeta') {
      body = jsxs('div', {
        style: S.list,
        children: [
          jsx('p', {
            style: S.text,
            children:
              'Elige la carpeta donde guardas tus proyectos. Cada carpeta que haya dentro será un proyecto, sea o no ' +
              'un repositorio.'
          }),
          jsx('div', { style: S.actions, children: chooser('Elegir carpeta…') })
        ]
      })
    } else {
      const notices = projectsNotices(payload)

      body = jsxs('div', {
        style: S.list,
        children: [
          jsx('p', { style: P.folder, title: payload.carpeta, children: payload.carpeta }),
          jsxs('div', {
            style: S.actions,
            children: [chooser('Cambiar carpeta…'), state === 'carpeta_perdida' ? null : creator()]
          }),
          state === 'carpeta_perdida' ? jsx('p', { style: S.error, children: payload.error }) : null,
          state === 'vacia'
            ? jsx('p', { style: S.help, children: 'Esta carpeta no tiene ninguna subcarpeta que mostrar.' })
            : null,
          ...notices.map((notice, index) => jsx('p', { style: S.note, children: notice }, `aviso:${index}`)),
          ...(state === 'lista'
            ? payload.proyectos.map(p => jsx(ProjectRow, { now, onOpen: openProject, project: p }, `proyecto:${p.nombre}`))
            : [])
        ]
      })
    }

    const failure = error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null

    return jsx('div', {
      style: S.scroll,
      children: page
        ? jsxs('div', { style: S.page, children: [jsx('h1', { style: S.title, children: 'Proyectos' }), body, failure] })
        : jsxs('div', { style: P.pane, children: [body, failure] })
    })
  }
}

// --- Un proyecto (F8-07) -----------------------------------------------------

export const PROJECT_PATH = '/proyecto'
const SELECTED_QUERY = ['plugin:janitor', 'proyecto-elegido']
const projectQuery = name => ['plugin:janitor', 'proyecto', name]
const projectSessionsQuery = name => ['plugin:janitor', 'proyecto-sesiones', name]

// Contributed routes carry no parameters: the page shows the project picked in the tab.
let selectedProject = null

function selectProject(queryClient, name) {
  selectedProject = name
  queryClient.setQueryData(SELECTED_QUERY, name)
}

export function projectPath(name, rest = '') {
  return `/proyectos/${encodeURIComponent(name)}${rest}`
}

/** Chats are only opened from the tab in an adopted project whose card is the accepted one. */
export function canOpenChat(situacion) {
  return situacion === 'adoptado'
}

export function sizeText(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) {
    return ''
  }

  return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1).replace('.', ',')} KB`
}

/** One line per instruction file the engine may load, with what the user must know about it. */
export function instructionLine(file) {
  const notes = []

  if (file.heredado) {
    notes.push('llega de una carpeta de encima del proyecto')
  }

  if (file.apunta_fuera) {
    notes.push('es un enlace a un archivo de fuera del proyecto')
  }

  if (!file.legible) {
    notes.push('no se pudo comprobar su contenido')
  }

  const size = sizeText(file.tamano)

  return [file.heredado ? file.ruta : file.etiqueta, size, ...notes].filter(Boolean).join(' · ')
}

/** What the adoption block says and offers for a project's detail. */
export function adoptionView(detail) {
  const broken = Boolean(detail?.error_ficha)

  if (detail?.situacion === 'adoptado') {
    return {
      text: 'Adoptaste este proyecto: los agentes de su equipo reciben su ficha en las sesiones que abran en él.',
      action: null,
      canRetire: true
    }
  }

  if (detail?.situacion === 'por_revisar') {
    return {
      text: broken
        ? 'La ficha cambió desde que la aceptaste y ahora no se puede usar. Janitor no la aplica hasta que la corrijas y la aceptes.'
        : 'La ficha cambió desde que la aceptaste. Janitor no la aplica hasta que revises lo que dice ahora y la aceptes.',
      action: broken ? null : 'Aceptar la ficha como está ahora',
      canRetire: true
    }
  }

  return {
    text: broken
      ? 'Este proyecto tiene una ficha que no se puede usar. Corrígela antes de adoptarlo.'
      : 'Adoptar significa que aceptas que Janitor use la ficha de este proyecto. Hasta entonces no la aplica ni abre sesiones aquí.',
    action: broken ? null : 'Adoptar este proyecto',
    canRetire: false
  }
}

/** The card to save: the three fields the editor changes, plus what it does not touch. */
export function fichaPayload(current, draft) {
  const merged = { ...(current ?? {}), ...draft }
  const payload = {}

  for (const key of ['nombre', 'descripcion', 'instrucciones', 'obrero']) {
    if (typeof merged[key] === 'string' && merged[key].trim()) {
      payload[key] = merged[key].trim()
    }
  }

  for (const key of ['roles', 'skills']) {
    if (Array.isArray(merged[key]) && merged[key].length > 0) {
      payload[key] = merged[key]
    }
  }

  return payload
}

const TITLE_NAME_MAX = 70

/** A title of its own for each new session: the engine rejects a repeated one and a
 *  long one (100 characters), so the project's name is cut and the time goes to the second. */
export function sessionTitle(title, date) {
  const two = n => String(n).padStart(2, '0')
  const name = String(title ?? '').trim()
  const short = name.length > TITLE_NAME_MAX ? `${name.slice(0, TITLE_NAME_MAX - 1).trimEnd()}…` : name
  const day = `${two(date.getDate())}/${two(date.getMonth() + 1)}`
  const time = `${two(date.getHours())}:${two(date.getMinutes())}:${two(date.getSeconds())}`

  return `${short} · ${day} ${time}`
}

export function sessionLabel(session) {
  return session?.titulo || session?.vista_previa || 'Sesión sin título'
}

/** The agent is ALWAYS named, the main one too: unnamed, the engine uses whichever
 *  agent the app has active, which changes every time a session of another agent is opened. */
export function sessionScope(profile) {
  return { profile: isValidProfileName(profile) ? profile : MAIN_PROFILE }
}

/** What opening a session of an agent that is not the app's active one does (F8-09), said
 *  once on the project page; null when every agent involved is the active one. Opening it
 *  keeps the active agent, but the app widens «Sesiones» to every agent so the session shows. */
export function otherAgentNotice(appProfile, agents, profiles) {
  const active = isValidProfileName(appProfile) ? appProfile : MAIN_PROFILE
  const label = name => profileLabel(profiles.find(p => p.nombre === name) ?? { nombre: name })
  const others = [...new Set(agents.map(name => (isValidProfileName(name) ? name : MAIN_PROFILE)))].filter(
    name => name !== active
  )

  if (others.length === 0) {
    return null
  }

  return (
    `El agente activo de la app es ${label(active)}. Abrir aquí una sesión de ${others.map(label).join(', ')} ` +
    'no lo cambia: la sesión trabaja con su propio agente, y si «Sesiones» mostraba solo un agente pasará a ' +
    'mostrar los de todos para que la veas.'
  )
}

/** Notes the adopted project in the chosen agent's own list of projects (upstream's, the one
 *  its project tool and the status bar read), before a session of that agent opens in it.
 *  The backend reuses what is already there and never deletes or unarchives. '' when noted;
 *  else what the user should know, in Spanish, BEFORE the session opens: once the app moves
 *  to the chat neither this page nor a notification (cleared on opening) would be seen. */
export async function reflectProject(ctx, name, profile) {
  const agent = sessionScope(profile).profile

  try {
    const noted = await ctx.rest(projectPath(name, '/reflejo'), { method: 'POST', body: { agente: agent } })

    return noted?.archivado === true ? archivedNote(agent, noted.id) : ''
  } catch (failure) {
    return (
      `El proyecto no se pudo anotar en la lista de proyectos del agente ` +
      `(${restDetail(failure) || 'el motor no respondió'}): su herramienta de proyectos no lo nombrará.`
    )
  }
}

/** The project was already in the agent's list, archived by the user: it is left archived
 *  (it is the user's), and the agent will not see it by its name until it is restored. */
export function archivedNote(agent, id) {
  const command = `janitor${agent === MAIN_PROFILE ? '' : ` -p ${agent}`} project restore ${isValidProjectId(id) ? id : '<id>'}`

  return (
    'Este proyecto está archivado en la lista de proyectos del agente: mientras siga archivado, el agente no ' +
    `lo verá por su nombre. Desarchívalo si quieres que lo vea (en un terminal: ${command}) y vuelve a pulsar ` +
    '«Nueva sesión en este proyecto».'
  )
}

const PROJECT_ID_RE = /^p_[0-9a-f]{1,32}$/

function isValidProjectId(id) {
  return typeof id === 'string' && PROJECT_ID_RE.test(id)
}

/** A new session in the project's folder with the chosen agent, opened in the chat.
 *  Never reuses the current conversation: another project always starts a new one. */
export async function startProjectSession(detail, profile, date = new Date()) {
  const scoped = sessionScope(profile)
  // cwd_explicit: a deliberate pick, so a named agent's own terminal.cwd does not replace the
  // project folder (tui_gateway/session_workdir.py, Hermes v1.0).
  const created = await host.request('session.create', { cwd: detail.ruta, cwd_explicit: true, ...scoped })

  if (!created?.session_id || !created?.stored_session_id) {
    throw new Error('session.create returned no session')
  }

  // The stored row only exists after a title (or a first message): without it the session
  // would not show in «Sesiones» and opening it would not find it. A taken title is retried
  // with a number; if none sticks the session is opened anyway rather than left behind.
  const title = sessionTitle(detail.ficha?.nombre || detail.nombre, date)
  let titled = false

  for (const suffix of ['', ' (2)', ' (3)', ' (4)']) {
    try {
      await host.request('session.title', { session_id: created.session_id, title: title + suffix, ...scoped })
      titled = true
      break
    } catch (failure) {
      // Only a taken title is worth another try; anything else would fail the same way.
      if (!/\b4022\b|already in use/i.test(String(failure?.message ?? failure))) {
        break
      }
    }
  }

  await host.openSession(created.stored_session_id, scoped)

  return { id: created.stored_session_id, titled }
}

const D = {
  section: { borderTop: '1px solid var(--ui-stroke-tertiary)', display: 'flex', flexDirection: 'column', gap: '8px', paddingTop: '14px' },
  quote: {
    borderLeft: '2px solid var(--ui-stroke-secondary)',
    color: 'var(--ui-text-secondary)',
    fontSize: '0.8125rem',
    lineHeight: 1.5,
    margin: 0,
    paddingLeft: '10px',
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word'
  },
  pre: {
    background: 'var(--ui-bg-secondary, transparent)',
    border: '1px solid var(--ui-stroke-tertiary)',
    borderRadius: '6px',
    color: 'var(--ui-text-primary)',
    fontFamily: 'var(--font-mono, monospace)',
    fontSize: '0.75rem',
    margin: 0,
    maxHeight: '320px',
    overflow: 'auto',
    padding: '10px',
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word'
  },
  textarea: {
    background: 'transparent',
    border: '1px solid var(--ui-stroke-secondary)',
    borderRadius: '6px',
    boxSizing: 'border-box',
    color: 'var(--ui-text-primary)',
    fontFamily: 'inherit',
    fontSize: '0.8125rem',
    lineHeight: 1.5,
    minHeight: '120px',
    padding: '8px',
    resize: 'vertical',
    width: '100%'
  },
  wide: { maxWidth: '100%', width: '100%' },
  session: { borderBottom: '1px solid var(--ui-stroke-tertiary)', display: 'flex', flexDirection: 'column', gap: '2px', padding: '8px 0' }
}

function CardSummary({ detail }) {
  const card = detail.ficha

  if (detail.error_ficha) {
    return jsx('p', { style: S.error, children: `La ficha no se puede usar: ${detail.error_ficha}` })
  }

  if (!card) {
    return jsx('p', { style: S.help, children: 'Este proyecto no tiene ficha. Puedes adoptarlo así o escribirle una más abajo.' })
  }

  const suggested = [
    card.roles?.length ? `Roles que sugiere: ${card.roles.join(', ')}` : '',
    card.skills?.length ? `Skills que sugiere: ${card.skills.join(', ')}` : '',
    card.obrero ? `Programa de código que prefiere: ${card.obrero}` : ''
  ].filter(Boolean)

  return jsxs('div', {
    style: S.list,
    children: [
      card.descripcion ? jsx('p', { style: S.text, children: card.descripcion }) : null,
      card.instrucciones
        ? jsxs('div', {
            style: { ...S.list, gap: '4px', marginTop: '6px' },
            children: [
              jsx('p', { style: S.meta, children: 'Indicaciones que la ficha dará a Janitor:' }),
              jsx('p', { style: D.quote, children: card.instrucciones })
            ]
          })
        : null,
      ...suggested.map(line => jsx('p', { style: S.meta, children: line }, line)),
      suggested.length > 0
        ? jsx('p', { style: S.meta, children: 'Son sugerencias: la ficha no elige agentes ni autoriza nada por sí sola.' })
        : null
    ]
  })
}

function InstructionFiles({ files }) {
  if (!files.length) {
    return jsx('p', { style: S.help, children: 'En esta carpeta no hay archivos de instrucciones (AGENTS.md y similares).' })
  }

  return jsxs('div', {
    style: S.list,
    children: [
      jsx('p', {
        style: S.text,
        children:
          'Además de la ficha, el motor puede cargar estos archivos como instrucciones en cualquier chat que se ' +
          'abra en esta carpeta, esté adoptada o no. Míralos antes de aceptar:'
      }),
      ...files.map(file => jsx('p', { style: S.meta, children: instructionLine(file) }, file.ruta))
    ]
  })
}

/** What the editor shows and sends: the card it started from plus what was typed.
 *  The base is fixed when editing starts, so a card that changes on disk meanwhile is
 *  noticed by the backend instead of silently becoming the new starting point. */
export function editorState(detail, draft) {
  const base = draft?.base ?? { ficha: detail.ficha ?? {}, huella: detail.huella_edicion }
  const fields = draft?.campos ?? {}

  return {
    base,
    dirty: Object.keys(fields).length > 0,
    value: key => (key in fields ? fields[key] : (base.ficha[key] ?? '')),
    body: { ficha: fichaPayload(base.ficha, fields), huella_edicion: base.huella }
  }
}

function CardEditor({ ctx, detail, name, onSaved, onStale }) {
  const [draft, setDraft] = useState(null)
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [conflict, setConflict] = useState(false)
  const editor = editorState(detail, draft)

  const change = key => event => {
    setDraft({ base: editor.base, campos: { ...(draft?.campos ?? {}), [key]: event.target.value } })
    setPreview(null)
    setNotice('')
  }

  const send = async extra => {
    setBusy(true)
    setError('')

    try {
      return await ctx.rest(projectPath(name, '/ficha'), { method: 'PUT', body: { ...editor.body, ...extra } })
    } catch (failure) {
      setError(restDetail(failure) || 'No se pudo guardar la ficha: el motor de Janitor no respondió.')

      if (restStatus(failure) === 409) {
        // The card on disk is no longer the one being edited: show it and let the user decide.
        setConflict(true)
        setPreview(null)
        onStale()
      }

      return null
    } finally {
      setBusy(false)
    }
  }

  const review = async () => {
    const result = await send({})

    if (result) {
      setPreview(result)
    }
  }

  const save = async () => {
    const result = await send({ vista: preview.vista, confirmar: true })

    if (result?.guardada) {
      setDraft(null)
      setPreview(null)
      setNotice(result.aviso || 'Ficha guardada.')
      onSaved(result.proyecto)
    }
  }

  const rebase = () => {
    setDraft({ base: { ficha: detail.ficha ?? {}, huella: detail.huella_edicion }, campos: draft?.campos ?? {} })
    setConflict(false)
    setPreview(null)
    setError('')
  }

  const field = (key, label, input) =>
    jsxs('label', { style: { ...S.list, gap: '4px' }, children: [jsx('span', { style: S.label, children: label }), input] })

  return jsxs('div', {
    style: D.section,
    children: [
      jsx('h2', { style: S.group, children: detail.ficha || detail.error_ficha ? 'Editar la ficha' : 'Escribir una ficha' }),
      jsx('p', {
        style: S.help,
        children:
          'La ficha se guarda dentro del proyecto, en .janitor/proyecto.yaml, y viaja con él. Antes de escribir ' +
          'nada verás el archivo exacto. Al guardar se reescribe entero: los comentarios y lo que no sea de la ' +
          'ficha se pierden.'
      }),
      detail.error_ficha
        ? jsx('p', {
            style: S.note,
            children: 'El archivo actual no se puede leer como ficha, así que el editor empieza vacío. Lo que guardes lo sustituye.'
          })
        : null,
      field('nombre', 'Nombre', jsx(Input, { disabled: busy, onChange: change('nombre'), style: D.wide, value: editor.value('nombre') })),
      field(
        'descripcion',
        'Descripción',
        jsx(Input, { disabled: busy, onChange: change('descripcion'), style: D.wide, value: editor.value('descripcion') })
      ),
      field(
        'instrucciones',
        'Indicaciones para Janitor (cortas; lo largo va en el AGENTS.md del proyecto)',
        jsx('textarea', { disabled: busy, onChange: change('instrucciones'), style: D.textarea, value: editor.value('instrucciones') })
      ),
      conflict
        ? jsxs('div', {
            style: S.list,
            children: [
              jsx('p', {
                style: S.note,
                children:
                  'La ficha del disco ya no es la que estabas editando. Arriba ves lo que dice ahora. Lo que ' +
                  'escribiste sigue aquí: si continúas, tus campos se aplican sobre esa ficha nueva.'
              }),
              jsx('div', {
                style: S.actions,
                children: jsx(Button, {
                  disabled: busy,
                  onClick: rebase,
                  size: 'sm',
                  variant: 'secondary',
                  children: 'Continuar sobre la ficha del disco'
                })
              })
            ]
          })
        : null,
      preview
        ? jsxs('div', {
            style: S.list,
            children: [
              jsx('p', {
                style: S.text,
                children:
                  `Se va a ${preview.sustituye ? 'sustituir' : 'crear'} ${preview.ruta}` +
                  (preview.crea_carpeta ? ' (y la carpeta .janitor, que no existe todavía)' : '') +
                  ' con este contenido:'
              }),
              jsx('pre', { style: D.pre, children: preview.texto || '(archivo vacío)' })
            ]
          })
        : null,
      jsxs('div', {
        style: S.actions,
        children: preview
          ? [
              jsx(Button, { disabled: busy, onClick: () => void save(), size: 'sm', children: 'Guardar la ficha' }, 'guardar'),
              jsx(
                Button,
                { disabled: busy, onClick: () => setPreview(null), size: 'sm', variant: 'secondary', children: 'Seguir editando' },
                'editar'
              )
            ]
          : [
              jsx(
                Button,
                {
                  disabled: busy || conflict || !editor.dirty,
                  onClick: () => void review(),
                  size: 'sm',
                  variant: 'secondary',
                  children: 'Ver lo que se va a guardar'
                },
                'revisar'
              )
            ]
      }),
      notice ? jsx('p', { style: S.ok, role: 'status', children: notice }) : null,
      error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
    ]
  })
}

// --- El equipo de un proyecto (F8-08) -----------------------------------------

export const DEFAULT_ROLE = 'principal'
const ROLE_MAX = 60

/** The project's team as the page uses it: who is in, with which role. Without a
 *  written team it is the main agent. */
export function teamOf(detail) {
  const team = Array.isArray(detail?.equipo) ? detail.equipo.filter(m => m && typeof m.agente === 'string') : []

  return team.length > 0 ? team : [{ agente: MAIN_PROFILE, rol: DEFAULT_ROLE }]
}

/** One row per agent that exists (plus any team member that no longer does), in a stable order. */
export function teamRows(detail, profiles, draft) {
  const team = teamOf(detail)
  const known = profiles.map(p => p.nombre)
  const names = [...known, ...team.map(m => m.agente).filter(agente => !known.includes(agente))]

  return names.map(agente => {
    const member = team.find(m => m.agente === agente)
    const edited = draft?.[agente]
    const profile = profiles.find(p => p.nombre === agente)

    return {
      agente,
      label: profile ? profileLabel(profile) : agente,
      missing: !profile,
      en: edited ? edited.en : Boolean(member),
      rol: edited ? edited.rol : (member?.rol ?? '')
    }
  })
}

/** What to send, or the Spanish reason it cannot be sent yet. */
export function teamPayload(rows) {
  const members = rows.filter(row => row.en)

  if (members.length === 0) {
    return { error: 'El equipo necesita al menos un agente.' }
  }

  for (const member of members) {
    const rol = member.rol.trim()

    // Never dropped in silence: the user takes it out, and sees that it is going.
    if (member.missing) {
      return { error: `${member.label} ya no existe: quítalo del equipo para poder guardar.` }
    }

    if (!rol) {
      return { error: `Escribe el rol de ${member.label}.` }
    }

    // By characters, like the engine: an emoji counts as one.
    if ([...rol].length > ROLE_MAX) {
      return { error: `El rol de ${member.label} es demasiado largo (máximo ${ROLE_MAX} caracteres).` }
    }
  }

  return { equipo: members.map(m => ({ agente: m.agente, rol: m.rol.trim() })) }
}

/** The agents a new session can be started with: the team, each with its role. */
export function teamOptions(detail, profiles) {
  return teamOf(detail).map(member => {
    const profile = profiles.find(p => p.nombre === member.agente) ?? { nombre: member.agente }

    return { nombre: member.agente, principal: member.agente === MAIN_PROFILE, etiqueta: `${profileLabel(profile)} — ${member.rol}` }
  })
}

function ProjectTeam({ ctx, detail, name, profiles, agentsState, onSaved }) {
  const [draft, setDraft] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const rows = teamRows(detail, profiles, draft)
  const mainOut = rows.some(row => row.agente === MAIN_PROFILE && !row.en)
  const suggested = Array.isArray(detail.ficha?.roles) ? detail.ficha.roles : []

  const edit = (row, change) => {
    setDraft({ ...(draft ?? {}), [row.agente]: { en: row.en, rol: row.rol, ...change } })
    setError('')
    setNotice('')
  }

  const save = async () => {
    const payload = teamPayload(rows)

    if (payload.error) {
      setError(payload.error)

      return
    }

    setBusy(true)
    setError('')

    try {
      const result = await ctx.rest(projectPath(name, '/equipo'), { method: 'PUT', body: payload })

      setDraft(null)
      setNotice('Equipo guardado. Las sesiones nuevas lo usan ya; una que esté abierta puede tardar en notarlo.')
      onSaved(result)
    } catch (failure) {
      setError(restDetail(failure) || 'No se pudo guardar el equipo: el motor de Janitor no respondió.')
    } finally {
      setBusy(false)
    }
  }

  return jsxs('div', {
    style: D.section,
    children: [
      jsx('h2', { style: S.group, children: 'Equipo' }),
      jsx('p', {
        style: S.help,
        children:
          'Los agentes del equipo reciben la ficha de este proyecto con su rol, y son los que puedes elegir al ' +
          'abrir una sesión aquí. Un agente que no está en el equipo trabaja sin la ficha. Los agentes se crean ' +
          'en la pantalla Plantillas o aquí, con «Crear agente para este proyecto».'
      }),
      suggested.length > 0
        ? jsx('p', { style: S.meta, children: `La ficha sugiere estos roles: ${suggested.join(', ')}.` })
        : null,
      // Without the list of agents nobody can be told apart from an agent that was deleted:
      // editing then would take real members out of the team.
      agentsState === 'cargando' ? jsx('p', { style: S.help, children: 'Leyendo los agentes…' }) : null,
      agentsState === 'error'
        ? jsx('p', { style: S.error, children: 'No se pudieron leer los agentes, así que el equipo no se puede cambiar ahora.' })
        : null,
      ...(agentsState === 'listo' ? rows : []).map(row =>
        jsxs(
          'div',
          {
            style: { ...S.skill, alignItems: 'center' },
            children: [
              jsx(Switch, {
                'aria-label': `${row.label} en el equipo`,
                checked: row.en,
                disabled: busy,
                onCheckedChange: on => edit(row, { en: on === true, rol: on === true && !row.rol ? DEFAULT_ROLE : row.rol })
              }),
              jsx('span', {
                style: { ...S.name, flex: 1 },
                children: row.missing ? `${row.label} (este agente ya no existe)` : row.label
              }),
              jsx(Input, {
                'aria-label': `Rol de ${row.label}`,
                disabled: busy || !row.en,
                onChange: event => edit(row, { rol: event.target.value }),
                placeholder: 'rol en este proyecto',
                style: S.input,
                value: row.rol
              })
            ]
          },
          `equipo:${row.agente}`
        )
      ),
      mainOut
        ? jsx('p', {
            style: S.note,
            children:
              'El Janitor principal queda fuera del equipo: en este proyecto trabajará sin la ficha, también cuando lo ' +
              'abras desde la terminal.'
          })
        : null,
      jsx('div', {
        style: S.actions,
        children: jsx(Button, {
          disabled: busy || !draft || agentsState !== 'listo',
          onClick: () => void save(),
          size: 'sm',
          children: 'Guardar el equipo'
        })
      }),
      notice ? jsx('p', { style: S.ok, role: 'status', children: notice }) : null,
      error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
    ]
  })
}

// --- «Crear agente para este proyecto» (F8-17) ----------------------------------

/** What is wrong with the name and role typed for a new agent, in Spanish, or ''. Same
 *  rules as the engine; the engine checks them again. */
export function projectAgentInputError(name, rol, existing = []) {
  const code = newAgentNameError(name, existing)

  if (code === 'existe') {
    return `Ya hay un agente llamado «${name}» y no se toca. Si quieres que trabaje en este proyecto, añádelo al equipo en «Equipo».`
  }

  if (code) {
    return agentErrorText('nombre_invalido')
  }

  const clean = String(rol ?? '').trim()

  if (!clean) {
    return 'Escribe el rol del agente en este proyecto.'
  }

  return [...clean].length > ROLE_MAX ? `El rol es demasiado largo (máximo ${ROLE_MAX} caracteres).` : ''
}

/** The plan the engine returned (POST /proyectos/{nombre}/agente without confirming), as
 *  the lines shown before anything is created. */
export function projectAgentPlanLines(plan) {
  const skills = (Array.isArray(plan?.skills) ? plan.skills : []).map(id => skillInfo(id).label)
  const team = (Array.isArray(plan?.equipo) ? plan.equipo : []).map(
    m => `${m.agente === MAIN_PROFILE ? 'Janitor (principal)' : m.agente} — ${m.rol}`
  )
  const model = plan?.modelo ?? {}
  const preset = `«${model.modelo}» de «${model.proveedor}»`
  const howTo = `antes de chatear con él, dale su clave (en la terminal: janitor -p ${plan?.agente} model).`
  const modelLine =
    model.origen === 'principal'
      ? `Del principal copia solo el nombre del modelo «${model.modelo}» y el del proveedor «${model.proveedor}». ` +
        `Ninguna clave, cabecera ni dirección: ${howTo}`
      : model.origen === 'personalizado'
        ? `El principal usa un proveedor personalizado («${model.proveedor_no_copiado}») y su definición no se copia: ` +
          `este agente arranca con el modelo que Janitor trae preconfigurado, ${preset}, sin clave. Configúrale el ` +
          `proveedor que quieras antes de chatear (en la terminal: janitor -p ${plan?.agente} model).`
        : `El principal no tiene un modelo que se pueda copiar: este agente arranca con el que Janitor trae ` +
          `preconfigurado, ${preset}, sin clave; ${howTo}`

  return [
    `Se crea el agente «${plan?.agente}» desde la plantilla ${plan?.nombre_plantilla}: ${plan?.descripcion_plantilla}`,
    skills.length
      ? `Skills del catálogo que tendrá: ${skills.join(', ')}. Crearlo no activa ni quita nada en los demás agentes.`
      : 'No tendrá skills del catálogo.',
    'Nace con la memoria vacía: no hereda recuerdos, datos tuyos ni sesiones del principal ni de ningún otro agente.',
    `Entra en el equipo de este proyecto con el rol «${plan?.rol}» y recibe la ficha con ese rol. El equipo queda: ${team.join('; ')}.`,
    modelLine,
    'No cambia nada de los demás agentes. Si luego no lo quieres aquí, sácalo del equipo: esta pantalla no borra agentes.'
  ]
}

export function projectAgentCreatedText(plan) {
  return (
    `Listo: «${plan?.agente}» existe y está en el equipo con el rol «${plan?.rol}». Ya puedes elegirlo en ` +
    '«Nueva sesión con…», en cuanto le des su clave.'
  )
}

function ProjectNewAgent({ ctx, detail, name, profiles, agentsState, onCreated }) {
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [agent, setAgent] = useState('')
  const [role, setRole] = useState('')
  const [plan, setPlan] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  if (detail.situacion !== 'adoptado') {
    return null
  }

  const existing = profiles.map(p => p.nombre)
  const path = projectPath(name, '/agente')

  const edit = change => {
    change()
    setPlan(null)
    setError('')
  }

  const failed = failure => {
    setPlan(null)
    setError(restDetail(failure) || 'No se pudo completar: el motor de Janitor no respondió.')
    // A creation that stopped half-way may have left the agent: both lists are read again.
    void queryClient.invalidateQueries({ queryKey: AGENTS_QUERY })
    void queryClient.invalidateQueries({ queryKey: projectQuery(name) })
  }

  const preview = async () => {
    const problem = projectAgentInputError(agent, role, existing)

    if (problem) {
      setError(problem)

      return
    }

    setBusy(true)
    setError('')
    setNotice('')

    try {
      setPlan(await ctx.rest(path, { method: 'POST', body: { nombre: agent, rol: role } }))
    } catch (failure) {
      failed(failure)
    } finally {
      setBusy(false)
    }
  }

  const create = async () => {
    setBusy(true)
    setError('')

    try {
      const result = await ctx.rest(path, {
        method: 'POST',
        body: { nombre: agent, rol: role, vista: plan.vista, confirmar: true },
        timeoutMs: 150_000
      })

      setNotice(projectAgentCreatedText(result))
      setPlan(null)
      setOpen(false)
      setAgent('')
      setRole('')
      void queryClient.invalidateQueries({ queryKey: AGENTS_QUERY })
      void queryClient.invalidateQueries({ queryKey: SKILLS_QUERY })
      onCreated(result?.detalle)
    } catch (failure) {
      failed(failure)
    } finally {
      setBusy(false)
    }
  }

  const form = open
    ? [
        jsx('p', {
          style: S.help,
          children:
            'Créalo por oficio, no uno por carpeta: un «constructor-web» o un «infra» sirve a varios proyectos y lo que ' +
            'aprende le vale en todos. Nace desde la plantilla Constructor, con la personalidad de Janitor y la memoria vacía.'
        }),
        jsxs('div', {
          style: S.actions,
          children: [
            jsx('span', { style: S.label, children: 'Nombre' }),
            jsx(Input, {
              'aria-label': 'Nombre del agente nuevo',
              disabled: busy,
              onChange: event => edit(() => setAgent(event.target.value)),
              placeholder: 'constructor-web',
              style: S.input,
              value: agent
            }),
            jsx('span', { style: S.label, children: 'Rol en este proyecto' }),
            jsx(Input, {
              'aria-label': 'Papel del agente nuevo en este proyecto',
              disabled: busy,
              onChange: event => edit(() => setRole(event.target.value)),
              placeholder: 'constructor',
              style: S.input,
              value: role
            })
          ]
        }),
        plan
          ? jsxs('div', {
              style: S.list,
              children: [
                jsx('h3', { style: S.label, children: 'Esto es lo que se va a hacer:' }),
                ...projectAgentPlanLines(plan).map((line, index) => jsx('p', { style: S.note, children: line }, `plan:${index}`))
              ]
            })
          : null,
        jsxs('div', {
          style: S.actions,
          children: [
            plan
              ? jsx(Button, { disabled: busy, loading: busy, onClick: () => void create(), size: 'sm', children: 'Crear el agente' }, 'crear')
              : jsx(Button, { disabled: busy, loading: busy, onClick: () => void preview(), size: 'sm', children: 'Ver qué se va a crear' }, 'ver'),
            jsx(
              Button,
              {
                disabled: busy,
                onClick: () => {
                  setOpen(false)
                  setPlan(null)
                  setError('')
                },
                size: 'sm',
                variant: 'secondary',
                children: 'Cancelar'
              },
              'cancelar'
            )
          ]
        }),
        busy && plan ? jsx('p', { role: 'status', style: S.meta, children: 'Creando el agente…' }) : null
      ]
    : [
        jsx('div', {
          style: S.actions,
          children: jsx(Button, {
            disabled: busy || agentsState !== 'listo',
            onClick: () => {
              setOpen(true)
              setNotice('')
            },
            size: 'sm',
            variant: 'secondary',
            children: 'Crear agente para este proyecto'
          })
        })
      ]

  return jsxs('div', {
    style: D.section,
    children: [
      ...form,
      notice ? jsx('p', { style: S.ok, role: 'status', children: notice }) : null,
      error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
    ]
  })
}

function ProjectSessions({ ctx, detail, name, profiles }) {
  const queryClient = useQueryClient()
  const appProfile = useValue(host.state.profile)
  const [picked, setProfile] = useState(null)
  // Only the team is offered; a pick that left the team falls back to its first member.
  const options = teamOptions(detail, profiles)
  const profile = options.some(o => o.nombre === picked) ? picked : options[0].nombre
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // What noting the project said for an agent, shown before its session opens: { profile, note }.
  const [held, setHeld] = useState(null)
  const allowed = canOpenChat(detail.situacion)

  const sessions = useQuery({
    queryKey: projectSessionsQuery(name),
    queryFn: () => ctx.rest(projectPath(name, '/sesiones'), { timeoutMs: LIST_TIMEOUT_MS }),
    retry: false
  })
  const rows = Array.isArray(sessions.data?.sesiones) ? sessions.data.sesiones : []
  const unread = Array.isArray(sessions.data?.sin_leer) ? sessions.data.sin_leer : []
  const now = Date.now() / 1000

  // The page may be showing an adoption that a `git pull` already undid: ask again right
  // before any chat is opened, and show what there is now.
  const stillAdopted = async () => {
    const fresh = await ctx.rest(projectPath(name), { timeoutMs: LIST_TIMEOUT_MS })

    queryClient.setQueryData(projectQuery(name), fresh)

    return canOpenChat(fresh?.situacion) ? fresh : null
  }

  const guard = async (run, failed) => {
    setBusy(true)
    setError('')

    try {
      const fresh = await stillAdopted()

      if (!fresh) {
        setError('La ficha de este proyecto cambió: revísala y acéptala antes de abrir sesiones aquí.')

        return
      }

      await run(fresh)
    } catch {
      setError(failed)
    } finally {
      setBusy(false)
    }
  }

  // `anyway`: the user already read what noting the project said and opens the session regardless.
  const create = anyway =>
    guard(async fresh => {
      // The team may have changed since the page was drawn (another window).
      if (!teamOptions(fresh, profiles).some(option => option.nombre === profile)) {
        setError('Ese agente ya no está en el equipo de este proyecto. Elige otro.')

        return
      }

      if (!anyway) {
        const note = await reflectProject(ctx, name, profile)

        if (note) {
          setHeld({ profile, note })

          return
        }
      }

      setHeld(null)
      const session = await startProjectSession(fresh, profile)

      if (!session.titled) {
        setError(
          'La sesión se abrió, pero no se le pudo poner título. Aquí figura como «Sesión sin título»; en la barra ' +
            '«Sesiones» aparecerá cuando escribas en ella.'
        )
      }

      void queryClient.invalidateQueries({ queryKey: projectSessionsQuery(name) })
      void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY })
    }, 'No se pudo crear la sesión en este proyecto.')

  const open = session => guard(() => host.openSession(session.id, sessionScope(session.agente)), 'No se pudo abrir esa sesión.')
  const notice = allowed
    ? otherAgentNotice(appProfile, [profile, ...rows.map(session => session.agente)], profiles)
    : null

  return jsxs('div', {
    style: D.section,
    children: [
      jsx('h2', { style: S.group, children: 'Sesiones' }),
      allowed
        ? jsxs('div', {
            style: S.actions,
            children: [
              jsx(ProfileSelect, { locked: busy, lockedText: '', onChange: setProfile, profiles: options, value: profile }),
              jsx(Button, { disabled: busy, onClick: () => void create(false), size: 'sm', children: 'Nueva sesión en este proyecto' })
            ]
          })
        : jsx('p', {
            style: S.note,
            children:
              detail.situacion === 'por_revisar'
                ? 'Acepta la ficha de nuevo para abrir sesiones desde aquí.'
                : 'Adopta el proyecto para abrir sesiones desde aquí.'
          }),
      allowed && held?.profile === profile
        ? jsxs('div', {
            role: 'alert',
            style: { display: 'flex', flexDirection: 'column', gap: '6px' },
            children: [
              jsx('p', { style: S.note, children: held.note }),
              jsx('div', {
                style: S.actions,
                children: jsx(Button, {
                  disabled: busy,
                  onClick: () => void create(true),
                  size: 'sm',
                  variant: 'secondary',
                  children: 'Abrir la sesión igualmente'
                })
              })
            ]
          })
        : null,
      notice ? jsx('p', { style: S.note, children: notice }) : null,
      sessions.isPending ? jsx('p', { style: S.help, children: 'Leyendo las sesiones…' }) : null,
      sessions.isError
        ? jsx('p', { style: S.error, children: restDetail(sessions.error) || 'No se pudieron leer las sesiones.' })
        : null,
      unread.length > 0
        ? jsx('p', { style: S.note, children: `No se pudieron leer las sesiones de: ${unread.join(', ')}.` })
        : null,
      sessions.data && rows.length === 0
        ? jsx('p', { style: S.help, children: 'Todavía no hay sesiones en esta carpeta.' })
        : null,
      ...rows.map(session =>
        jsxs(
          'div',
          {
            style: D.session,
            children: [
              jsx('span', { style: S.name, children: sessionLabel(session) }),
              jsx('p', {
                style: S.meta,
                children: [
                  profileLabel(profiles.find(p => p.nombre === session.agente) ?? { nombre: session.agente }),
                  relativeTime(session.ultima_actividad, now)
                ]
                  .filter(Boolean)
                  .join(' · ')
              }),
              allowed
                ? jsx('div', {
                    style: S.actions,
                    children: jsx(Button, {
                      disabled: busy,
                      onClick: () => void open(session),
                      size: 'sm',
                      variant: 'secondary',
                      children: 'Abrir'
                    })
                  })
                : null
            ]
          },
          `${session.agente}:${session.id}`
        )
      ),
      error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
    ]
  })
}

// --- Tareas (F8-13) -----------------------------------------------------------
// A plain list per project kept by Janitor (janitor/proyectos/tareas.py), outside the
// engine's kanban. A card only runs when the user assigns it to an agent of the team
// (F8-20, janitor/proyectos/ejecucion.py): plan first, then the same plan confirmed.

const projectTasksQuery = name => ['plugin:janitor', 'proyecto-tareas', name]
export const TASK_COLUMNS = [
  { id: 'por_hacer', titulo: 'Por hacer' },
  { id: 'en_curso', titulo: 'En curso' },
  { id: 'hecha', titulo: 'Hecha' }
]
export const TASK_TITLE_MAX = 200

/** The same cleaning the backend does: one line, spaces collapsed. */
export function taskTitle(text) {
  return String(text ?? '').split(/\s+/).filter(Boolean).join(' ')
}

export function taskTitleError(text) {
  const title = taskTitle(text)

  if (!title) {
    return 'Escribe el título de la tarea.'
  }

  // Counted in code points, as the engine counts them (an emoji is one character, not two).
  return Array.from(title).length > TASK_TITLE_MAX ? `El título no puede pasar de ${TASK_TITLE_MAX} caracteres.` : ''
}

/** Columns in order with their live cards, and the archived ones apart. */
export function taskBoard(payload) {
  const known = Array.isArray(payload?.columnas) && payload.columnas.length > 0 ? payload.columnas : TASK_COLUMNS
  const cards = Array.isArray(payload?.tarjetas) ? payload.tarjetas : []

  return {
    columns: known.map(column => ({ ...column, cards: cards.filter(card => !card.archivada && card.columna === column.id) })),
    archived: cards.filter(card => card.archivada)
  }
}

export function tasksNote(situacion) {
  return situacion === 'por_revisar'
    ? 'Acepta la ficha de nuevo para ver y cambiar las tareas de este proyecto.'
    : 'Adopta el proyecto para llevar aquí sus tareas.'
}

// --- Asignar una tarea a un agente (F8-20) --------------------------------------

const ASSIGNMENT_STATES = {
  en_cola: { label: 'Arrancando', variant: 'outline' },
  en_curso: { label: 'Trabajando', variant: 'warn' },
  terminado: { label: 'Terminada', variant: 'success' },
  fallido: { label: 'Falló', variant: 'destructive' },
  bloqueado: { label: 'Bloqueada', variant: 'destructive' },
  cancelado: { label: 'Cancelada', variant: 'outline' },
  caducado: { label: 'Se pasó de tiempo', variant: 'destructive' },
  perdido: { label: 'Se cortó', variant: 'destructive' }
}
export const ACTIVE_ASSIGNMENT_STATES = ['en_cola', 'en_curso']
export const ASSIGN_TEXT_MAX = 4000

export function assignmentStateView(state) {
  return ASSIGNMENT_STATES[state] ?? { label: 'Desconocido', variant: 'outline' }
}

export function isActiveAssignment(job) {
  return ACTIVE_ASSIGNMENT_STATES.includes(job?.estado)
}

/** The jobs of a card, newest first, as the backend sends them in the task list. */
export function cardAssignments(payload, cardId) {
  const all = payload && typeof payload.trabajos === 'object' && payload.trabajos ? payload.trabajos : {}
  const jobs = Array.isArray(all[cardId]) ? all[cardId] : []

  return jobs.filter(job => job && typeof job.id === 'string')
}

/** Whether the list has a job running: the list then follows it. */
export function anyActiveAssignment(payload) {
  const all = payload && typeof payload.trabajos === 'object' && payload.trabajos ? payload.trabajos : {}

  return Object.values(all).some(jobs => Array.isArray(jobs) && jobs.some(isActiveAssignment))
}

/** The task list refreshes only while a job runs: an idle board does not poll. */
export function tasksRefetchInterval(data) {
  return anyActiveAssignment(data) ? PROJECTS_REFRESH_MS : false
}

/** A card can be assigned when it is not archived and has nothing running. */
export function canAssign(card, jobs) {
  return Boolean(card) && !card.archivada && !jobs.some(isActiveAssignment)
}

export function tokensText(count) {
  return Number.isInteger(count) && count >= 0 ? `${count.toLocaleString('es-ES')} tokens` : ''
}

/** One line under a card: who, how it went, what it spent, when. */
export function assignmentLine(job, profiles, nowSeconds) {
  const known = profiles.find(p => p.nombre === job.agente)
  const parts = [known ? profileLabel(known) : String(job.agente ?? '')]
  const spent = tokensText(job.tokens)

  if (spent) {
    parts.push(job.tokens_en_curso ? `${spent} hasta ahora` : spent)
  }

  if (job.gasto_sin_comprobar) {
    parts.push('no se pudo comprobar el gasto en el registro del agente')
  }

  const when = relativeTime(isoSeconds(job.fin) ?? isoSeconds(job.inicio) ?? isoSeconds(job.creado), nowSeconds)

  if (when) {
    parts.push(when)
  }

  return parts.filter(Boolean).join(' · ')
}

/** What the plan says, one line each, in the order it is checked. */
export function assignmentPlanLines(plan) {
  const agent = plan?.agente ?? {}
  const copy = plan?.copia ?? {}
  const caps = plan?.topes ?? {}
  const use = plan?.uso ?? {}
  const key =
    agent.clave === 'configurada'
      ? 'su clave está guardada'
      : 'Janitor no puede comprobar su clave antes: si falta, el trabajo fallará al empezar'
  const lines = [
    `Agente: ${agent.nombre} (${agent.rol}), con el modelo ${agent.modelo} de ${agent.proveedor}; ${key}.`,
    `Trabaja en una copia de Git nueva: ${copy.carpeta}`,
    `Desde el commit ${String(copy.base ?? '').slice(0, 12)}, en la rama ${copy.rama}, que queda en tu repositorio.`,
    `Topes: ${caps.turnos} turnos y ${caps.minutos} minutos por tarea; ${caps.a_la_vez_proyecto} trabajos a la vez en el proyecto; tokens del proyecto en 24 horas: ${caps.tope_tokens_dia}. Todo suma tareas asignadas y obreros del equipo.`
  ]

  if (Number.isInteger(use.tokens_ultimas_24h)) {
    lines.push(
      `Gastado en 24 horas en este proyecto, con tareas asignadas y obreros del equipo: ${tokensText(use.tokens_ultimas_24h)}; trabajos en marcha: ${use.en_marcha ?? 0}.`
    )
  }

  return lines
}

/** What the task's branch holds once the job ended: Janitor commits the copy onto it. */
export function branchLines(job) {
  const branch = job?.rama && typeof job.rama === 'object' ? job.rama : {}
  const name = branch.nombre ?? job?.copia?.rama ?? ''
  const lines = []

  if (branch.con_cambio) {
    const commit = typeof branch.commit_janitor === 'string' ? ` en un commit de Janitor (${branch.commit_janitor.slice(0, 12)})` : ''

    lines.push(`La rama ${name} queda en tu repositorio con el cambio${commit}. Integrarla es cosa tuya: Janitor no la aplica a ninguna otra rama.`)
  } else if (typeof branch.punta === 'string') {
    const left = Array.isArray(branch.omitidos) && branch.omitidos.length > 0

    lines.push(
      left
        ? `La rama ${name} no tiene cambios: lo que dejó el agente no entra en un commit (lo explica el aviso de abajo) y se queda solo en la copia.`
        : `La rama ${name} no tiene cambios: el agente no dejó nada.`
    )
  } else {
    lines.push(`Rama en tu repositorio: ${name}. Nada se aplica a tu carpeta: el cambio lo integras tú.`)
  }

  if (branch.aviso) {
    lines.push(branch.aviso)
  }

  return lines
}

export function assignTextError(text) {
  return Array.from(String(text ?? '')).length > ASSIGN_TEXT_MAX
    ? `Las indicaciones no pueden pasar de ${ASSIGN_TEXT_MAX} caracteres.`
    : ''
}

// Exported for their tests (tareas-plugin.test.mjs), like the screens' pure helpers.
export function TaskAssign({ ctx, name, card, options, onDone, onClose }) {
  const [picked, setPicked] = useState(null)
  const [text, setText] = useState('')
  const [plan, setPlan] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const agent = options.some(o => o.nombre === picked) ? picked : options[0]?.nombre
  const path = projectPath(name, `/tareas/${encodeURIComponent(card.id)}/asignar`)

  const ask = async () => {
    const problem = assignTextError(text)

    if (problem) {
      setError(problem)

      return
    }

    setBusy(true)
    setError('')

    try {
      setPlan(await ctx.rest(path, { method: 'POST', body: { agente: agent, indicaciones: text } }))
    } catch (failure) {
      setPlan(null)
      setError(restDetail(failure) || 'No se pudo preparar el plan: el motor de Janitor no respondió.')
    } finally {
      setBusy(false)
    }
  }

  const confirm = async () => {
    setBusy(true)
    setError('')

    try {
      const done = await ctx.rest(path, {
        method: 'POST',
        timeoutMs: ACTION_TIMEOUT_MS,
        body: { agente: plan.agente.nombre, indicaciones: plan.indicaciones, copia: plan.copia.id, vista: plan.vista, confirmar: true }
      })

      onDone(done)
    } catch (failure) {
      // A stale plan (409) is shown again from scratch: what is confirmed is always what was seen.
      setPlan(null)
      setError(restDetail(failure) || 'No se pudo asignar: el motor de Janitor no respondió.')
    } finally {
      setBusy(false)
    }
  }

  if (options.length === 0) {
    return jsx('p', { style: S.note, children: 'Este proyecto no tiene equipo: añade agentes en «Equipo».' })
  }

  return jsxs('div', {
    'aria-label': `Asignar «${card.titulo}»`,
    style: { display: 'flex', flexDirection: 'column', gap: '6px', paddingTop: '6px' },
    children: [
      plan
        ? null
        : jsxs('div', {
            style: { display: 'flex', flexDirection: 'column', gap: '6px' },
            children: [
              jsx(ProfileSelect, { locked: busy, lockedText: '', onChange: setPicked, profiles: options, value: agent }),
              jsx('textarea', {
                'aria-label': 'Indicaciones para el agente',
                disabled: busy,
                onChange: event => setText(event.target.value),
                placeholder: 'Indicaciones para el agente (opcional): qué esperas, por dónde empezar, qué no tocar.',
                style: { ...D.textarea, minHeight: '72px' },
                value: text
              }),
              jsxs('div', {
                style: S.actions,
                children: [
                  jsx(Button, { disabled: busy || !agent, onClick: () => void ask(), size: 'sm', children: 'Ver el plan' }),
                  jsx(Button, { disabled: busy, onClick: onClose, size: 'sm', variant: 'secondary', children: 'Cancelar' })
                ]
              })
            ]
          }),
      plan
        ? jsxs('div', {
            role: 'region',
            'aria-label': 'Plan de la asignación',
            style: { display: 'flex', flexDirection: 'column', gap: '6px' },
            children: [
              ...assignmentPlanLines(plan).map((line, index) => jsx('p', { style: { ...S.text, wordBreak: 'break-word' }, children: line }, `plan:${index}`)),
              ...(Array.isArray(plan.avisos) ? plan.avisos : []).map((line, index) =>
                jsx('p', { role: 'note', style: S.note, children: line }, `aviso:${index}`)
              ),
              jsx('p', { style: S.help, children: 'Esto es exactamente lo que recibirá el agente:' }),
              jsx('pre', { style: D.pre, children: String(plan.encargo ?? '') }),
              jsxs('div', {
                style: S.actions,
                children: [
                  jsx(Button, { disabled: busy, onClick: () => void confirm(), size: 'sm', children: 'Asignar y empezar' }),
                  jsx(Button, { disabled: busy, onClick: () => setPlan(null), size: 'sm', variant: 'secondary', children: 'Cambiar algo' }),
                  jsx(Button, { disabled: busy, onClick: onClose, size: 'sm', variant: 'secondary', children: 'Cancelar' })
                ]
              })
            ]
          })
        : null,
      error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
    ]
  })
}

export function TaskJob({ ctx, name, job, profiles, now, onChanged }) {
  const [open, setOpen] = useState(false)
  const [detail, setDetail] = useState(null)
  const [change, setChange] = useState(null)
  const [retiring, setRetiring] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const view = assignmentStateView(job.estado)
  const active = isActiveAssignment(job)
  const jobPath = rest => projectPath(name, `/trabajos/${encodeURIComponent(job.id)}${rest}`)
  const shown = detail?.id === job.id ? { ...job, ...detail } : job

  const run = async (call, failed) => {
    setBusy(true)
    setError('')

    try {
      return await call()
    } catch (failure) {
      setError(restDetail(failure) || failed)

      return null
    } finally {
      setBusy(false)
    }
  }

  const toggle = async () => {
    if (open) {
      setOpen(false)

      return
    }

    setOpen(true)
    setDetail(await run(() => ctx.rest(jobPath('')), 'No se pudo leer el trabajo.'))
  }

  const cancel = async () => {
    const done = await run(() => ctx.rest(jobPath('/cancelar'), { method: 'POST', timeoutMs: ACTION_TIMEOUT_MS }), 'No se pudo cancelar.')

    if (done) {
      onChanged(done.tareas)
    }
  }

  const showChange = async () => {
    setChange(await run(() => ctx.rest(jobPath('/cambio'), { timeoutMs: ACTION_TIMEOUT_MS }), 'No se pudo sacar el cambio.'))
  }

  const retire = async () => {
    const done = await run(() => ctx.rest(jobPath('/copia'), { method: 'DELETE', timeoutMs: ACTION_TIMEOUT_MS }), 'No se pudo retirar la copia.')

    setRetiring(false)

    if (done) {
      setChange(null)
      setNote(
        [
          `La copia está en la papelera de Janitor: ${done.papelera}.`,
          done.rama_borrada ? `La rama ${done.rama} se borró: no tenía commits propios.` : '',
          ...(Array.isArray(done.avisos) ? done.avisos : [])
        ]
          .filter(Boolean)
          .join(' ')
      )
      onChanged(done.tareas)
    }
  }

  const openSession = () =>
    void run(() => host.openSession(shown.sesion, sessionScope(job.agente)), 'No se pudo abrir la sesión del trabajo.')

  const copy = shown.copia ?? {}

  return jsxs('div', {
    'aria-label': `Trabajo de ${job.agente}`,
    style: { display: 'flex', flexDirection: 'column', gap: '4px', paddingTop: '4px' },
    children: [
      jsxs('div', {
        style: S.head,
        children: [jsx(Badge, { variant: view.variant, children: view.label }), jsx('span', { style: S.meta, children: assignmentLine(job, profiles, now) })]
      }),
      job.detalle && !['terminado', 'en_curso', 'en_cola'].includes(job.estado)
        ? jsx('p', { style: { ...S.meta, wordBreak: 'break-word' }, children: job.detalle })
        : null,
      jsxs('div', {
        style: S.actions,
        children: [
          jsx(Button, { disabled: busy, onClick: () => void toggle(), size: 'sm', variant: 'secondary', children: open ? 'Ocultar' : 'Ver el trabajo' }),
          active ? jsx(Button, { disabled: busy, onClick: () => void cancel(), size: 'sm', variant: 'destructive', children: 'Cancelar el trabajo' }) : null,
          !active && (copy.existe || shown.rama?.con_cambio)
            ? jsx(Button, { disabled: busy, onClick: () => void showChange(), size: 'sm', variant: 'secondary', children: 'Ver el cambio' })
            : null,
          !active && copy.existe && !retiring
            ? jsx(Button, { disabled: busy, onClick: () => setRetiring(true), size: 'sm', variant: 'secondary', children: 'Retirar la copia' })
            : null,
          retiring
            ? jsx(Button, { disabled: busy, onClick: () => void retire(), size: 'sm', variant: 'destructive', children: 'Sí, a la papelera de Janitor' })
            : null,
          retiring ? jsx(Button, { disabled: busy, onClick: () => setRetiring(false), size: 'sm', variant: 'secondary', children: 'No' }) : null
        ]
      }),
      retiring
        ? jsx('p', {
            style: S.note,
            children:
              'La copia y su registro de Git van a la papelera de Janitor. La rama se borra solo si no tiene commits; si guarda el ' +
              'cambio (el commit de Janitor o los del agente), se queda en tu repositorio. Tu carpeta no se toca.'
          })
        : null,
      open && detail
        ? jsxs('div', {
            style: { display: 'flex', flexDirection: 'column', gap: '4px' },
            children: [
              shown.respuesta
                ? jsx('p', { style: D.quote, children: shown.respuesta })
                : jsx('p', { style: S.help, children: active ? 'Todavía trabajando: el resumen llega al terminar.' : 'El agente no dejó resumen.' }),
              ...branchLines(shown).map((line, index) => jsx('p', { style: { ...S.meta, wordBreak: 'break-word' }, children: line }, `rama:${index}`)),
              typeof shown.tokens_cuentan === 'string' ? jsx('p', { style: S.help, children: shown.tokens_cuentan }) : null,
              copy.existe ? jsx('p', { style: S.meta, children: `Copia: ${copy.carpeta ?? ''}` }) : jsx('p', { style: S.meta, children: 'La copia ya se retiró.' }),
              shown.sesion
                ? jsx('div', {
                    style: S.actions,
                    children: jsx(Button, { disabled: busy, onClick: openSession, size: 'sm', variant: 'secondary', children: 'Abrir la sesión del trabajo' })
                  })
                : null,
              shown.registro && !['terminado'].includes(shown.estado)
                ? jsx('p', { style: S.help, children: 'Registro del motor, tal cual lo escribió (puede estar en inglés), recortado:' })
                : null,
              shown.registro && !['terminado'].includes(shown.estado)
                ? jsx('pre', { 'aria-label': 'Registro del motor', style: D.pre, children: shown.registro })
                : null
            ]
          })
        : null,
      change
        ? jsxs('div', {
            'aria-label': 'Cambio de la rama',
            style: { display: 'flex', flexDirection: 'column', gap: '4px' },
            children: [
              change.archivos?.length
                ? jsx('p', { style: S.meta, children: `Archivos: ${change.archivos.map(a => `${a.estado} ${a.ruta}`).join(', ')}` })
                : jsx('p', { style: S.help, children: `La rama ${change.rama ?? ''} no tiene cambios sobre su commit base.` }),
              change.parche ? jsx('pre', { style: D.pre, children: change.parche }) : null,
              change.recortado ? jsx('p', { style: S.help, children: `Se enseña el principio. Entero en: ${change.guardado_en}` }) : null,
              change.pendiente ? jsx('p', { role: 'note', style: S.note, children: change.pendiente }) : null,
              jsx('p', { style: S.help, children: `Es el cambio de la rama ${change.rama ?? ''} desde su commit base. Solo para leer: Janitor no lo aplica a tu proyecto.` })
            ]
          })
        : null,
      note ? jsx('p', { role: 'status', style: S.note, children: note }) : null,
      error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
    ]
  })
}

function ProjectTasks({ ctx, detail, name, profiles = [] }) {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState('')
  // The card whose assignment form is open.
  const [assigning, setAssigning] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // The card whose title is being changed: { id, titulo }.
  const [editing, setEditing] = useState(null)
  const [showArchived, setShowArchived] = useState(false)
  const allowed = canOpenChat(detail.situacion)

  const tasks = useQuery({
    queryKey: projectTasksQuery(name),
    queryFn: () => ctx.rest(projectPath(name, '/tareas'), { timeoutMs: LIST_TIMEOUT_MS }),
    enabled: allowed,
    // While an agent works, the list follows it.
    refetchInterval: query => tasksRefetchInterval(query?.state?.data),
    refetchIntervalInBackground: false,
    retry: false
  })
  const board = taskBoard(tasks.data)
  const options = teamOptions(detail, profiles)
  const now = Date.now() / 1000
  const refreshed = fresh => {
    if (fresh) {
      queryClient.setQueryData(projectTasksQuery(name), fresh)
    } else {
      void queryClient.invalidateQueries({ queryKey: projectTasksQuery(name) })
    }
  }

  const send = async (run, failed) => {
    setBusy(true)
    setError('')

    try {
      queryClient.setQueryData(projectTasksQuery(name), await run())

      return true
    } catch (failure) {
      setError(restDetail(failure) || failed)
      // A card that is gone or a project that is no longer adopted: show what there is now.
      void queryClient.invalidateQueries({ queryKey: projectTasksQuery(name) })
      void queryClient.invalidateQueries({ queryKey: projectQuery(name) })

      return false
    } finally {
      setBusy(false)
    }
  }

  const add = async () => {
    const problem = taskTitleError(draft)

    if (problem) {
      setError(problem)

      return
    }

    const done = await send(
      () => ctx.rest(projectPath(name, '/tareas'), { method: 'POST', body: { titulo: taskTitle(draft) } }),
      'No se pudo añadir la tarea: el motor de Janitor no respondió.'
    )

    if (done) {
      setDraft('')
    }
  }

  const change = (card, body) =>
    send(
      () => ctx.rest(projectPath(name, `/tareas/${encodeURIComponent(card.id)}`), { method: 'PUT', body }),
      'No se pudo cambiar la tarea: el motor de Janitor no respondió.'
    )

  const rename = async () => {
    const problem = taskTitleError(editing?.titulo)

    if (problem) {
      setError(problem)

      return
    }

    if (await change(editing, { titulo: taskTitle(editing.titulo) })) {
      setEditing(null)
    }
  }

  const cardRow = card =>
    jsxs(
      'div',
      {
        style: D.session,
        children: [
          editing?.id === card.id
            ? jsxs('div', {
                style: S.field,
                children: [
                  jsx(Input, {
                    'aria-label': 'Título de la tarea',
                    disabled: busy,
                    onChange: event => setEditing({ ...editing, titulo: event.target.value }),
                    style: D.wide,
                    value: editing.titulo
                  }),
                  jsx(Button, { disabled: busy, onClick: () => void rename(), size: 'sm', children: 'Guardar el título' }),
                  jsx(Button, { disabled: busy, onClick: () => setEditing(null), size: 'sm', variant: 'secondary', children: 'Cancelar' })
                ]
              })
            : jsx('span', { style: { ...S.text, wordBreak: 'break-word' }, children: card.titulo }),
          jsxs('div', {
            style: S.actions,
            children: [
              ...board.columns
                .filter(column => column.id !== card.columna)
                .map(column =>
                  jsx(
                    Button,
                    {
                      disabled: busy,
                      onClick: () => void change(card, { columna: column.id }),
                      size: 'sm',
                      variant: 'secondary',
                      children: `Mover a «${column.titulo}»`
                    },
                    `mover:${column.id}`
                  )
                ),
              editing?.id === card.id
                ? null
                : jsx(
                    Button,
                    {
                      disabled: busy,
                      onClick: () => setEditing({ id: card.id, titulo: card.titulo }),
                      size: 'sm',
                      variant: 'secondary',
                      children: 'Cambiar el título'
                    },
                    'titulo'
                  ),
              jsx(
                Button,
                { disabled: busy, onClick: () => void change(card, { archivada: true }), size: 'sm', variant: 'secondary', children: 'Archivar' },
                'archivar'
              ),
              canAssign(card, cardAssignments(tasks.data, card.id)) && assigning !== card.id
                ? jsx(
                    Button,
                    { disabled: busy, onClick: () => setAssigning(card.id), size: 'sm', children: 'Asignar a un agente…' },
                    'asignar'
                  )
                : null
            ]
          }),
          assigning === card.id
            ? jsx(TaskAssign, {
                card,
                ctx,
                name,
                onClose: () => setAssigning(null),
                onDone: done => {
                  setAssigning(null)
                  refreshed(done?.tareas)
                },
                options
              })
            : null,
          ...cardAssignments(tasks.data, card.id)
            .slice(0, 1)
            .map(job => jsx(TaskJob, { ctx, job, name, now, onChanged: refreshed, profiles }, `trabajo:${job.id}`))
        ]
      },
      `tarea:${card.id}`
    )

  return jsxs('div', {
    style: D.section,
    children: [
      jsx('h2', { style: S.group, children: 'Tareas' }),
      jsx('p', {
        style: S.help,
        children:
          'Una lista para ti. Ninguna tarea se ejecuta sola: solo si la asignas a un agente del equipo, que trabaja en ' +
          'segundo plano en una copia de Git fuera de tu carpeta. Revisas su cambio y lo integras tú; nada se aplica al ' +
          'proyecto. La lista se guarda en Janitor, no dentro del proyecto, y si retiras la adopción se conserva hasta ' +
          'que lo adoptes de nuevo.'
      }),
      allowed ? null : jsx('p', { style: S.note, children: tasksNote(detail.situacion) }),
      allowed
        ? jsxs('div', {
            style: S.field,
            children: [
              jsx(Input, {
                'aria-label': 'Nueva tarea',
                disabled: busy,
                onChange: event => setDraft(event.target.value),
                placeholder: 'Qué hay que hacer',
                style: { maxWidth: '420px' },
                value: draft
              }),
              jsx(Button, { disabled: busy, onClick: () => void add(), size: 'sm', children: 'Añadir tarea' })
            ]
          })
        : null,
      allowed && tasks.isPending ? jsx('p', { style: S.help, children: 'Leyendo las tareas…' }) : null,
      allowed && tasks.isError
        ? jsx('p', { style: S.error, children: restDetail(tasks.error) || 'No se pudieron leer las tareas.' })
        : null,
      ...(allowed && tasks.data
        ? board.columns.map(column =>
            jsxs(
              'div',
              {
                style: { display: 'flex', flexDirection: 'column', gap: '2px' },
                children: [
                  jsx('h3', { style: S.name, children: `${column.titulo} (${column.cards.length})` }),
                  column.cards.length === 0 ? jsx('p', { style: S.help, children: 'Ninguna.' }) : null,
                  ...column.cards.map(cardRow)
                ]
              },
              `columna:${column.id}`
            )
          )
        : []),
      allowed && board.archived.length > 0
        ? jsx('div', {
            style: S.actions,
            children: jsx(Button, {
              disabled: busy,
              onClick: () => setShowArchived(!showArchived),
              size: 'sm',
              variant: 'secondary',
              children: showArchived ? 'Ocultar las archivadas' : `Ver las archivadas (${board.archived.length})`
            })
          })
        : null,
      ...(allowed && showArchived
        ? board.archived.map(card =>
            jsxs(
              'div',
              {
                style: D.session,
                children: [
                  jsx('span', { style: { ...S.meta, wordBreak: 'break-word' }, children: card.titulo }),
                  jsx('div', {
                    style: S.actions,
                    children: jsx(Button, {
                      disabled: busy,
                      onClick: () => void change(card, { archivada: false }),
                      size: 'sm',
                      variant: 'secondary',
                      children: 'Recuperar'
                    })
                  })
                ]
              },
              `archivada:${card.id}`
            )
          )
        : []),
      error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
    ]
  })
}

// --- Skills del proyecto (F8-16) ------------------------------------------------
// The repo's skills never reach an agent straight from the repo: Janitor serves a copy
// the user approved here (janitor/proyectos/skills.py). Only the user approves; the
// agent has no command or tool for it.

const projectSkillsQuery = name => ['plugin:janitor', 'proyecto-skills', name]

export const SKILLS_WARNINGS = [
  'En el chat, el agente solo carga estas skills en sesiones abiertas en esta carpeta. Fuera de ella, un agente del ' +
    'equipo puede cargarlas desde un trabajo programado, las skills precargadas de una sesión o la skill automática ' +
    'de un canal, y el trabajo programado lo puede crear el propio agente sin que tú escribas nada. Siempre la copia ' +
    'aprobada, nunca el repositorio. Si eso te parece demasiado, no las apruebes.',
  'Un script de una skill puede llamar a otros archivos del repositorio. Janitor congela la copia de la skill, ' +
    'no el resto del repo: lo que esos archivos hagan después de un git pull no lo revisa nadie más que tú.',
  'El contenido de estas skills, como todo lo que el agente lee, viaja al proveedor de IA que tengas elegido. ' +
    'Si hay algo que no quieres mandar fuera, no lo apruebes.'
]

const SKILLS_STATES = {
  sin_skills: { label: 'Sin skills', variant: 'outline', text: 'El repositorio de este proyecto no trae skills.' },
  sin_aprobar: {
    label: 'Sin aprobar',
    variant: 'outline',
    text: 'El repositorio trae skills, pero ningún agente las usa hasta que las revises y las apruebes.'
  },
  aprobadas: {
    label: 'Aprobadas',
    variant: 'default',
    text: 'Los agentes del equipo usan la copia que aprobaste.'
  },
  por_revisar: {
    label: 'Por revisar',
    variant: 'destructive',
    text:
      'Las skills del repositorio cambiaron desde que las aprobaste. Se sigue usando la copia aprobada, intacta: ' +
      'lo nuevo no llega a ningún agente hasta que lo revises y lo apruebes.'
  }
}

export function skillsStateView(estado) {
  return SKILLS_STATES[estado] ?? SKILLS_STATES.sin_aprobar
}

export function skillsNote(situacion) {
  return situacion === 'por_revisar'
    ? 'Acepta la ficha de nuevo para revisar y aprobar las skills de este proyecto. Mientras tanto no se sirve ninguna.'
    : 'Adopta el proyecto para poder revisar y aprobar sus skills.'
}

/** One line per file of a skill: path, size and whether it can be run. */
export function skillFileLine(file) {
  return [file.ruta, sizeText(file.tamano) || '0 B', file.ejecutable ? 'ejecutable' : ''].filter(Boolean).join(' · ')
}

/** What an approval would copy, what it leaves out and why, and whether anything stops it. */
export function skillsReview(payload) {
  const all = Array.isArray(payload?.skills) ? payload.skills : []
  const blockers = [
    ...(Array.isArray(payload?.via_nativa) ? payload.via_nativa : []),
    ...(payload?.bloqueo ? [payload.bloqueo] : [])
  ]
  const approvable = all.filter(skill => skill.aprobable)

  return {
    approvable,
    rejected: all.filter(skill => !skill.aprobable),
    loose: Array.isArray(payload?.rechazos) ? payload.rechazos : [],
    blockers,
    canApprove: blockers.length === 0 && approvable.length > 0
  }
}

export function skillRejection(skill) {
  return skill.oculta_por
    ? `Oculta: ${skill.oculta_por} tiene el mismo nombre y gana, como en el motor.`
    : (skill.rechazos ?? []).join('; ')
}

function ProjectSkills({ ctx, detail, name }) {
  const queryClient = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // The answer being reviewed, frozen when the review opens: what is approved is exactly what was
  // shown (every file and both warnings), even if the list is read again underneath.
  const [reviewing, setReviewing] = useState(null)
  const [withdrawing, setWithdrawing] = useState(false)
  const allowed = detail.situacion === 'adoptado'

  const query = useQuery({
    queryKey: projectSkillsQuery(name),
    queryFn: () => ctx.rest(projectPath(name, '/skills'), { timeoutMs: LIST_TIMEOUT_MS }),
    enabled: allowed,
    retry: false
  })
  const data = query.data
  const review = skillsReview(data)
  const state = skillsStateView(data?.estado)

  const send = async (run, failed) => {
    setBusy(true)
    setError('')

    try {
      queryClient.setQueryData(projectSkillsQuery(name), await run())
      setReviewing(null)
      setWithdrawing(false)
    } catch (failure) {
      setError(restDetail(failure) || failed)
      // Usually the repo changed meanwhile: show what is there now, and ask for a new review.
      setReviewing(null)
      void queryClient.invalidateQueries({ queryKey: projectSkillsQuery(name) })
      void queryClient.invalidateQueries({ queryKey: projectQuery(name) })
    } finally {
      setBusy(false)
    }
  }

  const approve = () =>
    send(
      () => ctx.rest(projectPath(name, '/skills/aprobar'), { method: 'POST', body: { huella: reviewing.huella } }),
      'No se pudieron aprobar las skills: el motor de Janitor no respondió.'
    )

  const withdraw = () =>
    send(
      () => ctx.rest(projectPath(name, '/skills/aprobacion'), { method: 'DELETE' }),
      'No se pudo retirar la aprobación: el motor de Janitor no respondió.'
    )

  const skillBlock = (skill, withFiles) =>
    jsxs(
      'div',
      {
        style: D.session,
        children: [
          jsx('span', { style: S.name, children: skill.nombre }),
          jsx('span', { style: S.meta, children: skill.ruta }),
          skill.descripcion ? jsx('span', { style: S.text, children: skill.descripcion }) : null,
          skill.aprobable
            ? jsx('span', { style: S.meta, children: `Se serviría como ${skill.servido}` })
            : jsx('span', { style: S.error, children: `No se aprueba: ${skillRejection(skill)}` }),
          ...(withFiles ? (skill.archivos ?? []).map(file => jsx('span', { style: S.meta, children: skillFileLine(file) }, `archivo:${file.ruta}`)) : [])
        ]
      },
      `skill:${skill.ruta}`
    )

  const approved = Array.isArray(data?.aprobadas) ? data.aprobadas : []
  const shown = skillsReview(reviewing)

  return jsxs('div', {
    style: D.section,
    children: [
      jsxs('div', {
        style: S.head,
        children: [
          jsx('h2', { style: S.group, children: 'Skills del proyecto' }),
          allowed && data ? jsx(Badge, { variant: state.variant, children: state.label }) : null
        ]
      }),
      jsx('p', {
        style: S.help,
        children:
          'Janitor no carga las skills directamente del repositorio: sirve una copia que tú apruebas aquí. Un git pull ' +
          'no cambia lo que usan los agentes hasta que vuelvas a aprobar, y los cambios valen desde la siguiente sesión. ' +
          'Solo las tienen los agentes del equipo; ningún otro agente las recibe por ninguna vía.'
      }),
      allowed ? null : jsx('p', { style: S.note, children: skillsNote(detail.situacion) }),
      allowed && query.isPending ? jsx('p', { style: S.help, children: 'Leyendo las skills del repositorio…' }) : null,
      allowed && query.isError
        ? jsx('p', { style: S.error, children: restDetail(query.error) || 'No se pudieron leer las skills del repositorio.' })
        : null,
      allowed && data ? jsx('p', { style: S.note, children: state.text }) : null,
      allowed && data?.copia_alterada
        ? jsx('p', {
            style: S.error,
            children:
              'La copia aprobada ya no coincide con lo que aprobaste: Janitor deja de anunciar y de servir en el chat ' +
              'las skills de este proyecto. Revísalas y apruébalas otra vez. Ojo: esto detecta descuidos, no protege ' +
              'de quien escribe a propósito en la carpeta de Janitor.'
          })
        : null,
      allowed && data?.copia_perdida
        ? jsx('p', {
            style: S.error,
            children: 'La copia aprobada ya no está en el disco: no se sirve ninguna skill de este proyecto. Revísalas y apruébalas otra vez.'
          })
        : null,
      ...(allowed && data && review.blockers.length > 0
        ? [
            jsx('p', { style: S.error, children: 'No se puede aprobar ni servir ninguna skill de este proyecto mientras:' }),
            ...review.blockers.map((text, index) => jsx('p', { style: S.error, children: `· ${text}` }, `bloqueo:${index}`))
          ]
        : []),
      ...(allowed && approved.length > 0
        ? [
            jsx('h3', { style: S.name, children: `Aprobadas ahora (${approved.length})` }),
            ...approved.map(skill => jsx('span', { style: S.meta, children: skill.servido }, `aprobada:${skill.servido}`))
          ]
        : []),
      ...(allowed && data && !reviewing
        ? [
            jsx('h3', { style: S.name, children: `En el repositorio (${review.approvable.length + review.rejected.length})` }),
            ...[...review.approvable, ...review.rejected].map(skill => skillBlock(skill, false)),
            ...review.loose.map(item => jsx('span', { style: S.error, children: `${item.ruta}: ${item.motivo}` }, `suelto:${item.ruta}`))
          ]
        : []),
      ...(allowed && data && reviewing
        ? [
            jsx('h3', { style: S.name, children: 'Revisa lo que se va a copiar' }),
            ...shown.approvable.map(skill => skillBlock(skill, true)),
            shown.rejected.length > 0 || shown.loose.length > 0
              ? jsx('h3', { style: S.name, children: 'Lo que no se copia' })
              : null,
            ...shown.rejected.map(skill => skillBlock(skill, false)),
            ...shown.loose.map(item => jsx('span', { style: S.error, children: `${item.ruta}: ${item.motivo}` }, `suelto:${item.ruta}`)),
            ...SKILLS_WARNINGS.map((text, index) => jsx('p', { style: S.note, children: text }, `aviso:${index}`))
          ]
        : []),
      allowed && data
        ? jsxs('div', {
            style: S.actions,
            children: [
              !reviewing && review.canApprove && data.estado !== 'aprobadas'
                ? jsx(Button, { disabled: busy, onClick: () => setReviewing(data), size: 'sm', children: 'Revisar para aprobar' }, 'revisar')
                : null,
              reviewing
                ? jsx(Button, { disabled: busy, onClick: () => void approve(), size: 'sm', children: 'Sí, aprobar esta versión' }, 'aprobar')
                : null,
              reviewing
                ? jsx(
                    Button,
                    { disabled: busy, onClick: () => setReviewing(null), size: 'sm', variant: 'secondary', children: 'Cancelar' },
                    'cancelar-aprobar'
                  )
                : null,
              approved.length > 0 && !withdrawing && !reviewing
                ? jsx(
                    Button,
                    { disabled: busy, onClick: () => setWithdrawing(true), size: 'sm', variant: 'secondary', children: 'Retirar la aprobación' },
                    'retirar-skills'
                  )
                : null,
              withdrawing
                ? jsx(
                    Button,
                    {
                      disabled: busy,
                      onClick: () => void withdraw(),
                      size: 'sm',
                      variant: 'destructive',
                      children: 'Sí, retirar (la copia va a la papelera de Janitor)'
                    },
                    'confirmar-retirar-skills'
                  )
                : null,
              withdrawing
                ? jsx(
                    Button,
                    { disabled: busy, onClick: () => setWithdrawing(false), size: 'sm', variant: 'secondary', children: 'Cancelar' },
                    'cancelar-retirar-skills'
                  )
                : null,
              jsx(
                Button,
                {
                  disabled: busy,
                  onClick: () => {
                    setReviewing(null)
                    void queryClient.invalidateQueries({ queryKey: projectSkillsQuery(name) })
                  },
                  size: 'sm',
                  variant: 'secondary',
                  children: 'Volver a leer el repositorio'
                },
                'releer-skills'
              )
            ]
          })
        : null,
      error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
    ]
  })
}

// --- Obreros en la vista del proyecto (F8-19) -----------------------------------
// Read-only, one block per agent of the project's team (backend:
// janitor/desktop_plugin/obreros.py, de_proyecto). Nothing here changes anything: the
// function is switched on in the Obreros screen, and authorizing folders, sending,
// cancelling and copies stay in the terminal (open decisions of the owner).

const projectWorkersQuery = name => ['plugin:janitor', 'proyecto-obreros', name]

/** The agent the Obreros screen opens on when it is reached from a project; used once. */
let requestedWorkersProfile = null

export function openWorkersFor(profile) {
  requestedWorkersProfile = isValidProfileName(profile) ? profile : null
  host.navigate(OBREROS_PATH)
}

function takeRequestedWorkersProfile() {
  const profile = requestedWorkersProfile

  requestedWorkersProfile = null

  return profile
}

/** The team's blocks are shown for a project with a team: adopted, or adopted and «por revisar». */
export function projectWorkersAllowed(situacion) {
  return situacion === 'adoptado' || situacion === 'por_revisar'
}

/** `text` as one shell word: single quotes, with each `'` closed, escaped and reopened. */
export function shellQuote(text) {
  return `'${String(text).replaceAll("'", "'\\''")}'`
}

/** The command the user runs to authorize (or withdraw) `folder` for `profile`'s agent. Shown, never run. */
export function authorizeCommand(profile, folder, verb = 'autorizar') {
  const who = profile === MAIN_PROFILE ? 'janitor' : `janitor -p ${profile}`

  return `${who} obreros ${verb} ${shellQuote(folder)}`
}

/**
 * Whether this agent may send this project's folder for review, through which entries,
 * and what a wider entry also lets through. `autorizada` is the engine's own verdict.
 */
export function authorizationView(profile, autorizacion, projectFolder) {
  const entries = (Array.isArray(autorizacion?.entradas) ? autorizacion.entradas : []).filter(
    e => e && typeof e.carpeta === 'string'
  )
  const own = entries.filter(e => e.tipo === 'proyecto')
  const wide = entries.filter(e => e.tipo === 'contiene')
  const parts = entries.filter(e => e.tipo === 'parte')
  const authorized = autorizacion?.autorizada === true
  // The engine also refuses some folders even when they are listed (root, home, credentials).
  const listed = typeof autorizacion?.en_la_lista === 'boolean' ? autorizacion.en_la_lista : authorized
  const refusal = typeof autorizacion?.rechazo === 'string' && autorizacion.rechazo ? autorizacion.rechazo : ''
  const lines = []
  const warnings = []

  for (const e of own) {
    lines.push(`Autorizada la carpeta de este proyecto: ${e.carpeta}`)
  }

  for (const e of wide) {
    lines.push(`Autorizada porque lo está ${e.carpeta}, que contiene este proyecto.`)
    warnings.push(
      e.todos_los_proyectos
        ? `${e.carpeta} es la carpeta de proyectos o una que la contiene: autoriza para revisión todos tus proyectos ` +
            'de una vez, también los que añadas después, no solo este. Para limitarlo, retírala en tu terminal ' +
            `(${authorizeCommand(profile, e.carpeta, 'retirar')}) y autoriza solo la carpeta de cada proyecto.`
        : `${e.carpeta} autoriza para revisión todo lo que tiene dentro, no solo este proyecto.`
    )
  }

  for (const e of parts) {
    lines.push(`Solo está autorizada una parte: ${e.carpeta}. El proyecto entero no.`)
  }

  if (Number.isInteger(autorizacion?.total_entradas) && autorizacion.total_entradas > entries.length) {
    lines.push('Hay más carpetas autorizadas que afectan a este proyecto; todas, en la pantalla Obreros.')
  }

  if (refusal) {
    lines.push(
      listed
        ? `Autorizada, pero el motor la rechazará al enviar: ${refusal}`
        : `Esta carpeta no se puede dar a un obrero: ${refusal}`
    )
  } else if (!authorized) {
    lines.push(
      'Este agente no puede pedir una revisión de este proyecto. Solo tú puedes autorizarlo, en tu terminal: ' +
        authorizeCommand(profile, projectFolder)
    )
  }

  let badge = { label: 'Sin autorizar para revisión', variant: 'outline' }

  if (listed && refusal) {
    badge = { label: 'Autorizada, pero el motor la rechazará', variant: 'destructive' }
  } else if (authorized) {
    badge = wide.length > 0 && own.length === 0
      ? { label: 'Autorizado por una carpeta más amplia', variant: 'warn' }
      : { label: 'Autorizado para revisión', variant: 'success' }
  }

  return { badge, lines, warnings }
}

function WorkerCopies({ copies, total }) {
  if (copies.length === 0) {
    return jsx('p', { style: S.help, children: 'Ninguna copia de trabajo sale de este proyecto.' })
  }

  return jsxs('div', {
    style: S.list,
    children: [
      ...copies.map(c =>
        jsxs(
          'div',
          {
            style: D.session,
            children: [
              jsx('span', { style: S.name, children: `Copia ${c.id}` }),
              jsx('span', {
                style: S.meta,
                children: `Commit base ${String(c.base ?? '').slice(0, 12)} · rama ${c.rama}` + (c.programa ? ` · la usa ${programLabel(c.programa)}` : '')
              }),
              jsx('span', { style: S.meta, children: `Copia en: ${c.arbol}` })
            ]
          },
          `copia:${c.id}`
        )
      ),
      total > copies.length ? jsx('p', { style: S.help, children: `Se muestran ${copies.length} de ${total}. Todas: janitor obreros copia lista.` }) : null
    ]
  })
}

function AgentWorkers({ ctx, member, profiles, projectFolder, now }) {
  const agent = typeof member.agente === 'string' ? member.agente : ''
  const known = profiles.find(p => p.nombre === agent)
  const label = known ? profileLabel(known) : agent
  const head = jsxs('div', {
    style: S.head,
    children: [
      jsx('span', { style: S.name, children: member.rol ? `${label} — ${member.rol}` : label }),
      member.existe && !member.error
        ? jsx(Badge, { variant: member.activo ? 'success' : 'outline', children: member.activo ? 'Obreros activados' : 'Obreros desactivados' })
        : null
    ]
  })

  if (!member.existe) {
    return jsx('section', {
      style: S.row,
      'aria-label': `Obreros de ${label}`,
      children: [head, jsx('p', { style: S.note, children: 'Este agente ya no existe. Quítalo del equipo en «Equipo».' })]
    })
  }

  if (member.error) {
    return jsx('section', {
      style: S.row,
      'aria-label': `Obreros de ${label}`,
      children: [head, jsx('p', { style: { ...S.error, wordBreak: 'break-word' }, children: String(member.error) })]
    })
  }

  const auth = authorizationView(agent, member.autorizacion, projectFolder)
  const jobs = Array.isArray(member.trabajos) ? member.trabajos : []
  const total = Number.isInteger(member.total_trabajos) ? member.total_trabajos : jobs.length
  const copies = Array.isArray(member.copias) ? member.copias : []
  const valid = isValidProfileName(agent)

  return jsxs('section', {
    style: S.row,
    'aria-label': `Obreros de ${label}`,
    children: [
      head,
      member.activo
        ? null
        : jsx('p', { style: S.text, children: 'Desactivados: este agente no puede encargar nada a los obreros. Se activan en la pantalla Obreros.' }),
      valid
        ? jsx('div', {
            style: S.actions,
            children: jsx(Button, {
              onClick: () => openWorkersFor(agent),
              size: 'sm',
              variant: 'secondary',
              children: member.activo ? 'Abrir Obreros' : 'Abrir Obreros para activarlos'
            })
          })
        : null,
      jsxs('div', {
        style: S.head,
        children: [jsx('h3', { style: S.name, children: 'Revisión de este proyecto' }), jsx(Badge, { variant: auth.badge.variant, children: auth.badge.label })]
      }),
      ...auth.lines.map((line, index) => jsx('p', { style: S.meta, children: line }, `aut:${index}`)),
      ...auth.warnings.map((line, index) => jsx('p', { style: { ...S.note, wordBreak: 'break-word' }, role: 'note', children: line }, `aviso:${index}`)),
      jsx('h3', { style: S.name, children: 'Copias de trabajo de este proyecto' }),
      jsx(WorkerCopies, { copies, total: Number.isInteger(member.total_copias) ? member.total_copias : copies.length }),
      jsx('h3', { style: S.name, children: 'Trabajos en este proyecto' }),
      jobs.length && valid
        ? jsx('div', { style: S.list, children: jobs.map(job => jsx(JobRow, { ctx, job, now, profile: agent }, job.id)) })
        : jsx('p', { style: S.help, children: 'Este agente no tiene trabajos en este proyecto.' }),
      total > jobs.length
        ? jsx('p', { style: S.help, children: `Se muestran ${jobs.length} de ${total}, los más recientes. Los anteriores: janitor obreros lista.` })
        : null
    ]
  })
}

const positive = value => (typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : null)

/**
 * The project's own obreros preferences and its 24-hour spend, read-only (F8-18). They live
 * in Janitor's local state and only the user changes them, in the terminal; each agent
 * applies the lower of the project's limits and its own, and the spend adds up the team.
 */
export function projectWorkersPrefsLines(name, data) {
  const pref = data && typeof data.preferencias === 'object' && data.preferencias ? data.preferencias : {}
  const use = data && typeof data.uso === 'object' && data.uso ? data.uso : {}
  const lines = [
    `Preferencias de este proyecto, solo para leer: las cambia el usuario con janitor proyectos obreros ${shellQuote(name)}. La ficha no las cambia.`
  ]
  const worker = pref.obrero === 'claude' || pref.obrero === 'codex' ? programLabel(pref.obrero) : null

  lines.push(worker ? `Obrero preferido: ${worker}.` : 'Obrero preferido: ninguno; el agente elige en cada encargo.')
  lines.push(
    typeof pref.instrucciones === 'string' && pref.instrucciones.trim()
      ? `Instrucciones que se anteponen a cada encargo: ${pref.instrucciones.trim()}`
      : 'Instrucciones que se anteponen a cada encargo: ninguna.'
  )
  const limits = []
  const atOnce = positive(pref.trabajos_a_la_vez)
  const minutes = positive(pref.minutos_por_trabajo)
  const tokens = positive(pref.tope_tokens_dia)

  if (atOnce) {
    limits.push(`${atOnce} a la vez`)
  }

  if (minutes) {
    limits.push(`${minutes} minutos por trabajo`)
  }

  if (tokens) {
    limits.push(`${tokens} tokens en 24 horas`)
  }

  lines.push(
    limits.length
      ? `Topes del proyecto: ${limits.join(', ')}. Cada agente aplica el menor entre estos y los suyos.`
      : 'Sin topes propios: valen los de cada agente.'
  )
  const spent = Number.isInteger(use.tokens_ultimas_24h) ? use.tokens_ultimas_24h : null
  const running = Number.isInteger(use.en_marcha) ? use.en_marcha : null

  if (spent !== null && running !== null) {
    lines.push(
      `Gasto del proyecto en 24 horas, sumando los agentes del equipo (incluye tareas asignadas y obreros): ${spent} tokens${tokens ? ` de ${tokens}` : ''}; en marcha: ${running}.`
    )
  }

  const unread = Array.isArray(use.sin_leer) ? use.sin_leer.filter(a => typeof a === 'string') : []

  if (unread.length) {
    lines.push(`No se pudo leer el registro de obreros de: ${unread.join(', ')}; su gasto no está en la suma.`)
  }

  const unreadTasks = Array.isArray(use.tareas_sin_leer) ? use.tareas_sin_leer.filter(a => typeof a === 'string') : []

  if (unreadTasks.length) {
    lines.push(
      `No se pudo leer el registro de tareas asignadas (${unreadTasks.slice(0, 3).join(', ')}${unreadTasks.length > 3 ? '…' : ''}): sin él no se puede sumar el gasto, así que no se asignan tareas ni se envían obreros a un proyecto. Revisa ese archivo y sus permisos.`
    )
  }

  return lines
}

function ProjectWorkers({ ctx, detail, name, profiles }) {
  const allowed = projectWorkersAllowed(detail.situacion)

  const connection = useRestConnection()
  const remote = isRemoteConnection(connection.data)
  const local = connection.isSuccess === true && !remote

  // Reading the record runs no program, so the block may follow running jobs.
  const query = useQuery({
    queryKey: projectWorkersQuery(name),
    queryFn: () => ctx.rest(projectPath(name, '/obreros'), { timeoutMs: LIST_TIMEOUT_MS }),
    enabled: allowed && local,
    refetchInterval: PROJECTS_REFRESH_MS,
    refetchIntervalInBackground: false,
    retry: false
  })
  const data = query.data
  const members = Array.isArray(data?.agentes) ? data.agentes.filter(m => m && typeof m.agente === 'string') : []
  const now = Date.now() / 1000
  let body

  if (!allowed) {
    body = jsx('p', { style: S.note, children: 'Adopta el proyecto para ver aquí los obreros de su equipo.' })
  } else if (connection.isError) {
    body = jsx('p', { style: S.error, children: OBREROS_ERRORS.unreachable })
  } else if (!connection.isSuccess) {
    body = jsx('p', { style: S.help, children: 'Conectando con el motor de Janitor…' })
  } else if (remote) {
    body = jsx('p', { style: S.note, children: 'Obreros solo funciona cuando Janitor corre en este mismo equipo.' })
  } else if (query.isPending) {
    body = jsx('p', { style: S.help, children: 'Leyendo los obreros del equipo…' })
  } else if (query.isError && !data) {
    body = jsx('p', { style: S.error, children: obrerosErrorText(query.error) })
  } else {
    body = jsxs('div', {
      style: S.list,
      children: [
        jsx('div', {
          'aria-label': 'Preferencias de obreros del proyecto',
          children: projectWorkersPrefsLines(name, data).map((line, index) => jsx('p', { style: S.help, children: line }, `pref:${index}`))
        }),
        ...members.map(member =>
          jsx(AgentWorkers, { ctx, member, now, profiles, projectFolder: data.ruta ?? detail.ruta }, `obreros:${member.agente}`)
        )
      ]
    })
  }

  return jsxs('div', {
    style: D.section,
    'aria-label': 'Obreros',
    children: [
      jsx('h2', { style: S.group, children: 'Obreros' }),
      jsx('p', {
        style: S.help,
        children:
          'Lo que cada agente del equipo puede encargar a Claude Code y a Codex en este proyecto, y lo que ya encargó. ' +
          'Aquí solo se muestra: la función se activa en la pantalla Obreros; autorizar carpetas, cancelar trabajos y ' +
          'crear o retirar copias de trabajo se hace en la terminal con janitor obreros.'
      }),
      allowed
        ? jsx('p', {
            style: S.help,
            children:
              'Un trabajo cuenta como de este proyecto si Janitor lo apuntó en él al enviarlo; los anteriores, si el obrero ' +
              'revisó esta carpeta o trabajó en una copia de trabajo que sale de ella. Las consultas no usan ninguna ' +
              'carpeta: están solo en la pantalla Obreros.'
          })
        : null,
      body
    ]
  })
}

function ProjectDetail({ ctx, name }) {
  const queryClient = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [retiring, setRetiring] = useState(false)

  const query = useQuery({
    queryKey: projectQuery(name),
    queryFn: () => ctx.rest(projectPath(name), { timeoutMs: LIST_TIMEOUT_MS }),
    // The card can change on disk at any time (a `git pull`): what is on screen follows it.
    refetchInterval: PROJECTS_REFRESH_MS,
    refetchIntervalInBackground: false,
    retry: false
  })
  const detail = query.data
  const agents = useQuery({ queryKey: AGENTS_QUERY, queryFn: () => ctx.rest('/agentes'), retry: false })
  const profiles = Array.isArray(agents.data?.perfiles) ? agents.data.perfiles : [{ nombre: MAIN_PROFILE, principal: true }]
  const agentsState = Array.isArray(agents.data?.perfiles) ? 'listo' : agents.isError ? 'error' : 'cargando'

  const applied = fresh => {
    if (fresh) {
      queryClient.setQueryData(projectQuery(name), fresh)
    } else {
      void queryClient.invalidateQueries({ queryKey: projectQuery(name) })
    }

    void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY })
  }

  const act = async run => {
    setBusy(true)
    setError('')

    try {
      applied(await run())
    } catch (failure) {
      setError(restDetail(failure) || 'No se pudo completar: el motor de Janitor no respondió.')
      // The usual reason is that the card changed meanwhile: show what is there now.
      void queryClient.invalidateQueries({ queryKey: projectQuery(name) })
    } finally {
      setBusy(false)
      setRetiring(false)
    }
  }

  if (query.isPending) {
    return jsx('p', { style: S.help, children: 'Leyendo el proyecto…' })
  }

  if (!detail) {
    return jsx('p', {
      style: S.error,
      children: restDetail(query.error) || 'No se pudo leer el proyecto: el motor de Janitor no respondió.'
    })
  }

  const view = situacionView(detail.situacion)
  const adoption = adoptionView(detail)
  const git = detail.git

  return jsxs('div', {
    style: { ...S.list, gap: '16px' },
    children: [
      jsxs('div', {
        style: S.head,
        children: [
          jsx('h1', { style: S.title, children: detail.ficha?.nombre || detail.nombre }),
          jsx(Badge, { variant: view.variant, children: view.label })
        ]
      }),
      jsx('p', {
        style: S.meta,
        children: [detail.ruta, git ? git.rama || (git.commit ? `commit ${git.commit}` : 'repositorio') : 'sin Git'].join(' · ')
      }),
      jsxs('div', {
        style: D.section,
        children: [
          jsx('h2', { style: S.group, children: 'Lo que declara la ficha' }),
          jsx(CardSummary, { detail }),
          jsx(InstructionFiles, { files: Array.isArray(detail.instrucciones) ? detail.instrucciones : [] }),
          jsx('p', { style: S.note, children: adoption.text }),
          jsxs('div', {
            style: S.actions,
            children: [
              adoption.action
                ? jsx(
                    Button,
                    {
                      disabled: busy,
                      onClick: () =>
                        void act(() => ctx.rest(projectPath(name, '/adoptar'), { method: 'POST', body: { huella: detail.huella } })),
                      size: 'sm',
                      children: adoption.action
                    },
                    'adoptar'
                  )
                : null,
              adoption.canRetire && !retiring
                ? jsx(
                    Button,
                    { disabled: busy, onClick: () => setRetiring(true), size: 'sm', variant: 'secondary', children: 'Retirar la adopción' },
                    'retirar'
                  )
                : null,
              retiring
                ? jsx(
                    Button,
                    {
                      disabled: busy,
                      onClick: () =>
                        void act(async () => {
                          await ctx.rest(projectPath(name, '/adopcion'), { method: 'DELETE' })

                          return null
                        }),
                      size: 'sm',
                      variant: 'destructive',
                      children: 'Sí, retirar (no borra nada del disco)'
                    },
                    'confirmar-retirar'
                  )
                : null,
              retiring
                ? jsx(
                    Button,
                    { disabled: busy, onClick: () => setRetiring(false), size: 'sm', variant: 'secondary', children: 'Cancelar' },
                    'cancelar-retirar'
                  )
                : null
            ]
          }),
          error ? jsx('p', { style: S.error, role: 'alert', children: error }) : null
        ]
      }),
      detail.situacion !== 'sin_adoptar' ? jsx(ProjectTeam, { agentsState, ctx, detail, name, onSaved: applied, profiles }) : null,
      jsx(ProjectNewAgent, { agentsState, ctx, detail, name, onCreated: applied, profiles }),
      jsx(ProjectSessions, { ctx, detail, name, profiles }),
      jsx(ProjectTasks, { ctx, detail, name, profiles }),
      jsx(CardEditor, { ctx, detail, name, onSaved: applied, onStale: () => applied(null) }),
      jsx(ProjectSkills, { ctx, detail, name }),
      jsx(ProjectWorkers, { ctx, detail, name, profiles })
    ]
  })
}

/** Where the list of projects is, said on a project's page when none is picked. */
export function pickProjectText(portal) {
  return portal
    ? 'Elige un proyecto en «Proyectos», en la barra de navegación.'
    : 'Elige un proyecto en la pestaña Proyectos, junto a Sesiones.'
}

function makeProyectoPage(ctx, shell = { get: () => false, listen: () => () => {}, value: false }) {
  return function ProyectoPage() {
    const selected = useQuery({ queryKey: SELECTED_QUERY, queryFn: () => selectedProject, staleTime: Infinity })
    const name = selected.data ?? selectedProject
    // In the redesign the list is another page, not a tab beside this one: a way back to it.
    const portal = useValue(shell)
    const back = portal
      ? jsx('div', {
          style: S.actions,
          children: jsx(Button, { onClick: () => host.navigate(PROJECTS_PATH), size: 'sm', variant: 'ghost', children: '← Proyectos' })
        })
      : null

    return jsx('div', {
      style: S.scroll,
      children: jsxs('div', {
        style: S.page,
        children: [
          back,
          name ? jsx(ProjectDetail, { ctx, name }, name) : jsx('p', { style: S.help, children: pickProjectText(portal) })
        ]
      })
    })
  }
}

// --- Obreros (F7-09) -----------------------------------------------------------

export const OBREROS_PATH = '/obreros'
const OBREROS_QUERY = ['plugin:janitor', 'obreros']
const PROGRAMS_QUERY = ['plugin:janitor', 'obreros-programas']
const JOB_QUERY = ['plugin:janitor', 'obreros-trabajo']

/** Mirror of janitor.obreros.registro._ID (the backend checks it again). */
const JOB_ID_RE = /^\d{8}-\d{6}-[0-9a-f]{8}$/

export function isValidJobId(id) {
  return typeof id === 'string' && JOB_ID_RE.test(id)
}

/** REST path of one agent's obreros. Throws on a name that could leave the namespace. */
export function obrerosPath(profile) {
  if (!isValidProfileName(profile)) {
    throw new Error('perfil no válido')
  }

  return `/perfiles/${profile}/obreros`
}

/** REST path of one job. Throws on an id that could leave the namespace. */
export function jobPath(profile, id) {
  if (!isValidJobId(id)) {
    throw new Error('trabajo no válido')
  }

  return `${obrerosPath(profile)}/trabajos/${id}`
}

/** The programs keep their own names: the feature is «Obreros», never a brand. */
export const PROGRAM_NAMES = { claude: 'Claude Code', codex: 'Codex' }

export function programLabel(name) {
  return PROGRAM_NAMES[name] ?? String(name ?? '')
}

/** Badge of one program from the detection (`janitor obreros estado`). */
export function programBadge(program) {
  if (program?.disponible) {
    return { label: 'Se puede usar', variant: 'success' }
  }

  if (!program?.instalado) {
    return { label: 'No instalado', variant: 'outline' }
  }

  return program.sesion === false ? { label: 'Sin sesión', variant: 'warn' } : { label: 'Sin comprobar la sesión', variant: 'warn' }
}

const JOB_STATES = {
  en_cola: { label: 'En cola', variant: 'outline' },
  en_curso: { label: 'En curso', variant: 'warn' },
  terminado: { label: 'Terminado', variant: 'success' },
  fallido: { label: 'Falló', variant: 'destructive' },
  bloqueado: { label: 'Bloqueado', variant: 'destructive' },
  cancelado: { label: 'Cancelado', variant: 'outline' },
  caducado: { label: 'Se pasó de tiempo', variant: 'destructive' },
  perdido: { label: 'Perdido', variant: 'destructive' }
}

export function jobStateView(state) {
  return JOB_STATES[state] ?? { label: 'Desconocido', variant: 'outline' }
}

const MODES = { consulta: 'Consulta', revision: 'Revisión', construccion: 'Construcción' }

export function modeLabel(mode) {
  return MODES[mode] ?? 'Modo desconocido'
}

/** Seconds since the epoch of an ISO timestamp from the job record, or null. */
export function isoSeconds(text) {
  const ms = typeof text === 'string' ? Date.parse(text) : NaN

  return Number.isFinite(ms) ? ms / 1000 : null
}

/** "4 min 05 s"; '' when it cannot be told. A job still running counts until now. */
export function durationText(job, nowSeconds) {
  const start = isoSeconds(job?.inicio) ?? isoSeconds(job?.creado)
  const end = isoSeconds(job?.fin) ?? (job?.estado === 'en_curso' || job?.estado === 'en_cola' ? nowSeconds : null)

  if (start === null || end === null) {
    return ''
  }

  const total = Math.max(0, Math.round(end - start))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60

  if (h > 0) {
    return `${h} h ${String(m).padStart(2, '0')} min`
  }

  return m > 0 ? `${m} min ${String(s).padStart(2, '0')} s` : `${s} s`
}

/** One line under a job: program, mode, when and how long. */
export function jobMeta(job, nowSeconds) {
  const parts = [programLabel(job?.programa), modeLabel(job?.modo)]
  const when = relativeTime(isoSeconds(job?.creado), nowSeconds)
  const took = durationText(job, nowSeconds)

  if (when) {
    parts.push(when)
  }

  if (took) {
    parts.push(job?.fin ? `duró ${took}` : `lleva ${took}`)
  }

  return parts.join(' · ')
}

/** The daily token cap typed by the user: a positive whole number, or null. */
export function parseTokenCap(text) {
  const clean = String(text ?? '').trim()

  if (!/^\d{1,12}$/.test(clean)) {
    return null
  }

  const value = Number(clean)

  return value > 0 ? value : null
}

export function limitsText(topes) {
  if (!topes) {
    return ''
  }

  const cap = Number.isInteger(topes.tope_tokens_dia) ? `${topes.tope_tokens_dia} tokens al día` : 'sin tope de tokens fijado'

  return (
    `${topes.trabajos_a_la_vez} trabajos a la vez, ${topes.minutos_por_trabajo} minutos por trabajo, ${cap} ` +
    `(${topes.tokens_ultimas_24h ?? 0} usados en las últimas 24 horas).`
  )
}

const OBREROS_ERRORS = {
  404: 'Ese agente o ese trabajo ya no existe.',
  unreachable: 'No se pudo contactar con el motor de Janitor.'
}

/** The backend's own Spanish message when it gave one; a fixed one otherwise. */
export function obrerosErrorText(error) {
  return restDetail(error) || OBREROS_ERRORS[restStatus(error)] || OBREROS_ERRORS.unreachable
}

function ProgramRow({ program }) {
  const badge = programBadge(program)

  return jsxs('div', {
    style: S.row,
    'aria-label': programLabel(program.nombre),
    children: [
      jsxs('div', {
        style: S.head,
        children: [
          jsx('span', { style: S.name, children: programLabel(program.nombre) }),
          jsx(Badge, { variant: badge.variant, children: badge.label }),
          program.version ? jsx('span', { style: S.meta, children: `versión ${program.version}` }) : null
        ]
      }),
      // The detection's own Spanish sentence, with the reason and the fix when it cannot be used.
      jsx('p', { style: S.text, children: program.detalle })
    ]
  })
}

function ObrerosPrograms({ ctx, enabled }) {
  const queryClient = useQueryClient()
  const [checking, setChecking] = useState(false)
  const [error, setError] = useState('')

  // Detecting runs the user's programs: once when the screen asks (the backend keeps the
  // answer for five minutes) and again only on the button. Never on a timer.
  const query = useQuery({
    queryKey: PROGRAMS_QUERY,
    queryFn: () => ctx.rest('/obreros/programas', { timeoutMs: LIST_TIMEOUT_MS }),
    enabled,
    retry: false,
    staleTime: Infinity
  })

  const check = async () => {
    setChecking(true)
    setError('')

    try {
      const result = await ctx.rest('/obreros/programas', { method: 'POST', timeoutMs: LIST_TIMEOUT_MS })

      queryClient.setQueryData(PROGRAMS_QUERY, result)
      // The engine could not be told: the screen is right, a new chat may not be until a restart.
      setError(typeof result?.aviso === 'string' ? result.aviso : '')
    } catch (failure) {
      setError(obrerosErrorText(failure))
    } finally {
      setChecking(false)
    }
  }

  const programs = Array.isArray(query.data?.programas) ? query.data.programas : []
  let body

  if (query.isPending) {
    body = jsx('p', { style: S.help, children: 'Comprobando Claude Code y Codex en este equipo…' })
  } else if (query.isError && !query.data) {
    body = jsx('p', { style: S.error, children: obrerosErrorText(query.error) })
  } else {
    body = jsx('div', { style: S.list, children: programs.map(p => jsx(ProgramRow, { program: p }, p.nombre)) })
  }

  return jsxs('section', {
    style: D.section,
    'aria-label': 'Programas',
    children: [
      jsx('h2', { style: S.group, children: 'Programas' }),
      body,
      jsxs('div', {
        style: S.actions,
        children: [
          jsx(Button, {
            disabled: checking || !enabled,
            loading: checking,
            onClick: () => void check(),
            size: 'sm',
            variant: 'secondary',
            children: 'Comprobar de nuevo'
          }),
          query.data?.comprobado
            ? jsx('span', { style: S.meta, children: `Comprobado ${relativeTime(isoSeconds(query.data.comprobado), Date.now() / 1000)}.` })
            : null
        ]
      }),
      error ? jsx('p', { role: 'alert', style: S.error, children: error }) : null,
      jsx('p', {
        style: S.help,
        children: 'Para comprobarlos, Janitor ejecuta cada programa (su versión y si tienes la sesión iniciada). Nunca lee tus credenciales.'
      })
    ]
  })
}

function ObrerosActivation({ ctx, profile, payload, onChanged }) {
  const [capText, setCapText] = useState('')
  const [preview, setPreview] = useState(null) // { profile, aviso, tope_tokens_dia, vista } while the notice is on screen
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const shown = preview && preview.profile === profile ? preview : null
  const current = payload?.topes?.tope_tokens_dia

  const call = async (path, body) => {
    setPending(true)
    setError('')

    try {
      return await ctx.rest(path, { method: 'POST', body })
    } catch (failure) {
      setError(obrerosErrorText(failure))

      return null
    } finally {
      setPending(false)
    }
  }

  // Step 1: the backend sends the notice of `janitor obreros activar` and its fingerprint.
  const ask = async () => {
    const typed = capText.trim() ? parseTokenCap(capText) : null

    if (capText.trim() && typed === null) {
      setError('El tope de tokens tiene que ser un número entero mayor que 0.')

      return
    }

    if (typed === null && !Number.isInteger(current)) {
      setError('Escribe el tope de tokens al día antes de activar.')

      return
    }

    const result = await call(`${obrerosPath(profile)}/activar`, typed === null ? {} : { tope_tokens_dia: typed })

    if (result?.vista) {
      setPreview({ profile, aviso: result.aviso, tope_tokens_dia: result.tope_tokens_dia, vista: result.vista })
    }
  }

  // Step 2: only what was shown is activated (same notice, same cap).
  const confirm = async () => {
    const result = await call(`${obrerosPath(profile)}/activar`, {
      tope_tokens_dia: shown.tope_tokens_dia,
      vista: shown.vista,
      confirmar: true
    })

    setPreview(null)

    if (result?.activado) {
      onChanged(result)
    }
  }

  const deactivate = async () => {
    const result = await call(`${obrerosPath(profile)}/desactivar`, undefined)

    if (result) {
      onChanged(result)
    }
  }

  const children = [
    jsxs('div', {
      style: S.head,
      children: [
        jsx('h2', { style: { ...S.group, margin: 0 }, children: 'Función' }),
        jsx(Badge, { variant: payload?.activo ? 'success' : 'outline', children: payload?.activo ? 'Activada' : 'Desactivada' })
      ]
    }),
    jsx('p', { style: S.meta, children: limitsText(payload?.topes) })
  ]

  if (payload?.activo) {
    children.push(
      jsx('p', {
        style: S.text,
        children:
          'Este agente puede encargar trabajo a Claude Code y a Codex. Desactivar no detiene los trabajos en curso: siguen hasta ' +
          'terminar o hasta que los canceles en la terminal.'
      }),
      jsx('div', {
        style: S.actions,
        children: jsx(Button, { disabled: pending, loading: pending, onClick: () => void deactivate(), size: 'sm', variant: 'secondary', children: 'Desactivar' })
      })
    )
  } else if (shown) {
    children.push(
      jsx('pre', { style: D.quote, children: shown.aviso }),
      jsx('p', { style: S.text, children: `Tope: ${shown.tope_tokens_dia} tokens (entrada + salida) en 24 horas.` }),
      jsxs('div', {
        style: S.actions,
        children: [
          jsx(Button, { disabled: pending, loading: pending, onClick: () => void confirm(), size: 'sm', variant: 'default', children: 'He leído el aviso: activar' }),
          jsx(Button, { disabled: pending, onClick: () => setPreview(null), size: 'sm', variant: 'ghost', children: 'Cancelar' })
        ]
      })
    )
  } else {
    children.push(
      jsx('p', {
        style: S.text,
        children: 'Desactivada: este agente no puede encargar nada a los obreros. Antes de activarla verás el aviso de lo que implica.'
      }),
      jsxs('div', {
        style: S.actions,
        children: [
          jsx('span', { style: S.label, children: 'Tope de tokens al día' }),
          jsx(Input, {
            'aria-label': 'Tope de tokens al día',
            disabled: pending,
            inputMode: 'numeric',
            onChange: event => {
              setCapText(event.target.value)
              setError('')
            },
            placeholder: Number.isInteger(current) ? String(current) : 'por ejemplo, 200000',
            style: S.input,
            value: capText
          }),
          jsx(Button, { disabled: pending, loading: pending, onClick: () => void ask(), size: 'sm', variant: 'default', children: 'Activar…' })
        ]
      })
    )
  }

  if (error) {
    children.push(jsx('p', { role: 'alert', style: S.error, children: error }))
  }

  children.push(
    jsx('p', {
      style: S.help,
      children: 'El cambio se aplica en la próxima conversación de este agente; la que tengas abierta sigue igual.'
    })
  )

  return jsx('section', { style: D.section, 'aria-label': 'Función', children })
}

function JobRow({ ctx, profile, job, now }) {
  const [open, setOpen] = useState(false)
  const view = jobStateView(job.estado)
  const valid = isValidJobId(job.id)

  // Read-only: the record of the job, never its program. Asked only while it is open.
  const detail = useQuery({
    queryKey: [...JOB_QUERY, profile, valid ? job.id : ''],
    queryFn: () => ctx.rest(jobPath(profile, job.id)),
    enabled: open && valid,
    retry: false
  })
  const full = detail.data
  const negadas = Array.isArray(job.negadas) ? job.negadas.filter(n => typeof n === 'string') : []

  let result = null

  if (open) {
    if (detail.isPending) {
      result = jsx('p', { style: S.help, children: 'Leyendo el resultado…' })
    } else if (detail.isError) {
      result = jsx('p', { style: S.error, children: obrerosErrorText(detail.error) })
    } else {
      result = jsxs('div', {
        style: S.list,
        children: [
          // What the worker wrote is someone else's text: shown as plain text, never as markup.
          jsx('pre', { style: D.pre, children: typeof full?.respuesta === 'string' && full.respuesta ? full.respuesta : '(sin respuesta)' }),
          Number.isInteger(full?.tokens_entrada) || Number.isInteger(full?.tokens_salida)
            ? jsx('p', {
                style: S.meta,
                children:
                  `Tokens: ${full.tokens_entrada ?? 0} de entrada, ${full.tokens_salida ?? 0} de salida` +
                  (typeof full.coste_usd === 'number' ? ` · coste estimado ${full.coste_usd.toFixed(2)} USD` : '') +
                  '.'
              })
            : null,
          typeof full?.carpeta === 'string' && full.modo !== 'consulta' ? jsx('p', { style: S.meta, children: `Carpeta: ${full.carpeta}` }) : null
        ]
      })
    }
  }

  return jsxs('section', {
    style: S.row,
    'aria-label': `Trabajo ${job.id}`,
    children: [
      jsxs('div', {
        style: S.head,
        children: [
          jsx('span', { style: S.name, children: job.id }),
          jsx(Badge, { variant: view.variant, children: view.label }),
          job.pregunta ? jsx(Badge, { variant: 'warn', children: 'Pide una decisión tuya' }) : null,
          job.sin_confirmar === true ? jsx(Badge, { variant: 'warn', children: 'Sin confirmar' }) : null
        ]
      }),
      jsx('p', { style: S.meta, children: jobMeta(job, now) }),
      // Only the project view sends it: it reads without reconciling, so it says so instead.
      job.sin_confirmar === true
        ? jsx('p', {
            style: S.note,
            children:
              'Sin confirmar: el proceso que llevaba este trabajo ya no está en marcha. Abre la pantalla Obreros para actualizar su estado.'
          })
        : null,
      job.copia ? jsx('p', { style: S.meta, children: `Copia de trabajo: ${job.copia}` }) : null,
      job.anterior ? jsx('p', { style: S.meta, children: `Sigue la conversación del trabajo ${job.anterior}` }) : null,
      job.detalle ? jsx('p', { style: S.text, children: job.detalle }) : null,
      negadas.length ? jsx('p', { style: S.note, children: `Se le negaron permisos: ${negadas.join(', ')}.` }) : null,
      job.pregunta
        ? jsx('p', {
            style: S.note,
            children:
              'El obrero se detuvo porque necesita una decisión tuya: es la pregunta del final de su respuesta. Si lo encargó ' +
              `Janitor en un chat, contéstale allí; si lo enviaste tú desde la terminal, con janitor obreros reanudar ${job.id} --encargo ARCHIVO.json.`
          })
        : null,
      valid
        ? jsx('div', {
            style: S.actions,
            children: jsx(Button, {
              onClick: () => setOpen(!open),
              size: 'sm',
              variant: 'ghost',
              children: open ? 'Ocultar el resultado' : 'Ver el resultado'
            })
          })
        : null,
      result
    ]
  })
}

function ObrerosJobs({ ctx, profile, payload }) {
  const jobs = Array.isArray(payload?.trabajos) ? payload.trabajos : []
  const total = Number.isInteger(payload?.total_trabajos) ? payload.total_trabajos : jobs.length
  const now = Date.now() / 1000

  return jsxs('section', {
    style: D.section,
    'aria-label': 'Trabajos',
    children: [
      jsx('h2', { style: S.group, children: 'Trabajos' }),
      jobs.length
        ? jsx('div', { style: S.list, children: jobs.map(job => jsx(JobRow, { ctx, job, now, profile }, job.id)) })
        : jsx('p', { style: S.help, children: 'Este agente todavía no ha encargado ningún trabajo.' }),
      total > jobs.length
        ? jsx('p', { style: S.help, children: `Se muestran los ${jobs.length} más recientes de ${total}. Todos: janitor obreros lista.` })
        : null
    ]
  })
}

function ObrerosPlaces({ payload }) {
  const folders = Array.isArray(payload?.carpetas) ? payload.carpetas.filter(c => typeof c === 'string') : []
  const copies = Array.isArray(payload?.copias) ? payload.copias : []

  return jsxs('section', {
    style: D.section,
    'aria-label': 'Carpetas y copias',
    children: [
      jsx('h2', { style: S.group, children: 'Carpetas autorizadas para revisión' }),
      folders.length
        ? jsx('div', { style: S.list, children: folders.map(c => jsx('p', { style: S.meta, children: c }, c)) })
        : jsx('p', { style: S.help, children: 'Ninguna. Se autorizan en la terminal: janitor obreros autorizar CARPETA.' }),
      jsx('h2', { style: S.group, children: 'Copias de trabajo' }),
      copies.length
        ? jsx('div', {
            style: S.list,
            children: copies.map(c =>
              jsxs(
                'div',
                {
                  style: S.row,
                  children: [
                    jsx('span', { style: S.name, children: c.id }),
                    jsx('p', { style: S.meta, children: `Proyecto: ${c.origen}` }),
                    jsx('p', {
                      style: S.meta,
                      children: `Commit base ${String(c.base ?? '').slice(0, 12)} · rama ${c.rama}` + (c.programa ? ` · la usa ${programLabel(c.programa)}` : '')
                    }),
                    jsx('p', { style: S.meta, children: `Copia en: ${c.arbol}` })
                  ]
                },
                c.id
              )
            )
          })
        : jsx('p', { style: S.help, children: 'Ninguna. Se crean en la terminal: janitor obreros copia crear CARPETA.' })
    ]
  })
}

function makeObrerosPage(ctx) {
  return function ObrerosPage() {
    const queryClient = useQueryClient()
    const appProfile = useValue(host.state.profile)
    // Reached from a project's «Abrir Obreros»: on that agent, once; the selector still changes it.
    const [chosenProfile, setChosenProfile] = useState(takeRequestedWorkersProfile)
    const profile = chosenProfile ?? (isValidProfileName(appProfile) ? appProfile : MAIN_PROFILE)

    const connection = useRestConnection()
    const remote = isRemoteConnection(connection.data)
    const local = connection.isSuccess === true && !remote

    // Reading the record runs no program, so the list may follow running jobs.
    const query = useQuery({
      queryKey: [...OBREROS_QUERY, profile],
      queryFn: () => ctx.rest(obrerosPath(profile), { timeoutMs: LIST_TIMEOUT_MS }),
      enabled: local,
      refetchInterval: REFRESH_MS,
      refetchIntervalInBackground: false,
      retry: false
    })
    // The agent asked for from a project is gone: back to the usual agent, as if opened from the menu.
    if (chosenProfile !== null && query.isError && restStatus(query.error) === 404) {
      setChosenProfile(null)
    }

    const payload = query.data
    const profiles = Array.isArray(payload?.perfiles) ? payload.perfiles : [{ nombre: profile, principal: profile === MAIN_PROFILE }]

    let body

    if (connection.isError) {
      body = jsx('p', { style: S.error, children: OBREROS_ERRORS.unreachable })
    } else if (!connection.isSuccess) {
      body = jsx('p', { style: S.help, children: 'Conectando con el motor de Janitor…' })
    } else if (remote) {
      body = jsx('p', {
        style: S.note,
        children:
          'Obreros solo funciona cuando Janitor corre en este mismo equipo. Ahora la app está conectada a un Janitor de otra ' +
          'máquina: los programas de esa máquina no son los tuyos.'
      })
    } else if (query.isPending) {
      body = jsx('p', { style: S.help, children: 'Leyendo los obreros de este agente…' })
    } else if (query.isError && !payload) {
      body = jsxs('div', {
        style: S.list,
        children: [
          jsx('p', { style: S.error, children: obrerosErrorText(query.error) }),
          jsx('div', {
            style: S.actions,
            children: jsx(Button, {
              onClick: () => {
                setChosenProfile(MAIN_PROFILE)
                void queryClient.invalidateQueries({ queryKey: OBREROS_QUERY })
              },
              size: 'sm',
              variant: 'secondary',
              children: 'Volver al principal'
            })
          })
        ]
      })
    } else {
      body = jsxs('div', {
        style: S.list,
        children: [
          jsx(ProfileSelect, { lockedText: '', onChange: setChosenProfile, profiles, value: profile }),
          jsx(ObrerosActivation, {
            ctx,
            onChanged: result => queryClient.setQueryData([...OBREROS_QUERY, profile], { ...payload, ...result }),
            payload,
            profile
          }),
          jsx(ObrerosJobs, { ctx, payload, profile }),
          jsx(ObrerosPlaces, { payload })
        ]
      })
    }

    return jsx('div', {
      style: S.scroll,
      children: jsxs('div', {
        style: S.page,
        children: [
          jsx('h1', { style: S.title, children: 'Obreros' }),
          jsx('p', {
            style: S.lead,
            children:
              'Claude Code y Codex, los programas de código que ya tienes instalados y con tu sesión. Un agente de Janitor puede ' +
              'encargarles consultas, revisiones y construcciones en copias de trabajo. Aquí ves si se pueden usar, si la función ' +
              'está activada en cada agente y qué trabajos hicieron.'
          }),
          local ? jsx(ObrerosPrograms, { ctx, enabled: local }) : null,
          body,
          jsx('p', {
            style: S.help,
            children:
              'Los trabajos los encarga el agente desde el chat. Cancelar uno, autorizar carpetas y crear o retirar copias de ' +
              'trabajo se hace en la terminal con janitor obreros.'
          })
        ]
      })
    })
  }
}

export default {
  id: PLUGIN_ID,
  name: 'Janitor',
  description: 'Pantallas Servicios, Skills, Plantillas, Obreros y Proyectos de Janitor.',
  register(ctx) {
    const ServiciosPage = makeServiciosPage(ctx)
    const SkillsPage = makeSkillsPage(ctx)
    const AgentsPage = makeAgentsPage(ctx)
    const ObrerosPage = makeObrerosPage(ctx)
    const shell = shellAtom(fn => ctx.onDispose?.(fn))
    const ProyectosPane = makeProyectosPane(ctx)
    const ProyectosList = makeProyectosPane(ctx, { page: true })
    const ProyectoPage = makeProyectoPage(ctx, shell)

    // The page of the project picked in the list. No navigation entry: it is reached from the list.
    ctx.register({
      id: 'proyecto-page',
      area: ROUTES_AREA,
      data: { path: PROJECT_PATH },
      render: () => jsx(ProyectoPage, {})
    })

    // «Proyectos»: a third tab next to Sesiones and Bots in the classic shell (stacked into the
    // sessions zone at every boot, like upstream's Bots pane), a page with its row in the
    // redesign's navigation. Re-placed when the user switches shells.
    const placement = {
      pane: () => jsx(ProyectosPane, {}),
      page: () => jsx(ProyectosList, {})
    }
    let removeProjects = null
    const placeProjects = portal => {
      if (typeof removeProjects === 'function') {
        removeProjects()
      }

      removeProjects = ctx.registerMany(projectsPlacement(portal, placement))
    }

    placeProjects(shell.get())
    ctx.onDispose?.(shell.listen(placeProjects))

    ctx.registerMany([
      {
        id: 'servicios-page',
        area: ROUTES_AREA,
        data: { path: PAGE_PATH },
        render: () => jsx(ServiciosPage, {})
      },
      {
        id: 'servicios-nav',
        area: SIDEBAR_NAV_AREA,
        order: 60,
        data: { codicon: 'server-process', label: 'Servicios', path: PAGE_PATH }
      },
      {
        id: 'servicios-open',
        area: PALETTE_AREA,
        data: {
          id: 'janitor.servicios.open',
          label: 'Abrir Servicios',
          keywords: ['servicios', 'aplicativos', 'docker', 'honcho', 'n8n', 'whatsapp', 'waha'],
          run: () => host.navigate(PAGE_PATH)
        }
      },
      {
        id: 'skills-page',
        area: ROUTES_AREA,
        data: { path: SKILLS_PATH },
        render: () => jsx(SkillsPage, {})
      },
      {
        id: 'skills-nav',
        area: SIDEBAR_NAV_AREA,
        order: 61,
        data: { codicon: 'extensions', label: 'Skills', path: SKILLS_PATH }
      },
      {
        id: 'skills-open',
        area: PALETTE_AREA,
        data: {
          id: 'janitor.skills.open',
          label: 'Abrir Skills',
          keywords: ['skills', 'habilidades', 'catálogo', 'agente'],
          run: () => host.navigate(SKILLS_PATH)
        }
      },
      {
        id: 'agentes-page',
        area: ROUTES_AREA,
        data: { path: AGENTS_PATH },
        render: () => jsx(AgentsPage, {})
      },
      {
        id: 'agentes-nav',
        area: SIDEBAR_NAV_AREA,
        order: 62,
        data: { codicon: 'organization', label: 'Plantillas', path: AGENTS_PATH }
      },
      {
        id: 'agentes-open',
        area: PALETTE_AREA,
        data: {
          id: 'janitor.agentes.open',
          label: 'Abrir Plantillas',
          keywords: ['agentes', 'plantillas', 'especialista', 'investigador', 'perfil'],
          run: () => host.navigate(AGENTS_PATH)
        }
      },
      {
        id: 'obreros-page',
        area: ROUTES_AREA,
        data: { path: OBREROS_PATH },
        render: () => jsx(ObrerosPage, {})
      },
      {
        id: 'obreros-nav',
        area: SIDEBAR_NAV_AREA,
        order: 63,
        data: { codicon: 'tools', label: 'Obreros', path: OBREROS_PATH }
      },
      {
        id: 'obreros-open',
        area: PALETTE_AREA,
        data: {
          id: 'janitor.obreros.open',
          label: 'Abrir Obreros',
          keywords: ['obreros', 'claude code', 'codex', 'trabajos', 'programas'],
          run: () => host.navigate(OBREROS_PATH)
        }
      },
      {
        id: 'proyectos-open',
        area: PALETTE_AREA,
        data: {
          id: 'janitor.proyectos.open',
          label: 'Abrir Proyectos',
          keywords: ['proyectos', 'carpeta', 'repositorio', 'adoptar', 'equipo'],
          run: () =>
            shell.get()
              ? host.navigate(PROJECTS_PATH)
              : host.revealPane?.(`${PLUGIN_ID}:${PROJECTS_PANE_ID}`)
        }
      }
    ])
  }
}
