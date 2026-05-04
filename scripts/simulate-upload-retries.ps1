param(
    [string]$BaseUrl = "http://192.168.20.40:8000/api/v1",
    [string]$ApiKey = "",
    [string]$SetupCode = "LOCAL-TEST-VENUE",
    [string]$SessionKey = "PHASE3-RETRY-001"
)

$ErrorActionPreference = "Stop"
$RunId = Get-Date -Format "yyyyMMddHHmmss"

function Invoke-CurlJson {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments,

        [int[]]$ExpectedStatus = @(200),

        [string]$OverrideApiKey = $ApiKey
    )

    $curlArguments = @("-sS", "-w", "`n%{http_code}")
    if ($OverrideApiKey) {
        $curlArguments += @("-H", "X-PhotoFlow-Api-Key: $OverrideApiKey")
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

function New-UploadFile {
    param([string]$Name, [int]$Bytes = 128)

    $path = Join-Path ([System.IO.Path]::GetTempPath()) $Name
    $content = [byte[]]::new($Bytes)
    for ($i = 0; $i -lt $Bytes; $i++) {
        $content[$i] = [byte](65 + ($i % 26))
    }
    [System.IO.File]::WriteAllBytes($path, $content)
    return $path
}

function Invoke-Upload {
    param(
        [int]$TargetDeviceId,
        [string]$CaptureCode,
        [string]$IdempotencyKey,
        [string]$LocalPhotoId,
        [string]$FilePath,
        [string]$ContentType = "image/jpeg",
        [int[]]$ExpectedStatus = @(201, 200)
    )

    return Invoke-CurlJson `
        -Arguments @(
            "-X", "POST",
            "$BaseUrl/photos/upload",
            "-H", "X-Request-ID: phase3-retry-$RunId-$CaptureCode",
            "-F", "session_key=$SessionKey",
            "-F", "device_id=$TargetDeviceId",
            "-F", "capture_code=$CaptureCode",
            "-F", "capture_sequence=1",
            "-F", "idempotency_key=$IdempotencyKey",
            "-F", "local_photo_id=$LocalPhotoId",
            "-F", "app_version=phase3-retry",
            "-F", "device_model=PowerShell",
            "-F", "android_version=n/a",
            "-F", "station_name=Phase 3 Retry Sim",
            "-F", "file=@$FilePath;type=$ContentType"
        ) `
        -ExpectedStatus $ExpectedStatus
}

Write-Host "PhotoFlow Phase 3 Upload Retry/Failure Simulation"
Write-Host ""
Write-Host "Base URL: $BaseUrl"
Write-Host "Session Key: $SessionKey"
Write-Host ""

Invoke-CurlJson -Arguments @("$BaseUrl/health") | Out-Null
Invoke-CurlJson -Arguments @("$BaseUrl/status") | Out-Null

$deviceUuid = "phase3-retry-$RunId-device"
$devicePayloadPath = New-TempJsonFile -Name "$deviceUuid-register.json" -Payload @{
    setup_code = $SetupCode
    device_uuid = $deviceUuid
    display_name = "Phase 3 Retry Sim"
    app_version = "phase3-retry"
    device_model = "PowerShell"
    android_version = "n/a"
    station_name = "Phase 3 Retry Sim"
}
$deviceResponse = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/devices/register-with-setup-code",
        "-H", "Content-Type: application/json",
        "--data-binary", "@$devicePayloadPath"
    ) `
    -ExpectedStatus @(201)
$deviceId = $deviceResponse.Body.device_id

$sessionPayloadPath = New-TempJsonFile -Name "$SessionKey-$deviceId-session.json" -Payload @{
    device_id = $deviceId
    session_key = $SessionKey
    session_key_type = "barcode"
    display_label = $SessionKey
}
Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/sessions/upsert",
        "-H", "Content-Type: application/json",
        "--data-binary", "@$sessionPayloadPath"
    ) | Out-Null

$imagePath = New-UploadFile -Name "$SessionKey-first.jpg"
$first = Invoke-Upload `
    -TargetDeviceId $deviceId `
    -CaptureCode "$SessionKey-primary" `
    -IdempotencyKey "$RunId-primary-idem" `
    -LocalPhotoId "$RunId-primary-local" `
    -FilePath $imagePath `
    -ExpectedStatus @(201)
$firstPhotoUid = $first.Body.photo_uid
Write-Host "First upload returns 201: PASS"

$idemRetry = Invoke-Upload `
    -TargetDeviceId $deviceId `
    -CaptureCode "$SessionKey-idem-renamed" `
    -IdempotencyKey "$RunId-primary-idem" `
    -LocalPhotoId "$RunId-idem-other-local" `
    -FilePath $imagePath `
    -ExpectedStatus @(200)
if ($idemRetry.Body.photo_uid -ne $firstPhotoUid) { throw "Idempotency retry returned a different photo_uid." }
Write-Host "Retry by idempotency_key: PASS"

$localRetry = Invoke-Upload `
    -TargetDeviceId $deviceId `
    -CaptureCode "$SessionKey-local-renamed" `
    -IdempotencyKey "$RunId-local-other-idem" `
    -LocalPhotoId "$RunId-primary-local" `
    -FilePath $imagePath `
    -ExpectedStatus @(200)
if ($localRetry.Body.photo_uid -ne $firstPhotoUid) { throw "Local photo retry returned a different photo_uid." }
Write-Host "Retry by local_photo_id: PASS"

$captureRetry = Invoke-Upload `
    -TargetDeviceId $deviceId `
    -CaptureCode "$SessionKey-primary" `
    -IdempotencyKey "$RunId-capture-other-idem" `
    -LocalPhotoId "$RunId-capture-other-local" `
    -FilePath $imagePath `
    -ExpectedStatus @(200)
if ($captureRetry.Body.photo_uid -ne $firstPhotoUid) { throw "Capture code retry returned a different photo_uid." }
Write-Host "Retry by capture_code: PASS"

$wrongKey = Invoke-CurlJson `
    -Arguments @("$BaseUrl/devices") `
    -OverrideApiKey "wrong-$RunId" `
    -ExpectedStatus @(401)
