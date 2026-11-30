from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config.base import Settings


@dataclass(frozen=True)
class Database:
    """Ресурсы БД одного приложения; их закрытием владеет lifespan."""

    engine: AsyncEngine
    session_maker: async_sessionmaker[AsyncSession]


def create_database(settings: Settings) -> Database:
    """Создаёт engine и фабрику сессий, не открывая соединений."""
    engine = create_async_engine(
        settings.database_url,
        pool_size=5,
        max_overflow=10,
        pool_timeout=60,
        pool_pre_ping=True,
    )
    return Database(
        engine=engine,
        session_maker=async_sessionmaker(bind=engine, expire_on_commit=False),
    )


async def get_async_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Выдаёт сессию текущего приложения; commit остаётся ответственностью service."""
    database = getattr(request.app.state, "database", None)
    if not isinstance(database, Database):
        raise RuntimeError("Database is unavailable; application lifespan must be running.")
    async with database.session_maker() as session:
        yield session
