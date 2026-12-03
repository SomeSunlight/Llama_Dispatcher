"""S05: synthetic native API, real SQLite; never contact an actual engine."""
import asyncio
import json
from contextlib import closing
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from database_manager import MetricsDatabase, SCHEMA_VERSION
from strata_telemetry import NativeCollector, record, PATHS, MAX_BYTES
from s05_review_telemetry import review_path
from telemetry_contract import extension, encode

ENDPOINT = "http://127.0.0.1:8080"
KEY = "synthetic-native-key"
METRICS, TELEMETRY, STATUS = PATHS


def row(rid="abcdef012345", **values):
    return {"id": rid, "time": 1796200000.125, "gen": 1, "prompt_total": 10,
            "prompt_tokens": 10, "prompt_read": 4, "reused": 6, "output_tokens": 0,
            "prompt_ms": 200, "decode_ms": None, "drafts_offered": 0,
            "drafts_accepted": None, "hit_rate": 0.8, "finish": "stop",
            "prompt": "PRIVATE", "response": KEY, **values}


def metrics(rows, since=1796200000.0, **values):
    return {"time": 1796200002.5, "totals": {"since": since, "requests": 1, "reused": 0},
            "engine": {"model": "native-model", "version": "1.2.3", "gen": 2,
                       "commit_warning": "PRIVATE"},
            "requests": rows, "live": {"state": "idle", "queued": 0, "running": None},
            "hardware": {"gpu_util": 0, "gpu_mem_used": None, "ram_total": 1024,
                         "gpus": [{"index": 0, "util": 0, "mem_total": 1024}]},
            "conversation_cache": {"parked": 0, "restores": 0},
            **values}


def telemetry(instance="a"*32, since=1796200000.0, last=4, events=None, **values):
    if events is None:
        events = [{"seq": i, "event": kind, "request_id": "abcdef012345",
                   "at": since + i, "outcome": "stop" if i == 4 else None}
                  for i, kind in enumerate(("queued", "admitted", "first_token", "finished"), 1)]
    return {"schema_version": 1, "source": "server-v1", "sampled_at": since + 10,
            "instance": {"id": instance, "boot_time": int(since), "state": "ready"},
            "model": {"id": "native-model", "loaded": True, "context": 65536},
            "totals": {"since": since, "requests": 1}, "work": {"slots_requested": 1,
                "slots_effective": 1, "active": 0, "queued": 0, "slots": []},
            "rates": {"output_tokens_server_counter": 5},
            "quality": {"request_correlation": "reported", "batch_window_rows": "unavailable"},
            "activity": {"last_seq": last, "events": events}, **values}


