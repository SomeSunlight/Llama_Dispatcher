import datetime
import json
import platform
import sqlite3
from urllib.parse import urlsplit
from pathlib import Path
from contextlib import closing

SCHEMA_VERSION = 12
from typing import Any


def _fmt_offset(ts: datetime.datetime) -> str:
    """Formats a timezone-aware datetime as 'YYYY-MM-DD HH:MM:SS+HH:MM'."""
    s = ts.strftime("%Y-%m-%d %H:%M:%S%z")
    # %z returns '+0200', ISO 8601 requires '+02:00'
    if len(s) > 19 and s[-5] in ("+", "-") and ":" not in s[-5:]:
        s = s[:-2] + ":" + s[-2:]
    return s


def _now_local() -> str:
    """Local time with correct UTC offset as a DB timestamp string.

    Example: '2026-06-15 09:21:00+02:00'

    SQLite stores timestamps as TEXT. The explicit offset makes the time
    timezone-aware, correctly sortable and immediately readable in any viewer –
    without silent UTC shifting. The SQL standard CURRENT_TIMESTAMP always returns
    UTC without a marker, which leads to apparently wrong times on UTC+N systems.
    """
    return _fmt_offset(datetime.datetime.now().astimezone())


class MetricsDatabase:
    def __init__(self, db_path="data/metrics_v4.db", sql_file="src/init_db.sql", machine_id: str = "unknown"):
        self.db_path = Path(db_path)
        self.sql_file = Path(sql_file)
        self.machine_id = machine_id
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._upgrade_schema()

    @staticmethod
    def _execute_schema(conn: sqlite3.Connection, script: str) -> None:
        # executescript implicitly commits an open transaction. Execute complete
        # statements individually so all DDL and user_version roll back together.
        pending = ""
        for line in script.splitlines(keepends=True):
            pending += line
            if sqlite3.complete_statement(pending):
                conn.execute(pending)
                pending = ""
        if pending.strip() and not all(
            not line.strip() or line.lstrip().startswith("--")
            for line in pending.splitlines()
        ):
            raise ValueError("Incomplete SQLite schema statement")

    def _upgrade_schema(self):
        """Upgrade under one write lock; never downgrade or rewrite v8/v9 rows."""
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("BEGIN IMMEDIATE")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise ValueError(f"Unsupported newer SQLite schema: {version}")
            if version == SCHEMA_VERSION:
                required = {"backend_sessions", "backend_lifecycle_events",
                            "backend_request_provenance", "backend_model_provenance",
                            "backend_metric_samples", "v_engine_requests",
                            "v_engine_sessions", "v_engine_model_config",
                            "v_engine_lifecycle", "backend_config_snapshots",
                            "v_engine_configuration", "v_engine_runs", "v_engine_inference_metrics",
                            "backend_native_scrapes", "backend_native_requests",
                            "v_backend_native_requests", "v_backend_native_samples", "v_backend_native_scrapes",
                            "backend_native_activity", "v_backend_native_lifecycle", "v_dispatcher_request_intervals",
                            "v_backend_output_intervals", "v_backend_native_request_core"}
                objects = {r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
                )}
                sample_columns = {r[1] for r in conn.execute("PRAGMA table_info(backend_metric_samples)")}
                native_columns = {r[1] for r in conn.execute("PRAGMA table_info(backend_native_scrapes)")}
                request_columns = {r[1] for r in conn.execute("PRAGMA table_info(backend_native_requests)")}
                interval_columns = {r[1] for r in conn.execute("PRAGMA table_info(backend_request_provenance)")}
                if (not required <= objects or "native_scrape_id" not in sample_columns
                        or not {"instance_id", "config_snapshot_id", "activity_gap"} <= native_columns
                        or "native_extension_json" not in request_columns
                        or not {"request_started_monotonic", "request_finished_monotonic"} <= interval_columns):
                    raise ValueError("Incomplete current SQLite provenance schema")
                return
            self._execute_schema(conn, self.sql_file.read_text(encoding="utf-8"))

            # v4 → v5: machine_id in execution_runs
            cols = [row[1] for row in conn.execute("PRAGMA table_info(execution_runs)")]
            if "machine_id" not in cols:
                conn.execute(
                    "ALTER TABLE execution_runs ADD COLUMN machine_id TEXT NOT NULL DEFAULT 'unknown'"
                )
                print("[DB] Schema upgrade v4→v5: added execution_runs.machine_id.")

            # v7 → v8: explicit effective llama.cpp binary provenance.
            # Historical rows remain NULL because cli_command may not be safely reversible.
            cols = [row[1] for row in conn.execute("PRAGMA table_info(execution_runs)")]
            if "llama_binary" not in cols:
                conn.execute("ALTER TABLE execution_runs ADD COLUMN llama_binary TEXT")
                print("[DB] Schema upgrade v7→v8: added execution_runs.llama_binary.")

            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "metrics_proxy_requests" not in tables:
                raise ValueError("Missing metrics_proxy_requests after schema initialization")

            pcols = {row[1] for row in conn.execute("PRAGMA table_info(metrics_proxy_requests)")}
            additions = {
                "injected_params": "TEXT",
                "client_id": "TEXT",
                "policy_mode": "TEXT",
                "client_model": "TEXT",
                "resolved_profile": "TEXT",
                "target_model": "TEXT",
                "alias_remapped": "INTEGER",
                "effective_temperature": "REAL",
                "effective_top_p": "REAL",
                "effective_top_k": "INTEGER",
                "effective_min_p": "REAL",
                "effective_repeat_penalty": "REAL",
                "effective_max_tokens": "INTEGER",
                "effective_enable_thinking": "INTEGER",
                "client_params_json": "TEXT",
                "effective_params_json": "TEXT",
                "parameter_changes_json": "TEXT",
            }
            added = []
            for column, sql_type in additions.items():
                if column not in pcols:
                    conn.execute(f"ALTER TABLE metrics_proxy_requests ADD COLUMN {column} {sql_type}")
                    added.append(column)

            # Only the pre-v8 compatibility migration needs this backfill.
            # Copy previously recorded effective values only into NEW columns.
            # An existing NULL in v8/v9 is evidence of missingness, not a gap
            # to fill from present-day configuration.
            if version < 8:
                legacy_sources = {
                    "target_model": "model_requested",
                    "effective_temperature": "req_temperature",
                    "effective_top_p": "req_top_p",
                    "effective_top_k": "req_top_k",
                    "effective_min_p": "req_min_p",
                    "effective_max_tokens": "req_max_tokens",
                    "effective_enable_thinking": "req_enable_thinking",
                }
                for column, source in legacy_sources.items():
                    if column in added:
                        conn.execute(f"UPDATE metrics_proxy_requests SET {column} = {source}")

            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_proxy_requests_timestamp "
                "ON metrics_proxy_requests(timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_proxy_requests_client_model "
                "ON metrics_proxy_requests(client_model)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_proxy_requests_target_model "
                "ON metrics_proxy_requests(target_model)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_proxy_requests_run "
                "ON metrics_proxy_requests(run_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_proxy_requests_client_id "
                "ON metrics_proxy_requests(client_id)"
            )
            self._execute_schema(
                conn, Path(__file__).with_name("provenance_schema.sql").read_text(encoding="utf-8")
            )
            self._execute_schema(
                conn, Path(__file__).with_name("native_telemetry_schema.sql").read_text(encoding="utf-8")
            )
            if "native_scrape_id" not in {r[1] for r in conn.execute("PRAGMA table_info(backend_metric_samples)")}:
                conn.execute("ALTER TABLE backend_metric_samples ADD COLUMN native_scrape_id "
                             "INTEGER REFERENCES backend_native_scrapes(id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_backend_samples_native_scrape "
                         "ON backend_metric_samples(native_scrape_id)")
            for table, additions in {
                "backend_native_requests": {"native_extension_json": "TEXT"},
                "backend_native_scrapes": {
                    "instance_id": "TEXT", "native_extension_json": "TEXT",
                    "config_snapshot_id": "INTEGER REFERENCES backend_config_snapshots(id)",
                    "activity_first_seq": "INTEGER", "activity_last_seq": "INTEGER",
                    "activity_gap": "INTEGER",
                },
                "backend_request_provenance": {
                    "request_started_at": "TEXT", "request_finished_at": "TEXT",
                    "request_started_monotonic": "REAL", "request_finished_monotonic": "REAL",
                },
            }.items():
                present = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
                for column, sql_type in additions.items():
                    if column not in present:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")
            self._execute_schema(
                conn, Path(__file__).with_name("telemetry_v12.sql").read_text(encoding="utf-8")
            )
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            if added:
                print("[DB] Additive proxy schema upgrade: " + ", ".join(added))

    @staticmethod
    def _json(data: Any) -> str:
        return json.dumps(data if data is not None else {}, ensure_ascii=False, sort_keys=True)

    @staticmethod
    def _optional_json(data: Any) -> str | None:
        return None if data is None else json.dumps(data, ensure_ascii=False, sort_keys=True)

    @staticmethod
    def _platform() -> str:
        system = platform.system()
        if system == "Linux" and "microsoft" in platform.release().lower():
            return "WSL"
        return system

    def _insert_session(self, conn, session_id, kind, ownership, endpoint=None,
                        run_id=None, version=None, artifact_hash=None, artifact_source=None):
        # The session ID is stable for repeated writes from this Dispatcher
        # session. Do not deduplicate physical runs by endpoint or model name.
        if endpoint is not None:
            url = urlsplit(endpoint)
            if (url.scheme not in ("http", "https") or not url.hostname
                    or url.username is not None or url.password is not None
                    or url.query or url.fragment or url.path not in ("", "/")):
                raise ValueError("Invalid provenance endpoint")
        cur = conn.execute(
            """INSERT INTO backend_sessions (
                session_id, machine_id, backend_kind, ownership, dispatcher_platform,
                recorded_at, endpoint, legacy_run_id, engine_version,
                config_artifact_sha256, config_artifact_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO NOTHING""",
            (session_id, self.machine_id, kind, ownership, self._platform(),
             _now_local(), endpoint, run_id, version, artifact_hash, artifact_source),
        )
        if cur.rowcount == 1:
            return True
        existing = conn.execute(
            """SELECT machine_id, backend_kind, ownership, endpoint, legacy_run_id,
                      engine_version, config_artifact_sha256, config_artifact_source
               FROM backend_sessions WHERE session_id = ?""", (session_id,)
        ).fetchone()
        if existing != (self.machine_id, kind, ownership, endpoint, run_id,
                        version, artifact_hash, artifact_source):
            raise ValueError("Conflicting backend session identity")
        return False

    @staticmethod
    def _insert_backend_event(conn, session_id, event_type, source,
                              process_id=None, exit_code=None):
        conn.execute(
            """INSERT INTO backend_lifecycle_events
               (session_id, collected_at, source, event_type, process_id, exit_code)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (session_id, _now_local(), source, event_type, process_id, exit_code),
        )

    def register_attachment(self, session_id, backend_kind, endpoint,
                            artifact_hash=None, artifact_source=None, loaded_config=None, handoff=None):
        """Record the observation session, never an external process start."""
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            if self._insert_session(conn, session_id, backend_kind, "attached", endpoint,
                                    artifact_hash=artifact_hash, artifact_source=artifact_source):
                self._insert_backend_event(conn, session_id, "attachment_opened", "dispatcher")
                if handoff is not None:
                    from launch_plan import encoded, sha
                    plan, receipt = handoff
                    proc = receipt["process"]
                    if plan["machine_guid"] != self.machine_id:
                        raise ValueError("Handoff machine identity differs from database instance")
                    run_identity = [self.machine_id, proc["pid"], proc["started_at"], proc["executable"]]
                    conn.execute("UPDATE backend_sessions SET engine_run_id=?, engine_started_at=? "
                                 "WHERE session_id=?", (sha(encoded(run_identity)), proc["started_at"], session_id))
                    self._insert_backend_config(conn, session_id, "declared", "versioned_launch_plan",
                                                plan, plan["plan_digest"])
                    self._insert_backend_config(conn, session_id, "generated", "aiw_process_receipt",
                                                receipt, sha(encoded(receipt)), receipt["ready_at"])
                    conn.execute("INSERT INTO backend_lifecycle_events "
                                 "(session_id,collected_at,source_at,source,event_type,process_id) "
                                 "VALUES (?,?,?,?,?,?)", (session_id, _now_local(), receipt["ready_at"],
                                 "aiw_process_receipt", "listener_ready", proc["pid"]))
                if loaded_config is not None:
                    self._insert_backend_config(conn, session_id, "loaded",
                                                artifact_source or "loaded_attach_mapping",
                                                loaded_config, artifact_hash)

    def _insert_backend_config(self, conn, session_id, stage, source, config,
                               artifact_hash=None, source_at=None):
        conn.execute(
            """INSERT INTO backend_config_snapshots
               (session_id, collected_at, source_at, stage, source, artifact_sha256, config_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (session_id, _now_local(), source_at, stage, source, artifact_hash,
             self._optional_json(config)),
        )

    def record_backend_config(self, session_id, stage, source, config,
                              *, artifact_hash=None, source_at=None):
        """Record explicitly sourced configuration evidence, never infer a stage."""
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            self._insert_backend_config(conn, session_id, stage, source, config,
                                        artifact_hash, source_at)

    def record_backend_event(self, session_id, event_type, *, source="dispatcher",
                             process_id=None, exit_code=None):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            self._insert_backend_event(conn, session_id, event_type, source, process_id, exit_code)

    def insert_run(
        self,
        run_id: str,
        mode: str,
        ensemble: str,
        version: str,
        binary: str,
        cmd: str,
        params: dict,
        preset_path: str | None = None,
        preset_content: str | None = None,
        preset_sha256: str | None = None,
        engine_endpoint: str | None = None,
    ):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(
                """
                INSERT INTO execution_runs (
                    run_id, machine_id, timestamp, tool_mode, ensemble_name, llama_version, llama_binary,
                    cli_command, startup_params, preset_path, preset_content, preset_sha256
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    self.machine_id,
                    _now_local(),
                    mode,
                    ensemble,
                    version,
                    binary,
                    cmd,
                    self._json(params),
                    preset_path,
                    preset_content,
                    preset_sha256,
                ),
            )
            # The immutable legacy header is generated launch intent, not proof
            # of a successful launch. The spawn event is written separately.
            self._insert_session(conn, run_id, "llama.cpp", "legacy_managed",
                                 endpoint=engine_endpoint, run_id=run_id,
                                 version=version if version != "unknown" else None,
                                 artifact_hash=preset_sha256,
                                 artifact_source="generated_router_preset" if preset_sha256 else None)
            self._insert_backend_event(conn, run_id, "launch_requested", "dispatcher")

    def insert_serve_model_instance(
        self,
        run_id: str,
        model_alias: str,
        child_port: int | None,
        declared_params: dict | None,
        effective_args: dict | None,
        effective_cli_command: str | None = None,
        status: str = "loaded",
        args_source: str | None = None,
    ) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            cur = conn.execute(
                """
                INSERT INTO serve_model_instances (
                    run_id, loaded_at, model_alias, child_port, declared_params,
                    effective_args, effective_cli_command, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    _now_local(),
                    model_alias,
                    child_port,
                    self._json(declared_params),
                    self._json(effective_args),
                    effective_cli_command,
                    status,
                ),
            )
            instance_id = int(cur.lastrowid)
            if args_source is not None:
                conn.execute(
                    "INSERT INTO backend_model_provenance VALUES (?, ?)",
                    (instance_id, args_source),
                )
            return instance_id

    def update_serve_model_instance_meta(self, instance_id: int, meta: dict):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute(
                """
                UPDATE serve_model_instances
                SET meta_json = ?
                WHERE id = ?
                """,
                (self._json(meta), instance_id),
            )

    def close_serve_model_instance(self, instance_id: int, status: str = "unloaded"):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute(
                """
                UPDATE serve_model_instances
                SET unloaded_at = ?, status = ?
                WHERE id = ?
                """,
                (_now_local(), status, instance_id),
            )

    def insert_bench(self, run_id: str, test_type: str, ctx: int, speed: float, speed_error: float):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(
                """
                INSERT INTO metrics_bench (run_id, test_type, ctx_size, speed, speed_error)
                VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, test_type, ctx, speed, speed_error),
            )

    def insert_eval(self, run_id: str, dataset: str, perplexity: float, perplexity_error: float, duration: float):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(
                """
                INSERT INTO metrics_eval (run_id, dataset, perplexity, perplexity_error, duration)
                VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, dataset, perplexity, perplexity_error, duration),
            )

    def insert_serve_telemetry(
        self,
        run_id: str,
        runtime_instance_id: int | None,
        model_alias: str,
        child_port: int | None,
        slot_id: int | None,
        task_id: int | None,
        p_tokens: int,
        g_tokens: int,
        i_speed: float,
        g_speed: float,
        duration: float,
    ):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(
                """
                INSERT INTO metrics_serve (
                    run_id, runtime_instance_id, timestamp, model_alias, child_port, slot_id, task_id,
                    p_tokens, g_tokens, i_speed, g_speed, duration
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    runtime_instance_id,
                    _now_local(),
                    model_alias,
                    child_port,
                    slot_id,
                    task_id,
                    p_tokens,
                    g_tokens,
                    i_speed,
                    g_speed,
                    duration,
                ),
            )

    def insert_lifecycle(
        self,
        run_id: str,
        model_alias: str,
        event_type: str,
        duration_ms: float,
        runtime_instance_id: int | None = None,
    ):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(
                """
                INSERT INTO metrics_lifecycle (run_id, runtime_instance_id, timestamp, model_alias, event_type, duration_ms)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, runtime_instance_id, _now_local(), model_alias, event_type, duration_ms),
            )

    def insert_proxy_request(
        self,
        run_id: str | None,
        endpoint: str,
        model_requested: str | None,
        client_model: str | None,
        resolved_profile: str | None,
        target_model: str | None,
        alias_remapped: int,
        stream: int,
        req_temperature: float | None,
        req_top_p: float | None,
        req_top_k: int | None,
        req_min_p: float | None,
        req_max_tokens: int | None,
        req_enable_thinking: int | None,
        effective_repeat_penalty: float | None,
        client_params: dict | None,
        effective_params: dict | None,
        parameter_changes: dict | None,
        prompt_tokens: int | None,
        completion_tokens: int | None,
        finish_reason: str | None,
        duration: float,
        ttft: float | None,
        status_code: int,
        injected_params: str | None = None,
        client_id: str | None = None,
        policy_mode: str | None = None,
        session_id: str | None = None,
        received_at: str | None = None,
        policy_source: str | None = None,
        resolved_policy: dict | None = None,
        upstream_status_code: int | None = None,
        outcome: str | None = None,
        request_started_at: str | None = None,
        request_finished_at: str | None = None,
        request_started_monotonic: float | None = None,
        request_finished_monotonic: float | None = None,
    ):
        """Log client intent, Dispatcher resolution, effective request, and response metrics."""
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            cur = conn.execute(
                """
                INSERT INTO metrics_proxy_requests (
                    machine_id, run_id, timestamp, endpoint, model_requested,
                    client_model, resolved_profile, target_model, alias_remapped, stream,
                    req_temperature, req_top_p, req_top_k, req_min_p, req_max_tokens,
                    req_enable_thinking,
                    effective_temperature, effective_top_p, effective_top_k, effective_min_p,
                    effective_repeat_penalty, effective_max_tokens, effective_enable_thinking,
                    client_params_json, effective_params_json, parameter_changes_json,
                    prompt_tokens, completion_tokens, finish_reason, duration, ttft,
                    status_code, injected_params, client_id, policy_mode
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.machine_id, run_id, _now_local(), endpoint, model_requested,
                    client_model, resolved_profile, target_model, alias_remapped, stream,
                    req_temperature, req_top_p, req_top_k, req_min_p, req_max_tokens,
                    req_enable_thinking,
                    req_temperature, req_top_p, req_top_k, req_min_p,
                    effective_repeat_penalty, req_max_tokens, req_enable_thinking,
                    self._json(client_params), self._json(effective_params),
                    self._json(parameter_changes),
                    prompt_tokens, completion_tokens, finish_reason, duration, ttft,
                    status_code, injected_params, client_id, policy_mode,
                ),
            )
            # A historical execution_run may have no S04 session. Do not infer
            # one from a name, endpoint, or the current machine configuration.
            sid = session_id or run_id
            linked = conn.execute(
                "SELECT legacy_run_id FROM backend_sessions WHERE session_id = ?", (sid,)
            ).fetchone() if sid is not None else None
            if session_id is not None and linked != (run_id,):
                raise ValueError("Request/session correlation mismatch")
            if linked is not None:
                conn.execute(
                    """INSERT INTO backend_request_provenance (
                        request_id, session_id, received_at, policy_source,
                        resolved_policy_json, upstream_status_code, outcome,
                        request_started_at, request_finished_at,
                        request_started_monotonic, request_finished_monotonic
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (cur.lastrowid, sid, received_at, policy_source,
                     self._optional_json(resolved_policy), upstream_status_code, outcome,
                     request_started_at, request_finished_at,
                     request_started_monotonic, request_finished_monotonic),
                )
