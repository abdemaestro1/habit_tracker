"""Reports routes: report page, JSON API, CSV export, JSON backup."""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, timezone

from flask import Blueprint, jsonify, render_template, request, send_file

from models import db_session
from models.habit import Habit
from models.habit_record import HabitRecord, STATUS_LABELS
from services.date_utils import PERIOD_PRESETS, PeriodError, resolve_period
from services.reports import build_report

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/reports")
def page():
    return render_template("reports.html", period_presets=PERIOD_PRESETS)


def _load_data():
    """Resolve the requested period and load habits/records for it."""
    period_id = request.args.get("period")
    start = request.args.get("start")
    end = request.args.get("end")
    if not period_id:
        period_id = "custom" if (start or end) else "last_30_days"
    period = resolve_period(period_id, start=start, end=end)

    habits = db_session.query(Habit).filter(Habit.is_archived.is_(False)).all()
    habit_ids = [h.id for h in habits]
    records = []
    if habit_ids:
        records = (
            db_session.query(HabitRecord)
            .filter(HabitRecord.habit_id.in_(habit_ids))
            .all()
        )
    return period, habits, records


@reports_bp.route("/api/report")
def api_report():
    try:
        period, habits, records = _load_data()
    except PeriodError as exc:
        return jsonify({"errors": [str(exc)]}), 400

    report = build_report(
        period_id=period["id"],
        start=period["start"],
        end=period["end"],
        habits=habits,
        records=records,
    )
    return jsonify(report)


@reports_bp.route("/reports/export.csv")
def export_csv():
    """CSV export of every record inside the selected period."""
    try:
        period, habits, records = _load_data()
    except PeriodError as exc:
        return jsonify({"errors": [str(exc)]}), 400

    habit_map = {h.id: h for h in habits}
    rows = [
        r
        for r in records
        if period["start"] <= r.date <= period["end"]
    ]
    rows.sort(key=lambda r: (r.date, habit_map.get(r.habit_id).name.lower()
                             if habit_map.get(r.habit_id) else ""))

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
        writer.writerow(
            [
                record.date.isoformat(),
                habit.name,
                habit.category_name,
                habit.tracking_type,
                STATUS_LABELS.get(record.status, record.status),
                "" if record.value is None else record.value,
                "" if (record.target_value or habit.target_value) is None
                else (record.target_value if record.target_value is not None
                      else habit.target_value),
                habit.target_unit or "",
                (record.notes or "").replace("\n", " ").strip(),
                record.created_at.isoformat() if record.created_at else "",
                record.updated_at.isoformat() if record.updated_at else "",
            ]
        )

    filename = f"actionlog_{period['start'].isoformat()}_{period['end'].isoformat()}.csv"
    data = buffer.getvalue().encode("utf-8-sig")  # BOM keeps Excel happy
    return send_file(
        io.BytesIO(data),
        mimetype="text/csv",
        as_attachment=True,
        download_name=filename,
    )


def build_backup():
    """Full JSON backup of every row in the database."""
    from models.habit import Category

    categories = db_session.query(Category).all()
    habits = db_session.query(Habit).all()
    records = db_session.query(HabitRecord).all()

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
                "created_at": h.created_at.isoformat() if h.created_at else None,
                "is_archived": bool(h.is_archived),
                "is_demo": bool(h.is_demo),
            }
            for h in habits
        ],
        "records": [
            {
                "habit": (db_session.get(Habit, r.habit_id).name
                          if db_session.get(Habit, r.habit_id) else None),
                "date": r.date.isoformat(),
                "status": r.status,
                "value": r.value,
                "target_value": r.target_value,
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


@reports_bp.route("/api/backup")
def api_backup():
    """Download a complete JSON backup."""
    payload = build_backup()
    buffer = io.BytesIO(json.dumps(payload, indent=2).encode("utf-8"))
    stamp = date.today().isoformat()
    return send_file(
        buffer,
        mimetype="application/json",
        as_attachment=True,
        download_name=f"actionlog_backup_{stamp}.json",
    )
