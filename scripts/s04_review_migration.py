"""Offline S04 acceptance: migrate only a new SQLite backup, never the source."""
from __future__ import annotations

import argparse
from contextlib import closing
from itertools import zip_longest
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from database_manager import MetricsDatabase, SCHEMA_VERSION  # noqa: E402


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def version(conn):
    return conn.execute("PRAGMA user_version").fetchone()[0]


def integrity(conn):
    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")


def historical_tables(conn):
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    )]


def rows(conn, table, columns):
    selected = ", ".join(quote(col) for col in columns)
    # Deterministic order even for historical tables without a primary key.
    return conn.execute(f"SELECT {selected} FROM {quote(table)} ORDER BY {selected}")


def verify_history(source, migrated):
    """Compare every original column and row, not just counts."""
    missing = object()
    counts = {}
    for table in historical_tables(source):
        columns = [r[1] for r in source.execute(f"PRAGMA table_info({quote(table)})")]
        if not columns:
            raise ValueError(f"No columns for historical table {table}")
        count = 0
        for before, after in zip_longest(
            rows(source, table, columns), rows(migrated, table, columns), fillvalue=missing
        ):
            if before != after:
                raise ValueError(f"Historical content mismatch in {table}")
            count += 1
        counts[table] = count
    return counts


def review(source_path, destination_path):
    source_path = Path(source_path)
    destination_path = Path(destination_path)
    if not source_path.is_file():
        raise ValueError("Source SQLite file does not exist")
    if source_path.resolve() == destination_path.resolve():
        raise ValueError("Source and destination must differ")
    with closing(readonly(source_path)) as source:
        source.execute("BEGIN")  # Pin the source snapshot for the entire comparison.
        before_version = version(source)
        if before_version not in (8, 9):
            raise ValueError(f"Expected staged historical v8/v9, observed v{before_version}")
        integrity(source)
        original_fk = sorted(source.execute("PRAGMA foreign_key_check").fetchall(), key=repr)
        # Exclusive creation: never truncate or reuse any destination, even on failure.
        with destination_path.open("xb"):
            pass
        with closing(sqlite3.connect(destination_path)) as destination:
            source.backup(destination)
        db = MetricsDatabase(destination_path, ROOT / "src" / "init_db.sql")
        with closing(readonly(destination_path)) as migrated:
            integrity(migrated)
            if version(migrated) != SCHEMA_VERSION:
                raise ValueError("Unexpected migrated version")
            counts = verify_history(source, migrated)
            if sorted(migrated.execute("PRAGMA foreign_key_check").fetchall(), key=repr) != original_fk:
                raise ValueError("Migration changed historical foreign-key violations")
            new_tables = set(historical_tables(migrated)) - set(historical_tables(source))
            for table in new_tables:
                if migrated.execute(f"SELECT COUNT(*) FROM {quote(table)}").fetchone()[0]:
                    raise ValueError(f"Invented historical rows in {table}")
            schema = migrated.execute("SELECT * FROM sqlite_master ORDER BY name").fetchall()
        # Re-open through the exact application path, then verify idempotence.
        MetricsDatabase(db.db_path, db.sql_file)
        with closing(readonly(destination_path)) as migrated:
            integrity(migrated)
            verify_history(source, migrated)
            if migrated.execute("SELECT * FROM sqlite_master ORDER BY name").fetchall() != schema:
                raise ValueError("Migration is not idempotent")
            for view in ("v_engine_requests", "v_engine_sessions", "v_engine_runs",
                         "v_engine_model_config", "v_engine_inference_metrics",
                         "v_engine_lifecycle", "v_engine_configuration"):
                migrated.execute(f"SELECT * FROM {view} LIMIT 1").fetchall()
        return before_version, counts, len(original_fk)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Offline staged metrics.db")
    parser.add_argument("--destination", type=Path, required=True, help="New review-only DB")
    args = parser.parse_args()
    try:
        old, counts, violations = review(args.source, args.destination)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"S04 review failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        print("Do not use any partially created review destination.", file=sys.stderr)
        return 1
    print(f"SQLite v{old} -> v{SCHEMA_VERSION}; integrity ok; idempotent")
    print("Every original table/column/row verified unchanged:")
    for table, count in counts.items():
        print(f"  {table}: {count}")
    print(f"Pre-existing foreign-key violations preserved: {violations}")
    print("New provenance tables empty; all S04 views readable.")
    print("Original database opened read-only. No engine started.")
    print(f"Review DB: {args.destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
