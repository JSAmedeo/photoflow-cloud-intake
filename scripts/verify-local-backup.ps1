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
        throw "Only sqlite:/// database URLs are supported by this verification script: $Url"
    }

    return Resolve-ProjectPath $Url.Substring("sqlite:///".Length)
}

function Format-Age {
    param([TimeSpan]$Age)

    if ($Age.TotalDays -ge 1) {
        return "$([math]::Floor($Age.TotalDays)) days"
    }
    if ($Age.TotalHours -ge 1) {
        return "$([math]::Floor($Age.TotalHours)) hours"
    }
    return "$([math]::Floor($Age.TotalMinutes)) minutes"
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
$LatestBackup = $null
if (Test-Path $BackupRootPath) {
    $LatestBackup = Get-ChildItem -LiteralPath $BackupRootPath -Directory |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
}

$DatabaseOk = Test-Path $DatabasePath
$UploadOk = Test-Path $UploadPath
$BackupRootOk = Test-Path $BackupRootPath
$LatestBackupOk = $null -ne $LatestBackup
$BackupDatabaseOk = $false
$BackupUploadsOk = $false
$BackupAge = "n/a"

if ($LatestBackupOk) {
    $BackupDatabaseOk = Test-Path (Join-Path $LatestBackup.FullName "photoflow.db")
    $BackupUploadsOk = (Test-Path (Join-Path $LatestBackup.FullName "uploads")) -or
        ($null -ne (Get-ChildItem -LiteralPath $LatestBackup.FullName -File -Filter "*upload*" -ErrorAction SilentlyContinue | Select-Object -First 1))
    $BackupAge = Format-Age ((Get-Date) - $LatestBackup.LastWriteTime)
}

$Pass = $DatabaseOk -and $UploadOk -and $BackupRootOk -and $LatestBackupOk -and $BackupDatabaseOk -and $BackupUploadsOk

Write-Host "PhotoFlow Local Backup Verification"
Write-Host ""
Write-Host "Database file: $(if ($DatabaseOk) { 'OK' } else { 'MISSING' })"
Write-Host "Upload directory: $(if ($UploadOk) { 'OK' } else { 'MISSING' })"
Write-Host "Backup destination: $(if ($BackupRootOk) { 'OK' } else { 'MISSING' })"
Write-Host "Latest backup: $(if ($LatestBackupOk) { $LatestBackup.FullName } else { 'MISSING' })"
Write-Host "Backup age: $BackupAge"
Write-Host "Database in backup: $(if ($BackupDatabaseOk) { 'OK' } else { 'MISSING' })"
Write-Host "Uploads in backup: $(if ($BackupUploadsOk) { 'OK' } else { 'MISSING' })"
Write-Host ""
Write-Host "Result: $(if ($Pass) { 'PASS' } else { 'FAIL' })"

if (-not $Pass) {
    exit 1
}
