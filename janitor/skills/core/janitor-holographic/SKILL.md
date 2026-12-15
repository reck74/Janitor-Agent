---
name: janitor-holographic
description: "Memoria local holographic: instalar, comprobar y deshacer."
version: 1.0.0
author: Janitor Agent
license: MIT
platforms: [linux, macos, windows]

metadata:
  hermes:
    tags: [memory, holographic, local-setup, plugin]
    category: devops
    related_skills: [janitor-honcho]
---

# Janitor Holographic Skill

Installs holographic — the optional local memory level — when the user asks for it: a fact
store in one SQLite file per profile, with keyword search, trust scores and entity recall.
No server, no Docker, no API key, no network once installed (its optional online features,
search by meaning and rescoring, stay off). The user talks; you run the script. The base
memory stays Hermes' built-in memory (`MEMORY.md`, `USER.md`) until this skill finishes
successfully. It never runs `sudo`, never deletes a fact store and never removes the plugin.

holographic is not part of the engine: it is the plugin `holographic` of Hermes' plugin
catalog, third-party code (maintainer `itpartypattaya`, not Nous Research), from
`github.com/itpartypattaya/hermes-plugin-holographic`. Janitor installs only that entry, at
the commit the script pins (`plugin.pin`, version 0.41.0), never the catalog's browser or
any other plugin.

## When to Use

- "Install / activate holographic", "I want local memory", "memory without Docker or cloud".
- "Is holographic working?", "turn holographic off", "go back to the normal memory".

Not for: Honcho (`janitor-honcho`), deleting stored facts (see Pitfalls; never do it),
tuning holographic's own settings (`plugins.hermes-memory-store` in `config.yaml`: the user
edits them, or ask before changing one).

## Prerequisites

- `HERMES_HOME` set (the agent's `terminal` exports the active profile's home).
- Linux, macOS or Windows. Run the script with `python3` (Windows: `python`); it re-launches
  itself with the engine's interpreter when the one that started it cannot import the engine.
- For the download: `git` and access to GitHub (`install-plugin` runs
  `janitor plugins install holographic --ref <commit> --no-deps`). `activate` then prepares the
  plugin's Python packages (`numpy`, `snowballstemmer`) through the engine; a package the engine
  already has is not downloaded again.

## How to Run

All steps run one script with the `terminal` tool:

```bash
S=${HERMES_SKILL_DIR}/scripts/holographic_setup.py
python3 $S preflight          # read-only
python3 $S install-plugin     # download the plugin (pinned commit, disabled)
python3 $S activate           # prepare its packages, then memory.provider: holographic
python3 $S verify             # read-only: what the next session will load
python3 $S rollback           # back to the built-in memory; keeps every fact
```

- stdout: one JSON document (`ok`, and `reason` when `ok` is false). stderr: Spanish
  progress lines. Exit 0 ok, 1 refused/failed, 2 `HERMES_HOME` unset.
- `install-plugin` and `activate` may take a few minutes on a slow connection: run them with
  `terminal(background=true, notify=true)` and wait with `process(action="wait")`.

## Quick Reference

