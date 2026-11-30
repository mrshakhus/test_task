from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.health.schemas import HealthResponse
from app.api.health.service import DatabaseUnavailable, check_readiness
from app.db.session import get_async_session

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=HealthResponse)
async def liveness() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/ready",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "PostgreSQL unavailable"}},
)
async def readiness(
    response: Response,
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> HealthResponse:
    try:
        await check_readiness(session)
    except DatabaseUnavailable:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="unavailable")
    return HealthResponse(status="ok")
