"""Local per-instance metrics recovery. Commands print one JSON result on success."""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
from uuid import uuid4
from zipfile import BadZipFile, ZIP_STORED, ZipFile

from fs_cleanup import remove_empty_owned
from s00_provenance import _git_head
from stage_legacy_instance import online_copy, require_unlinked

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STORE = Path.home() / "Llama_Dispatcher-backups"
FORMAT = "llama-dispatcher.sqlite-backup.v1"
PACKAGE = re.compile(r"\d{8}T\d{12}Z-[0-9a-f]{32}\.zip")
MEMBERS = {"metrics.db", "manifest.json"}


def ordinary(path):
    path = Path(path).expanduser().absolute()
    if ".." in path.parts:
        raise ValueError(f"Use a path without '..': {path}")
    require_unlinked(path)
    return path


def private_location(path):
    path = ordinary(path)
    for parent in (path, *path.parents):
        if ((parent / ".git").exists() or parent.name.lower() == ".git"
                or ((parent / "HEAD").is_file() and (parent / "objects").is_dir())):
            raise ValueError(f"Choose a private location outside a Git checkout: {path}")
    return path


def database_path(instance, database):
    if not re.fullmatch(r"[\w.-]+\.db", database):
        raise ValueError("Expected a .db basename in the instance data directory")
    folder = Path(instance).expanduser()
    if len(folder.parts) == 1 and not folder.is_absolute():
        folder = ROOT / "instances" / folder
    return ordinary(folder / "data" / database)


def bucket(store, source):
    # Distinct streams even for a historical and a staged copy with identical names/GUIDs.
    key = hashlib.sha256(os.fsencode(os.path.normcase(str(source)))).hexdigest()[:20]
    return private_location(Path(store) / (source.parent.parent.name + "-" + key))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def scratch(parent):
    directory = Path(tempfile.mkdtemp(dir=parent, prefix=".s06-"))
    try:
        yield directory
    finally:
        # Only these files can be created by this operation. Preserve unknown entries.
        for name in ("metrics.db", "metrics.db-journal", "metrics.db-wal", "metrics.db-shm",
                     "archive.zip", "drill.db"):
            item = directory / name
            require_unlinked(item)
            item.unlink(missing_ok=True)
        remove_empty_owned(directory)


