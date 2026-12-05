"""Build a fresh DataGrip review database from read-only Speedy snapshots."""

import argparse
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from metrics_backup import ROOT, digest, ordinary, publish_file, scratch
from s04_review_migration import SCHEMA_VERSION, MetricsDatabase, integrity, quote, readonly, verify_history
from stage_legacy_instance import online_copy

LEGACY = (
    "execution_runs",
    "serve_model_instances",
    "metrics_bench",
    "metrics_eval",
    "metrics_serve",
    "metrics_lifecycle",
    "metrics_proxy_requests",
)
CATALOG = """
CREATE TABLE history_review_sources (
    source TEXT PRIMARY KEY, path TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL, source_schema INTEGER,
    registered_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE history_review_tables (
    source TEXT REFERENCES history_review_sources, original_table TEXT, review_table TEXT,
    source_rows INTEGER NOT NULL, id_offset INTEGER, original_ddl TEXT,
    PRIMARY KEY(source,original_table)
);
"""


def tables(db, schema):
    return dict(
        db.execute(
            f"SELECT name, sql FROM {schema}.sqlite_schema "
            "WHERE type='table' AND name NOT GLOB 'sqlite_*' ORDER BY name"
        )
    )


def columns(db, schema, table):
    return [r[1] for r in db.execute(f"PRAGMA {schema}.table_info({quote(table)})")]


def count(db, table):
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def register(db, label, source, image):
    schema = db.execute("PRAGMA incoming.user_version").fetchone()[0]
    db.execute(
        "INSERT INTO history_review_sources(source,path,snapshot_sha256,source_schema) VALUES(?,?,?,?)",
        (label, str(source), digest(image), schema),
    )
    return schema


def record(db, label, table, target, rows, offset, ddl):
    db.execute(
        "INSERT INTO history_review_tables VALUES(?,?,?,?,?,?)", (label, table, target, rows, offset, ddl)
    )


def check_copy(db, source_query, target_query):
    # Both projections contain a unique source PK or rowid. Counts are checked separately.
    if db.execute(f"{source_query} EXCEPT {target_query} LIMIT 1").fetchone():
        raise ValueError("Row reconciliation failed; the review database was not published")


def snapshot(source, image):
    ordinary(source)
    if not source.is_file():
        raise ValueError(f"Missing source: {source}")
    print(f"Snapshot: {source}", flush=True)
    online_copy(source, image)
    with closing(sqlite3.connect(image)) as copy:
        copy.execute("PRAGMA journal_mode=DELETE")
        integrity(copy)


def attach(db, image):
    db.execute("ATTACH DATABASE ? AS incoming", (image.as_uri() + "?mode=ro",))


def violations(db, schema):
    return Counter(
        (table, row, parent) for table, row, parent, _ in db.execute(f"PRAGMA {schema}.foreign_key_check")
    )


def import_legacy(db, source, image):
    if register(db, "legacy_instance", source, image) not in (8, 9, 10, 11, 12):
        raise ValueError("Expected historical Speedy_Win v8-v12; check --legacy-instance")
    schema = tables(db, "incoming")
    if not set(LEGACY) <= schema.keys():
        raise ValueError("Incomplete historical instance schema")
    for table in schema.keys() - set(LEGACY):
        if count(db, f"incoming.{quote(table)}"):
            raise ValueError(
                f"Historical instance contains additional populated table {table}; "
                "review its mapping before import"
            )
    before = violations(db, "main")
    offsets = {}
    for table in LEGACY:
        target = "main." + quote(table)
        incoming = "incoming." + quote(table)
        names = columns(db, "incoming", table)
        if set(names) - set(columns(db, "main", table)):
            raise ValueError(f"Unmapped historical columns in {table}")
        original_count = count(db, incoming)
        previous = count(db, target)
        expr = list(map(quote, names))
        offset = 0
        if table != "execution_runs":
            if db.execute(f"SELECT 1 FROM {incoming} WHERE id <= 0 LIMIT 1").fetchone():
                raise ValueError(f"Expected positive historical row IDs in {table}")
            offset = db.execute(f"SELECT max(0, coalesce(max(id),0)) FROM {target}").fetchone()[0]
            expr[names.index("id")] = f"id + {offset}"
        if "runtime_instance_id" in names:
            expr[names.index("runtime_instance_id")] = (
                f"runtime_instance_id + {offsets['serve_model_instances']}"
            )
        offsets[table] = offset
        select = f"SELECT {', '.join(expr)} FROM {incoming}"
        cols = ", ".join(map(quote, names))
        # Duplicate run UUIDs, including identical rows, require an explicit overlap decision.
        db.execute(f"INSERT INTO {target} ({cols}) {select}")
        if count(db, target) != previous + original_count:
            raise ValueError(f"Unexpected combined count for {table}")
        check_copy(db, select, f"SELECT {cols} FROM {target}")
        record(db, "legacy_instance", table, table, original_count, offset, schema[table])
    expected = before.copy()
    for (table, row, parent), n in violations(db, "incoming").items():
        expected[(table, row + offsets[table], parent)] += n
    if violations(db, "main") != expected:
        raise ValueError("Import created or silently resolved a historical foreign-key violation")


