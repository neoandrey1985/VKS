# Set the VKS admin password hash from APP_ADMIN_PASSWORD in .env.
# Does not delete the database. ASCII-only for Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'

function Fail([string]$Message) {
  Write-Host "ERROR: $Message" -ForegroundColor Red
  exit 1
}

function Find-Repo {
  $candidates = @()
  if ($env:VKS_ROOT) { $candidates += $env:VKS_ROOT }
  if ($env:USERPROFILE) { $candidates += (Join-Path $env:USERPROFILE 'Dropbox\VKS') }
  foreach ($path in $candidates) {
    if (-not $path) { continue }
    $compose = Join-Path $path 'docker-compose.yml'
    $envPath = Join-Path $path '.env'
    if ((Test-Path -LiteralPath $compose) -and (Test-Path -LiteralPath $envPath)) {
      return (Resolve-Path -LiteralPath $path).Path
    }
  }
  Fail 'Clone not found. Expected Dropbox\VKS with docker-compose.yml and .env.'
}

function Get-EnvValue([string]$EnvPath, [string]$Key) {
  $raw = Get-Content -LiteralPath $EnvPath -Raw -Encoding UTF8
  foreach ($line in ($raw -split "`r?`n")) {
    if ($line -match ('^\s*' + [regex]::Escape($Key) + '\s*=\s*(.*)$')) {
      return $Matches[1].Trim().Trim('"').Trim("'")
    }
  }
  return $null
}

$repo = Find-Repo
$envPath = Join-Path $repo '.env'
$password = Get-EnvValue $envPath 'APP_ADMIN_PASSWORD'
if (-not $password) { Fail 'APP_ADMIN_PASSWORD is empty in .env.' }

Add-Type -TypeDefinition @'
using System;
using System.Reflection;
using System.Security.Cryptography;

public static class VksAdminHash {
  public static string Hash(string password) {
    var salt = new byte[16];
    using (var rng = RandomNumberGenerator.Create()) { rng.GetBytes(salt); }
    byte[] key = Pbkdf2Sha256(password, salt, 120000, 32);
    return "pbkdf2$120000$" + Convert.ToBase64String(salt) + "$" + Convert.ToBase64String(key);
  }

  static byte[] Pbkdf2Sha256(string password, byte[] salt, int iterations, int length) {
    var modern = typeof(Rfc2898DeriveBytes).GetMethod("Pbkdf2", new Type[] {
      typeof(string), typeof(byte[]), typeof(int), typeof(HashAlgorithmName), typeof(int)
    });
    if (modern != null) {
      return (byte[])modern.Invoke(null, new object[] { password, salt, iterations, HashAlgorithmName.SHA256, length });
    }
    var ctor = typeof(Rfc2898DeriveBytes).GetConstructor(new Type[] {
      typeof(string), typeof(byte[]), typeof(int), typeof(HashAlgorithmName)
    });
    if (ctor == null) throw new InvalidOperationException("PBKDF2 SHA256 is unavailable");
    var derive = (Rfc2898DeriveBytes)ctor.Invoke(new object[] { password, salt, iterations, HashAlgorithmName.SHA256 });
    try { return derive.GetBytes(length); }
    finally { derive.Dispose(); }
  }
}
'@

$hash = [VksAdminHash]::Hash($password)
if ($hash -notmatch '^pbkdf2\$120000\$[A-Za-z0-9+/=]+\$[A-Za-z0-9+/=]+$') {
  Fail 'Password hash has an unexpected format.'
}

$sql = "UPDATE app_users SET pass_hash = '$hash' WHERE username = 'admin'; DELETE FROM app_sessions WHERE username = 'admin';"
& docker exec vks-db-1 psql -U vks -d vks -v ON_ERROR_STOP=1 -c $sql
if ($LASTEXITCODE -ne 0) { Fail 'Could not update the admin password in the database.' }

$check = & docker exec vks-db-1 psql -U vks -d vks -t -A -c "SELECT COUNT(*) FROM app_users WHERE username = 'admin';"
if ($LASTEXITCODE -ne 0 -or ([string]$check).Trim() -ne '1') {
  Fail 'The admin user was not found after the password update.'
}

$raw = Get-Content -LiteralPath $envPath -Raw -Encoding UTF8
$kept = @()
foreach ($line in ($raw -split "`r?`n")) {
  if ($line -match '^\s*APP_ADMIN_PASSWORD_APPLY\s*=') { continue }
  $kept += $line
}
$newRaw = ($kept -join "`r`n").TrimEnd() + "`r`n"
$tmp = Join-Path $env:TEMP ('vks-admin-' + [guid]::NewGuid().ToString('N') + '.tmp')
[System.IO.File]::WriteAllText($tmp, $newRaw, [System.Text.UTF8Encoding]::new($false))
Copy-Item -LiteralPath $tmp -Destination $envPath -Force
Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue

Write-Host 'Admin password updated. Sign in as admin with the password from APP_ADMIN_PASSWORD in .env.'
exit 0
