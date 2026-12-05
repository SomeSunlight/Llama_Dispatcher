"""S06 recovery, active writers, failure boundaries and optional Git archive."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import errno
import json
import shutil
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from _sqlite_test_support import sqlite_temp_directory
from test_s04_provenance import fixture, MetricsDatabase, SCHEMA, verify_history
import metrics_backup as backup
from metrics_snapshot_git import git_snapshot


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(sqlite_temp_directory())).resolve()
        self.source = self.root / "Speedy_Win" / "data" / "metrics.db"
        self.source.parent.mkdir(parents=True)
        fixture(self.source, 8)
        self.store = self.root / "backups"

    def create(self):
        return Path(backup.create(self.source, self.store)["archive"])

    def test_legacy_and_current_round_trip(self):
        for version in (8, 12):
            if version == 12:
                MetricsDatabase(self.source, SCHEMA)
            initial = backup.digest(self.source)
            archive = self.create()
            manifest = backup.verify(archive)
            self.assertEqual(manifest["inventory"]["schema_version"], version)
            self.assertEqual(manifest["source"], str(self.source))
            self.assertRegex(manifest["backup_tool_commit"], r"^[0-9a-f]{40}$")
            result = backup.restore(archive, self.root / str(version))
            with closing(sqlite3.connect(self.source)) as before, closing(sqlite3.connect(result["restored"])) as after:
                verify_history(before, after)
                self.assertEqual(after.execute("SELECT count(*) FROM v_proxy_request_summary").fetchone(), (1,))
            self.assertEqual(backup.digest(self.source), initial)
            with ZipFile(archive) as packed:
                self.assertEqual(set(packed.namelist()), {"metrics.db", "manifest.json"})

    def test_wal_writers_commit_during_pinned_backup(self):
        with closing(sqlite3.connect(self.source)) as live:
            live.execute("PRAGMA journal_mode=WAL")
            live.execute("PRAGMA wal_autocheckpoint=0")
            live.execute("CREATE TABLE batches(id INTEGER PRIMARY KEY, payload BLOB)")
            live.execute("CREATE TABLE receipts(id INTEGER PRIMARY KEY)")
            live.execute("INSERT INTO batches VALUES(0, zeroblob(2000000))")
            live.execute("INSERT INTO receipts VALUES(0)")
            live.commit()
            # Synchronize two independent writers with the first actual backup step.
            copying, committed = threading.Event(), threading.Event()
            original = sqlite3.connect

            class ObservedConnection(sqlite3.Connection):
                def backup(self, target, *, pages, progress, sleep):
                    def checkpoint(status, remaining, total):
                        if remaining and not copying.is_set():
                            copying.set()
                            if not committed.wait(10):
                                raise AssertionError("writers blocked by backup")
                        progress(status, remaining, total)
                    return super().backup(target, pages=pages, progress=checkpoint, sleep=sleep)

            def writer(key):
                if not copying.wait(10):
                    raise AssertionError("backup did not step")
                with closing(original(self.source)) as db, db:
                    db.execute("INSERT INTO batches VALUES(?, zeroblob(10))", (key,))
                    db.execute("INSERT INTO receipts VALUES(?)", (key,))

            def writers():
                with ThreadPoolExecutor(2) as pool:
                    list(pool.map(writer, (1, 2)))
                committed.set()

            def connect(*args, **kwargs):
                return original(*args, **kwargs, factory=ObservedConnection)

            with ThreadPoolExecutor(1) as pool, patch.object(sqlite3, "connect", connect):
                future = pool.submit(writers)
                archive = self.create()
                future.result()
            restored = backup.restore(archive, self.root / "restore")
            self.assertTrue(backup.verify(archive)["concurrent_db_commit_observed"])
            with closing(original(restored["restored"])) as db:
                self.assertEqual(db.execute("SELECT id FROM batches").fetchall(), [(0,)])
                self.assertEqual(db.execute("SELECT id FROM receipts").fetchall(), [(0,)])
            self.assertEqual(live.execute("SELECT count(*) FROM batches").fetchone(), (3,))

    def test_restore_refuses_existing_directory_or_orphan_sidecars(self):
        archive = self.create()
        for directory in (self.source.parent, self.root / "orphan"):
            directory.mkdir(exist_ok=True)
            sidecar = directory / "metrics.db-wal"
            sidecar.write_bytes(b"sentinel")
            with self.assertRaises(FileExistsError):
                backup.restore(archive, directory)
            self.assertEqual(sidecar.read_bytes(), b"sentinel")
            sidecar.unlink()

    def test_failed_archive_check_or_disk_full_leaves_no_publication(self):
        for error in (OSError(errno.ENOSPC, "disk full"), ValueError("drill failed")):
            with patch.object(backup, "unpack_checked", side_effect=error):
                with self.assertRaises(type(error)):
                    self.create()
            bucket = backup.bucket(self.store, self.source)
            self.assertEqual(list(bucket.iterdir()), [])
        with self.assertRaises(TimeoutError):
            backup.online_copy(self.source, self.root / "timeout.db", deadline_seconds=-1)

    def test_corruption_stops_restore_and_retention_before_deletion(self):
        old = self.create()
        new = self.create()
        with ZipFile(new) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            db = archive.read("metrics.db")
        for attribute in ("sha256", "inventory"):
            with ZipFile(new, "w") as archive:
                archive.writestr("manifest.json", json.dumps({**manifest, attribute: None}))
                archive.writestr("metrics.db", db)
            with self.assertRaises(ValueError):
                backup.prune(self.source, self.store, 1, True)
            with self.assertRaises(ValueError):
                backup.restore(new, self.root / "failed")
            self.assertTrue(old.exists())
            self.assertFalse((self.root / "failed").exists())

    def test_prune_is_scoped_preview_and_explicit_idempotent_apply(self):
        other = self.root / "copy" / "Speedy_Win" / "data" / "metrics.db"
        other.parent.mkdir(parents=True)
        fixture(other, 8)
        separate = Path(backup.create(other, self.store)["archive"])
        old, recent = self.create(), self.create()
        unknown = old.parent / "mine.zip"
        unknown.write_bytes(b"unknown")
        self.assertEqual(backup.prune(self.source, self.store, 1, False)["prune"], [old.name])
        self.assertTrue(old.exists())
        with self.assertRaises(ValueError):
            backup.prune(self.source, self.store, 0, True)
        backup.prune(self.source, self.store, 1, True)
        self.assertFalse(old.exists())
        self.assertEqual(backup.prune(self.source, self.store, 1, True)["prune"], [])
        self.assertTrue(recent.exists() and separate.exists() and unknown.exists())

    def test_missing_db_linked_paths_and_checkout_refused(self):
        missing = self.source.with_name("missing.db")
        with self.assertRaises(ValueError):
            backup.create(missing, self.store)
        self.assertFalse(missing.exists())
        archive = self.create()
        (self.root / ".git").mkdir()
        with self.assertRaises(ValueError):
            backup.restore(archive, self.root / "inside")
        (self.root / ".git").rmdir()
        link = self.root / "linked"
        try:
            link.symlink_to(self.source.parent, target_is_directory=True)
        except OSError:
            self.skipTest("host cannot create symlinks")
        with self.assertRaises(ValueError):
            backup.database_path(str(link), "metrics.db")
        with self.assertRaises(ValueError):
            backup.prune(self.source, link, 1, True)

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell"), "requires PowerShell")
    def test_speedy_powershell_entry_point(self):
        MetricsDatabase(self.source, SCHEMA)
        shell = shutil.which("pwsh") or shutil.which("powershell")
        result = subprocess.run(
            [shell, "-NoProfile", "-NonInteractive", "-File", str(backup.ROOT / "scripts/s06_speedy_review.ps1"),
             "-InstancePath", str(self.source.parent.parent), "-BackupRoot", str(self.root / "private store")],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[PASS] S06 restore", result.stdout)
        self.assertEqual(len(list(self.root.glob("private store/restore-*/metrics.db"))), 1)

    def test_git_projection_preview_consent_privacy_size_and_clone(self):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("UPDATE metrics_proxy_requests SET injected_params=?, prompt_tokens=42",
                       ("SECRET-PROMPT-AND-KEY",))
        archive = self.create()
        destination = self.root / "sanitized.git"
        cmd = [sys.executable, str(backup.ROOT / "scripts/metrics_backup.py"), "git-snapshot",
               str(archive), "--to", str(destination)]

        def run(*extra):
            return subprocess.run([*cmd, *extra], capture_output=True, text=True)

        preview = json.loads(run().stdout)
        self.assertFalse(destination.exists())
        self.assertNotEqual(run("--approve-sha256", "wrong").returncode, 0)
        self.assertFalse(destination.exists())
        result = json.loads(run("--approve-sha256", preview["sha256"]).stdout)
        self.assertLessEqual(result["repository_bytes"], result["max_repository_bytes"])
        self.assertNotEqual(run("--approve-sha256", preview["sha256"]).returncode, 0)
        clone = self.root / "clone"
        subprocess.run(["git", "clone", "-q", str(destination), str(clone)], check=True)
        sql = (clone / "snapshot.sql").read_text()
        self.assertEqual(sql, preview["sql"])
        for secret in ("SECRET-PROMPT-AND-KEY", "Speedy_Win", "old-model", "old-machine"):
            self.assertNotIn(secret, sql)
        with closing(sqlite3.connect(":memory:")) as restored:
            restored.executescript(sql)
            self.assertEqual(restored.execute("SELECT prompt_tokens FROM request_metrics").fetchone(), (42,))
        with closing(sqlite3.connect(self.source)) as db:
            inv = backup.verify(archive)["inventory"]
            db.execute("UPDATE metrics_proxy_requests SET prompt_tokens='SECRET'")
            with self.assertRaisesRegex(ValueError, "Non-numeric"):
                git_snapshot(db, inv, self.root / "bad", None)
            db.rollback()
            with patch("metrics_snapshot_git.MAX_SQL", 16), self.assertRaisesRegex(ValueError, "limit"):
                git_snapshot(db, inv, self.root / "large", None)


if __name__ == "__main__":
    unittest.main()
