param(
    [string]$BaseUrl = "http://192.168.20.40:8000/api/v1",
    [string]$ApiKey = "",
    [string]$SetupCode = "LOCAL-TEST-VENUE",
    [int]$DeviceCount = 3,
    [int]$PhotosPerDevice = 10,
    [string]$SessionKey = "PHASE3-SIM-001",
    [switch]$Concurrent
)

$ErrorActionPreference = "Stop"

if ($DeviceCount -lt 1) { throw "DeviceCount must be at least 1." }
if ($PhotosPerDevice -lt 1) { throw "PhotosPerDevice must be at least 1." }

$RunId = Get-Date -Format "yyyyMMddHHmmss"
$EffectiveSessionKey = $SessionKey
if ($SessionKey -eq "PHASE3-SIM-001") {
    $EffectiveSessionKey = "$SessionKey-$RunId"
}
$StationNames = @(
    "Main Gate Sim",
    "Panda Encounter Sim",
    "Shark Tunnel Sim",
    "Gift Shop Retake Sim"
)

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

function New-TempJsonFile {
    param(
        [Parameter(Mandatory = $true)]
        [object]$Payload,

        [Parameter(Mandatory = $true)]
        [string]$Name
    )

    $jsonPath = Join-Path ([System.IO.Path]::GetTempPath()) $Name
    $json = $Payload | ConvertTo-Json -Compress
    [System.IO.File]::WriteAllText($jsonPath, $json, [System.Text.Encoding]::UTF8)
    return $jsonPath
}

function Invoke-Upload {
    param(
        [Parameter(Mandatory = $true)]
        [object]$Task
    )

    $arguments = @(
        "-X", "POST",
        "$BaseUrl/photos/upload",
        "-H", "X-Request-ID: $($Task.RequestId)",
        "-F", "session_key=$EffectiveSessionKey",
        "-F", "device_id=$($Task.DeviceId)",
        "-F", "capture_code=$($Task.CaptureCode)",
        "-F", "capture_sequence=$($Task.Sequence)",
        "-F", "sort_order=$($Task.Sequence)",
        "-F", "idempotency_key=$($Task.IdempotencyKey)",
        "-F", "local_photo_id=$($Task.LocalPhotoId)",
        "-F", "app_version=phase3-sim",
        "-F", "device_model=PowerShell",
        "-F", "android_version=n/a",
        "-F", "station_name=$($Task.StationName)",
        "-F", "file=@$($Task.FilePath);type=image/jpeg"
    )
    return Invoke-CurlJson -Arguments $arguments -ExpectedStatus @(201, 200)
}

function Invoke-UploadJob {
    param(
        [Parameter(Mandatory = $true)]
        [object]$Task,

        [Parameter(Mandatory = $true)]
        [string]$TargetBaseUrl,

        [string]$TargetApiKey,

        [Parameter(Mandatory = $true)]
        [string]$TargetSessionKey
    )

    Start-Job -ArgumentList $Task, $TargetBaseUrl, $TargetApiKey, $TargetSessionKey -ScriptBlock {
        param($Task, $TargetBaseUrl, $TargetApiKey, $TargetSessionKey)

        $curlArguments = @("-sS", "-w", "`n%{http_code}")
        if ($TargetApiKey) {
            $curlArguments += @("-H", "X-PhotoFlow-Api-Key: $TargetApiKey")
        }
        $curlArguments += @(
            "-X", "POST",
            "$TargetBaseUrl/photos/upload",
            "-H", "X-Request-ID: $($Task.RequestId)",
            "-F", "session_key=$TargetSessionKey",
            "-F", "device_id=$($Task.DeviceId)",
            "-F", "capture_code=$($Task.CaptureCode)",
            "-F", "capture_sequence=$($Task.Sequence)",
            "-F", "sort_order=$($Task.Sequence)",
            "-F", "idempotency_key=$($Task.IdempotencyKey)",
            "-F", "local_photo_id=$($Task.LocalPhotoId)",
            "-F", "app_version=phase3-sim",
            "-F", "device_model=PowerShell",
            "-F", "android_version=n/a",
            "-F", "station_name=$($Task.StationName)",
            "-F", "file=@$($Task.FilePath);type=image/jpeg"
        )

        $output = & curl.exe @curlArguments
        if ($LASTEXITCODE -ne 0) {
            throw "curl.exe failed with exit code $LASTEXITCODE"
        }

        [pscustomobject]@{
            StatusCode = [int]$output[-1]
            Body = ($output[0..($output.Count - 2)] -join "`n")
            CaptureCode = $Task.CaptureCode
        }
    }
}

Write-Host "PhotoFlow Phase 3 Multi-Device Simulation"
Write-Host ""
Write-Host "Base URL: $BaseUrl"
Write-Host "Session Key: $EffectiveSessionKey"
if ($EffectiveSessionKey -ne $SessionKey) {
    Write-Host "Requested Session Key: $SessionKey"
}
Write-Host "Devices: $DeviceCount"
Write-Host "Photos per device: $PhotosPerDevice"
Write-Host "Concurrent: $(if ($Concurrent) { 'yes' } else { 'no' })"
Write-Host ""

$health = Invoke-CurlJson -Arguments @("$BaseUrl/health")
Write-Host "Health: $($health.Body.status.ToUpper())"

