"""Speedy S08 preflight; staging requires the reviewed digest and a stopped AIW."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
import re
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from client_policy import ClientConfigurationError, load_client_security
from launch_plan import PlanError, compile_plan, encoded, publish, require
from metrics_backup import DEFAULT_STORE, PACKAGE, bucket, ordinary, private_location, verify
from s07_speedy_review import host_comparison


def option(args, name, fallback=None):
    indices = [i for i, a in enumerate(args) if a.casefold() == name.casefold()]
    if not indices:
        return fallback
    require(len(indices) == 1 and indices[0] + 1 < len(args), "Ambiguous option " + name)
    return args[indices[0] + 1]


def existing(value, label):
    require(bool(value), "Missing " + label)
    path = ordinary(Path(value))
    require(Path(value).is_absolute() and path.is_file(), "Missing or nonabsolute " + label)
    return path


def verify_rollback_host(aiw_root, host):
    verifier = existing(aiw_root / "tools/aiw-native-integrity.ps1", "AIW integrity verifier")
    result = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(verifier),
                             "-Config", str(host), "-Service", "strata"],
                            capture_output=True, timeout=60)
    require(result.returncode == 0, "Existing AIW Strata integrity approval fails verification; review the rollback source.")


def check_backup(source, archives, store, verified):
    candidates = sorted(bucket(store, source).glob("*.zip"), reverse=True)
    local = next((p for p in candidates if PACKAGE.fullmatch(p.name)), None)
    for path in [*archives, *([local] if local else [])]:
        if path not in verified:
            print("[CHECK] S06 restore and integrity:", path.name, flush=True)
            verified[path] = verify(path)
        manifest = verified[path]
        if Path(manifest["source"]) == source:
            print(f"[OK] Recovery {source.parent.parent.name} {manifest['created_utc']} {manifest['sha256'][:12]}")
            return
    raise PlanError(f"Missing verified S06 backup for {source}. Use metrics_backup.py create --instance with its instance directory.")


def git_versioned(instance, sources):
    files = [s.removeprefix("instance/") for s in sources if s.startswith("instance/")]
    def git(*args):
        return subprocess.run(["git", "-C", str(instance), *args], capture_output=True, check=True)
    require(Path(git("rev-parse", "--show-toplevel").stdout.decode().strip()).resolve() == instance.resolve(),
            "Expected an independent Speedy_Win checkout.")
    git("ls-files", "--error-unmatch", "--", *files)
    require(not git("status", "--porcelain", "--", *files).stdout, "Commit the reviewed instance inputs first.")


def check_client_roles(registry, agent, webui_wsl, webui_host):
    clients = {client.client_id: client.policy for client in load_client_security(str(registry)).clients}
    print("[S02] Registered IDs and policies:", ", ".join(f"{k}={v}" for k, v in sorted(clients.items())))
    if agent is None:
        candidates = [key for key in clients if "hermes" in re.split(r"[-_.]", key.casefold())]
        require(len(candidates) == 1, "Select the registered ID used by the Hermes gateway with --agent-client ID.")
        agent = candidates[0]
    for selected, label, flag in ((agent, "Hermes", "--agent-client"),
                                  (webui_wsl, "WSL Open WebUI", "--wsl-webui-client"),
                                  (webui_host, "Windows Open WebUI", "--windows-webui-client")):
        require(selected in clients, f"Missing registration for {label}. Select its registered ID with {flag} ID.")
    require(len({agent, webui_wsl, webui_host}) == 3, "Hermes and both WebUIs need distinct S02 identities.")
    require(clients[agent] == "default", f"Hermes selection {agent} has policy {clients[agent]}; "
            "default is required for role defaults and explicit client overrides.")
    print(f"[OK] S02 selections: Hermes={agent}, WSL Open WebUI={webui_wsl}, Windows Open WebUI={webui_host}.")


def prepare(args):
    instance = ROOT / "instances/Speedy_Win"
    bundle = compile_plan(instance, "strata-roles", args.engine_root, legacy="3090")
    plan = bundle["plan.json"]
    print("[OK] Candidate LaunchPlan SHA-256:", plan["plan_digest"])
    git_versioned(instance, plan["sources"])
    service = plan["services"]["strata"]
    host_file = existing(args.services_dir / "native-host.json", "AIW host declaration")
    host_raw = host_file.read_bytes()
    host = json.loads(host_raw.decode("utf-8-sig"))
    services = host["services"]
    require(all(services[k]["enabled"] for k in ("strata", "dispatcher", "caddy")), "Required AIW service disabled.")
    require(option(service["argv"], "--parallel") == "1", "Speedy requires the Parallel 1 reference plan.")
    differences = host_comparison(host_file, service)
    require(differences in ([], ["--parallel (AIW: 2, plan: 1)"]),
            "Unexpected AIW declaration difference: " + ", ".join(differences))
    print("[OK] Native declaration:", ", ".join(differences) or "matches reference")
    attach = json.loads(existing(args.s03_attach, "S03 projection").read_text(encoding="utf-8-sig"))
    previous = deepcopy(bundle["strata-attach.json"])
    roles = previous["aliases"]
    require(set(roles) == {"agent", "sparringpartner"} and roles["sparringpartner"]["parameters"]["reasoning_effort"] == "medium"
            and roles["agent"]["parameters"]["reasoning_effort"] == "none", "Unexpected Speedy role policy.")
    roles["sparringpartner"]["parameters"]["reasoning_effort"] = "high"
    require(previous == attach, "S03 projection differs beyond the reviewed high to medium transition.")
    print("[OK] Both roles share the existing model; medium/none, agent sampling preserved.")

    dispatcher = services["dispatcher"]
    old = dispatcher["arguments"]
    gateway = existing(option(old, "-File"), "S03 gateway script")
    require(gateway.name.lower() == "s03_speedy_gateway.ps1", "Expected AIW's existing S03 gateway.")
    key = existing(option(old, "-DpapiKeyFile"), "S03 DPAPI file")
    role_file = existing(option(old, "-RoleAliasesFile"), "S03 rollback role file")
    rollback_roles = json.loads(role_file.read_text(encoding="utf-8-sig"))
    require(rollback_roles["aliases"] == {k: {"parameters": v["parameters"]} for k,v in roles.items()},
            "S03 rollback role file differs from active policy.")
    registry = existing(option(old, "-ClientConfig", dispatcher["environment"].get("DISPATCHER_CLIENT_CONFIG")), "S02 registry")
    client_review = None
    try:
        check_client_roles(registry, args.agent_client, args.wsl_webui_client, args.windows_webui_client)
    except PlanError as error:
        if args.stage_digest:
            raise
        client_review = str(error)
        print("[REVIEW] S02:", client_review, flush=True)
    require(key.suffix.lower() == ".dpapi", "Expected existing DPAPI reference.")
    caddy = services["caddy"]
    caddy_path = option(caddy["arguments"], "--config", "Caddyfile")
    caddyfile = existing(Path(caddy["working_directory"]) / caddy_path, "active Caddyfile")
    caddy_text = caddyfile.read_text(encoding="utf-8-sig")
    require(all(s in caddy_text for s in ('not header Authorization "Bearer {$SPEEDY_API_KEY}"',
                                         "header_up Authorization {http.request.header.Authorization}",
                                         "handle /strata/v1/*", "reverse_proxy 127.0.0.1:8080",
                                         "handle /v1/*", "reverse_proxy 127.0.0.1:8001")),
            "Expected direct and Dispatcher Caddy routes.")
    print("[OK] S03 launcher, role file, DPAPI reference, S02 registry and both Caddy route declarations found.")
    approval = existing(args.services_dir / "strata-launch-approved.json", "AIW Strata integrity approval")
    approval_raw = approval.read_bytes()
    verify_rollback_host(args.aiw_root, host_file)
    print("[OK] AIW verified the original Strata launch approval for rollback.")
    aiw_script = existing(args.aiw_root / "tools/aiw-services.py", "native AIW tools")
    aiw = runpy.run_path(str(aiw_script))
    require(all(callable(aiw.get(name)) for name in ("verified_windows_supervisor_pid", "windows_process_identity",
                "windows_tcp_process_inventory", "windows_is_supervised_pid", "windows_start_lock",
                "windows_supervisor_state_path", "windows_process_compose_pids", "windows_all_listeners")),
            "Installed AIW tools lack the native ownership interface.")
    aiw_head = subprocess.run(["git", "-C", str(args.aiw_root), "rev-parse", "--short", "HEAD"],
                              check=True, capture_output=True, text=True).stdout.strip()
    print("[OK] Installed AIW checkout:", aiw_head)
    stage_name = option(old, "-Instance", "Speedy_S03_Stage")
    require(stage_name == "Speedy_S03_Stage", "Unexpected S03 history source.")
    stage_db = gateway.parents[1] / "instances" / stage_name / "data/metrics.db"
    target_db = args.production / "instances/Speedy_Win/data/metrics.db"
    historical = existing(args.historical / "data/metrics.db", "historical Speedy database")
    require(len({stage_db.resolve(), target_db.resolve(), historical.resolve()}) == 3,
            "History and destination paths must be distinct.")
    verified = {}
    for db in [historical, existing(stage_db, "S03 Stage database")]:
        check_backup(db, args.backup, args.store, verified)
    if target_db.exists():
        require(not any(target_db.samefile(p) for p in (stage_db, historical)),
                "Destination database shares a source file.")
        check_backup(existing(target_db, "production Speedy database"), args.backup, args.store, verified)
    elif args.stage_digest:
        raise PlanError("Prepare the independent production Speedy instance and its backed-up DB first.")

    work = private_location(args.work)
    snapshot = work / "snapshot"
    candidate = deepcopy(host)
    native = candidate["services"]["strata"]
    native.update(executable=service["argv"][0], arguments=service["argv"][1:], working_directory=service["cwd"])
    for path in (snapshot / "plan.json", Path(service["native_inputs"]["native_config"]["path"])):
        if path not in map(Path, native["integrity_files"]):
            native["integrity_files"].append(str(path))
    target = candidate["services"]["dispatcher"]
    uv = shutil.which("uv")
    require(uv is not None, "uv executable unavailable.")
    require(dispatcher["listen_ports"] == [8001] and service["endpoint"] == "http://127.0.0.1:8080",
            "Unexpected service ports.")
    target.update(executable=uv, working_directory=str(args.production),
                  arguments=["run", "--frozen", "python", "scripts/s08_aiw_gateway.py",
                             "--snapshot", str(snapshot), "--aiw-root", str(args.aiw_root),
                             "--services-dir", str(args.services_dir), "--digest", plan["plan_digest"],
                             "--api-port", "8001"])
    target["environment"]["DISPATCHER_CLIENT_CONFIG"] = str(registry)
    require("STRATA_NATIVE_KEY" not in target["environment"], "Conflicting native credential binding.")
    target["secret_environment"]["STRATA_NATIVE_KEY"] = str(key)
    print("[OK] Production destination:", target_db)
    if not args.stage_digest:
        require(not work.exists(), "Handoff directory already exists; select a fresh --work directory.")
        if client_review:
            raise PlanError("Other read-only checks passed. Cut-over pending: " + client_review)
        print("[PASS] Read-only preflight. Live readiness is checked at attachment.")
        return
    require(ROOT == args.production and args.stage_digest == plan["plan_digest"],
            "Stage only from the production checkout with the exact reviewed plan digest.")
    require(not work.exists(), "Choose a new private handoff directory.")
    with aiw["windows_start_lock"](args.services_dir):
        ports = {p for svc in services.values() if svc["enabled"] for p in svc["listen_ports"]}
        require(not aiw["windows_supervisor_state_path"](args.services_dir).exists()
                and not aiw["windows_process_compose_pids"]() and not aiw["windows_all_listeners"](list(ports)),
                "Use aiw down; supervisor and service ports must be released.")
        require(host_file.read_bytes() == host_raw and approval.read_bytes() == approval_raw,
                "AIW host declaration or rollback approval changed; repeat preflight.")
        require(compile_plan(instance, "strata-roles", args.engine_root, legacy="3090") == bundle,
                "Launch inputs changed since preflight.")
        work.mkdir(mode=0o700, parents=True)
        (work / "native-host.before.json").write_bytes(host_raw)
        (work / "strata-launch-approved.before.json").write_bytes(approval_raw)
        publish(snapshot, bundle)
        adapter = runpy.run_path(str(args.aiw_root / "tools/aiw-native-host.py"))
        adapter["validate"](candidate)
        with NamedTemporaryFile(dir=host_file.parent, delete=False) as tmp:
            tmp.write(encoded(candidate))
        os.replace(tmp.name, host_file)
    print("[STAGED] Source updated. Follow the AIW integrity review, render, check and start procedure.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    profiles = Path(os.environ["LOCALAPPDATA"])
    parser.add_argument("--engine-root", type=Path, default=Path(r"C:\Strata\terminal"))
    parser.add_argument("--production", type=Path, default=Path(r"C:\Services\AI\Llama_Dispatcher"))
    parser.add_argument("--historical", type=Path, default=Path(r"C:\llama-cpp\Llama_Dispatcher\instances\Speedy_Win"))
    parser.add_argument("--aiw-root", type=Path, default=Path(r"C:\Services\AI\ai-workstation"))
    parser.add_argument("--services-dir", type=Path, default=profiles / "AIWorkstation/services")
    parser.add_argument("--s03-attach", type=Path, default=profiles / "Llama_Dispatcher/S03/gateway/strata-attach.json")
    parser.add_argument("--work", type=Path, default=profiles / "Llama_Dispatcher/S08")
    parser.add_argument("--backup", type=Path, action="append", default=[])
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    parser.add_argument("--agent-client", help="Existing S02 ID used by the Hermes gateway")
    parser.add_argument("--wsl-webui-client", default="webui-wsl", help="Existing S02 ID for WSL Open WebUI")
    parser.add_argument("--windows-webui-client", default="webui-host", help="Existing S02 ID for Windows Open WebUI")
    parser.add_argument("--stage-digest")
    prepare(parser.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, BadZipFile, subprocess.SubprocessError) as error:
        sys.exit("[BLOCKED] " + (str(error) if isinstance(error, (PlanError, ClientConfigurationError)) else
                                 "Check local inputs and backups (" + type(error).__name__ + ")."))
