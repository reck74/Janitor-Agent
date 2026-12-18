// P21: the version the Janitor app shows and carries is Janitor's, in its
// display form (`1.0.4-janitor.1`, janitor/version.py), not upstream's.
//
// Since Hermes v1.0 three sources reach the screen (sidebar «v…», Ajustes →
// Acerca de, the macOS About panel):
//   - the connected backend: main.ts resolveHermesVersion() reads the
//     gateway's /api/health `displayVersion`, which for this fork is the PEP 440
//     version of pyproject.toml (`1.0.4+janitor.1`, hermes_cli/version_info.py,
//     touchpoint `version`): P21-version-display turns it into the display form;
//   - this machine's install: local-runtime-version.ts parses the launcher's
//     `--version`, whose first line the engine prints as `THE JANITOR v…`
//     (touchpoint `banner`, directive #12), already in display form; upstream
//     only reads `Hermes Agent v…`, so P21-local-version reads both;
//   - without an engine (first launch, install screen), app.getVersion(): the
//     build sets extraMetadata.version (scripts/build.mjs) to the display form
//     of pyproject.toml's [project].version, which electron-builder also stamps
//     on the Windows installer/.exe and the macOS Info.plist.
// The app↔engine contract (brand/compat.mjs, P13) compares integers from
// janitor/desktop-compat.json, never this version.
//
// janitorDisplayVersion is injected into main.ts as its own source text
// (Function#toString): it must stay self-contained.

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..')

/** janitor/version.py display_version: the FIRST `+` becomes `-`. */
export function janitorDisplayVersion(raw) {
  return typeof raw === 'string' ? raw.replace('+', '-') : raw
}

/** `version` of the [project] table of a pyproject.toml text (basic or literal string). */
export function pyprojectVersion(text) {
  let inProject = false

  for (const line of text.split(/\r?\n/)) {
    const header = line.match(/^\s*\[\s*([^\]]+?)\s*\]\s*(#.*)?$/)

    if (header) {
      inProject = header[1] === 'project'
      continue
    }

    if (!inProject) continue

    const entry = line.match(/^\s*version\s*=\s*(?:"([^"\\]*)"|'([^']*)')\s*(#.*)?$/)

    if (entry) return entry[1] ?? entry[2]
  }

  throw new Error('pyproject.toml: no version = "..." in the [project] table')
}

// semver 2.0.0 (electron-builder rejects anything else as `version`).
const SEMVER_RE =
  /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$/

/** The version this build gives the app: display form of pyproject.toml's, semver-checked. */
export function janitorAppVersion(repoRoot = REPO_ROOT) {
  const file = path.join(repoRoot, 'pyproject.toml')
  const version = janitorDisplayVersion(pyprojectVersion(fs.readFileSync(file, 'utf8')))

  if (!SEMVER_RE.test(version)) {
    throw new Error(`${file}: version ${JSON.stringify(version)} is not semver in its display form`)
  }

  return version
}

export const APP_VERSION_PATCHES = [
  {
    id: 'P21-version-display-fn',
    purpose: 'Define janitorDisplayVersion (janitor/version.py display_version) next to resolveHermesVersion',
    file: 'electron/main.ts',
    find: 'function resolveHermesVersion(scope: { connectionId?: string; profile?: string } = {}): Promise<string> {\n',
    replace:
      '// Janitor build (P21): the engine\'s PEP 440 version in its display form (janitor/version.py).\n' +
      `${janitorDisplayVersion.toString()}\n\n` +
      'function resolveHermesVersion(scope: { connectionId?: string; profile?: string } = {}): Promise<string> {\n',
    count: 1
  },
  {
    id: 'P21-version-display',
    purpose: 'Sidebar / About: the backend version as the user reads it (1.0.4-janitor.1, not 1.0.4+janitor.1)',
    file: 'electron/main.ts',
    find: '  return resolveGatewayVersion(path => handleHermesApiRequest({ ...scope, path, timeoutMs: 5000 }))\n',
    replace:
      '  return resolveGatewayVersion(path => handleHermesApiRequest({ ...scope, path, timeoutMs: 5000 })).then(janitorDisplayVersion)\n',
    count: 1
  },
  {
    id: 'P21-local-version',
    purpose: "About: this machine's engine version from `--version`, whose banner line is `THE JANITOR v…` (touchpoint banner)",
    file: 'electron/local-runtime-version.ts',
    find: '  const match = output.match(/^\\s*Hermes Agent\\s+([^\\s(]+)/m)\n',
    replace:
      '  // Janitor build (P21): the engine prints `THE JANITOR v<display version>` (touchpoint banner).\n' +
      '  const match = output.match(/^\\s*(?:Hermes Agent|THE JANITOR)\\s+([^\\s(]+)/m)\n',
    count: 1
  }
]
