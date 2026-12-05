"""AIW inventory fixture, real localhost listener and SQLite; never start an inference engine."""
import asyncio
from contextlib import closing, ExitStack
from datetime import timedelta
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_s03_strata_contract import incoming
import test_s07_launch_plan as s07
import dispatcher_core as core
from aiw_handoff import accept, checked_snapshot, utcnow, validate_receipt
from launch_plan import PlanError, encoded, publish, sha
from s08_aiw_gateway import issue_receipt


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.fixture = s07.LaunchPlanTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.fixture.ensemble.write_text(self.fixture.ensemble.read_text().replace("effort: high", "effort: medium"))
        self.bundle = self.fixture.compile()
        self.plan = self.bundle["plan.json"]
        self.svc = self.plan["services"]["strata"]
        self.snapshot = self.root / "snapshot"
        publish(self.snapshot, self.bundle)

    def test_reviewed_sources_and_both_artifacts(self):
        def check():
            return checked_snapshot(self.fixture.instance, self.snapshot, self.plan["plan_digest"])
        self.assertEqual(check(), self.bundle)
        attach = self.snapshot / "strata-attach.json"
        attach.write_bytes(attach.read_bytes() + b" ")
        with self.assertRaises(PlanError):
            check()
        attach.write_bytes(encoded(self.bundle["strata-attach.json"]))
        self.fixture.profile.write_text(self.fixture.profile.read_text() + "\n")
        with self.assertRaises(PlanError):
            check()

    def listener(self):
        # Synthetic Strata returns the forwarded body so wire assertions are independent of SQL.
        script = self.root / "http fixture.py"
        script.write_text("""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def reply(self, obj):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(obj).encode())
    def do_GET(self): self.reply({"data":[{"id":"qwen3.8-flash-next-iq3_s"}]})
    def do_POST(self): self.reply(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
server = HTTPServer(("127.0.0.1",0), Handler)
print(server.server_port, flush=True)
server.serve_forever()
""")
        # Use the installed base interpreter so the listener is our direct child on both OSes.
        argv = [sys._base_executable, str(script), "--port", "0"]
        process = subprocess.Popen(argv, cwd=self.root, stdout=subprocess.PIPE, text=True)
        def cleanup():
            process.terminate()
            process.wait(timeout=8)
            process.stdout.close()
        self.addCleanup(cleanup)
        port = int(process.stdout.readline())
        endpoint = f"http://127.0.0.1:{port}"
        self.svc.update(endpoint=endpoint, argv=argv, cwd=str(self.root))
        self.bundle["strata-attach.json"]["endpoint"] = endpoint
        self.plan["attach_sha256"] = sha(encoded(self.bundle["strata-attach.json"]))
        del self.plan["plan_digest"]
        self.plan["plan_digest"] = sha(encoded(self.plan))
        self.host = {"services": {"strata": {"enabled": True, "arguments": argv[1:], "executable": argv[0],
                    "working_directory": str(self.root), "environment": dict.fromkeys(self.svc["env_refs"], "x"),
                    "secret_environment": {}, "integrity_files": [str(self.snapshot / "plan.json")]}}}
        (self.root / "native-host.json").write_bytes(encoded(self.host))
        self.aiw = {"verified_windows_supervisor_pid": lambda folder: os.getpid(),
                    "windows_process_identity": lambda pid: {"pid": pid, "exe": sys.executable, "created": "0"*16},
                    "windows_is_supervised_pid": lambda pid, owner, processes: pid in (process.pid, owner),
                    "windows_tcp_process_inventory": lambda ports: ([{"pid": process.pid, "port":port}], {})}
        key = patch.dict(os.environ, {"STRATA_NATIVE_KEY": "synthetic"})
        key.start()
        self.addCleanup(key.stop)
        # Some kernels report process creation time at clock-tick resolution.
        os.utime(self.snapshot / "plan.json", (1, 1))
        return process

    def receipt(self):
        return issue_receipt(self.bundle, self.snapshot, self.aiw, self.root)

    def test_stale_wrong_digest_endpoint_process_or_foreign_tree(self):
        process = self.listener()
        receipt = self.receipt()
        for change in ({"plan_digest": "a"*64}, {"endpoint": "http://127.0.0.1:1"},
                       {"ready_model": "different"}, {"supervisor": {**receipt["supervisor"], "pid":331}}, {"process": {**receipt["process"], "started_at": "2000-01-01"}},
                       {"ready_at": (utcnow()+timedelta(days=1)).isoformat()}):
            with self.subTest(change=change), self.assertRaises(PlanError):
                accept(self.bundle, {**receipt, **change}, receipt["supervisor"])
        with self.assertRaises(PlanError):
            validate_receipt(self.plan, receipt, receipt["process"], receipt["supervisor"], utcnow()+timedelta(minutes=4))
        self.aiw["windows_is_supervised_pid"] = lambda *args: False
        with self.assertRaises(PlanError):
            self.receipt()
        self.assertIsNone(process.poll())

    def test_repeated_foreground_attach_detach_overrides_and_failure(self):
        process = self.listener()
        registry = self.root / "clients.json"
        registry.write_bytes(encoded({"schema_version": 1, "clients": [
            {"id": "hermes-laptop", "token_sha256": "f"*64, "policy": "default"}]}))
        instance = self.root / "instances/Speedy_Win"
        instance.mkdir(parents=True)
        (instance / "instance.yaml").write_text("machine_guid: " + self.plan["machine_guid"])
        path = instance / "data/metrics.db"
        for iteration in range(2):
            receipt = self.receipt()
            backend = accept(self.bundle, receipt, receipt["supervisor"])
            async def exercise(app):
                async with app.router.lifespan_context(app):
                    self.assertEqual((await core.api_stop()).status_code, 409)
                    self.assertEqual((await core.api_switch_ensemble(core.ServeRequest(ensemble="3090"))).status_code, 409)
                    for alias, extra, effort in (("agent", {}, "none"), ("sparringpartner", {}, "medium"),
                                                 ("sparringpartner", {"reasoning_effort":"low"}, "low")):
                        req = incoming({"model":alias, **extra}, client="hermes-laptop", policy="default")
                        resp = await core.proxy_to_llama("chat/completions", req)
                        self.assertEqual(resp.status_code, 200)
                        self.assertEqual(json.loads(resp.body)["reasoning_effort"], effort)
                    if iteration:
                        self.assertIsNone(process.poll())
                        # Only the fixture owner stops its own listener.
                        process.terminate()
                        process.wait(timeout=8)
                        resp = await core.proxy_to_llama("chat/completions", incoming({"model":"agent"}))
                        self.assertEqual(resp.status_code, 503)
            with ExitStack() as stack:
                for field in ("orchestrator", "CLIENT_SECURITY", "DATA_DIR", "PROFILES_DIR", "ENSEMBLES_DIR"):
                    stack.enter_context(patch.object(core, field, getattr(core, field)))
                stack.enter_context(patch.object(core, "PROJECT_ROOT", self.root))
                stack.enter_context(patch.object(core.app.router, "lifespan_context", core.app.router.lifespan_context))
                stack.enter_context(patch.dict(os.environ, DISPATCHER_CLIENT_CONFIG=str(registry)))
                stack.enter_context(patch.object(sys, "argv", ["dispatcher", "serve", "--instance", "Speedy_Win",
                                                               "--strata-config", str(self.snapshot/"strata-attach.json")]))
                stack.enter_context(patch.object(core.uvicorn, "run", side_effect=lambda app, **kw: asyncio.run(exercise(app))))
                spawn = stack.enter_context(patch("asyncio.create_subprocess_exec", side_effect=AssertionError))
                core.main(verified_backend=backend)
                spawn.assert_not_called()
            if not iteration:
                self.assertIsNone(process.poll())
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA query_only=ON")
            db.executescript((s07.ROOT / "scripts/s08_acceptance.sql").read_text())
            self.assertEqual(db.execute("SELECT count(*),count(DISTINCT engine_run_id),count(legacy_run_id) "
                                        "FROM v_engine_sessions").fetchone(), (2,1,0))
            self.assertEqual(db.execute("SELECT count(*) FROM v_engine_lifecycle WHERE event_type='attachment_closed'").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT count(*) FROM v_engine_configuration WHERE source='aiw_process_receipt'").fetchone()[0], 2)
            row = db.execute("SELECT resolved_policy_json, forwarded_params_json, engine_observed_params_json "
                             "FROM v_engine_requests WHERE client_params_json LIKE '%low%' LIMIT 1").fetchone()
            self.assertEqual((json.loads(row[0])["reasoning_effort"], json.loads(row[1])["reasoning_effort"], row[2]),
                             ("medium", "low", None))
            self.assertEqual(db.execute("SELECT outcome,forwarded_params_json FROM v_engine_requests "
                                        "ORDER BY request_id DESC LIMIT 1").fetchone(), ("transport_error",None))
