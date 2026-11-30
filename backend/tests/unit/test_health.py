import asyncio
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, create_autospec

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.health import service
from app.config.base import Settings
from app.db.session import get_async_session
from app.main import create_app


@pytest.fixture
def execute() -> AsyncMock:
    return create_autospec(AsyncSession, instance=True, spec_set=True).execute


@pytest.fixture
def session(execute: AsyncMock) -> AsyncSession:
    session: AsyncSession = create_autospec(AsyncSession, instance=True, spec_set=True)
    session.execute = execute
    return session


@pytest.mark.parametrize(
    ("path", "error", "status_code", "payload"),
    [
        ("live", None, 200, {"status": "ok"}),
        ("ready", None, 200, {"status": "ok"}),
        ("ready", OSError("private connection details"), 503, {"status": "unavailable"}),
        (
            "ready",
            OperationalError("SELECT 1", {}, Exception("private connection details")),
            503,
            {"status": "unavailable"},
        ),
    ],
)
async def test_health_http_contract(
    synthetic_settings: Settings,
    session: AsyncSession,
    execute: AsyncMock,
    path: str,
    error: Exception | None,
    status_code: int,
    payload: dict[str, str],
) -> None:
    execute.side_effect = error
    application = create_app(synthetic_settings)

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    application.dependency_overrides[get_async_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=application), base_url="http://test"
        ) as client:
            response = await client.get(f"/api/health/{path}")
    finally:
        application.dependency_overrides.clear()

    assert response.status_code == status_code
    assert response.json() == payload
    if path == "live":
        execute.assert_not_awaited()
    else:
        execute.assert_awaited_once()


async def test_readiness_propagates_cancellation(session: AsyncSession, execute: AsyncMock) -> None:
    execute.side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await service.check_readiness(session)


async def test_readiness_limits_query_duration(
    session: AsyncSession, execute: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def blocked_query(*args: object, **kwargs: object) -> None:
        await asyncio.Event().wait()

    execute.side_effect = blocked_query
    monkeypatch.setattr(service, "READINESS_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(service.DatabaseUnavailable):
        async with asyncio.timeout(1):
            await service.check_readiness(session)
