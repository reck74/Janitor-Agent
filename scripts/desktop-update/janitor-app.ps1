# janitor-app.ps1 -- Janitor's half of the Windows desktop update hand-off (fork-only).
# Dot-sourced by windows.ps1 (touchpoint desktop-update-windows); never run on its own.
#
# 1. The engine. A Janitor checkout (it holds janitor\cli.py) updates through
#    `janitor update` (janitor/update_core.py, AGENTS.md directive 13), never
#    upstream's `hermes update`. Select-JanitorEngine picks the command:
#    %USERPROFILE%\.local\bin\janitor.exe when the checkout is the one that
#    command serves (%USERPROFILE%\.janitor\hermes-agent) and `janitor.seed
#    --check-command` says the exe is the one this install published, else the checkout's
#    own launcher running janitor.cli (Get-HermesRuntimeCommand -Module
#    janitor.cli, runtime.ps1: the same thing as
#    `.hermes\bin\hermes.exe --run-module janitor.cli`). A janitor.exe of
#    another install is never run for this one.
# 2. Its result contract (Get-JanitorEngineMessage, same as janitor-app.sh):
#    exit 0 updated, 1 failed, 2 refused (another update holds the lock),
#    130 cancelled; with --gateway the engine also leaves
#    $HermesHome\.update_engine_committed at its commit point and
#    $HermesHome\.update_exit_code once it ended. Only files written after this
#    run started count. A committed run that exits non-zero is an error the next
#    `janitor update` repairs (owner decision 2026-12-14).
# 3. Spanish (directive 17): ConvertTo-JanitorText turns upstream's English
#    result and stage lines into what the user reads.
#
# Windows PowerShell 5.1 reads a BOM-less .ps1 in the ANSI code page: this file
# is ASCII. Accents are \uXXXX escapes in templates (Get-JanitorText); values
# (paths, engine output) go in through -f untouched.
# The app itself is not updated here: on Windows only the engine is (see the
# F10-42 report for the NSIS installer task).

$script:JanitorCommand = $null     # the `janitor` command for this checkout, or $null (not a Janitor tree)
$script:JanitorReleaseBranch = 'stable'  # janitor/release_channel.py RELEASE_BRANCH: the one branch janitor update accepts
$script:JanitorRunStartedUtc = $null

# -TargetCommit (windows.ps1) is the signed release's engine commit: a full lowercase sha or nothing.
if ($TargetCommit -and $TargetCommit -cnotmatch '^[0-9a-f]{40}$') {
    [Console]::Error.WriteLine('-TargetCommit must be a full lowercase commit sha')
    exit 64
}

function Get-JanitorText {
    param([string]$Template, [object[]]$Values = @())
    return ([regex]::Unescape($Template) -f $Values)
}