class S05Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "test.db"
        self.db = MetricsDatabase(self.path, ROOT / "src" / "init_db.sql")
        self.db.register_attachment("a", "strata", ENDPOINT)

    def query(self, sql, params=()):
        with closing(sqlite3.connect(self.path)) as c:
            return c.execute(sql, params).fetchall()

    def store(self, payload, session="a", path=METRICS):
        return record(self.db, session, ENDPOINT, path, payload, "ok", 200, 1)

    def test_overlap_observer_restart_engine_restart_and_native_only(self):
        a, b = row(), row("abcdef012346", gen=2)
        self.assertEqual(self.store(metrics([a])), 1)
        self.assertEqual(self.store(metrics([b, a])), 1)
        self.db = MetricsDatabase(self.path, ROOT / "src" / "init_db.sql")
        self.db.register_attachment("b", "strata", ENDPOINT)
        self.assertEqual(self.store(metrics([b, a]), "b"), 0)
        self.assertEqual(self.store(metrics([a], since=1796200010.25), "b"), 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM backend_native_requests"), [(3,)])
        self.assertEqual(self.query("SELECT new_requests FROM backend_native_scrapes ORDER BY id"),
                         [(1,), (1,), (0,), (1,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM metrics_proxy_requests"), [(0,)])
        self.assertEqual(self.query("SELECT DISTINCT dispatcher_request_id,client_id FROM v_backend_native_requests"),
                         [(None, None)])
        self.assertEqual(self.query("PRAGMA foreign_key_check"), [])

    def test_zero_null_units_and_no_raw_payload(self):
        self.store(metrics([row()]))
        self.assertEqual(self.query("SELECT output_tokens,decode_ms,drafts_offered,drafts_accepted,"
                                    "prompt_read_tok_s,reused_prompt_fraction,draft_acceptance_fraction,"
                                    "expert_vram_hit_fraction FROM v_backend_native_requests"),
                         [(0, None, 0, None, 20.0, 0.6, None, 0.8)])
        self.assertEqual(self.query("SELECT value,unit,method,source_at FROM v_backend_native_samples "
                                    "WHERE metric_name='hardware.gpu_util'"),
                         [(0.0, "percent", "periodic_native_sensor", None)])
        self.assertEqual(self.query("SELECT value FROM v_backend_native_samples WHERE metric_name='hardware.gpu_mem_used'"),
                         [(None,)])
        self.assertEqual(self.query("SELECT value FROM v_backend_native_samples WHERE metric_name='engine.commit_warning_present'"),
                         [(1.0,)])
        self.assertNotIn(b"PRIVATE", self.path.read_bytes())
        self.assertNotIn(KEY.encode(), self.path.read_bytes())

    def test_missing_identity_and_malformed_values(self):
        self.assertEqual(self.store(metrics([row(), row("not-an-id")], since=None)), 0)
        self.assertEqual(self.store(metrics([row("not-an-id"), row(prompt_read="4", reused=True,
                            hit_rate=float("nan"), drafts_offered=-1, output_tokens=10**100)])), 1)
        self.assertEqual(self.query("SELECT unidentified_requests FROM backend_native_scrapes ORDER BY id"),
                         [(2,), (1,)])
        self.assertEqual(self.query("SELECT prompt_read,reused,hit_rate,drafts_offered,output_tokens "
                                    "FROM backend_native_requests"), [(None, None, None, None, None)])

    def test_native_extensions_and_config_revisions(self):
        data = metrics([row(projection=True, reasoning_recoveries=0,
                            reasoning_repeat_coverage=0.25)],
                       engine={"model": "native-model", "version": "1.2.3",
                               "kv": "int8", "kv_resident": 32768,
                               "spec_min_p": "0.70", "expert_slots": 7,
                               "drafting_note": "PRIVATE"})
        self.store(data)
        self.store(data)
        self.assertEqual(self.query("SELECT COUNT(*) FROM backend_config_snapshots"), [(1,)])
        data["engine"]["expert_slots"] = 8
        self.store(data)
        self.assertEqual(self.query("SELECT config_snapshot_id FROM backend_native_scrapes ORDER BY id"),
                         [(1,), (1,), (2,)])
        saved = json.loads(self.query("SELECT native_extension_json FROM backend_native_requests")[0][0])
        self.assertEqual(saved["values"], {"projection": True, "reasoning_recoveries": 0,
                                          "reasoning_repeat_coverage": 0.25,
                                          "hit_rate": 0.8, "drafts_offered": 0, "drafts_accepted": None})
        config = json.loads(self.query("SELECT config_json FROM backend_config_snapshots ORDER BY id")[0][0])
        self.assertEqual(config["native"]["values"]["spec_min_p"], 0.7)
        self.assertNotIn("drafting_note", config["native"]["values"])
        other = extension("synthetic_backend", {"cache_pages": 42, "private": KEY, "bad": -1},
                          {"cache_pages": "count", "bad": "count"})
        self.db.register_attachment("other", "synthetic_backend", "http://127.0.0.1:9000")
        self.db.record_backend_config("other", "engine_observed", "synthetic", other)
        self.assertEqual(json.loads(self.query("SELECT config_json FROM backend_config_snapshots "
                                               "WHERE session_id='other'")[0][0]), other)
        self.assertEqual(other["values"], {"cache_pages": 42, "bad": None})
        with closing(sqlite3.connect(self.path)) as conn, conn:
            scrape_id = conn.execute(
                "INSERT INTO backend_native_scrapes (session_id,collected_at,endpoint_path,outcome,duration_ms)"
                " VALUES ('other','t','/native','ok',1)").lastrowid
            conn.execute("INSERT INTO backend_native_requests (endpoint,server_epoch,native_request_id,"
                         "first_scrape_id,prompt_tokens,native_extension_json) VALUES (?,?,?,?,?,?)",
                         ("http://127.0.0.1:9000", 1796200000, "synthetic-id", scrape_id, 8, encode(other)))
        self.assertEqual(json.loads(self.query("SELECT native_extension_json FROM backend_native_requests "
                                               "WHERE native_request_id='synthetic-id'")[0][0]), other)
        self.assertNotIn(KEY, encode(other))

    def test_activity_identity_restart_gap_and_missing(self):
        self.store(metrics([row()]))
        self.store(telemetry(), path=TELEMETRY)
        self.db.register_attachment("b", "strata", ENDPOINT)
        self.store(telemetry(), session="b", path=TELEMETRY)
        self.assertEqual(self.query("SELECT COUNT(*) FROM backend_native_activity"), [(4,)])
        self.assertEqual(self.query("SELECT native_history_row_id,queue_wait_s,admission_to_first_token_s,"
                                    "first_token_to_finish_s,queue_to_finish_s FROM v_backend_native_lifecycle"),
                         [(1, 1.0, 1.0, 1.0, 3.0)])
        later = [{"seq": 8, "event": "finished", "at": 1796200020,
                  "request_id": "abcdef012346", "outcome": "stop", "private": KEY}]
        self.store(telemetry(last=8, events=later), path=TELEMETRY)
        self.assertEqual(self.query("SELECT activity_gap FROM backend_native_scrapes "
                                    "WHERE endpoint_path=? ORDER BY id", (TELEMETRY,)), [(None,), (0,), (3,)])
        self.assertEqual(self.query("SELECT queue_wait_s,native_history_row_id FROM v_backend_native_lifecycle "
                                    "WHERE native_request_id='abcdef012346'"), [(None, None)])
        self.store(telemetry(instance="b"*32, since=1796201000), path=TELEMETRY)
        self.assertEqual(self.query("SELECT COUNT(*) FROM backend_native_activity"), [(9,)])
        self.assertEqual(self.query("SELECT native_history_row_id FROM v_backend_native_lifecycle "
                                    "WHERE instance_id=?", ("b"*32,)), [(None,)])
        self.assertEqual(self.query("SELECT value FROM v_backend_native_samples "
                                    "WHERE metric_name='work.slots_decoding'"), [(None,)]*4)
        self.assertNotIn(KEY.encode(), self.path.read_bytes())

    def test_rate_intervals_do_not_cross_instance_or_counter_reset(self):
        for instance, offset, count in [("a"*32, 10, 5), ("a"*32, 20, 105),
                                        ("a"*32, 30, 1), ("b"*32, 40, 10)]:
            self.store(telemetry(instance=instance, sampled_at=1796200000+offset,
                                 rates={"output_tokens_server_counter": count}), path=TELEMETRY)
        result = self.query("SELECT aggregate_output_tok_s FROM v_backend_output_intervals ORDER BY scrape_id")
        self.assertIsNone(result[0][0])
        self.assertAlmostEqual(result[1][0], 10.0, places=3)
        self.assertIsNone(result[2][0])
        self.assertIsNone(result[3][0])

    def test_slot_counts_require_complete_report(self):
        work = {"slots_effective": 2, "slots_requested": 2, "active": 2,
                "slots": [{"slot": 0, "state": "reading"}, {"slot": 1, "state": "decoding"}]}
        self.store(telemetry(work=work), path=TELEMETRY)
        work["slots"][1]["slot"] = 0
        self.store(telemetry(work=work), path=TELEMETRY)
        self.assertEqual(self.query("SELECT value FROM v_backend_native_samples "
                                    "WHERE metric_name='work.slots_decoding' ORDER BY id"), [(1.0,), (None,)])

    async def test_telemetry_no_fallback_on_success_or_auth_error(self):
        for code in (200, 401, 503):
            calls = []
            stop = asyncio.Event()
            async def handler(request):
                calls.append(request.url.path)
                if request.url.path == "/metrics":
                    return httpx.Response(200, json=metrics([row()]))
                if request.url.path == TELEMETRY:
                    return httpx.Response(code, json=telemetry() if code == 200 else {})
                raise AssertionError("unexpected status fallback")
            collector = NativeCollector(self.db, "a", ENDPOINT, {},
                                        transport=httpx.MockTransport(handler))
            await asyncio.wait_for(collector.run(stop, report=lambda p, *_: stop.set()
                                                  if p == TELEMETRY else None), 2)
            self.assertEqual(calls, ["/metrics", TELEMETRY])

    def test_status_has_independent_epoch_and_no_last_request_join(self):
        self.store(metrics([row()]))
        self.store({"service": "strata", "started": 1796200000, "loaded": False,
                    "activity": {"requests": 3, "in_flight": 0}, "last_timings": {"predicted_n": 7}},
                   path=STATUS)
        self.assertEqual(self.query("SELECT epoch_source FROM backend_native_scrapes ORDER BY id"),
                         [("totals.since",), ("status.started",)])
        self.assertEqual(self.query("SELECT value,method FROM v_backend_native_samples "
                                    "WHERE metric_name='status.activity.requests'"),
                         [(3.0, "periodic_native_state")])
        self.assertEqual(self.query("SELECT COUNT(*) FROM backend_native_requests"), [(1,)])

    async def test_http_errors_partial_slow_oversized_and_no_redirect(self):
        modes = iter(["ok", "partial", "status", "bad", "offline", "slow", "large", "redirect", "empty"])
        async def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.headers["authorization"], "Bearer " + KEY)
            self.assertEqual(request.headers["accept"], "application/json")
            mode = next(modes)
            if mode == "ok":
                return httpx.Response(200, json=metrics([row()]))
            if mode == "partial":
                return httpx.Response(200, json={"requests": [row()]})
            if mode == "status":
                return httpx.Response(503)
            if mode == "bad":
                return httpx.Response(200, content=b"not-json")
            if mode == "offline":
                raise httpx.ConnectError("offline")
            if mode == "slow":
                await asyncio.sleep(0.2)
            if mode == "large":
                return httpx.Response(200, content=b"x" * (MAX_BYTES + 1))
            if mode == "redirect":
                return httpx.Response(302, headers={"location": "http://example.test/"})
            return httpx.Response(200, json={})
        collector = NativeCollector(self.db, "a", ENDPOINT, {"authorization": "Bearer " + KEY},
                                    timeout=0.05)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            outcomes = []
            for _ in range(9):
                outcomes.append((await collector.poll(client, METRICS))[0])
        self.assertEqual(outcomes, ["ok", "partial", "http_error", "invalid_json", "transport_error",
                                    "timeout", "oversized", "http_error", "invalid_schema"])
        self.assertEqual(self.query("SELECT COUNT(*) FROM backend_native_requests"), [(1,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM backend_native_scrapes"), [(9,)])

    async def test_stop_and_independent_endpoint_failure(self):
        calls = []
        async def handler(request):
            calls.append(request.url.path)
            if request.url.path == "/metrics":
                return httpx.Response(503)
            if request.url.path == TELEMETRY:
                return httpx.Response(404)
            return httpx.Response(200, json={"service": "strata", "started": 1796200000})
        collector = NativeCollector(self.db, "a", ENDPOINT, {},
                                    transport=httpx.MockTransport(handler))
        stop = asyncio.Event()
        def report(path, outcome, inserted):
            if path == STATUS:
                stop.set()
        await asyncio.wait_for(collector.run(stop, report=report), timeout=2)
        self.assertEqual(calls, ["/metrics", "/v1/telemetry", "/v1/status"])
        self.assertEqual(self.query("SELECT outcome FROM backend_native_scrapes ORDER BY id"),
                         [("http_error",), ("unsupported",), ("ok",)])

    async def test_storage_limit_stops_without_deleting(self):
        self.store(metrics([row()]))
        collector = NativeCollector(self.db, "a", ENDPOINT, {}, transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=metrics([row()]))))
        results = []
        with patch("strata_telemetry.MAX_DATABASE_BYTES", 1):
            await asyncio.wait_for(collector.run(asyncio.Event(), report=lambda *a: results.append(a)), 2)
        self.assertEqual(results, [(METRICS, "storage_limit", 0)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM backend_native_requests"), [(1,)])

    def test_v10_upgrade_preserves_s04_samples(self):
        path = self.root / "v10.db"
        with closing(sqlite3.connect(path)) as c, c:
            c.executescript((ROOT / "src" / "init_db.sql").read_text(encoding="utf-8"))
            c.executescript((ROOT / "src" / "provenance_schema.sql").read_text(encoding="utf-8"))
            c.execute("PRAGMA user_version=10")
            c.execute("INSERT INTO backend_sessions (session_id,machine_id,backend_kind,ownership,"
                      "dispatcher_platform,recorded_at) VALUES ('old','m','strata','attached','p','t')")
            c.execute("INSERT INTO backend_metric_samples (session_id,collected_at,metric_name,value,source,method)"
                      " VALUES ('old','t','existing',0,'test','test')")
        MetricsDatabase(path, ROOT / "src" / "init_db.sql")
        with closing(sqlite3.connect(path)) as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(c.execute("SELECT metric_name,value,native_scrape_id FROM backend_metric_samples").fetchall(),
                             [("existing", 0.0, None)])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM backend_native_requests").fetchone()[0], 0)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v11_upgrade_keeps_existing_requests(self):
        path = review_path(self.root, "S05_V11", False)
        with closing(sqlite3.connect(path)) as c, c:
            for name in ("init_db.sql", "provenance_schema.sql", "native_telemetry_schema.sql"):
                c.executescript((ROOT / "src" / name).read_text(encoding="utf-8"))
            c.execute("ALTER TABLE backend_metric_samples ADD COLUMN native_scrape_id INTEGER")
            c.execute("PRAGMA user_version=11")
            c.execute("CREATE TABLE s05_review_identity (name TEXT PRIMARY KEY)")
            c.execute("INSERT INTO s05_review_identity VALUES (\'S05_V11\')")
            c.execute("INSERT INTO backend_sessions (session_id,machine_id,backend_kind,ownership,"
                      "dispatcher_platform,recorded_at,endpoint) VALUES ('old','m','strata','attached','p','t',?)",
                      (ENDPOINT,))
            c.execute("INSERT INTO backend_native_scrapes (session_id,collected_at,endpoint_path,outcome,duration_ms)"
                      " VALUES ('old','t',?,'ok',1)", (METRICS,))
            c.execute("INSERT INTO backend_native_requests (endpoint,server_epoch,native_request_id,first_scrape_id,"
                      "output_tokens) VALUES (?,1796200000,'abcdef012345',1,5)", (ENDPOINT,))
        self.assertEqual(review_path(self.root, "S05_V11", True), path)
        db = MetricsDatabase(path, ROOT / "src" / "init_db.sql")
        self.assertEqual(review_path(self.root, "S05_V11", True), path)
        db.register_attachment("new", "strata", ENDPOINT)
        self.assertEqual(record(db, "new", ENDPOINT, METRICS, metrics([row()]), "ok", 200, 1), 0)
        with closing(sqlite3.connect(path)) as c:
            self.assertEqual(c.execute("SELECT output_tokens,native_extension_json FROM backend_native_requests").fetchall(),
                             [(5, None)])
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_review_path_exclusive_and_resume_requires_marker(self):
        with self.assertRaises(ValueError):
            review_path(self.root, "Speedy_Win", False)
        path = review_path(self.root, "S05_Test", False)
        with self.assertRaises(FileExistsError):
            review_path(self.root, "S05_Test", False)
        with self.assertRaises(ValueError):
            review_path(self.root, "S05_Test", True)
        MetricsDatabase(path, ROOT / "src" / "init_db.sql")
        with closing(sqlite3.connect(path)) as c, c:
            c.execute("CREATE TABLE s05_review_identity (name TEXT PRIMARY KEY)")
            c.execute("INSERT INTO s05_review_identity VALUES ('S05_Test')")
        self.assertEqual(review_path(self.root, "S05_Test", True), path)
        self.assertEqual(path, self.root.resolve() / "instances" / "S05_Test" / "data" / "metrics.s05-review.db")

    def test_review_path_rejects_redirected_instance(self):
        outside = self.root / "outside"
        outside.mkdir()
        instances = self.root / "instances"
        instances.mkdir()
        try:
            (instances / "S05_Link").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks unavailable on this host")
        with self.assertRaises(ValueError):
            review_path(self.root, "S05_Link", False)
        self.assertFalse((outside / "data").exists())


if __name__ == "__main__":
    unittest.main()
