"""FastAPI entry point for PhotoFlow Cloud Intake."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI

from app.config import get_settings
from app.database import create_db_and_tables
from app.routes import devices, photos, sessions, venues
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

app.include_router(api_v1)

# Legacy unversioned routes stay available during the mobile MVP transition.
app.include_router(devices.router, dependencies=protected_route_dependencies)
app.include_router(venues.router, dependencies=protected_route_dependencies)
app.include_router(sessions.router, dependencies=protected_route_dependencies)
app.include_router(photos.router, dependencies=protected_route_dependencies)
