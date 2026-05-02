param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DatabasePath = Join-Path $ProjectRoot "photoflow.db"
$UploadsPath = Join-Path $ProjectRoot "uploads"

if (-not $Force) {
    Write-Host "This will delete the local SQLite database and uploaded test files."
    Write-Host "Database: $DatabasePath"
    Write-Host "Uploads:  $UploadsPath"
    $confirmation = Read-Host "Type RESET to continue"
    if ($confirmation -ne "RESET") {
        Write-Host "Reset cancelled."
        exit 0
    }
}

if (Test-Path $DatabasePath) {
    Remove-Item -LiteralPath $DatabasePath -Force
    Write-Host "Removed photoflow.db"
}

if (Test-Path $UploadsPath) {
    Get-ChildItem -LiteralPath $UploadsPath -Force |
        Where-Object { $_.Name -ne ".gitkeep" } |
        Remove-Item -Recurse -Force
    Write-Host "Cleared uploads directory"
}

Write-Host "Local dev reset complete. Restart the API to recreate tables and the default venue."
