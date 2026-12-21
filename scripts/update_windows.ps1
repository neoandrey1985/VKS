# Update the Windows Dropbox clone of VKS (Konferentsii VKS) to origin/main
# and rebuild the stack so a browser can open http://127.0.0.1:8092/
#
# Run from any folder:
#   powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Dropbox\VKS\scripts\update_windows.ps1"
#
# Steps:
#   1. Find %USERPROFILE%\Dropbox\VKS
#   2. Make that clone identical to origin/main (docs, video, frontend)
#   3. Remove Dropbox conflict copies. git reset --hard leaves them, and a
#      copied .java test makes Maven fail with "duplicate class".
#   4. Build images first, then stop the previous stack. A failed build
#      leaves the current containers running.
#   5. Start docker-compose.yml with docker-compose.windows-publish.yml.
#      docker-compose.yml already publishes host port 8092 through the
#      publish proxy, so an update that is still running the previous
#      script starts that proxy after git reset. Media stays on 7893/7894.
#      The publish proxy also opens spare port 28092. If Windows accepts
#      8092 and sends no HTTP response, this script releases 8092, waits
#      until that port is free, and forwards localhost:8092 to 28092.
#      The forwarder retries the bind: Docker Desktop can keep 8092 busy
#      for a few seconds after the publish container releases it.
#      TURN ports stay in docker-compose.turn.yml:
#      Docker Desktop can refuse those UDP ports and leave 8092 closed.
#   5. Wait until the page APP_VERSION matches frontend\index.html
#   6. Wait until /api/health answers. nginx serves the page before Java is up.
#
# Never pass docker-compose.host.yml to "up" on Windows. Docker Desktop does
# not expose that host-network port to the Windows browser, so
# http://localhost:8092/ stays unreachable.
#
# By default does not delete the database. Pass -ResetAdmin to wipe volumes and
# recreate admin from APP_ADMIN_PASSWORD in .env (use when login fails).
# Windows PowerShell 5.1 or newer. Docker Desktop must already be Running.
# ASCII-only so PowerShell 5.1 parses the file with or without a UTF-8 BOM.
#
#   powershell -ExecutionPolicy Bypass -File ...\update_windows.ps1 -ResetAdmin

param(
  [switch]$ResetAdmin
)

$ErrorActionPreference = 'Stop'
if (Get-Variable PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
  $PSNativeCommandUseErrorActionPreference = $false
}
$ExpectedWaitMin = 5
$DefaultLocalAdminPassword = 'VksLocal-Admin-8092'

function Say([string]$Message) {
  Write-Host $Message
}

function Fail([string]$Message) {
  Write-Host ''
  Write-Host "ERROR: $Message" -ForegroundColor Red
  exit 1
}

function Find-Repo {
  $candidates = @()
  if ($env:VKS_ROOT) { $candidates += $env:VKS_ROOT }
  if ($env:STREAMAMI_ROOT) { $candidates += $env:STREAMAMI_ROOT }
  $candidates += (Join-Path $env:USERPROFILE 'Dropbox\VKS')
  foreach ($path in $candidates) {
    if (-not $path) { continue }
    $compose = Join-Path $path 'docker-compose.yml'
    $index = Join-Path $path 'frontend\index.html'
    if ((Test-Path -LiteralPath $compose) -and (Test-Path -LiteralPath $index)) {
      return (Resolve-Path -LiteralPath $path).Path
    }
  }
  Fail "Clone not found. Expected $env:USERPROFILE\Dropbox\VKS with docker-compose.yml. Set VKS_ROOT to the folder and run again."
}

function Assert-Tool([string]$Name) {
  if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
    Fail "Command '$Name' was not found. Install it, then open a new PowerShell window."
  }
}

function Get-EnvValueFromText([string]$Raw, [string]$Key) {
  foreach ($line in ($Raw -split "`r?`n")) {
    if ($line -match ('^\s*' + [regex]::Escape($Key) + '\s*=\s*(.*)$')) {
      return $Matches[1].Trim().Trim('"').Trim("'")
    }
  }
  return $null
}

function Get-EnvValue([string]$EnvPath, [string]$Key) {
  if (-not (Test-Path -LiteralPath $EnvPath)) { return $null }
  return Get-EnvValueFromText (Get-Content -LiteralPath $EnvPath -Raw -Encoding UTF8) $Key
}

