#!/usr/bin/env bash
# migrate-janitor-layout-v3.sh — pone un ~/.janitor existente al día con el layout v3.
#
# Uso: bash scripts/migrate-janitor-layout-v3.sh [--dry-run]
#
# El comando `janitor` hace esta migración solo en su primer arranque (marcador
# ~/.janitor/.layout_version); este script es la vía manual. Lleva al config.yaml
# de la raíz y de cada agente (profiles/<nombre>/config.yaml) lo que la semilla
# de la versión nueva da a un home nuevo, sin pisar nada que ya tengas puesto:
#
#   * nous.guest, tools.connectors.enabled, cli.expose_on_path, plugins.auto_apply
#     y plugins.auto_update_check_hours, solo si la clave no existe;
#   * plugins.disabled: añade los plugins por defecto que la base no descarga,
#     salvo los que tengas en plugins.enabled;
#   * janitor.skills: docx/xlsx/powerpoint pasan a microsoft-office, notion sale,
#     y el catálogo de skills se vuelve a aplicar a ese agente.
#
# Antes de escribir copia cada archivo que cambia y una copia consistente de
# state.db en ~/.janitor/.backup/v3-<fecha>/. Conserva comentarios y el resto del
# archivo tal cual. Nunca toca contenedores Docker, .env, el RC del shell ni
# systemd. Se puede repetir: la segunda vez no cambia nada.
#
# Home: $JANITOR_HOME, o ~/.janitor. HERMES_HOME se ignora a propósito, para no
# migrar nunca por error un home ajeno.

set -euo pipefail

DRY_RUN=()
case "${1:-}" in
    "") ;;
    --dry-run) DRY_RUN=(--dry-run) ;;
    -h|--help)
        sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'
        exit 0
        ;;
    *)
        echo "Uso: $0 [--dry-run]" >&2
        exit 2
        ;;
esac

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${JANITOR_HOME:-${HOME}/.janitor}"
ARGS=(--home "$HOME_DIR" ${DRY_RUN[@]+"${DRY_RUN[@]}"})

cd "$REPO_ROOT"

# JANITOR_PYTHON: an interpreter with the engine's dependencies (a dev checkout).
if [ -n "${JANITOR_PYTHON:-}" ]; then
    exec env HERMES_HOME="$HOME_DIR" PYTHONPATH="${REPO_ROOT}${PYTHONPATH:+:$PYTHONPATH}" \
        "$JANITOR_PYTHON" -m janitor.migrations "${ARGS[@]}"
fi

# The engine's own launcher knows its Python (PM store); HERMES_HOME points at the
# Janitor home so nothing it does on start reaches another home.
if [ -x "$REPO_ROOT/.hermes/bin/hermes" ]; then
    exec env HERMES_HOME="$HOME_DIR" "$REPO_ROOT/.hermes/bin/hermes" --run-module janitor.migrations "${ARGS[@]}"
fi

PYTHON=python3
for candidate in "$REPO_ROOT/venv/bin/python3" "$REPO_ROOT/.venv/bin/python3" "$REPO_ROOT/venv/bin/python"; do
    if [ -x "$candidate" ]; then
        PYTHON="$candidate"
        break
    fi
done
exec env HERMES_HOME="$HOME_DIR" PYTHONPATH="${REPO_ROOT}${PYTHONPATH:+:$PYTHONPATH}" \
    "$PYTHON" -m janitor.migrations "${ARGS[@]}"
