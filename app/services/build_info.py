"""Build and runtime metadata helpers."""

import platform
import subprocess
from datetime import datetime, timezone
from functools import lru_cache

from app.config import get_settings

STARTUP_TIME = datetime.now(timezone.utc)


def run_git_command(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            capture_output=True,
            check=True,
            text=True,
            timeout=2,
        )
    except Exception:
        return "unknown"

    value = result.stdout.strip()
    return value or "unknown"


@lru_cache
def get_build_metadata() -> dict[str, str]:
    settings = get_settings()
    return {
        "app_version": settings.app_version,
        "git_commit": run_git_command(["rev-parse", "--short", "HEAD"]),
        "git_branch": run_git_command(["branch", "--show-current"]),
        "startup_time": STARTUP_TIME.isoformat(),
        "python_version": platform.python_version(),
    }
