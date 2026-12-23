"""Compile one native Strata service and its public aliases; all inputs are local files."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from urllib.parse import urlsplit
from pathlib import Path
from uuid import UUID

import yaml

from strata_attach import StrataBackend, StrataConfigurationError

ROOT = Path(__file__).resolve().parents[1]
SERVER_SWITCHES = {
    "--api-monitor",
    "--lazy",
    "--offline",
    "--strict-model",
    "--fit-max-tokens",
    "--no-fit-max-tokens",
}


class PlanError(ValueError):
    """Diagnostic safe to display for private inputs."""


def require(ok, message):
    if not ok:
        raise PlanError(message)


def keys(obj, required, optional=()):
    require(
        isinstance(obj, dict) and set(required) <= obj.keys() <= set(required) | set(optional),
        "Missing or unsupported declarative field (llama.cpp flags cannot configure Strata).",
    )
    return obj


def name(value):
    require(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_,-]*(?:\.[A-Za-z0-9_,-]+)*", value),
        "Expected a simple instance, file or model identifier.",
    )
    return value


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate configuration key.")
        result[key] = value
    return result


class IntentLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node):
    return unique_pairs(loader.construct_pairs(node))


IntentLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def json_doc(raw):
    return json.loads(
        raw.decode("utf-8-sig"),
        object_pairs_hook=unique_pairs,
        parse_constant=lambda _: invalid_json_number(),
    )


def invalid_json_number():
    raise PlanError("Non-finite JSON number.")


def intent(root, relative, sources, prefix="instance"):
    raw = (root / relative).read_bytes()
    sources[f"{prefix}/{relative}"] = sha(raw)
    try:
        doc = yaml.load(raw, Loader=IntentLoader)
    except yaml.YAMLError:
        raise PlanError(f"Invalid YAML in {relative}") from None
    require(isinstance(doc, dict), f"Expected a mapping in {relative}")
    return doc


def sampling(values):
    """Only typed request controls may leave the source file in generated artifacts."""
    require(isinstance(values, dict), "Sampling must be a mapping.")
    integers = {"top_k", "max_tokens", "max_completion_tokens", "seed", "reasoning_budget_tokens"}
    decimals = {"temperature", "top_p", "min_p", "presence_penalty", "frequency_penalty", "repeat_penalty"}
    for k, v in values.items():
        if k in integers:
            ok = type(v) is int
        elif k in decimals:
            ok = type(v) is int or (type(v) is float and math.isfinite(v))
        elif k == "reasoning_effort":
            ok = isinstance(v, str) and v in ("none", "low", "medium", "high", "xhigh")
        elif k == "chat_template_kwargs":
            ok = isinstance(v, dict) and all(
                (key in ("enable_thinking", "preserve_thinking") and type(item) is bool)
                or (key == "thinking_budget" and type(item) is int)
                or (
                    key == "reasoning_effort"
                    and isinstance(item, str)
                    and item in ("none", "low", "medium", "high", "xhigh")
                )
                for key, item in v.items()
            )
        else:
            ok = False
        require(ok, "Unsupported sampling control or value type.")
    return values


def role_policy(layer):
    return sampling(keys(layer, (), ("sampling",)).get("sampling", {}))


def existing(path, kind, description):
    require(kind(path), f"Missing {description}. Check the machine-local roots and native configuration.")
    return path.absolute()


def native_input(root, path, kind, description):
    require(isinstance(path, str) and bool(path), f"Invalid path for {description}.")
    return existing(root / path, kind, description)


def native_service(engine, profile, engine_root, data_root, model_root):
    terminal = existing(engine_root, Path.is_dir, "Strata terminal directory")
    config = native_input(data_root, name(profile["native_config"]), Path.is_file, "setup-generated JSON")
    raw = config.read_bytes()
    native = json_doc(raw)
    require(
        isinstance(native, dict) and native.get("model_name") == name(profile["native_model"]),
        "Native config model_name differs from the profile.",
    )
    # Read the installed version as data. Never import or execute installed engine code.
    metadata = (terminal / "strata_cli/__init__.py").read_bytes()
    version = re.search(rb'^PRODUCT_VERSION\s*=\s*["\']([0-9.]+)["\']', metadata, re.M)
    require(
        version and version[1].decode() == engine["terminal_version"] == "0.2.24",
        "Unsupported or mismatched Strata terminal version (qualified adapter: 0.2.24).",
    )
    script = native_input(terminal, "serve/server.py", Path.is_file, "native server entry point")
    interpreter = native_input(
        terminal,
        ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python",
        Path.is_file,
        "native Python interpreter",
    )
    cwd = native_input(terminal, native.get("cwd", "."), Path.is_dir, "engine working directory")
    executable = native_input(cwd, native.get("exe"), Path.is_file, "native engine executable")
    tokenizer = native_input(terminal, native.get("tokenizer"), Path.is_dir, "tokenizer directory")
    existing(tokenizer / "vocab.json", Path.is_file, "tokenizer vocabulary")
    args = native.get("args")
    require(
        isinstance(args, list) and args and all(isinstance(x, str) for x in args),
        "Expected a native engine argument array.",
    )

    # The qualified terminal accepts "--flag value" and "--flag=value" array elements.
    normalized = []
    for item in args:
        joined = re.fullmatch(r"(--[A-Za-z0-9-]+)(?:\s+|=)(\S.*)", item)
        value_position = normalized and re.fullmatch(r"--[A-Za-z0-9-]+", normalized[-1])
        if joined and not value_position:
            normalized.extend((joined[1], joined[2].strip()))
        else:
            normalized.append(item)
    args = normalized

    def option(*flags, required=False):
        found = []
        for i, item in enumerate(args):
            if item in flags:
                value = args[i + 1] if i + 1 < len(args) else ""
                require(value and not value.startswith("--"), f"Missing value for {flags[0]}.")
                found.append(value)
        require(len(found) <= 1 and (found or not required), f"Missing or ambiguous {flags[0]}.")
        return found[0] if found else None

    native_input(cwd, option("--pack", required=True), Path.is_dir, "native pack")
    weights = native_input(cwd, option("--native", required=True), Path.is_file, "native weights")
    models = existing(model_root, Path.is_dir, "model root") if model_root else weights.parent
    require(
        weights.resolve().is_relative_to(models.resolve()), "Weights are outside the selected model root."
    )
    mtp = option("--mtp")
    if mtp:
        # Qwen Flash-Next setup retains --mtp <directory> for later drafter changes.
        drafting = str(native.get("drafting", "auto")).strip().lower()
        if drafting == "mtp" or (drafting not in ("off", "dflash2") and native.get("mtp") is not False):
            require((cwd / mtp).is_dir(), "Expected an existing MTP runtime directory for --mtp.")
    for flag in ("--expert-profile", "--native-dense-gguf", "--ple-gguf", "--embd-gguf"):
        value = option(flag)
        if value:
            native_input(cwd, value, Path.is_file, flag)
    projection = option("--control-vector-scaled")
    if projection:
        path, separator, scale = projection.rpartition(":")
        require(separator and math.isfinite(float(scale)), "Invalid native control vector scale.")
        native_input(cwd, path, Path.is_file, "native control vector")
    requirements = keys(profile.get("requires", {}), (), ("vision", "context"))
    vision = native.get("vision")
    if vision:
        require(isinstance(vision, dict), "Invalid native vision configuration.")
        for field in ("exe", "mmproj", "model"):
            native_input(cwd, vision.get(field), Path.is_file, "vision " + field)
    require(type(requirements.get("vision", False)) is bool, "Invalid vision requirement.")
    require(not requirements.get("vision") or vision, "Profile requires native vision resources.")
    context = option("--max-context", "--context")
    if context is not None:
        require(context.isascii() and context.isdecimal() and int(context) > 0, "Invalid native context.")
        context = int(context)
    if "context" in requirements:
        require(
            type(requirements["context"]) is int and requirements["context"] == context,
            "Native configured context differs from the profile requirement.",
        )

    refs = engine["env_refs"]
    require(
        isinstance(refs, list)
        and all(isinstance(s, str) and re.fullmatch(r"[A-Z_][A-Z0-9_]*", s) for s in refs)
        and len(set(refs)) == len(refs)
        and "STRATA_API_KEY" in refs,
        "Invalid native environment references.",
    )
    # v1 supports one local service. Credentials for the engine and proxy have separate owners.
    url = urlsplit(engine["endpoint"])
    require(
        url.scheme == "http"
        and url.hostname in ("127.0.0.1", "::1", "localhost")
        and url.port
        and not url.username
        and not url.password
        and not url.path.strip("/")
        and not url.query
        and not url.fragment,
        "Expected a loopback HTTP endpoint with an explicit port.",
    )
    argv = [
        str(interpreter),
        str(script),
        "--engine",
        "strata",
        "--config",
        str(config),
        "--host",
        url.hostname,
        "--port",
        str(url.port),
    ]
    switches = engine.get("server_switches", [])
    require(
        isinstance(switches, list)
        and all(isinstance(s, str) and s in SERVER_SWITCHES for s in switches)
        and len(set(switches)) == len(switches)
        and not {"--fit-max-tokens", "--no-fit-max-tokens"} <= set(switches),
        "Unsupported, duplicate or conflicting native server switch.",
    )
    if "parallel" in engine:
        parallel = engine["parallel"]
        require(type(parallel) is int and 1 <= parallel <= 1024, "Strata parallel must be an integer in 1..1024.")
        require(native.get("split_engine_note") or not {"--batch", "--slots"}.intersection(args),
                "Native --batch/--slots conflicts with the --parallel override.")
        argv.extend(["--parallel", str(parallel)])
    argv.extend(sorted(switches))
    sidecar = config.with_suffix(".shared-settings.json")
    with executable.open("rb") as stream:
        executable_digest = hashlib.file_digest(stream, "sha256").hexdigest()
    sources = {
        "engine_sha256": executable_digest,
        "native_config": {"path": str(config), "sha256": sha(raw)},
        "shared_settings_sha256": sha(sidecar.read_bytes()) if sidecar.exists() else None,
        "server_sha256": sha(script.read_bytes()),
        "version_source_sha256": sha(metadata),
    }
    return {
        "backend": "strata",
        "terminal_version": engine["terminal_version"],
        "argv": argv,
        "cwd": str(terminal),
        "env_refs": sorted(refs),
        "endpoint": engine["endpoint"],
        "readiness": {"method": "GET", "path": "/v1/models", "model": profile["native_model"]},
        "roots": {"engine": str(terminal), "data": str(data_root), "model": str(models)},
        "native_inputs": sources,
        "declared": {"context": context, "vision_resources": bool(vision)},
    }


def compile_plan(
    instance,
    ensemble_name,
    engine_root,
    data_root=None,
    model_root=None,
    legacy=None,
    defaults=ROOT / "defaults",
    *, parallel=None,
):
    sources = {}
    identity = intent(instance, "instance.yaml", sources)
    try:
        guid = str(UUID(str(identity.get("machine_guid"))))
    except ValueError:
        raise PlanError("instance.yaml requires an existing machine_guid UUID.") from None
    ensemble = intent(instance, f"ensembles/{name(ensemble_name)}.yaml", sources)
    require(
        type(ensemble.get("plan_version")) is int and ensemble["plan_version"] == 1,
        "Expected a LaunchPlan v1 ensemble; legacy llama.cpp ensembles retain their own compiler.",
    )
    keys(ensemble, ("plan_version", "defaults", "models"))
    engine_name = name(keys(ensemble["defaults"], ("engine",))["engine"])
    engine = intent(instance, f"engines/{engine_name}.yaml", sources)
    keys(
        engine,
        ("backend", "terminal_version", "endpoint", "credential_env", "env_refs"),
        ("sampling", "server_switches", "parallel"),
    )
    require(engine["backend"] == "strata", "Unsupported native backend.")
    if parallel is not None:
        engine["parallel"] = parallel
    entries = ensemble["models"]
    require(
        isinstance(entries, list) and entries and all(isinstance(e, dict) for e in entries),
        "Expected model entries.",
    )
    physical = [entry for entry in entries if "profile" in entry]
    require(len(physical) == 1, "S07 requires exactly one physical Strata model.")
    primary = physical[0]
    keys(primary, ("profile", "alias"), ("sampling",))
    profile_name = name(primary["profile"])
    profile = intent(instance, f"profiles/{profile_name}.yaml", sources)
    keys(profile, ("native_model", "native_config"), ("requires", "defaults", "serve"))
    base = {}
    if "defaults" in profile:
        vendor = name(keys(profile["defaults"], ("model",))["model"])
        model_defaults = intent(defaults, vendor + ".yaml", sources, "defaults")
        base.update(role_policy(keys(model_defaults, ("serve",))["serve"]))
    base.update(sampling(engine.get("sampling", {})))
    base.update(role_policy(profile.get("serve", {})))
    aliases = {}
    for entry in entries:
        if entry is not primary:
            keys(entry, ("alias", "target"), ("sampling",))
            require(entry["target"] == primary["alias"], "Proxy alias must target the physical alias.")
        alias = name(entry["alias"])
        require(alias not in aliases, "Duplicate public alias.")
        aliases[alias] = {
            "model": profile["native_model"],
            "parameters": {**base, **sampling(entry.get("sampling", {}))},
        }
    attach = {
        "schema_version": 1,
        "endpoint": engine["endpoint"],
        "credential_env": engine["credential_env"],
        "aliases": aliases,
    }
    StrataBackend.validate_config(attach)
    service = native_service(
        engine, profile, engine_root.absolute(), (data_root or engine_root).absolute(), model_root
    )
    result = {
        "schema_version": 1,
        "instance": name(instance.name),
        "machine_guid": guid,
        "ensemble": ensemble_name,
        "sources": sources,
        "services": {engine_name: service},
        "aliases": {
            alias: {"service": engine_name, "profile": profile_name, **definition}
            for alias, definition in aliases.items()
        },
        "attach_sha256": sha(encoded(attach)),
    }
    if parallel is not None:
        result["launch_parallel"] = parallel
    if legacy:
        previous = intent(instance, f"ensembles/{name(legacy)}.yaml", sources)
        listing = {}
        for entry in previous["models"]:
            old = name(entry.get("alias") or entry["profile"])
            require(old not in listing, "Duplicate historical alias.")
            listing[old] = {
                "profile": name(entry["profile"]),
                "target": name(entry["target"]) if "target" in entry else None,
                "disposition": "rebound to Strata" if old in aliases else "inactive in this plan",
            }
        result["legacy_ensemble"] = {"name": legacy, "aliases": listing}
    result["plan_digest"] = sha(encoded(result))
    return {"plan.json": result, "strata-attach.json": attach}


def publish(folder, bundle):
    require(not os.path.lexists(folder), "Snapshot destination already exists; choose a new directory.")
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".s07-") as temp:
        stage = Path(temp) / "bundle"
        stage.mkdir(mode=0o700)
        for filename, data in bundle.items():
            with (stage / filename).open("xb") as out:
                out.write(encoded(data))
                out.flush()
                os.fsync(out.fileno())
        if os.name == "nt":
            stage.rename(folder)  # Windows rename refuses an existing target.
        elif sys.platform.startswith("linux"):
            # rename(2) alone can overwrite an independently created empty directory.
            import ctypes

            libc = ctypes.CDLL(None, use_errno=True)
            rename = getattr(libc, "renameat2", None)
            require(rename is not None, "Atomic no-replace directory rename unavailable.")
            if rename(-100, os.fsencode(stage), -100, os.fsencode(folder), 1):
                err = ctypes.get_errno()
                raise OSError(err, os.strerror(err), folder)
        else:
            raise PlanError("Atomic directory snapshots are qualified on Windows and Linux.")


def diff(old, current, path=""):
    if isinstance(old, dict) and isinstance(current, dict):
        changes = []
        for key in sorted(current):
            child = f"{path}/{key}"
            changes.extend(diff(old[key], current[key], child) if key in old else [child])
        if old.keys() - current.keys():
            changes.append(path + "/(removed field)")
        return changes
    return [] if encoded(old) == encoded(current) else [path]


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True, help="instance name or absolute directory")
    parser.add_argument("--ensemble", required=True)
    parser.add_argument("--engine-root", required=True, type=Path, help="Strata terminal directory")
    parser.add_argument("--data-root", type=Path, help="setup-generated JSON directory (default: terminal)")
    parser.add_argument(
        "--model-root", type=Path, help="expected GGUF root (default: configured GGUF parent)"
    )
    parser.add_argument("--legacy-ensemble", help="show historical profile identities and alias disposition")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--snapshot", type=Path, help="publish both generated JSON files in a new directory")
    actions.add_argument("--check", type=Path, help="recompile and compare with a saved snapshot")
    args = parser.parse_args(argv)
    instance = Path(args.instance)
    try:
        if not instance.is_absolute():
            instance = ROOT / "instances" / name(args.instance)

        parallel = None
        if args.check:
            reviewed = json_doc((args.check / "plan.json").read_bytes())
            parallel = reviewed.get("launch_parallel")

        def compile_current():
            return compile_plan(
                instance,
                args.ensemble,
                args.engine_root,
                args.data_root,
                args.model_root,
                args.legacy_ensemble,
                parallel=parallel,
            )

        bundle = compile_current()
        if args.snapshot:
            require(bundle == compile_current(), "Inputs changed during compilation; retry.")
            publish(args.snapshot, bundle)
        elif args.check:
            changes = []
            for filename, current in bundle.items():
                raw = (args.check / filename).read_bytes()
                if raw != encoded(current):
                    changes.extend(diff(json_doc(raw), current, filename) or [filename + "/serialization"])
            print(json.dumps({"status": "drift" if changes else "match", "changed": changes}, indent=2))
            return int(bool(changes))
        print(encoded(bundle["plan.json"]).decode(), end="")
        return 0
    except (KeyError, TypeError, ValueError, OSError, RecursionError) as exc:
        # Parser errors can quote arbitrary contents of private native inputs.
        message = (
            str(exc)
            if isinstance(exc, (PlanError, StrataConfigurationError, FileNotFoundError))
            else "Invalid input or snapshot."
        )
        print("[FAIL] " + message, file=sys.stderr)
        return 2
