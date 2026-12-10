"""Offline tests for #41; no real models or external HTTP."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("integrity_probe", ROOT/"scripts/integrity/run.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class IntegrityTests(unittest.TestCase):
    def test_suite_and_reverse(self):
        config = yaml.safe_load((ROOT/"scripts/integrity/suite.yaml").read_text(encoding="utf-8"))
        cases = probe.compile_cases(config)
        self.assertEqual(len(cases), 47)
        self.assertEqual(sum(c["kind"] == "execute" for c in cases), 20)
        self.assertEqual(len({c["id"] for c in cases}), len(cases))
        c = next(c for c in cases if c["id"] == "reverse-de")
        self.assertEqual(probe.reverse("Größe Zürich"), "eßörG hcirüZ")
        self.assertEqual(probe.reverse(c["expected"]), c["input"])
        self.assertEqual(probe.score(c, {"actual": c["input"], "finish": "stop"})[0], "mismatch")
        self.assertEqual(probe.score(c, {"actual": c["expected"], "finish": "stop"})[0], "pass")

    def test_long_and_external_provenance(self):
        config = yaml.safe_load((ROOT/"scripts/integrity/suite.yaml").read_text(encoding="utf-8"))
        cases = {c["id"]: c for c in probe.compile_cases(config, long=True)}
        self.assertEqual(len(cases), 74)
        self.assertEqual(len(cases["long-copy-de"]["input"].splitlines()), 96)
        self.assertEqual(probe.reverse(cases["long-reverse-nl"]["expected"]),
                         cases["long-reverse-nl"]["input"])
        self.assertIn("1000 words", cases["long-prose-de"]["prompt"])
        self.assertIn("Unrelated entry 01999", cases["long-retrieval-2000"]["input"])
        source = cases["execute-deu-14"]
        self.assertEqual(source["input"], "g l ü c k l i c h")
        self.assertEqual(source["expected"], "glücklich")
        self.assertEqual(source["source"]["row"], 14)

    def test_diagnostic_budget_and_partial_results(self):
        config = yaml.safe_load((ROOT/"scripts/integrity/suite.yaml").read_text(encoding="utf-8"))
        cases = probe.compile_cases(config, diagnostic=True)
        self.assertEqual(len(cases), 9)
        self.assertFalse(any(c["kind"] == "reverse" for c in cases))
        self.assertEqual(len(next(c for c in cases if c["id"] == "long-copy-de")["input"].splitlines()), 16)
        def exchange(base, route, token, body=None, timeout=15):
            return '{"data":[{"id":"issue41"}]}'
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(probe, "exchange", exchange), patch.object(
                    probe, "call", return_value={"actual":"bad","finish":"stop","duration_s":0.1}) as call:
                code = probe.main(["upstream","--diagnostic","--out",directory])
            self.assertEqual(code, 1)
            self.assertEqual(call.call_count, 3)
            folder = next(Path(directory).iterdir())
            summary = json.loads((folder/"summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "failure_limit")
            self.assertEqual(summary["planned_checks"], 9)
            self.assertEqual(summary["completed_checks"], 3)
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(probe, "exchange", exchange), patch.object(
                    probe, "call", side_effect=[{"actual":"bad","finish":"stop"}, KeyboardInterrupt()]):
                code = probe.main(["upstream","--diagnostic","--out",directory])
            self.assertEqual(code, 130)
            folder = next(Path(directory).iterdir())
            summary = json.loads((folder/"summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "interrupted")
            self.assertEqual(summary["completed_checks"], 1)

    def test_railway_reference(self):
        config = yaml.safe_load((ROOT/"scripts/integrity/railway.yaml").read_text(encoding="utf-8"))
        cases = probe.compile_cases(config)
        self.assertEqual(len(cases), 1)
        case = cases[0]
        self.assertEqual(case["id"], "railway-de")
        self.assertEqual(case["prompt"], "Erstelle einen ausführlichen, deutschsprachigen Fachartikel über die physikalischen und technischen Grundlagen des schweizerischen Eisenbahnnetzes.\n\nBehandle dabei Energieversorgung, Fahrleitung, Traktion, Bremsphysik, Sicherungstechnik, Streckentopologie und Betriebsführung.\n\nVerwende etwa 1500 Wörter, konkrete technische Beispiele, Zahlenwerte, Fachbegriffe und physikalische Zusammenhänge. Gliedere den Artikel in acht Kapitel.")
        self.assertEqual(config["sampling"]["max_tokens"], 4096)
        self.assertEqual(probe.score(case, {"actual":"Kraft F = μ·m·g", "finish":"stop"}),
                         ("unscored_prose", {}))
        self.assertEqual(probe.score(case, {"actual":"elektronische防滑-Regelungen", "finish":"stop"}),
                         ("script_alert", {"CJK":2}))

    def test_speed_projection_override_and_manifest(self):
        def exchange(base, route, token, body=None, timeout=15):
            self.assertEqual(route, "/v1/models")
            return '{"data":[{"id":"qwen3.8-flash-next-iq3_s"}]}'
        for switch, expected in (("on", True), ("off", False)):
            with tempfile.TemporaryDirectory() as directory:
                with patch.dict(os.environ, {"STRATA_NATIVE_KEY": "synthetic-test-key"}), \
                     patch.object(probe, "exchange", exchange), \
                     patch.object(probe, "call", return_value={"actual":"bad","finish":"stop"}) as call:
                    code = probe.main(["strata","--quick","--case","reverse-nl",
                                       "--speed-projection",switch,"--out",directory])
                self.assertEqual(code, 1)
                self.assertEqual(call.call_count, 2)
                for invocation in call.call_args_list:
                    self.assertIs(invocation.args[2]["experimental_speed_projection"], expected)
                folder = next(Path(directory).iterdir())
                manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
                self.assertIs(manifest["requested_parameters"]["experimental_speed_projection"], expected)
                self.assertIsNone(manifest["engine_effective_settings"])
        with patch.object(probe, "exchange") as exchange_mock:
            with self.assertRaises(SystemExit):
                probe.main(["upstream","--quick","--speed-projection","off"])
            exchange_mock.assert_not_called()

    def test_console_failure_color(self):
        for outcome in ("mismatch", "script_alert", "request_error", "truncated", "incomplete"):
            self.assertEqual(probe.console_outcome("example", outcome, True),
                             "\x1b[31;1mexample\x1b[0m")
            self.assertEqual(probe.console_outcome("example", outcome, False), "example")
        for outcome in ("pass", "unscored_prose", "skipped_stage"):
            self.assertEqual(probe.console_outcome("example", outcome, True), "example")
        with patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertFalse(probe.console_color_enabled())

    def test_mapping_and_scripts(self):
        case = {"expected": {"A": "+1", "B": "-2"}}
        for actual in ('{"A":"-2","B":"+1"}', '{"A":"+1","A":"+1","B":"-2"}', '{"A":1,"B":-2}'):
            self.assertEqual(probe.score(case, {"actual": actual, "finish": "stop"})[0], "mismatch")
        self.assertEqual(probe.score(case, {"actual": '{"B":"-2","A":"+1"}', "finish": "stop"})[0], "pass")
        self.assertEqual(probe.score({"expected":"abc"}, {"actual":"abc安装","finish":"stop"}),
                         ("mismatch", {"CJK":2}))
        case = {"expected":None, "scripts":["LATIN"]}
        self.assertEqual(probe.score(case, {"actual":"correct","finish":"stop"})[0], "unscored_prose")
        self.assertEqual(probe.score(case, {"actual":"abc安装","finish":"stop"})[0], "script_alert")
        self.assertEqual(probe.score(case, {"actual":"abc","finish":"length"})[0], "truncated")

    def test_sse_and_nonstream(self):
        chunks = [
            {"choices":[{"index":0,"delta":{"reasoning_content":"hidden"}}]},
            {"choices":[{"index":0,"delta":{"content":"Grö"}}]},
            {"choices":[{"index":0,"delta":{"content":"ße"},"finish_reason":"stop"}]}
        ]
        raw = "".join("data: "+json.dumps(c, ensure_ascii=False)+"\r\n\r\n" for c in chunks)
        with self.assertRaises(ValueError):
            probe.decode(raw, True)
        result = probe.decode(raw+"data: [DONE]\r\n\r\n", True)
        self.assertEqual(result["actual"], "Größe")
        self.assertEqual(result["reasoning"], "hidden")
        self.assertEqual(result["finish"], "stop")
        body = {"choices":[{"message":{"content":"Größe","reasoning_content":"hidden"},"finish_reason":"stop"}]}
        self.assertEqual(probe.decode(json.dumps(body), False), result)

    def test_reports_roundtrip_identity_model_fails(self):
        def exchange(base, route, token, body=None, timeout=15):
            if route == "/v1/models":
                return '{"data":[{"id":"issue41"}]}'
            raise AssertionError(route)
        def call(base, token, body, timeout):
            prompt = body["messages"][0]["content"]
            return {"actual":prompt.split("\n",1)[1], "finish":"stop"}
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(probe, "exchange", exchange), patch.object(probe, "call", call):
                code = probe.main(["upstream","--quick","--case","reverse-de","--out",directory])
            self.assertEqual(code, 1)
            folder = next(Path(directory).iterdir())
            rows = [json.loads(line) for line in (folder/"results.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["outcome"], "mismatch")
            self.assertEqual(rows[1]["outcome"], "pass")
            self.assertFalse(rows[1]["roundtrip_pass"])
            self.assertTrue((folder/"summary.csv").is_file())
            self.assertTrue((folder/"manifest.json").is_file())


if __name__ == "__main__":
    unittest.main()
