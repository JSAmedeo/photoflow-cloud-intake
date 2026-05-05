"""Compatibility imports for the Phase 6 storage boundary."""

from pathlib import Path

from fastapi import UploadFile

from app.services.storage_service import (
    LocalDiskStorageService,
    StorageService,
    get_storage_service,
    safe_filename,
)


LocalStorageService = LocalDiskStorageService


async def save_upload_file(
    upload_dir: Path,
    session_folder: str | int,
    file: UploadFile,
    *extra_folders: str | int,
) -> Path:
    """Compatibility wrapper for older route code and tests."""
    path_parts = (session_folder, *extra_folders)
    if len(path_parts) >= 2:
        return await get_storage_service(upload_dir).save_upload(file, int(path_parts[0]), str(path_parts[1]))
    return await get_storage_service(upload_dir).save_upload(file, 1, str(path_parts[0]))

