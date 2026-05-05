"""Pydantic request and response schemas."""

from datetime import datetime

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    service: str


class StatusDatabaseResponse(BaseModel):
    database_url_safe: str
    database_exists: bool


class StatusStorageResponse(BaseModel):
    upload_dir: str
    upload_dir_exists: bool
    upload_dir_writable: bool
    disk_total_bytes: int
    disk_used_bytes: int
    disk_free_bytes: int


class StatusCountsResponse(BaseModel):
    venues: int
    devices: int
    sessions: int
    photos: int


class StatusActivityResponse(BaseModel):
    last_device_registered_at: datetime | None
    last_session_created_at: datetime | None
    last_photo_uploaded_at: datetime | None


class BuildMetadataResponse(BaseModel):
    app_version: str
    git_commit: str
    git_branch: str
    startup_time: datetime
    python_version: str


class RuntimeProfileResponse(BaseModel):
    environment: str
    storage_backend: str
    database_backend: str
    auth_mode: str


class StatusResponse(BaseModel):
    status: str
    service: str
    environment: str
    runtime: RuntimeProfileResponse
    api_base_url: str
    build: BuildMetadataResponse
    database: StatusDatabaseResponse
    storage: StatusStorageResponse
    counts: StatusCountsResponse
    activity: StatusActivityResponse
    warnings: list[str] = []


class DeviceRegisterRequest(BaseModel):
    venue_id: int = Field(default=1, description="Venue this physical capture device belongs to.")
    venue_slug: str | None = Field(
        default=None,
        max_length=128,
        description="Stable venue identifier for mobile clients. When provided, it takes precedence over venue_id.",
    )
    device_uuid: str = Field(..., min_length=1, max_length=128)
    display_name: str | None = Field(default=None, max_length=255)
    app_version: str | None = Field(default=None, max_length=64)
    device_model: str | None = Field(default=None, max_length=128)
    android_version: str | None = Field(default=None, max_length=64)
    station_name: str | None = Field(default=None, max_length=128)


class DeviceSetupCodeRegisterRequest(BaseModel):
    setup_code: str = Field(..., min_length=1, max_length=128)
    device_uuid: str = Field(..., min_length=1, max_length=128)
    display_name: str | None = Field(default=None, max_length=255)
    app_version: str | None = Field(default=None, max_length=64)
    device_model: str | None = Field(default=None, max_length=128)
    android_version: str | None = Field(default=None, max_length=64)
    station_name: str | None = Field(default=None, max_length=128)


class DeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    device_id: int = Field(validation_alias="id")
    venue_id: int
    venue_slug: str | None
    device_uuid: str
    display_name: str | None
    app_version: str | None
    device_model: str | None
    android_version: str | None
    station_name: str | None
    registered_at: datetime


class VenueCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=128)
    setup_code: str | None = Field(default=None, max_length=128)


class VenueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    venue_id: int = Field(validation_alias="id")
    name: str
    slug: str
    setup_code: str | None
    created_at: datetime


class DeviceSessionResponse(BaseModel):
    session_id: int = Field(validation_alias="id")
    device_id: int
    venue_id: int
    venue_slug: str | None
    session_code: str | None
    session_key: str | None
    session_key_type: str
    display_label: str | None
    notes: str | None
    created_at: datetime
    photo_count: int
    first_upload_at: datetime | None
    last_upload_at: datetime | None


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    device_id: int
    session_code: str = Field(
        ...,
        validation_alias=AliasChoices("session_key", "session_code", "external_session_id"),
        min_length=1,
        max_length=128,
        description="Logical grouping key for the session, such as a barcode, custom field, or manual key.",
    )
    session_key_type: str = Field(default="barcode", max_length=32)
    display_label: str | None = Field(default=None, max_length=255)
    notes: str | None = None


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: int = Field(validation_alias="id")
    device_id: int
    venue_id: int
    venue_slug: str | None
    session_code: str | None
    session_key: str | None
    session_key_type: str
    display_label: str | None
    notes: str | None
    created_at: datetime


class SessionDeviceSummary(BaseModel):
    device_id: int
    venue_id: int
    venue_slug: str | None
    device_uuid: str
    display_name: str | None
    session_id: int
    session_key_type: str
    display_label: str | None
    photo_count: int
    first_upload_at: datetime | None
    last_upload_at: datetime | None


class SequenceCollisionSummary(BaseModel):
    capture_sequence: int
    photo_count: int
    device_ids: list[int]


class SequenceGapSummary(BaseModel):
    start_sequence: int
    end_sequence: int
    missing_sequences: list[int]


class SessionSummaryResponse(BaseModel):
    venue_id: int
    session_code: str
    session_key: str
    backend_session_count: int
    device_count: int
    photo_count: int
    first_upload_at: datetime | None
    last_upload_at: datetime | None
    devices: list[SessionDeviceSummary]
    sequence_collisions: list[SequenceCollisionSummary]
    sequence_gaps: list[SequenceGapSummary]


class ManifestPhotoResponse(BaseModel):
    photo_id: int
    photo_uid: str
    session_id: int
    session_code: str | None
    venue_id: int | None
    venue_slug: str | None
    device_id: int
    original_filename: str
    capture_code: str | None
    capture_sequence: int | None
    custom_label: str | None
    sort_order: int | None
    idempotency_key: str | None
    local_photo_id: str | None
    upload_source_path: str | None
    app_version: str | None
    device_model: str | None
    android_version: str | None
    station_name: str | None
    content_type: str | None
    uploaded_at: datetime
    file_url: str
    has_sequence_collision: bool
    sequence_collision_device_ids: list[int]


class SessionManifestResponse(BaseModel):
    venue_id: int
    session_code: str
    session_key: str
    backend_session_count: int
    device_count: int
    photo_count: int
    first_upload_at: datetime | None
    last_upload_at: datetime | None
    devices: list[SessionDeviceSummary]
    sequence_collisions: list[SequenceCollisionSummary]
    sequence_gaps: list[SequenceGapSummary]
    photos: list[ManifestPhotoResponse]


class PhotoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    photo_id: int = Field(validation_alias="id")
    photo_uid: str
    session_id: int
    session_code: str | None
    venue_id: int | None
    venue_slug: str | None
    device_id: int
    original_filename: str
    capture_code: str | None
    capture_sequence: int | None
    custom_label: str | None
    sort_order: int | None
    idempotency_key: str | None
    local_photo_id: str | None
    upload_source_path: str | None
    app_version: str | None
    device_model: str | None
    android_version: str | None
    station_name: str | None
    saved_file_path: str
    content_type: str | None
    uploaded_at: datetime
