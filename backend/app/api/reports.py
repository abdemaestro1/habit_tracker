"""Reports routes: report JSON, CSV export, JSON backup.

Faithful port of routes/reports.py.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, timezone

from fastapi import APIRouter, Query
from fastapi.responses import Response
from sqlalchemy import select

from app.api.deps import DbSession, active_habits, load_period, load_records
from app.models.category import Category
from app.models.habit import Habit
from app.models.habit_record import STATUS_LABELS, HabitRecord
from app.services.date_utils import PERIOD_PRESETS
from app.services.reports import build_report

router = APIRouter(tags=["reports"])


def _load(db: DbSession, period, start, end):
    resolved = load_period(period, start, end)
    habits = active_habits(db)
    records = load_records(db, habits)
    return resolved, habits, records


@router.get("/api/report")
def api_report(
    db: DbSession,
    period: str | None = Query(None),
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    resolved, habits, records = _load(db, period, start, end)
    return build_report(
        period_id=resolved["id"],
        start=resolved["start"],
        end=resolved["end"],
        habits=habits,
        records=records,
    )


@router.get("/reports/export.csv")
def export_csv(
    db: DbSession,
    period: str | None = Query(None),
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    """CSV export of every record inside the selected period (UTF-8 BOM)."""
    resolved, habits, records = _load(db, period, start, end)

    habit_map = {h.id: h for h in habits}
    rows = [
        r
        for r in records
        if resolved["start"] <= r.date <= resolved["end"]
    ]
    rows.sort(
        key=lambda r: (
            r.date,
            (habit_map[r.habit_id].name.lower() if r.habit_id in habit_map else ""),
        )
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "date",
            "habit",
            "category",
            "tracking_type",
            "status",
            "value",
            "target",
            "unit",
            "notes",
            "created_at",
            "updated_at",
        ]
    )
    for record in rows:
        habit = habit_map.get(record.habit_id)
        if habit is None:
            continue
        target = (
            record.target_value
            if record.target_value is not None
            else habit.target_value
        )
        writer.writerow(
            [
                record.date.isoformat(),
                habit.name,
                habit.category_name,
                habit.tracking_type,
                STATUS_LABELS.get(record.status, record.status),
                "" if record.value is None else record.value,
                "" if target is None else target,
                habit.target_unit or "",
                (record.notes or "").replace("\n", " ").strip(),
                record.created_at.isoformat() if record.created_at else "",
                record.updated_at.isoformat() if record.updated_at else "",
            ]
        )

    filename = (
        f"actionlog_{resolved['start'].isoformat()}_{resolved['end'].isoformat()}.csv"
    )
    data = buffer.getvalue().encode("utf-8-sig")  # BOM keeps Excel happy
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def build_backup(db: DbSession) -> dict:
    """Full JSON backup of every row in the database."""
    categories = list(db.scalars(select(Category)))
    habits = list(db.scalars(select(Habit)))
    records = list(db.scalars(select(HabitRecord)))
    habit_map = {h.id: h.name for h in habits}

    return {
        "app": "ActionLog",
        "format": "actionlog-backup",
        "version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "categories": [{"id": c.id, "name": c.name} for c in categories],
        "habits": [
            {
                "name": h.name,
                "description": h.description or "",
                "category": h.category_name,
                "tracking_type": h.tracking_type,
                "target_value": h.target_value,
                "target_unit": h.target_unit or "",
                "schedule_type": h.schedule_type,
                "weekdays": h.weekday_list,
                "priority": h.priority or "medium",
                "parts": h.part_list,
                "created_at": h.created_at.isoformat() if h.created_at else None,
                "is_archived": bool(h.is_archived),
                "is_demo": bool(h.is_demo),
            }
            for h in habits
        ],
        "records": [
            {
                "habit": habit_map.get(r.habit_id),
                "date": r.date.isoformat(),
                "status": r.status,
                "value": r.value,
                "target_value": r.target_value,
                "parts_done": r.parts_done_list,
                "notes": r.notes or "",
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                "is_demo": bool(r.is_demo),
            }
            for r in records
        ],
        "counts": {
            "categories": len(categories),
            "habits": len(habits),
            "records": len(records),
        },
    }


@router.get("/api/backup")
def api_backup(db: DbSession):
    """Download a complete JSON backup."""
    payload = build_backup(db)
    stamp = date.today().isoformat()
    filename = f"actionlog_backup_{stamp}.json"
    return Response(
        content=json.dumps(payload, indent=2).encode("utf-8"),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
