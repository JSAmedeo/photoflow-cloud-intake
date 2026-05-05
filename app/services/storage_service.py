"""Storage boundary for upload files.

Phase 6 keeps local disk storage as the only runtime implementation. The
interface shape is intentionally small so a future ObjectStorageService can
preserve API behavior while moving bytes to S3, R2, or another object store.
"""

from pathlib import Path
from typing import Protocol
from uuid import uuid4

from fastapi import UploadFile


PHOTO_FILE_URL_PREFIX = "/api/v1/photos"


def safe_filename(filename: str) -> str:
    name = Path(filename).name.strip()
    return name or "upload.bin"


class StorageService(Protocol):
    async def save_upload(self, file: UploadFile, venue_id: int, session_key: str) -> Path:
        """Persist an uploaded file and return its storage path."""

    def get_file_path(self, saved_file_path: str) -> Path:
        """Resolve the persisted storage path for local file responses."""

    def file_exists(self, saved_file_path: str) -> bool:
        """Return whether a saved file is available for download."""

    def get_file_url(self, photo_uid: str) -> str:
        """Return the public API URL path used by mobile/admin clients."""

    def delete_file(self, saved_file_path: str) -> None:
        """Delete a stored file if it exists. Not exposed by public routes."""


class LocalDiskStorageService:
    """Current local disk storage implementation.

    Files continue to be stored under:

        UPLOAD_DIR/{venue_id}/{session_key}/

    Future target: ObjectStorageService with keys shaped like
    venues/{venue_id}/sessions/{session_key}/photos/{photo_uid}/{filename}.
    """

    def __init__(self, upload_dir: Path) -> None:
        self.upload_dir = upload_dir

    async def save_upload(self, file: UploadFile, venue_id: int, session_key: str) -> Path:
        destination_dir = self.upload_dir / safe_filename(str(venue_id)) / safe_filename(session_key)
        destination_dir.mkdir(parents=True, exist_ok=True)

        destination = destination_dir / f"{uuid4().hex}_{safe_filename(file.filename or '')}"
        with destination.open("wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                buffer.write(chunk)

        return destination

    def get_file_path(self, saved_file_path: str) -> Path:
        return Path(saved_file_path)

    def file_exists(self, saved_file_path: str) -> bool:
        file_path = self.get_file_path(saved_file_path)
        return file_path.exists() and file_path.is_file()

    def get_file_url(self, photo_uid: str) -> str:
        return f"{PHOTO_FILE_URL_PREFIX}/{photo_uid}/file"

    def delete_file(self, saved_file_path: str) -> None:
        file_path = self.get_file_path(saved_file_path)
        if file_path.exists() and file_path.is_file():
            file_path.unlink()


def get_storage_service(upload_dir: Path) -> StorageService:
    return LocalDiskStorageService(upload_dir)

