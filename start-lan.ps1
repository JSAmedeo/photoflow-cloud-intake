$ErrorActionPreference = "Stop"

$VenvPath = ".venv"
$PythonExe = Join-Path $VenvPath "Scripts\python.exe"
$ActivateScript = Join-Path $VenvPath "Scripts\Activate.ps1"
$LanIp = "192.168.1.144"
$Port = if ($env:API_PORT) { $env:API_PORT } else { "8000" }

if (-not (Test-Path $PythonExe)) {
    Write-Host "Creating virtual environment..."
    python -m venv $VenvPath
}

Write-Host "Activating virtual environment..."
. $ActivateScript

Write-Host "Installing dependencies..."
python -m pip install --upgrade pip
pip install -r requirements.txt

Write-Host ""
Write-Host "Starting PhotoFlow Cloud Intake for LAN testing..."
Write-Host "Local docs:   http://127.0.0.1:$Port/docs"
Write-Host "Phone docs:   http://$LanIp`:$Port/docs"
Write-Host "Phone API:    http://$LanIp`:$Port/api/v1"
Write-Host ""
Write-Host "If the Android device cannot connect, allow Python/Uvicorn through Windows Firewall."
Write-Host ""

uvicorn app.main:app --host 0.0.0.0 --port $Port --reload
