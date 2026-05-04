param(
    [int]$OlderThanDays = 14,
    [string]$UploadDir = "",
    [switch]$Execute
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

if ($OlderThanDays -lt 1) {
    throw "OlderThanDays must be at least 1."
}

Import-DotEnv -Path (Join-Path $ProjectRoot ".env")

if (-not $UploadDir) {
    $UploadDir = if ($env:UPLOAD_DIR) { $env:UPLOAD_DIR } else { "uploads" }
}

$UploadPath = Resolve-ProjectPath $UploadDir
$Cutoff = (Get-Date).AddDays(-$OlderThanDays)

Write-Host "PhotoFlow Local Test Data Cleanup"
Write-Host ""
Write-Host "Mode: $(if ($Execute) { 'EXECUTE' } else { 'DRY RUN' })"
Write-Host "Upload Dir: $UploadPath"
Write-Host "Older Than: $OlderThanDays days"
Write-Host "Cutoff: $Cutoff"
Write-Host ""
Write-Host "Database cleanup: skipped. This script currently removes old upload files only."
Write-Host ""

if (-not (Test-Path $UploadPath)) {
    Write-Host "Upload directory not found. Nothing to clean."
    Write-Host ""
    Write-Host "Result: PASS"
    exit 0
}

$OldFiles = @(Get-ChildItem -LiteralPath $UploadPath -Recurse -File |
    Where-Object { $_.LastWriteTime -lt $Cutoff -and $_.Name -ne ".gitkeep" })

if ($OldFiles.Count -eq 0) {
    Write-Host "No old upload files matched."
    Write-Host ""
    Write-Host "Result: PASS"
    exit 0
}

Write-Host "Matched upload files: $($OldFiles.Count)"
$OldFiles | Select-Object -First 20 | ForEach-Object {
    Write-Host " - $($_.FullName)"
}
if ($OldFiles.Count -gt 20) {
    Write-Host " - ... $($OldFiles.Count - 20) more"
}
Write-Host ""

if (-not $Execute) {
    Write-Host "Dry run only. Re-run with -Execute to delete matched files."
    Write-Host "Result: PASS"
    exit 0
}

foreach ($File in $OldFiles) {
    Remove-Item -LiteralPath $File.FullName -Force
}

Get-ChildItem -LiteralPath $UploadPath -Recurse -Directory |
    Sort-Object FullName -Descending |
    Where-Object { -not (Get-ChildItem -LiteralPath $_.FullName -Force | Select-Object -First 1) } |
    ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force }

Write-Host "Deleted upload files: $($OldFiles.Count)"
Write-Host "Result: PASS"
