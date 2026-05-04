"""Small staging API-key guard for protected routes."""

import logging
from secrets import compare_digest
from typing import Annotated

from fastapi import Cookie, Header, HTTPException, status

from app.config import get_settings

API_KEY_HEADER_NAME = "X-PhotoFlow-Api-Key"
ADMIN_COOKIE_NAME = "photoflow_admin_api_key"
logger = logging.getLogger(__name__)


def require_api_key(
    provided_api_key: Annotated[str | None, Header(alias=API_KEY_HEADER_NAME)] = None,
    admin_cookie_api_key: Annotated[str | None, Cookie(alias=ADMIN_COOKIE_NAME)] = None,
) -> None:
    expected_api_key = get_settings().api_key
    if not expected_api_key:
        return

    provided_key = provided_api_key or admin_cookie_api_key
    if not provided_key or not compare_digest(provided_key, expected_api_key):
        logger.warning(
            "api_key_auth_failed status_code=%s error_category=API_KEY_AUTH_FAILED",
            status.HTTP_401_UNAUTHORIZED,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid PhotoFlow API key.",
        )
