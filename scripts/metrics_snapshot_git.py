"""Optional single-commit Git archive of an allowlisted, portable SQL projection."""
import hashlib
import math
import os
import subprocess
import time
import tempfile
from pathlib import Path

# Only these literal table/column names and numeric values may enter the export.
TABLES = ("execution_runs", "metrics_proxy_requests", "metrics_serve", "metrics_bench",
          "metrics_eval", "backend_native_requests", "backend_metric_samples")
COLUMNS = ("prompt_tokens", "completion_tokens", "duration", "ttft", "status_code")
MAX_SQL = 1024 * 1024
MAX_REPO = 2 * MAX_SQL


def numeric(value):
    if value is None:
        return "NULL"
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Non-numeric or non-finite value in the Git projection; use local backup")
    return str(value)


def projection(db, inventory):
    sql = bytearray()

    def line(statement):
        sql.extend(statement.encode("ascii") + b"\n")
        if len(sql) > MAX_SQL:
            raise ValueError("Sanitized SQL exceeds the 1 MiB Git limit; keep the local archive")

    line("BEGIN;")
    line("CREATE TABLE source_schema(version INTEGER);")
    line(f"INSERT INTO source_schema VALUES({numeric(inventory['schema_version'])});")
    line("CREATE TABLE table_counts(name TEXT PRIMARY KEY, rows INTEGER);")
    for table in TABLES:
        if table in inventory["table_rows"]:
            count = numeric(inventory["table_rows"][table])
            line(f"INSERT INTO table_counts VALUES('{table}',{count});")
    line("CREATE TABLE request_metrics(prompt_tokens INTEGER, completion_tokens INTEGER,"
         " duration REAL, ttft REAL, status_code INTEGER);")
    if "metrics_proxy_requests" in inventory["table_rows"]:
        columns = {r[1] for r in db.execute("PRAGMA table_info(metrics_proxy_requests)")}
        selected = ", ".join(c if c in columns else "NULL" for c in COLUMNS)
        for row in db.execute(f"SELECT {selected} FROM metrics_proxy_requests ORDER BY rowid"):
            values = ",".join(numeric(v) for v in row)
            line(f"INSERT INTO request_metrics VALUES({values});")
    line("COMMIT;")
    return bytes(sql)


def git_snapshot(db, inventory, destination, approval):
    sql = projection(db, inventory)
    sha = hashlib.sha256(sql).hexdigest()
    report = {"destination": str(destination), "file": "snapshot.sql", "bytes": len(sql),
              "sha256": sha, "max_sql_bytes": MAX_SQL, "max_repository_bytes": MAX_REPO,
              "max_commits": 1}
    if destination.exists():
        raise ValueError("Git destination must be new; existing history is never changed")
    if approval is None:
        return {**report, "mode": "preview", "sql": sql.decode("ascii")}
    if approval != sha:
        raise ValueError("Approval SHA-256 does not match the sanitized SQL")
    # Isolate Git from caller repo, hooks, templates, global identity and remotes.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ATTR_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")

    stage = Path(tempfile.mkdtemp(prefix=".s06-git-", dir=destination.parent))

    def git(*args, data=None):
        return subprocess.run(["git", "-C", str(stage), *args], env=env,
                              input=data, capture_output=True, check=True, timeout=30).stdout

    git("init", "--quiet", "--bare", "--initial-branch=main", "--template=")
    # No worktree, staging of unrelated files, remote or inherited commit ancestry.
    commands = (b"blob\nmark :1\ndata " + str(len(sql)).encode() + b"\n" + sql +
                b"\ncommit refs/heads/main\ncommitter Dispatcher Snapshot <snapshot@localhost> " +
                str(int(time.time())).encode() + b" +0000\ndata 16\nMetrics snapshot\n"
                b"M 100644 :1 snapshot.sql\n\ndone\n")
    git("fast-import", "--quiet", data=commands)
    if git("show", "HEAD:snapshot.sql") != sql:
        raise ValueError("Git snapshot readback failed")
    size = sum(p.stat().st_size for p in stage.rglob("*") if p.is_file())
    if size > MAX_REPO:
        raise ValueError("Git repository exceeds the publication limit")
    commit = git("rev-parse", "HEAD").decode().strip()
    # Only a fully verified repository becomes visible at the chosen destination.
    if os.name == "nt":
        os.rename(stage, destination)
    else:
        destination.mkdir(mode=0o700)  # exclusively reserve our own empty directory
        os.replace(stage, destination)
    return {**report, "mode": "committed locally", "repository_bytes": size, "commit": commit}
