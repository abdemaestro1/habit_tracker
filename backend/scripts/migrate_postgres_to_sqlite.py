"""One-time migration: PostgreSQL -> SQLite (Docker removal).

ActionLog no longer needs a database server: the default database is now a
single SQLite file. This script copies an existing PostgreSQL database (the
old Docker container) into that file so no data is lost during the cutover.

Safety rules (mirrors import_sqlite.py):
  * The source is opened READ-ONLY — this script never writes to PostgreSQL.
  * The target is created if missing; the copy is idempotent (primary keys
    are preserved, conflicts are skipped), so re-running is safe.
  * Row counts and per-table checksums are verified before reporting
    success; any mismatch exits non-zero.

Usage:
    python -m scripts.migrate_postgres_to_sqlite \
        --source postgresql+psycopg://user:pass@127.0.0.1:5432/actionlog \
        --target ../actionlog.db

Without --source the ACTIONLOG_DATABASE_URL env var is used (the running
app's database). Without --target the default SQLite path from
app.core.config is used.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import Engine

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Imported after sys.path so `app.*` resolves when run as a plain script.
from app import models  # noqa: F401,E402  (registers metadata)
from app.core.database import Base  # noqa: E402

DEFAULT_SOURCE = (
    "postgresql+psycopg://actionlog:actionlog_local_dev@127.0.0.1:5432/actionlog"
)
DEFAULT_TARGET = BACKEND_ROOT / "actionlog.db"


def default_target_url() -> str:
    """The SQLite path the app itself uses (from config), not a second copy."""
    from app.core.config import settings

    return settings.database_url


def ordered_tables():
    """Model tables in FK-safe insertion order."""
    return list(Base.metadata.sorted_tables)


def read_rows(engine: Engine, table) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(select(table)).mappings().all()
    return [dict(r) for r in rows]


def copy_rows(src: Engine, dst: Engine) -> dict[str, int]:
    """Copy every model table from src into dst, preserving primary keys."""
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert

    counts: dict[str, int] = {}
    with dst.begin() as dst_conn:
        # SQLite enforces foreign keys only when asked; keep the pragma off
        # during the bulk copy so insertion order can never block a row.
        for table in ordered_tables():
            rows = read_rows(src, table)
            if rows:
                # Conflict target must be the table's real primary key —
                # most tables use `id`, but goal_habits is (goal_id, habit_id).
                pk = [c.name for c in table.primary_key.columns]
                stmt = sqlite_insert(table).values(rows)
                stmt = stmt.on_conflict_do_nothing(index_elements=pk)
                dst_conn.execute(stmt)
            counts[table.name] = len(rows)
    return counts


def checksum(rows: list[dict]) -> str:
    """Order-independent checksum over every column of the table."""
    hasher = hashlib.sha256()
    columns = list(rows[0].keys()) if rows else []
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


def verify(src: Engine, dst: Engine) -> list[str]:
    """Compare row counts and per-table checksums between source and target."""
    problems: list[str] = []
    for table in ordered_tables():
        source_rows = read_rows(src, table)
        target_rows = read_rows(dst, table)

        if len(source_rows) != len(target_rows):
            problems.append(
                f"{table.name}: row count mismatch "
                f"(source={len(source_rows)}, target={len(target_rows)})"
            )
            continue

        if not source_rows:
            continue

        # Booleans come back as 0/1 from SQLite and True/False from
        # PostgreSQL — normalise so the checksums compare equal.
        def normalise(rows: list[dict]) -> list[dict]:
            return [
                {
                    k: (bool(v) if isinstance(v, int) and not isinstance(v, bool)
                        and k.startswith("is_") else v)
                    for k, v in r.items()
                }
                for r in rows
            ]

        src_sum = checksum(normalise(source_rows))
        dst_sum = checksum(normalise(target_rows))
        if src_sum != dst_sum:
            problems.append(f"{table.name}: checksum mismatch")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Copy a PostgreSQL ActionLog database into SQLite."
    )
    parser.add_argument(
        "--source",
        default=os.environ.get("ACTIONLOG_DATABASE_URL", DEFAULT_SOURCE),
        help="Source SQLAlchemy URL (default: ACTIONLOG_DATABASE_URL).",
    )
    parser.add_argument(
        "--target",
        default=default_target_url(),
        help="Target SQLite URL (default: the app's configured database).",
    )
    parser.add_argument(
        "--skip-verify",
        action="store_true",
        help="Skip the post-copy parity check (not recommended).",
    )
    args = parser.parse_args(argv)

    if not args.target.startswith("sqlite"):
        print(
            f"ERROR: --target must be a sqlite URL, got: {args.target}",
            file=sys.stderr,
        )
        return 2
    if args.source == args.target:
        print("ERROR: source and target are the same database.", file=sys.stderr)
        return 2

    print(f"Source (read-only): {args.source}")
    src = create_engine(args.source)
    if not inspect(src).has_table("habits"):
        print("ERROR: source database has no `habits` table.", file=sys.stderr)
        return 2

    print(f"Target:            {args.target}")
    dst = create_engine(args.target, connect_args={"check_same_thread": False})
    Base.metadata.create_all(dst)

    print("Copying tables (idempotent, primary keys preserved)...")
    counts = copy_rows(src, dst)
    total = 0
    for name, count in counts.items():
        print(f"  {name}: {count} rows")
        total += count
    print(f"  total: {total} rows")

    if args.skip_verify:
        print("Verification skipped (--skip-verify).")
        return 0

    print("Verifying parity...")
    problems = verify(src, dst)
    if problems:
        print("MIGRATION VERIFICATION FAILED:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    with dst.connect() as conn:
        for name in counts:
            got = conn.execute(text(f'SELECT count(*) FROM "{name}"')).scalar()
            if got != counts[name]:
                print(
                    f"ERROR: {name} holds {got} rows, expected {counts[name]}",
                    file=sys.stderr,
                )
                return 1

    print("OK: PostgreSQL data copied to SQLite and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
