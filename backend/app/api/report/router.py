from functools import partial

from fastapi import APIRouter, HTTPException, Request

from app.api.report.schemas import Report
from app.api.report.service import UpstreamError, build_report, fetch_page
from app.config.base import Settings

router = APIRouter(tags=["clients"])


@router.get("/")
def get_report(request: Request) -> Report:
    settings: Settings = request.app.state.settings
    if settings.ooobs_api_token is None:
        raise HTTPException(status_code=503, detail="Client report is not configured")
    try:
        return build_report(partial(fetch_page, token=settings.ooobs_api_token.get_secret_value()))
    except UpstreamError as exc:
        raise HTTPException(status_code=502, detail="Could not fetch the client sources") from exc
