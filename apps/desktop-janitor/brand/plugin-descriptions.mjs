// Spanish descriptions of the agent plugins Capacidades ▸ Plugins lists
// (F10-49b, owner decision 2026-12-18; directive #17). The backend sends each
// plugin's own description: a bundled plugin's `plugin.yaml` (English, and it
// may say Hermes) and, for the `janitor` entry point, the Summary of the
// package (pyproject `description`, «The self-improving AI agent…»). The app
// swaps it by plugin id when it reads the list (src/store/agent-plugins.ts
// normalizeAgentPluginRow); an id not in the table keeps its own text.
//
// scripts/plugin-descriptions.test.mjs fails, naming the ids, when upstream
// adds or renames a bundled plugin (plugins/*/plugin.yaml, or the app's
// MANAGEABLE_BUNDLED_KEYS) without an entry here, and when an entry no longer
// matches a plugin.

export const PLUGIN_DESCRIPTIONS = {
  'disk-cleanup':
    'Lleva la cuenta de los archivos temporales que dejan las sesiones (scripts de prueba, salidas temporales, ' +
    'registros de cron) y los limpia solo. Funciona con hooks del plugin: el agente no tiene que hacer nada.',
  'security-guidance':
    'Añade un aviso de seguridad al resultado de las herramientas que escriben archivos cuando el contenido nuevo ' +
    'tiene patrones peligrosos conocidos (pickle.load, yaml.load, eval(, os.system, dangerouslySetInnerHTML, ' +
    'verify=False, ECB, XXE, inyección en GitHub Actions…). Son 25 reglas tomadas de claude-plugins-official de ' +
    'Anthropic (Apache-2.0). No bloquea nada: el archivo se escribe y el aviso le llega al modelo en el turno ' +
    'siguiente para que se corrija.',
  janitor:
    'Lo que convierte el motor en Janitor: el agente habla en español, conoce tus proyectos adoptados y las skills ' +
    'que les aprobaste, dirige a tus programas de código cuando se lo pides y `/update` actualiza Janitor desde ' +
    'cualquier chat. En la app añade las pantallas Servicios, Skills, Plantillas, Obreros y Proyectos.'
}

/** The literal patch (P8) that makes the app show PLUGIN_DESCRIPTIONS instead of the backend's text. */
export const PLUGIN_DESCRIPTION_PATCHES = {
  'src/store/agent-plugins.ts': [
    [
      'export const normalizeAgentPluginRow = (row: AgentPluginRow): AgentPluginRow => ({\n' +
        '  ...row,\n' +
        '  servers: row.servers ?? []\n' +
        '})',
      '// Janitor build (F10-49b): Spanish descriptions of the plugins Capacidades lists, by id\n' +
        '// (apps/desktop-janitor/brand/plugin-descriptions.mjs); any other id keeps its own.\n' +
        `const JANITOR_PLUGIN_DESCRIPTIONS: Record<string, string> = ${JSON.stringify(PLUGIN_DESCRIPTIONS, null, 2)}\n\n` +
        'export const normalizeAgentPluginRow = (row: AgentPluginRow): AgentPluginRow => ({\n' +
        '  ...row,\n' +
        '  description: JANITOR_PLUGIN_DESCRIPTIONS[row.key ?? row.name] ?? JANITOR_PLUGIN_DESCRIPTIONS[row.name] ?? row.description,\n' +
        '  servers: row.servers ?? []\n' +
        '})'
    ]
  ]
}
