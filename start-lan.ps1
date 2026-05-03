param(
    [string]$LanIp = "",
    [string]$Port = ""
)

$ErrorActionPreference = "Stop"

$VenvPath = ".venv"
$PythonExe = Join-Path $VenvPath "Scripts\python.exe"
$ActivateScript = Join-Path $VenvPath "Scripts\Activate.ps1"

function Import-DotEnv {
    param([string]$Path = ".env")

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

function Get-LanIpCandidates {
    Get-NetIPAddress -AddressFamily IPv4 |
        Where-Object {
            $_.IPAddress -notlike "127.*" -and
            $_.IPAddress -notlike "169.254.*" -and
            $_.PrefixOrigin -ne "WellKnown"
        } |
        Sort-Object InterfaceAlias |
        Select-Object -ExpandProperty IPAddress
}

Import-DotEnv

if (-not $Port) {
    $Port = if ($env:API_PORT) { $env:API_PORT } else { "8000" }
}

if (-not $LanIp) {
    $LanIp = if ($env:LAN_IP) { $env:LAN_IP } else { "" }
}

$LanIpCandidates = @(Get-LanIpCandidates)
if (-not $LanIp -and $LanIpCandidates.Count -gt 0) {
    $LanIp = $LanIpCandidates[0]
}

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
if ($LanIp) {
    Write-Host "Phone docs:   http://$LanIp`:$Port/docs"
    Write-Host "Phone API:    http://$LanIp`:$Port/api/v1"
} else {
    Write-Host "Phone API:    Could not detect a LAN IPv4 address."
    Write-Host "              Set LAN_IP in .env or run: .\start-lan.ps1 -LanIp <server-ip>"
}
if ($LanIpCandidates.Count -gt 1) {
    Write-Host "LAN IPs:      $($LanIpCandidates -join ', ')"
}
Write-Host ""
Write-Host "If the Android device cannot connect, allow Python/Uvicorn through Windows Firewall."
Write-Host ""

uvicorn app.main:app --host 0.0.0.0 --port $Port --reload
