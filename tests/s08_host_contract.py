"""CI integration with the reviewed instance and the Windows AIW ownership APIs."""
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile

from test_s07_launch_plan import LaunchPlanTests
from launch_plan import compile_plan
from s08_speedy import verify_rollback_host


def main(aiw_root, speedy):
    fixture = LaunchPlanTests()
    fixture.setUp()
    try:
        for name in ("instance.yaml", "engines/strata.yaml", "profiles/qwen-flash-iq3-s.yaml",
                     "ensembles/strata-roles.yaml", "ensembles/3090.yaml"):
            shutil.copyfile(speedy / name, fixture.instance / name)
        plan = compile_plan(fixture.instance, "strata-roles", fixture.terminal, legacy="3090")["plan.json"]
        assert plan["aliases"]["sparringpartner"]["parameters"] == {"reasoning_effort":"medium"}
        assert plan["aliases"]["agent"]["parameters"]["reasoning_effort"] == "none"
        assert len(plan["services"]) == 1 and len(plan["legacy_ensemble"]["aliases"]) == 4
    finally:
        fixture.doCleanups()
    if os.name == "nt":
        aiw = runpy.run_path(str(aiw_root / "tools/aiw-services.py"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            sockets, tree = aiw["windows_tcp_process_inventory"]({sock.getsockname()[1]})
            assert {s["pid"] for s in sockets} == {os.getpid()}
            assert aiw["windows_is_supervised_pid"](os.getpid(), os.getppid(), tree)
            assert aiw["windows_process_identity"](os.getpid())["created"]
            # Disposable directory has no verified AIW supervisor. No adoption.
            assert aiw["verified_windows_supervisor_pid"](speedy) is None
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "server.py"
            script.write_text("# synthetic")
            host = root / "native-host.json"
            host.write_text(json.dumps({"services":{"strata":{
                "executable":sys.executable, "working_directory":str(root),
                "arguments":[str(script)], "integrity_files":[str(script)]}}}))
            subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File",
                            str(aiw_root / "tools/aiw-native-integrity.ps1"), "-Config", str(host),
                            "-Service", "strata", "-Approve"], check=True)
            verify_rollback_host(aiw_root, host)
    print("[PASS] Versioned Speedy inputs and applicable host identity contract.")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
