"""Portable saved invocations. Only explicit actions may publish or start."""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

import yaml

import dispatcher_core as core
from engine_environment import load_engine_environment
from launch_plan import PlanError, compile_plan, encoded, intent, keys, name, publish, require, sha

# Only portable scalar options whose translation the corresponding compiler supports.
POSITIVE = {
    "serve": {"ctx-size", "parallel", "threads", "batch-size", "ubatch-size"},
    "bench": {"threads", "pp", "tg", "repetitions", "batch-size"},
    "eval": {"ctx-size", "threads", "batch-size", "ubatch-size"},
    "router": {"models-max", "threads-http", "timeout"},
    "strata": {"parallel"},
}
SECRET = re.compile("key|secret|password|credential|(?:^|-)token$|hf-token|authorization|environment|header", re.I)


def redact(value):
    if isinstance(value, dict):
        return {k: "[redacted]" if SECRET.search(k) else redact(v) for k, v in value.items()
                if k != "preset_content"}
    if isinstance(value, list):
        result = []
        hide = False
        for item in value:
            flag = isinstance(item, str) and item.startswith("-") and SECRET.search(item)
            result.append("[redacted]" if hide or flag else redact(item))
            hide = bool(flag and "=" not in item)
        return result
    if isinstance(value, str) and "://" in value and ("@" in value or "?" in value):
        return "[redacted URL]"
    return value


def options(raw, kind):
    require(isinstance(raw, dict), "Expected an options mapping.")
    result = {}
    for field, value in raw.items():
        key = field if kind == "strata" else core.canonical_key(field)
        require(key not in result, "Duplicate option after alias normalization.")
        if key in POSITIVE[kind]:
            require(type(value) is int and value > 0, f"{key} requires a positive integer.")
        elif kind in ("serve", "eval") and key == "flash-attn":
            require(value in ("on", "off", "auto"), 'Quote flash-attn as "on", "off" or "auto".')
        elif kind == "strata" and key in ("vision", "mtp"):
            require(value in ("on", "off"), 'Quote native "on" or "off".')
        elif kind == "strata" and key == "context":
            require(re.fullmatch("[1-9][0-9]*[kK]?", str(value)), "Invalid native context.")
        else:
            raise PlanError(f"Unsupported {kind} option. See Available parameters.")
        result[key] = value
    return result


def project_router(config, aliases, port):
    selected = [m for m in config["models"] if m.get("alias", m.get("profile")) in aliases]
    require({m.get("alias", m.get("profile")) for m in selected} == set(aliases),
            "Choose an ensemble containing all approved aliases.")
    return {**config, "models": selected,
            "engine": {**config.get("engine", {}), "host": "127.0.0.1", "port": port}}


CATALOG = "runtime.local.yaml"
NATIVE_FIELDS = ("terminal", "data_root", "model_root")


def validate_catalog(doc):
    keys(doc, ("llama_cpp",), ("strata",))
    local = keys(doc["llama_cpp"], ("model_root", "default_build", "builds"))
    paths = [local["model_root"]]
    for section, default, group in (("llama_cpp", "default_build", "builds"),
                                    ("strata", "default_installation", "installations")):
        if section not in doc:
            continue
        entry = doc[section]
        if section == "strata":
            keys(entry, (default, group))
        items = entry[group]
        require(isinstance(items, dict) and name(entry[default]) in items,
                "Check the default in runtime.local.yaml for " + section)
        for key, value in items.items():
            name(key)
            if section == "strata":
                paths.extend(keys(value, NATIVE_FIELDS).values())
            else:
                paths.append(value)
    require(all(isinstance(path, str) and Path(path).is_absolute() for path in paths),
            "Use absolute paths in runtime.local.yaml.")
    return doc


