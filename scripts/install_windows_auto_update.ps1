# One-time: register a Windows Scheduled Task that keeps the Dropbox VKS
# clone and Docker stack on origin/main (http://localhost:8092).
#
#   powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Dropbox\VKS\scripts\install_windows_auto_update.ps1"
#
# No admin required for a current-user Interactive task. After this, Cloud Agent
# releases do not need a manual rebuild on the PC: the task runs update_windows.ps1
# at logon and every 30 minutes when Docker is up.
# ASCII-only for Windows PowerShell 5.1.
param(
  [string]$TaskName = 'VKS-AutoUpdate-8092',
  [int]$EveryMinutes = 30
)

$ErrorActionPreference = 'Stop'
$ScriptDir = $PSScriptRoot
$Update = Join-Path $ScriptDir 'update_windows.ps1'
if (-not (Test-Path -LiteralPath $Update)) {
  throw "update_windows.ps1 not found next to this script: $Update"
}

$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arg = "-NoProfile -ExecutionPolicy Bypass -File `"$Update`""
# Full DOMAIN\user — bare USERNAME often causes Access Denied on Register-ScheduledTask.
$UserId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name

$action = New-ScheduledTaskAction -Execute $ps -Argument $arg
# Task Scheduler rejects TimeSpan.MaxValue (P99999999D...). Use ~10 years.
$repeatFor = New-TimeSpan -Days 3650
# -User on AtLogOn keeps the task in the current user's scope (no elevation).
$triggers = @(
  (New-ScheduledTaskTrigger -AtLogOn -User $UserId),
  (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes $EveryMinutes) -RepetitionDuration $repeatFor)
)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $UserId -LogonType Interactive -RunLevel Limited

$taskOk = $false
try {
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
  Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
  $taskOk = $true
  Write-Host "Registered Scheduled Task: $TaskName (user $UserId)"
  Write-Host "Runs: at logon + every $EveryMinutes min"
  Write-Host "Script: $Update"
} catch {
  Write-Host "WARN: could not register Scheduled Task ($($_.Exception.Message))"
  Write-Host "Open PowerShell as Administrator and re-run this script once, or run update_windows.ps1 manually."
}

Write-Host "Starting first update now..."
& $ps -NoProfile -ExecutionPolicy Bypass -File $Update
if ($taskOk) {
  Write-Host "Done. Open http://localhost:8092 and check APP_VERSION in the sidebar."
} else {
  Write-Host "Update finished, but auto-task was not installed. Open http://localhost:8092 and check APP_VERSION."
}
