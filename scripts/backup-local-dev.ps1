param(
    [string]$BackupRoot = "",
    [string]$DatabaseUrl = "",
    [string]$UploadDir = ""
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot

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
        throw "Only sqlite:/// database URLs can be backed up by this script: $Url"
    }

    $path = $Url.Substring("sqlite:///".Length)
    return Resolve-ProjectPath $path
}

Import-DotEnv -Path (Join-Path $ProjectRoot ".env")

if (-not $BackupRoot) {
    $BackupRoot = if ($env:PHOTOFLOW_BACKUP_DIR) { $env:PHOTOFLOW_BACKUP_DIR } else { "backups" }
}
if (-not $DatabaseUrl) {
    $DatabaseUrl = if ($env:DATABASE_URL) { $env:DATABASE_URL } else { "sqlite:///./photoflow.db" }
}
if (-not $UploadDir) {
    $UploadDir = if ($env:UPLOAD_DIR) { $env:UPLOAD_DIR } else { "uploads" }
}

$BackupRootPath = Resolve-ProjectPath $BackupRoot
$DatabasePath = Convert-SqliteUrlToPath $DatabaseUrl
$UploadPath = Resolve-ProjectPath $UploadDir
$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$BackupPath = Join-Path $BackupRootPath "photoflow-$Timestamp"

New-Item -ItemType Directory -Path $BackupPath -Force | Out-Null

Write-Host "PhotoFlow local backup"
Write-Host "Backup:  $BackupPath"
Write-Host "Database: $DatabasePath"
Write-Host "Uploads:  $UploadPath"
Write-Host ""

if (Test-Path $DatabasePath) {
    Copy-Item -LiteralPath $DatabasePath -Destination (Join-Path $BackupPath "photoflow.db") -Force
    Write-Host "Copied database."
} else {
    Write-Host "Database not found; skipped."
}

if (Test-Path $UploadPath) {
    Copy-Item -LiteralPath $UploadPath -Destination (Join-Path $BackupPath "uploads") -Recurse -Force
    Write-Host "Copied uploads."
} else {
    Write-Host "Uploads directory not found; skipped."
}

Write-Host ""
Write-Host "Backup complete."
