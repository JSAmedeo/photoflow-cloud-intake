param(
    [string]$BaseUrl = "http://192.168.20.40:8000/api/v1",
    [string]$ApiKey = "",
    [string]$SetupCode = "LOCAL-TEST-VENUE",
    [int]$DurationMinutes = 30,
    [int]$IntervalSeconds = 60,
    [int]$DeviceCount = 2,
    [int]$PhotosPerCycle = 2
)

$ErrorActionPreference = "Stop"

if ($DurationMinutes -lt 1) { throw "DurationMinutes must be at least 1." }
if ($IntervalSeconds -lt 1) { throw "IntervalSeconds must be at least 1." }
if ($DeviceCount -lt 1) { throw "DeviceCount must be at least 1." }
if ($PhotosPerCycle -lt 1) { throw "PhotosPerCycle must be at least 1." }

function Invoke-CurlJson {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments,

        [int[]]$ExpectedStatus = @(200)
    )

    $curlArguments = @("-sS", "-w", "`n%{http_code}")
    if ($ApiKey) {
        $curlArguments += @("-H", "X-PhotoFlow-Api-Key: $ApiKey")
    }
    $curlArguments += $Arguments
    $output = & curl.exe @curlArguments
    if ($LASTEXITCODE -ne 0) {
        throw "curl.exe failed with exit code $LASTEXITCODE"
    }

    $statusCode = [int]$output[-1]
    $body = ($output[0..($output.Count - 2)] -join "`n")
    if ($ExpectedStatus -notcontains $statusCode) {
        Write-Host $body
        throw "Expected HTTP $($ExpectedStatus -join ' or '), got $statusCode"
    }

    return [pscustomobject]@{
        StatusCode = $statusCode
        Body = $body | ConvertFrom-Json
    }
}

$ScriptPath = Join-Path $PSScriptRoot "simulate-multi-device-uploads.ps1"
$StartedAt = Get-Date
$EndsAt = $StartedAt.AddMinutes($DurationMinutes)
$RunId = $StartedAt.ToString("yyyyMMddHHmmss")
$CyclesCompleted = 0
$UploadsAttempted = 0
$UploadsSucceeded = 0
$Failures = 0
$FinalPhotoCount = 0
$FinalDiskFreeBytes = 0

Write-Host "PhotoFlow Phase 3 Long-Run LAN Validation"
Write-Host ""
Write-Host "Base URL: $BaseUrl"
Write-Host "Started: $StartedAt"
Write-Host "Ends: $EndsAt"
Write-Host "Interval seconds: $IntervalSeconds"
Write-Host "Devices per cycle: $DeviceCount"
Write-Host "Photos per device per cycle: $PhotosPerCycle"
Write-Host ""

while ((Get-Date) -lt $EndsAt) {
    $cycleNumber = $CyclesCompleted + 1
    $sessionKey = "PHASE3-LONG-$RunId-CYCLE-$cycleNumber"
    $cycleUploadTarget = $DeviceCount * $PhotosPerCycle
    $UploadsAttempted += $cycleUploadTarget

    Write-Host "Cycle $cycleNumber started: $sessionKey"
    try {
        & $ScriptPath `
            -BaseUrl $BaseUrl `
            -ApiKey $ApiKey `
            -SetupCode $SetupCode `
            -DeviceCount $DeviceCount `
            -PhotosPerDevice $PhotosPerCycle `
            -SessionKey $sessionKey `
            -Concurrent | Out-Host

        $UploadsSucceeded += $cycleUploadTarget
        $CyclesCompleted++

        $statusResponse = Invoke-CurlJson -Arguments @("$BaseUrl/status")
        $FinalPhotoCount = $statusResponse.Body.counts.photos
        $FinalDiskFreeBytes = $statusResponse.Body.storage.disk_free_bytes
        Write-Host "Status: photos=$FinalPhotoCount disk_free_bytes=$FinalDiskFreeBytes"
    } catch {
        $Failures++
        Write-Host "Cycle $cycleNumber failed: $($_.Exception.Message)"
    }

    if ((Get-Date).AddSeconds($IntervalSeconds) -lt $EndsAt) {
        Start-Sleep -Seconds $IntervalSeconds
    } else {
        break
    }
}

$finalStatus = Invoke-CurlJson -Arguments @("$BaseUrl/status")
$FinalPhotoCount = $finalStatus.Body.counts.photos
$FinalDiskFreeBytes = $finalStatus.Body.storage.disk_free_bytes

Write-Host ""
Write-Host "PhotoFlow Phase 3 Long-Run Summary"
Write-Host "Cycles completed: $CyclesCompleted"
Write-Host "Uploads attempted: $UploadsAttempted"
Write-Host "Uploads succeeded: $UploadsSucceeded"
Write-Host "Failures: $Failures"
Write-Host "Final photo count: $FinalPhotoCount"
Write-Host "Final disk free bytes: $FinalDiskFreeBytes"
Write-Host ""
Write-Host "Result: $(if ($Failures -eq 0) { 'PASS' } else { 'FAIL' })"

if ($Failures -ne 0) {
    exit 1
}