def publish_file(staged, destination):
    # Atomic create, including when another process wins the name.
    with staged.open("rb+") as stream:
        os.fsync(stream.fileno())
    if os.name == "nt":
        os.rename(staged, destination)
    else:
        os.link(staged, destination)
        fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def inspect_image(image):
    # Only used on a closed standalone copy under our control. Never immutable on live WAL.
    with closing(sqlite3.connect(image.as_uri() + "?immutable=1", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Snapshot failed SQLite integrity_check")
        tables = db.execute("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name")
        counts = {}
        for (table,) in tables:
            identifier = '"' + table.replace('"', '""') + '"'
            counts[table] = db.execute(f"SELECT count(*) FROM {identifier}").fetchone()[0]
        if "execution_runs" not in counts:
            raise ValueError("Expected a Dispatcher execution_runs table")
        first, last = db.execute(
            "SELECT min(datetime(timestamp)), max(datetime(timestamp)) FROM execution_runs"
        ).fetchone()
        return {"schema_version": db.execute("PRAGMA user_version").fetchone()[0],
                "table_rows": counts, "run_range_utc": [first, last]}


def unpack_checked(archive, image):
    with ZipFile(ordinary(archive)) as package:
        if len(package.infolist()) != 2 or set(package.namelist()) != MEMBERS:
            raise ValueError("Unexpected backup members")
        if any(entry.compress_type != ZIP_STORED for entry in package.infolist()):
            raise ValueError("Unsupported compression in backup")
        if package.getinfo("manifest.json").file_size > 1024 * 1024:
            raise ValueError("Oversized backup manifest")
        manifest = json.loads(package.read("manifest.json"))
        required = {"source", "instance", "created_utc", "archive", "sha256", "inventory",
                    "backup_tool_version", "backup_tool_commit", "instance_commit",
                    "concurrent_db_commit_observed"}
        if (not isinstance(manifest, dict) or manifest.get("format") != FORMAT
                or not required <= manifest.keys()
                or not all(isinstance(manifest[k], str) and manifest[k]
                           for k in ("source", "instance", "created_utc", "archive"))
                or not PACKAGE.fullmatch(manifest["archive"])
                or manifest.get("bytes") != package.getinfo("metrics.db").file_size):
            raise ValueError("Invalid backup manifest or database size")
        with package.open("metrics.db") as source, image.open("xb") as target:
            shutil.copyfileobj(source, target, 1024 * 1024)
    if digest(image) != manifest.get("sha256"):
        raise ValueError("Restored database SHA-256 mismatch")
    if inspect_image(image) != manifest.get("inventory"):
        raise ValueError("Restored database schema, row counts or run range mismatch")
    return manifest


def create(source, store, *, timeout=120):
    if timeout <= 0:
        raise ValueError("Copy timeout must be positive")
    if not source.is_file():
        raise ValueError(f"Missing source database: {source}")
    folder = bucket(store, source)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with scratch(folder) as stage:
        image = stage / "metrics.db"
        changed = online_copy(source, image, deadline_seconds=timeout)
        # Convert the offline image to a self-contained rollback-journal DB.
        with closing(sqlite3.connect(image)) as db:
            if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise ValueError("Could not finalize standalone database")
        now = datetime.now(timezone.utc)
        name = now.strftime("%Y%m%dT%H%M%S%fZ-") + uuid4().hex + ".zip"
        instance = source.parent.parent
        manifest = {
            "format": FORMAT, "archive": name, "created_utc": now.isoformat(),
            "instance": instance.name, "source": str(source),
            "instance_commit": _git_head(instance) if (instance / ".git").exists() else None,
            "backup_tool_commit": _git_head(ROOT),
            "backup_tool_version": tomllib.loads((ROOT / "pyproject.toml").read_text(
                encoding="utf-8"))["project"]["version"],
            "concurrent_db_commit_observed": changed,
            "bytes": image.stat().st_size, "sha256": digest(image),
            "inventory": inspect_image(image),
        }
        packed = stage / "archive.zip"
        with ZipFile(packed, "x", compression=ZIP_STORED) as package:
            package.write(image, "metrics.db")
            package.writestr("manifest.json", json.dumps(manifest, indent=2))
        image.unlink()
        unpack_checked(packed, stage / "drill.db")
        os.chmod(packed, 0o600)
        target = folder / name
        publish_file(packed, target)
    return {"archive": str(target), "restore_drill": "PASS", **{
        k: manifest[k] for k in ("bytes", "sha256", "inventory", "concurrent_db_commit_observed")}}


def verify(archive):
    with scratch(None) as stage:
        return unpack_checked(archive, stage / "drill.db")


def restore(archive, destination):
    destination = private_location(destination)
    # A new directory excludes stale -wal/-shm/-journal files and running instances.
    destination.mkdir(mode=0o700)
    try:
        with scratch(destination) as stage:
            image = stage / "metrics.db"
            manifest = unpack_checked(archive, image)
            os.chmod(image, 0o600)
            publish_file(image, destination / "metrics.db")
    except BaseException:
        if not any(destination.iterdir()):
            remove_empty_owned(destination)
        raise
    return {"restored": str(destination / "metrics.db"), "sha256": manifest["sha256"],
            "inventory": manifest["inventory"]}


def prune(source, store, keep, apply):
    if keep < 1:
        raise ValueError("Retention must keep at least one verified snapshot")
    folder = bucket(store, source)
    entries = folder.iterdir() if folder.exists() else ()
    archives = sorted((p for p in entries if PACKAGE.fullmatch(p.name)), reverse=True)
    candidates = archives[keep:]
    # Verify the survivors AND deletion candidates before the first unlink.
    for path in archives:
        manifest = verify(path)
        if (manifest.get("archive") != path.name
                or os.path.normcase(manifest.get("source", "")) != os.path.normcase(str(source))):
            raise ValueError(f"Foreign or renamed backup in retention set: {path.name}")
    if apply:
        for path in candidates:
            ordinary(path).unlink(missing_ok=True)
    return {"mode": "applied" if apply else "dry-run", "keep": keep,
            "retained": [p.name for p in archives[:keep]], "prune": [p.name for p in candidates]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for action in ("create", "prune"):
        cmd = commands.add_parser(action)
        cmd.add_argument("--instance", required=True, help="instance name or absolute instance directory")
        cmd.add_argument("--database", default="metrics.db", help="basename in instance/data")
        cmd.add_argument("--store", type=Path, default=DEFAULT_STORE)
        if action == "create":
            cmd.add_argument("--timeout", type=int, default=120, help="online copy deadline in seconds")
        if action == "prune":
            cmd.add_argument("--keep", type=int, default=7)
            cmd.add_argument("--apply", action="store_true")
    for action in ("verify", "restore", "git-snapshot"):
        cmd = commands.add_parser(action)
        cmd.add_argument("archive", type=Path)
        if action != "verify":
            cmd.add_argument("--to", type=Path, required=True, help="new directory outside Git")
        if action == "git-snapshot":
            cmd.add_argument("--approve-sha256", help="authorize the exact aggregate SQL shown in preview")
    args = parser.parse_args()
    if args.command in ("create", "prune"):
        source = database_path(args.instance, args.database)
        if args.command == "create":
            return create(source, args.store, timeout=args.timeout)
        return prune(source, args.store, args.keep, args.apply)
    if args.command == "verify":
        return verify(args.archive)
    if args.command == "restore":
        return restore(args.archive, args.to)
    from metrics_snapshot_git import git_snapshot
    with scratch(None) as stage:
        image = stage / "drill.db"
        inventory = unpack_checked(args.archive, image)["inventory"]
        with closing(sqlite3.connect(image.as_uri() + "?immutable=1", uri=True)) as db:
            return git_snapshot(db, inventory, private_location(args.to), args.approve_sha256)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), indent=2))
    except (OSError, ValueError, sqlite3.Error, BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit(f"[FAIL] {exc}")
