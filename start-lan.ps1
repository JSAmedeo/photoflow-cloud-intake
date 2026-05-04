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
    try {
        Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object {
                $_.IPAddress -notlike "127.*" -and
                $_.IPAddress -notlike "169.254.*" -and
                $_.PrefixOrigin -ne "WellKnown"
            } |
            Sort-Object InterfaceAlias |
            Select-Object -ExpandProperty IPAddress
    } catch {
        Write-Warning "Could not detect LAN IPv4 address automatically: $($_.Exception.Message)"
        @()
    }
}

function Resolve-ProjectPath {
    param([string]$Path)

    if ([System.IO.Path]::IsPathRooted($Path)) {
        return $Path
    }

    return Join-Path (Get-Location) $Path
}

Import-DotEnv

if (-not (Test-Path ".env")) {
    Write-Warning ".env was not found. Defaults will be used where environment variables are missing."
}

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

$HostName = "0.0.0.0"
$DatabaseUrl = if ($env:DATABASE_URL) { $env:DATABASE_URL } else { "sqlite:///./photoflow.db" }
$UploadDir = if ($env:UPLOAD_DIR) { $env:UPLOAD_DIR } else { "uploads" }
$UploadPath = Resolve-ProjectPath $UploadDir

if (-not $env:DATABASE_URL) {
    Write-Warning "DATABASE_URL is not set. Using sqlite:///./photoflow.db."
}
if (-not $env:UPLOAD_DIR) {
    Write-Warning "UPLOAD_DIR is not set. Using uploads."
}
if (-not (Test-Path $UploadPath)) {
    New-Item -ItemType Directory -Path $UploadPath -Force | Out-Null
}

$WriteProbe = Join-Path $UploadPath ".photoflow-write-test"
try {
    [System.IO.File]::WriteAllText($WriteProbe, "ok")
    Remove-Item -LiteralPath $WriteProbe -Force
} catch {
    throw "Upload directory is not writable: $UploadPath"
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
Write-Host "PhotoFlow Cloud Intake LAN Startup"
Write-Host ""
Write-Host "Host: $HostName"
Write-Host "Port: $Port"
if ($LanIp) {
    Write-Host "LAN URL: http://$LanIp`:$Port/api/v1"
    Write-Host "Docs: http://$LanIp`:$Port/docs"
} else {
    Write-Host "LAN URL: Could not detect a LAN IPv4 address."
    Write-Host "Docs: http://127.0.0.1:$Port/docs"
    Write-Host "Set LAN_IP in .env or run: .\start-lan.ps1 -LanIp <server-ip>"
}
Write-Host "Database: $DatabaseUrl"
Write-Host "Upload Dir: $UploadDir"
Write-Host "API Key Guard: $(if ($env:PHOTOFLOW_API_KEY -or $env:API_KEY) { 'enabled' } else { 'disabled' })"
if ($LanIpCandidates.Count -gt 1) {
    Write-Host "LAN IPs: $($LanIpCandidates -join ', ')"
}
Write-Host ""
Write-Host "If the Android device cannot connect, allow Python/Uvicorn through Windows Firewall."
Write-Host ""

uvicorn app.main:app --host $HostName --port $Port --reload
