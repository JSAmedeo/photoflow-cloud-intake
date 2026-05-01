$ErrorActionPreference = "Stop"

$VenvPath = ".venv"
$PythonExe = Join-Path $VenvPath "Scripts\python.exe"
$ActivateScript = Join-Path $VenvPath "Scripts\Activate.ps1"

if (-not (Test-Path $PythonExe)) {
    Write-Host "Creating virtual environment..."
    python -m venv $VenvPath
}

Write-Host "Activating virtual environment..."
. $ActivateScript

Write-Host "Installing dependencies..."
python -m pip install --upgrade pip
pip install -r requirements.txt

$HostAddress = if ($env:API_HOST) { $env:API_HOST } else { "127.0.0.1" }
$Port = if ($env:API_PORT) { $env:API_PORT } else { "8000" }

Write-Host "Starting PhotoFlow Cloud Intake API..."
uvicorn app.main:app --host $HostAddress --port $Port --reload
