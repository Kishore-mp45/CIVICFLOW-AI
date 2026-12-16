<#
.SYNOPSIS
  One-time local database setup for CivicFlow AI on Windows. Run as Administrator.

.DESCRIPTION
  Use this when you do not know (or cannot use) the PostgreSQL "postgres" password.
  It will:
    1. Briefly allow password-free sign-in from THIS computer only, so it can get in.
    2. Create the "civicflow" login role, the "civicflow" and "civicflow_test" databases,
       and enable PostGIS in both.
    3. Set a NEW random password for the "postgres" administrator.
    4. Put the original sign-in rules back (even if something above fails), and check that
       passwords are required again.
    5. Write a .env file in the repository root with the new passwords. It is ignored by
       Git. Passwords are never printed on screen.

  It never overwrites an existing .env: it writes .env.new instead.

.EXAMPLE
  Open PowerShell with "Run as administrator", then:
    powershell -ExecutionPolicy Bypass -File "C:\CIVICFLOW-AI\scripts\windows\setup-database.ps1"
#>
param(
  [string]$PgVersion = '18',
  [string]$PgRoot = "C:\Program Files\PostgreSQL\$PgVersion"
)
$ErrorActionPreference = 'Stop'

# --- must be an administrator --------------------------------------------------------------
$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host "This script must run as Administrator." -ForegroundColor Red
  Write-Host "Right-click PowerShell, choose 'Run as administrator', then run this again."
  exit 1
}

$bin = Join-Path $PgRoot 'bin'
$data = Join-Path $PgRoot 'data'
$hba = Join-Path $data 'pg_hba.conf'
$backup = Join-Path $data 'pg_hba.conf.civicflow-backup'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$template = Join-Path $repoRoot '.env.example'
$serviceName = "postgresql-x64-$PgVersion"

foreach ($path in @($bin, $hba, $template)) {
  if (-not (Test-Path $path)) { Write-Host "Not found: $path" -ForegroundColor Red; exit 1 }
}
$service = Get-Service $serviceName -ErrorAction SilentlyContinue
if (-not $service -or $service.Status -ne 'Running') {
  Write-Host "The PostgreSQL service '$serviceName' is not running. Start it and try again." -ForegroundColor Red
  exit 1
}

