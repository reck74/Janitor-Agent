# janitor-app.sh -- Janitor's half of the desktop update hand-off (fork-only).
# Sourced by posix.sh; never executed on its own.
#
# 1. The engine. A Janitor checkout updates through `janitor update`
#    (janitor/update_core.py, AGENTS.md directive 13), never upstream's
#    `hermes update`: janitor_select_invoke swaps the invoke posix.sh chose for
#    the checkout's own launcher (<root>/.hermes/bin/janitor, janitor/seed.py)
#    and builds the flags the Janitor parser accepts. Its result contract
#    (janitor_engine_outcome): exit 0 updated, 1 failed, 2 refused (another
#    update holds the lock), 130 cancelled; in every mode the engine also
#    leaves $HERMES_HOME/.update_engine_committed at its commit point (the new
#    version is installed) and $HERMES_HOME/.update_exit_code once it ended
#    (without --gateway, not while a chat /update still waits for its own).
#    Those two files are shared by every run of the home; this request reads its
#    own result instead ($JANITOR_UPDATE_RESULT_FILE: run_id, committed, exit and,
#    for exit 2, the reason: locked or unsupported), falling back to them only
#    with an engine that predates it.
#    A committed run that exits non-zero is an error, repaired by the next
#    `janitor update` (owner decision 2026-12-14), never "success with a note".
#
# 2. The app (plan docs/janitor/plans/actualizacion-automatica.md, Fase 9,
#    F9-06). The app downloads and verifies the new installer BEFORE it closes
#    and passes it here; this file installs it BEFORE the engine is touched
#    (plan 4.1):
#
#   app installed, engine updated   → the new app reopens, "all updated"
#   app NOT installed               → the engine is left alone, the previous app
#                                     reopens and says exactly why
#   app installed, engine failed    → the new app reopens and offers the engine
#                                     update again (same delivery, same commit)
#
# The app always reopens. The step reached is written to
# $HERMES_HOME/desktop-update/paso.json for whoever diagnoses a cut delivery;
# nothing reads it back: the same delivery is finished because the app compares
# its own version and the engine's commit with the signed manifest again.
#
# 3. Spanish (directive 17): janitor_es turns upstream's English result and
#    stage lines into what the user reads (result file, shim, notifications).
#
# Arguments (parsed in posix.sh, all optional; none = engine-only run):
#   --target-commit <sha>      engine commit of the signed manifest (janitor update --commit)
#   --app-kind <kind>          appimage | pacman: how the app says it was installed
#   --app-version <v>          version being installed, for messages
#   --app-installer <path>     the verified installer; absent = engine only
#   --app-sha256 <hex> --app-size <bytes>
#   --app-manifest <path> --app-manifest-sig <path>   the signed manifest (pacman)
#
# Linux only for the app stage. Never sudo, never a password: on Arch the system
# asks for it through polkit (pkexec) and the package's own root helper verifies
# everything again on its own copy (plan section 8, finding 1).

# janitor/release_channel.py RELEASE_BRANCH: the one branch `janitor update` accepts.
JANITOR_RELEASE_BRANCH=stable

JANITOR_TARGET_COMMIT="" JANITOR_APP_KIND="" JANITOR_APP_VERSION=""
JANITOR_APP_INSTALLER="" JANITOR_APP_SHA256="" JANITOR_APP_SIZE=""
JANITOR_APP_MANIFEST="" JANITOR_APP_MANIFEST_SIG=""
JANITOR_APP_STATE="none"   # none | installed | failed
JANITOR_APP_FAIL_CODE=0 JANITOR_APP_FAIL_MSG=""
JANITOR_ARCH_HELPER=/usr/lib/janitor-desktop/janitor-update-helper
JANITOR_RELEASES_URL="https://github.com/reck74/Janitor-Agent/releases/latest"
JANITOR_ENGINE=0          # 1 = this run updates through `janitor update`
JANITOR_ENGINE_COMMITTED=0  # 1 = it passed its commit point and still exited non-zero
JANITOR_RUN_STAMP=""      # created right before the engine runs: its signal files must be newer

