"""Local file storage helpers.

Routes call this small boundary instead of writing directly to disk. That keeps
the MVP simple while giving the project an obvious replacement point for future
cloud object storage.
"""

from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile


def safe_filename(filename: str) -> str:
    name = Path(filename).name.strip()
    return name or "upload.bin"


async def save_upload_file(
    upload_dir: Path,
    session_folder: str | int,
    file: UploadFile,
    *extra_folders: str | int,
) -> Path:
    session_dir = upload_dir / safe_filename(str(session_folder))
    for folder in extra_folders:
        session_dir = session_dir / safe_filename(str(folder))
    session_dir.mkdir(parents=True, exist_ok=True)

    destination = session_dir / f"{uuid4().hex}_{safe_filename(file.filename or '')}"
    with destination.open("wb") as buffer:
        while chunk := await file.read(1024 * 1024):
            buffer.write(chunk)

    return destination