def archive_source(db, label, source, image):
    register(db, label, source, image)
    schema = tables(db, "incoming")
    if not schema.keys() & {"benchmark_runs", "metrics_bench", "metrics_serve", "server_telemetry"}:
        raise ValueError(f"Unrecognized archival metrics layout: {source}")
    for name, ddl in schema.items():
        incoming = "incoming." + quote(name)
        target_name = label + "__" + name
        target = quote(target_name)
        info = list(db.execute(f"PRAGMA incoming.table_xinfo({quote(name)})"))
        names = [r[1] for r in info]
        if (
            any(r[6] for r in info)
            or "WITHOUT ROWID" in ddl.upper()
            or "VIRTUAL TABLE" in ddl.upper()
            or "rowid" in [n.lower() for n in names]
        ):
            raise ValueError(f"Unsupported archival table layout: {source.name}/{name}")
        cols = ", ".join(map(quote, names))
        # No declared affinity: retain each SQLite value as stored. Original DDL is in the catalog.
        db.execute(f"CREATE TABLE {target} ({cols})")
        select = f"SELECT rowid, {cols} FROM {incoming}"
        db.execute(f"INSERT INTO {target} (rowid, {cols}) {select}")
        rows = count(db, incoming)
        if count(db, target) != rows:
            raise ValueError(f"Archival count mismatch: {source.name}/{name}")
        check_copy(db, select, f"SELECT rowid, {cols} FROM {target}")
        record(db, label, name, target_name, rows, None, ddl)