janitor_args_valid() { # the app builds these; anything else is refused before any work
  case "$JANITOR_TARGET_COMMIT" in
    "") ;;
    *[!0-9a-f]*) return 1 ;;
    *) [ "${#JANITOR_TARGET_COMMIT}" -eq 40 ] || return 1 ;;
  esac
  case "$JANITOR_APP_KIND" in ""|appimage|pacman) ;; *) return 1 ;; esac
  case "$JANITOR_APP_VERSION" in *[!0-9A-Za-z.-]*) return 1 ;; esac
  if [ -n "$JANITOR_APP_INSTALLER" ]; then
    case "$JANITOR_APP_KIND" in appimage|pacman) ;; *) return 1 ;; esac
    case "$JANITOR_APP_INSTALLER" in /*) ;; *) return 1 ;; esac
    case "$JANITOR_APP_SHA256" in *[!0-9a-f]*|"") return 1 ;; esac
    [ "${#JANITOR_APP_SHA256}" -eq 64 ] || return 1
    case "$JANITOR_APP_SIZE" in *[!0-9]*|"") return 1 ;; esac
    [ -n "$JANITOR_TARGET_COMMIT" ] || return 1
  fi
  return 0
}

janitor_note_step() { # step -- where this delivery got to, for people (nothing reads it back)
  local dir="$HERMES_HOME/desktop-update"
  mkdir -p "$dir" 2>/dev/null || return 0
  printf '{"version":"%s","commit":"%s","kind":"%s","step":"%s","at":%s}\n' \
    "$(json_escape "$JANITOR_APP_VERSION")" "$(json_escape "$JANITOR_TARGET_COMMIT")" \
    "$(json_escape "$JANITOR_APP_KIND")" "$(json_escape "$1")" "$(date +%s)" \
    > "$dir/paso.json.tmp" 2>/dev/null && mv -f "$dir/paso.json.tmp" "$dir/paso.json" 2>/dev/null || true
  log "JANITOR: step $1 (version ${JANITOR_APP_VERSION:-?}, commit ${JANITOR_TARGET_COMMIT:-?})"
}

janitor_app_fail() { # code message
  JANITOR_APP_STATE=failed JANITOR_APP_FAIL_CODE="$1"
  JANITOR_APP_FAIL_MSG="No se instaló la app nueva: $2 El motor no se tocó; sigues con la versión que tenías."
  janitor_note_step "app-fallida"
  log "JANITOR: app install failed ($1): $2"
  return 1
}

janitor_sha256_of() { # file → hex on stdout
  local out
  out="$(sha256sum -- "$1" 2>/dev/null)" || return 1
  printf '%s' "${out%% *}"
}

# AppImage: copy next to the running file, verify the COPY (what will actually
# run: the downloaded file could have been swapped after the app checked it),
# then rename over the old one -- atomic, the old file stays until that instant.
janitor_install_appimage() {
  local target="${APPIMAGE:-}" dir staged
  case "$target" in /*) ;; *) janitor_app_fail 21 "no se sabe qué archivo AppImage está en uso."; return 1 ;; esac
  [ -f "$target" ] || { janitor_app_fail 21 "el AppImage en uso ($target) ya no existe."; return 1; }
  dir="$(dirname -- "$target")"
  [ -w "$dir" ] || { janitor_app_fail 22 "no tienes permiso de escritura en $dir. Mueve el AppImage a una carpeta tuya o reemplázalo a mano por el de $JANITOR_RELEASES_URL."; return 1; }
  staged="$dir/.$(basename -- "$target").janitor-nuevo.$$"
  rm -f -- "$dir/.$(basename -- "$target").janitor-nuevo."* 2>/dev/null   # left by a run that was cut
  cp -f -- "$JANITOR_APP_INSTALLER" "$staged" 2>/dev/null \
    || { rm -f -- "$staged" 2>/dev/null; janitor_app_fail 23 "no se pudo copiar el AppImage nuevo a $dir (¿disco lleno?)."; return 1; }
  if [ "$(stat -c %s -- "$staged" 2>/dev/null)" != "$JANITOR_APP_SIZE" ] \
      || [ "$(janitor_sha256_of "$staged")" != "$JANITOR_APP_SHA256" ]; then
    rm -f -- "$staged" 2>/dev/null
    janitor_app_fail 24 "el archivo descargado ya no coincide con el que se verificó (cambió después de descargarlo)."
    return 1
  fi
  chmod --reference="$target" -- "$staged" 2>/dev/null || true
  chmod u+x -- "$staged" 2>/dev/null \
    || { rm -f -- "$staged" 2>/dev/null; janitor_app_fail 23 "no se pudo preparar el AppImage nuevo."; return 1; }
  mv -f -- "$staged" "$target" 2>/dev/null \
    || { rm -f -- "$staged" 2>/dev/null; janitor_app_fail 23 "no se pudo reemplazar $target."; return 1; }
  return 0
}

# Arch: the package's own root helper, through polkit. This process checks
# nothing on root's behalf: the helper copies the three files into a private
# root folder and verifies signature, size, sum, name, version and
# architecture there before it runs pacman.
janitor_install_pacman() {
  local manual="Para instalarla a mano: sudo pacman -U $JANITOR_APP_INSTALLER" rc=0 err
  [ -x "$JANITOR_ARCH_HELPER" ] \
    || { janitor_app_fail 25 "el paquete instalado no trae el actualizador. $manual"; return 1; }
  command -v pkexec >/dev/null 2>&1 \
    || { janitor_app_fail 25 "falta pkexec (paquete polkit), que es quien pide la contraseña del sistema. $manual"; return 1; }
  [ -n "$JANITOR_APP_MANIFEST" ] && [ -n "$JANITOR_APP_MANIFEST_SIG" ] \
    || { janitor_app_fail 25 "falta el manifiesto firmado de la versión."; return 1; }
  err="$(pkexec "$JANITOR_ARCH_HELPER" "$JANITOR_APP_INSTALLER" "$JANITOR_APP_MANIFEST" "$JANITOR_APP_MANIFEST_SIG" 2>&1 >/dev/null)" || rc=$?
  [ -n "$err" ] && printf '%s\n' "$err" >> "$LOG" 2>/dev/null
  case "$rc" in
    0) return 0 ;;
    126) janitor_app_fail 26 "cancelaste la contraseña del sistema." ;;
    127) janitor_app_fail 27 "el sistema no pudo pedir la contraseña (no hay agente de permisos en esta sesión, o no estás autorizado). $manual" ;;
    12) janitor_app_fail 28 "la firma de la versión no es válida para este paquete instalado." ;;
    13) janitor_app_fail 24 "el paquete descargado no es el que describe el manifiesto firmado (cambió después de verificarlo, o el manifiesto no lo incluye)." ;;
    15) janitor_app_fail 28 "el paquete publicado es más viejo que el instalado: no se baja de versión." ;;
    16) janitor_app_fail 29 "pacman no pudo instalar el paquete (detalle en el registro de la actualización). $manual" ;;
    17) janitor_app_fail 29 "ya hay otra actualización de la app en curso." ;;
    *) janitor_app_fail 29 "el actualizador del paquete lo rechazó (código $rc; detalle en el registro de la actualización)." ;;
  esac
  return 1
}

# The app stage. Returns nonzero when the app was due and did not get installed:
# the caller must then leave the engine alone.
janitor_install_app() {
  [ -n "$JANITOR_APP_INSTALLER" ] || return 0
  janitor_note_step "inicio"
  publish_stage "Instalando la app nueva"
  if [ ! -f "$JANITOR_APP_INSTALLER" ]; then
    janitor_app_fail 20 "el instalador descargado ya no está en $JANITOR_APP_INSTALLER."
    return 1
  fi
  case "$JANITOR_APP_KIND" in
    appimage) janitor_install_appimage || return 1 ;;
    pacman) janitor_install_pacman || return 1 ;;
  esac
  JANITOR_APP_STATE=installed
  janitor_note_step "app-instalada"
  return 0
}

# Relaunch gate for an install kind the app vouched for: the app is reopened
# whatever happened (plan 4.1), from the AppImage file or the installed binary.
# Returns nonzero for an unknown kind: posix.sh's own gate decides then.
janitor_gate() {
  case "$JANITOR_APP_KIND" in
    appimage)
      appimage_relaunch_target || return 1 ;;
    pacman)
      [ -n "$RELAUNCH_TARGET" ] && [ -f "$RELAUNCH_TARGET" ] && [ -x "$RELAUNCH_TARGET" ] || return 1 ;;
    *) return 1 ;;
  esac
  GATE=relaunch GATE_MSG=""
  return 0
}

# An AppImage install reopens the AppImage FILE ($APPIMAGE, set by the AppImage
# runtime and inherited from the app's env): the running binary sits in its
# unmounted squashfs. $APPIMAGE is untrusted: absolute, regular file,
# executable, never evaluated.
appimage_relaunch_target() {
  case "${APPIMAGE:-}" in /*) ;; *) return 1 ;; esac
  [ -f "$APPIMAGE" ] && [ -x "$APPIMAGE" ] || return 1
  RELAUNCH_TARGET="$APPIMAGE"
}

# linux_gate's "skew" branch (the running binary is not a checkout build): the
# AppImage is reopened (the app judges app/engine compatibility at boot, P13);
# any other copy is told where the new app is.
janitor_skew_gate() {
  if appimage_relaunch_target; then
    GATE=relaunch GATE_MSG="Motor actualizado. Janitor se vuelve a abrir solo; si necesita la app nueva, te lo dirá ahí mismo con el enlace de descarga."
    return 0
  fi
  GATE=skew GATE_MSG="El motor quedó actualizado, pero esta copia de la app no se puede actualizar sola. Descarga la versión nueva desde $JANITOR_RELEASES_URL e instálala."
}

# After posix.sh's select_update_invoke: a Janitor checkout (janitor/cli.py, or
# its launcher) updates through `janitor update`, with the flags its parser
# accepts. Without an explicit --branch the engine follows its own release
# channel (janitor/release_channel.py); upstream's --channel has no Janitor
# meaning and is never passed. --no-gateway (a remote-served app) means the
# update leaves local gateways alone.
janitor_select_invoke() {
  local launcher="$INSTALL_ROOT/.hermes/bin/janitor"
  if [ -x "$launcher" ]; then
    UPDATE_INVOKE=("$launcher")
  elif [ -f "$INSTALL_ROOT/janitor/cli.py" ]; then
    if [ "$LEGACY_INSTALL" -eq 0 ]; then
      UPDATE_INVOKE=("$HERMES_BIN" --run-module janitor.cli)   # what the janitor launcher itself falls back to
    elif [ -x "$INSTALL_ROOT/venv/bin/janitor" ]; then
      UPDATE_INVOKE=("$INSTALL_ROOT/venv/bin/janitor")
    else
      UPDATE_INVOKE=("$INSTALL_ROOT/venv/bin/python" -m janitor.cli)
    fi
  else
    return 0
  fi
  JANITOR_ENGINE=1
  TARGET_ARGS=()
  # The engine updates only from its channel (directive 13, owner 2026-12-17): the branch the
  # app read from the checkout is forwarded only when it is that channel. An install left on
  # another branch (an old 0.21.5 on main, a hand repair) is put back on it by the engine.
  if [ "$BRANCH_EXPLICIT" -eq 1 ] && [ "$BRANCH" = "$JANITOR_RELEASE_BRANCH" ]; then
    TARGET_ARGS=(--branch "$BRANCH")
  elif [ "$BRANCH_EXPLICIT" -eq 1 ]; then
    log "JANITOR: the app asked for branch $BRANCH; the engine follows $JANITOR_RELEASE_BRANCH"
  fi
  [ -z "$JANITOR_TARGET_COMMIT" ] || TARGET_ARGS+=(--commit "$JANITOR_TARGET_COMMIT")
  [ "$NO_GATEWAY" -eq 0 ] || TARGET_ARGS+=(--no-gateway-restart)
  JANITOR_RUN_STAMP="$HERMES_HOME/desktop-update/.motor-desde"
  mkdir -p "$HERMES_HOME/desktop-update" 2>/dev/null
  : > "$JANITOR_RUN_STAMP" 2>/dev/null || JANITOR_RUN_STAMP=""
  # This request's own result (janitor/update_core.py RESULT_FILE_ENV): no other run writes
  # it, unlike the shared .update_exit_code a refused chat /update also leaves.
  JANITOR_RESULT_FILE="$HERMES_HOME/desktop-update/resultado-motor.json"
  rm -f "$JANITOR_RESULT_FILE" 2>/dev/null
  export JANITOR_UPDATE_RESULT_FILE="$JANITOR_RESULT_FILE"
  log "JANITOR: the engine updates through ${UPDATE_INVOKE[*]} update ${TARGET_ARGS[*]}"
}

janitor_fresh() { # file -> 0 iff it was written by this run's engine
  [ -f "$1" ] && [ -n "$JANITOR_RUN_STAMP" ] && [ "$1" -nt "$JANITOR_RUN_STAMP" ]
}

janitor_result_field() { # name -> its value in this request's result file ("" when absent)
  [ -n "${JANITOR_RESULT_FILE:-}" ] && [ -f "$JANITOR_RESULT_FILE" ] || return 0
  sed -n "s/.*\"$1\": *\"\{0,1\}\([A-Za-z0-9_.-]*\)\"\{0,1\}.*/\1/p" "$JANITOR_RESULT_FILE" | head -n 1
}

