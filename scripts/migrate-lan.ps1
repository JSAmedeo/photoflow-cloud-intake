param(
    [string]$ExpectedLanIp = "192.168.20.40",
    [switch]$SkipBackupReminder
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

function Import-DotEnv {
    param([string]$Path)

    if (-not (Test-Path $Path)) {
        return
    }

    Get-Content -Path $Path | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) {
            return
        }

        $name, $value = $line.Split("=", 2)
        $name = $name.Trim()
        $value = $value.Trim().Trim('"').Trim("'")
        if ($name -and -not [Environment]::GetEnvironmentVariable($name, "Process")) {
            [Environment]::SetEnvironmentVariable($name, $value, "Process")
        }
    }
}

function Resolve-ProjectPath {
    param([string]$Path)

    if ([System.IO.Path]::IsPathRooted($Path)) {
        return $Path
    }

    return Join-Path $ProjectRoot $Path
}

function Convert-SqliteUrlToPath {
    param([string]$Url)

    if ($Url -notlike "sqlite:///*") {
        return ""
    }

    return Resolve-ProjectPath $Url.Substring("sqlite:///".Length)
}

function Get-LanIpCandidates {
    try {
        @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object {
                $_.IPAddress -notlike "127.*" -and
                $_.IPAddress -notlike "169.254.*" -and
                $_.PrefixOrigin -ne "WellKnown"
            } |
            Select-Object -ExpandProperty IPAddress)
    } catch {
        @()
    }
}

Push-Location $ProjectRoot
try {
    Import-DotEnv -Path (Join-Path $ProjectRoot ".env")

    $DatabaseUrl = if ($env:DATABASE_URL) { $env:DATABASE_URL } else { "sqlite:///./photoflow.db" }
    $DatabasePath = Convert-SqliteUrlToPath $DatabaseUrl
    $LanIps = @(Get-LanIpCandidates)
    $HostMatches = $LanIps -contains $ExpectedLanIp

    Write-Host "PhotoFlow LAN Migration"
    Write-Host ""
    Write-Host "Host check: $(if ($HostMatches) { $ExpectedLanIp } else { 'WARNING expected LAN IP not detected' })"
    if (-not $HostMatches -and $LanIps.Count -gt 0) {
        Write-Host "Detected IPs: $($LanIps -join ', ')"
    }
    Write-Host "Database: $DatabaseUrl"
    if ($DatabasePath) {
        Write-Host "Database path: $DatabasePath"
        if (-not (Test-Path $DatabasePath)) {
            throw "Database file does not exist. Refusing to migrate missing database: $DatabasePath"
        }
    } else {
        Write-Host "Database path: non-SQLite or not file-based"
    }
    Write-Host "Backup recommended: $(if ($SkipBackupReminder) { 'skipped by parameter' } else { 'yes - run scripts\backup-local-dev.ps1 first' })"
    Write-Host ""

    if (-not (Test-Path $PythonExe)) {
        throw "Virtualenv python was not found: $PythonExe"
    }

    Write-Host "Current revision:"
    & $PythonExe -m alembic current
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host ""
    Write-Host "Applying migrations..."
    & $PythonExe -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host ""
    Write-Host "Final revision:"
    & $PythonExe -m alembic current
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host ""
    Write-Host "Result: PASS"
} finally {
    Pop-Location
}
