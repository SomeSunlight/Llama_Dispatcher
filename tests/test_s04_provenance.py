"""Synthetic S04 migration, provenance, interruption and copy-only review tests."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from database_manager import MetricsDatabase, SCHEMA_VERSION
from s04_review_migration import review, verify_history, readonly

SCHEMA = ROOT / "src" / "init_db.sql"


def fixture(path, version):
    sql = SCHEMA.read_text(encoding="utf-8")
    if version == 8:
        # v8 predates S02 client identity; the summary view predates them too.
        sql = sql.replace("    client_id TEXT,                       -- authenticated principal; NULL = legacy/unknown\n", "")
        sql = sql.replace("    policy_mode TEXT,                     -- default/enforce/passthrough; NULL = historical\n", "")
        sql = sql.replace("    client_id,\n", "").replace("    policy_mode,\n", "")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(sql)
        conn.execute(f"PRAGMA user_version = {version}")
        conn.execute("""INSERT INTO execution_runs
            (run_id,machine_id,tool_mode,ensemble_name,llama_version,cli_command,startup_params)
            VALUES ('old-run','old-machine','serve','old','old-version','old-cmd','{}')""")
        conn.execute("""INSERT INTO serve_model_instances
            (id,run_id,model_alias,declared_params,effective_args)
            VALUES (4,'old-run','old-model','{"ctx-size":10}','{}')""")
        conn.execute("""INSERT INTO metrics_serve
            (run_id,runtime_instance_id,model_alias,p_tokens,g_tokens,i_speed,g_speed,duration)
            VALUES ('old-run',4,'old-model',7,3,1.0,2.0,3.0)""")
        conn.execute("""INSERT INTO metrics_lifecycle (run_id,runtime_instance_id,model_alias,event_type)
            VALUES ('old-run',4,'old-model','load')""")
        conn.execute("""INSERT INTO metrics_bench (run_id,test_type,ctx_size,speed)
            VALUES ('old-run','pp',128,20.0)""")
        conn.execute("""INSERT INTO metrics_eval (run_id,dataset,perplexity,duration)
            VALUES ('old-run','synthetic',2.0,1.0)""")
        conn.execute("""INSERT INTO metrics_proxy_requests
            (id,machine_id,run_id,endpoint,model_requested,req_temperature,effective_temperature)
            VALUES (9,'old-machine','old-run','chat/completions','old-model',0.7,NULL)""")


def request(db, **kwargs):
    params = dict(run_id=None, endpoint="chat/completions", model_requested="native",
                  client_model="agent", resolved_profile=None, target_model="native",
                  alias_remapped=1, stream=0, req_temperature=0.4, req_top_p=None,
                  req_top_k=None, req_min_p=None, req_max_tokens=10, req_enable_thinking=None,
                  effective_repeat_penalty=None, client_params={"temperature":0.4},
                  effective_params={"temperature":0.4}, parameter_changes={},
                  prompt_tokens=7, completion_tokens=3, finish_reason="stop", duration=0.4,
                  ttft=0.1, status_code=200, client_id="goose", policy_mode="default")
    params.update(kwargs)
    db.insert_proxy_request(**params)


class S04Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "metrics.db"

    def database(self):
        return MetricsDatabase(self.path, SCHEMA, machine_id="synthetic-machine")

    def test_v8_v9_copy_preserves_every_original_column_and_null(self):
        for v in (8, 9):
            with self.subTest(version=v):
                source = self.root / f"v{v}.db"
                target = self.root / f"review{v}.db"
                fixture(source, v)
                before = source.read_bytes()
                observed, counts, violations = review(source, target)
                self.assertEqual((observed, violations), (v, 0))
                self.assertEqual(counts["metrics_proxy_requests"], 1)
                self.assertEqual(source.read_bytes(), before)
                with closing(readonly(target)) as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                    self.assertEqual(c.execute(
                        "SELECT backend_kind, session_id, engine_run_id, engine_observed_params_json "
                        "FROM v_engine_requests").fetchone(), (None, None, None, None))
                    self.assertIsNone(c.execute(
                        "SELECT effective_temperature FROM metrics_proxy_requests").fetchone()[0])
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM backend_sessions").fetchone()[0], 0)
                with self.assertRaises(FileExistsError):
                    review(source, target)

    def test_rollback_and_future_version_guard(self):
        fixture(self.path, 8)
        with closing(readonly(self.path)) as c:
            before = c.execute("SELECT * FROM sqlite_master ORDER BY name").fetchall()
        real = MetricsDatabase._execute_schema
        def fail_after_ddl(conn, script):
            real(conn, script)
            if "CREATE TABLE IF NOT EXISTS backend_sessions" in script:
                raise RuntimeError("injected migration failure")
        with patch.object(MetricsDatabase, "_execute_schema", staticmethod(fail_after_ddl)):
            with self.assertRaises(RuntimeError):
                self.database()
        with closing(sqlite3.connect(self.path)) as c, c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 8)
            self.assertEqual(c.execute("SELECT * FROM sqlite_master ORDER BY name").fetchall(), before)
            c.execute("PRAGMA user_version = 99")
        with self.assertRaises(ValueError):
            self.database()
        with closing(readonly(self.path)) as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 99)
            self.assertEqual(c.execute("SELECT * FROM sqlite_master ORDER BY name").fetchall(), before)

    def test_two_engine_kinds_and_restart_do_not_invent_physical_run(self):
        db = self.database()
        db.insert_run("managed", "serve", "work", "version", "/model/bin", "command", {"port":8081})
        db.record_backend_event("managed", "process_spawned", process_id=17)
        runtime = db.insert_serve_model_instance("managed", "work", 8081, {"ctx-size":32},
                                                  {"ctx-size":32}, args_source="generated")
        request(db, run_id="managed", upstream_status_code=200, outcome="response_complete",
                received_at="2026-12-02 12:00:00+01:00",
                policy_source="compiled_alias_policy", resolved_policy={"temperature":0.2})
        db.register_attachment("attach1", "strata", "http://localhost:8080")
        db.register_attachment("attach1", "strata", "http://localhost:8080")
        request(db, session_id="attach1", upstream_status_code=200, outcome="response_complete")
        request(db, session_id="attach1", outcome="transport_error", status_code=503)
        db.record_backend_event("attach1", "attachment_closed")
        db2 = self.database()
        db2.register_attachment("attach2", "strata", "http://localhost:8080")
        request(db2, session_id="attach2", outcome="interrupted", upstream_status_code=200)
        with closing(readonly(self.path)) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM execution_runs").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM backend_sessions").fetchone()[0], 3)
            self.assertEqual(c.execute(
                "SELECT COUNT(*) FROM backend_lifecycle_events WHERE event_type='attachment_opened'"
            ).fetchone()[0], 2)
            result = c.execute("SELECT backend_kind,ownership,legacy_run_id,engine_run_id,"
                               "engine_started_at,forwarded_params_json,engine_observed_params_json,"
                               "outcome FROM v_engine_requests ORDER BY request_id").fetchall()
            self.assertEqual(result[0][:5], ("llama.cpp","legacy_managed","managed",None,None))
            self.assertEqual(result[1][:5], ("strata","attached",None,None,None))
            self.assertEqual(json.loads(result[1][5]), {"temperature":0.4})
            self.assertIsNone(result[2][5])
            self.assertEqual(result[3][7], "interrupted")
            self.assertTrue(all(row[6] is None for row in result))
            self.assertEqual(c.execute("SELECT generated_args,engine_logged_args FROM v_engine_model_config "
                                       "WHERE runtime_instance_id=?", (runtime,)).fetchone(),
                             ('{"ctx-size": 32}', None))
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
        with self.assertRaises(ValueError):
            db.register_attachment("attach1", "strata", "http://localhost:8089")
        with self.assertRaises(ValueError):
            request(db, session_id="unknown")
        with closing(readonly(self.path)) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM metrics_proxy_requests").fetchone()[0], 4)

    def test_process_kill_mid_transaction_leaves_no_partial_request(self):
        db = self.database()
        db.register_attachment("attached", "strata", "http://localhost:8080")
        request(db, session_id="attached", upstream_status_code=200)
        # Hard process termination with an uncommitted request in a private fixture.
        script = """import os, sqlite3, sys
c=sqlite3.connect(sys.argv[1])
c.execute("INSERT INTO metrics_proxy_requests(endpoint) VALUES ('interrupted')")
os._exit(73)
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.path)],
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 73)
        self.database()
        with closing(readonly(self.path)) as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM metrics_proxy_requests").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM backend_request_provenance").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
