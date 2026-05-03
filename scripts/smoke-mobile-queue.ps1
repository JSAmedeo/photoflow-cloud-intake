param(
    [string]$BaseUrl = "http://127.0.0.1:8000/api/v1",
    [string]$VenueSlug = "local-test-venue",
    [int]$VenueId = 1,
    [string]$SessionKey = "QUEUE-SMOKE-001",
    [string]$DeviceUuid = "queue-smoke-device",
    [string]$ApiKey = ""
)

$ErrorActionPreference = "Stop"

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

Write-Host "PhotoFlow mobile queue smoke test"
Write-Host "API:     $BaseUrl"
Write-Host "Session: $SessionKey"
Write-Host "Device:  $DeviceUuid"
Write-Host "API key: $(if ($ApiKey) { 'configured' } else { 'not configured' })"
Write-Host ""

$health = Invoke-CurlJson -Arguments @("$BaseUrl/health")
Write-Host "Health: $($health.Body.status)"

$devicePayload = @{
    venue_slug = $VenueSlug
    device_uuid = $DeviceUuid
    display_name = "Queue Smoke Device"
    station_name = "Queue Smoke"
} | ConvertTo-Json -Compress

$deviceResponse = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/devices/register",
        "-H", "Content-Type: application/json",
        "-d", $devicePayload
    ) `
    -ExpectedStatus @(201)
$device = $deviceResponse.Body
Write-Host "Device registered: device_id=$($device.device_id) venue_id=$($device.venue_id)"

$sessionPayload = @{
    device_id = $device.device_id
    session_key = $SessionKey
    session_key_type = "barcode"
    display_label = $SessionKey
} | ConvertTo-Json -Compress

$sessionResponse = Invoke-CurlJson `
    -Arguments @(
        "-X", "POST",
        "$BaseUrl/sessions/upsert",
        "-H", "Content-Type: application/json",
        "-d", $sessionPayload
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
        "-F", "file=@$tempImagePath;type=image/jpeg"
    ) `
    -ExpectedStatus @(201)
Write-Host "First upload: status=$($firstUpload.StatusCode) photo_uid=$($firstUpload.Body.photo_uid)"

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

if (
    $idempotencyRetry.Body.photo_uid -ne $firstUpload.Body.photo_uid -or
    $localPhotoRetry.Body.photo_uid -ne $firstUpload.Body.photo_uid -or
    $manifest.Body.photo_count -ne 1
) {
    throw "Queue smoke test failed: retries did not reuse the original photo."
}

Write-Host ""
Write-Host "Queue smoke test passed."