def runtime_command(argv):
    parser = argparse.ArgumentParser(description="Show the local catalog or initialize it once.")
    parser.add_argument("--init", nargs=3, metavar=("TERMINAL", "DATA", "MODELS"))
    args = parser.parse_args(argv)
    try:
        if args.init:
            doc = intent(core.PROJECT_ROOT, "runtime.example.yaml", {})
            doc["strata"] = {"default_installation": "stable",
                             "installations": {"stable": dict(zip(NATIVE_FIELDS, args.init))}}
            validate_catalog(doc)
            with (core.PROJECT_ROOT / CATALOG).open("x", encoding="utf8") as stream:
                yaml.safe_dump(doc, stream, sort_keys=False)
        print(json.dumps(validate_catalog(intent(core.PROJECT_ROOT, CATALOG, {}))))
    except (OSError, PlanError) as exc:
        parser.error(str(exc))


def native_paths(args, doc):
    explicit = (args.engine_root, args.data_root, args.native_models)
    if all(explicit):
        return explicit
    if not (core.PROJECT_ROOT / CATALOG).exists():
        require("installation" not in doc, "Define the Strata installation in runtime.local.yaml.")
        return explicit
    local = validate_catalog(intent(core.PROJECT_ROOT, CATALOG, {})).get("strata")
    if not local:
        require("installation" not in doc, "Missing strata section in runtime.local.yaml.")
        return explicit
    key = name(doc.get("installation", local["default_installation"]))
    require(key in local["installations"], "Unknown Strata installation: " + key)
    selected = local["installations"][key]
    return tuple(value or Path(selected[field]) for value, field in zip(explicit, NATIVE_FIELDS))


def runtime_paths(runtime, doc):
    build, models = runtime.bin_dir, runtime.model_root
    filename = CATALOG
    if not (core.PROJECT_ROOT / filename).exists() or (build and models):
        require(build or "build" not in doc, "Define the named build in runtime.local.yaml.")
        return build, models
    local = validate_catalog(intent(core.PROJECT_ROOT, filename, {}))["llama_cpp"]
    builds = local["builds"]
    if not build:
        key = name(doc.get("build", local["default_build"]))
        require(key in builds, "Unknown build in runtime.local.yaml: " + key)
        build = builds[key]
    models = models or local["model_root"]
    for path in (build, models):
        require(isinstance(path, str) and Path(path).is_absolute() and Path(path).is_dir(),
                "Check absolute build and model directories in runtime.local.yaml.")
    return build, models


