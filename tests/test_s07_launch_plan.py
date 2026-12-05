"""Offline LaunchPlan contract. The fixture has no executable engine or model weights."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from launch_plan import compile_plan, encoded, main, PlanError, publish
from s07_speedy_review import host_comparison, run
from strata_attach import StrataBackend

MODEL = "qwen3.8-flash-next-iq3_s"
GUID = "610d1d46-f366-424e-9cc5-2dd15b2cad66"
SECRET = "private-sentinel-do-not-export"


class LaunchPlanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.instance = self.root / "Speedy_Win"
        shutil.copytree(ROOT / "examples/s07-speedy", self.instance)
        (self.instance / "instance.yaml").write_text("machine_guid: " + GUID)
        self.terminal = self.root / "native installation"
        self.python = ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
        for filename in [
            self.python,
            "serve/server.py",
            "strata_cli/__init__.py",
            "worker/engine",
            "tokenizer/vocab.json",
            "worker/pack/index",
            "worker/models/qwen file.gguf",
            "worker/mtp/rt/experts.bin",
            "worker/vision",
            "worker/projector",
        ]:
            f = self.terminal / filename
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_text('PRODUCT_VERSION = "0.2.24"\n' if filename.endswith("__init__.py") else "")
        self.native = dict(
            model_name=MODEL,
            cwd="worker",
            exe="engine",
            tokenizer="tokenizer",
            args=[
                "--native",
                "models/qwen file.gguf",
                "--pack=pack",
                "--mtp",
                "mtp/rt",
                "--max-context 131072",
                "--future-mode",
                "unknown",
            ],
            vision=dict(exe="vision", model="models/qwen file.gguf", mmproj="projector"),
            private_extension=SECRET,
        )
        self.config = self.terminal / "strata-iq3_s.json"
        self.config.write_bytes(encoded(self.native))
        self.ensemble = self.instance / "ensembles/strata-roles.yaml"
        self.profile = self.instance / "profiles/qwen-flash-iq3-s.yaml"
        self.engine = self.instance / "engines/strata.yaml"
        self.legacy = self.instance / "ensembles/3090.yaml"
        self.legacy.write_text("""models:
  - {alias: sparringpartner, profile: 'gemma_q8,8'}
  - {alias: agent, profile: 'gemma_q8,8', target: sparringpartner}
  - {alias: context_king, profile: long}
  - {alias: uncensored, profile: another}
