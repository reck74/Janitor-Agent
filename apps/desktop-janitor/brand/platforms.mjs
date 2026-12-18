// P20 (tasks F6-04a-e, plan phase 6; re-anchored on Hermes v1.0.4 in F10-41):
// Windows and macOS builds with the Janitor brand. Directive #17: exact
// anchors over apps/desktop, applied at build time and reverted afterwards.
//
//   P20-home-windows* ~/.janitor on Windows too (no %LOCALAPPDATA%\hermes, no
//                     registry HERMES_HOME, no legacy ~/.hermes), like the
//                     launcher (janitor/home.py). Since v1.0 every caller
//                     reads the home from electron/data-paths.mjs; P1 rewrites
//                     its POSIX default. HERMES_HOME and
//                     HERMES_DESKTOP_USER_DATA_DIR are checked before, unchanged.
//   P20-aumid         Windows AppUserModelID = the builder appId, which
//                     electron-builder writes into the Start Menu shortcut.
//   P20-exe-identity  Version strings rcedit stamps onto Janitor.exe (Task
//                     Manager, file properties).
//   P20-mac-roles     Spanish labels for the role items of the application
//                     menu (only built on macOS): Electron labels roles in English.
//                     The Window menu moved to electron/window-menu.ts.
//   P20-about-skew    Spanish note in the About panel when the app build is stale.
//   P20-git-home      scripts/install.ps1 puts Git in pm's store, <home>\tools\git-*
//                     (HERMES_RUNTIME_DIR, else <home>\tools), not in
//                     %LOCALAPPDATA%\hermes\tools: resolveGitBinary scans the
//                     Janitor store first, through upstream's own bundled-tools
//                     slot (toolsDirGitBinaries). Every upstream candidate stays,
//                     in its order.
// Retired in F10-41: P20-git-for-windows and the Git Bash candidates
// (findGitBash, find-git-bash.ts): v1.0.4 no longer looks for Git Bash.

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const BUILDER_CONFIG = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'electron-builder.janitor.json')

/** The Janitor appId (electron-builder.janitor.json); the AUMID must equal it. */
export function janitorAppId(file = BUILDER_CONFIG) {
  const appId = JSON.parse(fs.readFileSync(file, 'utf8')).appId

  if (typeof appId !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9.-]*$/.test(appId)) {
    throw new Error(`${file}: appId must be a reverse-DNS id, got ${JSON.stringify(appId)}`)
  }

  return appId
}

export const EXE_IDENTITY = {
  ProductName: 'Janitor',
  FileDescription: 'Janitor',
  CompanyName: 'Janitor Agent'
}

// [role, Spanish label (TypeScript expression), expected count, file].
// `quit` appears in the macOS and the other-platform branches of main.ts,
// `minimize` in both branches of window-menu.ts; the other-platform Close item
// is a labelled click item there (literals.mjs).
export const MENU_ROLE_LABELS = [
  ['services', "'Servicios'"],
  ['hide', '`Ocultar ${APP_NAME}`'],
  ['hideOthers', "'Ocultar otros'"],
  ['unhide', "'Mostrar todo'"],
  ['quit', '`Salir de ${APP_NAME}`', 2],
  ['undo', "'Deshacer'"],
  ['redo', "'Rehacer'"],
  ['cut', "'Cortar'"],
  ['copy', "'Copiar'"],
  ['paste', "'Pegar'"],
  ['pasteAndMatchStyle', "'Pegar con el mismo estilo'"],
  ['delete', "'Eliminar'"],
  ['selectAll', "'Seleccionar todo'"],
  ['showSubstitutions', "'Mostrar sustituciones'"],
  ['toggleTextReplacement', "'Sustitución de texto'"],
  ['forceReload', "'Forzar recarga'"],
  ['togglefullscreen', "'Pantalla completa'"],
  ['minimize', "'Minimizar'", 2, 'electron/window-menu.ts'],
  ['zoom', "'Zoom'", 1, 'electron/window-menu.ts'],
  ['front', "'Traer todo al frente'", 1, 'electron/window-menu.ts']
]

