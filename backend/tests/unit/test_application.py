from unittest.mock import AsyncMock, Mock, create_autospec

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app import main
from app.config.base import Settings
from app.db.session import Database


def _new_database(dispose: AsyncMock) -> Database:
    engine: AsyncEngine = create_autospec(AsyncEngine, instance=True, spec_set=True)
    engine.dispose = dispose
    session_maker: async_sessionmaker[AsyncSession] = create_autospec(
        async_sessionmaker, instance=True, spec_set=True
    )
    return Database(engine=engine, session_maker=session_maker)


@pytest.fixture
def engine_dispose() -> AsyncMock:
    return create_autospec(AsyncEngine, instance=True, spec_set=True).dispose


@pytest.fixture
def database(engine_dispose: AsyncMock) -> Database:
    return _new_database(engine_dispose)


@pytest.fixture(autouse=True)
def database_factory(monkeypatch: pytest.MonkeyPatch, database: Database) -> Mock:
    factory = Mock(spec=main.create_database, return_value=database)
    monkeypatch.setattr(main, "create_database", factory)
    return factory


@pytest.fixture(autouse=True)
def settings_loader(monkeypatch: pytest.MonkeyPatch, synthetic_settings: Settings) -> Mock:
    loader = Mock(spec=main.load_settings, return_value=synthetic_settings)
    monkeypatch.setattr(main, "load_settings", loader)
    return loader


def test_creation_defers_configuration_and_database_resources(
    settings_loader: Mock, database_factory: Mock
) -> None:
    application = main.create_app()

    settings_loader.assert_not_called()
    database_factory.assert_not_called()
    assert not hasattr(application.state, "settings")
    assert not hasattr(application.state, "database")


def test_application_exposes_report_and_health_endpoints() -> None:
    application = main.create_app()

    assert set(application.openapi()["paths"]) == {"/", "/api/health/live", "/api/health/ready"}


@pytest.mark.parametrize("explicit_settings", [True, False], ids=["explicit", "loaded"])
async def test_lifespan_uses_selected_settings(
    explicit_settings: bool,
    synthetic_settings: Settings,
    database: Database,
    database_factory: Mock,
    settings_loader: Mock,
) -> None:
    application = main.create_app(synthetic_settings if explicit_settings else None)

    async with application.router.lifespan_context(application):
        assert application.state.settings is synthetic_settings
        assert application.state.database is database
        database_factory.assert_called_once_with(synthetic_settings)
        if explicit_settings:
            settings_loader.assert_not_called()
        else:
            settings_loader.assert_called_once_with()


@pytest.mark.parametrize("failed", [False, True], ids=["normal-exit", "exception"])
async def test_lifespan_releases_resources_and_clears_state(
    failed: bool, synthetic_settings: Settings, engine_dispose: AsyncMock
) -> None:
    application = main.create_app(synthetic_settings)

    async def run_lifespan() -> None:
        async with application.router.lifespan_context(application):
            engine_dispose.assert_not_awaited()
            if failed:
                raise RuntimeError("Synthetic lifespan failure")

    if failed:
        with pytest.raises(RuntimeError, match="Synthetic lifespan failure"):
            await run_lifespan()
    else:
        await run_lifespan()

    engine_dispose.assert_awaited_once_with()
    assert not hasattr(application.state, "database")
    assert not hasattr(application.state, "settings")


async def test_applications_own_independent_resources(
    synthetic_settings: Settings,
    database: Database,
    database_factory: Mock,
    engine_dispose: AsyncMock,
) -> None:
    other_settings = synthetic_settings.model_copy(
        update={"postgres_db": "other_synthetic_database"}
    )
    other_dispose: AsyncMock = create_autospec(AsyncEngine, instance=True, spec_set=True).dispose
    other_database = _new_database(other_dispose)
    database_factory.side_effect = [database, other_database]
    first = main.create_app(synthetic_settings)
    second = main.create_app(other_settings)

    async with first.router.lifespan_context(first):
        async with second.router.lifespan_context(second):
            assert first.state.database is database
            assert second.state.database is other_database
            assert first.state.settings is synthetic_settings
            assert second.state.settings is other_settings
        other_dispose.assert_awaited_once_with()
        engine_dispose.assert_not_awaited()
        assert first.state.database is database
        assert not hasattr(second.state, "database")

    engine_dispose.assert_awaited_once_with()