# Dropbox often locks .env right after create/sync. Write to %TEMP% then copy with retries.
function Write-TextFileRetry([string]$Path, [string]$Content) {
  $tmp = Join-Path $env:TEMP ('vks-env-' + [guid]::NewGuid().ToString('N') + '.tmp')
  [System.IO.File]::WriteAllText($tmp, $Content, [System.Text.UTF8Encoding]::new($false))
  $last = $null
  for ($i = 1; $i -le 12; $i++) {
    try {
      Copy-Item -LiteralPath $tmp -Destination $Path -Force
      Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
      return
    } catch {
      $last = $_
      Start-Sleep -Milliseconds (300 * $i)
    }
  }
  Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
  Fail "Cannot write $Path (file locked, often by Dropbox). Close editors using .env, wait for Dropbox sync, then retry. Last error: $last"
}

function Ensure-EnvFile([string]$RepoRoot) {
  $envPath = Join-Path $RepoRoot '.env'
  $example = Join-Path $RepoRoot '.env.example'
  $created = $false
  if (Test-Path -LiteralPath $envPath) {
    $raw = Get-Content -LiteralPath $envPath -Raw -Encoding UTF8
  } else {
    if (-not (Test-Path -LiteralPath $example)) {
      Fail '.env.example is missing; cannot create .env'
    }
    $raw = Get-Content -LiteralPath $example -Raw -Encoding UTF8
    $created = $true
  }
  $pw = Get-EnvValueFromText $raw 'APP_ADMIN_PASSWORD'
  $placeholders = @('', 'change-this-strong-admin-password')
  $needWrite = $created
  if ($placeholders -contains [string]$pw) {
    if ($raw -match '(?m)^\s*APP_ADMIN_PASSWORD\s*=') {
      $raw = [regex]::Replace($raw, '(?m)^\s*APP_ADMIN_PASSWORD\s*=.*$', "APP_ADMIN_PASSWORD=$DefaultLocalAdminPassword")
    } else {
      $raw = $raw.TrimEnd() + "`r`nAPP_ADMIN_PASSWORD=$DefaultLocalAdminPassword`r`n"
    }
    $needWrite = $true
    Say "Set APP_ADMIN_PASSWORD in .env for local login (admin / $DefaultLocalAdminPassword)"
  } else {
    Say "Using APP_ADMIN_PASSWORD from .env (admin)"
  }
  if ($needWrite) {
    if (-not ($raw.EndsWith("`n"))) { $raw = $raw + "`r`n" }
    Write-TextFileRetry $envPath $raw
    if ($created) { Say 'Created .env from .env.example' }
  }
  return (Get-EnvValueFromText $raw 'APP_ADMIN_PASSWORD')
}

function Get-ComposeFileArgs {
  return @(
    '--project-directory', $script:RepoRoot,
    '-f', (Join-Path $script:RepoRoot 'docker-compose.yml'),
    '-f', (Join-Path $script:RepoRoot 'docker-compose.windows-publish.yml')
  )
}

function Invoke-Compose([string[]]$ComposeArgs) {
  & docker compose @(Get-ComposeFileArgs) @ComposeArgs
  if ($LASTEXITCODE -ne 0) {
    Fail "docker compose $($ComposeArgs -join ' ') exited with code $LASTEXITCODE"
  }
}

function Read-AppVersion([string]$IndexPath) {
  $raw = Get-Content -LiteralPath $IndexPath -Raw -Encoding UTF8
  if ($raw -match "APP_VERSION='([^']+)'") { return $Matches[1] }
  return $null
}

function Invoke-CurlQuiet([string[]]$CurlArgs) {
  # Windows PowerShell 5.1 turns curl stderr into a terminating error while
  # ErrorActionPreference is Stop, and 2>$null does not stop that. A 502
  # while Java is still starting must not abort the wait.
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $output = & curl.exe @CurlArgs 2>&1
  } catch {
    $output = @()
  } finally {
    $ErrorActionPreference = $previous
  }
  $script:CurlExit = $LASTEXITCODE
  $lines = New-Object System.Collections.Generic.List[string]
  foreach ($item in @($output)) {
    if ($item -is [System.Management.Automation.ErrorRecord]) { continue }
    [void]$lines.Add([string]$item)
  }
  return ($lines -join "`n")
}

