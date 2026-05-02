param(
    [Parameter(Mandatory = $true)]
    [string]$SessionKey,

    [int]$VenueId = 1,

    [string]$BaseUrl = "http://127.0.0.1:8000/api/v1"
)

$ErrorActionPreference = "Stop"

$manifestUrl = "$BaseUrl/sessions/by-code/$SessionKey/manifest?venue_id=$VenueId"
$manifest = Invoke-RestMethod $manifestUrl

Write-Host "Session: $($manifest.session_key)"
Write-Host "Venue:   $($manifest.venue_id)"
Write-Host "Devices: $($manifest.device_count)"
Write-Host "Photos:  $($manifest.photo_count)"
Write-Host ""

Write-Host "Device Summary"
$manifest.devices |
    Select-Object device_id, venue_slug, device_uuid, display_name, photo_count, first_upload_at, last_upload_at |
    Format-Table -AutoSize

Write-Host ""
Write-Host "Sequence Gaps"
if ($manifest.sequence_gaps.Count -eq 0) {
    Write-Host "None"
} else {
    $manifest.sequence_gaps |
        Select-Object start_sequence, end_sequence, @{Name = "missing_sequences"; Expression = { $_.missing_sequences -join ", " } } |
        Format-Table -AutoSize
}

Write-Host ""
Write-Host "Sequence Collisions"
if ($manifest.sequence_collisions.Count -eq 0) {
    Write-Host "None"
} else {
    $manifest.sequence_collisions |
        Select-Object capture_sequence, photo_count, @{Name = "device_ids"; Expression = { $_.device_ids -join ", " } } |
        Format-Table -AutoSize
}

Write-Host ""
Write-Host "Photos"
$manifest.photos |
    Select-Object photo_id, capture_sequence, capture_code, original_filename, photo_uid, uploaded_at |
    Format-Table -AutoSize
