"""Operational diagnostics for the local LAN appliance."""

from pathlib import Path
from shutil import disk_usage


def is_path_writable(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False

    probe = path / ".photoflow-write-test"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        return False

    return True


def get_storage_diagnostics(upload_dir: Path, min_free_disk_mb: int) -> dict:
    upload_dir_exists = upload_dir.exists() and upload_dir.is_dir()
    usage_path = upload_dir if upload_dir_exists else upload_dir.parent
    while not usage_path.exists() and usage_path != usage_path.parent:
        usage_path = usage_path.parent

    total, used, free = disk_usage(usage_path)
    warnings = []
    if free < min_free_disk_mb * 1024 * 1024:
        warnings.append("Low disk space: free disk space is below MIN_FREE_DISK_MB")

    return {
        "upload_dir": str(upload_dir),
        "upload_dir_exists": upload_dir_exists,
        "upload_dir_writable": is_path_writable(upload_dir),
        "disk_total_bytes": total,
        "disk_used_bytes": used,
        "disk_free_bytes": free,
        "warnings": warnings,
    }


def sqlite_database_path(database_url: str) -> Path | None:
    if not database_url.startswith("sqlite:///"):
        return None

    raw_path = database_url.removeprefix("sqlite:///")
    return Path(raw_path)


def safe_database_url(database_url: str) -> str:
    if "://" not in database_url:
        return database_url

    scheme, rest = database_url.split("://", 1)
    if "@" not in rest or ":" not in rest.split("@", 1)[0]:
        return database_url

    credentials, host_part = rest.split("@", 1)
    username = credentials.split(":", 1)[0]
    return f"{scheme}://{username}:***@{host_part}"