def resolve(root, launch, args, extra=()):
    sources = {}

    def read(relative):
        return intent(root, relative, sources)

    identity = read("instance.yaml")
    doc = read(f"launches/{name(launch)}.yaml")
    keys(doc, ("mode",), ("description", "profile", "ensemble", "dataset", "options", "build", "installation"))
    mode = doc["mode"]
    require(mode in ("serve", "bench", "eval"), "Expected serve, bench or eval.")
    require(("ensemble" in doc) != ("profile" in doc), "Choose exactly one ensemble or profile.")
    field = "ensemble" if "ensemble" in doc else "profile"
    require(field == "profile" or mode == "serve", "Bench and Eval require a profile.")
    require(("dataset" in doc) == (mode == "eval"), "Specify dataset only and always for Eval.")
    target = name(doc[field])
    config = read(f"{field}s/{target}.yaml")
    if "installation" in doc:
        name(doc["installation"])
        require("plan_version" in config, "Installation selection applies only to Strata.")
    if "build" in doc:
        name(doc["build"])
        require("plan_version" not in config, "Build selection applies only to llama.cpp.")
    if hasattr(args, "settings"):
        settings = args.settings
        settings.project = None
        if "plan_version" not in config:
            settings.bin_dir, settings.model_root = runtime_paths(args.runtime, doc)
            args.build = Path(settings.bin_dir) if settings.bin_dir else None
            args.models = Path(settings.model_root) if settings.model_root else None
            if field == "ensemble" and args.gateway_alias and (args.aiw or args.approved):
                settings.project = lambda data: project_router(data, args.gateway_alias, args.router_port)
                config = settings.project(config)
    engine = config.get("defaults", {}).get("engine")
    entries = config["models"] if field == "ensemble" else [{"profile": target}]
    profiles = [read(f"profiles/{name(m['profile'])}.yaml") for m in entries if "profile" in m]
    require(profiles, "Missing physical profile.")
    require(not any("preset" in p for p in profiles),
            "Terminal 0.2.24 preset plans cannot export a run config. Reference setup JSON.")
    native = "plan_version" in config
    kind = "strata" if native else "router" if field == "ensemble" else mode
    saved = options(doc.get("options", {}), kind)
    require(not native or not extra, "Native setup needs separate review.")
    overrides = {}
    while extra:
        require(len(extra) >= 2 and extra[0].startswith("-") and not extra[1].startswith("-"),
                "Supply one value per native flag.")
        pair = options(core.parse_cli_overrides(extra[:2]), kind)
        require(not overrides.keys() & pair.keys(), "Duplicate CLI override.")
        overrides.update(pair)
        extra = extra[2:]
    values = saved | overrides
    view = dict(contract=1, name=launch, description=doc.get("description", ""), mode=mode,
                backend="strata" if native else "llama.cpp", source=target,
                saved=saved, cli=overrides, preparation=None)
    require(isinstance(view["description"], str), "Expected text description.")
    if native:
        roots = native_paths(args, doc)
        require(roots[0], "Supply --engine-root for the installed Strata Terminal.")
        requirements = profiles[0].get("requires", {})
        if "context" in values:
            ctx = str(values["context"]).lower()
            tokens = int(ctx.removesuffix("k")) * (1024 if ctx.endswith("k") else 1)
            require(requirements.get("context", tokens) == tokens,
                    "Context conflicts with profile. Copy the profile for this experiment.")
        require(not (requirements.get("vision") and values.get("vision") == "off"),
                "Vision required. Copy the profile for this experiment.")
        bundle = compile_plan(root, target, *roots,
                              parallel=values.get("parallel"))
        plan = bundle["plan.json"]
        service = plan["services"][engine]
        if values.keys() - {"parallel"}:
            view["preparation"] = ("Use Strata setup in a separate candidate, reference its JSON "
                                   "in a copied profile and remove setup options before starting.")
        view.update(aliases=plan["aliases"], configured=service["declared"],
                    model=service["readiness"]["model"], argv=service["argv"],
                    digest=plan["plan_digest"], sources=list(plan["sources"]), service=engine)
        view["machine_guid"] = plan["machine_guid"]
        view["roots"] = service["roots"]
        view["native_config"] = profiles[0]["native_config"]
        view["requirements"] = requirements
        view["changes"] = {k: {"origin": "launch", "requested": v,
                               "action": "server" if k == "parallel" else "setup"} for k, v in values.items()}
        return view, bundle

    require(not any("native_config" in p for p in profiles), "Use a Strata Serve plan ensemble.")
    for layer in [config, *profiles]:
        defaults = layer.get("defaults", {})
        if not defaults and (layer.get("extends") or layer.get("default_profile")):
            defaults = {"model": layer.get("extends") or layer["default_profile"]}
        if "model" in defaults:
            intent(core.DEFAULTS_DIR, name(defaults["model"]) + ".yaml", sources, "defaults")
        if "engine" in defaults:
            filename = name(defaults["engine"]) + ".yaml"
            if (root / "engines" / filename).exists():
                declaration = read("engines/" + filename)
            else:
                declaration = intent(core.DEFAULTS_DIR, "engine-templates/" + filename, sources, "templates")
            require(declaration.get("backend") != "strata", "Strata needs a plan_version ensemble.")
    load_engine_environment(engine, root / "engines", core.DEFAULTS_DIR / "engine-templates")
    # The CLI owns one instance per process. Avoid the DB-opening runtime constructor.
    core.PROFILES_DIR, core.ENSEMBLES_DIR = root / "profiles", root / "ensembles"
    core.DATA_DIR = getattr(args, "instance_dir", root) / "data"
    compiler = object.__new__(core.LlamaOrchestrator)
    argv = [mode, "--instance", root.name, "--" + field, target]
    for key, value in values.items():
        argv.extend(["--" + key, str(value)])
    if kind == "router":
        binary, params, flags = compiler.compile_serve_ensemble(target, values, preview=True)
        view["aliases"] = list(params["proxy_profiles"])
    elif mode == "serve":
        binary, params, flags = compiler.compile_serve_profile(target, values)
        view["note"] = "Direct profile has no proxy aliases."
    else:
        if mode == "eval":
            path = doc["dataset"]
            require(isinstance(path, str) and not re.search(r"[:\\]", path) and not Path(path).is_absolute(),
                    "Use a portable instance-relative dataset.")
            dataset = (root / path).resolve()
            require(dataset.is_relative_to(root.resolve()) and dataset.is_file(), "Missing or external dataset.")
            argv.extend(["--dataset", str(dataset)])
            values["f"] = str(dataset)
        binary, params, flags = compiler.compile_task_profile(target, mode, values)
    view.update(argv=[binary, *flags], configured=params,
                machine_guid=identity.get("machine_guid"),
                digest=sha(encoded([sources, binary, flags, params])))
    if saved or overrides:
        if kind == "router":
            baseline = compiler.compile_serve_ensemble(target, {}, preview=True)[1]["engine"]
        elif mode == "serve":
            baseline = compiler.compile_serve_profile(target, {})[1]["models"][target]
        else:
            baseline = compiler.compile_task_profile(target, mode, {})[1]
        view["changes"] = {k: {"before": baseline.get(k), "after": v,
                               "origin": "CLI" if k in overrides else "launch"}
                           for k, v in values.items() if k != "f"}
    if getattr(args, "build", None) and getattr(args, "models", None):
        view.update(bin_dir=str(args.build), model_root=str(args.models))
    public = redact(view)
    public["sources"] = sources
    return public, argv


