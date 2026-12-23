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
from launches import discover, inspect_launch, new_launch, PlanError, redact


class Saved(unittest.TestCase):
    def fixture(self, case):
        fixture = case()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        root = getattr(fixture, "instance", fixture.root)
        (root / "launches").mkdir()
        if not (root / "instance.yaml").exists():
            (root / "instance.yaml").write_text("machine_guid: " + native.GUID)
        self.root = root
        self.args = SimpleNamespace(aiw=False, approved=None, engine_root=getattr(fixture, "terminal", None),
                                    data_root=None, native_models=None)
        return fixture

    def resolve(self, text, extra=()):
        (self.root / "launches/demo.yaml").write_text(text, encoding="utf8")
        return inspect_launch(self.root, "demo", self.args, extra)

    def test_first_launch_references_approved_ensemble(self):
        f = self.fixture(native.LaunchPlanTests)
        original = f.ensemble.read_bytes()
        self.args.baseline = "strata-roles"
        self.args.aiw = True
        with patch("launches.edit") as editor, patch("builtins.input", side_effect=["daily", ""]):
            new_launch(self.root, self.args)
        copy = self.root / "launches/daily.yaml"
        editor.assert_called_once_with(copy)
        self.assertFalse((self.root / "ensembles/daily.yaml").exists())
        self.assertEqual(f.ensemble.read_bytes(), original)
        self.assertEqual(inspect_launch(self.root, "daily", self.args)[0]["source"], "strata-roles")
        with patch("builtins.input", return_value="daily"), patch("launches.edit") as editor:
            new_launch(self.root, self.args)
            editor.assert_not_called()

    def test_create_opens_preview_and_waits_for_start(self):
        import io
        from launches import menu
        self.fixture(native.LaunchPlanTests)
        args = self.args
        args.aiw, args.new, args.baseline = True, True, "strata-roles"
        with patch("launches.edit"), patch("builtins.input", side_effect=["daily", "", "s"]), \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            chosen = menu(self.root, args)
        self.assertEqual(chosen["name"], "daily")
        self.assertIn("Preview | daily", output.getvalue())
        self.assertIn("daily_llama_cpp", output.getvalue())
        self.assertIn("daily_strata", output.getvalue())
        self.assertIn(f"Instance: {self.root.name} (supplied by AIW)", output.getvalue())
        self.assertIn("Start via AIW", output.getvalue())
        self.assertIn("\n  e  Edit a YAML file\n  c  Copy a YAML file\n  t  Technical details\n", output.getvalue())
        self.assertNotIn('"argv"', output.getvalue())
        args.new, args.active = False, None
        with patch("builtins.input", side_effect=["1", "t", "", ""]), \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertIsNone(menu(self.root, args))
        self.assertIn("\n  n  Create a new configuration\n  a  Available parameters\n  r  Refresh\n", output.getvalue())
        self.assertIn('"argv"', output.getvalue())
        self.assertNotIn(native.SECRET, output.getvalue())

    def test_project_router_preserves_only_gateway_roles(self):
        import yaml
        f = self.fixture(legacy.CompilerCharacterization)
        source = f.ensembles / "test.yaml"
        router = yaml.safe_load(source.read_bytes())
        router["models"].append({"alias": "local", "profile": "work"})
        f.write(source, router)
        args = SimpleNamespace(aiw=True, baseline="test", router_port=18041, gateway_alias=["base", "agent"])
        with patch("launches.edit"), patch("builtins.input", side_effect=["daily", "1"]):
            new_launch(self.root, args)
        from launches import project_router
        self.assertFalse((f.ensembles / "daily.yaml").exists())
        copied = project_router(router, args.gateway_alias, args.router_port)
        self.assertEqual(copied["models"], router["models"][:2])
        self.assertEqual(copied["engine"]["host"], "127.0.0.1")
        self.assertEqual(copied["engine"]["port"], 18041)
        self.assertEqual(yaml.safe_load(source.read_bytes()), router)

    def test_catalog(self):
        import dispatcher_core as core
        from launches import runtime_paths
        self.fixture(legacy.CompilerCharacterization)
        runtime = SimpleNamespace(bin_dir=None, model_root=None)
        with patch.object(core, "PROJECT_ROOT", self.root):
            (self.root / "runtime.local.yaml").write_text(
                f"llama_cpp:\n  model_root: '{self.root}'\n  default_build: stable\n"
                f"  builds: {{stable: '{self.root}', test: '{self.root / 'profiles'}'}}")
            self.assertEqual(runtime_paths(runtime, {"build": "test"})[0], str(self.root / "profiles"))
            self.assertEqual(runtime_paths(runtime, {})[0], str(self.root))
            with self.assertRaises(PlanError):
                runtime_paths(runtime, {"build": "missing"})

    def test_named_strata_catalog_and_pinned_replay(self):
        import yaml
        from launches import runtime_command
        f = self.fixture(native.LaunchPlanTests)
        self.args.engine_root = None
        example = {"llama_cpp": {"default_build": "stable", "builds": {"stable": str(f.root)},
                                  "model_root": str(f.root)}}
        (f.root / "runtime.example.yaml").write_text(yaml.safe_dump(example))
        argv = ["--init", str(f.terminal), str(f.terminal), str(f.terminal / "worker/models")]
        text = "mode: serve\nensemble: strata-roles\n"
        with patch.object(core, "PROJECT_ROOT", f.root):
            runtime_command(argv)
            file = f.root / "runtime.local.yaml"
            original = file.read_bytes()
            with self.assertRaises(SystemExit):
                runtime_command(argv)
            self.assertEqual(file.read_bytes(), original)
            first, _ = self.resolve(text)
            named, _ = self.resolve(text + "installation: stable")
            self.assertEqual(first, named)
            self.assertEqual(first["roots"]["engine"], str(f.terminal))
            with self.assertRaisesRegex(PlanError, "Unknown Strata"):
                self.resolve(text + "installation: other")
            with self.assertRaisesRegex(PlanError, "only to llama.cpp"):
                self.resolve(text + "build: stable")
            file.write_text("invalid")
            self.args.engine_root, self.args.data_root, self.args.native_models = map(Path, argv[1:])
            self.assertEqual(first, self.resolve(text)[0])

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

    def test_managed_handoff_replays_approved_sources(self):
        import shutil
        import subprocess
        import sys
        import yaml

        f = self.fixture(legacy.CompilerCharacterization)
        repo = f.root / "checkout"
        shutil.copytree(legacy.ROOT / "src", repo / "src")
        shutil.copytree(f.defaults, repo / "defaults")
        root = repo / "instances/Lab"
        for directory in ("profiles", "ensembles", "engines", "launches"):
            shutil.copytree(f.root / directory, root / directory)
        (root / "instance.yaml").write_text("machine_guid: " + native.GUID)
        launch = root / "launches/daily.yaml"
        launch.write_text("mode: serve\nensemble: test")
        file = root / "ensembles/test.yaml"
        ensemble = yaml.safe_load(file.read_bytes())
        ensemble["models"].append({"profile": "unused", "alias": "other"})
        ensemble["engine"].update(host="0.0.0.0", port=8081, **{"server-bin": "llama-server.exe"})
        f.write(file, ensemble)
        (f.root / "llama-server.exe").touch()
        (f.root / "tiny.gguf").touch()
        command = [sys.executable, "src/dispatcher.py", "inference", "--aiw", "--instance", "Lab",
                   "--gateway-alias", "agent", "--gateway-alias", "base"]
        catalog = repo / "runtime.local.yaml"
        catalog.write_text(yaml.safe_dump({"llama_cpp": {"default_build": "stable",
                           "builds": {"stable": str(f.root)}, "model_root": str(f.root)}}))
        selected = subprocess.run(command, cwd=repo, capture_output=True, text=True, input="1\ns\n")
        self.assertEqual(selected.returncode, 0, selected.stderr)
        view = json.loads(selected.stdout)
        self.assertEqual(view["machine_guid"], native.GUID)
        self.assertEqual(view["aliases"], ["base", "agent"])
        self.assertEqual(view["port"], 18041)
        self.assertFalse((root / "data").exists())
        frozen = f.root / "frozen/Lab"
        shutil.copytree(root, frozen)
        launch.write_text("mode: serve\nprofile: work")
        command[2:4] = ["launch", "daily", "--approved", view["digest"], "--intent-root", str(frozen)]
        catalog.write_text("invalid")
        command.extend(["--bin-dir", view["bin_dir"], "--model-root", view["model_root"]])
        result = subprocess.run([*command, "--preview"], cwd=repo, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), view)
        (frozen / "profiles/work.yaml").write_text("common: {model: changed}")
        self.assertNotEqual(subprocess.run(command, cwd=repo, capture_output=True).returncode, 0)
        self.assertFalse((root / "data").exists())

    def test_parameter_help_matches_each_launch_type(self):
        import io
        from launches import parameters, POSITIVE, PARAMETER_TOPICS
        args = SimpleNamespace(aiw=True, engine_root=None)
        for index, kind in enumerate(PARAMETER_TOPICS, 1):
            with self.subTest(kind=kind), patch("builtins.input", side_effect=[str(index)]), \
                    patch("sys.stdout", new_callable=io.StringIO) as output:
                parameters(args)
                page = output.getvalue().split("  Enter  Back")[-1]
                for flag in POSITIVE[kind]:
                    self.assertIn(f"  {flag}:", page)
                self.assertEqual("flash-attn" in page, kind in ("serve", "eval"))
                self.assertEqual("Setup only" in page, kind == "strata")
                self.assertEqual("models-max" in page, kind == "router")
                self.assertEqual("installation (" in page, kind == "strata")
                self.assertEqual("build (" in page, kind != "strata")

    def test_router_preview_explains_only_router_options(self):
        import io
        from launches import menu
        self.fixture(legacy.CompilerCharacterization)
        self.resolve("mode: serve\nensemble: test")
        args = self.args
        args.new, args.active, args.build = False, None, None
        with patch("builtins.input", side_effect=["1", "a", "", ""]), \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertIsNone(menu(self.root, args))
        page = output.getvalue().split("File: launches/demo.yaml")[-1]
        self.assertIn("models-max:", page)
        self.assertNotIn("vision:", page)
        self.assertNotIn("ctx-size:", page)

    def test_terminal_preset_plan_is_explicit_and_filtered(self):
        import io
        from launches import parameters

        terminal = self.fixture(native.LaunchPlanTests).terminal
        (terminal / "strata.py").touch()
        replies = [
            {"schema_version": 1, "ok": True, "presets": [{"name": "Example"}]},
            {"schema_version": 1, "ok": True, "plan": {
                "settings": {"context": 131072, "extra": native.SECRET}, "flags": native.SECRET}},
        ]
        with patch("builtins.input", side_effect=["2", "y", "1"]), patch("subprocess.run"), \
                patch("subprocess.check_output", side_effect=list(map(json.dumps, replies))) as query, \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            parameters(SimpleNamespace(build=None, engine_root=terminal))
            self.assertEqual(query.call_args.args[0][1], str(terminal / "strata.py"))
            self.assertEqual(query.call_args.kwargs["cwd"], terminal)
            self.assertIn("--list-presets", query.call_args_list[0].args[0])
            self.assertIn("--plan", query.call_args_list[1].args[0])
            self.assertIn("131072", output.getvalue())
            self.assertNotIn(native.SECRET, output.getvalue())

    def test_strata_help_failure_returns_to_menu(self):
        import io
        from launches import strata_help

        terminal = self.fixture(native.LaunchPlanTests).terminal
        with patch("builtins.input", return_value="y"), patch("subprocess.run", side_effect=FileNotFoundError) as run, \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            strata_help(self.args)
            run.assert_not_called()
            (terminal / "strata.py").touch()
            strata_help(self.args)
            run.assert_called_once()
            self.assertIn("help unavailable", output.getvalue())
            self.assertIn("lookup failed", output.getvalue())

    def test_reviewed_parallel_recompiles(self):
        from aiw_handoff import checked_snapshot
        f = self.fixture(native.LaunchPlanTests)
        bundle = f.compile(parallel=2)
        snapshot = f.root / "reviewed"
        native.publish(snapshot, bundle)
        self.assertEqual(f.cli("--check", snapshot)[0], 0)
        self.assertEqual(checked_snapshot(f.instance, snapshot, bundle["plan.json"]["plan_digest"]), bundle)


class ManagedGateway(unittest.IsolatedAsyncioTestCase):
    async def test_no_control_or_foreign_forwarding(self):
        import httpx
        from test_s02_client_policy import security

        current = SimpleNamespace(managed=True, is_running=True, strata_attach=None,
                                  _active_model_aliases=["agent"], _proxy_target_port=18041,
                                  current_process=SimpleNamespace(pid=42, returncode=None))
        with patch.object(core, "orchestrator", current), patch.object(core, "CLIENT_SECURITY", security()), \
                patch("aiw_handoff.listener_process", return_value=SimpleNamespace(pid=43)):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=core.app),
                                         base_url="http://127.0.0.1") as client:
                self.assertEqual((await client.post("/switch")).status_code, 401)
                client.headers["authorization"] = "Bearer goose-test-token"
                self.assertEqual((await client.post("/switch")).status_code, 409)
                self.assertEqual((await client.get("/health")).status_code, 503)
                self.assertEqual((await client.post("/v1/load")).status_code, 404)
                for alias, status in (("unknown", 400), ("agent", 503)):
                    response = await client.post("/v1/chat/completions", json={"model": alias})
                    self.assertEqual(response.status_code, status)
