"""/docs, /redoc and /openapi.json are on for local development and off wherever the app is
deployed, unless API_DOCS_ENABLED says otherwise."""
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import create_app

PATHS = ("/docs", "/redoc", "/openapi.json")


async def _codes(app) -> dict:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        return {p: (await c.get(p)).status_code for p in PATHS}


async def test_docs_are_served_in_local_development(monkeypatch):
    monkeypatch.setattr(settings, "API_DOCS_ENABLED", None)
    monkeypatch.setattr(settings, "ENV", "development")       # the suite runs on SQLite
    assert settings.api_docs_enabled is True
    assert set((await _codes(create_app())).values()) == {200}


async def test_docs_are_off_in_production(monkeypatch):
    monkeypatch.setattr(settings, "API_DOCS_ENABLED", None)
    monkeypatch.setattr(settings, "ENV", "production")
    assert settings.api_docs_enabled is False
    codes = await _codes(create_app())
    assert all(code == 404 for code in codes.values()), codes


def test_a_postgres_deployment_counts_as_deployed_even_without_env(monkeypatch):
    """Railway runs on Postgres; forgetting ENV there must not publish the schema."""
    monkeypatch.setattr(settings, "API_DOCS_ENABLED", None)
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+asyncpg://u:p@db/x")
    assert settings.api_docs_enabled is False


def test_the_flag_overrides_either_way(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "API_DOCS_ENABLED", True)
    assert settings.api_docs_enabled is True
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "API_DOCS_ENABLED", False)
    assert settings.api_docs_enabled is False