def managed_router(view, args):
    require(view.get("aliases"), "Managed clients require a Serve ensemble with proxy aliases.")
    engine = view["configured"]["engine"]
    require(engine.get("host") == "127.0.0.1" and engine.get("port") == args.router_port,
            "Set the router host to 127.0.0.1 and port to the private AIW router port.")
    require(not any(k in engine for k in ("api-key", "models-dir", "preset-path")),
            "Use local presets and Dispatcher client authentication.")
    require(args.build and Path(view["argv"][0]) == args.build / "llama-server.exe"
            and Path(view["argv"][0]).is_file(),
            "Choose a runtime.local.yaml build directory containing llama-server.exe.")
    for model in view["configured"]["models"].values():
        require(not {"hf-repo", "model-url", "hf-file"}.intersection(model), "Use local model files.")
        path = Path(model.get("model", ""))
        require(args.models and path.is_file() and path.resolve().is_relative_to(args.models.resolve()),
                "Managed models must exist under the local model root.")
    view["port"] = args.router_port
    view["model"] = {alias: Path(params["model"]).name for alias, params in view["configured"]["models"].items()}


def inspect_launch(root, launch, args, extra=()):
    try:
        view, payload = resolve(root, launch, args, extra)
        if args.aiw or args.approved:
            if view["mode"] != "serve":
                executable = Path(view["argv"][0])
                require(args.build and executable.parent == args.build and executable.is_file(),
                        "Choose a numbered build containing the task binary.")
                model = Path(view["configured"].get("model", ""))
                require(args.models and model.is_file() and model.resolve().is_relative_to(args.models.resolve()),
                        "Run once requires a local model under the configured root.")
            require(view["mode"] == "serve" or not args.approved, "Only Serve can be supervised.")
            if view["mode"] == "serve" and view["backend"] == "llama.cpp":
                managed_router(view, args)
        return view, payload
    except PlanError:
        raise
    except FileNotFoundError as exc:
        raise PlanError("Missing reference: " + Path(exc.filename or "check configuration files").name) from None
    except Exception as exc:
        raise PlanError(f"Cannot compile {launch!r}. Check referenced YAML and local paths ({type(exc).__name__}).") from None


def discover(root, args):
    results = []
    for path in sorted((root / "launches").glob("*.yaml")):
        try:
            results.append(inspect_launch(root, path.stem, args)[0])
        except PlanError as exc:
            results.append(dict(name=path.stem, backend="Invalid", description=str(exc)))
    return sorted(results, key=lambda v: v["backend"])


