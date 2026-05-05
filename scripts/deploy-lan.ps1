param(
    [string]$Branch = "main",
    [switch]$RunTests,
    [switch]$RunMigrations,
    [switch]$Restart,
    [string]$BaseUrl = "http://192.168.20.40:8000/api/v1",
    [string]$ApiKey = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

function Invoke-Step {
    param(
        [string]$Label,
        [scriptblock]$Command
    )

    Write-Host ""
    Write-Host $Label
    & $Command
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

Push-Location $ProjectRoot
try {
    Write-Host "PhotoFlow LAN Deploy"
    Write-Host ""
    Write-Host "Branch before: $(git branch --show-current)"
    Write-Host "Commit before: $(git rev-parse --short HEAD)"

    Invoke-Step "Fetching origin..." { git fetch origin }
    Invoke-Step "Checking out $Branch..." { git checkout $Branch }
    Invoke-Step "Pulling latest $Branch..." { git pull --ff-only origin $Branch }

    if (-not (Test-Path $PythonExe)) {
        Invoke-Step "Creating virtual environment..." { python -m venv ".venv" }
    }

    Invoke-Step "Installing requirements..." { & $PythonExe -m pip install -r requirements.txt }

    if ($RunMigrations) {
        Invoke-Step "Running migrations..." { & (Join-Path $PSScriptRoot "migrate-lan.ps1") -SkipBackupReminder }
    } else {
        Write-Host ""
        Write-Host "Migrations skipped. Run scripts\migrate-lan.ps1 before restart when schema changes are included."
    }

    if ($RunTests) {
        Invoke-Step "Running tests..." { & $PythonExe -m pytest -q }
    }

    Write-Host ""
    Write-Host "Final branch: $(git branch --show-current)"
    Write-Host "Final commit: $(git rev-parse --short HEAD)"
    Write-Host "Health URL: $BaseUrl/health"
    Write-Host "Status URL: $BaseUrl/status"
    Write-Host "Admin URL: $($BaseUrl -replace '/api/v1$','')/admin"

    if ($ApiKey) {
        Write-Host "API key: configured"
    } else {
        Write-Host "API key: not supplied to deploy script"
    }

    if ($Restart) {
        Write-Host ""
        Write-Host "Restart requested."
        Write-Host "Manual restart command:"
        Write-Host ".\start-lan.ps1 -LanIp `"192.168.20.40`""
        Write-Host "Automatic process restart is intentionally not implemented in Phase 5."
    } else {
        Write-Host ""
        Write-Host "Restart skipped. Restart manually with:"
        Write-Host ".\start-lan.ps1 -LanIp `"192.168.20.40`""
    }

    Write-Host ""
    Write-Host "Result: PASS"
} finally {
    Pop-Location
}
