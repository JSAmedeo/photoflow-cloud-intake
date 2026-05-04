param(
    [string]$BaseUrl = "http://127.0.0.1:8000/api/v1",
    [string]$SetupCode = "LOCAL-TEST-VENUE",
    [string]$VenueSlug = "local-test-venue",
    [int]$VenueId = 1,
    [string]$SessionKey = "QUEUE-SMOKE-001",
    [string]$DeviceUuid = "queue-smoke-device",
    [string]$ApiKey = ""
)

$ErrorActionPreference = "Stop"

$SmokeRunId = Get-Date -Format "yyyyMMddHHmmss"
if ($SessionKey -eq "QUEUE-SMOKE-001") {
    $SessionKey = "QUEUE-SMOKE-$SmokeRunId"
}
if ($DeviceUuid -eq "queue-smoke-device") {
    $DeviceUuid = "queue-smoke-device-$SmokeRunId"
}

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

function Invoke-CurlBytes {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments,

        [Parameter(Mandatory = $true)]
        [string]$OutputPath,

        [int[]]$ExpectedStatus = @(200)
    )

    $curlArguments = @("-sS", "-L", "-w", "%{http_code}", "-o", $OutputPath)
    if ($ApiKey) {
        $curlArguments += @("-H", "X-PhotoFlow-Api-Key: $ApiKey")
    }
    $curlArguments += $Arguments
    $statusOutput = & curl.exe @curlArguments
    if ($LASTEXITCODE -ne 0) {
        throw "curl.exe failed with exit code $LASTEXITCODE"
    }

    $statusCode = [int]$statusOutput
    if ($ExpectedStatus -notcontains $statusCode) {
        throw "Expected HTTP $($ExpectedStatus -join ' or '), got $statusCode"
    }

    return $statusCode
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

Write-Host "PhotoFlow mobile queue smoke test"
Write-Host "API:     $BaseUrl"
Write-Host "Session: $SessionKey"
Write-Host "Device:  $DeviceUuid"
Write-Host "Setup:   $SetupCode"
Write-Host "API key: $(if ($ApiKey) { 'configured' } else { 'not configured' })"
Write-Host ""

$health = Invoke-CurlJson -Arguments @("$BaseUrl/health")
Write-Host "Health: $($health.Body.status)"

$statusResponse = Invoke-CurlJson -Arguments @("$BaseUrl/status")
Write-Host "Status: $($statusResponse.Body.status), photos=$($statusResponse.Body.counts.photos), free_bytes=$($statusResponse.Body.storage.disk_free_bytes)"

$devicePayloadPath = New-TempJsonFile `
    -Name "$SessionKey-device-registration.json" `
    -Payload @{
    setup_code = $SetupCode
    device_uuid = $DeviceUuid
    display_name = "Queue Smoke Device"
    app_version = "smoke-test"
    device_model = "PowerShell"
    android_version = "n/a"
    station_name = "Queue Smoke"
}

$deviceResponse = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/devices/register-with-setup-code",
        "-H", "Content-Type: application/json",
        "--data-binary", "@$devicePayloadPath"
    ) `
    -ExpectedStatus @(201)
$device = $deviceResponse.Body
Write-Host "Device registered: device_id=$($device.device_id) venue_id=$($device.venue_id)"

$sessionPayloadPath = New-TempJsonFile `
    -Name "$SessionKey-session-upsert.json" `
    -Payload @{
    device_id = $device.device_id
    session_key = $SessionKey
    session_key_type = "barcode"
    display_label = $SessionKey
}

$sessionResponse = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/sessions/upsert",
        "-H", "Content-Type: application/json",
        "--data-binary", "@$sessionPayloadPath"
    )
$session = $sessionResponse.Body
Write-Host "Session upserted: session_id=$($session.session_id)"

$tempImagePath = Join-Path ([System.IO.Path]::GetTempPath()) "$SessionKey-smoke.jpg"
[System.IO.File]::WriteAllBytes($tempImagePath, [System.Text.Encoding]::UTF8.GetBytes("image bytes"))

$idempotencyKey = "$DeviceUuid`:local-photo-001"
$localPhotoId = "local-photo-001"

