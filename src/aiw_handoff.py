"""S08 consumer of a host-local single-service LaunchPlan and AIW observation."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psutil

from launch_plan import PlanError, compile_plan, encoded, json_doc, require, sha
from strata_attach import StrataBackend


def utcnow():
    return datetime.now(timezone.utc)


def checked_snapshot(instance, snapshot, expected_digest):
    """Recompile installed inputs before accepting either published artifact."""
    plan = json_doc((snapshot / "plan.json").read_bytes())
    service = plan["services"]["strata"]
    roots = service["roots"]
    bundle = compile_plan(instance, plan["ensemble"], Path(roots["engine"]),
                          Path(roots["data"]), Path(roots["model"]),
                          parallel=plan.get("launch_parallel"), legacy=plan.get("legacy_ensemble", {}).get("name"))
    require(bundle["plan.json"]["plan_digest"] == expected_digest, "Reviewed plan digest differs.")
    for name, value in bundle.items():
        require((snapshot / name).read_bytes() == encoded(value), "LaunchPlan snapshot drift.")
    return bundle


def listener_process(endpoint):
    url = urlsplit(endpoint)
    require(url.hostname == "127.0.0.1", "Speedy requires its explicit IPv4 loopback endpoint.")
    owners = {c.pid for c in psutil.net_connections(kind="tcp4")
              if c.status == psutil.CONN_LISTEN and c.laddr.port == url.port
              and c.laddr.ip in (url.hostname, "0.0.0.0")}
    require(len(owners) == 1 and None not in owners, "Expected one identifiable Strata listener.")
    return psutil.Process(owners.pop())


def observed_identity(service):
    proc = listener_process(service["endpoint"])
    argv = proc.cmdline()
    declared = service["argv"]
    exe = Path(proc.exe()).resolve()
    interpreter = Path(declared[0]).resolve()
    require(len(argv) == len(declared) and (Path(argv[0]).samefile(interpreter) or Path(argv[0]).samefile(exe))
            and argv[1:] == declared[1:] and Path(proc.cwd()).samefile(service["cwd"]),
            "Listener command or working directory differs from the LaunchPlan.")
    if not exe.samefile(interpreter):
        # Windows venv redirectors run base Python as their immediate child.
        parent = proc.parent()
        require(parent is not None and Path(parent.exe()).samefile(interpreter)
                and parent.cmdline()[1:] == declared[1:], "Unrecognized Python launch chain.")
    started = datetime.fromtimestamp(proc.create_time(), timezone.utc)
    return {"pid": proc.pid, "started_at": started.isoformat(), "executable": str(exe),
            "argv_sha256": sha(encoded(argv))}


def validate_receipt(plan, receipt, current, supervisor_identity, now):
    service = plan["services"]["strata"]
    require(set(receipt) == {"schema_version", "owner", "plan_digest", "machine_guid",
                             "service", "endpoint", "process", "supervisor", "observed_at",
                             "ready_at", "ready_model"}, "Invalid AIW receipt fields.")
    require(receipt["schema_version"] == 1 and receipt["owner"] == "aiw/process-compose"
            and receipt["plan_digest"] == plan["plan_digest"] and receipt["service"] == "strata"
            and receipt["machine_guid"] == plan["machine_guid"]
            and receipt["endpoint"] == service["endpoint"]
            and receipt["ready_model"] == service["readiness"]["model"]
            and receipt["process"] == current, "Receipt does not match the plan or live process.")
    supervisor = receipt["supervisor"]
    require(supervisor == supervisor_identity and isinstance(supervisor, dict) and set(supervisor) == {"pid", "exe", "created"}
            and type(supervisor["pid"]) is int and supervisor["pid"] > 0
            and Path(supervisor["exe"]).is_absolute() and len(supervisor["created"]) == 16,
            "Invalid AIW supervisor identity.")
    observed, ready = (datetime.fromisoformat(receipt[k]) for k in ("observed_at", "ready_at"))
    started = datetime.fromisoformat(current["started_at"])
    require(all(t.utcoffset() == timedelta(0) for t in (started, observed, ready)),
            "Expected UTC process and receipt timestamps.")
    require(started <= observed <= ready <= now and now - observed <= timedelta(minutes=2),
            "Stale or unordered AIW readiness receipt.")


def accept(bundle, receipt, supervisor_identity):
    plan = bundle["plan.json"]
    service = plan["services"]["strata"]
    current = observed_identity(service)
    validate_receipt(plan, receipt, current, supervisor_identity, utcnow())
    backend = StrataBackend.from_mapping(bundle["strata-attach.json"])
    backend.config_artifact_sha256 = plan["attach_sha256"]
    backend.config_artifact_source = "s07_attach_projection"
    backend.handoff = (plan, receipt)

    def same_listener():
        proc = listener_process(service["endpoint"])
        return (proc.pid == current["pid"] and datetime.fromtimestamp(
            proc.create_time(), timezone.utc).isoformat() == current["started_at"])

    async def guard(request):
        try:
            if await asyncio.to_thread(same_listener):
                return
        except (PlanError, psutil.Error, OSError):
            pass
        raise httpx.ConnectError("AIW-attested listener unavailable.", request=request)

    backend.request_hooks = {"request": [guard]}
    return backend
