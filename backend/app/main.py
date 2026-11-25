"""FastAPI application entry point.

Run:  uvicorn app.main:app --reload   (from the backend/ directory)
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.api import (
    analytics,
    calendar,
    dashboard,
    goals,
    habits,
    insights,
    milestones,
    notifications,
    reminders,
    reports,
    settings as settings_api,
    tracker,
)
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.models import DEFAULT_CATEGORIES, Category


def _seed_categories() -> None:
    """Ensure the seven default categories exist (idempotent)."""
    with SessionLocal() as db:
        existing = {
            name.lower()
            for name in db.scalars(select(Category.name)).all()
        }
        changed = False
        for name in DEFAULT_CATEGORIES:
            if name.lower() not in existing:
                db.add(Category(name=name))
                changed = True
        if changed:
            db.commit()


def _start_scheduler():
    """Start the APScheduler-backed reminder processor.

    The scheduler is intentionally isolated: `process_due` is a plain
    function, so the whole reminder pipeline can be unit tested without a
    running scheduler, and swapped for a distributed scheduler later.
    """
    if not settings.scheduler_enabled:
        return None

    from apscheduler.schedulers.background import BackgroundScheduler

    from app.services.reminder_scheduler import process_due

    def _tick() -> None:
        db = SessionLocal()
        try:
            process_due(db)
        finally:
            db.close()

    scheduler = BackgroundScheduler(timezone=None)  # naive local time
    scheduler.add_job(
        _tick,
        "interval",
        seconds=settings.scheduler_tick_seconds,
        id="reminder-tick",
        max_instances=1,
        coalesce=True,
        # Jitter so multiple instances (if ever) do not fire in lockstep.
        jitter=5,
    )
    scheduler.start()
    return scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables on startup for local development; Alembic is the source
    # of truth for production (see db/migrations).
    Base.metadata.create_all(engine)
    _seed_categories()
    scheduler = _start_scheduler()
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="ActionLog API",
    version="2.0.0",
    description=(
        "Personal habit tracking & behaviour analytics. "
        "All statistics are computed from actual records."
    ),
    lifespan=lifespan,
)

# CORS: only the configured frontend origin (override via env).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------------------------------------------------------
# Error contract: {"errors": ["..."]} — identical to the legacy Flask app.
# ----------------------------------------------------------------------
from fastapi import HTTPException  # noqa: E402


@app.exception_handler(HTTPException)
async def http_exception_handler(
    request: Request, exc: HTTPException
) -> JSONResponse:
    """Flatten FastAPI's `detail` wrapper into the legacy error shape."""
    detail = exc.detail
    if isinstance(detail, dict) and "errors" in detail:
        return JSONResponse(status_code=exc.status_code, content=detail)
    if isinstance(detail, str):
        return JSONResponse(status_code=exc.status_code, content={"errors": [detail]})
    return JSONResponse(status_code=exc.status_code, content={"errors": [detail]})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Pydantic 422 -> legacy `{"errors": [...]}` with status 400.

    The legacy Flask app returned 400 + `{"errors": [...]}` for invalid
    payloads; keeping that contract means the frontend's error handling
    stays identical.
    """
    messages = []
    for error in exc.errors():
        loc = ".".join(str(p) for p in error.get("loc", []) if p != "body")
        msg = error.get("msg", "Invalid value.")
        messages.append(f"{loc}: {msg}" if loc else msg)
    return JSONResponse(status_code=400, content={"errors": messages})


@app.exception_handler(404)
async def not_found_handler(request: Request, exc) -> JSONResponse:
    return JSONResponse(
        status_code=404, content={"errors": [f"Not found: {request.url.path}"]}
    )


@app.exception_handler(405)
async def method_not_allowed_handler(request: Request, exc) -> JSONResponse:
    return JSONResponse(
        status_code=405, content={"errors": ["Method not allowed."]}
    )


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, HTTPException):  # pragma: no cover - handled above
        return await http_exception_handler(request, exc)
    # Unexpected error: do not leak internals, but keep the shape stable.
    if settings.environment == "development":
        return JSONResponse(
            status_code=500, content={"errors": [f"{type(exc).__name__}: {exc}"]}
        )
    return JSONResponse(status_code=500, content={"errors": ["Internal error."]})


# Routers (paths intentionally match the legacy Flask routes 1:1).
app.include_router(dashboard.router)
app.include_router(tracker.router)
app.include_router(habits.router)
app.include_router(analytics.router)
app.include_router(reports.router)
app.include_router(settings_api.router)
app.include_router(goals.router)
app.include_router(milestones.router)
app.include_router(calendar.router)
app.include_router(reminders.router)
app.include_router(notifications.router)
app.include_router(insights.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}
