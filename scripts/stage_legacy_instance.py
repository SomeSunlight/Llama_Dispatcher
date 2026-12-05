#!/usr/bin/env python3
"""Stage one existing Dispatcher instance in a NEW Git checkout, without overwrites.

Copies authored instance.yaml/engines/profiles/ensembles and a SQLite online
backup of historical metrics.db. Never copies code checkout, WAL/SHM or
current S03 Stage metrics. No running process is started, stopped or adopted.
Dry run by default; --apply requires explicit operator action.
"""
from __future__ import annotations
from contextlib import closing
import argparse
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time


def is_linked(path: Path) -> bool:
    """Refuse symlinks and Windows reparse points (including junctions)."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def require_unlinked(path: Path) -> None:
    for part in (path, *path.parents):
        if is_linked(part):
            raise ValueError("Linked path refused: " + str(part))


def source_git_head(source: Path) -> str | None:
    git_dir = source / ".git"
    require_unlinked(git_dir)
    if not git_dir.exists():
        return None
    if not git_dir.is_dir():
        raise ValueError("Source must be an independent instance Git repository.")
    command = ["git", "--no-optional-locks", "-C", str(source)]
    clean = subprocess.run(
        command + ["status", "--porcelain", "--untracked-files=all"],
        capture_output=True, text=True, check=True,
    )
    if clean.stdout.strip():
        raise ValueError("Source instance Git repository has uncommitted changes; review them first.")
    index = subprocess.run(
        command + ["ls-files", "--stage", "-z"],
        capture_output=True, text=True, check=True,
    )
    for entry in index.stdout.split("\0"):
        if not entry:
            continue
        metadata, name = entry.split("\t", 1)
        mode = metadata.split()[0]
        if mode not in ("100644", "100755") or name.casefold().startswith("data/"):
            raise ValueError("Tracked runtime data, link or submodule refused: " + name)
    return subprocess.run(
        command + ["rev-parse", "HEAD"], capture_output=True, text=True, check=True,
    ).stdout.strip()


def verify_database(path: Path) -> int:
    require_unlinked(path)
    if not path.is_file():
        raise ValueError("Missing or linked historical SQLite database.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Legacy metrics database failed SQLite integrity check.")
        return int(db.execute("PRAGMA user_version").fetchone()[0])


def online_copy(origin: Path, destination: Path, *, deadline_seconds=120) -> bool:
    """Copy committed pages, release the source before any offline validation."""
    for suffix in ("", "-wal", "-shm", "-journal"):
        require_unlinked(Path(str(origin) + suffix))
    deadline = time.monotonic() + deadline_seconds if deadline_seconds is not None else None

    def progress(status, remaining, total):
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError("SQLite backup timed out; retry when disk/writers are less busy.")

    with closing(sqlite3.connect(origin.as_uri() + "?mode=ro", uri=True, timeout=1)) as source:
        before = source.execute("PRAGMA data_version").fetchone()
        # Pin a WAL reader during the copy so continuous commits cannot starve it.
        # In rollback mode let SQLite release the read lock between page batches.
        if source.execute("PRAGMA journal_mode").fetchone()[0] == "wal":
            source.execute("BEGIN")
            source.execute("SELECT count(*) FROM sqlite_schema").fetchone()
        with closing(sqlite3.connect(destination)) as target:
            source.backup(target, pages=128, progress=progress, sleep=0.05)
        source.rollback()
        return source.execute("PRAGMA data_version").fetchone() != before


def backup_database(origin: Path, destination: Path) -> None:
    online_copy(origin, destination, deadline_seconds=None)
    verify_database(destination)


def stage(source: Path, checkout: Path, dest_name: str, *, apply: bool) -> Path:
    if not dest_name or not all(c.isalnum() or c in "_-" for c in dest_name):
        raise ValueError("Invalid destination instance name.")
    source, checkout = source.absolute(), checkout.absolute()
    require_unlinked(source)
    require_unlinked(checkout)
    if not source.is_dir():
        raise ValueError("Missing or linked source instance.")
    if not (checkout / ".git").exists() or not (checkout / "src" / "dispatcher.py").is_file():
        raise ValueError("Destination must be a Llama_Dispatcher Git checkout.")
    target = checkout / "instances" / dest_name
    parent = target.parent
    require_unlinked(parent)
    if not parent.is_dir():
        raise ValueError("Destination instances folder must already exist.")
    if source == target or source in target.parents:
        raise ValueError("Destination must not be inside the historical instance.")
    if target.exists() or is_linked(target):
        raise ValueError("Destination instance already exists; no overwrite.")
    if not (source / "instance.yaml").is_file() or is_linked(source / "instance.yaml"):
        raise ValueError("Source instance.yaml missing or linked.")
    config_dirs = ("engines", "profiles", "ensembles")
    for name in config_dirs:
        folder = source / name
        if not folder.is_dir() or is_linked(folder):
            raise ValueError("Missing or linked instance config folder: " + name)
        for item in folder.rglob("*"):
            if is_linked(item):
                raise ValueError("Linked instance configuration refused.")
    metrics = source / "data" / "metrics.db"
    head = source_git_head(source)
    version = verify_database(metrics)
    print("Historical instance:", source)
    print("New independent instance:", target)
    print("Historical metrics user_version:", version)
    print("No source database rows or S03 Stage files are modified; SQLite may use WAL bookkeeping.")
    if not apply:
        print("[PREVIEW] Nothing copied. Use --apply to stage the new instance.")
        return target
    temp = Path(tempfile.mkdtemp(prefix=".stage-legacy-", dir=parent))
    complete = False
    try:
        # Preserve the INSTANCE REPOSITORY's branch and Git metadata when the
        # source is independently versioned (e.g. Speedy_Win). Never clone the
        # legacy Dispatcher CODE checkout over a new runtime checkout.
        if head is not None:
            subprocess.run(
                ["git", "clone", "--quiet", "--no-hardlinks", "--local",
                 str(source), str(temp)],
                check=True, capture_output=True, text=True,
            )
            cloned_head = subprocess.run(
                ["git", "-C", str(temp), "rev-parse", "HEAD"],
                capture_output=True, text=True, check=True,
            ).stdout.strip()
            if cloned_head != head or source_git_head(source) != head:
                raise ValueError("Source Git HEAD changed during staging; retry after review.")
            previous_remote = subprocess.run(
                ["git", "-C", str(source), "remote", "get-url", "origin"],
                capture_output=True, text=True, check=False,
            )
            if previous_remote.returncode == 0 and previous_remote.stdout.strip():
                subprocess.run(
                    ["git", "-C", str(temp), "remote", "set-url", "origin",
                     previous_remote.stdout.strip()],
                    check=True, capture_output=True,
                )
        else:
            shutil.copy2(source / "instance.yaml", temp / "instance.yaml")
            for name in config_dirs:
                shutil.copytree(source / name, temp / name)
        require_unlinked(temp / "data")
        (temp / "data").mkdir(exist_ok=True)
        if (temp / "data" / "metrics.db").exists() or is_linked(temp / "data" / "metrics.db"):
            raise ValueError("Cloned instance unexpectedly contains a tracked metrics.db.")
        backup_database(metrics, temp / "data" / "metrics.db")
        require_unlinked(parent)
        if target.exists() or is_linked(target):
            raise ValueError("Destination appeared while copying; aborting.")
        if os.name == "nt":
            os.rename(temp, target)  # Windows refuses an existing destination
        else:
            # POSIX rename can replace an existing empty directory. Reserve
            # the name exclusively first; replace only our own reservation.
            target.mkdir()
            os.replace(temp, target)
        complete = True
    finally:
        if not complete:
            # Do not recursively delete a partially populated staging tree.
            # It may contain a useful snapshot or locked files on Windows.
            print("[INCOMPLETE] Review private staging directory:", temp, file=sys.stderr)
    print("[OK] Instance staged; original historical database preserved.")
    print("The program source code has NOT been copied or replaced.")
    print("If the source was an independent Git repo, its repository metadata was preserved.")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-instance", type=Path, required=True)
    parser.add_argument("--destination-checkout", type=Path, required=True)
    parser.add_argument("--destination-name", default=None,
                        help="Defaults to the source instance directory name")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    source = args.source_instance.expanduser()
    stage(source, args.destination_checkout.expanduser(),
          args.destination_name or source.name, apply=args.apply)


if __name__ == "__main__":
    try:
        main()
    except (OSError, sqlite3.DatabaseError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit("[XX] Legacy instance staging failed: " + str(error))
