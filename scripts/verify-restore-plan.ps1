param(
    [string]$BackupPath = "",
    [string]$BackupRoot = ""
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

Import-DotEnv -Path (Join-Path $ProjectRoot ".env")

if (-not $BackupRoot) {
    $BackupRoot = if ($env:PHOTOFLOW_BACKUP_DIR) { $env:PHOTOFLOW_BACKUP_DIR } else { "backups" }
}

if (-not $BackupPath) {
    $BackupRootPath = Resolve-ProjectPath $BackupRoot
    if (-not (Test-Path $BackupRootPath)) {
        throw "Backup root was not found: $BackupRootPath"
    }
    $LatestBackup = Get-ChildItem -LiteralPath $BackupRootPath -Directory |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $LatestBackup) {
        throw "No backup folders found in: $BackupRootPath"
    }
    $BackupPath = $LatestBackup.FullName
} else {
    $BackupPath = Resolve-ProjectPath $BackupPath
}

$DatabaseBackup = Join-Path $BackupPath "photoflow.db"
$UploadsBackup = Join-Path $BackupPath "uploads"
$ValidationRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("photoflow-restore-check-" + (Get-Date -Format "yyyyMMddHHmmss"))
$ValidationDb = Join-Path $ValidationRoot "photoflow.db"

Write-Host "PhotoFlow Restore Verification"
Write-Host ""
Write-Host "Backup path: $BackupPath"

if (-not (Test-Path $DatabaseBackup)) {
    throw "Database backup was not found: $DatabaseBackup"
}
if (-not (Test-Path $UploadsBackup)) {
    throw "Uploads backup folder was not found: $UploadsBackup"
}
if (-not (Test-Path $PythonExe)) {
    throw "Virtualenv python was not found: $PythonExe"
}

New-Item -ItemType Directory -Path $ValidationRoot -Force | Out-Null
Copy-Item -LiteralPath $DatabaseBackup -Destination $ValidationDb -Force

$QueryScript = @"
import sqlite3
import sys

db_path = sys.argv[1]
connection = sqlite3.connect(db_path)
try:
    cursor = connection.cursor()
    for table in ["venues", "devices", "sessions", "photos"]:
        cursor.execute(f"select count(*) from {table}")
        print(f"{table}:{cursor.fetchone()[0]}")
finally:
    connection.close()
"@

$Counts = $QueryScript | & $PythonExe - $ValidationDb
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$UploadFile = Get-ChildItem -LiteralPath $UploadsBackup -Recurse -File -ErrorAction SilentlyContinue |
    Select-Object -First 1

Write-Host "Database copy opened: OK"
foreach ($line in $Counts) {
    $name, $value = $line.Split(":", 2)
    Write-Host "$($name.Substring(0,1).ToUpper())$($name.Substring(1)): $value"
}
Write-Host "Uploads present: $(if ($UploadFile) { 'OK' } else { 'EMPTY' })"
Write-Host ""
Write-Host "Result: PASS"
