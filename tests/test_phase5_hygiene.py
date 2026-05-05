from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import Base, get_db
from app.main import app
from app.models import Venue
from app.services import build_info


def make_client(
    tmp_path,
    monkeypatch,
    api_key: str = "",
) -> Generator[TestClient, None, None]:
    database_path = tmp_path / "phase5.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("PHOTOFLOW_API_KEY", api_key)
    monkeypatch.setenv("APP_VERSION", "0.5.0-test")
    monkeypatch.delenv("API_KEY", raising=False)
    get_settings.cache_clear()
    build_info.get_build_metadata.cache_clear()

    engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    seed_session = testing_session()
    seed_session.add(
        Venue(
            id=1,
            name="Local Test Venue",
            slug="local-test-venue",
            setup_code="LOCAL-TEST-VENUE",
        )
    )
    seed_session.commit()
    seed_session.close()

    def override_get_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        get_settings.cache_clear()
        build_info.get_build_metadata.cache_clear()


@pytest.fixture()
def client(tmp_path, monkeypatch) -> Generator[TestClient, None, None]:
    yield from make_client(tmp_path, monkeypatch)


@pytest.fixture()
def protected_client(tmp_path, monkeypatch) -> Generator[TestClient, None, None]:
    yield from make_client(tmp_path, monkeypatch, "phase5-secret")


def test_status_includes_build_metadata(client: TestClient) -> None:
    response = client.get("/api/v1/status")

    build = response.json()["build"]
    assert response.status_code == 200
    assert build["app_version"] == "0.5.0-test"
    assert build["git_commit"]
    assert build["git_branch"]
    assert build["startup_time"]
    assert build["python_version"]


def test_admin_status_includes_build_metadata(client: TestClient) -> None:
    response = client.get("/admin/status")

    assert response.status_code == 200
    assert "App Version" in response.text
    assert "0.5.0-test" in response.text
    assert "Git Commit" in response.text
    assert "Python Version" in response.text


def test_build_metadata_does_not_fail_when_git_unavailable(monkeypatch) -> None:
    def raise_git_error(*args, **kwargs):
        raise FileNotFoundError("git unavailable")

    build_info.get_build_metadata.cache_clear()
    monkeypatch.setattr(build_info.subprocess, "run", raise_git_error)

    metadata = build_info.get_build_metadata()

    assert metadata["git_commit"] == "unknown"
    assert metadata["git_branch"] == "unknown"
    assert metadata["python_version"]
    build_info.get_build_metadata.cache_clear()


def test_status_does_not_expose_api_key(protected_client: TestClient) -> None:
    response = protected_client.get(
        "/api/v1/status",
        headers={"X-PhotoFlow-Api-Key": "phase5-secret"},
    )

    assert response.status_code == 200
    assert "phase5-secret" not in response.text


def test_alembic_config_exists() -> None:
    assert Path("alembic.ini").is_file()
    assert Path("alembic/env.py").is_file()
    assert Path("alembic/versions/20260505_0001_initial_schema.py").is_file()


def test_env_example_contains_required_lan_values() -> None:
    env_example = Path(".env.example").read_text()

    for expected in [
        "API_HOST=0.0.0.0",
        "API_PORT=8000",
        "DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db",
        "UPLOAD_DIR=C:/PhotoFlowData/uploads",
        "LAN_IP=192.168.20.40",
        "PHOTOFLOW_API_KEY=<shared staging key>",
        "MAX_UPLOAD_MB=25",
        "ALLOWED_UPLOAD_CONTENT_TYPES=image/jpeg,image/png,image/webp",
        "MIN_FREE_DISK_MB=1024",
        "APP_VERSION=0.5.0-lan",
    ]:
        assert expected in env_example


def test_lan_environment_doc_mentions_192_168_20_40() -> None:
    lan_doc = Path("docs/LAN_ENVIRONMENT.md").read_text()

    assert "192.168.20.40" in lan_doc
    assert ".env should never be committed" in lan_doc


def test_alembic_heads_runs() -> None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config("alembic.ini")
    script = ScriptDirectory.from_config(config)

    heads = script.get_heads()
    assert "20260505_0001" in heads
