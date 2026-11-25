"""Insights routes: deterministic personal productivity observations."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import DbSession, from_period
from app.services.insights import generate_insights
from app.services.date_utils import PeriodError, resolve_period

router = APIRouter(prefix="/api", tags=["insights"])


@router.get("/insights")
def insights(
    db: DbSession,
    period: str | None = Query(None),
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    period_id = period
    if not period_id:
        period_id = "custom" if (start or end) else "last_7_days"
    try:
        resolve_period(period_id, start=start, end=end)
    except PeriodError as exc:
        raise from_period(exc) from exc

    return generate_insights(db, period_id=period_id, start=start, end=end)