def edit(path):
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or ("notepad" if os.name == "nt" else "vi")
    command = [editor] if Path(editor).is_file() else shlex.split(editor, posix=os.name != "nt")
    subprocess.run([*command, str(path)], check=True, stdout=sys.stderr)


PARAMETER_TOPICS = {
    "router": "llama.cpp | Serve an ensemble",
    "strata": "Strata | Serve an ensemble",
    "serve": "llama.cpp | Serve a single profile (standalone)",
    "bench": "llama.cpp | Benchmark a profile",
    "eval": "llama.cpp | Evaluate a profile",
}

PARAMETER_HELP = {
    "models-max": "Maximum number of loaded models",
    "threads-http": "HTTP worker threads",
    "timeout": "Network timeout in seconds",
    "ctx-size": "Context size in tokens",
    "parallel": "Concurrent request slots",
    "threads": "CPU threads",
    "batch-size": "Logical batch size in tokens",
    "ubatch-size": "Physical batch size in tokens",
    "pp": "Prompt processing tokens",
    "tg": "Generated tokens",
    "repetitions": "Benchmark repetitions",
}


def parameters(args, item=None):
    if item is None:
        topics = list(PARAMETER_TOPICS)
        print("\n=== Available parameters | Choose a launch type ===")
        for index, key in enumerate(topics, 1):
            print(f"  {index}  {PARAMETER_TOPICS[key]}")
        print("  Enter  Back")
        pick = input("Launch type: ").strip()
        if not pick.isdecimal() or not 1 <= int(pick) <= len(topics):
            return
        kind = topics[int(pick) - 1]
    elif item["backend"] == "strata":
        kind = "strata"
    else:
        kind = "router" if "aliases" in item else item["mode"]

    print(f"\n=== {PARAMETER_TOPICS[kind]} ===")
    if item:
        print(f"File: launches/{item['name']}.yaml")
    print("Omit options to inherit the existing settings.")
    if kind == "strata":
        print("Optional top-level key: installation (name from runtime.local.yaml)")
        print("\nUnder options:")
        print("  parallel: Concurrent request slots (1 to 1024)")
        print("\nSetup only: these options require a new native run configuration.")
        print("  context: Context size, for example 64k")
        print('  vision: "on" or "off"')
        print('  mtp: "on" or "off"')
        print("Remove setup options before starting the server.")
        strata_help(args, item)
        return

    print("Optional top-level key: build (name from runtime.local.yaml)")
    print("\nUnder options (positive integers):")
    for key in sorted(POSITIVE[kind]):
        print(f"  {key}: {PARAMETER_HELP[key]}")
    if kind in ("serve", "eval"):
        print('\nAlso under options: flash-attn accepts "on", "off" or "auto".')
    if kind == "router":
        print("\nSet context size and parallel slots in the model profiles.")
    if getattr(args, "aiw", False):
        return
    build = Path(item["bin_dir"]) if item and item.get("bin_dir") else args.build
    if build:
        binary = {"bench": "llama-bench", "eval": "llama-perplexity"}.get(kind, "llama-server")
        path = build / (binary + (".exe" if os.name == "nt" else ""))
        if path.is_file() and input(f"Show {binary} --help? [y/N] ") == "y":
            subprocess.run([str(path), "--help"], stdout=sys.stderr, timeout=30)


