"""SQLite -> PostgreSQL parity gate (row-for-row, column-by-column).

Unlike the importer's built-in checksum (which is a fast whole-table hash),
this script compares every row explicitly and reports the exact table, row
and column that differs, so a failed migration is diagnosable rather than
just "checksum mismatch".

Both sides are normalised into a canonical form first, because SQLite and
PostgreSQL legitimately represent the same value differently:

  * SQLite stores booleans as 0/1 integers; PostgreSQL as true/false.
  * SQLite stores datetimes as TEXT ('2026-11-23 11:55:03.323063');
    PostgreSQL returns datetime objects.
  * SQLite has no native FLOAT/DOUBLE distinction (REAL affinity).
  * SQLite auto-names unique indexes (sqlite_autoindex_*); PostgreSQL uses
    the explicit constraint name from the model.

After normalisation, values must be identical. Any remaining difference is a
real data-integrity problem and fails the gate with a non-zero exit code.

Usage:
    python -m scripts.verify_parity --source ../actionlog.db \
        --database-url postgresql+psycopg://...

Without --database-url the ACTIONLOG_DATABASE_URL env var is used.
Exit codes: 0 = parity, 1 = mismatch, 2 = usage/environment error.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

# Legacy tables copied by the importer, with their columns (no SELECT *).
# (Run with the backend root on sys.path, e.g. from backend/: python -m scripts.verify_parity)
if __package__ in (None, ""):
    from import_sqlite import TABLES
else:
    from scripts.import_sqlite import TABLES

# Columns that hold booleans in PostgreSQL but 0/1 integers in SQLite.
BOOL_COLUMNS = {"is_archived", "is_demo"}
# Columns that hold dates/times.
DATETIME_COLUMNS = {"created_at", "updated_at", "completed_at",
                    "fired_at", "delivered_at", "snooze_until", "read_at",
                    "dismissed_at", "remind_time"}
DATE_COLUMNS = {"date", "start_date", "deadline", "remind_date", "repeat_until",
                "scheduled_for"}

# Columns introduced by the new app after the legacy schema was frozen.
# They exist only in PostgreSQL by design, so the schema comparison must not
# flag them as drift (legacy columns still have to match exactly).
NEW_ONLY_COLUMNS = {
    "habits": {"priority", "parts"},
    "habit_records": {"parts_done"},
}


def canonical(value, column: str):
    """Normalise a value from either database into a comparable form."""
    if value is None:
        return None

    if column in BOOL_COLUMNS:
        # SQLite 0/1 <-> PostgreSQL true/false.
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "t", "yes")
        return bool(value)

    if column in DATE_COLUMNS or column in DATETIME_COLUMNS:
        # Both sides must end up as an ISO-8601 string.
        if isinstance(value, datetime):
            # Compare at microsecond precision; drop trailing zeros so
            # '11:55:03.323063' and datetime(2026,11,23,11,55,3,323063) match.
            return value.isoformat(sep=" ")
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, str):
            return value.strip()
        return str(value)

    if isinstance(value, float) and value == int(value):
        # 100.0 and 100 are the same recorded quantity.
        return float(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return value


def read_sqlite_rows(source: Path) -> dict[str, list[dict]]:
    """Read every legacy table from SQLite (read-only)."""
    import sqlite3

    if not source.exists():
        raise SystemExit(f"Source database not found: {source}")

    con = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        existing = {
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        data: dict[str, list[dict]] = {}
        for table, columns in TABLES.items():
            if table not in existing:
                data[table] = []
                continue
            cols = ", ".join(columns)
            data[table] = [dict(r) for r in con.execute(f"SELECT {cols} FROM {table}")]
        return data
    finally:
        con.close()


def read_pg_rows(engine, table: str, columns: list[str]) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {', '.join(columns)} FROM {table} ORDER BY id")
        ).mappings()
        return [dict(r) for r in rows]


def compare_table(
    table: str, columns: list[str], source_rows: list[dict], target_rows: list[dict]
) -> list[str]:
    """Return a list of human-readable problems (empty == parity)."""
    problems: list[str] = []

    if len(source_rows) != len(target_rows):
        problems.append(
            f"{table}: row count mismatch (sqlite={len(source_rows)}, "
            f"postgres={len(target_rows)})"
        )

    src_by_id = {r.get("id"): r for r in source_rows}
    tgt_by_id = {r.get("id"): r for r in target_rows}

    for row_id in sorted(set(src_by_id) | set(tgt_by_id), key=str):
        a, b = src_by_id.get(row_id), tgt_by_id.get(row_id)
        if a is None:
            problems.append(f"{table}: id={row_id} exists only in PostgreSQL")
            continue
        if b is None:
            problems.append(f"{table}: id={row_id} exists only in SQLite")
            continue
        for col in columns:
            av, bv = canonical(a.get(col), col), canonical(b.get(col), col)
            if av != bv:
                problems.append(
                    f"{table}: id={row_id} column '{col}' differs "
                    f"(sqlite={av!r}, postgres={bv!r})"
                )
    return problems


def compare_schema(engine, source: Path) -> list[str]:
    """Compare legacy table columns + unique constraints between the two."""
    import sqlite3

    problems: list[str] = []
    con = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    insp = inspect(engine)
    try:
        for table, columns in TABLES.items():
            # Columns: name + not-null must agree.
            sq_cols = {
                r["name"]: (r["type"], bool(r["notnull"]))
                for r in con.execute(f"PRAGMA table_info({table})")
            }
            if not sq_cols:
                continue  # table absent in source (nothing to compare)
            pg_cols = {
                c["name"]: (str(c["type"]), not c["nullable"])
                for c in insp.get_columns(table)
            }
            # New-app columns are expected to exist only on the PostgreSQL
            # side; everything else must line up with the legacy DDL.
            for extra in NEW_ONLY_COLUMNS.get(table, set()):
                pg_cols.pop(extra, None)
            if set(sq_cols) != set(pg_cols):
                problems.append(
                    f"{table}: column set differs "
                    f"(sqlite-only={sorted(set(sq_cols) - set(pg_cols))}, "
                    f"postgres-only={sorted(set(pg_cols) - set(sq_cols))})"
                )
                continue
            for name in sq_cols:
                sq_notnull, pg_notnull = sq_cols[name][1], pg_cols[name][1]
                if sq_notnull != pg_notnull:
                    problems.append(
                        f"{table}.{name}: NOT NULL differs "
                        f"(sqlite={sq_notnull}, postgres={pg_notnull})"
                    )

            # Unique constraints: compare by column set, not by generated
            # index name (SQLite auto-names them).
            sq_uniques = set()
            for r in con.execute(f"PRAGMA index_list({table})"):
                if not r["unique"] or r["origin"] == "pk":
                    continue
                cols = tuple(
                    c["name"]
                    for c in con.execute(f"PRAGMA index_info({r['name']})")
                )
                sq_uniques.add(cols)
            pg_uniques = {
                tuple(ix["column_names"])
                for ix in insp.get_indexes(table)
                if ix["unique"]
            }
            # Also include named UniqueConstraints (e.g. uq_record_habit_date).
            for uc in insp.get_unique_constraints(table):
                pg_uniques.add(tuple(uc["column_names"]))
            if sq_uniques != pg_uniques:
                problems.append(
                    f"{table}: unique constraints differ "
                    f"(sqlite={sorted(sq_uniques)}, postgres={sorted(pg_uniques)})"
                )
    finally:
        con.close()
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
        "--skip-schema",
        action="store_true",
        help="Skip the schema comparison (data only).",
    )
    args = parser.parse_args(argv)

    if not args.database_url:
        # Default to the database the app itself uses (ACTIONLOG_DATABASE_URL
        # or the built-in SQLite file), so no env var is required.
        from app.core.config import settings

        args.database_url = settings.database_url
    if not args.source.exists():
        print(f"ERROR: source not found: {args.source}", file=sys.stderr)
        return 2

    print(f"Source (read-only): {args.source}")
    source_rows = read_sqlite_rows(args.source)

    engine = create_engine(args.database_url)
    problems: list[str] = []

    if not args.skip_schema:
        print("Comparing schema...")
        problems.extend(compare_schema(engine, args.source))

    print("Comparing rows...")
    for table, columns in TABLES.items():
        rows = source_rows.get(table, [])
        target_rows = read_pg_rows(engine, table, columns)
        table_problems = compare_table(table, columns, rows, target_rows)
        status = "OK" if not table_problems else "MISMATCH"
        print(f"  {table}: {len(rows)} sqlite / {len(target_rows)} postgres -> {status}")
        problems.extend(table_problems)

    engine.dispose()

    if problems:
        print("\nPARITY GATE FAILED:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1

    print("\nPARITY GATE PASSED: schema and every legacy row match.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
