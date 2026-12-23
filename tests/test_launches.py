"""Compare portable invocations to the real offline compilers."""
from pathlib import Path
from types import SimpleNamespace
import json
import unittest
from unittest.mock import patch

import test_s00_compiler as legacy
import test_s07_launch_plan as native
import dispatcher
import dispatcher_core as core
from launches import discover, inspect_launch, PlanError, redact


class Saved(unittest.TestCase):
    def fixture(self, case):
        fixture = case()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        root = getattr(fixture, "instance", fixture.root)
        (root / "launches").mkdir()
        self.root = root
        self.args = SimpleNamespace(aiw=False, approved=None, engine_root=getattr(fixture, "terminal", None),
                                    data_root=None, native_models=None)
        return fixture

    def resolve(self, text, extra=()):
        (self.root / "launches/demo.yaml").write_text(text, encoding="utf8")
        return inspect_launch(self.root, "demo", self.args, extra)

    def test_parity(self):
        f = self.fixture(legacy.CompilerCharacterization)
        (self.root / "text.txt").touch()
        with patch.multiple(core.LlamaOrchestrator, **{key: getattr(core.LlamaOrchestrator, key) for key in (
                "load_yaml", "load_profile", "_resolve_server_binary", "compile_task_profile",
                "run_profile_server_loop", "run_server_loop", "run_bench", "run_eval")}), patch.multiple(
                    core, parse_cli_overrides=core.parse_cli_overrides, canonicalize_params=core.canonicalize_params):
            dispatcher.install_runtime_overrides(str(self.root / "bin"), str(self.root))
            for mode in ("serve", "bench", "eval"):
                suffix = "\ndataset: text.txt" if mode == "eval" else ""
                view, argv = self.resolve(f"mode: {mode}\nprofile: work\noptions: {{threads: 2}}" + suffix,
                                          ["-t", "4"])
                params = {"threads": 4}
                if mode == "eval":
                    params["f"] = str((self.root / "text.txt").resolve())
                    self.assertEqual(argv[-1], params["f"])
                binary, compiled, flags = (f.orc.compile_serve_profile("work", params) if mode == "serve"
                                           else f.orc.compile_task_profile("work", mode, params))
                self.assertEqual(view["argv"], [binary, *flags])
                self.assertEqual(view["configured"], compiled)
                self.assertIn(str(self.root / "tiny.gguf"), flags)
            view, _ = self.resolve("mode: serve\nensemble: test\noptions: {models-max: 3}")
            self.assertFalse(list(f.data.iterdir()))
            binary, compiled, flags = f.orc.compile_serve_ensemble("test", {"models-max": 3})
            self.assertEqual(view["argv"], [binary, *flags])
            self.assertEqual(view["configured"], redact(compiled))

    def test_refresh(self):
        self.fixture(legacy.CompilerCharacterization)
        for text in ["mode: eval\nprofile: work\ndataset: ../etc", "mode: bench\nensemble: test",
                     "mode: serve\nensemble: test\nprofile: work", "mode: unknown\nprofile: work",
                     "mode: serve\nprofile: work\noptions: {api-key: secret}",
                     "mode: serve\nprofile: work\noptions: {ctx: 1, c: 2}",
                     "mode: serve\nprofile: work\nprofile: work"]:
            with self.assertRaises(PlanError):
                self.resolve(text)
        (self.root / "launches/copy.yaml").write_text("mode: serve\nprofile: work")
        self.assertEqual({r["backend"] for r in discover(self.root, self.args)}, {"Invalid", "llama.cpp"})
        self.assertNotIn("private", str(redact({"api-key": "private", "flags": ["--api-key", "private"]})))

    def test_strata(self):
        f = self.fixture(native.LaunchPlanTests)
        original = f.config.read_bytes()
        text = "mode: serve\nensemble: strata-roles\n"
        view, before = self.resolve(text)
        self.assertEqual(before, native.compile_plan(f.instance, "strata-roles", f.terminal))
        self.assertNotIn(native.SECRET, json.dumps(view))
        self.assertNotEqual(view["aliases"]["agent"]["parameters"], view["aliases"]["sparringpartner"]["parameters"])
        for option in ("context: 64k", 'vision: "off"', "host: example", "parallel: 0"):
            with self.assertRaises(PlanError):
                self.resolve(text + "options: {" + option + "}")
        self.assertTrue(self.resolve(text + 'options: {mtp: "off"}')[0]["preparation"])
        changed, _ = self.resolve(text + "options: {parallel: 2}")
        self.assertIn("2", changed["argv"])
        self.assertEqual(original, f.config.read_bytes())
        self.assertEqual(before, self.resolve(text)[1])
        f.profile.write_text("engine: strata\npreset: test")
        with self.assertRaisesRegex(PlanError, "setup JSON"):
            self.resolve(text)