# FINAL_CODE/FINAL_MSG from `janitor update`'s own contract (see the top of this file).
janitor_engine_outcome() {
  [ "$JANITOR_ENGINE" -eq 1 ] || return 0
  local committed=0 ended="" detail reason=""
  if [ -n "${JANITOR_RESULT_FILE:-}" ] && [ -f "$JANITOR_RESULT_FILE" ]; then
    # This request's own result: never another run's (an engine that knows the file).
    [ -z "$(janitor_result_field committed)" ] || committed=1
    ended="$(janitor_result_field exit)"
    reason="$(janitor_result_field reason)"
  elif [ "$CODE" -ne 2 ]; then
    janitor_fresh "$HERMES_HOME/.update_engine_committed" && committed=1
    janitor_fresh "$HERMES_HOME/.update_exit_code" && ended="$(tr -cd '0-9' < "$HERMES_HOME/.update_exit_code" 2>/dev/null)"
  fi
  rm -f "$JANITOR_RUN_STAMP" 2>/dev/null
  unset JANITOR_UPDATE_RESULT_FILE
  detail="$(update_output_tail | tr '\n' ' ' | sed 's/ *$//')"
  detail="${detail:+ Último mensaje del motor: $detail}"
  FINAL_CODE="$CODE"
  if [ "$CODE" -eq 0 ]; then
    FINAL_MSG="Actualización completa."
  elif [ "$CODE" -eq 2 ] && [ "$reason" = not_published ]; then
    FINAL_MSG="No se actualizó: la versión que trae la app todavía no está publicada en el canal de Janitor. No se cambió nada; vuelve a intentarlo más tarde.$detail"
  elif [ "$CODE" -eq 2 ] && [ "$reason" = unsupported ]; then
    FINAL_MSG="No se actualizó: el motor no admite la petición de actualización que le hizo la app (salida 2).$detail"
  elif [ "$CODE" -eq 2 ]; then
    FINAL_MSG="No se actualizó: ya hay otra actualización de Janitor en curso. Espera a que termine y vuelve a intentarlo."
  elif [ "$committed" -eq 1 ]; then
    JANITOR_ENGINE_COMMITTED=1
    FINAL_MSG="El motor ya está en la versión nueva, pero la actualización no terminó todos sus pasos (salida $CODE). Ejecuta janitor update en un terminal: termina lo que falta.$detail"
  elif [ "$CODE" -eq 130 ]; then
    FINAL_MSG="Actualización cancelada (salida 130).$detail"
  elif [ -z "$ended" ]; then
    FINAL_MSG="La actualización del motor se cortó antes de terminar (salida $CODE). Vuelve a intentarlo: janitor update resuelve primero lo que quedó a medias.$detail"
  else
    FINAL_MSG="La actualización del motor falló (salida $CODE).$detail"
  fi
  log "JANITOR: engine exit $CODE, committed=$committed, exit file=${ended:-none}"
}

