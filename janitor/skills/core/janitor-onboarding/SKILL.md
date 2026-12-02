---
name: janitor-onboarding
description: "Mapa de Janitor: agentes, skills, proyectos y aplicativos."
version: 4.1.0
author: Janitor Agent
license: MIT
platforms: [linux, macos, windows]

metadata:
  hermes:
    tags: [onboarding, orientation, skills, profiles, templates, services, projects]
    category: devops
---

# Janitor Onboarding Skill

Explains what Janitor is today and where everything lives, so the agent can answer
"what can you do / how do I add X" with real commands. It changes nothing by itself:
every command below that mutates state is run only after the user confirms.

## When to Use

- The user asks what Janitor is, what it can do, or how it is organised.
- The user wants another agent (researcher, project creator), an optional app
  (n8n, NocoDB, ...), or a skill added to or removed from an agent.
- The user asks where the config, persona, keys or memory are.
- The user asks how to organise work by project, or what the Proyectos tab, a ficha or adopting a project means.

## Prerequisites

- The `janitor` command on `PATH` (installed by the desktop app or the installer).
- Optional apps need Linux or macOS with Docker running (`docker info` succeeds);
  on Windows they are not available.

## How to Run

Read-only answers come from these commands via `terminal`:

```bash
janitor plantillas list                 # specialist templates and their skills
janitor profile list                    # existing agents (one profile each)
janitor skills list --enabled-only      # skills the main agent loads
janitor -p <perfil> skills list --enabled-only
janitor services list                   # optional apps and their state
janitor config path                     # main agent's config.yaml (-p <perfil> for another)
```

## Quick Reference

**Product.** Janitor runs as a desktop app and as a terminal UI (`janitor`). There is
one main agent (Janitor). Specialists are optional, each a separate Hermes profile
with its own skills, keys and empty memory — nothing is shared with the main agent.

| Need | Command |
|------|---------|
| Create a specialist | `janitor plantillas crear investigador` or `janitor plantillas crear creador-proyectos [--nombre NOMBRE]` |
| Talk to a specialist | `janitor -p <perfil>` |
| Install an optional app | `janitor services deploy <name>` |
| App state / stop / start | `janitor services status [name]`, `janitor services stop <name>`, `janitor services start <name>` |
| Remove an app (keeps data volumes) | `janitor services uninstall <name>` |
| Update Janitor | `janitor update` |
| Workers ("obreros"): Claude Code / Codex already signed in on this machine plan and review projects for the project creator | `janitor obreros estado`; the user turns them on with `janitor obreros activar` and allows a project folder for reviews with `janitor obreros autorizar <carpeta>` (never on their behalf) |

**Where things live** (main agent; a specialist uses `~/.janitor/profiles/<perfil>/`;
on Windows `~` is `%USERPROFILE%`):

| Path | What |
|------|------|
| `~/.janitor/config.yaml` | Settings, model, `janitor.skills` |
| `~/.janitor/SOUL.md` | Persona (a specialist's = this persona + its role section) |
| `~/.janitor/.env` | API keys only |
| `~/.janitor/memories/` | Long-term memory of that agent |
| `~/.janitor/skins/sentry-janitor.yaml` | Terminal theme |
| `~/.janitor/docker/` | Files of the optional apps |
| `${HERMES_SKILL_DIR}/../../../catalog.yaml` | The skill catalog (every skill an agent may use, by purpose and template) |

## Procedure

**Which skills an agent has.** Run `janitor [-p <perfil>] skills list --enabled-only`.
The source of truth is the list `janitor.skills` in that agent's `config.yaml`: catalog
ids only. `skills.external_dirs` is generated from it — never edit it by hand.

**Change an agent's skills.**
1. Read the catalog with `read_file` on `${HERMES_SKILL_DIR}/../../../catalog.yaml`;
   pick ids (entries with `templates: []` are optional skills the user ticks).
2. Get the file with `janitor [-p <perfil>] config path`, show the user the edit to
   `janitor.skills`, and after confirmation apply it with `patch`.
3. The next start of that agent regenerates `skills.external_dirs`. The new list
   applies from the next session, never mid-conversation.

A skill the user removes stays removed: when a Janitor update adds a skill to the
agent's template, it is offered once (recorded in `janitor.catalog_seen`). A home
whose `config.yaml` has no `janitor.skills` (older installs) keeps loading the whole
Janitor skill tree.

**Create a specialist.** `janitor plantillas list`, confirm the name, then
`janitor plantillas crear <plantilla> [--nombre NOMBRE]`. It refuses an existing
profile, copies only the main model provider's key from `~/.janitor/.env` (never
messaging tokens) and starts with empty memory.

## Proyectos (solo en la app)

Para cuando el usuario pregunta cómo ordenar su trabajo por proyecto. **Proyectos** es la
tercera pestaña de la app, junto a Sesiones y Bots. El usuario elige allí una carpeta de
proyectos («Elegir carpeta…», luego «Cambiar carpeta…»), una sola para toda la instalación;
cada subcarpeta directa no oculta, que no sea un enlace, es un proyecto, con Git o sin él. Al pulsar uno se abre su
página.

- **Ficha**: `<proyecto>/.janitor/proyecto.yaml`, viaja con el repo. Descripción, indicaciones
  de trabajo y sugerencias (roles, skills, obrero). Se escribe y edita desde la página del
  proyecto, con vista previa antes de guardar. Solo sugiere: no elige agentes ni autoriza nada.
- **Adoptar**: «Adoptar este proyecto», tras ver lo que declara la ficha y qué archivos de
  instrucciones (`AGENTS.md` y similares) puede cargar el motor. Sin adoptar, la pestaña no abre
  sesiones en él. Si la ficha cambia (un `git pull`, por ejemplo), queda «por revisar» y deja de
  aplicarse hasta que el usuario la acepte otra vez. Editar la ficha no adopta; «Retirar la
  adopción» no borra nada del disco.
- **Equipo**: agentes que ya existen (pantalla Agentes o `janitor plantillas crear`), cada uno
  con su rol; por defecto, el principal. Solo ellos reciben la ficha, con su rol, al empezar una
  sesión en el proyecto, y solo ellos se ofrecen para abrirla.
- **Sesiones**: la página lista las de esa carpeta de todos los agentes; se elige un agente del
  equipo y «Nueva sesión en este proyecto». La barra «Sesiones» muestra por defecto las de todos
  los agentes. La ficha y el equipo se leen al empezar la sesión: un cambio aplica desde la
  siguiente.

Límites de hoy: solo en la app y con Janitor corriendo en este mismo equipo (conectada a otra
máquina, la pestaña lo dice y no deja elegir carpeta); no hay comando de terminal, ni tareas ni
skills por proyecto. La ficha son datos técnicos del proyecto: no cambia tu identidad, tu tono ni
tus reglas. Adoptar, retirar y armar el equipo son decisiones del usuario en la app; no las
tomes tú tocando `~/.janitor/proyectos.yaml`.

## Pitfalls

- `janitor profile create --clone` copies memory; specialists are created with
  `janitor plantillas crear` instead.
- Optional apps are never installed by default: deploy them only when asked.
- On Windows `janitor services deploy` refuses: the optional apps need Linux or macOS.
- `janitor services uninstall` keeps Docker volumes; data is lost only if the user
  removes volumes with Docker themselves.

## Verification

- `janitor -p <perfil> skills list --enabled-only` shows the selected ids plus `hermes-agent`.
- `janitor services status <name>` reports `en marcha, responde` after a deploy.