function Get-ServedPage {
  # curl.exe honors HTTP_PROXY. A proxy that does not bypass localhost makes
  # the request miss nginx, so the container log stays empty and this wait
  # fails even though the page is up. -4 keeps localhost on IPv4: a hung
  # ::1 publish accepts the browser connection and then sends nothing.
  $tmp = Join-Path $env:TEMP 'vks-index.html'
  $probe = New-Object System.Collections.Generic.List[string]
  foreach ($url in @('http://127.0.0.1:8092/', 'http://localhost:8092/')) {
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
    Invoke-CurlQuiet @('-4', '-fsS', '--noproxy', '*', '--max-time', '8', '-o', $tmp, $url) | Out-Null
    $script:LastPageUrl = $url
    [void]$probe.Add(("{0}={1}" -f $url, $script:CurlExit))
    if ($script:CurlExit -ne 0) { continue }
    if (-not (Test-Path -LiteralPath $tmp)) { continue }
    $page = Get-Content -LiteralPath $tmp -Raw -Encoding UTF8
    if ($page -and $page -match "APP_VERSION='([^']+)'") {
      $script:PageProbe = ($probe -join ', ')
      return $page
    }
  }
  $script:PageProbe = ($probe -join ', ')
  return $null
}

function Get-SparePage {
  $tmp = Join-Path $env:TEMP 'vks-spare.html'
  if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
  Invoke-CurlQuiet @('-4', '-fsS', '--noproxy', '*', '--max-time', '8', '-o', $tmp, 'http://127.0.0.1:28092/') | Out-Null
  $script:SpareProbe = ("http://127.0.0.1:28092/={0}" -f $script:CurlExit)
  if ($script:CurlExit -ne 0) { return $null }
  if (-not (Test-Path -LiteralPath $tmp)) { return $null }
  $page = Get-Content -LiteralPath $tmp -Raw -Encoding UTF8
  if ($page -and $page -match "APP_VERSION='([^']+)'") { return $page }
  return $null
}

function Get-ForwardPidPath {
  return (Join-Path $env:TEMP 'vks-port-forward.pid')
}

function Get-ForwardReadyPath {
  return (Join-Path $env:TEMP 'vks-port-forward.ready')
}

function Get-ForwardLogPath {
  return (Join-Path $env:TEMP 'vks-port-forward.log')
}

function Show-ForwardLog {
  $logPath = Get-ForwardLogPath
  if (-not (Test-Path -LiteralPath $logPath)) { return }
  Say 'Last port-forward log lines:'
  Get-Content -LiteralPath $logPath -Tail 12 -ErrorAction SilentlyContinue | ForEach-Object { Say ("  " + $_) }
}

function Test-PortForwardAlive {
  $pidPath = Get-ForwardPidPath
  if (-not (Test-Path -LiteralPath $pidPath)) { return $false }
  $raw = (Get-Content -LiteralPath $pidPath -Raw).Trim()
  $forwardPid = 0
  if (-not [int]::TryParse($raw, [ref]$forwardPid)) { return $false }
  $proc = Get-Process -Id $forwardPid -ErrorAction SilentlyContinue
  if (-not $proc) { return $false }
  if ($proc.ProcessName -notmatch '^(powershell|pwsh)$') { return $false }
  return $true
}

function Stop-PortForward {
  $readyPath = Get-ForwardReadyPath
  if (Test-Path -LiteralPath $readyPath) {
    Remove-Item -LiteralPath $readyPath -Force -ErrorAction SilentlyContinue
  }
  $pidPath = Get-ForwardPidPath
  if (-not (Test-Path -LiteralPath $pidPath)) { return }
  $raw = (Get-Content -LiteralPath $pidPath -Raw).Trim()
  Remove-Item -LiteralPath $pidPath -Force -ErrorAction SilentlyContinue
  $forwardPid = 0
  if (-not [int]::TryParse($raw, [ref]$forwardPid)) { return }
  $proc = Get-Process -Id $forwardPid -ErrorAction SilentlyContinue
  if ($proc -and $proc.ProcessName -match '^(powershell|pwsh)$') {
    Stop-Process -Id $forwardPid -Force -ErrorAction SilentlyContinue
  }
}