export function platformPatches(appId = janitorAppId()) {
  const identityFind = "      ProductName: 'Hermes',\n      FileDescription: 'Hermes',\n      CompanyName: 'Nous Research',\n"
  const identityReplace = Object.entries(EXE_IDENTITY)
    .map(([key, value]) => `      ${key}: ${JSON.stringify(value).replace(/"/g, "'")},\n`)
    .join('')

  return [
    {
      id: 'P20-home-windows',
      purpose: 'Windows default home: %LOCALAPPDATA%\\hermes → %USERPROFILE%\\.janitor (data-paths.mjs platformDefaultHermesHome)',
      file: 'electron/data-paths.mjs',
      find:
        "  if (platform === 'win32') {\n" +
        "    const base = (env.LOCALAPPDATA || '').trim() || path.win32.join(home, 'AppData', 'Local')\n" +
        "    return path.win32.join(base, 'hermes') + suffix\n" +
        '  }\n',
      replace:
        "  if (platform === 'win32') {\n" +
        '    // Janitor build (F6-04a): %USERPROFILE%\\.janitor, like the launcher (janitor/home.py).\n' +
        "    return path.win32.join(home, '.janitor') + suffix\n" +
        '  }\n',
      count: 1
    },
    {
      id: 'P20-home-windows-registry',
      purpose: 'Windows home: a registry HERMES_HOME belongs to an upstream install, never read',
      file: 'electron/data-paths.mjs',
      find:
        "  if (platform === 'win32' && env.HERMES_HOME === undefined) {\n" +
        '    // Explorer can miss setx changes. An explicit empty value opts out of that fallback.\n' +
        '    const registryHome = readWindowsHome()\n' +
        '    if (registryHome) {\n' +
        '      return normalizeHermesHomeRoot(registryHome, paths)\n' +
        '    }\n' +
        '  }\n',
      replace: "  // Janitor build (F6-04a): no registry HERMES_HOME, it is an upstream install's.\n",
      count: 1
    },
    {
      id: 'P20-home-windows-legacy',
      purpose: 'Windows home: no fallback to a legacy ~/.hermes when ~/.janitor does not exist yet',
      file: 'electron/data-paths.mjs',
      find:
        '  // Keep the legacy migration for ordinary installs, not isolated suffix runs.\n' +
        "  if (platform === 'win32' && !env.HERMES_DATA_DIR_SUFFIX) {\n" +
        "    const legacy = paths.join(home, '.hermes')\n" +
        '    if (!directoryExists(defaultHome) && directoryExists(legacy)) {\n' +
        '      return legacy\n' +
        '    }\n' +
        '  }\n',
      replace: "  // Janitor build (F6-04a): ~/.hermes belongs to an upstream install, never a legacy Janitor home.\n",
      count: 1
    },
    {
      id: 'P20-aumid',
      purpose: 'Windows AppUserModelID: com.nousresearch.hermes → the Janitor appId (Start Menu shortcut, notifications)',
      file: 'electron/main.ts',
      find: "  app.setAppUserModelId(IDENTITY_APP_NAME ? PRODUCT_IDENTITY.appId : 'com.nousresearch.hermes')\n",
      replace: `  app.setAppUserModelId('${appId}') // Janitor build (F6-04b): = electron-builder.janitor.json appId\n`,
      count: 1
    },
    {
      id: 'P20-exe-identity',
      purpose: 'Janitor.exe version strings stamped by rcedit: Hermes / Nous Research → Janitor',
      file: 'scripts/set-exe-identity.mjs',
      find: identityFind,
      replace: identityReplace,
      count: 1
    },
    ...MENU_ROLE_LABELS.map(([role, label, count = 1, file = 'electron/main.ts']) => ({
      id: `P20-mac-roles#${role}`,
      purpose: `Application menu role ${role}: Spanish label`,
      file,
      find: `{ role: '${role}' }`,
      replace: `{ role: '${role}', label: ${label} }`,
      count
    })),
    {
      id: 'P20-about-skew',
      purpose: 'About panel: stale app build note in Spanish',
      file: 'electron/main.ts',
      find: '— app build out of date, update the desktop app`',
      replace: '— la app está desactualizada, actualiza la app de escritorio`',
      count: 1
    },
    {
      id: 'P20-git-home',
      purpose: "resolveGitBinary (Windows): git.exe from the Janitor pm store <home>\\tools\\git-* first, before %LOCALAPPDATA%\\hermes",
      file: 'electron/main.ts',
      find: '  const candidates = windowsGitCandidates(windowsGitEnv(process.env, bundledPayload(process.resourcesPath)?.toolsDir), {\n',
      replace:
        '  // Janitor build (P20-git-home): scripts/install.ps1 puts Git in pm\'s store of the Janitor\n' +
        '  // home (HERMES_RUNTIME_DIR, else <home>\\tools), scanned in the bundled-tools slot.\n' +
        '  const janitorToolsDir = bundledPayload(process.resourcesPath)?.toolsDir ?? (process.env.HERMES_RUNTIME_DIR || path.join(HERMES_HOME, \'tools\'))\n' +
        '  const candidates = windowsGitCandidates(windowsGitEnv(process.env, janitorToolsDir), {\n',
      count: 1
    }
  ]
}
