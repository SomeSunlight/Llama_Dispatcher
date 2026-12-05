"""Offline S07 owner review. Read Speedy's installed files; publish a new private review directory."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from launch_plan import SERVER_SWITCHES, compile_plan, encoded, publish, PlanError
from strata_attach import StrataConfigurationError


# Additional public serve/server.py option names in terminal 0.2.24. These are
# diagnostic labels only. Never copy private host arguments into launch intent.
HOST_SWITCHES = SERVER_SWITCHES | {
    "--batch-telemetry", "--no-batch-telemetry", "--no-api-key", "--open", "--script-cycle",
}
HOST_VALUE_OPTIONS = {
    "--api-key", "--batch-groups", "--before-load", "--gpu", "--idle-unload", "--max-queue",
    "--mcp-config", "--min-free-vram-mib", "--owner-fd", "--queue-timeout",
    "--ready-file", "--replicas", "--script", "--script-delay", "--shutdown-timeout",
    "--slot-save-path", "--split-serve", "--tokenizer",
}


COMPARED_OPTIONS = {"--engine", "--host", "--port", "--config", "--parallel"}


def server_options(args):
    """Separate compared values from options whose names alone are safe to report."""
    seen = {}
    host_options = Counter()
    issues = []
    remaining = iter(args)
    for token in remaining:
        flag, equals, value = token.partition("=")
        if flag in COMPARED_OPTIONS or flag in HOST_VALUE_OPTIONS:
            if not equals:
                value = next(remaining, None)
            if flag in COMPARED_OPTIONS:
                if flag in seen or value is None:
                    issues.append(f"duplicate or incomplete {flag}")
                seen[flag] = value or ""
            else:
                host_options[flag] += 1
        elif token in HOST_SWITCHES:
            host_options[token] += 1
        else:
            host_options["unrecognized argument (withheld)"] += 1
    return seen, host_options, issues


def slot_override(options):
    if "--parallel" not in options:
        return "no override"
    value = options["--parallel"]
    if value.isascii() and value.isdecimal() and len(value) <= 4 and 1 <= int(value) <= 1024:
        return str(int(value))
    return "invalid (withheld)"


def host_comparison(filename, service):
    """Compare only approved meanings. Never print host arguments or environment values."""
    config = json.loads(filename.read_text(encoding="utf-8-sig"))
    actual = config["services"]["strata"]
    differences = []

    def same_path(left, right):
        return Path(left).is_absolute() and Path(left).resolve() == Path(right).resolve()

    if not same_path(actual["working_directory"], service["cwd"]):
        differences.append("working directory")
    argv = service["argv"]
    if not same_path(actual["executable"], argv[0]):
        differences.append("interpreter")
    args = actual["arguments"]
    if not args or not same_path(Path(actual["working_directory"]) / args[0], argv[1]):
        differences.append("server entry point")
    opts, plan_options, _ = server_options(argv[2:])
    seen, host_options, issues = server_options(args[1:])
    differences.extend(issues)
    cfg = json.loads(Path(opts["--config"]).read_text(encoding="utf-8-sig"))
    if seen.get("--host", cfg.get("host") or "127.0.0.1") != opts["--host"]:
        differences.append("listen host")
    if seen.get("--port", "8095") != opts["--port"]:
        differences.append("listen port")
    if seen.get("--engine") != opts["--engine"]:
        differences.append("server engine")
    if not same_path(Path(actual["working_directory"]) / seen.get("--config", ""), opts["--config"]):
        differences.append("native config")
    host_slots, plan_slots = slot_override(seen), slot_override(opts)
    if host_slots != plan_slots:
        differences.append(f"--parallel (AIW: {host_slots}, plan: {plan_slots})")
    for label, extra in (("AIW only", host_options - plan_options), ("plan only", plan_options - host_options)):
        for name, count in sorted(extra.items()):
            differences.append(f"{label}: {name}" + (f" (x{count})" if count > 1 else ""))
    actual_refs = set(actual.get("environment", {})) | set(actual.get("secret_environment", {}))
    if actual_refs != set(service["env_refs"]):
        differences.append("supervisor environment bindings (values withheld)")
    return differences


def run(instance, terminal, host_file, output_parent, attach_file=None):
    source = ROOT / "examples/s07-speedy"
    if not (instance / "instance.yaml").is_file() or not (instance / "ensembles/3090.yaml").is_file():
        raise PlanError("Missing Speedy_Win identity or 3090.yaml. Supply the staged --instance directory.")
    output_parent.mkdir(parents=True, exist_ok=True)
    work = Path(mkdtemp(prefix="S07-", dir=output_parent))
    print("Private review:", work, flush=True)
    intent = work / instance.name
    shutil.copytree(source, intent)
    shutil.copyfile(instance / "instance.yaml", intent / "instance.yaml")
    shutil.copyfile(instance / "ensembles/3090.yaml", intent / "ensembles/3090.yaml")
    print("[1/3] Compile native paths, resources, version, capabilities and role policy", flush=True)

    def compile_current():
        return compile_plan(intent, "strata-roles", terminal, legacy="3090")

    bundle = compile_current()
    snapshot = work / "snapshot"
    print("[2/3] Recompile, publish and verify both artifacts", flush=True)
    if bundle != compile_current():
        raise PlanError("Inputs changed during compilation; retry.")
    publish(snapshot, bundle)
    for key, value in bundle.items():
        if (snapshot / key).read_bytes() != encoded(value):
            raise PlanError("Source drift or snapshot mismatch.")
    plan = bundle["plan.json"]
    service = plan["services"]["strata"]
    roles = bundle["strata-attach.json"]["aliases"]
    reference = json.loads((ROOT / "examples/s03-role-aliases.json").read_text(encoding="utf-8"))
    if {alias: {"parameters": r["parameters"]} for alias, r in roles.items()} != reference["aliases"]:
        raise PlanError("Generated request policy differs from the accepted S03 role example.")
    for alias, r in roles.items():
        print(f"[OK] {alias} -> {r['model']}; reasoning={r['parameters']['reasoning_effort']}")
    for alias, r in plan["legacy_ensemble"]["aliases"].items():
        print(f"[3090] {alias}: {r['profile']} -> {r['disposition']}")
    print(
        f"[OK] Terminal {service['terminal_version']}, configured context {service['declared']['context']}, "
        f"vision resources present: {service['declared']['vision_resources']}"
    )
    print("[OK] Reference plan requested slots:", slot_override(server_options(service["argv"][2:])[0]))
    print("[3/3] Compare the candidate with the local AIW service declaration", flush=True)
    pending = []
    if host_file and host_file.is_file():
        differences = host_comparison(host_file, service)
        if differences:
            pending.append("Host declaration differs: " + ", ".join(differences))
        else:
            print("[OK] Interpreter, working directory and server arguments agree with AIW.")
    else:
        pending.append("AIW host declaration unavailable.")
    if attach_file and attach_file.is_file():
        active = json.loads(attach_file.read_text(encoding="utf-8-sig"))
        if active == bundle["strata-attach.json"]:
            print("[OK] Installed S03 attach endpoint, aliases and policy match.")
        else:
            pending.append("Installed S03 attach projection differs (values withheld).")
    else:
        pending.append("Installed S03 attach projection unavailable.")
    print("[PASS] Compile-only snapshot:", snapshot / "plan.json")
    print("[OK] Plan SHA-256:", plan["plan_digest"])
    for message in pending:
        print("[REVIEW]", message)
    return int(bool(pending))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path, default=ROOT / "instances/Speedy_Win")
    parser.add_argument("--engine-root", type=Path, default=Path(r"C:\Strata\terminal"))
    parser.add_argument(
        "--host-file",
        type=Path,
        default=(
            Path(os.environ["LOCALAPPDATA"]) / "AIWorkstation/services/native-host.json"
            if "LOCALAPPDATA" in os.environ
            else None
        ),
    )
    parser.add_argument(
        "--attach-file",
        type=Path,
        default=(
            Path(os.environ["LOCALAPPDATA"]) / "Llama_Dispatcher/S03/gateway/strata-attach.json"
            if "LOCALAPPDATA" in os.environ
            else None
        ),
    )
    parser.add_argument("--output-parent", type=Path, default=Path.home() / "Llama_Dispatcher-reviews")
    args = parser.parse_args()
    try:
        sys.exit(run(args.instance, args.engine_root, args.host_file, args.output_parent, args.attach_file))
    except (OSError, KeyError, TypeError, ValueError) as error:
        detail = (
            str(error)
            if isinstance(error, (PlanError, StrataConfigurationError, FileNotFoundError))
            else "Invalid local input."
        )
        print(f"[FAIL] {detail}", file=sys.stderr)
        sys.exit(2)
