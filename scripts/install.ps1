# Hermes Agent bootstrap: git checkout + venv + hermes command on PATH.
# Heavy dependencies (tool binaries, browsers, node) are pm's job after
# this: `hermes pm install`. Stage protocol kept for Hermes-Setup:
#   -Manifest             print the stage list as JSON
#   -Stage NAME [-Json]   run one stage
#   -NonInteractive       skip stages that need input
#   -SkipSetup            deprecated alias for -NonInteractive
#   -IncludeDesktop       add the desktop build stage
#   -InstallGatewayService  run Hermes in the background at login, so routines
#                         and phone connections work without opening Hermes
#                         (best effort, also with -NonInteractive)
#   -NoGatewayService     do not install the background service; the choice
#                         is saved
#   -ProtocolVersion      print the stage protocol version
#   -SkipBrowser          do not install the browser (Chromium); remembered by
#                         later installs and `hermes update`, undone by
#                         `hermes pm install chromium`
#   -SkipComputerUse      do not install the computer-use driver (cua-driver);
#                         remembered the same way, undone by
#                         `hermes pm install cua-driver`
#   -Verbose              stream every child command's output (the default
#                         with redirected output and in CI)
#   -Channel stable|main  stable (default): the latest published release, then
#                         release to release; main: every commit. Also
#                         $env:HERMES_INSTALL_CHANNEL (the only way under
#                         `irm | iex`); an explicit choice is saved like
#                         `hermes update --set-channel`
[CmdletBinding(PositionalBinding=$false)]
param(
    [string]$Branch = "stable",  # Janitor: the fork's release channel (janitor/release_channel.py RELEASE_BRANCH)
    [string]$Commit = "",
    [string]$Channel = "",  # Janitor: upstream's release channels do not apply; -Channel is refused (Invoke-JanitorPreflight)
    [string]$HermesHome = "$env:USERPROFILE\.janitor",  # Janitor: never an inherited HERMES_HOME (a Hermes install's)
    [string]$InstallDir = "$env:USERPROFILE\.janitor\hermes-agent",  # Janitor
    [switch]$Manifest,
    [string]$Stage,
    [switch]$ProtocolVersion,
    [switch]$NonInteractive,
    # Pre-rework spelling of -NonInteractive, still accepted so install
    # wrappers written against the old switch keep binding (#125350).
    [switch]$SkipSetup,
    [switch]$Json,
    [switch]$IncludeDesktop,
    # Hermes-Setup's "Run Hermes in the background at login" box: -InstallGatewayService
    # installs the login service best-effort even with -NonInteractive; -NoGatewayService
    # records the opt-out. Neither: the gateway stage asks (interactive runs only).
    [switch]$InstallGatewayService,
    [switch]$NoGatewayService,
    # Same opt-out as install.sh --skip-browser: PM records it, so later
    # installs and `hermes update` keep the browser off until
    # `hermes pm install chromium` opts back in.
    [switch]$SkipBrowser,
    [switch]$SkipComputerUse,
    [switch]$WithBrowser,  # Janitor: no Chromium in the base; it downloads the first time the agent browses
    [switch]$WithComputerUse,  # Janitor: no cua-driver in the base
    # Print the paths this install would use, as JSON on stdout, and exit
    # without touching anything. The first question on any "installer says a
    # path doesn't exist" report is which paths it actually resolved --
    # especially on profiles Windows exposes through an 8.3 alias.
    #   powershell -File install.ps1 -ShowResolvedPaths
    [switch]$ShowResolvedPaths
)

$ErrorActionPreference = "Stop"

# -SkipSetup is the pre-rework spelling of -NonInteractive.
if ($SkipSetup) { $NonInteractive = $true }
if (-not $WithBrowser) { $SkipBrowser = [switch]$true }; if (-not $WithComputerUse) { $SkipComputerUse = [switch]$true }  # Janitor: opt-in only

# --- Dot-source guard (part 1: detect) ---------------------------------------
# Tests (and any embedding host) dot-source this file (`. install.ps1`) to get
# at its FUNCTIONS. Only the definitions must enter the caller's session --
# the install itself must never run, not even its side-effectful-looking
# prologue (the 8.3 normalization below rewrites process env vars). Dot-sourced
# files see InvocationName '.'; a real invocation sees the script
# path/expression. The flag is checked before the entry dispatch at the bottom
# (part 2), so dot-sourcing still loads every function definition.
$script:IsDotSourced = $MyInvocation.InvocationName -eq '.'
# `iex (irm .../install.ps1)` runs this text inside the caller's session,
# where `exit` closes their PowerShell window (or ends their script). Only a
# script file (-File, `& .\install.ps1`) owns its process and may exit with a
# code. A scriptblock literal records the file its text was parsed from;
# iex'd text has none. ($MyInvocation.MyCommand.Path is the CALLER's script
# under iex, so it cannot tell the two apart.)
$script:RunAsFile = [bool]{}.File
# $PSBoundParameters inside a FUNCTION refers to the function's own binding,
# so the script's binding is captured here, once, at script scope.
$script:BoundParams = $PSBoundParameters
# Under iex, script scope is the caller's session and outlives a run; start
# each run without the previous run's answer (see Set-LauncherUserPath).
$script:BinDirOnCallerPath = $null
$RepoUrl = if ($env:HERMES_REPO_URL) { $env:HERMES_REPO_URL } else { "https://github.com/reck74/Janitor-Agent.git" }  # Janitor: the fork

# --- BEGIN GENERATED: bootstrap pins (scripts/gen-bootstrap-pins.py) ---
# Derived from pm/lock.json. DO NOT EDIT BY HAND:
# run scripts/gen-bootstrap-pins.py after a pin bump.
$script:UvPinVersion = "0.13.5"
$script:UvPinFiles = @{
    "win32-x64" = @{
        Url    = "https://github.com/astral-sh/uv/releases/download/0.13.5/uv-x86_64-pc-windows-msvc.zip"
        MirrorUrl = "https://hermes-assets.nousresearch.com/upstream/sha256/a38b8d1902b7cfbc76b423ba1bb456f623f42064cdc72628b6075b89afd1019a"
        Sha256 = "a38b8d1902b7cfbc76b423ba1bb456f623f42064cdc72628b6075b89afd1019a"
    }
    "win32-arm64" = @{
        Url    = "https://github.com/astral-sh/uv/releases/download/0.13.5/uv-aarch64-pc-windows-msvc.zip"
        MirrorUrl = "https://hermes-assets.nousresearch.com/upstream/sha256/09f47edf90726084a70f9426f6e3ca4f46e9bf7cbf23b1716ec64d60b055fae3"
        Sha256 = "09f47edf90726084a70f9426f6e3ca4f46e9bf7cbf23b1716ec64d60b055fae3"
    }
}

$script:GitPinVersion = "2.56.1+1"
$script:GitPinFiles = @{
    "win32-x64" = @{
        Url    = "https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.1/PortableGit-2.56.1-64-bit.7z.exe"
        MirrorUrl = "https://hermes-assets.nousresearch.com/upstream/sha256/9dd04a608ceb5f6ab32a73709e0ecb159d211da71b697c45ff81f6dd0c6b49c7"
        Sha256 = "9dd04a608ceb5f6ab32a73709e0ecb159d211da71b697c45ff81f6dd0c6b49c7"
    }
    "win32-arm64" = @{
        Url    = "https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.1/PortableGit-2.56.1-arm64.7z.exe"
        MirrorUrl = "https://hermes-assets.nousresearch.com/upstream/sha256/0dca0d9f760924a7e6752235d7dd6eb1a9b508ee714b6ed15d89252e5a58c5c9"
        Sha256 = "0dca0d9f760924a7e6752235d7dd6eb1a9b508ee714b6ed15d89252e5a58c5c9"
    }
}
# --- END GENERATED: bootstrap pins ---

# ============================================================================
# 8.3 short-path normalization
# ============================================================================
# Windows generates an 8.3 short alias for a user-profile folder whose name
# contains a space ("First Last" -> FIRST~1.LAS), a dot, or an accented
# character. It can then expose %TEMP%, %TMP%, %LOCALAPPDATA%, %APPDATA% and
# %USERPROFILE% -- plus everything derived from them, including the default
# HERMES_HOME and InstallDir -- in that short form:
#   C:\Users\FIRST~1.LAS\AppData\Local\Temp
# PowerShell's FileSystem provider mishandles the aliased component once it
# reaches a provider cmdlet (Tee-Object -FilePath, Out-File, New-Item,
# Test-Path), throwing "An object at the specified path ... does not exist".
# Expanding every profile-rooted path back to long form once, up front, lets
# every downstream cmdlet and child process see something the provider can
# resolve. Three resolvers, tried in order, because no single one covers every
# host:
#   1. kernel32!GetLongPathNameW -- expands any 8.3 component regardless of
#      locale.
#   2. Scripting.FileSystemObject -- fallback where P/Invoke is blocked.
#   3. Profile-root substitution -- when the volume has 8.3 generation
#      disabled or the alias is stale, neither resolver can expand the name
#      because it no longer maps to anything on disk. The aliased component
#      is always the profile folder itself (everything below it was created
#      long), so swap in a profile root we can prove is long and reattach
#      the tail.
# All three degrade to returning the input untouched, so a host where none
# of them apply -- including non-Windows -- behaves exactly as before.

$script:LongProfileRoot = $null

function Write-PathDiag {
    # Diagnostics for this block go to stderr, never stdout: the stage
    # protocol hands drivers a single line of JSON on stdout and a stray note
    # would break anything parsing it. Suppressed entirely under
    # -ShowResolvedPaths, which is a machine-readable query: Windows
    # PowerShell 5.1 wraps any native-command stderr in a NativeCommandError
    # and folds it back into the caller's own stream, so a child writing here
    # at all is enough to corrupt a 5.1 caller's capture. The JSON already
    # carries everything these lines say.
    param([string]$Message)
    if ($ShowResolvedPaths) { return }
    [Console]::Error.WriteLine("[hermes] $Message")
}