def strata_help(args, item=None):
    terminal = getattr(args, "help_terminal", None) or args.engine_root
    if not terminal and item and not getattr(args, "aiw", False):
        terminal = Path(item["roots"]["engine"])
    if not terminal or input("Show installed Strata help and presets? [y/N] ").strip().lower() != "y":
        return
    terminal = terminal.absolute()
    venv = terminal / (".venv/Scripts" if os.name == "nt" else ".venv/bin")
    python = venv / ("python.exe" if os.name == "nt" else "python")
    bundled = terminal / ("python/python.exe" if os.name == "nt" else "python/bin/python3")
    script = terminal / "strata.py"
    executable = venv / ("strata.exe" if os.name == "nt" else "strata")
    env = dict(os.environ, PYTHONUTF8="1", PYTHONNOUSERSITE="1", STRATA_NO_HANDOVER="1", STRATA_NO_ACQUIRE="1")
    for key in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(key, None)

    try:
        if script.is_file() and (python.is_file() or bundled.is_file()):
            command = [str(python if python.is_file() else bundled), str(script)]
        elif executable.is_file():
            command = [str(executable)]
        else:
            print("Strata help unavailable. Check the Terminal folder and its Python installation:", terminal)
            return
        subprocess.run([*command, "launch", "--help"], cwd=terminal, env=env,
                       stdout=sys.stderr, timeout=30, check=True)

        def query(*flags):
            result = json.loads(subprocess.check_output(
                [*command, "launch", *flags, "--output", "json"], cwd=terminal, env=env,
                stderr=subprocess.DEVNULL, timeout=60))
            require(result.get("schema_version") == 1 and result.get("ok") is True,
                    "Unsupported native preset response.")
            return result

        presets = query("--list-presets")["presets"]
        if not presets:
            print("No saved Strata presets found.")
            return
        for index, preset in enumerate(presets, 1):
            print(index, preset["name"])
        pick = input("Preset number for native plan (may query feed), Enter cancels: ")
        if pick.isdecimal() and 0 < int(pick) <= len(presets):
            plan = query("--preset", presets[int(pick)-1]["name"], "--plan")["plan"]
            for key in ("context", "vision", "parallel", "mtp"):
                print(f"  {key}: {plan['settings'].get(key, 'unknown')}")
            print("Model:", (plan.get("model") or {}).get("title"),
                  "Download:", (plan.get("download") or {}).get("text"))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Strata help or preset lookup failed ({type(exc).__name__}). Check Terminal:", terminal)


def new_launch(root, args):
    """Reference an existing ensemble without modifying its sources."""
    ensembles = root / "ensembles"
    choices = sorted(ensembles.glob("*.yaml"), key=lambda p: (p.stem != args.baseline, p.name))
    print("\n=== Create a start configuration ===")
    if not args.aiw:
        choices.extend(sorted((root / "profiles").glob("*.yaml")))
    print("Choose an existing ensemble." if args.aiw else "Choose an existing ensemble or profile.")
    print("The ensemble, profiles and engine stay shared. No service starts.")
    print("Instance:", root.name)
    print("Use a different name for each launch. Examples:")
    print("  llama.cpp: daily_llama_cpp")
    print("  Strata:    daily_strata")
    new = input("Launch name without .yaml (Enter cancels): ").strip()
    if not new:
        return
    launch = root / "launches" / (name(new) + ".yaml")
    if launch.exists():
        print("Launch already exists. Select it to edit or choose another name.")
        return
    doc = {"mode": "serve"}
    if choices:
        print("What should this launch start?")
        for i, source in enumerate(choices, 1):
            if source.parent != ensembles:
                print(f"  {i}  {source.stem}  |  Profile")
                continue
            try:
                template = intent(root, f"ensembles/{name(source.stem)}.yaml", {})
                backend = "Strata" if "plan_version" in template else "llama.cpp"
                profiles = list(dict.fromkeys(m["profile"] for m in template["models"] if "profile" in m))
                detail = f"{backend} (profiles: {len(profiles)})"
            except (OSError, TypeError, KeyError, ValueError):
                detail = "Check ensemble YAML"
            marker = " (original host)" if source.stem == args.baseline else ""
            print(f"  {i}  {source.stem}{marker}  |  {detail}")
        pick = input("Choose a number (Enter for 1): ").strip() or "1"
        require(pick.isdecimal() and 1 <= int(pick) <= len(choices), "Invalid selection.")
        source = choices[int(pick)-1]
        doc["ensemble" if source.parent == ensembles else "profile"] = name(source.stem)
    else:
        print("No compatible sources found. Add an ensemble first.")
        return
    launch.parent.mkdir(exist_ok=True)
    with launch.open("x", encoding="utf8") as out:
        yaml.safe_dump(doc, out, sort_keys=False)
    print("Saved start configuration:", launch.relative_to(root))
    print("Opening", launch.relative_to(root), "in your editor.")
    print("Close the editor to preview.", flush=True)
    edit(launch)
    return new