def make_views(db):
    # Imported legacy integer IDs are strictly above the Stage maximum at capture.
    db.execute("""CREATE VIEW v_history_review_proxy AS
        SELECT CASE WHEN p.id > t.id_offset THEN 'legacy_instance' ELSE 'strata_stage' END
               AS history_source, p.* FROM metrics_proxy_requests p
        JOIN history_review_tables t ON t.source='legacy_instance'
             AND t.original_table='metrics_proxy_requests'""")
    db.execute("""CREATE VIEW v_history_review_inventory AS
        SELECT s.source, s.path, s.source_schema, t.original_table, t.review_table,
               t.source_rows, t.id_offset FROM history_review_sources s
        JOIN history_review_tables t USING(source)""")
    # Select the same measured unit across layouts, with file provenance visible.
    selects = [
        """SELECT CASE WHEN b.id > t.id_offset THEN 'legacy_instance' ELSE 'strata_stage'
                 END AS history_source, r.timestamp, b.test_type, b.ctx_size, b.speed AS tokens_per_s
                 FROM metrics_bench b LEFT JOIN execution_runs r USING(run_id)
                 JOIN history_review_tables t ON t.source='legacy_instance'
                      AND t.original_table='metrics_bench'"""
    ]
    inference = [
        """SELECT history_source, 'proxy' AS observation, timestamp AS recorded_at,
                       prompt_tokens, completion_tokens AS output_tokens, duration AS duration_s,
                       NULL AS decode_tokens_per_s FROM v_history_review_proxy""",
        """SELECT CASE WHEN m.id > t.id_offset THEN 'legacy_instance' ELSE 'strata_stage' END,
                       'llama.cpp server',timestamp,p_tokens,g_tokens,duration,g_speed
                       FROM metrics_serve m JOIN history_review_tables t
                       ON t.source='legacy_instance' AND t.original_table='metrics_serve'""",
        """SELECT 'strata_stage','native history',started_at,prompt_tokens,output_tokens,
                       duration_s,decode_tok_s FROM backend_native_requests""",
    ]
    for label, name, target in db.execute(
        "SELECT source, original_table, review_table FROM history_review_tables WHERE id_offset IS NULL"
    ):
        # Archival labels come only from fixed names and numeric file generations.
        cols = set(columns(db, "main", target))
        if (
            name == "server_telemetry"
            and {"timestamp", "prompt_tokens", "gen_tokens", "total_duration_ms", "gen_speed_tps"} <= cols
        ):
            inference.append(
                f"SELECT '{label}','server telemetry',timestamp,prompt_tokens,gen_tokens,"
                f"total_duration_ms/1000.0,gen_speed_tps FROM {quote(target)}"
            )
        if name == "metrics_serve" and {"timestamp", "p_tokens", "g_tokens", "g_speed"} <= cols:
            inference.append(
                f"SELECT '{label}','server telemetry',timestamp,p_tokens,g_tokens,"
                f"NULL,g_speed FROM {quote(target)}"
            )
        if (
            name == "metrics_proxy_requests"
            and {"timestamp", "prompt_tokens", "completion_tokens", "duration"} <= cols
        ):
            inference.append(
                f"SELECT '{label}','proxy',timestamp,prompt_tokens,completion_tokens,"
                f"duration,NULL FROM {quote(target)}"
            )
        if (
            name == "backend_native_requests"
            and {"started_at", "prompt_tokens", "output_tokens", "duration_s", "decode_tok_s"} <= cols
        ):
            inference.append(
                f"SELECT '{label}','native history',started_at,prompt_tokens,output_tokens,"
                f"duration_s,decode_tok_s FROM {quote(target)}"
            )
        if name == "benchmark_runs" and {"timestamp", "test_type", "context_size", "speed_tps"} <= cols:
            selects.append(
                f"SELECT '{label}',timestamp,test_type,context_size,speed_tps FROM {quote(target)}"
            )
        if name == "metrics_bench" and {"run_id", "test_type", "ctx_size", "speed"} <= cols:
            runs = label + "__execution_runs"
            if {"run_id", "timestamp"} <= set(columns(db, "main", runs)):
                selects.append(
                    f"SELECT '{label}',r.timestamp,b.test_type,b.ctx_size,b.speed "
                    f"FROM {quote(target)} b LEFT JOIN {quote(runs)} r USING(run_id)"
                )
    db.execute("CREATE VIEW v_history_review_inference AS " + " UNION ALL ".join(inference))
    db.execute("CREATE VIEW v_history_review_bench AS " + " UNION ALL ".join(selects))


