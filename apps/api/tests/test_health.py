import pytest
from httpx import ASGITransport, AsyncClient

import main as main_module
from shared.utils import load_design_tokens


@pytest.mark.asyncio
async def test_health_endpoint_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /health returns ok when database and redis checks succeed."""

    async def fake_ok() -> str:
        return "ok"

    monkeypatch.setattr(main_module, "check_database", fake_ok)
    monkeypatch.setattr(main_module, "check_redis", fake_ok)

    transport = ASGITransport(app=main_module.app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": "0.1.0",
        "db": "ok",
        "redis": "ok",
    }


@pytest.mark.asyncio
async def test_health_endpoint_degraded(monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /health returns degraded when a dependency check fails."""

    async def fake_ok() -> str:
        return "ok"

    async def fake_err() -> str:
        return "error"

    monkeypatch.setattr(main_module, "check_database", fake_ok)
    monkeypatch.setattr(main_module, "check_redis", fake_err)

    transport = ASGITransport(app=main_module.app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["redis"] == "error"


def test_design_tokens_loaded() -> None:
    """Shared design tokens are readable by the API for future PDF rendering."""
    tokens = load_design_tokens()
    assert tokens["color"]["soil"] == "#5C4033"
    assert tokens["color"]["cream"] == "#F5F1E8"
