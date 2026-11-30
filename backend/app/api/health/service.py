import asyncio

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

READINESS_TIMEOUT_SECONDS = 2.0


class DatabaseUnavailable(Exception):
    """PostgreSQL не ответил на проверку готовности."""


async def check_readiness(session: AsyncSession) -> None:
    """Проверяет соединение без commit и изменения данных; отмена не подавляется."""
    try:
        async with asyncio.timeout(READINESS_TIMEOUT_SECONDS):
            await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        raise DatabaseUnavailable from exc