function Get-LongProfileRoot {
    # The user's profile directory in long form, or '' when every source we
    # can reach is itself aliased. Cached: this runs per env var.
    if ($null -ne $script:LongProfileRoot) { return $script:LongProfileRoot }
    $script:LongProfileRoot = ''

    # %USERPROFILE% first: it is what the rest of the install derives from.
    # Then the HOMEDRIVE/HOMEPATH pair, then the profile's parent (C:\Users
    # never carries an alias) plus %USERNAME%, which stays the long account
    # name even when every path is short.
    $envProfile = [Environment]::GetEnvironmentVariable('USERPROFILE')
    $shellProfile = [Environment]::GetFolderPath('UserProfile')
    $candidates = @($envProfile, $shellProfile, "$env:HOMEDRIVE$env:HOMEPATH")
    foreach ($anchor in @($envProfile, $shellProfile)) {
        if ($anchor -and $env:USERNAME) {
            $parent = Split-Path -Parent $anchor.TrimEnd('\', '/')
            if ($parent) { $candidates += (Join-Path $parent $env:USERNAME) }
        }
    }

    foreach ($candidate in $candidates) {
        if ([string]::IsNullOrWhiteSpace($candidate)) { continue }
        # Trailing separators make Split-Path -Parent return the directory
        # itself, which would silently break the ancestry check downstream.
        $candidate = $candidate.TrimEnd('\', '/')
        if (-not $candidate) { continue }
        if ($candidate -match '~\d') { continue }
        try {
            if (Test-Path -LiteralPath $candidate -PathType Container) {
                $script:LongProfileRoot = $candidate
                break
            }
        } catch {
            # Unreadable candidate (denied, malformed): try the next one.
        }
    }

    return $script:LongProfileRoot
}

function Expand-ShortProfileRoot {
    # Rebuild $Path onto a known-long profile root when its aliased component
    # is the profile folder. Returns $Path unchanged when it isn't, so a
    # custom TEMP on another volume (D:\SHORT~1\Temp) is never rewritten.
    param([string]$Path)

    $longRoot = Get-LongProfileRoot
    if (-not $longRoot) { return $Path }
    $longRootParent = Split-Path -Parent $longRoot
    if (-not $longRootParent) { return $Path }

    $node = $Path
    $tail = ''
    while ($node -and ($node -match '~\d')) {
        $leaf = Split-Path -Leaf $node
        $parent = Split-Path -Parent $node
        if (-not $parent) { return $Path }
        if ($leaf -match '~\d') {
            # Candidate profile folder. Only substitute when it sits in the
            # same directory as the real profile (both C:\Users).
            if ($parent -ne $longRootParent) { return $Path }
            if ($tail) { return (Join-Path $longRoot $tail) }
            return $longRoot
        }
        $tail = if ($tail) { Join-Path $leaf $tail } else { $leaf }
        $node = $parent
    }
    return $Path
}

function ConvertTo-LongPath {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return $Path }
    # Only 8.3 short names carry a tilde+digit ("~1"); skip every resolver
    # for ordinary long paths, which is the overwhelmingly common case.
    if ($Path -notmatch '~\d') {
        $script:LastResolver = 'skipped-long-path'
        return $Path
    }

    # 1. kernel32. Compiled on first use only, so a normal profile never pays
    #    the Add-Type cost (this file is re-entered once per install stage).
    try {
        if (-not ([System.Management.Automation.PSTypeName]'HermesInstall.LongPath').Type) {
            Add-Type -Namespace 'HermesInstall' -Name 'LongPath' -MemberDefinition @'
[DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
public static extern int GetLongPathNameW(string lpszShortPath, System.Text.StringBuilder lpszLongPath, int cchBuffer);
'@
        }
        $buffer = New-Object System.Text.StringBuilder 4096
        $length = [HermesInstall.LongPath]::GetLongPathNameW($Path, $buffer, $buffer.Capacity)
        if ($length -gt $buffer.Capacity) {
            $buffer = New-Object System.Text.StringBuilder $length
            $length = [HermesInstall.LongPath]::GetLongPathNameW($Path, $buffer, $buffer.Capacity)
        }
        if ($length -gt 0) {
            $expanded = $buffer.ToString()
            if ($expanded -and $expanded -notmatch '~\d') {
                $script:LastResolver = 'kernel32'
                return $expanded
            }
        }
    } catch {
        # Not Windows, or P/Invoke denied by policy: try the next resolver.
    }

    # 2. COM. Validate the result the same way the kernel32 branch does: this
    #    resolver can report success and still hand back a path that carries
    #    the alias (observed on a windows-latest runner). An unexpanded
    #    result counts as failure and falls through.
    try {
        $fso = New-Object -ComObject Scripting.FileSystemObject
        $resolved = $null
        if ($fso.FolderExists($Path))   { $resolved = $fso.GetFolder($Path).Path }
        elseif ($fso.FileExists($Path)) { $resolved = $fso.GetFile($Path).Path }
        if ($resolved -and $resolved -notmatch '~\d') {
            $script:LastResolver = 'com'
            return $resolved
        }
    } catch {
        # COM unavailable / locked-down host: try the next resolver.
    }

    # 3. The alias resolves to nothing. Rebuild from a long profile root.
    $rebuilt = Expand-ShortProfileRoot $Path
    $script:LastResolver = if ($rebuilt -ne $Path) { 'profile-root' } else { 'none' }
    return $rebuilt
}

function Set-LongProfileEnvVars {
    # Normalize every profile-rooted variable the install reads, not just
    # %TEMP%: the desktop stage derives InstallDir from %LOCALAPPDATA%, and a
    # short root there fails the post-build probe after a successful build.
    # Returns $true when anything was rewritten.
    $rewrote = $false
    $script:NormalizedPathRewrites = @{}
    foreach ($name in @('TEMP', 'TMP', 'LOCALAPPDATA', 'APPDATA', 'USERPROFILE')) {
        $current = [Environment]::GetEnvironmentVariable($name)
        if (-not $current) { continue }
        $expanded = ConvertTo-LongPath $current
        if ($expanded -and $expanded -ne $current) {
            Set-Item -Path "Env:$name" -Value $expanded
            $rewrote = $true
            $script:NormalizedPathRewrites[$name] = $expanded
        }
    }
    return $rewrote
}

# ConvertTo-LongPath only assigns $script:LastResolver when a ~\d short path
# actually needs expansion, so an ordinary long profile leaves it unset --
# and the report below reads it unconditionally. 'none' is the resolver's own
# value for "nothing ran".
$script:LastResolver = 'none'
$script:NormalizedPathRewrites = @{}

# (Dot-source guard, prologue side: a dot-source must not rewrite the
# caller's process env, so the normalization prologue runs only on real
# entry. Called from the entry dispatch below, before -ProtocolVersion and
# every other switch, so the resolved paths are always the install's own.)
# The physical path of $Path, whether or not it exists: GetFullPath applies `..`, then every
# junction or symbolic link on the way is replaced by its target.
function Resolve-JanitorPhysicalPath([string]$Path, [int]$Depth = 0) {
    $full = [IO.Path]::GetFullPath($Path)
    if ($Depth -ge 40) { return $full.TrimEnd('\', '/') }
    $root = [IO.Path]::GetPathRoot($full)
    $out = $root
    foreach ($part in $full.Substring($root.Length).Split([char[]]@('\', '/'), [StringSplitOptions]::RemoveEmptyEntries)) {
        $next = Join-Path $out $part
        $item = $null
        if (Test-Path -LiteralPath $next) {
            # A component that exists but cannot be inspected, or a reparse point (junction,
            # symbolic link) whose target cannot be read, is never taken at face value.
            try { $item = Get-Item -LiteralPath $next -Force -ErrorAction Stop } catch { throw "no se puede inspeccionar $next" }
        }
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            $target = @($item.Target)[0]
            if (-not $target) { throw "no se puede leer el destino de $next" }
            if (-not [IO.Path]::IsPathRooted($target)) { $target = Join-Path $out $target }
            $next = Resolve-JanitorPhysicalPath $target ($Depth + 1)
        }
        $out = $next
    }
    return $out.TrimEnd('\', '/')
}

function Initialize-ResolvedPaths {
    $script:NormalizedProfilePaths = Set-LongProfileEnvVars

    # Re-derive the install paths now that the env vars behind their defaults
    # are long. An explicitly passed -HermesHome / -InstallDir is normalized
    # in place rather than replaced, so a caller's choice is never
    # overwritten by a default. The script's own $PSBoundParameters was
    # captured at script scope ($script:BoundParams) because a function body
    # sees its own binding, not the script's.
    $resolvedHome = if ($script:BoundParams.ContainsKey('HermesHome')) {
        ConvertTo-LongPath $HermesHome
    } else {
        ConvertTo-LongPath "$env:USERPROFILE\.janitor"  # Janitor: the default above, from the now-long profile
    }
    $resolvedDir = if ($script:BoundParams.ContainsKey('InstallDir')) {
        ConvertTo-LongPath $InstallDir
    } else {
        Join-Path $resolvedHome 'hermes-agent'
    }
    # A HermesHome equal to or inside InstallDir puts the pm tool store
    # (<home>\tools) inside the checkout: the repository stage's
    # occupied-directory preflight then refuses every retry after the first
    # run populated it, and `git stash --include-untracked` would sweep the
    # toolchain into the stash. Refuse before anything downloads (#124526)
    # unless HERMES_RUNTIME_DIR parks the store outside the checkout.
    # The store lands in HERMES_RUNTIME_DIR when set (Get-PmStoreRoot), else under HermesHome.
    $cmpStore = if ($env:HERMES_RUNTIME_DIR) { "$env:HERMES_RUNTIME_DIR" } else { "$resolvedHome" }
    $cmpStore = $cmpStore.TrimEnd('\', '/')
    $cmpDir = "$resolvedDir".TrimEnd('\', '/')
    $dirPrefix = $cmpDir + [IO.Path]::DirectorySeparatorChar
    $storeInside = $cmpStore -eq $cmpDir -or
        $cmpStore.StartsWith($dirPrefix, [StringComparison]::OrdinalIgnoreCase)
    if ($storeInside) {
        Fail "HermesHome ($resolvedHome) cannot be the install directory or live inside it ($resolvedDir): the tool store would land inside the checkout. Use a separate -HermesHome, or point HERMES_RUNTIME_DIR outside -InstallDir."
    }
    # Janitor: Hermes lives in ~\.hermes and, on Windows, %LOCALAPPDATA%\hermes; Janitor never
    # installs into either nor keeps its home there. Compared as physical paths (junctions and
    # symbolic links resolved, `..` applied), so neither can hide them.
    $hermesRoots = @("$env:USERPROFILE\.hermes")
    if ($env:LOCALAPPDATA) { $hermesRoots += "$env:LOCALAPPDATA\hermes" }
    foreach ($janitorPath in @($resolvedDir, $resolvedHome)) {
        try {
            $candidate = Resolve-JanitorPhysicalPath $janitorPath
            $protectedRoots = foreach ($hermesRoot in $hermesRoots) {
                @{ Root = $hermesRoot; Paths = @(([IO.Path]::GetFullPath($hermesRoot)).TrimEnd('\', '/'), (Resolve-JanitorPhysicalPath $hermesRoot)) }
            }
        } catch {
            Fail (Get-JanitorText "No se pudo comprobar la carpeta {0} ({1}): Janitor no instala en una ruta que no puede verificar. Elige otra con -InstallDir o -HermesHome." @($janitorPath, "$_")) other
        }
        foreach ($entry in $protectedRoots) {
            $hermesRoot = $entry.Root
            foreach ($protected in $entry.Paths) {
                if ($candidate -eq $protected -or $candidate.StartsWith($protected + '\', [StringComparison]::OrdinalIgnoreCase)) {
                    Fail (Get-JanitorText "Janitor no se instala dentro de {1} (es de otra instalaci\u00f3n): {0}. Elige otra carpeta con -InstallDir o -HermesHome." @($janitorPath, $hermesRoot)) other
                }
            }
        }
    }
    # The param() variables live in the CALLER's scope, which is the script
    # scope only under -File. Under the documented
    # `& ([scriptblock]::Create((irm ...)))` install they live in the
    # scriptblock's scope and `$script:` names the caller's session instead,
    # so `$script:HermesHome` read '' and every stage's bare $HermesHome kept
    # the un-normalized value. Scope 1 is where param() bound in every mode
    # (-File, scriptblock, dot-source).
    Set-Variable -Scope 1 -Name HermesHome -Value $resolvedHome
    Set-Variable -Scope 1 -Name InstallDir -Value $resolvedDir
    $env:HERMES_HOME = $resolvedHome

    # Captured here, where the values are final. The report goes to STDOUT as
    # JSON under -ShowResolvedPaths: on Windows a child's stderr does not
    # reliably reach a parent process, and the first question on any
    # "installer says a path doesn't exist" report is which paths it
    # actually resolved.
    $script:ResolvedPathReport = @{
        long_profile_root = (Get-LongProfileRoot)
        normalized        = $script:NormalizedPathRewrites
        resolver          = $script:LastResolver
        temp              = $env:TEMP
        hermes_home       = $resolvedHome
        install_dir       = $resolvedDir
    }
}

# Resolve the pm store root (same resolution as pm's store_root()):
# $env:HERMES_RUNTIME_DIR wins, else <HermesHome>\tools.
function Get-PmStoreRoot {
    if ($env:HERMES_RUNTIME_DIR) { return $env:HERMES_RUNTIME_DIR }
    return (Join-Path $HermesHome "tools")
}

# The MACHINE's architecture (registry PROCESSOR_ARCHITECTURE), not the
# interpreter's — an x64 powershell on Windows-on-ARM must stage arm64.
function Get-WindowsArch {
    $machineArch = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment' -ErrorAction SilentlyContinue).PROCESSOR_ARCHITECTURE
    if ($machineArch -eq 'ARM64') { return 'arm64' }
    return 'x64'
}

# Mirror bytes must match the same pin; corruption is never a cache miss.
function Invoke-VerifiedDownload {
    param(
        [Parameter(Mandatory = $true)][string]$Url,
        [Parameter(Mandatory = $true)][string]$Sha256,
        [Parameter(Mandatory = $true)][string]$OutFile,
        [string]$MirrorUrl = ""
    )
    $urls = @($Url)
    if ($MirrorUrl -and $MirrorUrl -ne $Url) { $urls += $MirrorUrl }
    $httpFailure = ""
    foreach ($candidate in $urls) {
        try {
            Invoke-DownloadWithProgress -Uri $candidate -OutFile $OutFile
        } catch {
            $errorType = $_.Exception.GetType().FullName
            if ($_.Exception -is [System.Net.WebException]) {
                # Windows PowerShell 5.1: DNS/connect/HTTP failures.
                if ($_.Exception.Status -in @('TrustFailure', 'SecureChannelFailure')) { throw }
            } elseif ($errorType -eq 'System.Net.Http.HttpRequestException') {
                # pwsh 7: DNS/connect failures. A TLS trust failure arrives
                # with an AuthenticationException inside and is never a routing
                # problem. (Matched by name: 5.1 may not load System.Net.Http.)
                $inner = $_.Exception.InnerException
                if ($inner -and $inner.GetType().FullName -eq 'System.Security.Authentication.AuthenticationException') { throw }
            } elseif ($errorType -ne 'Microsoft.PowerShell.Commands.HttpResponseException') {
                throw
            }
            $httpFailure = $_.Exception.Message
            continue
        }
        $digest = (Get-FileHash -Path $OutFile -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($digest -eq $Sha256.ToLowerInvariant()) { return }
        Remove-Item -Path $OutFile -Force -ErrorAction SilentlyContinue
        # Wrong bytes = tampering or a corrupt mirror, not a routing problem.
        Fail "download digest mismatch for $candidate (expected $Sha256, got $digest)" download_digest_mismatch
    }
    $tried = $urls -join " or "
    if ($httpFailure) {
        Fail "failed to download from $tried : $httpFailure" download_failed
    }
    Fail "failed to download from $tried" download_failed
}

# Best-effort: how big is $Uri, per the server? Returns 0 when the server
# doesn't say (missing/blocked Content-Length on a redirect chain), never
# throws -- a failed probe here must fall back to an indeterminate bar, not
# abort a download that Invoke-WebRequest itself would still complete.
function Get-RemoteContentLength([string]$Uri) {
    try {
        $resp = Invoke-WebRequest -Uri $Uri -Method Head -UseBasicParsing -ErrorAction Stop
        $len = $resp.Headers['Content-Length']
        if ($len) { return [long]([string]$len -split ',' | Select-Object -First 1) }
    } catch {
        # HEAD unsupported / blocked: fall back silently.
    }
    return 0
}

# Runs the same Invoke-WebRequest call the direct version made, on a
# separate runspace, so the main thread can drive Write-Progress off
# $OutFile's size on disk while it downloads. This preserves the exact
# exception TYPE Invoke-VerifiedDownload's catch block dispatches on for
# both PS 5.1 and pwsh 7 -- EndInvoke's terminating error is unwrapped via
# .InnerException before it is rethrown, so the caller sees the same
# WebException / HttpRequestException / HttpResponseException it would
# have gotten from a direct call.
function Invoke-DownloadWithProgress {
    param(
        [Parameter(Mandatory = $true)][string]$Uri,
        [Parameter(Mandatory = $true)][string]$OutFile
    )
    if (Test-Path $OutFile) { Remove-Item -Path $OutFile -Force -ErrorAction SilentlyContinue }

    $totalBytes = Get-RemoteContentLength $Uri
    $activity = "Downloading $(Split-Path -Leaf $Uri)"

    $ps = [powershell]::Create()
    $ps.AddScript({
        param($Uri, $OutFile)
        # Invoke-WebRequest's own progress bar fights ours (and is a known
        # throughput killer); we're rendering progress from outside, so
        # turn it off inside the runspace.
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -Uri $Uri -OutFile $OutFile -UseBasicParsing
    }).AddArgument($Uri).AddArgument($OutFile) | Out-Null

    $handle = $ps.BeginInvoke()
    try {
        while (-not $handle.IsCompleted) {
            Start-Sleep -Milliseconds 200
            $haveBytes = if (Test-Path $OutFile) { (Get-Item $OutFile).Length } else { 0 }
            if ($totalBytes -gt 0) {
                $pct = [math]::Min(100, [math]::Round(($haveBytes / $totalBytes) * 100))
                $haveMb = [math]::Round($haveBytes / 1MB, 1)
                $totalMb = [math]::Round($totalBytes / 1MB, 1)
                Write-Progress -Activity $activity -Status "$haveMb MB / $totalMb MB" -PercentComplete $pct
            } else {
                # Unknown size: PercentComplete -1 draws an indeterminate/marquee
                # bar in hosts that support it, and is simply ignored elsewhere.
                $haveMb = [math]::Round($haveBytes / 1MB, 1)
                Write-Progress -Activity $activity -Status "$haveMb MB (size unknown)" -PercentComplete -1
            }
        }
        $ps.EndInvoke($handle) | Out-Null
        # Invoke-WebRequest's HTTP/DNS failures are non-terminating inside the
        # runspace: EndInvoke returns normally and the error sits in the stream.
        $streamError = if ($ps.Streams.Error.Count) { $ps.Streams.Error[0].Exception } else { $null }
    } catch {
        $inner = $_.Exception.InnerException
        if ($inner) { throw $inner } else { throw }
    } finally {
        Write-Progress -Activity $activity -Completed
        $ps.Dispose()
    }
    # Rethrown as-is (outside the unwrapping catch) so the caller classifies it
    # and tries the next candidate.
    if ($streamError) { throw $streamError }
}

# Provision uv for this host from the pinned pm/lock.json artifact. Stages
# the EXACT artifact pm itself uses into the same store slot
# (<store>\uv-<version>-<target>\), sha256-verified, so pm adopts the same
# bytes — no astral-latest, no irm|iex. Returns the uv.exe path.
function Get-Uv {
    # Always the pinned artifact, never a uv already on PATH: Hermes runs only
    # its own packaged toolchain.
    $target = "win32-$(Get-WindowsArch)"
    $pin = $script:UvPinFiles[$target]
    if (-not $pin) {
        Fail "no pinned uv artifact for $target; Hermes does not support this host" unsupported_platform
    }
    $entry = Join-Path (Get-PmStoreRoot) "uv-$($script:UvPinVersion)-$target"
    $uvExe = Join-Path $entry "uv.exe"
    if (Test-Path $uvExe) {
        if (Test-UvAtLeastPin $uvExe) { return $uvExe }
        Log "cached pinned uv does not run; downloading our own copy"
        Remove-Item -Path $uvExe -Force
    }
    Log "downloading uv $($script:UvPinVersion) ($target)"
    $tmpDir = Join-Path ([IO.Path]::GetTempPath()) "hermes-uv-bootstrap-$PID"
    try {
        New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
        $zipPath = Join-Path $tmpDir "uv.zip"
        Invoke-VerifiedDownload -Url $pin.Url -MirrorUrl $pin.MirrorUrl -Sha256 $pin.Sha256 -OutFile $zipPath
        $extractDir = Join-Path $tmpDir "unpacked"
        Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force
        # The zip carries uv.exe (+ uvx.exe) at the root or under one
        # versioned wrapper dir — take whichever layout arrived.
        $found = Get-ChildItem -Path $extractDir -Filter "uv.exe" -Recurse | Select-Object -First 1
        if (-not $found) { Fail "uv.exe not found in the downloaded archive" uv_unusable }
        New-Item -ItemType Directory -Force -Path $entry | Out-Null
        Move-Item -Path $found.FullName -Destination $uvExe -Force
        $uvx = Get-ChildItem -Path $extractDir -Filter "uvx.exe" -Recurse | Select-Object -First 1
        if ($uvx) { Move-Item -Path $uvx.FullName -Destination (Join-Path $entry "uvx.exe") -Force }
    } finally {
        Remove-Item -Path $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (-not (Test-UvAtLeastPin $uvExe)) { Fail "pinned uv staged but does not run on this host" uv_unusable }
    return $uvExe
}

# git.exe can be present while git-remote-https is not: an older installer
# moved the tree with Move-Item, which left half of it behind on a sharing
# violation (see Invoke-WhileHeld). --exec-path is where git looks up
# remote helpers, so a tree that fails this is not an install.
function Test-PinnedGitHttpsReady([string]$GitExe) {
    if (-not (Test-Path -LiteralPath $GitExe)) { return $false }
    $global:LASTEXITCODE = 0
    try {
        # git writes --exec-path as UTF-8, and Windows PowerShell 5.1 decodes a captured native
        # stdout with the console code page: an install under a profile name with an accent or a
        # non-Latin character came back as mojibake, Test-Path failed, and every repair
        # re-extracted the pinned tree and then refused it (git_extract_failed). Same seam as
        # `uv python find` below.
        $exec = Invoke-Native -Utf8Output { & $GitExe --exec-path 2>$null }
    } catch {
        return $false
    }
    if ($LASTEXITCODE -or -not $exec) { return $false }
    # No .exe suffix when pwsh drives a POSIX git (the Linux installer tests).
    $core = "$exec".Trim()
    return ((Test-Path -LiteralPath (Join-Path $core 'git-remote-https.exe')) -or
            (Test-Path -LiteralPath (Join-Path $core 'git-remote-https')))
}

# A file held without delete sharing (Defender scanning fresh files, a
# lingering post-install child) refuses a directory rename or delete for a
# few seconds. Windows PowerShell's Move-Item then copies file by file and
# stops at the held one, leaving cmd\git.exe without git-remote-https at the
# destination; [IO.Directory]::Move on one volume is a single rename that
# moves all or nothing. Retry like pm's Store.publish so a passing hold
# does not fail the install.
function Invoke-WhileHeld([scriptblock]$Action) {
    $delay = 1
    for ($attempt = 1; ; $attempt++) {
        try { & $Action; return } catch {
            $e = $_.Exception
            if ($e -is [System.Management.Automation.MethodInvocationException]) { $e = $e.InnerException }
            $held = ($e -is [IO.IOException]) -or ($e -is [UnauthorizedAccessException])
            if (-not $held -or $attempt -ge 6) { throw }
            Start-Sleep -Seconds $delay
            $delay *= 2
        }
    }
}

# PortableGit ships etc\hosts read-only. Remove-Item -Force leaves that bit
# set, and then the broken tree cannot be replaced.
function Remove-PinnedGitTree([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return }
    Invoke-Native { attrib.exe -R "$Path\*" /S /D } | Out-Null
    Invoke-WhileHeld { Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction Stop }
}

# Provision git for this host from the pinned pm/lock.json artifact, into
# the same store slot (<store>\git-<version>-<target>\) pm uses. Returns the
# git.exe path, or $null when no pinned artifact exists for this target.
function Get-PinnedGit {
    $target = "win32-$(Get-WindowsArch)"
    $pin = $script:GitPinFiles[$target]
    if (-not $pin) { return $null }
    $entry = Join-Path (Get-PmStoreRoot) "git-$($script:GitPinVersion)-$target"
    $gitExe = Join-Path $entry "cmd\git.exe"
    if ((Test-Path -LiteralPath $gitExe) -and (Test-PinnedGitHttpsReady $gitExe)) { return $gitExe }
    if (Test-Path -LiteralPath $entry) {
        Log "pinned git is incomplete; reinstalling"
        try { Remove-PinnedGitTree $entry } catch {
            Fail "cannot replace the incomplete git at ${entry}: $($_.Exception.Message) Close programs using files there, then retry." git_extract_failed
        }
    }
    Log "installing git $($script:GitPinVersion) ($target)"
    $tmpDir = Join-Path ([IO.Path]::GetTempPath()) "hermes-git-bootstrap-$PID"
    # Extract beside the entry, not in %TEMP%: the final step must be a
    # rename on one volume. Created only after the download verifies, so
    # rejected bytes never touch the store.
    $extractDir = Join-Path (Split-Path -Parent $entry) ".staging-git-bootstrap-$PID"
    try {
        New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
        $sfxPath = Join-Path $tmpDir "portable-git.7z.exe"
        Invoke-VerifiedDownload -Url $pin.Url -MirrorUrl $pin.MirrorUrl -Sha256 $pin.Sha256 -OutFile $sfxPath
        New-Item -ItemType Directory -Force -Path $extractDir | Out-Null
        # PortableGit's self-extracting 7z carries its own extractor: stock
        # Windows 10 tar.exe has no bzip2 ("unable to run program bzip2 -d").
        Unblock-File -Path $sfxPath -ErrorAction SilentlyContinue
        # A GUI-subsystem exe: `&` would not wait for it. Under -y it reports
        # nothing, so the exit code is all there is. Bound the wait like pm's
        # timeout; kill the whole tree, since the stub's post-install children
        # would otherwise keep $tmpDir held past the cleanup below.
        $sfx = [System.Diagnostics.Process]::Start($sfxPath, "-o`"$extractDir`" -y")
        if (-not $sfx.WaitForExit(600000)) {
            Invoke-Native { taskkill.exe /T /F /PID $sfx.Id 2>&1 | Out-Null }
            $sfx.WaitForExit()
            Fail "pinned git self-extractor timed out after 600s" git_extract_failed
        }
        if ($sfx.ExitCode) {
            Fail "pinned git self-extractor exited $($sfx.ExitCode) (it reports nothing under -y; usual causes: disk full, path-length limit, antivirus lock)" git_extract_failed
        }
        if (-not (Test-Path (Join-Path $extractDir "cmd\git.exe"))) { Fail "git.exe not found in the downloaded archive" git_extract_failed }
        if (Test-Path -LiteralPath $entry) { Remove-PinnedGitTree $entry }
        Invoke-WhileHeld { [IO.Directory]::Move($extractDir, $entry) }
        if (-not (Test-PinnedGitHttpsReady $gitExe)) {
            Remove-PinnedGitTree $entry
            Fail "pinned git extracted without git-remote-https" git_extract_failed
        }
    } finally {
        Remove-Item -Path $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $extractDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    return $gitExe
}

# Each -Stage is a new PowerShell process. Restore the pinned pm store Git
# PATH in every stage that invokes git; never inherit an unpinned system Git.
function Ensure-Git {
    $g = Get-PinnedGit
    if (-not $g) { return $false }
    # The same dirs pm's git package env() composes.
    $gitEntry = Split-Path (Split-Path $g -Parent) -Parent
    $env:Path = "$gitEntry\cmd;$gitEntry\usr\bin;$env:Path"
    return $true
}

# The pre-pm installer's line style. ASCII glyphs: Windows PowerShell 5.1
# reads a BOM-less script as the ANSI code page, so arrows would mojibake.
function Log([string]$msg) { Write-Host "-> $msg" -ForegroundColor Cyan }
function Write-Ok([string]$msg) { Write-Host "[OK] $msg" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "[!] $msg" -ForegroundColor Yellow }
function Write-Err([string]$msg) { Write-Host "[X] $msg" -ForegroundColor Red }

function Write-Banner {
    Write-Host ""
    Write-Host "+---------------------------------------------------------+" -ForegroundColor Magenta
    Write-Host "|             * Hermes Agent Installer                    |" -ForegroundColor Magenta
    Write-Host "+---------------------------------------------------------+" -ForegroundColor Magenta
    Write-Host "|  An open source AI agent by Nous Research.              |" -ForegroundColor Magenta
    Write-Host "+---------------------------------------------------------+" -ForegroundColor Magenta
    Write-Host ""
}

# Windows PowerShell 5.1 turns a native command's stderr into an ErrorRecord
# whenever that stream is redirected inside PowerShell (`2>$null`, `2>&1`),
# and under $ErrorActionPreference = "Stop" the record terminates the script
# -- even when the tool exits 0, or the caller meant to tolerate its failure.
# Native calls run through here; the exit code stays in $LASTEXITCODE for the
# caller to judge. (The relaxed preference lives in this function's scope and
# reaches only the block invoked from it.)
function Invoke-Native([scriptblock]$Command, [switch]$Utf8Output) {
    $ErrorActionPreference = 'Continue'
    if (-not $Utf8Output) { & $Command; return }

    # Windows PowerShell 5.1 decodes captured native stdout using the console
    # code page. uv prints UTF-8 even when that code page is CP936/CP437.
    # Scope the decoder to UTF-8 producers; other tools and an iex caller
    # must retain their original encoding. $OutputEncoding controls stdin,
    # so changing it would not repair paths returned by `uv python find`.
    $previousNativeOutputEncoding = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        & $Command
    } finally {
        [Console]::OutputEncoding = $previousNativeOutputEncoding
    }
}

# Interactive runs collapse child-process output (git, uv, pm, the builds)
# into one status line. CI, -Verbose and redirected output -- the
# Hermes-Setup -Json driver, E2E transcripts -- keep the full stream those
# readers parse.
function Test-QuietOutput {
    if ($env:CI -or $env:GITHUB_ACTIONS -or $env:HERMES_INSTALL_VERBOSE) { return $false }
    if ($VerbosePreference -ne 'SilentlyContinue') { return $false }
    try { return -not [Console]::IsOutputRedirected } catch { return $false }
}

function Write-StatusLine([string]$Text, [int]$Width) {
    $line = "  $Text"
    if ($line.Length -ge $Width) { $line = $line.Substring(0, $Width - 1) }
    Write-Host ("`r" + $line.PadRight($Width - 1)) -NoNewline -ForegroundColor DarkGray
}

# The error line of a failed command's output: the first fatal:/error: line (git's
# cause; later ones are generic), else the last non-empty one. Fail reasons carry it, and Hermes-Setup shows the reason
# as-is, so the screen names the cause (git's "fatal: ...") and not just the step.
$script:NativeError = $null
function Select-ErrorLine($Lines) {
    $pick = $null; $last = $null
    foreach ($raw in $Lines) {
        $line = ("$raw" -split "`r")[-1].Trim()
        if (-not $line) { continue }
        $last = $line
        if (-not $pick -and $line -match '(^|\s)(fatal|error): ') { $pick = $line }
    }
    if (-not $pick) { $pick = $last }
    if ($pick -and $pick.Length -gt 240) { $pick = $pick.Substring(0, 240) }
    return $pick
}
function Get-NativeDetail {
    if ($script:NativeError) { return ": $($script:NativeError)" }
    return ""
}

# Run a native command block like Invoke-Native: $LASTEXITCODE stays the
# caller's to judge. Quiet mode shows $StatusLabel with the block's newest
# output line rewritten in place, appends everything to the install log and,
# on failure, prints the tail and the log path (-MayFail: the caller handles
# the failure, so no report). Otherwise the label is logged and the output
# streams to the host -- never to the pipeline, so a function returning a
# value can call this. The block resolves its variables through this
# function's scope, so locals here avoid the names call sites use.
function Invoke-Logged {
    param([string]$StatusLabel, [scriptblock]$NativeBlock, [switch]$MayFail)
    $script:NativeError = $null
    $logWriter = $null
    if (Test-QuietOutput) {
        $logPath = Join-Path (Join-Path $HermesHome 'logs') 'install.log'
        try {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $logPath) | Out-Null
            $logWriter = New-Object System.IO.StreamWriter($logPath, $true, (New-Object System.Text.UTF8Encoding($false)))
        } catch {
            # An unwritable log must not stop the install: stream instead.
            $logWriter = $null
        }
    }
    if (-not $logWriter) {
        Log $StatusLabel
        # stderr stays on stderr (Hermes-Setup logs it); the lines are kept so a
        # failure reason can name the cause.
        # Named -TypeName: a positional New-Object binds to callers' New-Object shims.
        $outputLines = New-Object -TypeName 'System.Collections.Generic.Queue[string]'
        Invoke-Native { & $NativeBlock 2>&1 } | ForEach-Object {
            $outputLines.Enqueue("$_")
            if ($outputLines.Count -gt 20) { [void]$outputLines.Dequeue() }
            if ($_ -is [System.Management.Automation.ErrorRecord]) { [Console]::Error.WriteLine("$_") }
            else { $_ | Out-Host }
        }
        $exitCode = $LASTEXITCODE
        if ($exitCode) { $script:NativeError = Select-ErrorLine $outputLines }
        $global:LASTEXITCODE = $exitCode
        return
    }
    $columns = 80
    try { $columns = [Math]::Max(20, $Host.UI.RawUI.WindowSize.Width) } catch { $columns = 80 }
    $recentLines = New-Object 'System.Collections.Generic.Queue[string]'
    try {
        $logWriter.WriteLine("==> $StatusLabel ($((Get-Date).ToUniversalTime().ToString('s'))Z)")
        Write-StatusLine $StatusLabel $columns
        Invoke-Native { & $NativeBlock 2>&1 } | ForEach-Object {
            $outputLine = "$_".TrimEnd("`r")
            $logWriter.WriteLine($outputLine)
            $recentLines.Enqueue($outputLine)
            if ($recentLines.Count -gt 20) { [void]$recentLines.Dequeue() }
            # git and uv redraw progress with bare CRs; show the newest.
            $newest = ($outputLine -split "`r")[-1].Trim()
            if ($newest) { Write-StatusLine "${StatusLabel}: $newest" $columns }
        }
        $exitCode = $LASTEXITCODE
        if ($exitCode) { $script:NativeError = Select-ErrorLine $recentLines }
    } finally {
        $logWriter.Dispose()
        Write-Host ("`r" + (' ' * ($columns - 1)) + "`r") -NoNewline
    }
    if ($exitCode -and -not $MayFail) {
        Write-Err "$StatusLabel failed (exit $exitCode). Last output:"
        foreach ($recent in $recentLines) { Write-Host "    $recent" }
        Write-Host "    full log: $logPath"
    }
    $global:LASTEXITCODE = $exitCode
}

# Does the uv at $Path run, and is it at least the pinned version? The
# bootstrap passes flags an older uv lacks (`python install --no-bin` arrived
# in 0.7), and a broken shim can exist without running.
function Test-UvAtLeastPin([string]$Path) {
    $global:LASTEXITCODE = 0
    $out = Invoke-Native { & $Path --version 2>$null }
    if ($LASTEXITCODE -or -not $out) { return $false }
    $have = ("$out".Trim() -split '\s+')[1] -replace '[^0-9.].*$', ''
    try { return ([version]$have -ge [version]$script:UvPinVersion) } catch { return $false }
}
function Fail([string]$msg, [string]$Class = "other") {
    # Throw, never exit: the entry points below own reporting and the exit
    # code, and the stage dispatcher's catch emits the -Json failure frame.
    # $Class: closed failure class for the local install receipt.
    $script:FailureClass = $Class
    throw $msg
}

# One local receipt per full-ladder run, under the profile's shared-metrics dir.
# Only closed tokens and two timestamps (never the error text, paths or URLs);
# the installer never sends anything. Hermes reports it as hermes.install.run on
# a later start only while shared metrics collection is on, and deletes it
# unreported when collection is off. Best effort: never fails the install.
function Write-InstallReceipt([string]$Outcome, [string]$FailedStage, [string]$Class) {
    if ($script:InstallReceiptWritten) { return }
    $script:InstallReceiptWritten = $true
    $tmp = $null  # never a caller's $tmp (dynamic scope) in the catch below
    try {
        $dir = Join-Path $HermesHome "telemetry\shared_metrics\pending_installs"
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        $id = [guid]::NewGuid().ToString("N")
        $json = '{{"id":"{0}","installer":"install_ps1","outcome":"{1}","failed_stage":"{2}","failure_class":"{3}","started_at":{4},"finished_at":{5}}}' -f `
            $id, $Outcome, ($FailedStage -replace '-', '_'), $Class, $script:InstallStarted, [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $tmp = Join-Path $dir ".$id.tmp"
        [IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding $false))
        Move-Item -LiteralPath $tmp -Destination (Join-Path $dir "$id.json") -Force
    } catch {
        # A full disk leaves a partial temp file the reader never looks at (it skips dotfiles).
        if ($tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
    }
}

# The receipt class for a ladder stage that threw. A native child Ctrl-C ended
# (130, or Windows STATUS_CONTROL_C_EXIT 0xC000013A) is a user abort even when
# the host did not stop the pipeline first; it beats the stage's own class.
# (A Ctrl-C the host saw stops the pipeline: catch is skipped and finally
# records `interrupted`.)
function Get-StageFailureClass {
    if ($global:LASTEXITCODE -in @(130, -1073741510, 3221225786)) { return "interrupted" }
    if ($script:FailureClass) { return $script:FailureClass }
    return "other"
}

function Emit-Frame([bool]$ok, [string]$name, [bool]$skipped, [string]$reason = "") {
    $frame = [ordered]@{ ok = $ok; stage = $name; skipped = $skipped }
    if ($reason) { $frame.reason = $reason }
    $frame | ConvertTo-Json -Compress | Write-Output
}

$ProductTitle = if ($IncludeDesktop) { "Install command and app + desktop" } else { "Install command and app" }
$Stages = @(
    @{ name = "prerequisites"; title = "System prerequisites"; category = "runtime"; needs_user_input = $false },
    @{ name = "repository"; title = "Download Hermes Agent"; category = "runtime"; needs_user_input = $false },
    @{ name = "venv"; title = "Create Python environment"; category = "runtime"; needs_user_input = $false },
    @{ name = "python-deps"; title = "Install Python dependencies"; category = "runtime"; needs_user_input = $false },
    @{ name = "config"; title = "Prepare config and skills"; category = "configuration"; needs_user_input = $false },
    # The shared completion tail -- the same call `hermes update` makes -- so
    # the manifest and the run cannot disagree. -IncludeDesktop selects the
    # desktop product inside this stage instead of adding a second build stage.
    @{ name = "products"; title = $ProductTitle; category = "runtime"; needs_user_input = $false },
    @{ name = "setup"; title = "Configure API keys and settings"; category = "configuration"; needs_user_input = $true },
    @{ name = "gateway"; title = "Configure gateway service"; category = "configuration"; needs_user_input = $true }
)
$Stages += @{ name = "complete"; title = "Finish install"; category = "runtime"; needs_user_input = $false }
function Stage-Prerequisites {
    if (-not (Ensure-Git)) {
        Fail "no pinned Git artifact for this Windows architecture" unsupported_platform
    }
    Write-Ok "prerequisites ok (git)"
}

# A treeless checkout must never write a commit-graph: over a graph with changed-path
# data that lazy-fetches the trees of every unseen commit, in a loop (#127711).
# gc.auto stays on: `hermes update` folds lazy-fetch packs with `gc --auto`.
function Disable-TreelessGraphWrites([string]$Dir) {
    foreach ($key in 'maintenance.commit-graph.enabled', 'gc.writeCommitGraph', 'fetch.writeCommitGraph') {
        Invoke-Native { git -C $Dir config $key false } | Out-Null
        if ($LASTEXITCODE) { Write-Warn "could not set $key in $Dir" }
    }
}

# A YAML scalar as Hermes writes it: unquoted, or one pair of matching quotes; trailing comment dropped.
function ConvertFrom-YamlScalar([string]$Text) {
    $s = ($Text -replace '\s+#.*$', '').Trim()
    if ($s.Length -gt 1 -and ($s[0] -eq '"' -or $s[0] -eq "'") -and $s[-1] -eq $s[0]) { $s = $s.Substring(1, $s.Length - 2) }
    return $s
}

# The update channel this install chose (config.yaml update.installs.<id>.channel, id = sha16 of
# the canonical install path, as hermes_cli.update_channel keys it; a record naming this path also
# counts, since Windows paths can differ only in case). Pre-Python reader of the block YAML Hermes
# writes; anything it cannot read returns '', which keeps the plain branch behaviour.
function Get-ChosenChannel {
    $config = Join-Path $HermesHome 'config.yaml'
    if (-not (Test-Path -LiteralPath $config)) { return '' }
    try {
        $root = (Get-Item -LiteralPath $InstallDir -Force).FullName.TrimEnd('\')
        $hash = [Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($root))
        $id = (-join ($hash | ForEach-Object { $_.ToString('x2') })).Substring(0, 16)
        $lines = [IO.File]::ReadAllLines($config)
    } catch { return '' }
    $keys = New-Object System.Collections.Generic.List[object]
    $records = @{}
    foreach ($line in $lines) {
        if ($line -match '^\s*(#|$)') { continue }
        if ($line -notmatch '^( *)([^:]+):(.*)$') { continue }
        $indent = $Matches[1].Length
        $key = ConvertFrom-YamlScalar $Matches[2]
        $value = ConvertFrom-YamlScalar $Matches[3]
        while ($keys.Count -and $keys[$keys.Count - 1].Indent -ge $indent) { $keys.RemoveAt($keys.Count - 1) }
        $keys.Add([pscustomobject]@{ Indent = $indent; Key = $key })
        if ($keys.Count -eq 4 -and $keys[0].Key -ceq 'update' -and $keys[1].Key -ceq 'installs') {
            $record = $keys[2].Key
            if (-not $records.ContainsKey($record)) { $records[$record] = @{} }
            $records[$record][$key] = $value
        }
    }
    foreach ($record in $records.GetEnumerator()) {
        $path = "$($record.Value['path'])".TrimEnd('\')
        if ($record.Key -ceq $id -or ($path -and $path -eq $root)) {
            $channel = "$($record.Value['channel'])"
            if ($channel -cmatch '^[a-z0-9]+(-[a-z0-9]+)*$') { return $channel }
        }
    }
    return ''
}

# The latest published stable release (vX.Y.Z), the release `hermes update` resolves for the
# stable channel. github.com's /releases/latest redirect answers when the API quota is spent, and
# origin's highest vX.Y.Z tag (final tags are pushed by the publication run) when github.com's web
# endpoints are unreachable but git is not. Returns '' when none answers.
function Get-LatestStableRelease([string]$Origin) {
    $pattern = '^v(0|[1-9]\d{0,2})\.(0|[1-9]\d*)\.(0|[1-9]\d*)$'  # update_channel.STABLE_TAG_RE
    $tag = ''
    try {
        $release = Invoke-RestMethod -Uri 'https://api.github.com/repos/NousResearch/hermes-agent/releases/latest' `
            -Headers @{ Accept = 'application/vnd.github+json'; 'User-Agent' = 'hermes-installer' } -TimeoutSec 20
        $tag = "$($release.tag_name)"
    } catch { }
    if ($tag -cnotmatch $pattern) {
        try {
            $request = [Net.HttpWebRequest]::Create('https://github.com/NousResearch/hermes-agent/releases/latest')
            $request.Method = 'HEAD'
            $request.AllowAutoRedirect = $false
            $request.Timeout = 20000
            $request.UserAgent = 'hermes-installer'
            $response = $request.GetResponse()
            try { if ("$($response.Headers['Location'])" -match '/releases/tag/([^/]+)$') { $tag = $Matches[1] } }
            finally { $response.Close() }
        } catch { }
    }
    if ($tag -cnotmatch $pattern) {
        $tags = @(Invoke-Native { git ls-remote --tags --refs $Origin 'refs/tags/v*' 2>$null } |
            ForEach-Object { "$_" -replace '^.*refs/tags/', '' } | Where-Object { $_ -cmatch $pattern })
        if ($tags) { $tag = $tags | Sort-Object { [version]$_.Substring(1) } | Select-Object -Last 1 }
    }
    if ($tag -cmatch $pattern) { return $tag }
    return ''
}

# The stable release this run installs, '' to follow the branch, or '-' when stable applies but no
# release could be looked up: an explicit -Channel, else stable for the official repository's main line (forks and mirrors publish no official
# releases; hermes_cli.update_channel.default_channel decides the same way).
function Get-StableTarget([string]$Origin) {
    if ($Commit -or $Channel -ceq 'main') { return '' }
    if ($Channel -cne 'stable') {
        if ($Branch -cne 'main') { return '' }
        if ($Origin -notmatch '^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)NousResearch/hermes-agent(\.git)?/?$') { return '' }
    }
    $release = Get-LatestStableRelease $Origin
    if ($release) { return $release }
    return '-'
}

# Fetch tag $Release into checkout $Dir (releases can be cut off main, on release/* branches).
function Receive-StableRelease([string]$Dir, [string]$Release) {
    Invoke-Logged -MayFail "Fetching $Release" { git -C $Dir fetch origin "+refs/tags/${Release}:refs/tags/${Release}" }
    return (-not $LASTEXITCODE)
}

# Stable applies but cannot be reached. A fresh install stops (installing main instead would be a
# channel nobody chose); a rerun keeps its checkout for `hermes update`, unless stable was asked
# for by name. $What says what failed.
function Confirm-StableUnreachable([string]$What) {
    if ((Test-Path (Join-Path $InstallDir '.git')) -and $Channel -cne 'stable') {
        Write-Warn "$What; keeping the checkout where it is"
        return
    }
    Fail "$What$(Get-NativeDetail). Rerun the installer to retry, or pass -Channel main to install main's tip" git_fetch_failed
}

# Variables that point git at a repository other than the -C directory it is given.
$script:GitLocationEnv = @('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
    'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_NAMESPACE')

function Invoke-WithoutGitLocationEnv([scriptblock]$Body) {
    # An inherited GIT_DIR/GIT_WORK_TREE (a dotfiles alias, a git hook) retargets every
    # `git -C $InstallDir` at the user's other repo, and a rerun's stash/reset would act on it
    # (#146032). Restored afterwards: under iex this is the user's own session.
    $saved = @{}
    foreach ($name in $script:GitLocationEnv) {
        $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        # Not SetEnvironmentVariable($name, $null): PowerShell passes $null as '', which .NET 9+
        # (pwsh 7.5+) stores as an empty variable, and git reads GIT_DIR= as a path.
        Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
    }
    try { & $Body } finally {
        foreach ($name in $saved.Keys) { if ($null -ne $saved[$name]) { Set-Item -LiteralPath "Env:$name" -Value $saved[$name] } }
    }
}

function Get-RealDirectoryPath([string]$Path) {
    # $Path as a full path without a trailing separator (Split-Path -Parent of 'x\' is 'x'), with
    # a junction/symlink at its last component followed. A linked ancestor needs no resolving:
    # git resolves the ceiling entry itself.
    $real = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path).TrimEnd('\', '/')
    for ($hop = 0; $hop -lt 8; $hop++) {
        $item = Get-Item -LiteralPath $real -Force -ErrorAction SilentlyContinue
        $target = if ($item -and $item.LinkType) { @($item.Target)[0] }
        if (-not $target) { break }
        $real = [IO.Path]::GetFullPath([IO.Path]::Combine((Split-Path -Parent $real), $target)).TrimEnd('\', '/')
    }
    return $real
}

function Stage-Repository {
    $pinned = $false
    # Not $channel: variables are case-insensitive, and the helpers below read the -Channel
    # parameter through this scope.
    $chosen = ''
    $release = ''
    if ($Channel -and $Channel -cnotin @('stable', 'main')) { Fail "-Channel must be stable or main, not $Channel" other }
    # Refuse an occupied non-checkout before provisioning Git. This check
    # needs no tool download and must not overwrite a user's existing files.
    if (-not (Test-Path (Join-Path $InstallDir ".git")) -and (Test-Path -LiteralPath $InstallDir)) {
        $item = Get-Item -LiteralPath $InstallDir -Force
        $empty = $item.PSIsContainer -and -not $item.LinkType -and -not (Get-ChildItem -LiteralPath $InstallDir -Force | Select-Object -First 1)
        if (-not $empty) {
            Fail "$InstallDir exists and is not a Hermes git checkout. Move it aside, or install elsewhere with -InstallDir <path>." dir_not_checkout
        }
    }
    if (-not (Ensure-Git)) { Fail "no pinned Git artifact for this Windows architecture" unsupported_platform }
    # An interrupted clone from an older installer can leave a .git with no
    # initial commit, where stash/checkout abort ("You do not have the initial
    # commit yet", #40998); a killed update or a sync tool can leave one git
    # rejects outright (empty HEAD, a gitdir: file pointing nowhere), where
    # `hermes update` cannot fetch. Move it aside -- never delete it, it may
    # hold something the user wants -- and clone fresh below.
    # A .git git cannot read makes it search the parent directories, and a
    # git-managed home would pass the probe and get the stash/reset below
    # (#146032): the ceiling keeps the probe to $InstallDir's own .git.
    if (Test-Path (Join-Path $InstallDir ".git")) {
        $ceiling = $env:GIT_CEILING_DIRECTORIES
        # git compares the ceiling with the real path of the directory it probes, so a junction
        # or symlinked $InstallDir needs its target's parent, not the link's.
        $env:GIT_CEILING_DIRECTORIES = Split-Path -Parent (Get-RealDirectoryPath $InstallDir)
        try {
            Invoke-Native { git -C $InstallDir rev-parse --verify HEAD 2>$null } | Out-Null
            $unusable = $LASTEXITCODE
        } finally { $env:GIT_CEILING_DIRECTORIES = $ceiling }
        if ($unusable) {
            $broken = "$InstallDir.broken-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
            Write-Warn "$InstallDir is not a usable git checkout (interrupted clone or damaged .git); moving it aside to $broken"
            Move-Item -LiteralPath $InstallDir -Destination $broken
        }
    }
    if (Test-Path (Join-Path $InstallDir ".git")) {
        # A chosen channel (stable, a preview) owns where this checkout sits: `hermes update`
        # moves it. Switching it to the installer's branch would leave it on main while its
        # channel still says otherwise, and the next check would offer the release as an update.
        # Only an explicit -Commit pin outranks the choice.
        # An explicit -Channel is a new choice and replaces the recorded one.
        if (-not $Commit -and -not $Channel) { $chosen = Get-ChosenChannel }
        # A checkout cloned before longpaths was set: a deep path past MAX_PATH fails checkout.
        Invoke-Native { git -C $InstallDir config core.longpaths true } | Out-Null
        # An explicit HERMES_REPO_URL names the source for reruns too, not
        # just the first clone.
        if ($env:HERMES_REPO_URL) {
            Invoke-Native { git -C $InstallDir remote set-url origin $RepoUrl }
            if ($LASTEXITCODE) { Fail "cannot point origin at $RepoUrl" git_fetch_failed }
        }
        # No recorded choice: an official checkout tracks stable, as `hermes update` does.
        if (-not $chosen) {
            # The configured URL, as hermes_cli.update_channel reads it (`remote get-url`
            # applies insteadOf rewrites).
            $origin = "$(Invoke-Native { git -C $InstallDir config --get remote.origin.url 2>$null })".Trim()
            $release = Get-StableTarget $origin
        }
        if ($chosen -ceq 'main') { $chosen = '' }
        if ($release -ceq '-') {
            Confirm-StableUnreachable "could not look up the latest stable release"
            $chosen = 'stable'
            $release = ''
        } elseif ($chosen) { Log "Repairing $InstallDir on the $chosen update channel it chose" }
        elseif ($release) { Log "Updating $InstallDir to the latest stable release ($release)" }
        else { Log "Updating $InstallDir ($Branch)" }
        # Explicit refspec: a tag-pinned --single-branch checkout from an older installer maps only
        # the tag, so a by-name fetch never writes the origin/$Branch used below (#125112).
        # git 2.53+ aborts fetches into a partial clone whose packs lack a .promisor marker
        # (#124272), and an install stuck there never fetches the updater that heals it.
        # Marking is idempotent and never rewrites objects.
        $promisor = Invoke-Native { git -C $InstallDir config --bool --get remote.origin.promisor }
        $packDir = Join-Path $InstallDir '.git\objects\pack'
        if ("$promisor".Trim() -eq 'true' -and (Test-Path -LiteralPath $packDir)) {
            Get-ChildItem -LiteralPath $packDir -Filter 'pack-*.pack' | ForEach-Object {
                $marker = [IO.Path]::ChangeExtension($_.FullName, '.promisor')
                if (-not (Test-Path -LiteralPath $marker)) {
                    try { New-Item -ItemType File -Path $marker | Out-Null }
                    catch { Write-Warn "could not mark $marker as a partial-clone pack" }
                }
            }
            Disable-TreelessGraphWrites $InstallDir
            # A treeless (tree:0) checkout from a late-September installer downloads whole
            # directory snapshots again on every history walk (#129514). Fetch its trees once; the
            # new filter is recorded only after that succeeds, so `hermes update` retries otherwise.
            $partialFilter = Invoke-Native { git -C $InstallDir config --get remote.origin.partialclonefilter }
            if ("$partialFilter".Trim() -eq 'tree:0') {
                Invoke-Logged -MayFail "Fetching directory history once (treeless checkout)" { git -C $InstallDir -c gc.auto=0 -c maintenance.auto=false fetch --refetch --filter=blob:none origin "+refs/heads/${Branch}:refs/remotes/origin/${Branch}" }
                if ($LASTEXITCODE) {
                    Write-Warn "could not fetch the directory history; the next hermes update retries it"
                } else {
                    Invoke-Native { git -C $InstallDir config remote.origin.partialclonefilter blob:none }
                    if ($LASTEXITCODE) { Write-Warn "could not record the blobless filter in $InstallDir" }
                }
            }
        }
        if ($chosen) {
            Log "Keeping its checkout: ``hermes update`` moves it (``hermes update --set-channel main`` follows main)"
            return
        }
        if ($release -and -not (Receive-StableRelease $InstallDir $release)) {
            Confirm-StableUnreachable "could not fetch $release"
            return
        }
        if ($release) {
            # A rerun only moves a checkout forward onto the release. Any other move (a main
            # checkout diverged from a release cut on release/*, one already past it, a shallow
            # one that cannot tell) is `hermes update`'s: it refuses a release that predates the
            # session stores this checkout wrote (update_downgrade_guard).
            Invoke-Native { git -C $InstallDir merge-base --is-ancestor $release HEAD 2>$null } | Out-Null
            if (-not $LASTEXITCODE) {
                Log "Keeping its checkout: it already has $release (``hermes update`` moves it to the next release)"
                return
            }
            Invoke-Native { git -C $InstallDir merge-base --is-ancestor HEAD $release 2>$null } | Out-Null
            if ($LASTEXITCODE) {
                Log "Keeping its checkout: $release does not descend from it (``hermes update`` decides that move)"
                return
            }
        } else {
            Invoke-Logged "Fetching origin/$Branch" { git -C $InstallDir fetch origin "+refs/heads/${Branch}:refs/remotes/origin/${Branch}" }
            if ($LASTEXITCODE) { Fail "git fetch failed$(Get-NativeDetail)" git_fetch_failed }
        }
        if (Test-JanitorNewerCheckout) { return }  # Janitor: a repair never goes back (with or without -Commit)
        Assert-JanitorNotGoingBack  # Janitor: nor across a divergence it cannot prove moves forward
        $stamp = (Get-Date -Format 'yyyyMMdd-HHmmss')
        # Park local work BEFORE switching branches: checkout refuses a dirty
        # tree that conflicts, and the reset below would discard it. Work that
        # cannot be parked stops the install -- never overwrite it.
        if (Invoke-Native { git -C $InstallDir status --porcelain }) {
            # An interrupted update can leave unmerged index entries, where
            # stash aborts ("could not write index"). Dropping only the
            # index-level conflict state keeps the working-tree changes for
            # the stash below (#4735).
            if (Invoke-Native { git -C $InstallDir ls-files --unmerged }) {
                Write-Warn "clearing unmerged index entries from a previous conflict"
                Invoke-Native { git -C $InstallDir reset -q }
                if ($LASTEXITCODE) { Fail "cannot clear the unmerged index in $InstallDir" local_changes_blocked }
            }
            Invoke-Logged "Stashing local changes" { git -C $InstallDir stash push --include-untracked -m "hermes-install-autostash-$stamp" }
            if ($LASTEXITCODE) { Fail "could not stash local changes in $InstallDir; commit or move them aside, then rerun" local_changes_blocked }
            Write-Warn "local changes stashed as hermes-install-autostash-$stamp"
        }
        Move-JanitorCollisionsAside $stamp  # Janitor: what no stash saves (ignored files) and a checkout would overwrite
        if ($release) {
            # Detached at the release commit, the way `hermes update` places a stable checkout;
            # branches (and any commits on them) stay where they are.
            Invoke-Logged "Checking out $release" { git -C $InstallDir checkout --detach $release }
            if ($LASTEXITCODE) { Fail "git checkout failed$(Get-NativeDetail)" git_checkout_failed }
            return
        }
        # checkout's branch guess only sees remote refs the refspec maps, so a narrow checkout
        # (detached at its tag, no local branch) gets the branch created at the fetched tip.
        Invoke-Native { git -C $InstallDir show-ref --verify --quiet "refs/heads/$Branch" }
        if ($LASTEXITCODE) {
            Invoke-Logged "Checking out $Branch" { git -C $InstallDir checkout -b $Branch "origin/$Branch" }
        } else {
            Invoke-Logged "Checking out $Branch" { git -C $InstallDir checkout $Branch }
        }
        if ($LASTEXITCODE) { Fail "git checkout failed$(Get-NativeDetail)" git_checkout_failed }
        # --no-stat: across a large gap (v2026.7.1 -> today is ~27k lines) the
        # diffstat arrives as one burst. Hermes-Setup.exe forwards every line
        # to its window as a separate event; the burst overflows the Windows
        # posted-message queue (10k), events drop, and the installer's Launch
        # button can then hang on "Launching" forever.
        Invoke-Logged -MayFail "Fast-forwarding to origin/$Branch" { git -C $InstallDir merge --ff-only --no-stat "origin/$Branch" }
        if ($LASTEXITCODE) {
            # A release cut off the main line, a force-pushed remote, or the
            # user's own commits cannot fast-forward. Every stage below reads
            # files only the new tree has (pm/), so an install left on the old
            # tree cannot finish -- match the remote the way `hermes update`
            # does, after parking the old tip. Mirrors scripts/install.sh.
            # Keep commits absent from origin in the updater's rescue namespace.
            $droppedText = (Invoke-Native { git -C $InstallDir rev-list --count "origin/$Branch..HEAD" 2>$null })
            if ($LASTEXITCODE) { Fail "cannot count commits before reset" git_reset_failed }
            [long]$dropped = 0
            if (-not [long]::TryParse("$droppedText".Trim(), [ref]$dropped)) { Fail "cannot count commits before reset" git_reset_failed }
            if ($dropped -gt 0) {
                Invoke-Native { git -C $InstallDir merge-base HEAD "origin/$Branch" 2>$null } | Out-Null
                $rescueKind = if ($LASTEXITCODE -eq 0) { 'diverged' } else { 'orphan' }
                $prior = (Invoke-Native { git -C $InstallDir rev-parse --short=12 HEAD 2>$null })
                if ($LASTEXITCODE -or -not $prior) { Fail "cannot identify commits before reset" git_reset_failed }
                $rescue = "refs/hermes-update-backups/$rescueKind-$Branch-$stamp-$prior"
                Invoke-Native { git -C $InstallDir update-ref $rescue HEAD 2>$null }
                if ($LASTEXITCODE) { Fail "cannot back up $dropped local commit(s); refusing to reset" git_reset_failed }
                Write-Warn "$dropped commit(s) not on origin/$Branch backed up to $rescue"
                Log "List them with: git -C `"$InstallDir`" log origin/$Branch..$rescue"
            }
            Invoke-Logged "Resetting to origin/$Branch" { git -C $InstallDir reset --hard "origin/$Branch" }
            if ($LASTEXITCODE) { Fail "git reset failed$(Get-NativeDetail)" git_reset_failed }
            Write-Warn "not fast-forwardable; reset to origin/$Branch"
        }
    } else {
        # Moving a clone onto an existing directory would nest it. The
        # preflight above already refused nonempty or linked destinations.
        if (Test-Path -LiteralPath $InstallDir) {
            Remove-Item -LiteralPath $InstallDir -Force
        }
        $parent = Split-Path $InstallDir
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
        # Clone into a sibling staging dir and publish only a complete,
        # materialized checkout: a clone that dies half-way must not leave a
        # .git behind that the next rerun would try to update.
        $staged = Join-Path $parent ".hermes-clone-$PID-$(Get-Random)"
        $tree = Join-Path $staged "tree"
        New-Item -ItemType Directory -Force -Path $staged | Out-Null
        # Phase lines ("Receiving objects: 42%") feed the status line; git
        # prints none to a pipe unless asked.
        $progress = @()
        if (Test-QuietOutput) { $progress = @('--progress') }
        # A pinned install materializes only the pin (below): checking out the
        # branch tip first fetches and rewrites every file the two differ in.
        $release = Get-StableTarget $RepoUrl
        if ($release -ceq '-') { Confirm-StableUnreachable "could not look up the latest stable release" }
        if ($release) { Log "Installing the latest stable release ($release); -Channel main follows every commit" }
        $checkout = @()
        if ($Commit -or $release) { $checkout = @('--no-checkout') }
        # Staging dir + deepest tracked path (~160) pass MAX_PATH (260) once LOCALAPPDATA
        # is longer than ~55 characters (a ~33-character user name), and checkout dies with
        # "Filename too long". --config lands before checkout and stays for `hermes update`.
        $longPaths = @('--config', 'core.longpaths=true')
        try {
            $cloned = $false
            $deferred = $false
            foreach ($attempt in 1..3) {
                # Blobless: every commit, tree and release tag (runtime identity is
                # the nearest reachable release; -Commit pins and branch switches
                # still resolve), file contents fetched on demand. Not treeless:
                # a long-lived treeless checkout re-downloads whole trees on every
                # checkout and history walk (#129712).
                $cloneLabel = "Cloning $RepoUrl ($Branch) into $InstallDir"
                if ($attempt -gt 1) { $cloneLabel += " (attempt $attempt of 3)" }
                Invoke-Logged $cloneLabel { git clone @progress @longPaths --filter=blob:none @checkout --branch $Branch $RepoUrl $tree }
                if (-not $LASTEXITCODE) { $cloned = $true; break }
                Remove-Item -LiteralPath $tree -Recurse -Force -ErrorAction SilentlyContinue
                if ($attempt -lt 3) { Start-Sleep -Seconds ($attempt * 5) }
            }
            if (-not $cloned) {
                # The checkout step is where throttled downloads die: clone the
                # graph alone, then retry materializing the tree separately.
                Write-Warn "direct clone failed; trying deferred checkout"
                Invoke-Logged "Cloning history" { git clone @progress @longPaths --filter=blob:none --no-checkout --branch $Branch $RepoUrl $tree }
                if (-not $LASTEXITCODE) { $cloned = $true; $deferred = $true }
            }
            if (-not $cloned) { Fail "git clone failed; no checkout published$(Get-NativeDetail)" git_clone_failed }
            if ($Commit) {
                # Pin before publishing: a pinned or deferred clone has no files yet,
                # and a failure here leaves only the staging dir, which finally removes.
                Invoke-Native { git -C $tree merge-base --is-ancestor $Commit "origin/$Branch" 2>$null }
                if ($LASTEXITCODE) { Fail "commit $Commit is not on branch $Branch" commit_not_on_branch }
            }
            # A failure here leaves only the staging dir, which finally removes.
            if ($release -and -not (Receive-StableRelease $tree $release)) { Confirm-StableUnreachable "could not fetch $release" }
            if ($Commit -or $release -or $deferred) {
                # The checkout step is where throttled downloads die: retry it alone.
                # A pin detaches HEAD and leaves the branch at its tip, as the published pin did.
                $detachAt = if ($Commit) { $Commit } else { $release }
                $what = if ($detachAt) { $detachAt } else { "files" }
                $materialized = $false
                foreach ($attempt in 1..2) {
                    Invoke-Logged "Checking out $what (attempt $attempt of 2)" {
                        # Janitor: a -Commit pin lands on the branch, never a detached HEAD: the update probe follows the checked-out branch.
                        if ($Commit) { git -C $tree checkout --force -B $Branch $Commit } elseif ($detachAt) { git -C $tree checkout --force --detach $detachAt } else { git -C $tree reset --hard HEAD }
                    }
                    if (-not $LASTEXITCODE) { $materialized = $true; break }
                    if ($attempt -lt 2) { Start-Sleep -Seconds 5 }
                }
                if (-not $materialized) {
                    $what = if ($Commit) { $Commit } else { "the cloned tree" }
                    Fail "could not check out $what; no checkout published$(Get-NativeDetail)" git_checkout_failed
                }
                $pinned = [bool]$Commit
            }
            Move-Item -LiteralPath $tree -Destination $InstallDir
            Disable-TreelessGraphWrites $InstallDir
            Write-Ok "Hermes Agent cloned"
        } finally {
            Remove-Item -LiteralPath $staged -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    if ($Commit -and -not $pinned) {
        # A rerun over an existing checkout pins here (a fresh clone pinned
        # before publishing). A pin must come from the branch being installed:
        # the complete marker records both, and a commit off that branch would
        # make the next plain rerun "update" onto a different line.
        Invoke-Native { git -C $InstallDir merge-base --is-ancestor $Commit "origin/$Branch" 2>$null }
        if ($LASTEXITCODE) { Fail "commit $Commit is not on branch $Branch" commit_not_on_branch }
        # Janitor: the branch moves to the pin (not a detached HEAD), whatever origin/$Branch reached meanwhile.
        Invoke-Logged "Pinning $Commit" { git -C $InstallDir checkout -B $Branch $Commit }
        if ($LASTEXITCODE) { Fail "could not pin commit $Commit$(Get-NativeDetail)" git_checkout_failed }
    }
}

function Stage-Venv {
    # Keep the installer stage protocol; PM alone creates dependency environments.
    Get-BootstrapPython | Out-Null
    Write-Ok "bootstrap Python ready; PM prepares the dependency environment"
}

# Delegate the whole python+venv+tools install to pm: stage the pinned uv,
# let uv locate Python and exit before PM starts. PM provisions the interpreter,
# the venv (default extras = [all], matching `hermes update`), and the
# tool store — all hash-verified against pm/lock.json + uv.lock. install.ps1
# no longer runs `uv sync` directly; pm is the single install authority
# (the run_locked_uv_sync contract moved into pm/environment.py).
# This tool-only bootstrap runs before PM's own dependencies exist. pm.cli
# prepares and enters its independently locked runtime before installing apps.
function Get-BootstrapPython {
    # The full ladder runs every stage in one process and four of them need
    # this interpreter; resolve uv and Python once per process.
    if ($script:BootstrapPython) { return $script:BootstrapPython }
    $uv = Get-Uv
    $lock = Get-Content (Join-Path $InstallDir "pm\lock.json") -Raw | ConvertFrom-Json
    $pyPin = $lock.packages.python
    $pyVersion = if ($pyPin) { ($pyPin.version -split '\+')[0] -replace '^(\d+\.\d+).*', '$1' } else { '3.14' }
    # A bare version lets uv pick emulated x86_64 on Windows-on-ARM.
    $pyArch = if ((Get-WindowsArch) -eq 'arm64') { 'aarch64' } else { 'x86_64' }
    $pyRequest = "cpython-$pyVersion-windows-$pyArch-none"
    $bootPy = (Invoke-Native -Utf8Output { & $uv python find --managed-python --no-project $pyRequest 2>$null }) -join "`n"
    if ($LASTEXITCODE -or -not $bootPy) {
        Invoke-Logged "Downloading Python $pyVersion" { & $uv python install --no-bin --no-registry $pyRequest }
        if ($LASTEXITCODE) { Fail "bootstrap Python installation failed" python_install_failed }
        $bootPy = (Invoke-Native -Utf8Output { & $uv python find --managed-python --no-project $pyRequest }) -join "`n"
    }
    if ($LASTEXITCODE -or -not $bootPy) { Fail "bootstrap Python lookup failed" python_install_failed }
    $script:BootstrapPython = $bootPy.Trim()
    return $script:BootstrapPython
}

function Invoke-BootstrapPm {
    $bootPy = Get-BootstrapPython
    Push-Location $InstallDir
    try {
        # Finish bootstrap uv before PM replaces or cleans its store entry.
        # Bare $SkipBrowser, like $InstallDir: under iex/scriptblock entry the
        # param() binding is not in $script: scope (see Initialize-ResolvedPaths).
        $pmArgs = @('install')
        # Legacy spelling on purpose: the stable PM this script installs by
        # default rejects 'chromium', and newer PMs read 'agent-browser' as 'chromium'.
        if ($SkipBrowser) { $pmArgs += @('--without', 'agent-browser') }
        if ($SkipComputerUse) { $pmArgs += @('--without', 'cua-driver') }
        Invoke-Logged "Installing dependencies (hash-verified via uv.lock)" { & $bootPy -m pm.cli @pmArgs }
        if ($LASTEXITCODE) { Fail "dependency install failed" deps_install_failed }
    } finally {
        Pop-Location
    }
    Write-Ok "dependencies installed"
}

function Stage-PythonDeps {
    Invoke-BootstrapPm
}

function Invoke-SourceCompletion([bool]$Desktop) {
    # The whole tail in one place, by calling the completion an update calls:
    # publish the commands, build the products (tui/web, plus the desktop app
    # when asked), then run the post-build maintenance that syncs bundled
    # skills and migrates config. Node, browsers and the frontend build tools
    # arrive through pm as the build asks for them; the bootstrap interpreter
    # itself only re-enters the tree on PM's selected Python.
    $bootPy = Get-BootstrapPython
    $completionArgs = @('-I', '-B', '-X', 'utf8', 'hermes_cli/source_completion.py', '--source', $InstallDir)
    if ($Desktop) { $completionArgs += '--desktop' }
    Push-Location $InstallDir
    try {
        Invoke-Logged "Building the hermes command and apps" { & $bootPy @completionArgs }
        $code = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($code) { Fail "app products or command publication failed (exit $code)" products_build_failed }
    Write-Ok "app products and hermes command ready"
}

function Publish-UserCommand {
    # Stage the user-facing commands into $HermesHome\bin and put that folder on
    # the User PATH. Updates repair this entry through expose_cli(), which edits
    # the User PATH only for the home that new consoles use.
    $binDir = Join-Path $HermesHome "bin"
    $bootPy = Get-BootstrapPython
    Push-Location $InstallDir
    try {
        Invoke-Logged "Publishing the hermes command" { & $bootPy -I -X utf8 hermes_cli/_launchers.py $binDir }
        $code = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($code) { Fail "launcher staging failed" products_build_failed }
    Set-LauncherUserPath $binDir
    Write-Ok "hermes command installed at $binDir"
}

function Test-DesktopProductPresent {
    # Does this checkout already carry a built desktop app? A plain repair or
    # upgrade rerun on a desktop install must REBUILD it rather than leave a
    # bundle built by the previous code: the app is part of that install and its
    # artifacts live inside the tree, so an update makes them stale, not gone.
    # electron-builder suffixes the output dir with the arch on every non-x64
    # target (win-arm64-unpacked, linux-arm64-unpacked, mac-arm64), so the x64
    # names alone miss a desktop build on ARM64 (#94703).
    $release = Join-Path $InstallDir "apps/desktop/release"
    foreach ($candidate in @("win-unpacked", "win-ia32-unpacked", "win-arm64-unpacked",
                             "linux-unpacked", "linux-arm64-unpacked", "mac", "mac-arm64")) {
        if (Test-Path (Join-Path $release $candidate)) { return $true }
    }
    return $false
}

function Stage-Products {
    $desktop = [bool]$IncludeDesktop -or [bool](Test-DesktopProductPresent)
    Invoke-SourceCompletion $desktop
    Publish-UserCommand
    if ($desktop) { Confirm-DesktopArtifact }
}

function Set-LauncherUserPath([string]$binDir) {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if ($userPath -notlike "*$binDir*") {
        [Environment]::SetEnvironmentVariable("Path", "$binDir;$userPath", "User")
        Write-Ok "added $binDir to your user PATH (new shells pick it up)"
    }
    # The registry write only reaches shells started later. $env:Path is
    # process-wide, so prepending it here makes `hermes` resolve in the
    # caller's own window whenever this code runs in the caller's process
    # (`irm | iex`, `& .\install.ps1`); a -File child just discards it.
    # Recorded before the first prepend only (the -IncludeDesktop ladder
    # publishes twice): it is what the caller's shell inherited.
    $sessionEntries = @($env:Path -split ';' | ForEach-Object { $_.TrimEnd('\') })
    $onPath = $sessionEntries -contains $binDir.TrimEnd('\')
    if ($null -eq $script:BinDirOnCallerPath) { $script:BinDirOnCallerPath = $onPath }
    if (-not $onPath) { $env:Path = "$binDir;$env:Path" }
}

function Write-PathReloadHint {
    # A script file may be a separate powershell.exe (-File), whose $env:Path
    # dies with it; the parent keeps the PATH it started with until reloaded.
    # iex'd text always runs in the caller's process, where the prepend in
    # Set-LauncherUserPath already made `hermes` resolvable.
    if (-not $script:RunAsFile -or $script:BinDirOnCallerPath -ne $false) { return }
    Log 'Restart your terminal to use hermes, or run: $env:Path = [Environment]::GetEnvironmentVariable(''Path'',''User'') + '';'' + [Environment]::GetEnvironmentVariable(''Path'',''Machine'')'
}

function Stage-Config {
    foreach ($d in @("cron","sessions","logs","pairing","hooks","image_cache","audio_cache","memories","skills")) {
        New-Item -ItemType Directory -Force -Path (Join-Path $HermesHome $d) | Out-Null
    }
    $envFile = Join-Path $HermesHome ".env"
    if (-not (Test-Path $envFile)) {
        $example = Join-Path $InstallDir ".env.example"
        if (Test-Path $example) { Copy-Item $example $envFile } else { New-Item -ItemType File -Path $envFile | Out-Null }
    }
    $cfg = Join-Path $HermesHome "config.yaml"
    $cfgExample = Join-Path $InstallDir "cli-config.yaml.example"
    if (-not (Test-Path $cfg) -and (Test-Path $cfgExample)) { Copy-Item $cfgExample $cfg }
    Write-Ok "config prepared in $HermesHome"
}

function Invoke-InstalledHermes([string[]]$CommandArgs) {
    # Load the helper from its text, not its path. Under `irm | iex` this
    # installer runs as a string that execution policy never checks, but
    # dot-sourcing a .ps1 from disk is a file load. The default Restricted
    # policy (Windows Sandbox, fresh machines) refuses that load.
    $runtimeHelper = Join-Path $InstallDir 'scripts/desktop-update/runtime.ps1'
    . ([ScriptBlock]::Create([IO.File]::ReadAllText($runtimeHelper)))
    # Not `$command`: Invoke-Native's `$Command` parameter shadows it
    # (names are case-insensitive) and the block would invoke itself.
    $runtimeCommand = @(Get-HermesRuntimeCommand -InstallRoot $InstallDir)
    $runtimeArgs = @($runtimeCommand | Select-Object -Skip 1) + $CommandArgs
    Invoke-Native { & $runtimeCommand[0] @runtimeArgs }
    if ($LASTEXITCODE) {
        $class = @{ setup = 'setup_failed'; gateway = 'gateway_failed' }[$CommandArgs[0]]
        Fail "hermes $($CommandArgs -join ' ') failed (exit $LASTEXITCODE)" $(if ($class) { $class } else { 'other' })
    }
}

function Save-GatewayDecline {
    try { Invoke-InstalledHermes @('gateway', 'install', '--decline') }
    catch { $script:FailureClass = ""; Write-Warn "could not save the gateway service choice: $_" }
}

function Test-GatewayServiceEnabled {
    # `gateway service-status --json` is read-only; any failure reads as "not enabled".
    try {
        $runtimeHelper = Join-Path $InstallDir 'scripts/desktop-update/runtime.ps1'
        . ([ScriptBlock]::Create([IO.File]::ReadAllText($runtimeHelper)))
        $runtimeCommand = @(Get-HermesRuntimeCommand -InstallRoot $InstallDir)
        $runtimeArgs = @($runtimeCommand | Select-Object -Skip 1) + @('gateway', 'service-status', '--json')
        $out = & $runtimeCommand[0] @runtimeArgs 2>$null | Out-String
        return [bool](($out | ConvertFrom-Json).enabled)
    } catch { return $false }
}

function Stage-Setup {
    if ($NonInteractive) { return }
    # Save -NoGatewayService before setup runs, so setup never asks about the service.
    if ($NoGatewayService) { Save-GatewayDecline }
    Invoke-InstalledHermes @('setup')
}

function Stage-Gateway {
    if ($NoGatewayService) { Save-GatewayDecline; return }
    if ($InstallGatewayService) {
        # Best effort: a host that cannot run a login service must not fail the install. The
        # frame's reason tells Hermes-Setup that login start did not turn on.
        try { Invoke-InstalledHermes @('gateway', 'install', '--if-missing', '--start-on-login', '--no-start-now') }
        catch { $script:FailureClass = ""; Write-Warn "gateway service install failed: $_" }
        if (-not (Test-GatewayServiceEnabled)) {
            $script:StageReason = "gateway service not enabled"
            Write-Warn "gateway service not installed; run 'hermes gateway install' later"
        }
        return
    }
    if ($NonInteractive) { return }
    # Setup installs the service when it handles the gateway; ask only if it did not.
    Invoke-InstalledHermes @('gateway', 'install', '--if-missing')
}

function Stage-Desktop {
    # External-caller contract: -Stage desktop stays dispatchable on its own
    # (see Invoke-StageByName). The work is the same completion call with the
    # desktop product selected. Voice and wake extras are not synced here: pm
    # lazy-installs them at first use (policy: Teknium, July 2026, #70509).
    Invoke-SourceCompletion $true
    Publish-UserCommand
    Confirm-DesktopArtifact
}

function Confirm-DesktopArtifact {
    # Probe the packaged artifact the completion just built -- the same
    # candidates hermes_cli/main_desktop._desktop_packaged_executable resolves.
    Push-Location $InstallDir
    try {
        $desktopDir = Join-Path $InstallDir "apps\desktop"
        $candidates = @(
            (Join-Path $desktopDir "release\win-unpacked\Hermes.exe"),
            (Join-Path $desktopDir "release\win-ia32-unpacked\Hermes.exe"),
            (Join-Path $desktopDir "release\win-arm64-unpacked\Hermes.exe")
        )
        $desktopExe = $null
        foreach ($cand in $candidates) {
            if (Test-Path $cand) { $desktopExe = $cand; break }
        }
        if (-not $desktopExe) {
            Fail "desktop build produced no Hermes.exe under $desktopDir\release\*-unpacked" products_build_failed
        }
        Write-Ok "Desktop ready: $desktopExe"

        # Grant ALL APPLICATION PACKAGES (S-1-15-2-2) RX on the unpacked
        # app directory: Chromium's GPU/renderer sandboxes CHECK-fail with
        # 0x80000003 without this ACE beside orphan AppContainer SIDs under
        # %LOCALAPPDATA% (electron/electron#51761, hermes-agent#38216).
        # Best-effort -- never fail an otherwise-good install over ACL.
        try {
            $appDir = Split-Path -Parent $desktopExe
            Invoke-Native { & icacls $appDir /grant "*S-1-15-2-2:(OI)(CI)(RX)" /T /C /Q } | Out-Null
            if ($LASTEXITCODE -eq 0) {
                Log "Granted AppContainer read access on $appDir"
            } else {
                Write-Warn "icacls AppContainer grant returned exit $LASTEXITCODE for $appDir"
            }
        } catch {
            Write-Warn "Could not grant AppContainer ACL: $($_.Exception.Message)"
        }
    } finally {
        Pop-Location
    }
    New-DesktopShortcuts -TargetExe $desktopExe
}

function Stage-Complete {
    $commit = $Commit
    if (-not $commit) {
        if (-not (Ensure-Git)) { Fail "no pinned Git artifact for this Windows architecture" unsupported_platform }
        $commit = Invoke-Native { git -C $InstallDir rev-parse HEAD 2>$null }
    }
    if ($commit) {
        $marker = [ordered]@{
            schemaVersion = 1
            pinnedCommit = "$commit"
            pinnedBranch = $Branch
            completedAt = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ss.fffZ")
        }
        $marker | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $InstallDir ".hermes-bootstrap-complete") -Encoding UTF8
    }
    if ($Channel) { Invoke-InstalledHermes @('update', '--set-channel', $Channel) }
    if ($commit) { Write-Ok "Hermes Agent install complete (pinned $commit). Run: hermes" }
}

function New-DesktopShortcuts {
    param([Parameter(Mandatory = $true)][string]$TargetExe)

    # Best-effort: a shortcut failure must never fail an otherwise-good install.
    try {
        $shell = New-Object -ComObject WScript.Shell
        $workDir = Split-Path -Parent $TargetExe

        # Prefer the standalone icon.ico (shipped beside the exe via
        # electron-builder extraResources -> resources/icon.ico) over the exe's
        # embedded resource. An explicit .ico path is more stable across update
        # cycles: pointing at "$TargetExe,0" makes Windows cache the icon it
        # extracted from the exe at shortcut-creation time, and that cached
        # bitmap can persist (showing the OLD/Electron icon) even after the exe
        # is re-stamped on update. A dedicated .ico sidesteps that extraction.
        $iconIco = Join-Path $workDir 'resources\icon.ico'
        if (Test-Path $iconIco) {
            $iconLocation = "$iconIco,0"
        } else {
            $iconLocation = "$TargetExe,0"
        }

        $targets = @(
            (Join-Path ([Environment]::GetFolderPath('Programs')) 'Hermes.lnk'),
            (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Hermes.lnk')
        )

        foreach ($lnkPath in $targets) {
            try {
                $parent = Split-Path -Parent $lnkPath
                if (-not (Test-Path $parent)) {
                    New-Item -ItemType Directory -Force -Path $parent | Out-Null
        }
                $sc = $shell.CreateShortcut($lnkPath)
                $sc.TargetPath = $TargetExe
                # Not the exe's folder: the Desktop's children inherit it, and a helper
                # that outlives the app then blocks the next update's swap (#101789).
                $sc.WorkingDirectory = $env:USERPROFILE
                $sc.IconLocation = $iconLocation
                $sc.Description = 'Hermes Agent'
                $sc.Save()
                Write-Ok "Shortcut created: $lnkPath"
            } catch {
                Write-Warn "Could not create shortcut $lnkPath : $($_.Exception.Message)"
            }
        }

        # Bust the Windows shell icon cache so the desktop/Start-Menu shortcut
        # repaints with the (possibly newly-stamped) icon instead of a stale
        # cached bitmap. Critical on the --update path: the exe was re-stamped
        # with the Hermes icon, but without this the shortcut can keep drawing
        # the old Electron icon until the user manually refreshes / reboots.
        # Best-effort and silent -- never fail the install over a cosmetic cache.
        try {
            Invoke-Native { & ie4uinit.exe -show 2>$null }
        } catch {
            # ie4uinit may be absent/renamed on some SKUs -- ignore.
        }
    } catch {
        Write-Warn "Skipping shortcut creation: $($_.Exception.Message)"
    }
}

function Invoke-StageByName([string]$name) {
    switch ($name) {
        "prerequisites" { Stage-Prerequisites }
        "repository" { Invoke-WithoutGitLocationEnv { Stage-Repository } }
        "venv" { Stage-Venv }
        "python-deps" { Stage-PythonDeps }
        "products" { Stage-Products }
        "config" { Stage-Config }
        "setup" { Stage-Setup }
        "gateway" { Stage-Gateway }
        "desktop" { Stage-Desktop }
        "complete" { Invoke-WithoutGitLocationEnv { Stage-Complete } }
        default { Write-Error "unknown stage: $name"; exit 2 }
    }
}

# Janitor: begin -- the fork's layer over upstream's installer (touchpoint install-ps1,
# janitor/overlay.yaml). PowerShell keeps the last definition of a function, so the
# functions below replace or wrap upstream's without editing them; a wrapped body stays
# callable as Invoke-Upstream<Stage>. Visible text is Spanish and never says Hermes. Code
# stays ASCII (Windows PowerShell 5.1 reads a BOM-less script in the ANSI code page, where
# one UTF-8 byte can decode into a quote): accents go in as \uXXXX through Get-JanitorText
# (Get-JanitorText is fed escapes, never accented text), and ConvertTo-JanitorText maps
# upstream's messages; one it does not list prints as upstream wrote it. Paths and
# child-process output pass through untouched.

function Get-JanitorText([string]$Template, [object[]]$Values = @()) {
    return ([regex]::Unescape($Template) -f $Values)
}

# Upstream message (regex) -> Spanish template; {0}.. are the regex groups, in order.
$script:JanitorMessages = [ordered]@{
    # Frames and the stage runner
    '^unknown stage: (.*)$' = 'Etapa desconocida: {0}'
    '^needs user input$' = 'necesita respuestas tuyas; se hace despu\u00e9s'
    # Platform, pinned tools and downloads
    '^no pinned Git artifact for this Windows architecture$' = 'Este equipo no es compatible: no hay un git fijado para esta arquitectura de Windows.'
    '^prerequisites ok \(git\)$' = 'Requisitos listos (git)'
    '^no pinned uv artifact for (.*); Hermes does not support this host$' = 'Este equipo no es compatible: no hay un uv fijado para {0}.'
    '^cached pinned uv does not run; downloading our own copy$' = 'El uv guardado no funciona; descargo otra copia'
    '^downloading uv (.*)$' = 'Descargando uv {0}'
    '^(uv\.exe not found in the downloaded archive|pinned uv staged but does not run on this host)$' = 'No se pudo preparar uv en este equipo. Vuelve a intentarlo.'
    '^download digest mismatch for (.*?) \(expected ' = 'La descarga de {0} no coincide con su huella fijada; no se us\u00f3. Vuelve a intentarlo.'
    '^failed to download from (.*?)( : .*)?$' = 'No se pudo descargar {0}. Revisa la conexi\u00f3n y vuelve a intentarlo.'
    '^pinned git is incomplete; reinstalling$' = 'El git fijado est\u00e1 incompleto; lo reinstalo'
    '^cannot replace the incomplete git at (.*?): ' = 'No se pudo reemplazar el git incompleto de {0}: cierra los programas que usen esos archivos y vuelve a intentarlo.'
    '^installing git (.*)$' = 'Instalando git {0}'
    '^pinned git self-extractor (.*)$' = 'Fall\u00f3 la extracci\u00f3n de git ({0})'
    '^(git\.exe not found in the downloaded archive|pinned git extracted without git-remote-https)$' = 'La copia descargada de git est\u00e1 incompleta. Vuelve a intentarlo.'
    '^could not set (\S+) in (.*)$' = 'No se pudo ajustar {0} en la copia de git {1}'
    # repository
    '^(.*) exists and is not a Hermes git checkout\. ' = '{0} existe y no es una copia de Janitor. Ap\u00e1rtala o instala en otra carpeta con -InstallDir <ruta>.'
    '^(.*) is not a usable git checkout \(.*\); moving it aside to (.*)$' = '{0} no es una copia de git utilizable (clonado interrumpido o .git da\u00f1ado): la aparto en {1}'
    '^cannot point origin at (.*)$' = 'No se pudo apuntar origin a {0}'
    '^Updating (.*) \((.*)\)$' = 'Actualizando {0} ({1})'
    '^could not mark (.*) as a partial-clone pack$' = 'No se pudo marcar {0} como paquete parcial'
    '^Fetching directory history once \(treeless checkout\)$' = 'Descargando una vez el historial de carpetas'
    '^could not fetch the directory history; ' = 'No se pudo descargar el historial de carpetas; lo reintenta el pr\u00f3ximo janitor update'
    '^could not record the blobless filter in (.*)$' = 'No se pudo guardar el filtro de la copia en {0}'
    '^Fetching origin/(.*)$' = 'Descargando origin/{0}'
    '^git fetch failed(.*)$' = 'Fall\u00f3 la descarga con git{0}'
    '^clearing unmerged index entries from a previous conflict$' = 'Limpiando el \u00edndice de un conflicto anterior'
    '^cannot clear the unmerged index in (.*)$' = 'No se pudo limpiar el \u00edndice de {0}'
    '^Stashing local changes$' = 'Guardando los cambios locales en el stash'
    '^could not stash local changes in (.*?); ' = 'No se pudieron guardar los cambios locales de {0}: conf\u00edrmalos o ap\u00e1rtalos y vuelve a intentarlo'
    '^local changes stashed as (.*)$' = 'Cambios locales guardados en el stash como {0}'
    '^Checking out (.*)$' = 'Sacando {0}'
    '^git checkout failed(.*)$' = 'Fall\u00f3 git checkout{0}'
    '^Fast-forwarding to origin/(.*)$' = 'Avanzando hasta origin/{0}'
    '^cannot (count|identify) commits before reset$' = 'No se pudieron contar los commits locales; no se reinici\u00f3 nada'
    '^cannot back up (\d+) local commit' = 'No se pudieron respaldar {0} commits locales; no se reinici\u00f3 nada'
    '^(\d+) commit\(s\) not on origin/.* backed up to (.*)$' = '{0} commits que no est\u00e1n en origin respaldados en {1}'
    '^List them with: (.*)$' = 'Para verlos: {0}'
    '^Resetting to origin/(.*)$' = 'Reiniciando a origin/{0}'
    '^git reset failed(.*)$' = 'Fall\u00f3 git reset{0}'
    '^not fast-forwardable; reset to origin/(.*)$' = 'No se pod\u00eda avanzar sin m\u00e1s: reiniciado a origin/{0}'
    '^Cloning (\S+) \((.*?)\) into (.*)$' = 'Clonando {0} ({1}) en {2}'
    '^direct clone failed; trying deferred checkout$' = 'El clonado directo fall\u00f3; pruebo a sacar los archivos aparte'
    '^Cloning history$' = 'Clonando el historial'
    '^git clone failed; no checkout published(.*)$' = 'Fall\u00f3 el clonado con git; no se dej\u00f3 ninguna copia{0}'
    '^commit (\S+) is not on branch (.*)$' = 'El commit {0} no est\u00e1 en la rama {1}'
    '^could not check out (.*?); no checkout published(.*)$' = 'No se pudo sacar {0}; no se dej\u00f3 ninguna copia{1}'
    '^Hermes Agent cloned$' = 'Janitor descargado'
    '^Pinning (.*)$' = 'Fijando el commit {0}'
    '^could not pin commit (.*)$' = 'No se pudo fijar el commit {0}'
    # venv and python-deps
    '^Downloading Python (.*)$' = 'Descargando Python {0}'
    '^bootstrap Python (installation|lookup) failed$' = 'No se pudo instalar el Python de arranque'
    '^bootstrap Python ready; ' = 'Python de arranque listo; las dependencias se instalan en la etapa siguiente'
    '^Installing dependencies \(hash-verified via uv\.lock\)$' = 'Instalando dependencias (verificadas por hash con uv.lock)'
    '^dependency install failed$' = 'Fall\u00f3 la instalaci\u00f3n de dependencias'
    '^dependencies installed$' = 'Dependencias instaladas'
    # config, PATH, complete
    '^config prepared in (.*)$' = 'Configuraci\u00f3n preparada en {0}'
    '^added (.*) to your user PATH \(new shells pick it up\)$' = 'A\u00f1adido {0} al PATH de usuario (lo ven las terminales nuevas)'
    '^Restart your terminal to use hermes, or run: (.*)$' = 'Para usar janitor, abre una terminal nueva o ejecuta: {0}'
    '^Hermes Agent install complete \(pinned (.*)\)\. Run: hermes$' = 'Instalaci\u00f3n de Janitor terminada (commit {0}). Ejecuta: janitor'
}

function ConvertTo-JanitorText([string]$Message) {
    if (-not $Message) { return $Message }
    $m = [regex]::Match($Message, '^(.*) \(attempt (\d+) of (\d+)\)$', 'Singleline')
    if ($m.Success) {
        return (Get-JanitorText '{0} (intento {1} de {2})' @((ConvertTo-JanitorText $m.Groups[1].Value), $m.Groups[2].Value, $m.Groups[3].Value))
    }
    $m = [regex]::Match($Message, '^(.*) failed \(exit (-?\d+)\)\. Last output:$', 'Singleline')
    if ($m.Success) {
        return (Get-JanitorText 'Fall\u00f3: {0} (c\u00f3digo de salida {1}). \u00daltimas l\u00edneas:' @((ConvertTo-JanitorText $m.Groups[1].Value), $m.Groups[2].Value))
    }
    foreach ($rule in $script:JanitorMessages.GetEnumerator()) {
        $m = [regex]::Match($Message, $rule.Key, 'Singleline')
        if ($m.Success) {
            $values = @(for ($i = 1; $i -lt $m.Groups.Count; $i++) { $m.Groups[$i].Value })
            return (Get-JanitorText $rule.Value $values)
        }
    }
    return $Message
}

function Log([string]$msg) { Write-Host "-> $(ConvertTo-JanitorText $msg)" -ForegroundColor Cyan }
function Write-Ok([string]$msg) { Write-Host "[OK] $(ConvertTo-JanitorText $msg)" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "[!] $(ConvertTo-JanitorText $msg)" -ForegroundColor Yellow }
function Write-Err([string]$msg) { Write-Host "[X] $(ConvertTo-JanitorText $msg)" -ForegroundColor Red }

function Emit-Frame([bool]$ok, [string]$name, [bool]$skipped, [string]$reason = "") {
    # The app shows the reason under a failed or skipped stage: in Spanish, and with every
    # non-ASCII character as \uXXXX so the frame survives whatever code page the pipe uses.
    $frame = [ordered]@{ ok = $ok; stage = $name; skipped = $skipped }
    if ($reason) { $frame.reason = ConvertTo-JanitorText $reason }
    $json = $frame | ConvertTo-Json -Compress
    $ascii = [System.Text.RegularExpressions.MatchEvaluator]{ param($c) '\u{0:x4}' -f [int][char]$c.Value }
    [regex]::Replace($json, '[^\x00-\x7F]', $ascii) | Write-Output
}

function Write-Banner {
    $rule = "+---------------------------------------------------------+"
    Write-Host ""
    Write-Host $rule -ForegroundColor Magenta
    Write-Host ("|  THE JANITOR - instalador".PadRight(58) + "|") -ForegroundColor Magenta
    Write-Host $rule -ForegroundColor Magenta
    Write-Host (("|  " + (Get-JanitorText "Tu agente para toda la tecnolog\u00eda. Sin filtro.")).PadRight(58) + "|") -ForegroundColor Magenta
    Write-Host $rule -ForegroundColor Magenta
    Write-Host ""
}

# Manifest titles (ASCII: the manifest is printed by upstream's ConvertTo-Json as is).
$script:JanitorStageTitles = @{
    prerequisites = "Requisitos del sistema"
    repository = "Descargar Janitor"
    venv = "Preparar Python"
    "python-deps" = "Instalar dependencias de Python"
    config = "Preparar el home de Janitor"
    products = "Instalar el comando janitor y el TUI"
    setup = "Elegir el proveedor de IA"
    gateway = "Servicio en segundo plano"
    complete = "Terminar de instalar"
}
foreach ($janitorStage in $Stages) {
    if ($script:JanitorStageTitles.ContainsKey($janitorStage.name)) { $janitorStage.title = $script:JanitorStageTitles[$janitorStage.name] }
}

function Get-JanitorLegacyHomeMessage {
    return (Get-JanitorText "Alto ah\u00ed: en {0} hay una instalaci\u00f3n antigua de Janitor por terminal (janitor-core). Esta versi\u00f3n parte de cero y no adopta nada viejo, as\u00ed que no toqu\u00e9 nada. Desinstala lo antiguo primero (docs/janitor/desinstalar-instalacion-antigua.md en el repositorio) y vuelve a abrir la app." @($HermesHome))
}

# Refusals that must come before anything is written, in every stage and the whole run.
function Invoke-JanitorPreflight {
    # A driver reading the pipe (the app, CI) gets UTF-8, so the Spanish log lines arrive
    # intact; a console the user is looking at keeps its code page.
    if ($script:RunAsFile -and [Console]::IsOutputRedirected) {
        try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
    }
    if (Test-Path -LiteralPath (Join-Path $HermesHome 'janitor-core')) { Fail (Get-JanitorLegacyHomeMessage) legacy_home }
    if ($Channel) { Fail (Get-JanitorText "Janitor sigue solo su canal de versiones, la rama {0}: -Channel no se admite." @($Branch)) other }
    if ($IncludeDesktop) { Fail "La app de escritorio de Janitor se instala aparte: este instalador no la compila (-IncludeDesktop no se admite)." other }
}

function Test-JanitorOrigin([string]$Url) {
    return ("$Url".Trim().ToLowerInvariant() -match '^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)reck74/janitor-agent(\.git)?/?$')
}

${function:Invoke-UpstreamStageRepository} = ${function:Stage-Repository}
function Stage-Repository {
    # An existing checkout of something else is refused before upstream stashes, fetches or
    # resets it; HERMES_REPO_URL, when set, names the source on purpose (upstream re-points
    # origin). A checkout git cannot read is left to upstream, which moves it aside.
    if ((Test-Path -LiteralPath (Join-Path $InstallDir '.git')) -and -not $env:HERMES_REPO_URL) {
        if (-not (Ensure-Git)) { Fail "no pinned Git artifact for this Windows architecture" unsupported_platform }
        $ceiling = $env:GIT_CEILING_DIRECTORIES
        $env:GIT_CEILING_DIRECTORIES = Split-Path -Parent (Get-RealDirectoryPath $InstallDir)
        try {
            Invoke-Native { git -C $InstallDir rev-parse --verify HEAD 2>$null } | Out-Null
            $readable = -not $LASTEXITCODE
            $origin = "$(Invoke-Native { git -C $InstallDir config --get remote.origin.url 2>$null })".Trim()
        } finally { $env:GIT_CEILING_DIRECTORIES = $ceiling }
        if ($readable -and -not (Test-JanitorOrigin $origin)) {
            $shown = if ($origin) { $origin } else { "sin origin" }
            Fail (Get-JanitorText "{0} es una copia de git de otro repositorio ({1}), no de Janitor (reck74/Janitor-Agent): no toqu\u00e9 nada. Ap\u00e1rtala o instala en otra carpeta con -InstallDir <ruta>." @($InstallDir, $shown)) dir_not_checkout
        }
    }
    Invoke-UpstreamStageRepository
}

# A repair with -Commit over a checkout whose HEAD is already past that commit (the engine
# updated ahead of the app) keeps its version, as `janitor update --commit` does: HEAD stays,
# the checkout is put on $Branch there, and the later stages run as usual. Called from
# upstream's Stage-Repository after origin/$Branch is fetched; $false = not ahead, pin as usual.
# The twin of install.sh's janitor_keep_newer_checkout.
# Twin of install.sh's janitor_refuse_going_back: a repair whose target does not contain HEAD
# moves forward only if what HEAD took from the channel is behind that target (then only local
# commits are dropped, kept by the rescue ref); otherwise it is refused before anything changes.
function Assert-JanitorNotGoingBack {
    $head = "$(Invoke-Native { git -C $InstallDir rev-parse --verify -q HEAD 2>$null })".Trim()
    if ($LASTEXITCODE -or -not $head) { return }
    $target = Get-JanitorRepairTarget
    if (-not $target) { return }
    Invoke-Native { git -C $InstallDir merge-base --is-ancestor $head $target 2>$null } | Out-Null
    if (-not $LASTEXITCODE) { return }
    $base = "$(Invoke-Native { git -C $InstallDir merge-base $head "origin/$Branch" 2>$null })".Trim()
    if ($LASTEXITCODE -or -not $base) { return }
    Invoke-Native { git -C $InstallDir merge-base --is-ancestor $base $target 2>$null } | Out-Null
    if (-not $LASTEXITCODE) { return }
    Fail (Get-JanitorText "La reparaci\u00f3n llevar\u00eda el motor a una versi\u00f3n anterior a la que ya tiene ({0}): no toqu\u00e9 nada. Actual\u00edzalo con janitor update." @($head.Substring(0, 10))) git_checkout_failed
}

# Twin of install.sh's janitor_set_aside_collisions: before the first checkout of a repair, what
# is on disk untracked (ignored files included, which the stash leaves behind) at a path a commit
# the repair checks out starts to track -- or a file in the way of such a path -- is moved to
# <git dir>\janitor-rescue\install-<stamp>\, named, with how to get it back.
function Move-JanitorCollisionsAside([string]$Stamp) {
    $head = "$(Invoke-Native { git -C $InstallDir rev-parse --verify -q HEAD 2>$null })".Trim()
    if ($LASTEXITCODE -or -not $head) { return }
    $gitDir = "$(Invoke-Native { git -C $InstallDir rev-parse --absolute-git-dir 2>$null })".Trim()
    if ($LASTEXITCODE -or -not $gitDir) { return }
    $rescue = Join-Path $gitDir "janitor-rescue\install-$Stamp"
    $seen = @{}
    $targets = @("refs/heads/$Branch", "refs/remotes/origin/$Branch")
    if ($Commit) { $targets += $Commit }
    foreach ($ref in $targets) {
        $target = "$(Invoke-Native { git -C $InstallDir rev-parse --verify -q "$ref^{commit}" 2>$null })".Trim()
        if ($LASTEXITCODE -or -not $target -or $target -eq $head) { continue }
        $listing = "$(Invoke-Native { git -C $InstallDir diff --name-only -z --no-renames --diff-filter=A $head $target 2>$null })"
        foreach ($rel in ($listing -split "`0" | Where-Object { $_ })) {
            $parts = $rel -split '/'
            $hit = ''
            $acc = ''
            for ($i = 0; $i -lt $parts.Count; $i++) {
                $acc = if ($acc) { "$acc/$($parts[$i])" } else { $parts[$i] }
                $path = Join-Path $InstallDir ($acc -replace '/', '\')
                $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
                if ($i -lt $parts.Count - 1) {
                    if ($item -and ($item.LinkType -or -not $item.PSIsContainer)) {
                        Invoke-Native { git -C $InstallDir cat-file -e "${head}:$acc" 2>$null } | Out-Null
                        if ($LASTEXITCODE) { $hit = $acc }
                        break
                    }
                } elseif ($item) {
                    $hit = $acc
                }
            }
            if (-not $hit -or $seen.ContainsKey($hit)) { continue }
            $seen[$hit] = $true
            $source = Join-Path $InstallDir ($hit -replace '/', '\')
            $dest = Join-Path $rescue ($hit -replace '/', '\')
            try {
                New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
                Move-Item -LiteralPath $source -Destination $dest -Force -ErrorAction Stop
            } catch {
                Fail (Get-JanitorText "No se pudo apartar {0} antes de reparar el motor; no toqu\u00e9 nada m\u00e1s. Mu\u00e9velo t\u00fa y repite la instalaci\u00f3n." @($hit)) local_changes_blocked
            }
            Write-Warn (Get-JanitorText "{0} (no lo sigue git) chocaba con la versi\u00f3n que se instala: lo apart\u00e9 en {1}. Para recuperarlo: Move-Item -LiteralPath `"{1}`" -Destination `"{2}`"" @($hit, $dest, $source))
        }
    }
}

# The commit a repair installs: -Commit, else origin/$Branch ('' when neither resolves).
function Get-JanitorRepairTarget {
    if ($Commit) { return $Commit }
    $tip = "$(Invoke-Native { git -C $InstallDir rev-parse --verify -q "origin/$Branch" 2>$null })".Trim()
    if ($LASTEXITCODE) { return '' }
    return $tip
}

function Test-JanitorNewerCheckout {
    $head = "$(Invoke-Native { git -C $InstallDir rev-parse --verify HEAD 2>$null })".Trim()
    if ($LASTEXITCODE -or -not $head) { return $false }
    $target = Get-JanitorRepairTarget
    if (-not $target -or $head -eq $target) { return $false }
    if ($Commit) {
        Invoke-Native { git -C $InstallDir merge-base --is-ancestor $Commit "origin/$Branch" 2>$null } | Out-Null
        if ($LASTEXITCODE) { Fail "commit $Commit is not on branch $Branch" commit_not_on_branch }
    }
    Invoke-Native { git -C $InstallDir merge-base --is-ancestor $target $head 2>$null } | Out-Null
    if ($LASTEXITCODE) { return $false }
    Log (Get-JanitorText "El motor ya est\u00e1 en una versi\u00f3n igual o m\u00e1s nueva que la pedida ({0}): se conserva, no se baja de versi\u00f3n" @($target.Substring(0, 10)))
    # Moving $Branch to HEAD must not drop commits only its old tip had.
    $tip = "$(Invoke-Native { git -C $InstallDir rev-parse --verify --quiet "refs/heads/$Branch" 2>$null })".Trim()
    if ($LASTEXITCODE) { $tip = '' }
    if ($tip -and $tip -ne $head) {
        Invoke-Native { git -C $InstallDir merge-base --is-ancestor $tip $head 2>$null } | Out-Null
        $inHead = -not $LASTEXITCODE
        Invoke-Native { git -C $InstallDir merge-base --is-ancestor $tip "origin/$Branch" 2>$null } | Out-Null
        $inOrigin = -not $LASTEXITCODE
        if (-not $inHead -and -not $inOrigin) {
            $rescue = "refs/hermes-update-backups/diverged-$Branch-$(Get-Date -Format 'yyyyMMdd-HHmmss')-$($tip.Substring(0, 12))"
            Invoke-Native { git -C $InstallDir update-ref $rescue $tip 2>$null } | Out-Null
            if ($LASTEXITCODE) { Fail (Get-JanitorText "No se pudieron respaldar los commits locales de {0}; no se movi\u00f3 nada" @($Branch)) git_checkout_failed }
            Write-Warn (Get-JanitorText "Commits locales de {0} guardados en {1}" @($Branch, $rescue))
        }
    }
    Invoke-Native { git -C $InstallDir checkout -q -B $Branch $head } | Out-Null
    if ($LASTEXITCODE) { Fail "git checkout failed$(Get-NativeDetail)" git_checkout_failed }
    Invoke-Native { git -C $InstallDir branch -q "--set-upstream-to=origin/$Branch" $Branch 2>$null } | Out-Null
    if ($LASTEXITCODE) { Write-Warn (Get-JanitorText "No se pudo enlazar {0} con origin/{0}" @($Branch)) }
    return $true
}

# Engine code on the checkout's dependency interpreter, from the bootstrap one, the way
# upstream's source_completion re-enters it (PM's activation environment); the twin of
# install.sh's JANITOR_ENGINE_PY. "finish" runs janitor/update_child.py's finish step, the
# tail `janitor update` ends with, and writes its error to the file named next; anything
# else is passed to that interpreter as arguments. ASCII only (see the block header).
$script:JanitorEnginePy = @'
import json, os, subprocess, sys, tempfile
from pathlib import Path
root = Path.cwd().resolve()
sys.path.insert(0, str(root))
from pm.environments import activation_environment, project_python
env = activation_environment(root)
env['HERMES_DISABLE_LAZY_INSTALLS'] = '1'
python = str(project_python(root))
def run(*args):
    return subprocess.call([python, *args], cwd=root, env=env, stdin=subprocess.DEVNULL)
if sys.argv[1:2] != ['finish']:
    sys.exit(run(*sys.argv[1:]))
with tempfile.TemporaryDirectory(prefix='janitor-install-') as tmp:
    request, result = Path(tmp, 'request.json'), Path(tmp, 'result.json')
    request.write_text(json.dumps({'schema': 1, 'root': str(root), 'home': os.environ['HERMES_HOME']}), encoding='utf-8')
    code = run('-I', '-S', '-u', '-X', 'utf8', str(root / 'janitor' / 'update_child.py'), 'finish', str(request), str(result))
    try:
        outcome = json.loads(result.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        outcome = {'ok': False, 'error': 'el paso termin\u00f3 con c\u00f3digo %s sin dejar resultado' % code}
for warning in outcome.get('warnings') or ():
    print('[!] ' + str(warning), flush=True)
if not outcome.get('ok'):
    Path(sys.argv[2]).write_text(str(outcome.get('error') or 'sin detalle'), encoding='utf-8')
    sys.exit(1)
'@

function Assert-JanitorEngine {
    # Checked before anything downloads (Get-BootstrapPython fetches uv) or writes.
    foreach ($rel in @('pm\lock.json', 'janitor\seed.py', 'janitor\update_child.py')) {
        if (-not (Test-Path -LiteralPath (Join-Path $InstallDir $rel))) {
            Fail (Get-JanitorText "Falta el motor de Janitor en {0} (no est\u00e1 {1}): ejecuta antes las etapas anteriores." @($InstallDir, $rel)) other
        }
    }
}

function Invoke-JanitorEngine([string]$Label, [string[]]$EngineArgs) {
    $bootPy = Get-BootstrapPython
    $engineCode = "import base64; exec(base64.b64decode('" + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($script:JanitorEnginePy)) + "'))"
    Push-Location $InstallDir
    try {
        Invoke-Logged $Label { & $bootPy -I -B -X utf8 -c $engineCode @EngineArgs }
        $engineExit = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    $global:LASTEXITCODE = $engineExit
}

${function:Invoke-UpstreamStageConfig} = ${function:Stage-Config}
function Stage-Config {
    # Upstream's folders and templates, then the Janitor seed over them (minimal config.yaml
    # with cli.expose_on_path: false, SOUL.md, skin, .no-bundled-skills; never .env or a
    # file the user edited). It needs the dependencies (ruamel), so it runs here, after
    # python-deps, and before products, the first stage that publishes commands.
    Assert-JanitorEngine
    Invoke-UpstreamStageConfig
    Invoke-JanitorEngine (Get-JanitorText "Preparando el home de Janitor") @('-s', '-B', '-X', 'utf8', '-m', 'janitor.seed', '--home', $HermesHome)
    if ($LASTEXITCODE) {
        Fail (Get-JanitorText "No se pudo preparar el home de Janitor en {0} (janitor.seed termin\u00f3 con c\u00f3digo {1})" @($HermesHome, $LASTEXITCODE)) seed_failed
    }
    Write-Ok (Get-JanitorText "Home de Janitor listo en {0}" @($HermesHome))
}

# Where `janitor` is published: the same ~/.local/bin as on Linux and macOS. Not
# $HermesHome\bin: there upstream keeps its own hermes.exe / hermes-acp.exe and re-stages
# them at every engine start (hermes_cli/main.py -> _install_repair), so that folder must
# stay off the PATH. Upstream only registers it when new consoles resolve this home, and
# no Janitor install stores HERMES_HOME for the user, so upstream never does.
function Get-JanitorCommandDir { return (Join-Path $env:USERPROFILE '.local\bin') }

# $PathValue without $Entry (case-insensitive, trailing separator and %VARS% ignored), or
# $null when it does not name it.
function Get-JanitorPathWithout([string]$PathValue, [string]$Entry) {
    $wanted = $Entry.TrimEnd('\')
    $items = @("$PathValue" -split ';' | Where-Object { $_ })
    $kept = @($items | Where-Object { [Environment]::ExpandEnvironmentVariables($_).TrimEnd('\') -ne $wanted })
    if ($kept.Count -eq $items.Count) { return $null }
    return ($kept -join ';')
}

function Remove-JanitorHomeBinFromPath {
    # Installs before the PM engine put $HermesHome\bin on the User PATH (janitor.exe):
    # now upstream's hermes*.exe live there.
    $homeBin = Join-Path $HermesHome 'bin'
    $cleaned = Get-JanitorPathWithout ([Environment]::GetEnvironmentVariable('Path', 'User')) $homeBin
    if ($null -ne $cleaned) {
        [Environment]::SetEnvironmentVariable('Path', $cleaned, 'User')
        Write-Warn (Get-JanitorText "Quit\u00e9 {0} del PATH de usuario: ah\u00ed el motor guarda sus propios lanzadores. El comando janitor est\u00e1 en {1}" @($homeBin, (Get-JanitorCommandDir)))
    }
    $session = Get-JanitorPathWithout $env:Path $homeBin
    if ($null -ne $session) { $env:Path = $session }
}

function Stage-Products {
    # Not upstream's source_completion + Publish-UserCommand: its maintenance (bundled
    # skills, default plugins, model catalog) and the hermes / hermes-acp commands on the
    # PATH are what Janitor leaves out. The installer ends the way `janitor update` does
    # (update_child.py finish: the checkout's own launchers, TUI and web, config migration,
    # skill catalog, install stamp), then publishes `janitor` with the helper the updater
    # shares (janitor.seed --link-command) and puts only that folder on the User PATH.
    Assert-JanitorEngine
    $errFile = Join-Path ([IO.Path]::GetTempPath()) "janitor-install-$PID-$(Get-Random).txt"
    try {
        Invoke-JanitorEngine (Get-JanitorText "Terminando el motor (lanzadores, TUI, web y configuraci\u00f3n)") @('finish', $errFile)
        if ($LASTEXITCODE) {
            $detail = ""
            if (Test-Path -LiteralPath $errFile) { $detail = [IO.File]::ReadAllText($errFile, [Text.Encoding]::UTF8).Trim() }
            if ($detail) { $detail = ": $detail" }
            Fail ((Get-JanitorText "No se pudo terminar la instalaci\u00f3n del motor") + $detail) products_build_failed
        }
    } finally {
        Remove-Item -LiteralPath $errFile -Force -ErrorAction SilentlyContinue
    }
    $binDir = Get-JanitorCommandDir
    Invoke-JanitorEngine (Get-JanitorText "Publicando el comando janitor") @('-s', '-B', '-X', 'utf8', '-m', 'janitor.seed', '--link-command', $binDir)
    if ($LASTEXITCODE -or -not (Test-Path -LiteralPath (Join-Path $binDir 'janitor.exe'))) {
        Fail (Get-JanitorText "No se pudo publicar el comando janitor en {0}" @($binDir)) products_build_failed
    }
    Remove-JanitorHomeBinFromPath
    Set-LauncherUserPath $binDir
    Write-Ok (Get-JanitorText "Comando janitor y TUI listos")
}

function Stage-Desktop {
    Fail "La app de escritorio de Janitor se instala aparte: este instalador no la compila." other
}

function Stage-Setup {
    # The provider is picked in the app's first start (directive #8); upstream's wizard is not run.
    if (-not $NonInteractive) { Log "El proveedor de IA se elige al abrir la app; en una terminal: janitor model" }
}

# Owner decision D5 (F10-49): the gateway starts at login by default, also under the app's
# -NonInteractive stages; -NoGatewayService records the refusal instead. The service keeps
# upstream's name (Hermes_Gateway_<hash>: exception to directive #5, owner 2026-12-15), so the
# app's Settings switch, `gateway ensure` and the pause/resume of `janitor update` all see it.
if (-not $NoGatewayService) { $InstallGatewayService = [switch]$true }
foreach ($janitorStage in $Stages) {
    if ($janitorStage.name -eq 'gateway') { $janitorStage.needs_user_input = $false }
}

# One `janitor gateway <args>` through the published launcher (never a hermes command):
# exit code and stdout. A missing launcher reads as exit 127.
function Invoke-JanitorGatewayCommand([string[]]$GatewayArgs) {
    $janitor = Join-Path (Get-JanitorCommandDir) 'janitor.exe'
    if (-not (Test-Path -LiteralPath $janitor)) { return @{ Code = 127; Output = "" } }
    $out = Invoke-Native { & $janitor gateway @GatewayArgs 2>$null } | Out-String
    return @{ Code = $LASTEXITCODE; Output = "$out" }
}

# Whether the janitor.exe in the command folder is the one this install publishes (janitor.seed
# --check-command); a missing one counts as ours (Invoke-JanitorGatewayCommand reports it).
function Test-JanitorCommandIsOurs {
    $binDir = Get-JanitorCommandDir
    if (-not (Test-Path -LiteralPath (Join-Path $binDir 'janitor.exe'))) { return $true }
    Invoke-JanitorEngine (Get-JanitorText "Comprobando el comando janitor") @('-s', '-B', '-X', 'utf8', '-m', 'janitor.seed', '--check-command', $binDir)
    return ($LASTEXITCODE -eq 0)
}

function Stage-Gateway {
    # Janitor: a janitor.exe that is not this install's is a failed stage, and it is never run.
    if (-not (Test-JanitorCommandIsOurs)) {
        Fail (Get-JanitorText "{0} no es el comando janitor de esta instalaci\u00f3n: no lo ejecut\u00e9 ni lo toqu\u00e9. Ap\u00e1rtalo y repite la instalaci\u00f3n." @((Join-Path (Get-JanitorCommandDir) 'janitor.exe'))) gateway_failed
    }
    # Upstream's -InstallGatewayService step. `--if-missing` makes it idempotent and honours
    # a saved refusal (the Settings switch turns off with `uninstall --decline`): an installed
    # task of the same name -- a reinstall over the same home -- is kept, and the app's
    # first-run offer is not shown once a task or a choice exists. Best effort, like
    # upstream: a host without a login service never fails the install.
    if ($NoGatewayService) {
        $saved = Invoke-JanitorGatewayCommand @('install', '--decline')
        if ($saved.Code) { Write-Warn (Get-JanitorText "No se pudo guardar que no quieres el servicio en segundo plano") }
        else { Log (Get-JanitorText "Sin servicio en segundo plano, como pediste; act\u00edvalo cuando quieras en Ajustes de la app") }
        return
    }
    $status = ""
    $installed = Invoke-JanitorGatewayCommand @('install', '--if-missing', '--start-on-login', '--no-start-now')
    if ($installed.Code -eq 0) { $status = (Invoke-JanitorGatewayCommand @('service-status', '--json')).Output }
    if ($status -match '"enabled":true') {
        Write-Ok (Get-JanitorText "Janitor arrancar\u00e1 en segundo plano al iniciar sesi\u00f3n (se apaga en Ajustes de la app)")
    } elseif ($status -match '"choice":"decline"') {
        Log (Get-JanitorText "Servicio en segundo plano rechazado antes: no se instala (act\u00edvalo en Ajustes de la app)")
    } else {
        $script:StageReason = Get-JanitorText "servicio en segundo plano no activado"
        Write-Warn (Get-JanitorText "No se pudo activar el arranque al iniciar sesi\u00f3n; act\u00edvalo despu\u00e9s en Ajustes de la app o con: janitor gateway install")
    }
}

${function:Invoke-UpstreamStageComplete} = ${function:Stage-Complete}
function Stage-Complete {
    # The receipt names the commit the checkout is at: a repair that kept a newer engine
    # (Test-JanitorNewerCheckout) is past the -Commit it was given. This local $Commit is the
    # one upstream's body reads (dynamic scope); the script's own stays as given.
    $Commit = $Commit
    if ($Commit) {
        if (-not (Ensure-Git)) { Fail "no pinned Git artifact for this Windows architecture" unsupported_platform }
        $head = "$(Invoke-Native { git -C $InstallDir rev-parse --verify HEAD 2>$null })".Trim()
        if (-not $LASTEXITCODE -and $head) {
            Invoke-Native { git -C $InstallDir merge-base --is-ancestor $Commit $head 2>$null } | Out-Null
            if (-not $LASTEXITCODE) { $Commit = $head }
        }
    }
    Invoke-UpstreamStageComplete
    Write-Host ""
    Write-Host "En una terminal:" -ForegroundColor Cyan
    Write-Host ("   janitor                  " + (Get-JanitorText "Abre Janitor en la terminal, con las mismas sesiones que la app"))
    Write-Host ("   janitor config           " + (Get-JanitorText "Ver o cambiar la configuraci\u00f3n"))
    Write-Host ("   janitor update           " + (Get-JanitorText "Actualiza a la \u00faltima versi\u00f3n publicada"))
    Write-Host (Get-JanitorText "   Tus archivos: {0} (configuraci\u00f3n, claves y datos); el motor: {1}" @($HermesHome, $InstallDir))
}
# Janitor: end

# --- Dot-source guard (part 2: stop before entry) ----------------------------
# Every function definition above has loaded; now stop before any real work.
if ($script:IsDotSourced) {
    Write-Verbose "[hermes] install.ps1 was dot-sourced; definitions only, no execution"
    return
}

# The normalization prologue runs exactly once per real entry, before any
# switch is honored, so every contract below sees long-form paths.
Initialize-ResolvedPaths

# Keep uv from discovering uv.toml / pyproject.toml config from whatever
# directory or user profile the installer runs under (mirrors install.sh).
$env:UV_NO_CONFIG = "1"
# Children that collapse their own output (windows-build-deps.ps1 under pm,
# when its stdout is still the console) stream too once -Verbose asked for it.
if ($VerbosePreference -ne 'SilentlyContinue') { $env:HERMES_INSTALL_VERBOSE = "1" }

if ($ProtocolVersion) { Write-Output 1; exit 0 }

if ($ShowResolvedPaths) {
    # Side-effect-free contract: by this point every mutation the prologue
    # performs (process-env 8.3 normalization) has already happened, and no
    # stage, download, or write has run. This process's env is private to it,
    # so the parent's environment is untouched. Stdout carries the resolved
    # path report; diagnostics were suppressed by Write-PathDiag.
    $script:ResolvedPathReport | ConvertTo-Json -Depth 5 -Compress | Write-Output
    exit 0
}

if ($Manifest) {
    @{ protocol_version = 1; stages = $Stages } | ConvertTo-Json -Depth 4 -Compress | Write-Output
    exit 0
}

# Janitor: every stage and the whole run, before anything is written.
try { Invoke-JanitorPreflight } catch { Write-Err "$_"; if ($Json) { Emit-Frame $false $Stage $false "$_" }; if ($script:RunAsFile) { exit 1 }; $global:LASTEXITCODE = 1; return }

if ($Stage) {
    # The $Stages table is the single authoritative list: it drives the
    # -Manifest output AND the no-flag ladder, so -IncludeDesktop affects
    # the real run exactly as the manifest advertises. "desktop" stays
    # directly dispatchable via -Stage even though it is never listed
    # (long-standing external-caller contract).
    $known = @($Stages | ForEach-Object { $_.name })
    if ($known -notcontains $Stage -and $Stage -ne "desktop") {
        if ($Json) { Emit-Frame $false $Stage $false "unknown stage: $Stage" }
        else { [Console]::Error.WriteLine("unknown stage: $Stage") }
        exit 2
    }
    $stageDef = $Stages | Where-Object { $_.name -eq $Stage } | Select-Object -First 1
    $needsInput = $stageDef -and $stageDef.needs_user_input
    # An explicit gateway-service choice needs no input, so it runs under -NonInteractive too.
    if ($Stage -eq "gateway" -and ($InstallGatewayService -or $NoGatewayService)) { $needsInput = $false }
    if ($NonInteractive -and $needsInput) {
        if ($Json) { Emit-Frame $true $Stage $true "needs user input" }
        exit 0
    }
    try {
        Invoke-StageByName $Stage
        if ($Json) { Emit-Frame $true $Stage $false $script:StageReason }
        exit 0
    } catch {
        Write-Err "$_"
        if ($Json) { Emit-Frame $false $Stage $false "$_" }
        exit 1
    }
}

# No -Stage: run the whole ladder — the same authoritative list the
# manifest prints, so -IncludeDesktop inserts desktop here too.
$script:InstallStarted = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
$script:InstallStage = "prerequisites"
$script:InstallReceiptWritten = $false
try {
    Write-Banner
    foreach ($s in $Stages) {
        $script:InstallStage = $s.name
        $script:FailureClass = ""
        Invoke-StageByName $s.name
    }
    Write-InstallReceipt "success" "none" "none"
    Write-PathReloadHint
} catch {
    Write-InstallReceipt "failed" $script:InstallStage (Get-StageFailureClass)
    Write-Err "$_"
    if ($script:RunAsFile) { exit 1 }
    # Under iex: report failure without closing the user's window.
    $global:LASTEXITCODE = 1
} finally {
    # Ctrl-C stops the run without reaching catch; finally still runs (no-op after a receipt).
    Write-InstallReceipt "failed" $script:InstallStage "interrupted"
}