function Wait-ListenPortFree {
  # curl exit 7 means nothing accepted the connection, so 8092 is free
  # for the Windows forwarder. A hung Docker publish answers with 28 or 52.
  $deadline = (Get-Date).AddSeconds(25)
  do {
    Invoke-CurlQuiet @('-4', '-sS', '--noproxy', '*', '--max-time', '2', '-o', 'NUL', 'http://127.0.0.1:8092/') | Out-Null
    if ($script:CurlExit -eq 7) { return $true }
    Start-Sleep -Milliseconds 400
  } while ((Get-Date) -lt $deadline)
  return $false
}

function Start-PortForward {
  Stop-PortForward
  $forwardScript = Join-Path $script:RepoRoot 'scripts\windows-port-forward.ps1'
  if (-not (Test-Path -LiteralPath $forwardScript)) {
    Fail 'scripts\windows-port-forward.ps1 is missing.'
  }
  $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
  $quoted = '"' + $forwardScript + '"'
  $psi = New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName = $powershell
  $psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -File $quoted"
  $psi.UseShellExecute = $false
  $psi.CreateNoWindow = $true
  $psi.WorkingDirectory = $script:RepoRoot
  $proc = [System.Diagnostics.Process]::Start($psi)
  if (-not $proc) {
    Say 'Could not start the port forwarder.'
    return $false
  }
  Set-Content -LiteralPath (Get-ForwardPidPath) -Value ([string]$proc.Id) -Encoding ASCII
  $readyPath = Get-ForwardReadyPath
  $deadline = (Get-Date).AddSeconds(50)
  do {
    if ($proc.HasExited) {
      Say 'Port forwarder exited before it started listening.'
      Show-ForwardLog
      return $false
    }
    if (Test-Path -LiteralPath $readyPath) { return $true }
    Start-Sleep -Milliseconds 400
  } while ((Get-Date) -lt $deadline)
  Say 'Port forwarder did not start listening in time.'
  Show-ForwardLog
  return $false
}

function Get-ContainerPage {
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $output = & docker compose @(Get-ComposeFileArgs) exec -T web wget -q -O - http://127.0.0.1/ 2>&1
  } catch {
    $output = @()
  } finally {
    $ErrorActionPreference = $previous
  }
  $lines = New-Object System.Collections.Generic.List[string]
  foreach ($item in @($output)) {
    if ($item -is [System.Management.Automation.ErrorRecord]) { continue }
    [void]$lines.Add([string]$item)
  }
  $page = ($lines -join "`n")
  if ($page -and $page -match "APP_VERSION='([^']+)'") { return $page }
  return $null
}

Say '=== Update VKS (Konferentsii VKS) on Windows ==='
Say 'The stack is started WITHOUT docker-compose.host.yml.'
Say 'On Docker Desktop that override does not publish port 8092 to the browser.'
Say ''

Assert-Tool 'git'
Assert-Tool 'docker'
Assert-Tool 'curl.exe'

Say 'Checking that Docker Desktop is running...'
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
  Fail 'Docker is not responding. Start Docker Desktop, wait until it says Running, then run this script again.'
}

$script:RepoRoot = Find-Repo
Set-Location -LiteralPath $script:RepoRoot
Say "Folder: $script:RepoRoot"
Say ''

Say '--- 0. Local .env (admin password) ---'
$script:AdminPassword = Ensure-EnvFile $script:RepoRoot
if ($ResetAdmin) {
  Say 'ResetAdmin: the Docker database volume will be deleted and admin recreated.'
}
Say ''

Say '--- 1. Sync the clone to origin/main ---'
& git fetch origin
if ($LASTEXITCODE -ne 0) { Fail 'git fetch origin failed. Check the network and GitHub access.' }
& git checkout -f main
if ($LASTEXITCODE -ne 0) { Fail 'Could not switch to branch main.' }
$dirty = & git status --porcelain
if ($dirty) {
  Say 'The clone has local differences. They will be replaced by origin/main.'
  Say '.env is not in git and is kept. The Docker database volume is kept too.'
}
& git reset --hard origin/main
if ($LASTEXITCODE -ne 0) { Fail 'git reset --hard origin/main failed.' }
$head = (& git rev-parse --short HEAD).Trim()
$version = Read-AppVersion (Join-Path $script:RepoRoot 'frontend\index.html')
if (-not $version) { Fail 'APP_VERSION was not found in frontend\index.html.' }
Say "Commit: $head"
Say "Version in source: $version"
Say ''