$statusResponse = Invoke-CurlJson -Arguments @("$BaseUrl/status")
Write-Host "Status: $($statusResponse.Body.status.ToUpper())"

$devices = @()
for ($deviceIndex = 1; $deviceIndex -le $DeviceCount; $deviceIndex++) {
    $stationName = $StationNames[($deviceIndex - 1) % $StationNames.Count]
    $deviceUuid = "phase3-sim-$RunId-device-$deviceIndex"
    $payloadPath = New-TempJsonFile -Name "$deviceUuid-register.json" -Payload @{
        setup_code = $SetupCode
        device_uuid = $deviceUuid
        display_name = $stationName
        app_version = "phase3-sim"
        device_model = "PowerShell"
        android_version = "n/a"
        station_name = $stationName
    }

    $deviceResponse = Invoke-CurlJson `
        -Arguments @(
            "-X", "POST",
            "$BaseUrl/devices/register-with-setup-code",
            "-H", "Content-Type: application/json",
            "--data-binary", "@$payloadPath"
        ) `
        -ExpectedStatus @(201)
    $devices += $deviceResponse.Body
}
Write-Host "Registered devices: $($devices.Count)"

$sessionsUpserted = 0
foreach ($device in $devices) {
    $payloadPath = New-TempJsonFile -Name "$EffectiveSessionKey-$($device.device_id)-session.json" -Payload @{
        device_id = $device.device_id
        session_key = $EffectiveSessionKey
        session_key_type = "barcode"
        display_label = $EffectiveSessionKey
    }

    Invoke-CurlJson `
        -Arguments @(
            "-X", "POST",
            "$BaseUrl/sessions/upsert",
            "-H", "Content-Type: application/json",
            "--data-binary", "@$payloadPath"
        ) | Out-Null
    $sessionsUpserted++
}
Write-Host "Sessions upserted: $sessionsUpserted"

$tasks = @()
foreach ($device in $devices) {
    for ($photoIndex = 1; $photoIndex -le $PhotosPerDevice; $photoIndex++) {
        $stationName = $device.station_name
        $captureCode = "$EffectiveSessionKey-device-$($device.device_id)-photo-$photoIndex"
        $imagePath = Join-Path ([System.IO.Path]::GetTempPath()) "$captureCode.jpg"
        [System.IO.File]::WriteAllBytes(
            $imagePath,
            [System.Text.Encoding]::UTF8.GetBytes("phase3 image $RunId $($device.device_id) $photoIndex")
        )

        $tasks += [pscustomobject]@{
            DeviceId = $device.device_id
            StationName = $stationName
            Sequence = $photoIndex
            CaptureCode = $captureCode
            IdempotencyKey = "$RunId`:device-$($device.device_id)`:photo-$photoIndex"
            LocalPhotoId = "phase3-local-$RunId-$($device.device_id)-$photoIndex"
            RequestId = "phase3-sim-$RunId-$($device.device_id)-$photoIndex"
            FilePath = $imagePath
        }
    }
}

$uploadResults = @()
if ($Concurrent) {
    $jobs = @()
    foreach ($task in $tasks) {
        $jobs += Invoke-UploadJob -Task $task -TargetBaseUrl $BaseUrl -TargetApiKey $ApiKey -TargetSessionKey $EffectiveSessionKey
    }
    $uploadResults = @(Receive-Job -Job $jobs -Wait -AutoRemoveJob)
} else {
    foreach ($task in $tasks) {
        $result = Invoke-Upload -Task $task
        $uploadResults += [pscustomobject]@{
            StatusCode = $result.StatusCode
            Body = $result.Body
            CaptureCode = $task.CaptureCode
        }
    }
}

$failedUploads = @($uploadResults | Where-Object { $_.StatusCode -notin @(200, 201) })
if ($failedUploads.Count -gt 0) {
    $failedUploads | ForEach-Object { Write-Host "$($_.CaptureCode): HTTP $($_.StatusCode) $($_.Body)" }
    throw "One or more uploads failed."
}

$completedUploads = @($uploadResults | Where-Object { $_.StatusCode -in @(200, 201) }).Count
$retryUploads = @($uploadResults | Where-Object { $_.StatusCode -eq 200 }).Count
Write-Host "Uploads completed: $completedUploads"
Write-Host "Upload retries detected: $retryUploads"

$manifest = Invoke-CurlJson -Arguments @("$BaseUrl/sessions/by-code/$EffectiveSessionKey/manifest?venue_id=1")
$expectedPhotoCount = $DeviceCount * $PhotosPerDevice
$fileUrlsExist = @($manifest.Body.photos | Where-Object { -not $_.file_url }).Count -eq 0
$sequenceDiagnosticsPresent = $null -ne $manifest.Body.sequence_collisions -and $null -ne $manifest.Body.sequence_gaps

Write-Host "Manifest photo count: $($manifest.Body.photo_count)"
Write-Host "Manifest device count: $($manifest.Body.device_count)"
Write-Host "Sequence diagnostics: $(if ($sequenceDiagnosticsPresent) { 'present' } else { 'missing' })"

if (
    $manifest.Body.photo_count -ne $expectedPhotoCount -or
    $manifest.Body.device_count -ne $DeviceCount -or
    -not $fileUrlsExist -or
    -not $sequenceDiagnosticsPresent
) {
    throw "Simulation failed: manifest did not match expected counts or diagnostics."
}

Write-Host ""
Write-Host "Result: PASS"