function Get-JanitorFullPath([string]$Path) {
    return [System.IO.Path]::GetFullPath($Path).TrimEnd('\', '/')
}

# Whether the janitor.exe in $BinDir is the one this checkout publishes, asked to the
# checkout's own launcher (`janitor.seed --check-command`, exit 0): the exe itself is never
# run to find out.
function Test-JanitorCommandIsOurs([string]$Root, [string]$BinDir) {
    try {
        $checker = @(Get-HermesRuntimeCommand -InstallRoot $Root -Module 'janitor.seed')
    } catch {
        return $false
    }
    $checkerArgs = @()
    if ($checker.Count -gt 1) { $checkerArgs = $checker[1..($checker.Count - 1)] }
    & $checker[0] @checkerArgs '--check-command' $BinDir *> $null
    return ($LASTEXITCODE -eq 0)
}

# Sets $script:JanitorCommand (an argv prefix) for a Janitor checkout; leaves it
# $null otherwise. Throws like Get-HermesRuntimeCommand when the launcher is broken.
function Select-JanitorEngine([string]$Root) {
    $script:JanitorCommand = $null
    if (-not (Test-Path -LiteralPath (Join-Path $Root 'janitor\cli.py') -PathType Leaf)) { return }
    if ($env:USERPROFILE) {
        $exe = Join-Path $env:USERPROFILE '.local\bin\janitor.exe'
        $served = Join-Path $env:USERPROFILE '.janitor\hermes-agent'
        $same = [string]::Equals((Get-JanitorFullPath $Root), (Get-JanitorFullPath $served), [StringComparison]::OrdinalIgnoreCase)
        if ($same -and (Test-Path -LiteralPath $exe -PathType Leaf)) {
            if (Test-JanitorCommandIsOurs $Root (Split-Path -Parent $exe)) {
                $script:JanitorCommand = @($exe)
                Write-HandoffLog "JANITOR: the engine updates through $exe"
                return
            }
            Write-HandoffLog "JANITOR: $exe is not this install's janitor command; it is not run"
        }
    }
    $script:JanitorCommand = @(Get-HermesRuntimeCommand -InstallRoot $Root -Module 'janitor.cli')
    Write-HandoffLog ("JANITOR: the engine updates through " + ($script:JanitorCommand -join ' '))
}

# The arguments after the command: `update` with the flags janitor update's
# parser accepts. --branch only when the app passed -Branch (else the engine
# follows its release channel); never upstream's --channel or --force. Marks
# the start of the run: the engine's signal files must be newer.
function Get-JanitorUpdateArgs([bool]$Gateway, [bool]$BranchGiven, [string]$BranchName, [string]$Commit, [bool]$RemoteServed) {
    $janitorArgs = @('update', '--yes')
    if ($Gateway) { $janitorArgs += '--gateway' }
    $janitorArgs += '--keep-stash'
    # The engine updates only from its channel (directive 13, owner 2026-12-17): the branch the
    # app read from the checkout is forwarded only when it is that channel; the engine puts an
    # install left on another branch back on it.
    if ($BranchGiven -and $BranchName -ceq $script:JanitorReleaseBranch) { $janitorArgs += @('--branch', $BranchName) }
    elseif ($BranchGiven) { Write-HandoffLog "JANITOR: the app asked for branch $BranchName; the engine follows $($script:JanitorReleaseBranch)" }
    if ($Commit) { $janitorArgs += @('--commit', $Commit) }
    if ($RemoteServed) { $janitorArgs += '--no-gateway-restart' }
    $script:JanitorRunStartedUtc = [DateTime]::UtcNow
    # This request's own result (janitor/update_core.py RESULT_FILE_ENV): no other run writes
    # it, unlike the shared .update_exit_code a refused chat /update also leaves.
    $script:JanitorResultFile = Join-Path $HermesHome 'desktop-update\resultado-motor.json'
    Remove-Item -LiteralPath $script:JanitorResultFile -Force -ErrorAction SilentlyContinue
    $env:JANITOR_UPDATE_RESULT_FILE = $script:JanitorResultFile
    return $janitorArgs
}

# This request's result file, parsed ($null when the engine predates it or it is unreadable).
function Get-JanitorRunResult {
    if (-not $script:JanitorResultFile -or -not (Test-Path -LiteralPath $script:JanitorResultFile -PathType Leaf)) { return $null }
    try { return ([System.IO.File]::ReadAllText($script:JanitorResultFile) | ConvertFrom-Json) } catch { return $null }
}

function Test-JanitorFresh([string]$Path) {
    if (-not $script:JanitorRunStartedUtc) { return $false }
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    return (Get-Item -LiteralPath $Path).LastWriteTimeUtc -gt $script:JanitorRunStartedUtc
}

# The engine has run: what it hands to the processes started after it (the gateways
# relaunched, a later chat /update) must not name this request's result file
# (janitor-app.sh unsets it too). $script:JanitorResultFile keeps the path for reading.
function Clear-JanitorRunEnv {
    Remove-Item -LiteralPath 'Env:JANITOR_UPDATE_RESULT_FILE' -ErrorAction SilentlyContinue
}

# The Spanish result of a `janitor update` that did not exit 0.
function Get-JanitorEngineMessage([int]$Code, $Output, [bool]$GatewayMode) {
    Clear-JanitorRunEnv
    $committed = $false
    $ended = ''
    $reason = ''
    $own = Get-JanitorRunResult
    if ($own) {
        # This request's own result: never another run's (an engine that knows the file).
        $committed = [bool]$own.committed
        if ($null -ne $own.exit) { $ended = "$($own.exit)" }
        if ($own.reason) { $reason = "$($own.reason)" }
    } elseif ($Code -ne 2) {
        $committed = Test-JanitorFresh (Join-Path $HermesHome '.update_engine_committed')
        $exitFile = Join-Path $HermesHome '.update_exit_code'
        if (Test-JanitorFresh $exitFile) {
            try { $ended = ([System.IO.File]::ReadAllText($exitFile) -replace '[^0-9]', '') } catch { $ended = '' }
        }
    }
    $tail = @((@($Output) -join "`n") -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -Last 1)
    $detail = ''
    if ($tail.Count -gt 0) {
        $line = $tail[0].Trim()
        if ($line.Length -gt 300) { $line = $line.Substring(0, 300) }
        $detail = Get-JanitorText ' \u00daltimo mensaje del motor: {0}' @($line)
    }
    Write-HandoffLog "JANITOR: engine exit $Code, committed=$committed, exit file=$ended"
    if ($Code -eq 2 -and $reason -eq 'not_published') {
        return (Get-JanitorText 'No se actualiz\u00f3: la versi\u00f3n que trae la app todav\u00eda no est\u00e1 publicada en el canal de Janitor. No se cambi\u00f3 nada; vuelve a intentarlo m\u00e1s tarde.{0}' @($detail))
    }
    if ($Code -eq 2 -and $reason -eq 'unsupported') {
        return (Get-JanitorText 'No se actualiz\u00f3: el motor no admite la petici\u00f3n de actualizaci\u00f3n que le hizo la app (salida 2).{0}' @($detail))
    }
    if ($Code -eq 2) {
        return (Get-JanitorText 'No se actualiz\u00f3: ya hay otra actualizaci\u00f3n de Janitor en curso. Espera a que termine y vuelve a intentarlo.')
    }
    if ($committed) {
        return (Get-JanitorText 'El motor ya est\u00e1 en la versi\u00f3n nueva, pero la actualizaci\u00f3n no termin\u00f3 todos sus pasos (salida {0}). Ejecuta janitor update en un terminal: termina lo que falta.{1}' @($Code, $detail))
    }
    if ($Code -eq 130) {
        return (Get-JanitorText 'Actualizaci\u00f3n cancelada (salida 130).{0}' @($detail))
    }
    if ($GatewayMode -and -not $ended) {
        return (Get-JanitorText 'La actualizaci\u00f3n del motor se cort\u00f3 antes de terminar (salida {0}). Vuelve a intentarlo: janitor update resuelve primero lo que qued\u00f3 a medias.{1}' @($Code, $detail))
    }
    return (Get-JanitorText 'La actualizaci\u00f3n del motor fall\u00f3 (salida {0}).{1}' @($Code, $detail))
}

# What the user reads (result file, progress window) is Spanish: upstream's
# English lines, by shape. Text already Spanish, or unknown, passes unchanged.
function ConvertTo-JanitorText([string]$Message) {
    if (-not $Message) { return $Message }
    switch -Regex -CaseSensitive ($Message) {
        '^update did not complete$' { return (Get-JanitorText 'La actualizaci\u00f3n no termin\u00f3.') }
        '^Update complete\.$' { return (Get-JanitorText 'Actualizaci\u00f3n completa.') }
        '^Update complete\. Reopen Hermes' { return (Get-JanitorText 'Actualizaci\u00f3n completa, pero Janitor no pudo volver a abrirse solo. \u00c1brelo t\u00fa para terminar.') }
        '^Update aborted: cannot enter the install root' { return (Get-JanitorText 'Actualizaci\u00f3n cancelada: no se puede entrar en la carpeta de instalaci\u00f3n. No se cambi\u00f3 nada.') }
        '^Update aborted: the Hermes window' { return (Get-JanitorText 'Actualizaci\u00f3n cancelada: la ventana de Janitor no se cerr\u00f3 a tiempo. No se cambi\u00f3 nada. Cierra Janitor del todo y vuelve a intentarlo.') }
        '^Another Hermes update is already running' { return (Get-JanitorText 'No se actualiz\u00f3: ya hay otra actualizaci\u00f3n de Janitor en curso, o la app abandon\u00f3 este traspaso. No se cambi\u00f3 nada.') }
        '^(Installation launcher|This older installation)' { return (Get-JanitorText 'Actualizaci\u00f3n cancelada: falta o no responde el lanzador de la instalaci\u00f3n. No se cambi\u00f3 nada. Reinstala Janitor desde su instalador.') }
        '^Update failed \(exit (-?\d+)\)' { return (Get-JanitorText 'La actualizaci\u00f3n fall\u00f3 (salida {0}). Ejecuta janitor debug share en un terminal para enviar un informe.' @($Matches[1])) }
        '^Update recovery could not stop' { return (Get-JanitorText 'La recuperaci\u00f3n de la actualizaci\u00f3n no pudo detener todos sus procesos. Janitor no se reinici\u00f3 para no pisar la instalaci\u00f3n en curso. Espera a que termine o reinicia Windows, y vuelve a abrir Janitor.') }
        '^Hermes was updated, but .*gateway start --all' { return (Get-JanitorText 'Janitor se actualiz\u00f3, pero no pudo reiniciar todos los gateways de mensajer\u00eda. Ejecuta janitor gateway start --all en un terminal.') }
        '^Hermes was updated, but ' { return (Get-JanitorText 'Janitor se actualiz\u00f3, pero qued\u00f3 alg\u00fan paso pendiente. Ejecuta janitor update en un terminal: termina lo que falta; el registro de la actualizaci\u00f3n tiene el detalle.') }
        '^Waiting for Hermes to close$' { return 'Esperando a que Janitor se cierre' }
        '^Updating code and dependencies$' { return (Get-JanitorText 'Actualizando c\u00f3digo y dependencias') }
        '^Retrying update$' { return (Get-JanitorText 'Reintentando la actualizaci\u00f3n') }
        '^Rebuilding Desktop$' { return 'Recompilando la app' }
        '^Opening Hermes$' { return 'Abriendo Janitor' }
    }
    return $Message
}
