"""Small staging API-key guard for protected routes."""

from typing import Annotated

from fastapi import Cookie, Header

from app.config import get_settings
from app.services.auth_service import ADMIN_COOKIE_NAME, API_KEY_HEADER_NAME, ApiKeyAuthService


def require_api_key(
    provided_api_key: Annotated[str | None, Header(alias=API_KEY_HEADER_NAME)] = None,
    admin_cookie_api_key: Annotated[str | None, Cookie(alias=ADMIN_COOKIE_NAME)] = None,
) -> None:
    ApiKeyAuthService(get_settings()).validate_api_key(provided_api_key, admin_cookie_api_key)