def preview(item):
    print(f"\n=== Preview | {item['name']} ===")
    if "mode" not in item:
        print("Cannot start:", item["description"])
        return
    print("Configured:", item["backend"], "|", item["mode"], "|", item["source"])
    for key, path in item.get("roots", {}).items():
        print(f"Strata {key}: {path}")
    if item.get("bin_dir"):
        print("Build:", item["bin_dir"])
        print("Models:", item["model_root"])
    if item.get("model"):
        models = item["model"]
        print("Model:", ", ".join(models.values()) if isinstance(models, dict) else models)
    if item.get("aliases"):
        print("Client aliases:", ", ".join(item["aliases"]))
    configured = item["configured"]
    context = configured.get("context") or configured.get("ctx-size")
    if context:
        print("Context:", context)
    for alias, settings in configured.get("models", {}).items():
        if settings.get("ctx-size"):
            print("Context for", alias, settings["ctx-size"])
    for key, change in item.get("changes", {}).items():
        print(" ", key, "=", change.get("after", change.get("requested")), f"({change['origin']})")
    if item.get("note"):
        print(item["note"])
    if item.get("preparation"):
        print(item["preparation"])


def menu(root, args):
    directory = root / "launches"
    create = args.new
    pick = ""
    while True:
        if not create:
            rows = discover(root, args)
            print("\n=== Saved start configurations ===")
            print("Instance:", root.name, "(supplied by AIW)" if args.aiw else "(--instance)")
            if not rows:
                print("No saved configurations yet. Press n to create one from an existing ensemble.")
            for i, item in enumerate(rows, 1):
                marker = " (active)" if item["name"] == args.active else ""
                print(f"  {i}  {item['name']}{marker}  |  {item['backend']}  {item['description']}")
            print("  n  Create a new configuration")
            print("  a  Available parameters")
            print("  r  Refresh")
            print("  Enter  Back")
            pick = input("Choice: ").strip().lower()
            if not pick:
                return None
            if pick == "a":
                parameters(args)
                continue
            create = pick == "n"
        if create:
            create = False
            try:
                created = new_launch(root, args)
            except (PlanError, FileExistsError) as exc:
                print(exc)
                continue
            if not created:
                continue
            rows = discover(root, args)
            item = next((row for row in rows if row["name"] == created), None)
            if item is None:
                print("The new configuration is missing. Check the saved filename.")
                continue
        elif pick.isdecimal() and 0 < int(pick) <= len(rows):
            item = rows[int(pick)-1]
        else:
            continue
        path = directory / (item["name"] + ".yaml")
        preview(item)
        print("Instance:", root.name, "(supplied by AIW)" if args.aiw else "(--instance)")
        files = [path] + [root / p.removeprefix("instance/") for p in item.get("sources", [])
                          if p.startswith(("instance/ensembles/", "instance/profiles/", "instance/engines/"))]
        action = ""
        if "mode" in item and not item["preparation"]:
            if item["mode"] != "serve":
                action = "Run once"
            elif args.aiw or item["backend"] == "llama.cpp":
                action = "Start"
            else:
                print("Use AIW for supervised Strata.")
        while True:
            print()
            if action:
                print(f"  {action[0].lower()}  {action}" + (" via AIW (confirmation follows)" if args.aiw else ""))
            if "mode" in item:
                print("  a  Available parameters for this launch")
            print("  e  Edit a YAML file")
            print("  c  Copy a YAML file")
            print("  t  Technical details")
            print("  Enter  Back")
            choice = input("Choice: ").lower().split()
            if choice == ["a"] and "mode" in item:
                parameters(args, item)
                continue
            if choice != ["t"]:
                break
            visible = {k: v for k, v in item.items() if k not in ("digest", "sources", "machine_guid")}
            print(json.dumps(visible, indent=2, ensure_ascii=False))
        if choice and choice[0] in ("e", "c"):
            if len(choice) == 1:
                print("Choose a file. Profiles and engines may be shared.")
                for i, file in enumerate(files, 1):
                    print(f"  {i}  {file.relative_to(root)}")
                print("  Enter  Back")
                number = input("File number: ").strip()
            else:
                number = choice[1]
            if not number.isdecimal() or not 1 <= int(number) <= len(files):
                continue
            index = int(number)
            file = files[index-1]
            if choice[0] == "c":
                copy = file.with_name(name(input("New name: ")) + ".yaml")
                with copy.open("xb") as out:
                    out.write(file.read_bytes())
                file = copy
            edit(file)
        elif action and choice == [action[0].lower()]:
            return item


