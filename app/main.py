"""FastAPI entry point for PhotoFlow Cloud Intake."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.admin import routes as admin_routes
from app.config import get_settings
from app.database import create_db_and_tables
from app.routes import debug, devices, photos, sessions
from app.routes import status as status_route
from app.routes import venues
from app.schemas import HealthResponse
from app.security import require_api_key

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    create_db_and_tables()
    logger.info(
        "PhotoFlow Cloud Intake started with database_url=%s upload_dir=%s",
        settings.database_url,
        settings.upload_dir,
    )
    yield


settings = get_settings()
api_v1 = APIRouter(prefix="/api/v1")

app = FastAPI(
    title=settings.app_name,
    description="Local-development MVP API for PhotoFlow Mobile cloud intake.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    logger.info("Health check requested")
    return HealthResponse(status="ok", service=settings.app_name)


@app.exception_handler(RequestValidationError)
async def mobile_upload_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse | Response:
    missing_file = request.url.path.endswith("/photos/upload") and any(
        "file" in error.get("loc", []) for error in exc.errors()
    )
    if missing_file:
        request_id = request.headers.get("X-Request-ID", "")
        logger.warning(
            "photo_upload_failed request_id=%s status_code=%s error_category=MISSING_FILE path=%s",
            request_id,
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            headers={"X-Request-ID": request_id} if request_id else None,
            content={
                "detail": {
                    "error_category": "MISSING_FILE",
                    "message": "Upload file is required.",
                }
            },
        )

    return await request_validation_exception_handler(request, exc)


api_v1.add_api_route(
    "/health",
    health,
    methods=["GET"],
    response_model=HealthResponse,
    tags=["health"],
)
protected_route_dependencies = [Depends(require_api_key)]

api_v1.include_router(devices.router, dependencies=protected_route_dependencies)
api_v1.include_router(venues.router, dependencies=protected_route_dependencies)
api_v1.include_router(sessions.router, dependencies=protected_route_dependencies)
api_v1.include_router(photos.router, dependencies=protected_route_dependencies)
api_v1.include_router(debug.router, dependencies=protected_route_dependencies)
api_v1.include_router(status_route.router)

app.include_router(api_v1)
app.mount(
    "/admin/static",
    StaticFiles(directory="app/admin/static"),
    name="admin_static",
)
app.include_router(admin_routes.router)

# Legacy unversioned routes stay available during the mobile MVP transition.
app.include_router(devices.router, dependencies=protected_route_dependencies)
app.include_router(venues.router, dependencies=protected_route_dependencies)
app.include_router(sessions.router, dependencies=protected_route_dependencies)
app.include_router(photos.router, dependencies=protected_route_dependencies)
app.include_router(status_route.router)