Write-Host "Wrong API key rejected: PASS"

$unknownDevice = Invoke-Upload `
    -TargetDeviceId 999999 `
    -CaptureCode "$SessionKey-unknown-device" `
    -IdempotencyKey "$RunId-unknown-idem" `
    -LocalPhotoId "$RunId-unknown-local" `
    -FilePath $imagePath `
    -ExpectedStatus @(404)
if ($unknownDevice.Body.detail.error_category -ne "UNKNOWN_DEVICE") {
    throw "Unknown device did not return UNKNOWN_DEVICE."
}
Write-Host "Unknown device mobile-friendly error: PASS"

$textPath = Join-Path ([System.IO.Path]::GetTempPath()) "$SessionKey-text.txt"
[System.IO.File]::WriteAllText($textPath, "not an image")
$unsupported = Invoke-Upload `
    -TargetDeviceId $deviceId `
    -CaptureCode "$SessionKey-unsupported" `
    -IdempotencyKey "$RunId-unsupported-idem" `
    -LocalPhotoId "$RunId-unsupported-local" `
    -FilePath $textPath `
    -ContentType "text/plain" `
    -ExpectedStatus @(400)
if ($unsupported.Body.detail.error_category -ne "UNSUPPORTED_CONTENT_TYPE") {
    throw "Unsupported content type did not return UNSUPPORTED_CONTENT_TYPE."
}
Write-Host "Unsupported content type mobile-friendly error: PASS"

$oversizedPath = New-UploadFile -Name "$SessionKey-oversized.jpg" -Bytes (26 * 1024 * 1024)
$oversized = Invoke-Upload `
    -TargetDeviceId $deviceId `
    -CaptureCode "$SessionKey-oversized" `
    -IdempotencyKey "$RunId-oversized-idem" `
    -LocalPhotoId "$RunId-oversized-local" `
    -FilePath $oversizedPath `
    -ExpectedStatus @(413)
if ($oversized.Body.detail.error_category -ne "UPLOAD_TOO_LARGE") {
    throw "Oversized upload did not return UPLOAD_TOO_LARGE."
}
Write-Host "Oversized upload mobile-friendly error: PASS"

$manifest = Invoke-CurlJson -Arguments @("$BaseUrl/sessions/by-code/$SessionKey/manifest?venue_id=1")
if ($manifest.Body.photo_count -ne 1 -or $manifest.Body.photos[0].photo_uid -ne $firstPhotoUid) {
    throw "Manifest contains duplicate photos after retry simulation."
}
Write-Host "No duplicate photos: PASS"

Write-Host ""
Write-Host "Result: PASS"