""")
        self.args = [
            "--instance",
            str(self.instance),
            "--ensemble",
            "strata-roles",
            "--engine-root",
            str(self.terminal),
            "--legacy-ensemble",
            "3090",
        ]

    def compile(self, **kwargs):
        return compile_plan(self.instance, "strata-roles", self.terminal, legacy="3090", **kwargs)

    def cli(self, *args):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = main([*self.args, *map(str, args)])
        self.assertNotIn(SECRET, out.getvalue())
        return code, out.getvalue()

    def test_golden_plan_and_attach_consumer(self):
        with patch.dict(os.environ, {"STRATA_API_KEY": SECRET, "STRATA_NATIVE_KEY": SECRET}):
            b = self.compile()
        p = deepcopy(b["plan.json"])
        self.assertEqual(p.pop("plan_digest"), hashlib.sha256(encoded(p)).hexdigest())
        self.assertEqual(p.pop("attach_sha256"), hashlib.sha256(encoded(b["strata-attach.json"])).hexdigest())
        source_hashes = p.pop("sources")
        for key, digest in source_hashes.items():
            self.assertEqual(
                digest,
                hashlib.sha256((self.instance / key.removeprefix("instance/")).read_bytes()).hexdigest(),
            )
        self.assertEqual(
            sorted(source_hashes),
            sorted(
                "instance/" + f
                for f in (
                    "instance.yaml",
                    "engines/strata.yaml",
                    "profiles/qwen-flash-iq3-s.yaml",
                    "ensembles/strata-roles.yaml",
                    "ensembles/3090.yaml",
                )
            ),
        )
        service = p["services"]["strata"]
        native = service.pop("native_inputs")
        self.assertEqual(
            native,
            {
                "native_config": {
                    "path": str(self.config),
                    "sha256": hashlib.sha256(self.config.read_bytes()).hexdigest(),
                },
                "shared_settings_sha256": None,
                "server_sha256": hashlib.sha256(b"").hexdigest(),
                "engine_sha256": hashlib.sha256(b"").hexdigest(),
                "version_source_sha256": hashlib.sha256(
                    (self.terminal / "strata_cli/__init__.py").read_bytes()
                ).hexdigest(),
            },
        )
        self.assertEqual(
            service.pop("argv"),
            [
                str(self.terminal / self.python),
                str(self.terminal / "serve/server.py"),
                "--engine",
                "strata",
                "--config",
                str(self.config),
                "--host",
                "127.0.0.1",
                "--port",
                "8080",
                "--parallel",
                "1",
            ],
        )
        self.assertEqual(
            service.pop("roots"),
            dict(
                engine=str(self.terminal), data=str(self.terminal), model=str(self.terminal / "worker/models")
            ),
        )
        self.assertEqual(service.pop("cwd"), str(self.terminal))
        golden = json.loads((ROOT / "tests/fixtures/s07-speedy-plan.json").read_bytes())
        self.assertEqual(p, golden)
        self.assertNotIn(SECRET, encoded(b).decode())
        self.assertNotIn("unknown", encoded(b).decode())
        backend = StrataBackend.from_mapping(b["strata-attach.json"], environ={"STRATA_NATIVE_KEY": SECRET})
        self.assertEqual(backend.sampling["agent"], golden["aliases"]["agent"]["parameters"])

    def test_normal_entry_preview_and_managed_mode_guard(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        entry = [sys.executable, str(ROOT / "src/dispatcher.py")]
        preview = subprocess.run([*entry, "plan", *self.args], capture_output=True, check=True)
        self.assertEqual(json.loads(preview.stdout), self.compile()["plan.json"])
        for kind, selected in (("--ensemble", "strata-roles"), ("--profile", "qwen-flash-iq3-s")):
            cli = subprocess.run(
                [*entry, "serve", "--instance", str(self.instance), kind, selected],
                timeout=10,
                capture_output=True,
            )
            self.assertNotEqual(0, cli.returncode)
            self.assertIn(b"compile-only plan", cli.stderr)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_snapshot_drift_and_refusal_to_overwrite(self):
        snapshot = self.root / "snapshot"
        self.assertEqual(0, self.cli("--snapshot", snapshot)[0])
        initial = {p: p.read_bytes() for p in snapshot.iterdir()}
        self.assertEqual(0, self.cli("--check", snapshot)[0])
        self.native["private_extension"] += "changed"
        self.config.write_bytes(encoded(self.native))
        self.assertEqual(1, self.cli("--check", snapshot)[0])
        self.assertIn("/native_config/sha256", self.cli("--check", snapshot)[1])
        self.assertEqual(2, self.cli("--snapshot", snapshot)[0])
        self.assertEqual(initial, {p: p.read_bytes() for p in snapshot.iterdir()})
        sidecar = self.config.with_suffix(".shared-settings.json")
        sidecar.write_text(SECRET)
        self.assertIn("shared_settings_sha256", self.cli("--check", snapshot)[1])
        attach = snapshot / "strata-attach.json"
        attach.write_bytes(encoded({SECRET: SECRET}))
        self.assertIn("strata-attach.json", self.cli("--check", snapshot)[1])

    def test_source_changes_while_taking_snapshot(self):
        first = self.compile()
        self.config.write_bytes(encoded({**self.native, "future": True}))
        with patch("launch_plan.compile_plan", side_effect=[first, self.compile()]):
            code, output = self.cli("--snapshot", self.root / "unstable")
        self.assertEqual(code, 2)
        self.assertIn("changed during compilation", output)
        self.assertFalse((self.root / "unstable").exists())

    def test_partial_write_never_publishes(self):
        with self.assertRaises(ValueError):
            publish(self.root / "bad", {"plan.json": {}, "strata-attach.json": float("nan")})
        self.assertFalse((self.root / "bad").exists())
        self.assertEqual([], list(self.root.glob(".s07-*")))

    def test_changed_roots_and_data_resolution(self):
        first = self.compile()["plan.json"]
        other = self.root / "second terminal"
        shutil.copytree(self.terminal, other)
        p = compile_plan(
            self.instance, "strata-roles", other, self.terminal, other / "worker", legacy="3090"
        )["plan.json"]
        self.assertNotEqual(first["plan_digest"], p["plan_digest"])
        self.assertEqual(p["services"]["strata"]["native_inputs"]["native_config"]["path"], str(self.config))
        self.assertEqual(first["aliases"], p["aliases"])
        with self.assertRaisesRegex(PlanError, "outside"):
            self.compile(model_root=other)

    def test_mtp_directory_from_native_setup(self):
        # The Qwen engine receives a runtime directory, including when given an absolute path.
        rt = self.terminal / "worker/mtp/rt"
        index = self.native["args"].index("--mtp")
        self.native["args"][index + 1] = str(rt)
        self.config.write_bytes(encoded(self.native))
        self.assertEqual(0, self.cli()[0])

        for invalid in (rt / "experts.bin", rt / "missing"):
            with self.subTest(path=invalid):
                self.native["args"][index + 1] = str(invalid)
                self.config.write_bytes(encoded(self.native))
                code, message = self.cli()
                self.assertEqual(2, code)
                self.assertIn("MTP runtime directory", message)
                self.assertNotIn(str(rt), message)

        # Native setup can retain the path even when the alternative drafter is selected or MTP is off.
        for settings in ({"mtp": False}, {"drafting": "off"}, {"drafting": "dflash2"}):
            with self.subTest(settings=settings):
                self.config.write_bytes(encoded({**self.native, **settings}))
                self.assertEqual(0, self.cli()[0])
        self.config.write_bytes(encoded({**self.native, "mtp": False, "drafting": "mtp"}))
        self.assertEqual(2, self.cli()[0])  # An explicit MTP selection overrides the old toggle.
        del self.native["args"][index : index + 2]
        self.config.write_bytes(encoded(self.native))
        self.assertEqual(0, self.cli()[0])

    def test_invalid_native_resources_and_version(self):
        for key, value in (
            ("args", ["--pack", "worker"]),
            ("vision", None),
            ("model_name", "another"),
            ("tokenizer", "missing"),
            ("args", [*self.native["args"], "--context", "1"]),
        ):
            with self.subTest(key=key):
                self.config.write_bytes(encoded({**self.native, key: value}))
                self.assertEqual(2, self.cli()[0])
        for raw in (b"{}", b'{"args":1,"args":2}', b"{", b"null"):
            self.config.write_bytes(raw)
            self.assertEqual(2, self.cli()[0])
        self.config.write_bytes(encoded(self.native))
        (self.terminal / "strata_cli/__init__.py").write_text('PRODUCT_VERSION = "0.2.25"')
        self.assertIn("terminal version", self.cli()[1])

    def test_layer_precedence_and_source_drift(self):
        self.profile.write_text(
            self.profile.read_text() + "\ndefaults: {model: qwen}\nserve: {sampling: {top_k: 42}}"
        )
        self.engine.write_text(self.engine.read_text() + "\nsampling: {top_p: 0.75, top_k: 10}")
        p = self.compile()["plan.json"]
        self.assertIn("defaults/qwen.yaml", p["sources"])
        self.assertEqual(0.75, p["aliases"]["sparringpartner"]["parameters"]["top_p"])
        self.assertEqual(42, p["aliases"]["sparringpartner"]["parameters"]["top_k"])
        self.assertEqual(20, p["aliases"]["agent"]["parameters"]["top_k"])
        self.profile.write_text(self.profile.read_text() + "\n# owner reviewed\n")
        self.assertNotEqual(p["plan_digest"], self.compile()["plan.json"]["plan_digest"])

    def test_invalid_declarations_do_not_leak(self):
        original = self.ensemble.read_text()
        for text in (
            original + "\nplan_version: 1",
            original + "\nllama_args: " + SECRET,
            original.replace("high", SECRET),
            original.replace("target: sparringpartner", "target: unknown"),
            self.legacy.read_text(),
        ):
            self.ensemble.write_text(text)
            self.assertEqual(2, self.cli()[0])
        self.ensemble.write_text(original)
        self.engine.write_text(self.engine.read_text().replace("127.0.0.1", SECRET + "@127.0.0.1"))
        self.assertEqual(2, self.cli()[0])

    def test_host_diagnostic_reports_only_public_option_names(self):
        service = self.compile()["plan.json"]["services"]["strata"]
        service["argv"].append("--offline")
        host = self.root / "host.json"
        actual = dict(working_directory=service["cwd"], executable=service["argv"][0],
                      arguments=service["argv"][1:], environment=dict.fromkeys(service["env_refs"], SECRET))
        args = actual["arguments"]
        # argparse accepts both spellings of a valued option. Compare them equally.
        port = args.index("--port")
        args[port:port + 2] = ["--port=" + args[port + 1]]
        host.write_bytes(encoded({"services": {"strata": actual}}))
        self.assertEqual([], host_comparison(host, service))
        args.remove("--offline")
        parallel = args.index("--parallel")
        del args[parallel:parallel + 2]
        args.extend(["--parallel=2", "--api-key", "--lazy", "--api-monitor", "--api-monitor",
                     "--before-load=" + SECRET, "--" + SECRET + "=" + SECRET, SECRET])
        host.write_bytes(encoded({"services": {"strata": actual}}))
        self.assertCountEqual(host_comparison(host, service), [
            "--parallel (AIW: 2, plan: 1)", "AIW only: --api-key", "AIW only: --api-monitor (x2)",
            "AIW only: --before-load", "AIW only: unrecognized argument (withheld) (x2)",
            "plan only: --offline",
        ])

    def test_optional_parallel_override_and_native_conflicts(self):
        original = self.engine.read_text()
        for value in ("true", "0", "1025", "1.5", "'2'"):
            with self.subTest(value=value):
                self.engine.write_text(original.replace("parallel: 1", "parallel: " + value))
                self.assertEqual(2, self.cli()[0])
        self.engine.write_text(original.replace("parallel: 1", "parallel: 2"))
        self.assertEqual(["--parallel", "2"], self.compile()["plan.json"]["services"]["strata"]["argv"][-2:])
        for args in (["--batch", "2"], ["--slots=2"]):
            self.config.write_bytes(encoded({**self.native, "args": self.native["args"] + args}))
            self.assertIn("conflicts", self.cli()[1])
        self.config.write_bytes(encoded({**self.native, "args": self.native["args"] + ["--batch", "2"],
                                        "split_engine_note": "native split config"}))
        self.assertEqual(0, self.cli()[0])
        self.engine.write_text(original.replace("parallel: 1", ""))
        self.assertNotIn("--parallel", self.compile()["plan.json"]["services"]["strata"]["argv"])

    def test_parallel_diagnostic_discloses_only_the_bounded_slot_count(self):
        service = self.compile()["plan.json"]["services"]["strata"]
        base = service["argv"][1:-2]
        host = self.root / "host.json"
        for args, wanted in ((["--parallel=1"], []), (["--parallel", "02"], ["--parallel (AIW: 2, plan: 1)"]),
                             ([], ["--parallel (AIW: no override, plan: 1)"]),
                             (["--parallel=1", "--parallel=1"], ["duplicate or incomplete --parallel"]),
                             (["--parallel=" + SECRET], ["--parallel (AIW: invalid (withheld), plan: 1)"])):
            with self.subTest(args=args):
                actual = dict(working_directory=service["cwd"], executable=service["argv"][0],
                              arguments=base + args, environment=dict.fromkeys(service["env_refs"], SECRET))
                host.write_bytes(encoded({"services": {"strata": actual}}))
                self.assertEqual(wanted, host_comparison(host, service))

    def test_owner_runner_compares_installed_declarations(self):
        b = self.compile()
        service = b["plan.json"]["services"]["strata"]
        host = self.root / "host.json"
        actual = dict(
            working_directory=str(self.terminal),
            executable=service["argv"][0],
            arguments=service["argv"][1:],
            environment={r: SECRET for r in service["env_refs"]},
        )
        host.write_bytes(encoded({"services": {"strata": actual}}))
        attach = self.root / "attach.json"
        attach.write_bytes(encoded(b["strata-attach.json"]))
        for expected in (0, 1):
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(
                    expected, run(self.instance, self.terminal, host, self.root / "reviews", attach)
                )
            self.assertNotIn(SECRET, out.getvalue())
            self.assertEqual(expected == 1, "[REVIEW]" in out.getvalue())
            self.assertIn("[PASS]", out.getvalue())
            actual["arguments"].append(SECRET)
            host.write_bytes(encoded({"services": {"strata": actual}}))
            attach.write_bytes(encoded({"unexpected": SECRET}))
