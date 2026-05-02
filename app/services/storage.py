"""Local file storage helpers.

Routes call this small boundary instead of writing directly to disk. That keeps
the MVP simple while giving the project an obvious replacement point for future
cloud object storage.
"""

from pathlib import Path
from typing import Protocol
from uuid import uuid4

from fastapi import UploadFile


def safe_filename(filename: str) -> str:
    name = Path(filename).name.strip()
    return name or "upload.bin"


class StorageService(Protocol):
    async def save_upload(
        self,
        file: UploadFile,
        *path_parts: str | int,
    ) -> Path:
        """Persist an uploaded file and return its storage path."""


class LocalStorageService:
    """Local disk storage for the MVP.

    Routes depend on this boundary instead of writing directly to disk, so
    future S3/Azure Blob storage can replace the implementation without
    rewriting API handlers.
    """

    def __init__(self, upload_dir: Path) -> None:
        self.upload_dir = upload_dir

    async def save_upload(
        self,
        file: UploadFile,
        *path_parts: str | int,
    ) -> Path:
        destination_dir = self.upload_dir
        for part in path_parts:
            destination_dir = destination_dir / safe_filename(str(part))
        destination_dir.mkdir(parents=True, exist_ok=True)

        destination = destination_dir / f"{uuid4().hex}_{safe_filename(file.filename or '')}"
        with destination.open("wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                buffer.write(chunk)

        return destination


def get_storage_service(upload_dir: Path) -> StorageService:
    return LocalStorageService(upload_dir)


async def save_upload_file(
    upload_dir: Path,
    session_folder: str | int,
    file: UploadFile,
    *extra_folders: str | int,
) -> Path:
    """Compatibility wrapper for older route code and tests."""
    return await get_storage_service(upload_dir).save_upload(
        file,
        session_folder,
        *extra_folders,
    )