$firstUpload = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/photos/upload",
        "-F", "session_key=$SessionKey",
        "-F", "device_id=$($device.device_id)",
        "-F", "capture_code=$SessionKey`_001",
        "-F", "capture_sequence=1",
        "-F", "sort_order=1",
        "-F", "idempotency_key=$idempotencyKey",
        "-F", "local_photo_id=$localPhotoId",
        "-F", "app_version=smoke-test",
        "-F", "device_model=PowerShell",
        "-F", "android_version=n/a",
        "-F", "station_name=Queue Smoke",
        "-F", "upload_source_path=$tempImagePath",
        "-F", "file=@$tempImagePath;type=image/jpeg"
    ) `
    -ExpectedStatus @(201)
Write-Host "First upload: status=$($firstUpload.StatusCode) photo_uid=$($firstUpload.Body.photo_uid)"

$tempTextPath = Join-Path ([System.IO.Path]::GetTempPath()) "$SessionKey-smoke.txt"
[System.IO.File]::WriteAllText($tempTextPath, "not an image")

$unsupportedUpload = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/photos/upload",
        "-F", "session_key=$SessionKey",
        "-F", "device_id=$($device.device_id)",
        "-F", "capture_code=$SessionKey`_unsupported",
        "-F", "file=@$tempTextPath;type=text/plain"
    ) `
    -ExpectedStatus @(400)
Write-Host "Unsupported upload rejected: category=$($unsupportedUpload.Body.detail.error_category)"

$idempotencyRetry = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/photos/upload",
        "-F", "session_key=$SessionKey",
        "-F", "device_id=$($device.device_id)",
        "-F", "capture_code=$SessionKey`_001_retry",
        "-F", "capture_sequence=1",
        "-F", "idempotency_key=$idempotencyKey",
        "-F", "local_photo_id=$localPhotoId",
        "-F", "file=@$tempImagePath;type=image/jpeg"
    )
Write-Host "Idempotency retry: status=$($idempotencyRetry.StatusCode) photo_uid=$($idempotencyRetry.Body.photo_uid)"

$localPhotoRetry = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/photos/upload",
        "-F", "session_key=$SessionKey",
        "-F", "device_id=$($device.device_id)",
        "-F", "capture_code=$SessionKey`_001_local_retry",
        "-F", "capture_sequence=1",
        "-F", "local_photo_id=$localPhotoId",
        "-F", "file=@$tempImagePath;type=image/jpeg"
    )
Write-Host "Local photo retry: status=$($localPhotoRetry.StatusCode) photo_uid=$($localPhotoRetry.Body.photo_uid)"

$manifest = Invoke-CurlJson -Arguments @("$BaseUrl/sessions/by-code/$SessionKey/manifest?venue_id=$VenueId")
Write-Host "Manifest photo count: $($manifest.Body.photo_count)"

$fileUrl = $manifest.Body.photos[0].file_url
if ($fileUrl.StartsWith("/")) {
    $baseUri = [System.Uri]$BaseUrl
    $rootUrl = "$($baseUri.Scheme)://$($baseUri.Authority)"
    $fileUrl = "$rootUrl$fileUrl"
}

$downloadPath = Join-Path ([System.IO.Path]::GetTempPath()) "$SessionKey-smoke-download.jpg"
$fileStatus = Invoke-CurlBytes -Arguments @($fileUrl) -OutputPath $downloadPath
Write-Host "Photo file retrieval: status=$fileStatus"
$expectedBytes = [System.Text.Encoding]::UTF8.GetBytes("image bytes")
$downloadedBytes = [System.IO.File]::ReadAllBytes($downloadPath)

if (
    $idempotencyRetry.Body.photo_uid -ne $firstUpload.Body.photo_uid -or
    $localPhotoRetry.Body.photo_uid -ne $firstUpload.Body.photo_uid -or
    $manifest.Body.photo_count -ne 1 -or
    $manifest.Body.photos[0].photo_uid -ne $firstUpload.Body.photo_uid -or
    $unsupportedUpload.Body.detail.error_category -ne "UNSUPPORTED_CONTENT_TYPE" -or
    [System.Convert]::ToBase64String($downloadedBytes) -ne [System.Convert]::ToBase64String($expectedBytes)
) {
    throw "Queue smoke test failed: retries, manifest, or file retrieval did not match the original photo."
}

Write-Host ""
Write-Host "Queue smoke test passed."
