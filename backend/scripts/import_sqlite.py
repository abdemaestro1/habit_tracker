"""Import the legacy SQLite database into PostgreSQL.

Safety rules (spec section 3/17):
  * The source SQLite file is opened READ-ONLY and never modified.
  * The import is idempotent: re-running it never duplicates rows
    (primary keys are preserved, conflicts are skipped).
  * Row counts and per-table checksums are verified before reporting
    success; any mismatch aborts with a non-zero exit code.

Usage:
    python -m scripts.import_sqlite --source ../actionlog.db \
        --database-url postgresql+psycopg://...

Without --database-url the ACTIONLOG_DATABASE_URL env var is used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import create_engine, select, text

# Columns copied from each legacy table (explicit lists — no SELECT *).
TABLES: dict[str, list[str]] = {
    "categories": ["id", "name"],
    "habits": [
        "id",
        "name",
        "description",
        "category_id",
        "tracking_type",
        "target_value",
        "target_unit",
        "schedule_type",
        "weekdays",
        "created_at",
        "is_archived",
        "is_demo",
    ],
    "habit_records": [
        "id",
        "habit_id",
        "date",
        "status",
        "value",
        "target_value",
        "notes",
        "created_at",
        "updated_at",
        "is_demo",
    ],
}

# New tables added by the migration — left empty on import.
NEW_TABLES = (
    "goals",
    "goal_habits",
    "milestones",
    "reminders",
    "reminder_events",
    "notifications",
)


def read_sqlite(source: Path) -> dict[str, list[dict]]:
    """Read every legacy table from the SQLite file (read-only)."""
    import sqlite3

    if not source.exists():
        raise SystemExit(f"Source database not found: {source}")

    uri = f"file:{source.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        existing = {
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        data: dict[str, list[dict]] = {}
        for table, columns in TABLES.items():
            if table not in existing:
                data[table] = []
                continue
            cols = ", ".join(columns)
            rows = [dict(r) for r in con.execute(f"SELECT {cols} FROM {table}")]
            # SQLite stores booleans as 0/1 integers; normalise to bool so
            # checksums compare equal against PostgreSQL's boolean type.
            for row in rows:
                for col in ("is_archived", "is_demo"):
                    if col in row and row[col] is not None:
                        row[col] = bool(row[col])
            data[table] = rows
        return data
    finally:
        con.close()


def normalise(value):
    """Coerce SQLite values into types PostgreSQL accepts."""
    if isinstance(value, str) and len(value) >= 10 and value[4] == "-":
        # SQLite stores datetimes as TEXT; SQLAlchemy models expect datetimes.
        for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(value, fmt)
                # DATE columns must stay dates.
                return parsed
            except ValueError:
                continue
    return value


def import_rows(engine, data: dict[str, list[dict]]) -> dict[str, int]:
    """Insert rows preserving primary keys; skip conflicts (idempotent)."""
    # Dialect-specific INSERT ... ON CONFLICT DO NOTHING (PostgreSQL).
    from sqlalchemy.dialects.postgresql import insert

    # Map legacy table names to their SQLAlchemy Table objects.
    from app.core.database import Base

    tables = {name: Base.metadata.tables[name] for name in TABLES}

    imported: dict[str, int] = {}
    with engine.begin() as conn:
        for table, rows in data.items():
            if not rows:
                imported[table] = 0
                continue
            columns = TABLES[table]
            payload = []
            for row in rows:
                record = {}
                for col in columns:
                    value = row.get(col)
                    if col in ("created_at", "updated_at") and value is not None:
                        value = normalise(value)
                    if col == "date" and value is not None:
                        value = (
                            date.fromisoformat(value)
                            if isinstance(value, str)
                            else value
                        )
                    if col in ("is_archived", "is_demo") and value is not None:
                        value = bool(value)
                    record[col] = value
                payload.append(record)

            # ON CONFLICT DO NOTHING keeps the import idempotent while
            # preserving original primary keys. psycopg reports rowcount=-1
            # for conflict-skipping batches, so measure the delta instead.
            before = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar()
            stmt = insert(tables[table]).values(payload)
            stmt = stmt.on_conflict_do_nothing(index_elements=["id"])
            conn.execute(stmt)
            after = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar()
            imported[table] = after - before
    return imported


def checksum(rows: list[dict], columns: list[str]) -> str:
    """Order-independent checksum over the given columns."""
    hasher = hashlib.sha256()
    for row in sorted(rows, key=lambda r: (r.get("id") or 0)):
        for col in columns:
            value = row.get(col)
            if isinstance(value, datetime):
                value = value.isoformat(sep=" ")
            elif isinstance(value, date):
                value = value.isoformat()
            hasher.update(repr(value).encode("utf-8"))
            hasher.update(b"|")
        hasher.update(b"\n")
    return hasher.hexdigest()


def verify(engine, data: dict[str, list[dict]]) -> list[str]:
    """Compare row counts + checksums between source and target."""
    problems: list[str] = []
    for table, columns in TABLES.items():
        source_rows = data[table]
        with engine.connect() as conn:
            target_count = conn.execute(
                text(f"SELECT count(*) FROM {table}")
            ).scalar()
            target_rows = [
                dict(r)
                for r in conn.execute(
                    text(f"SELECT {', '.join(columns)} FROM {table}")
                ).mappings()
            ]

        if len(source_rows) != target_count:
            problems.append(
                f"{table}: row count mismatch (source={len(source_rows)}, "
                f"target={target_count})"
            )
            continue

        src_sum = checksum(source_rows, columns)
        tgt_sum = checksum(target_rows, columns)
        if src_sum != tgt_sum:
            # Find the first differing row for a useful message.
            src_by_id = {r.get("id"): r for r in source_rows}
            tgt_by_id = {r.get("id"): r for r in target_rows}
            detail = ""
            for row_id in sorted(set(src_by_id) | set(tgt_by_id), key=str):
                a, b = src_by_id.get(row_id), tgt_by_id.get(row_id)
                if a is None or b is None:
                    detail = f" (row id={row_id} missing on one side)"
                    break
                for col in columns:
                    av, bv = a.get(col), b.get(col)
                    if isinstance(av, datetime) or isinstance(bv, datetime):
                        av, bv = str(av), str(bv)
                    if isinstance(av, date) or isinstance(bv, date):
                        av, bv = str(av), str(bv)
                    if av != bv and str(av) != str(bv):
                        detail = f" (row id={row_id} column {col}: {av!r} != {bv!r})"
                        break
                if detail:
                    break
            problems.append(f"{table}: checksum mismatch{detail}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "actionlog.db",
        help="Path to the legacy SQLite database (opened read-only).",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Target SQLAlchemy URL (default: the app's configured database).",
    )
    parser.add_argument(
        "--skip-verify",
        action="store_true",
        help="Skip the post-import parity check (not recommended).",
    )
    args = parser.parse_args(argv)

    if not args.database_url:
        # Default to the database the app itself uses (ACTIONLOG_DATABASE_URL
        # or the built-in SQLite file), so no env var is required.
        from app.core.config import settings

        args.database_url = settings.database_url
    if args.database_url.startswith("sqlite"):
        target_path = Path(args.database_url.split("///")[-1]).resolve()
        if target_path == args.source.resolve():
            print(
                "ERROR: source and target are the same file "
                f"({target_path}).",
                file=sys.stderr,
            )
            return 2

    print(f"Reading source (read-only): {args.source}")
    data = read_sqlite(args.source)
    for table, rows in data.items():
        print(f"  {table}: {len(rows)} rows in source")

    engine = create_engine(args.database_url)

    # Ensure the target schema exists (Alembic in production; create_all for
    # the one-shot import / dev bootstrap).
    import sys as _sys

    _sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app import models  # noqa: F401  (registers metadata)
    from app.core.database import Base

    Base.metadata.create_all(engine)

    print("Importing (idempotent, primary keys preserved)...")
    imported = import_rows(engine, data)
    for table, count in imported.items():
        print(f"  {table}: +{count} rows inserted")

    if args.skip_verify:
        print("Verification skipped (--skip-verify).")
        return 0

    print("Verifying parity...")
    problems = verify(engine, data)
    if problems:
        print("IMPORT VERIFICATION FAILED:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    # Report the new-module tables (expected empty after import).
    with engine.connect() as conn:
        for table in NEW_TABLES:
            try:
                count = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar()
                print(f"  {table}: {count} rows (new table)")
            except Exception:
                print(f"  {table}: not created yet")

    print("OK: all legacy rows imported and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
