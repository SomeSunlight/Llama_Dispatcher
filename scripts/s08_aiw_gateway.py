"""Foreground AIW Dispatcher child. Obtain a fresh receipt, then serve attached."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
import runpy
import sys
from uuid import uuid4

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from aiw_handoff import accept, checked_snapshot, observed_identity
from launch_plan import encoded, json_doc, name, require
from strata_attach import StrataBackend


def issue_receipt(bundle, snapshot, aiw, folder):
    plan = bundle["plan.json"]
    service = plan["services"]["strata"]
    host = json.loads((folder / "native-host.json").read_text(encoding="utf-8-sig"))
    declaration = host["services"]["strata"]
    require(declaration["enabled"] and declaration["arguments"] == service["argv"][1:]
            and Path(declaration["executable"]) == Path(service["argv"][0])
            and Path(declaration["working_directory"]) == Path(service["cwd"])
            and set(service["env_refs"]) == (set(declaration["environment"]) | set(declaration["secret_environment"]))
            and snapshot / "plan.json" in map(Path, declaration["integrity_files"]),
            "AIW approved declaration differs from the reviewed snapshot.")
    supervisor = aiw["verified_windows_supervisor_pid"](folder)
    require(supervisor is not None, "AIW supervisor identity unavailable.")
    identity = aiw["windows_process_identity"](supervisor)
    observed = observed_identity(service)
    require(datetime.fromisoformat(observed["started_at"]).timestamp() >= (snapshot / "plan.json").stat().st_mtime,
            "Listener predates the published plan.")
    port = urlsplit(service["endpoint"]).port
    listeners, processes = aiw["windows_tcp_process_inventory"]({port})
    require({item["pid"] for item in listeners if item["port"] == port} == {observed["pid"]} and
            all(aiw["windows_is_supervised_pid"](pid, supervisor, processes)
                for pid in (os.getpid(), observed["pid"])), "AIW does not own both foreground services.")
    observed_at = datetime.now(timezone.utc)
    backend = StrataBackend.from_mapping(bundle["strata-attach.json"])
    ready = service["readiness"]
    with httpx.Client(trust_env=False, timeout=5) as client:
        response = client.get(service["endpoint"] + ready["path"], headers=backend.headers())
        response.raise_for_status()
        require(ready["model"] in {m["id"] for m in response.json()["data"]},
                "Expected native model is unavailable.")
    require(observed_identity(service) == observed and identity is not None and
            aiw["windows_process_identity"](supervisor) == identity, "Process changed during readiness.")
    return {"schema_version": 1, "owner": "aiw/process-compose", "service": "strata",
            "machine_guid": plan["machine_guid"], "endpoint": service["endpoint"],
            "plan_digest": plan["plan_digest"], "supervisor": identity, "process": observed,
            "observed_at": observed_at.isoformat(), "ready_at": datetime.now(timezone.utc).isoformat(),
            "ready_model": ready["model"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("snapshot", "aiw-root", "services-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--api-port", type=int, required=True)
    args = parser.parse_args()
    require(os.name == "nt", "Expected AIW's native Windows host.")
    reviewed = json_doc((args.snapshot / "plan.json").read_bytes())
    require(reviewed["plan_digest"] == args.digest, "Unexpected reviewed plan.")
    instance = ROOT / "instances" / name(reviewed["instance"])
    frozen = args.snapshot.parent / "intent" / instance.name
    if frozen.exists():
        require((instance / "instance.yaml").read_bytes() == (frozen / "instance.yaml").read_bytes(),
                "Instance identity changed.")
        instance = frozen
    bundle = checked_snapshot(instance, args.snapshot, args.digest)
    aiw = runpy.run_path(str(args.aiw_root / "tools/aiw-services.py"))
    receipt = issue_receipt(bundle, args.snapshot, aiw, args.services_dir)
    owner = aiw["verified_windows_supervisor_pid"](args.services_dir)
    require(owner is not None, "AIW ownership lost before attachment.")
    backend = accept(bundle, receipt, aiw["windows_process_identity"](owner))
    # One immutable receipt per Dispatcher attachment, including reattachments to the same run.
    path = args.snapshot.parent / ("receipt-" + str(uuid4()) + ".json")
    pending = path.with_suffix(".pending")
    with pending.open("xb") as stream:
        stream.write(encoded(receipt))
    pending.rename(path)
    import dispatcher_core
    sys.argv = [sys.argv[0], "serve", "--instance", instance.name, "--api-port", str(args.api_port),
                "--strata-config", str(args.snapshot / "strata-attach.json"), "--strata-telemetry"]
    dispatcher_core.main(verified_backend=backend)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, psutil.Error, httpx.HTTPError) as error:
        from launch_plan import PlanError
        sys.exit("[FAIL] " + (str(error) if isinstance(error, PlanError)
                               else "Unable to verify AIW handoff (" + type(error).__name__ + ")."))