# FINAL_MSG for a run that carried a delivery (engine exit code in $1).
janitor_final_message() {
  local code="$1" v="${JANITOR_APP_VERSION:+ $JANITOR_APP_VERSION}"
  if [ "$code" -eq 0 ]; then
    janitor_note_step "completa"
    if [ "$JANITOR_APP_STATE" = "installed" ]; then
      FINAL_MSG="Actualización completa: app y motor de Janitor${v} instalados."
    elif [ -n "$JANITOR_TARGET_COMMIT" ]; then
      FINAL_MSG="Actualización completa: motor de Janitor${v} instalado."
    fi
  elif [ "$JANITOR_APP_STATE" = "installed" ]; then
    janitor_note_step "motor-fallido"
    if [ "$JANITOR_ENGINE_COMMITTED" -eq 1 ]; then
      FINAL_MSG="La app nueva${v} quedó instalada y el motor ya está en la versión nueva, pero le faltó un paso (salida $code). Ejecuta janitor update en un terminal: termina lo que falta."
    else
      FINAL_MSG="La app nueva${v} quedó instalada, pero el motor no se pudo actualizar (salida $code). Vuelve a pulsar «Actualizar ahora»: se termina la misma actualización."
    fi
  fi
}

# What the user reads (result file, shim window, notifications) is Spanish
# (directive 17): upstream's English lines, by shape. Text already Spanish, or
# unknown, passes through unchanged.
janitor_es() {
  local m="$1" n
  case "$m" in
    "update did not complete") m="La actualización no terminó." ;;
    "Update complete.") m="Actualización completa." ;;
    "Update complete. Reopen Hermes to finish (it could not restart itself).")
      m="Actualización completa, pero Janitor no pudo volver a abrirse solo. Ábrelo tú para terminar." ;;
    *" Hermes also could not reopen itself - open it manually.")
      m="$(janitor_es "${m% Hermes also could not reopen itself - open it manually.}") Además, Janitor no pudo volver a abrirse solo: ábrelo tú." ;;
    "Update complete, but the rebuilt app can't relaunch itself"*)
      m="Actualización completa, pero la app no puede volver a abrirse sola. Vuelve a abrir Janitor para terminar." ;;
    "Update hand-off was interrupted by "*)
      n="${m#Update hand-off was interrupted by }"; m="La actualización se interrumpió por la señal ${n%% *}." ;;
    "Update aborted: the Hermes window (pid "*)
      m="Actualización cancelada: la ventana de Janitor no se cerró a tiempo. No se cambió nada. Cierra Janitor del todo y vuelve a intentarlo." ;;
    "Update aborted: the installation launcher at "*|"Updated installation launcher is missing"*)
      m="Actualización cancelada: falta el lanzador de la instalación. Repara la instalación reinstalando Janitor desde la app." ;;
    "Update aborted: cannot enter the install root ("*)
      m="Actualización cancelada: no se puede entrar en la carpeta de instalación. No se cambió nada." ;;
    "Update skipped: "*)
      m="Actualización omitida: el motor está en una rama que no está integrada del todo. El registro de la actualización tiene los comandos exactos." ;;
    "Update failed"*)
      n="${m#*exit }"; m="La actualización falló (salida ${n%%)*}). El registro de la actualización tiene el detalle." ;;
    "Hermes was updated, but "*)
      m="Janitor se actualizó, pero quedó algún paso pendiente. Ejecuta janitor update en un terminal: termina lo que falta." ;;
    "Backend updated, but "*)
      m="El motor quedó actualizado, pero esta copia de la app no se puede actualizar sola. Descarga la versión nueva desde $JANITOR_RELEASES_URL e instálala." ;;
    "self-test complete") m="Prueba completada." ;;
    "self-test error state") m="Prueba: estado de error." ;;
    "Updating code and dependencies") m="Actualizando código y dependencias" ;;
    "Retrying update") m="Reintentando la actualización" ;;
    "Rebuilding Desktop") m="Recompilando la app" ;;
    "Installing the new app") m="Instalando la app nueva" ;;
  esac
  printf '%s' "$m"
}
