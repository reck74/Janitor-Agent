// P19 (task F1-28, plan decision 2.10): the Janitor app follows the release
// channel, not `main`.
//
// Users receive tagged versions only. The release workflow fast-forwards the
// `stable` branch to every published `v…` tag, and everything that installs or
// updates follows that branch. Its name lives in janitor/release_channel.py
// (RELEASE_BRANCH); the build reads it from there, so there is one source of
// truth for the engine and the app.
//
// Upstream's updater keeps the branch the checkout is on (a `stable` install
// stays on `stable`, a developer's branch stays on that branch). Since v1.0.4
// the check runs in Python (hermes_cli/source_check.py), which heals a branch
// origin no longer publishes to `main`: that healing is upstream engine code,
// outside this build (see the F10-42 report). The Janitor build makes the
// defaults (no updates.json, no stamp branch), the manual command and the
// "commits behind" label follow the channel.

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..')
export const RELEASE_CHANNEL_FILE = path.join('janitor', 'release_channel.py')

const BRANCH_RE = /^[A-Za-z0-9][A-Za-z0-9._/-]*$/

/** RELEASE_BRANCH from janitor/release_channel.py (one `RELEASE_BRANCH = "…"` line). */
export function readReleaseBranch(repoRoot = REPO_ROOT) {
  const file = path.join(repoRoot, RELEASE_CHANNEL_FILE)
  const matches = [...fs.readFileSync(file, 'utf8').matchAll(/^RELEASE_BRANCH\s*=\s*["']([^"'\n]+)["']\s*$/gm)]

  if (matches.length !== 1) {
    throw new Error(`${file}: expected exactly one RELEASE_BRANCH = "<branch>" line, found ${matches.length}`)
  }

  const branch = matches[0][1]

  if (!BRANCH_RE.test(branch) || branch.includes('..')) {
    throw new Error(`${file}: RELEASE_BRANCH ${JSON.stringify(branch)} is not a plain branch name`)
  }

  return branch
}

export function releaseChannelPatches(branch = readReleaseBranch()) {
  // readReleaseBranch guarantees a plain branch name: no quote can appear.
  const quoted = `'${branch}'`

  return [
    {
      id: 'P19-default-update-branch',
      purpose: `Self-update default branch (no updates.json, branch reset): main → ${branch} (janitor/release_channel.py)`,
      file: 'electron/main.ts',
      find: "const DEFAULT_UPDATE_BRANCH = 'main'\n",
      replace: `const DEFAULT_UPDATE_BRANCH = ${quoted} // Janitor build (P19): the release channel, janitor/release_channel.py\n`,
      count: 1
    },
    {
      id: 'P19-manual-command-branch',
      purpose: 'manual update command: `janitor update` (directive 13); --branch only off the channel',
      file: 'electron/updater/checkout.ts',
      find: "  return currentBranch && currentBranch !== 'HEAD' && currentBranch !== 'main'\n    ? `hermes update --branch ${currentBranch}`\n    : 'hermes update'\n",
      replace: `  return currentBranch && currentBranch !== 'HEAD' && currentBranch !== ${quoted} // Janitor build (P19)\n    ? \`janitor update --branch \${currentBranch}\`\n    : 'janitor update'\n`,
      count: 1
    },
    {
      id: 'P19-bootstrap-fallback-branch',
      purpose: `First-run install from a non-git build (all-zero stamp, no branch): fetch install.sh from ${branch}, not main`,
      file: 'electron/bootstrap-runner.ts',
      find: "const FALLBACK_BRANCH = 'main'\n",
      replace: `const FALLBACK_BRANCH = ${quoted} // Janitor build (P19): the release channel\n`,
      count: 1
    },
    {
      id: 'P19-stamp-fallback-branch',
      purpose: `install-stamp.json of a non-git build: branch ${branch}, not main`,
      file: 'scripts/write-build-stamp.mjs',
      find: 'export const FALLBACK_BRANCH = "main"\n',
      replace: `export const FALLBACK_BRANCH = ${quoted} // Janitor build (P19): the release channel\n`,
      count: 1
    },
    {
      id: 'P19-backend-behind-label',
      purpose: 'the backend\'s "commits behind" line names the channel, not main',
      file: 'src/lib/version-status.ts',
      find: "pendingLines({ available, behind, branch: client ? branch : 'main', copy, latestTag, rollback, stable })",
      replace: `pendingLines({ available, behind, branch: client ? branch : ${quoted}, copy, latestTag, rollback, stable })`,
      count: 1
    }
  ]
}

export const RELEASE_CHANNEL_PATCHES = releaseChannelPatches()