# --- helpers --------------------------------------------------------------------------------
function New-Secret([int]$Length) {
  $chars = 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  $bytes = New-Object byte[] $Length
  [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

function Invoke-Psql([string]$Database, [string]$Sql, [string]$User = 'postgres', [string]$Password = $null) {
  if ($Password) { $env:PGPASSWORD = $Password } else { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
  $ErrorActionPreference = 'Continue'
  $output = & (Join-Path $bin 'psql.exe') -h 127.0.0.1 -U $User -d $Database -w -v ON_ERROR_STOP=1 -tA -c $Sql 2>&1
  $code = $LASTEXITCODE
  $ErrorActionPreference = 'Stop'
  Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
  [pscustomobject]@{ Code = $code; Output = ($output | Out-String).Trim() }
}

function Test-PostgresUp {
  & (Join-Path $bin 'pg_isready.exe') -h 127.0.0.1 -q
  return ($LASTEXITCODE -eq 0)
}

function Update-PostgresConfig {
  # A reload is enough. If PostgreSQL does not accept it, restart the service instead.
  & (Join-Path $bin 'pg_ctl.exe') reload -D $data 2>$null | Out-Null
  if ($LASTEXITCODE -ne 0) {
    Write-Host "  (reload not accepted, restarting the PostgreSQL service instead)"
    Restart-Service $serviceName -Force
    $deadline = (Get-Date).AddSeconds(60)
    while (-not (Test-PostgresUp) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 1 }
  }
  Start-Sleep -Seconds 2
}

$postgresPassword = New-Secret 24
$appPassword = New-Secret 24
$jwtBytes = New-Object byte[] 48
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($jwtBytes)
$jwtSecret = [Convert]::ToBase64String($jwtBytes).Replace('+', '-').Replace('/', '_').TrimEnd('=')

# --- 1 to 4: open, create, always restore --------------------------------------------------
$original = [IO.File]::ReadAllText($hba)
[IO.File]::WriteAllText($backup, $original)
$failure = $null
Write-Host "Setting up the CivicFlow AI database..."
try {
  $open = [regex]::Replace($original, '(?m)^(host\s+all\s+all\s+(?:127\.0\.0\.1/32|::1/128)\s+)scram-sha-256', '${1}trust')
  if ($open -eq $original) { throw "Did not find the expected sign-in rules in pg_hba.conf, so nothing was changed." }
  [IO.File]::WriteAllText($hba, $open)
  Update-PostgresConfig

  $probe = Invoke-Psql 'postgres' 'select 1'
  if ($probe.Code -ne 0) { throw "Could not connect: $($probe.Output)" }

  $role = Invoke-Psql 'postgres' "DO `$`$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'civicflow') THEN CREATE ROLE civicflow LOGIN PASSWORD '$appPassword'; ELSE ALTER ROLE civicflow LOGIN PASSWORD '$appPassword'; END IF; END `$`$;"
  if ($role.Code -ne 0) { throw "Creating the civicflow role failed: $($role.Output)" }
  Write-Host "  role 'civicflow' ready"

  foreach ($db in 'civicflow', 'civicflow_test') {
    $exists = (Invoke-Psql 'postgres' "SELECT 1 FROM pg_database WHERE datname = '$db'").Output
    if ($exists -ne '1') {
      $created = Invoke-Psql 'postgres' "CREATE DATABASE $db OWNER civicflow"
      if ($created.Code -ne 0) { throw "Creating database $db failed: $($created.Output)" }
    }
    $ext = Invoke-Psql $db 'CREATE EXTENSION IF NOT EXISTS postgis'
    if ($ext.Code -ne 0) { throw "Enabling PostGIS in $db failed: $($ext.Output)" }
    Write-Host "  database '$db' ready, PostGIS enabled"
  }

  $admin = Invoke-Psql 'postgres' "ALTER ROLE postgres PASSWORD '$postgresPassword'"
  if ($admin.Code -ne 0) { throw "Setting the postgres password failed: $($admin.Output)" }
  Write-Host "  new 'postgres' password set"
}
catch { $failure = $_.Exception.Message }
finally {
  [IO.File]::WriteAllText($hba, $original)
  Update-PostgresConfig
  $restored = ([IO.File]::ReadAllText($hba) -eq $original)
  Write-Host "Original sign-in rules restored: $restored"
  if ($restored) { Remove-Item $backup -Force -ErrorAction SilentlyContinue }
  else { Write-Host "WARNING: copy $backup over $hba by hand, then restart the PostgreSQL service." -ForegroundColor Red }
}
if ($failure) {
  Write-Host "`nSetup failed: $failure" -ForegroundColor Red
  Write-Host "Nothing was written to .env. Your PostgreSQL sign-in rules were put back as they were."
  exit 1
}

# --- verify ---------------------------------------------------------------------------------
Write-Host "`nChecking..."
$noPassword = Invoke-Psql 'postgres' 'select 1'
$adminOk = Invoke-Psql 'postgres' 'select 1' 'postgres' $postgresPassword
$appOk = Invoke-Psql 'civicflow' 'select postgis_version()' 'civicflow' $appPassword
$testOk = Invoke-Psql 'civicflow_test' 'select postgis_version()' 'civicflow' $appPassword
$checks = [ordered]@{
  'a password is required again'               = ($noPassword.Code -ne 0)
  "'postgres' signs in with its new password"  = ($adminOk.Code -eq 0)
  "'civicflow' signs in to civicflow + PostGIS" = ($appOk.Code -eq 0)
  "'civicflow' signs in to civicflow_test + PostGIS" = ($testOk.Code -eq 0)
}
$checks.GetEnumerator() | ForEach-Object { Write-Host ("  {0,-5} {1}" -f $(if ($_.Value) { 'OK' } else { 'FAIL' }), $_.Key) }
if ($checks.Values -contains $false) {
  Write-Host "`nSomething did not check out, so .env was not written. Send me this output." -ForegroundColor Red
  exit 1
}

# --- write .env (never overwrite one that exists) -------------------------------------------
$text = [IO.File]::ReadAllText($template)
$text = $text -replace 'postgresql\+psycopg://civicflow:change-me@localhost:5432/civicflow_test', "postgresql+psycopg://civicflow:$appPassword@localhost:5432/civicflow_test"
$text = $text -replace 'postgresql\+psycopg://civicflow:change-me@localhost:5432/civicflow(?!_)', "postgresql+psycopg://civicflow:$appPassword@localhost:5432/civicflow"
$text = $text -replace 'JWT_SECRET=replace-with-a-long-random-value-from-the-command-above', "JWT_SECRET=$jwtSecret"
$text += "`n# --- Local database administrator ---`n# Saved here once because it was reset. Copy it to a password manager, then delete this line.`nPOSTGRES_ADMIN_PASSWORD=$postgresPassword`n"
$target = Join-Path $repoRoot '.env'
if (Test-Path $target) { $target = Join-Path $repoRoot '.env.new' }
[IO.File]::WriteAllText($target, $text, (New-Object Text.UTF8Encoding($false)))

Write-Host "`nDone." -ForegroundColor Green
Write-Host "Passwords are in: $target  (Git ignores it; they were not printed here)"
if ((Split-Path $target -Leaf) -eq '.env.new') {
  Write-Host "A .env already existed, so it was left alone. Copy the values you need from .env.new."
}
Write-Host "Next, in the 'backend' folder:  uv run python scripts/check_database.py"