def command(runtime, settings):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for flag in ("--instance", "--intent-root", "--approved", "--expected", "--engine-root", "--data-root",
                 "--native-models", "--api-port", "--router-port", "--snapshot"):
        require_count = sum(arg.split("=", 1)[0] == flag for arg in runtime.argv)
        if require_count > 1:
            parser.error(f"Duplicate {flag}")
    parser.add_argument("--instance", required=True)
    for flag in ("engine-root", "data-root", "native-models", "snapshot", "intent-root"):
        parser.add_argument("--" + flag, type=Path)
    for flag in ("approved", "expected", "active", "default"):
        parser.add_argument("--" + flag)
    for flag in ("preview", "aiw"):
        parser.add_argument("--" + flag, action="store_true")
    parser.add_argument("--new", action="store_true")
    parser.add_argument("--baseline")
    parser.add_argument("--help-terminal", type=Path)
    parser.add_argument("--gateway-alias", action="append", default=[])
    parser.add_argument("--router-port", type=int, default=18041)
    parser.add_argument("--api-port", type=int)
    interactive = runtime.argv[0] == "inference"
    if not interactive:
        parser.add_argument("launch")
    args, extra = parser.parse_known_args(runtime.argv[1:])
    args.runtime, args.settings = runtime, settings
    args.build = Path(runtime.bin_dir) if runtime.bin_dir else None
    args.models = Path(runtime.model_root) if runtime.model_root else None
    try:
        root = core.PROJECT_ROOT / "instances" / name(args.instance)
        require((root / "instance.yaml").is_file(), "Choose an existing instance.")
        args.instance_dir = root
        if args.intent_root:
            require(args.approved and not interactive and args.intent_root.name == root.name,
                    "A frozen instance requires an approved invocation.")
            require((root / "instance.yaml").read_bytes() == (args.intent_root / "instance.yaml").read_bytes(),
                    "Instance identity changed.")
            root = args.intent_root
        require(not interactive or not extra, "Use launch for CLI overrides.")
        with redirect_stdout(sys.stderr):
            chosen = menu(root, args) if interactive else None
            if interactive and not chosen:
                return None, False
            view, payload = inspect_launch(root, chosen["name"] if chosen else args.launch, args, extra)
            require(not chosen or view == chosen, "Selection changed. Preview again.")
        for digest in (args.approved, args.expected):
            require(digest is None or digest == view["digest"], "Reviewed launch changed.")
        if args.preview or args.aiw:
            print(json.dumps(view, ensure_ascii=True, indent=2))
            return None, False
        require(not view["preparation"], view["preparation"])
        if view["backend"] == "strata":
            require(args.snapshot and args.approved, "Start Strata from AIW. Use --preview for local review.")
            require(payload == inspect_launch(root, args.launch, args, extra)[1], "Inputs changed during review.")
            publish(args.snapshot, payload)
            return None, False
        require(not args.snapshot, "Snapshots require Strata.")
        if args.api_port is not None:
            require(view["mode"] == "serve" and 0 < args.api_port < 65536, "Expected a valid Serve API port.")
            payload.extend(["--api-port", str(args.api_port)])
        return payload, root if args.approved else None
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Selection cancelled.") from None
    except (PlanError, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc) if isinstance(exc, PlanError) else "Action failed: " + type(exc).__name__) from None
