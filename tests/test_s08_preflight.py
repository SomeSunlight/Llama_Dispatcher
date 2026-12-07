"""Exercise read-only review and stopped-host staging in a disposable Speedy layout."""
from contextlib import nullcontext, closing, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_s07_launch_plan as s07
import s08_speedy
from launch_plan import PlanError, encoded
from metrics_backup import create


def repository(root):
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=CI", "-c", "user.email=ci@example.test",
                                                "commit", "-qm", "fixture"]):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


class PreflightTests(unittest.TestCase):
    def setUp(self):
        f = s07.LaunchPlanTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f = f
        self.prod = f.root / "Services" / "Dispatcher"
        (self.prod / "instances").mkdir(parents=True)
        self.instance = self.prod / "instances/Speedy_Win"
        f.ensemble.write_text(f.ensemble.read_text().replace("effort: high","effort: medium"))
        bundle = f.compile()
        self.plan = bundle["plan.json"]
        attach = deepcopy(bundle["strata-attach.json"])
        attach["aliases"]["sparringpartner"]["parameters"]["reasoning_effort"] = "high"
        shutil.copytree(f.instance, self.instance)
        repository(self.instance)
        def file(name, body=b""):
            path = f.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            return str(path)
        source = Path(file("host/native-host.json"))
        self.host = source
        role = file("roles.json", encoded({"aliases":{a:{"parameters":v["parameters"]} for a,v in attach["aliases"].items()}}))
        registry = file("clients.json", encoded({"schema_version":1,"clients":[
            {"id":name,"token_sha256":str(i)*64,"policy":"default"}
            for i,name in enumerate(("hermes-laptop","webui-wsl","webui-host"),1)]}))
        gateway = file("Services/Dispatcher/scripts/s03_speedy_gateway.ps1")
        cfg = file("Caddyfile", b'not header Authorization "Bearer {$SPEEDY_API_KEY}"\n'
                   b"header_up Authorization {http.request.header.Authorization}\nhandle /strata/v1/*\nreverse_proxy 127.0.0.1:8080\nhandle /v1/*\nreverse_proxy 127.0.0.1:8001")
        svc = self.plan["services"]["strata"]
        host_args = svc["argv"][1:].copy()
        host_args[host_args.index("--parallel")+1] = "2"
        self.original = encoded({"services":{
            "dispatcher":{"enabled":True,"arguments":["-File",gateway,"-RoleAliasesFile",role,"-ClientConfig",registry,
                "-DpapiKeyFile",file("key.dpapi")],"listen_ports":[8001],"environment":{},"secret_environment":{}},
            "strata":{"enabled":True,"arguments":host_args,"executable":svc["argv"][0],"working_directory":svc["cwd"],
                "integrity_files":[svc["argv"][1]],"listen_ports":[8080],"environment":dict.fromkeys(svc["env_refs"],"private")},
            "caddy":{"enabled":True,"working_directory":str(f.root),"arguments":["--config",cfg],"listen_ports":[443]}}})
        source.write_bytes(self.original)
        self.approval = file("host/strata-launch-approved.json",b"original approval")
        file("aiw/tools/aiw-services.py")
        repository(f.root / "aiw")
        self.args = SimpleNamespace(agent_client=None, wsl_webui_client="webui-wsl", windows_webui_client="webui-host",
                 engine_root=f.terminal, services_dir=source.parent, aiw_root=f.root / "aiw",
                 production=self.prod, historical=f.root / "legacy/Speedy_Win", backup=[], store=f.root/"backups",
                 work=f.root/"private/S08", s03_attach=Path(file("attach.json",encoded(attach))), stage_digest=None)
        for inst in (self.args.historical,self.prod / "instances/Speedy_S03_Stage", self.instance):
            db = inst / "data/metrics.db"
            db.parent.mkdir(parents=True)
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("CREATE TABLE execution_runs(timestamp TEXT)")
            create(db, self.args.store)
        self.aiw = dict.fromkeys(("verified_windows_supervisor_pid", "windows_process_identity", "windows_tcp_process_inventory",
                "windows_is_supervised_pid"), Mock())
        self.aiw.update(windows_start_lock=lambda folder:nullcontext(), windows_supervisor_state_path=lambda folder:folder/"owner",
                        windows_process_compose_pids=lambda:set(), windows_all_listeners=lambda ports:set())

    def run_check(self):
        with patch.object(s08_speedy,"ROOT",self.prod), patch.object(s08_speedy, "verify_rollback_host"), patch("runpy.run_path",side_effect=lambda path:
                {"validate":lambda host:None} if path.endswith("native-host.py") else self.aiw):
            s08_speedy.prepare(self.args)

    def test_preview_stopped_stage_and_intact_rollback(self):
        self.run_check()
        self.assertEqual(self.host.read_bytes(),self.original)
        self.assertFalse(self.args.work.exists())
        self.args.stage_digest = "wrong"
        with self.assertRaises(PlanError):
            self.run_check()
        self.args.stage_digest = self.plan["plan_digest"]
        owner = self.args.services_dir / "owner"
        owner.touch()
        with self.assertRaises(PlanError):
            self.run_check()
        self.assertEqual(self.host.read_bytes(),self.original)
        owner.unlink()
        self.run_check()
        work = self.args.work
        self.assertEqual((work/"native-host.before.json").read_bytes(), self.original)
        self.assertEqual((work/"strata-launch-approved.before.json").read_bytes(), Path(self.approval).read_bytes())
        self.assertEqual((work/"snapshot/plan.json").read_bytes(),encoded(self.plan))
        staged = json.loads(self.host.read_bytes())["services"]
        self.assertEqual(staged["strata"]["arguments"], self.plan["services"]["strata"]["argv"][1:])
        self.assertEqual(staged["caddy"],json.loads(self.original)["services"]["caddy"])
        self.assertIn("scripts/s08_aiw_gateway.py", staged["dispatcher"]["arguments"])
        self.assertNotIn("STRATA_NATIVE_KEY", staged["dispatcher"]["environment"])
        with self.assertRaises(PlanError):
            self.run_check()

    def test_missing_backup_blocks_before_mutating_any_private_file(self):
        self.args.store = self.f.root / "empty-store"
        self.args.stage_digest = self.plan["plan_digest"]
        with self.assertRaisesRegex(PlanError,"backup"):
            self.run_check()
        self.assertFalse(self.args.work.exists())
        self.assertEqual(self.host.read_bytes(), self.original)


    def test_gateway_registration_can_have_an_operator_defined_or_legacy_name(self):
        registry = self.f.root / "clients.json"
        doc = json.loads(registry.read_bytes())
        for c, id_ in zip(doc["clients"], ("goose-wsl", "webui-linux", "webui-win")):
            c["id"] = id_
        registry.write_bytes(encoded(doc))
        before = registry.read_bytes()
        output = StringIO()
        with redirect_stdout(output):
            with self.assertRaisesRegex(PlanError, "--agent-client"):
                s08_speedy.check_client_roles(registry, None, "webui-linux", "webui-win")
            s08_speedy.check_client_roles(registry, "goose-wsl", "webui-linux", "webui-win")
        self.assertIn("goose-wsl=default", output.getvalue())
        self.assertNotIn("token_sha256", output.getvalue())
        for c in doc["clients"]:
            self.assertNotIn(c["token_sha256"], output.getvalue())
        self.assertEqual(registry.read_bytes(), before)

    def test_ambiguous_hermes_labels_wrong_policy_and_shared_or_missing_ids(self):
        registry = self.f.root / "clients.json"
        doc = json.loads(registry.read_bytes())
        doc["clients"].append({"id":"hermes-old","policy":"enforce","token_sha256":"a"*64})
        registry.write_bytes(encoded(doc))
        for selection, message in [
                ((None, "webui-wsl", "webui-host"), "--agent-client"),
                (("hermes-old", "webui-wsl", "webui-host"), "has policy enforce"),
                (("hermes-laptop", "hermes-laptop", "webui-host"), "distinct"),
                (("hermes-laptop", "webui-wsl", "absent"), "--windows-webui-client")]:
            with self.subTest(selection=selection), self.assertRaisesRegex(PlanError, message):
                s08_speedy.check_client_roles(registry, *selection)

    def test_passthrough_allows_recovery_review_and_refuses_stage(self):
        registry = self.f.root / "clients.json"
        doc = json.loads(registry.read_bytes())
        doc["clients"][0]["policy"] = "passthrough"
        registry.write_bytes(encoded(doc))
        before = registry.read_bytes()
        out = StringIO()
        with redirect_stdout(out), self.assertRaisesRegex(PlanError, "Other read-only checks passed"):
            self.run_check()
        self.assertIn("[REVIEW] S02:", out.getvalue())
        self.assertIn("[OK] Recovery ", out.getvalue())
        self.assertNotIn("[PASS]", out.getvalue())
        self.args.stage_digest = self.plan["plan_digest"]
        with self.assertRaisesRegex(PlanError, "has policy passthrough"):
            self.run_check()
        self.assertEqual(registry.read_bytes(), before)
        self.assertEqual(self.host.read_bytes(), self.original)
        self.assertFalse(self.args.work.exists())
