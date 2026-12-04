"""Isolated read-only native HTTP review. Never opens an existing instance database."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import closing
import os
from pathlib import Path
import re
import sqlite3
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from database_manager import MetricsDatabase, SCHEMA_VERSION
from strata_telemetry import NativeCollector, validate_endpoint


def review_path(root, name, resume):
    if not re.fullmatch(r"S05_[A-Za-z0-9_-]{1,48}", name):
        raise ValueError("Use a new S05_ review name")
    # Canonicalize the trusted checkout root first: Windows TEMP can use an
    # 8.3 short-name alias even when no directory is redirected.
    root = root.resolve(strict=True)
    parent = root / "instances" / name / "data"
    path = parent / "metrics.s05-review.db"
    # Refuse any link/reparse redirection BELOW the trusted root, even a
    # junction that resolves back inside the checkout. Broken links fail too.
    for candidate in (root / "instances", root / "instances" / name, parent, path):
        if candidate.is_symlink() or candidate.is_junction() or candidate.resolve() != candidate:
            raise ValueError("Review destination must not be redirected")
    if resume:
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Missing or linked review database")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
            if conn.execute("PRAGMA user_version").fetchone()[0] not in (11, SCHEMA_VERSION):
                raise ValueError("Not an S05 review database")
            marker = conn.execute("SELECT name FROM s05_review_identity").fetchall()
            if marker != [(name,)]:
                raise ValueError("Not this S05 review database")
    else:
        parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb"):
            pass
    return path


async def run(args, key):
    endpoint = validate_endpoint(args.endpoint)
    if not endpoint.startswith(("http://127.0.0.1:", "http://localhost:", "http://[::1]:")):
        raise ValueError("Review requires a direct loopback HTTP endpoint")
    path = review_path(ROOT, args.name, args.resume)
    db = MetricsDatabase(path, ROOT / "src" / "init_db.sql", machine_id="unknown")
    if not args.resume:
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("CREATE TABLE s05_review_identity (name TEXT PRIMARY KEY)")
            conn.execute("INSERT INTO s05_review_identity VALUES (?)", (args.name,))
    sid = str(uuid.uuid4())
    db.register_attachment(sid, "strata", endpoint)
    collector = NativeCollector(db, sid, endpoint, {"authorization": "Bearer " + key},
                                interval=args.interval)
    stop = asyncio.Event()
    print(f"Review database: {path}", flush=True)
    observed = False
    def report(route, outcome, inserted):
        nonlocal observed
        if route.startswith("/metrics") and outcome in ("ok", "partial"):
            observed = True
        print(f"{route}: {outcome}; new native requests: {inserted}", flush=True)
    timer = asyncio.get_running_loop().call_later(args.seconds, stop.set)
    try:
        await collector.run(stop, report=report)
    finally:
        timer.cancel()
        db.record_backend_event(sid, "attachment_closed", source="s05_review")
    if not observed:
        raise ValueError("No usable metrics observation in this review")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="S05_Speedy")
    parser.add_argument("--endpoint", default="http://127.0.0.1:8080")
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--interval", type=int, default=60)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    key = os.environ.get("STRATA_NATIVE_KEY")
    if not key or key.strip() != key or "\r" in key or "\n" in key:
        parser.error("Set STRATA_NATIVE_KEY in this shell; never pass it on the command line")
    if not 15 <= args.seconds <= 3600 or not 15 <= args.interval <= 3600:
        parser.error("seconds and interval must be 15..3600")
    try:
        asyncio.run(run(args, key))
    except KeyboardInterrupt:
        return 130
    except (ValueError, OSError, sqlite3.Error):
        print("Review refused or failed; verify the isolated review name, database and endpoint.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