| Command | Writes | Guarantees |
|---|---|---|
| `preflight` | nothing | plugin installed or not, at the pinned commit or not, current provider |
| `install-plugin` | `plugins/holographic` in the profile (engine's install record) | pinned commit, checked after the download (`plugin_not_at_pin` otherwise); disabled; `config.yaml` untouched; a plugin already there is left as it is |
| `activate` | the engine's Python environment (packages), then `config.yaml` `memory.provider` | refuses a plugin at another commit unless the user accepted it; a failed package step leaves `config.yaml` as it was; records the previous provider |
| `verify` | nothing | `ok` only if the next session loads holographic from this profile |
| `rollback` | `config.yaml` `memory.provider` (removed: built-in memory) | facts, settings and plugin stay on disk |

Preflight keys you act on: `recommendation` (`install`, `activate`, `already-active`,
`repair`, `turned-off`, `not-at-pin`, `blocked`), `blockers[]`, `plugin.installed`, `plugin.at_pin`,
`plugin.revision`, `download.*`, `memory.provider`, `data.db_path`, `data.exists`,
`engine.turned_off`, `engine.dependencies`.

Blocker → what to tell the user (they run any system command themselves):

| Blocker | Action |
|---|---|
| `git_missing` | The download needs `git`; the user installs it (Windows: Git for Windows) |
| `janitor_command_missing`, `hermes_runtime_missing` | The engine was not found: the install is broken; tell the user to repair Janitor from the app |
| `config_unreadable` | `config.yaml` does not parse; the user fixes it first (quote `memory.config_error`) |

## Procedure

Reply in Spanish. Show what you will change before changing it.

1. Run `preflight`. On `already-active`, run `verify`, report it and stop unless the user
   wants a rollback. On `blocked`, resolve `blockers[]` with the table above and re-run.
2. Explain in three or four sentences, before anything is downloaded:
   - what it is: local memory of facts in `data.db_path` (one SQLite file for this profile),
     searched before each turn; nothing leaves the machine;
   - what is downloaded and from where: `download.repo`, commit `download.commit`
     (version `download.version`), about `download.approx_mb` MB of code and dictionaries,
     plus the packages in `download.dependencies` that `download.dependencies_present` marks
     `false` (numpy is a few tens of MB);
   - that it is third-party code that runs inside the agent with the user's permissions,
     reviewed by Hermes' catalog at that commit, not written by Janitor or Nous;
   - that the current built-in memory is not copied into holographic, and holographic's facts
     are not copied back on rollback; the built-in `MEMORY.md` / `USER.md` stay as they are.
   Ask for a yes. Ask nothing else.
3. Unless `plugin.installed` is `true`, run `install-plugin`. On `plugin_install_failed` quote
   `log` (usually no network or no access to GitHub) and stop. `recommendation: repair`
   (`memory.provider` already names holographic but the plugin is missing): the script then
   installs with `--yes-deps` (the engine refuses a disabled install of the selected provider),
   so the packages are prepared in this step; say so before running it.
   `plugin_not_at_pin` (the download, or a plugin already installed by other means, is not
   at `plugin.pin`): stop and tell the user `plugin.revision` against `plugin.pin`; nothing
   was activated. If `memory_provider_selected` is `true` (a repair), the next session would
   load that code: offer a rollback first. The plugin is left on disk as it is.
4. Run `activate`. Refusals change nothing:
   - `plugin_not_installed`: go to step 3;
   - `plugin_not_at_pin`: the installed plugin is at another commit than the reviewed one.
     Say so (`plugin.revision`, `plugin.pin`); only if the user decides to use that code
     anyway, run `activate --accept-plugin-revision <plugin.revision>`;
   - `plugin_turned_off`: quote `notice` (the user's `plugins.disabled` lists it); with the
     user's yes, run the command it names, then `activate` again;
   - `provider_resolves_elsewhere`, `provider_not_found`: report `engine.resolves_to`; do not
     work around it;
   - `plugin_dependencies_failed`: report `error` (no network, a version conflict); the
     memory is still `memory_provider`.
5. After `activate` with `ok: true` tell the user, in this order:
   - what changed (`changed[]`) and the previous provider (`previous_provider`);
   - `dependencies: restart_required` or `post_check.engine.dependencies: restart_required`:
     restart `janitor` / the app so the new packages load;
   - it takes effect in the next session: this conversation keeps its memory (the system
     prompt is not rebuilt mid-conversation); open a new conversation or restart;
   - check: `python3 $S verify` or `janitor memory status`;
   - undo: ask you for a rollback.
6. Rollback (on request): confirm, run `rollback`, list `kept_on_disk`. If
   `provider_before_holographic` names another provider (e.g. `honcho`), say that the memory
   is now the built-in one and that going back to that provider is its own skill's job.

## Pitfalls

- Never set `memory.provider: holographic` by hand or with `janitor config set` before the
  plugin is installed: at the next start the engine tries to install the catalog plugin on
  its own, unattended, and a session can start without the memory if that fails. Do not
  use `janitor memory setup` or `janitor plugins install holographic --enable` either: this
  script pins the commit and keeps the provider unchanged if the packages fail.
- `rollback` only switches back to the built-in memory. The fact store (`data.db_path`, and
  `holographic-users/` / `holographic-chats/` next to it when `scope` is user or chat), the
  plugin and `plugins.hermes-memory-store` stay; `activate` later picks the same facts up.
- Deleting facts or the store is a separate, explicit request. Never delete
  `memory_store.db` yourself: the user moves it to the trash after a rollback. holographic's
  own `fact_store` tool can forget a single fact on the user's order.
- One profile, one store: `activate` / `rollback` act on the active profile only; other
  agents keep their own memory.
- Its optional online features (`embeddings: on`, `rerank: on`) send the user's message and
  stored facts to the endpoint configured for them. They are off; switching one on is the
  user's decision, after you say where the text goes.

## Verification

- `python3 $S verify` → `ok: true`, `memory_provider: holographic`, `plugin.installed: true`,
  `engine.resolves_here: true`, `engine.dependencies: ok`.
- `python3 $S preflight` → `plugin.at_pin: true`.
- Tests: `scripts/run_tests.sh tests/janitor/test_janitor_holographic_skill.py`.