def build(legacy_checkout, stage, services, legacy_instance=None, previous_stage=None):
    legacy_checkout = ordinary(legacy_checkout)
    legacy = ordinary(legacy_instance or legacy_checkout / "instances" / "Speedy_Win" / "data" / "metrics.db")
    stage = ordinary(stage)
    if legacy.samefile(stage):
        raise ValueError("Select two distinct instance histories")
    extras = []
    old_data = ordinary(legacy_checkout / "data")
    if old_data.is_dir():
        for path in sorted(old_data.iterdir()):
            match = re.fullmatch(r"metrics(_v[0-9]+)?\.db", path.name, re.IGNORECASE)
            if match:
                extras.append(("root" + (match[1] or "_original").lower(), ordinary(path)))
    if previous_stage is not None:
        previous_stage = ordinary(previous_stage)
        if previous_stage.is_file() and not previous_stage.samefile(stage):
            extras.append(("previous_stage", previous_stage))
    for label, source in [("strata_stage", stage), ("legacy_instance", legacy), *extras]:
        print(f"Input [{label}] {source}", flush=True)
    services = ordinary(services)
    instances = ordinary(services / "instances")
    if not instances.is_dir():
        raise ValueError(f"Missing Services checkout instances directory: {instances}")
    folder = instances / ("S06_History_Review_" + uuid4().hex)
    destination = folder / "data" / "metrics.db"
    if (services / ".git").exists():
        subprocess.run(
            ["git", "-C", str(services), "check-ignore", "-q", "--", str(destination.relative_to(services))],
            check=True,
        )
    folder.mkdir(mode=0o700)
    destination.parent.mkdir(mode=0o700)
    with scratch(destination.parent) as work, scratch(destination.parent) as inputs:
        image = work / "metrics.db"
        incoming = inputs / "metrics.db"
        snapshot(stage, incoming)
        with closing(readonly(incoming)) as original, closing(sqlite3.connect(image)) as out:
            if original.execute("PRAGMA user_version").fetchone()[0] not in (8, 9, 10, 11, 12):
                raise ValueError("Expected a v8-v12 Stage instance database")
            if "history_review_sources" in tables(original, "main"):
                raise ValueError("A combined trial cannot be used as the Stage source")
            if original.execute("SELECT 1 FROM sqlite_schema WHERE type='trigger' LIMIT 1").fetchone():
                raise ValueError(
                    "Stage contains custom triggers. Review their insert effects before importing"
                )
            original.backup(out)
        MetricsDatabase(image, ROOT / "src/init_db.sql")  # upgrade only the disposable Stage copy
        with closing(sqlite3.connect(image.as_uri() + "?mode=rw", uri=True)) as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("PRAGMA foreign_keys=OFF")  # compare original and final violations explicitly
            with closing(readonly(incoming)) as original:
                verify_history(original, db)
                if violations(original, "main") != violations(db, "main"):
                    raise ValueError("Stage copy migration changed historical foreign keys")
            db.executescript(CATALOG)
            attach(db, incoming)
            with db:
                register(db, "strata_stage", stage, incoming)
                for name, ddl in tables(db, "incoming").items():
                    record(db, "strata_stage", name, name, count(db, "incoming." + quote(name)), 0, ddl)
            db.execute("DETACH incoming")
            for label, source in [("legacy_instance", legacy), *extras]:
                incoming.unlink()
                snapshot(source, incoming)
                attach(db, incoming)
                with db:
                    if label == "legacy_instance":
                        import_legacy(db, source, incoming)
                    else:
                        archive_source(db, label, source, incoming)
                db.execute("DETACH incoming")
            make_views(db)
            for source_label in ("strata_stage", "legacy_instance"):
                measured = db.execute(
                    """SELECT coalesce(sum(source_rows), 0) FROM history_review_tables
                    WHERE source=? AND original_table IN ('metrics_serve','metrics_proxy_requests',
                    'metrics_bench','metrics_eval','backend_native_requests','backend_metric_samples')""",
                    (source_label,),
                ).fetchone()[0]
                if not measured:
                    raise ValueError(f"No measurements in {source_label}; check the selected path")
            integrity(db)
            for source, rows in db.execute(
                "SELECT source,sum(source_rows) FROM history_review_tables GROUP BY source ORDER BY source"
            ):
                print(f"[OK] {source}: {rows} verified source rows")
            print("[OK] Proxy requests by source and recorded time range:")
            for row in db.execute(
                "SELECT history_source,count(*),min(timestamp),max(timestamp) "
                "FROM v_history_review_proxy GROUP BY history_source"
            ):
                print(*row, sep=" | ")
            print("[OK] Inference observations by source and measurement method:")
            for row in db.execute(
                "SELECT history_source,observation,count(*),min(recorded_at),max(recorded_at) "
                "FROM v_history_review_inference GROUP BY history_source,observation"
            ):
                print(*row, sep=" | ")
            db.execute("SELECT * FROM v_history_review_bench LIMIT 1").fetchone()
            if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                raise ValueError("Unexpected review schema version")
        publish_file(image, destination)
    print(f"[PASS] Combined history review: {destination}")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--services", type=Path, default=Path(r"C:\Services\AI\Llama_Dispatcher"))
    parser.add_argument("--legacy-checkout", type=Path, default=Path(r"C:\llama-cpp\Llama_Dispatcher"))
    parser.add_argument("--legacy-instance-db", type=Path)
    parser.add_argument("--stage-db", type=Path)
    parser.add_argument(
        "--previous-stage-db",
        type=Path,
        default=(
            Path.home() / "Llama_Dispatcher/instances/Speedy_S03_Stage/data/metrics.db"
            if os.name == "nt"
            else None
        ),
    )
    args = parser.parse_args()
    try:
        build(
            args.legacy_checkout,
            args.stage_db or args.services / "instances/Speedy_S03_Stage/data/metrics.db",
            args.services,
            args.legacy_instance_db,
            args.previous_stage_db,
        )
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        sys.exit(f"[FAIL] {error}")