Say '--- 2. Remove Dropbox conflict copies ---'
# git reset --hard leaves untracked files. A conflict copy of a .java test
# is compiled beside the original and Maven stops with "duplicate class".
# Windows PowerShell 5.1 reads a UTF-8 file without a BOM as the ANSI code page,
# so this script stays ASCII. The Russian conflict marker is built from char codes.
$ruConflict = -join @(
  [char]0x041A, [char]0x043E, [char]0x043D, [char]0x0444, [char]0x043B, [char]0x0438, [char]0x043A,
  [char]0x0442, [char]0x0443, [char]0x044E, [char]0x0449, [char]0x0430, [char]0x044F, ' ',
  [char]0x043A, [char]0x043E, [char]0x043F, [char]0x0438, [char]0x044F
)
$conflicts = @(Get-ChildItem -LiteralPath $script:RepoRoot -Recurse -File -Force -ErrorAction SilentlyContinue |
  Where-Object {
    $_.FullName -notmatch '[\\/]\.git[\\/]' -and
    ($_.Name.IndexOf($ruConflict, [StringComparison]::Ordinal) -ge 0 -or $_.Name -like '*conflicted copy*')
  })
foreach ($item in $conflicts) {
  Say ("Removing " + $item.FullName.Substring($script:RepoRoot.Length).TrimStart('\', '/'))
  Remove-Item -LiteralPath $item.FullName -Force
}
if ($conflicts.Count -eq 0) { Say 'No Dropbox conflict copies.' }
Say ''

Say '--- 3. Build images before stopping the running stack ---'
Say 'A failed build leaves the current containers in place.'
Say 'The first build after an update can take several minutes.'
Invoke-Compose @('build')
Say ''

Say '--- 4. Stop the previous stack ---'
Say 'If containers were started with docker-compose.host.yml, this stops them.'
Say 'Database volumes are not deleted.'
Stop-PortForward
$hostFile = Join-Path $script:RepoRoot 'docker-compose.host.yml'
if (Test-Path -LiteralPath $hostFile) {
  & docker compose @(Get-ComposeFileArgs) -f $hostFile down
  if ($LASTEXITCODE -ne 0) {
    Fail 'Could not stop the stack that was started with docker-compose.host.yml.'
  }
}
if ($ResetAdmin) {
  Invoke-Compose @('down', '-v')
} else {
  Invoke-Compose @('down')
}
Say ''

Say '--- 5. Start (port 8092 via the publish proxy, media 7893/7894) ---'
Invoke-Compose @('up', '-d')
Say ''
Invoke-Compose @('ps')
Say ''

Say "--- 6. Wait for http://127.0.0.1:8092/ (up to $ExpectedWaitMin min) ---"
$deadline = (Get-Date).AddMinutes($ExpectedWaitMin)
$served = $null
$misses = 0
$recreatedWeb = $false
$forwarded = $false
do {
  Start-Sleep -Seconds 4
  $page = Get-ServedPage
  if ($page -and $page -match "APP_VERSION='([^']+)'") {
    $served = $Matches[1]
    if ($served -eq $version) { break }
  }
  $misses++
  if ($forwarded -and -not (Test-PortForwardAlive)) {
    Say 'Port forwarder stopped. Starting it again.'
    Wait-ListenPortFree | Out-Null
    Start-PortForward | Out-Null
  }
  # curl exit 28 means the TCP connection stayed open and no HTTP response
  # arrived. If nginx inside the container already serves the page, publish
  # port 8092 again by recreating only the publish proxy.
  if (-not $recreatedWeb -and $misses -ge 3) {
    $inside = Get-ContainerPage
    if ($inside -and $inside -match "APP_VERSION='([^']+)'" -and $Matches[1] -eq $version) {
      Say 'The web container serves the page, but Windows received no HTTP response. Recreating the publish proxy.'
      & docker compose @(Get-ComposeFileArgs) up -d --force-recreate --no-deps publish
      if ($LASTEXITCODE -ne 0) {
        Fail 'Could not recreate the publish proxy.'
      }
      $recreatedWeb = $true
      $misses = 0
    }
  }
  # A separate publish container can hit the same hung host port 8092.
  # Spare port 28092 is a different Docker publish. If that port answers,
  # release 8092 and forward localhost:8092 to 28092 on Windows itself.
  if ($recreatedWeb -and -not $forwarded -and $misses -ge 3) {
    $spare = Get-SparePage
    if ($spare -and $spare -match "APP_VERSION='([^']+)'" -and $Matches[1] -eq $version) {
      Say 'Spare port 28092 serves the page. Forwarding localhost:8092 to 28092.'
      $forwardFile = Join-Path $script:RepoRoot 'docker-compose.windows-forward.yml'
      & docker compose @(Get-ComposeFileArgs) -f $forwardFile up -d --force-recreate --no-deps publish
      if ($LASTEXITCODE -ne 0) {
        Fail 'Could not move the publish proxy to spare port 28092.'
      }
      if (-not (Wait-ListenPortFree)) {
        Say 'Port 8092 is still busy after the publish proxy released it. The forwarder will keep retrying the bind.'
      }
      if (-not (Start-PortForward)) {
        Say 'Port forwarder did not stay up. The wait will start it again.'
      }
      $forwarded = $true
      $misses = 0
    } else {
      Say ("  spare port is not served yet, waiting... {0}" -f $script:SpareProbe)
    }
  }
  Say ("  version {0} is not served yet, waiting... {1}" -f $version, $script:PageProbe)
} while ((Get-Date) -lt $deadline)

if ($served -ne $version) {
  Say ''
  $inside = Get-ContainerPage
  $insideVersion = $null
  if ($inside -and $inside -match "APP_VERSION='([^']+)'") { $insideVersion = $Matches[1] }
  if ($insideVersion -eq $version) {
    Say "The web container serves version $version, but Windows could not read http://127.0.0.1:8092/ or http://localhost:8092/."
    Say ("Last curl exit: {0} from {1}" -f $script:CurlExit, $script:LastPageUrl)
    $spare = Get-SparePage
    if ($spare) {
      Say 'Spare port 28092 served the page, but localhost:8092 still did not.'
    } else {
      Say ("Spare port probe: {0}" -f $script:SpareProbe)
    }
    if ($forwarded) { Show-ForwardLog }
  } else {
    Say 'The web container did not serve the expected page either.'
  }
  Say 'Last log lines from web:'
  & docker compose @(Get-ComposeFileArgs) logs --tail 40 web publish
  Fail "The page did not serve version $version."
}

Say '--- 7. Wait for http://127.0.0.1:8092/api/health (up to 3 min) ---'
Say 'The page is static and opens before the Java API finishes starting.'
$healthDeadline = (Get-Date).AddMinutes(3)
$health = $null
do {
  $health = Invoke-CurlQuiet @('-4', '-fsS', '--noproxy', '*', '--max-time', '8', 'http://127.0.0.1:8092/api/health')
  if ($script:CurlExit -ne 0 -or -not $health) {
    $health = Invoke-CurlQuiet @('-4', '-fsS', '--noproxy', '*', '--max-time', '8', 'http://localhost:8092/api/health')
  }
  if ($script:CurlExit -eq 0 -and $health) { break }
  $health = $null
  Say '  API is still starting, waiting...'
  Start-Sleep -Seconds 4
} while ((Get-Date) -lt $healthDeadline)

if (-not $health) {
  Say ''
  Say 'Last log lines from api:'
  & docker compose @(Get-ComposeFileArgs) logs --tail 40 api
  Fail 'The page is already the new version and the stack was left running, but /api/health did not answer within 3 minutes. See: docker compose logs api'
}

$apply = Get-EnvValue (Join-Path $script:RepoRoot '.env') 'APP_ADMIN_PASSWORD_APPLY'
if ($apply -eq '1') {
  Say '--- 8. Apply admin password from .env ---'
  $resetScript = Join-Path $script:RepoRoot 'scripts\reset_admin_password.ps1'
  if (-not (Test-Path -LiteralPath $resetScript)) {
    Fail 'scripts\reset_admin_password.ps1 is missing.'
  }
  & $resetScript
  if ($LASTEXITCODE -ne 0) {
    Fail 'Could not apply the admin password from .env.'
  }
}

Say ''
Say '=== Done ==='
Say "Open:     http://127.0.0.1:8092/"
Say "Version:  $served"
Say "Health:   $health"
Say "Login:    admin / $script:AdminPassword"
Say ''
Say 'In the browser press Ctrl+F5 so the old page is not taken from cache.'
Say "The footer must show v$version."
Say 'If login still fails (old DB volume), run the same script with -ResetAdmin.'
Say 'http://localhost:8092/ is the same site. Do not add docker-compose.host.yml on Windows.'
