param(
    [string]$LanIp = "192.168.20.40",
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRootPattern = [regex]::Escape($RepoRoot)

function Get-PhotoFlowProcessIds {
    $processes = Get-CimInstance Win32_Process |
        Where-Object {
            $_.CommandLine -and (
                $_.CommandLine -match $RepoRootPattern -or
                ($_.Name -match "python|uvicorn" -and $_.CommandLine -match "uvicorn|multiprocessing\.spawn")
            )
        }

    $processes | Select-Object -ExpandProperty ProcessId -Unique
}

function Get-PortProcessIds {
    netstat -ano -p tcp |
        Select-String ":$Port" |
        ForEach-Object {
            $parts = ($_.ToString() -split "\s+") | Where-Object { $_ }
            $parts[-1]
        } |
        Where-Object { $_ -match "^\d+$" -and $_ -ne "0" } |
        Sort-Object -Unique
}

function Stop-PhotoFlowServers {
    Write-Host "Stopping stale PhotoFlow/Uvicorn processes..."

    $currentPid = $PID
    $processIds = @(
        Get-PhotoFlowProcessIds
        Get-PortProcessIds
    ) |
        Where-Object { $_ -and [int]$_ -ne $currentPid } |
        Sort-Object -Unique

    if (-not $processIds -or $processIds.Count -eq 0) {
        Write-Host "No stale server processes found."
        return
    }

    foreach ($processId in $processIds) {
        Write-Host "Stopping PID $processId"
        Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    }

    $deadline = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $deadline) {
        $remaining = @(Get-PortProcessIds)
        if ($remaining.Count -eq 0) {
            Write-Host "Port $Port is clear."
            return
        }
        Start-Sleep -Milliseconds 500
    }

    $remainingAfterWait = @(Get-PortProcessIds)
    if ($remainingAfterWait.Count -gt 0) {
        throw "Port $Port is still held by PID(s): $($remainingAfterWait -join ', ')"
    }
}

Set-Location $RepoRoot

Stop-PhotoFlowServers

Write-Host "Pulling latest code..."
git pull origin main

Write-Host "Installing runtime dependencies..."
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

Write-Host "Starting PhotoFlow Cloud Intake LAN backend..."
.\start-lan.ps1 -LanIp $LanIp -Port $Port
