"""Authentication boundary for the current API-key guard."""

import logging
from secrets import compare_digest

from fastapi import HTTPException, status

from app.config import Settings

API_KEY_HEADER_NAME = "X-PhotoFlow-Api-Key"
ADMIN_COOKIE_NAME = "photoflow_admin_api_key"
logger = logging.getLogger(__name__)


class ApiKeyAuthService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def is_enabled(self) -> bool:
        return bool(self.settings.api_key)

    def validate_api_key(self, provided_api_key: str | None, admin_cookie_api_key: str | None = None) -> None:
        if not self.is_enabled():
            return

        provided_key = provided_api_key or admin_cookie_api_key
        if not provided_key or not compare_digest(provided_key, self.settings.api_key):
            logger.warning(
                "api_key_auth_failed status_code=%s error_category=API_KEY_AUTH_FAILED",
                status.HTTP_401_UNAUTHORIZED,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid PhotoFlow API key.",
            )

    def validate_admin_key(self, api_key: str | None, admin_cookie: str | None) -> None:
        if not self.is_enabled():
            return

        provided_key = api_key or admin_cookie
        if not provided_key or not compare_digest(provided_key, self.settings.api_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid PhotoFlow admin key.",
            )

    def admin_key_matches(self, api_key: str | None) -> bool:
        return bool(self.settings.api_key and api_key and compare_digest(api_key, self.settings.api_key))

