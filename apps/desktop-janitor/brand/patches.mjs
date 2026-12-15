// Structural build patches P1-P5 (plan section 4.2, directive #17), P13,
// the app↔engine contract gate (F1-21a, brand/compat.mjs), and P14, the slash
// palette in Spanish (F1-19, brand/palette.mjs; before P10/P6 so the catalog
// guard also sees the skill rows it adds to es.ts), and P15-P17, the fixes from
// the first real install (F1-26, brand/install-boot.mjs).
// Anchors are exact source text of apps/desktop; `count` is the exact number
// of matches expected. A mismatch fails the build naming the patch id.

import { compatPatches } from './compat.mjs'
import { INSTALL_BOOT_PATCHES } from './install-boot.mjs'
import { palettePatches } from './palette.mjs'

export const STRUCTURAL_PATCHES = [
  // P1, P20-home-windows: the app's home is resolved once, in data-paths.mjs
  // (main-hermes-home.ts, entry.ts, backend-env.ts, updater-process.ts and
  // ssh-connection.ts all read it from there).
  {
    id: 'P1-home',
    purpose: 'Default HERMES_HOME on macOS/Linux: ~/.hermes → ~/.janitor (data-paths.mjs platformDefaultHermesHome)',
    file: 'electron/data-paths.mjs',
    find: "  return path.posix.join(home, '.hermes') + suffix\n",
    replace: "  return path.posix.join(home, '.janitor') + suffix // Janitor build (P1): the launcher's home, janitor/home.py\n",
    count: 1
  },
  {
    // F10-52: upstream gives an inherited HERMES_HOME priority over the default,
    // so a user who exports it for their Hermes made the Janitor app resolve,
    // install into (bootstrap --hermes-home) and start in ~/.hermes. Like the
    // installer (scripts/install.sh) and the launcher (janitor/home.py), the app
    // now ignores an inherited HERMES_HOME unless it names the Janitor home (or
    // one of its profiles, which the resolver folds into the root). Explicit
    // isolation keeps working: HERMES_HOME together with
    // HERMES_DESKTOP_USER_DATA_DIR (upstream's e2e harness, smoke-packaged.mjs),
    // HERMES_DESKTOP_USER_DATA_DIR alone (<dir>/hermes-home) and
    // HERMES_DATA_DIR_SUFFIX (~/.janitor<suffix>).
    id: 'P1-inherited-home',
    purpose: 'An inherited HERMES_HOME (a Hermes install\'s) never moves the app off ~/.janitor; explicit test isolation still sets it',
    file: 'electron/data-paths.mjs',
    find: '  if (env.HERMES_HOME) {\n    return normalizeHermesHomeRoot(env.HERMES_HOME, paths)\n  }\n',
    replace:
      '  if (env.HERMES_HOME) {\n' +
      '    // Janitor build (P1-inherited-home): HERMES_HOME counts only inside an explicit sandbox\n' +
      '    // (HERMES_DESKTOP_USER_DATA_DIR) or when it already names the Janitor home.\n' +
      '    const inheritedHome = normalizeHermesHomeRoot(env.HERMES_HOME, paths)\n' +
      '    const janitorHome = normalizeHermesHomeRoot(platformDefaultHermesHome(home, env, platform), paths)\n' +
      "    const fold = value => (platform === 'win32' ? value.toLowerCase() : value)\n" +
      '    if (env.HERMES_DESKTOP_USER_DATA_DIR || fold(inheritedHome) === fold(janitorHome)) {\n' +
      '      return inheritedHome\n' +
      '    }\n' +
      '  }\n',
    count: 1
  },
  {
    id: 'P2-installer-source',
    purpose: 'First-run installer download: NousResearch/hermes-agent → reck74/Janitor-Agent',
    file: 'electron/bootstrap-runner.ts',
    find: 'https://raw.githubusercontent.com/NousResearch/hermes-agent/${ref}/scripts/${scriptName}',
    replace: 'https://raw.githubusercontent.com/reck74/Janitor-Agent/${ref}/scripts/${scriptName}',
    count: 1
  },
  {
    id: 'P2-repair-pin',
    purpose:
      'Repair of an existing checkout also downloads install.sh/install.ps1 at the packaged commit and passes --commit/-Commit (upstream follows the branch)',
    file: 'electron/bootstrap-runner.ts',
    find:
      '    const pinCommit = !existingCheckout\n' +
      '\n' +
      '    if (existingCheckout && installStamp && installStamp.commit) {\n' +
      '      emit({\n' +
      "        type: 'log',\n" +
      '        line:\n' +
      '          `[bootstrap] existing checkout detected at ${activeRoot}; ` +\n' +
      '          `not pinning to packaged install stamp ${installStamp.commit.slice(0, 12)}`\n',
    replace:
      '    // Janitor build (P2-repair-pin): repository, installer and engine stay on the commit of\n' +
      '    // this app\'s signed release, on a repair too (plan Fase 10, D1). isPinnedCommit still\n' +
      '    // drops an all-zero fallback stamp, which then follows the branch as upstream does.\n' +
      '    const pinCommit = true\n' +
      '\n' +
      '    if (existingCheckout && installStamp && installStamp.commit) {\n' +
      '      emit({\n' +
      "        type: 'log',\n" +
      '        line:\n' +
      '          `[bootstrap] existing checkout detected at ${activeRoot}; ` +\n' +
      '          `repairing it at packaged install stamp ${installStamp.commit.slice(0, 12)}`\n',
    count: 1
  },
  // P3: the local backend (`gateway ensure --json`, `--tui --resume`, …) runs
  // through Janitor on both of upstream's routes: the installation launcher
  // pm publishes in the checkout (<root>/.hermes/bin/hermes[.exe|.cmd]), with
  // its own `--run-module janitor.cli` (what upstream's default-plugins
  // preflight and Janitor's .hermes/bin/janitor fallback use), and a source
  // checkout's Python with `-m janitor.cli`.
  {
    id: 'P3-backend-module',
    purpose: 'Backend entry point: python -m hermes_cli.main → python -m janitor.cli (HERMES_DESKTOP_HERMES_ROOT, dev checkout)',
    file: 'electron/source-backend.ts',
    find: "    args: ['-m', 'hermes_cli.main', ...args],\n",
    replace: "    args: ['-m', 'janitor.cli', ...args], // Janitor build (P3)\n",
    count: 1
  },
  {
    id: 'P3-backend-launcher',
    purpose: 'Installed runtime (~/.janitor/hermes-agent): <launcher> --run-module janitor.cli <args>, not upstream hermes_cli.main',
    file: 'electron/source-backend.ts',
    find: '    args: [...args],\n',
    replace: "    args: ['--run-module', 'janitor.cli', ...args], // Janitor build (P3): the launcher runs Janitor\n",
    count: 1
  },
  {
    id: 'P3-backend-launcher-probe',
    purpose: 'The installed runtime is usable only if Janitor answers --version through the same launcher',
    file: 'electron/source-backend.ts',
    find: "    await execProbe(command, ['--version'], {\n",
    replace: "    await execProbe(command, ['--run-module', 'janitor.cli', '--version'], { // Janitor build (P3)\n",
    count: 1
  },
  {
    id: 'P3-no-user-bin-hermes',
    purpose: 'Never adopt the install behind an upstream `hermes` published in ~/.local/bin (or <home>\\bin) as the backend',
    file: 'electron/backend-resolution.ts',
    find: '  const discovery: UserLauncherDiscovery = discoverUserLauncherInstall(isWindows, hermesHome)\n',
    replace:
      '  // Janitor build (P3-no-user-bin-hermes): a published `hermes` launcher belongs to an\n' +
      '  // upstream Hermes install (Janitor publishes none, plan Fase 10 D2); repair instead.\n' +
      '  const discovery: UserLauncherDiscovery = { found: null, timedOut: null }\n',
    count: 1
  },
  {
    id: 'P3-ownership-matcher',
    purpose: 'Orphan-backend reaping recognises `-m janitor.cli serve` command lines',
    file: 'electron/backend-ownership.ts',
    find: '(?:hermes(?:\\.exe)?|hermes_cli\\.main|hermes_cli[/\\\\]main\\.py)',
    replace: '(?:hermes(?:\\.exe)?|hermes_cli\\.main|hermes_cli[/\\\\]main\\.py|janitor\\.cli)',
    count: 1
  },
  {
    id: 'P4-locale',
    purpose: 'Default UI language: en → es',
    file: 'src/i18n/languages.ts',
    find: "export const DEFAULT_LOCALE: BundledLocale = 'en'",
    replace: "export const DEFAULT_LOCALE: BundledLocale = 'es'",
    count: 1
  },
  {
    id: 'P5-app-name',
    purpose: 'APP_NAME default (app.setName, macOS menu, About, HUD title): Hermes → Janitor',
    file: 'electron/main.ts',
    find: "const APP_NAME: string = IDENTITY_APP_NAME || process.env.HERMES_DESKTOP_APP_NAME || 'Hermes'",
    replace: "const APP_NAME: string = IDENTITY_APP_NAME || process.env.HERMES_DESKTOP_APP_NAME || 'Janitor'",
    count: 1
  },
  {
    id: 'P5-window-titles',
    purpose: 'BrowserWindow titles: Hermes → Janitor',
    file: 'electron/main.ts',
    find: "    title: 'Hermes',",
    replace: "    title: 'Janitor',",
    count: 4
  },
  {
    id: 'P5-html-title',
    purpose: 'index.html <title>',
    file: 'index.html',
    find: '<title>Hermes</title>',
    replace: '<title>Janitor</title>',
    count: 1
  },
  {
    id: 'P5-html-lang',
    purpose: 'index.html document language',
    file: 'index.html',
    find: '<html lang="en">',
    replace: '<html lang="es">',
    count: 1
  },
  // Contract number read from janitor/desktop-compat.json when this module loads.
  ...compatPatches(),
  ...palettePatches(),
  // F1-26: first real install (brand/install-boot.mjs): P15 boot wait, P16 probe home, P17 stage labels.
  ...INSTALL_BOOT_PATCHES
]
