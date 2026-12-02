"""Offline Speedy instance migration: preserve old metrics, refuse overwrite."""
import os
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from stage_legacy_instance import stage  # noqa: E402


class StageInstanceTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.root = Path(self.workspace.name)
        self.source = self.root / "legacy" / "instances" / "Speedy_Win"
        self.destination = self.root / "review"
        for folder in ("engines", "profiles", "ensembles", "data"):
            (self.source / folder).mkdir(parents=True, exist_ok=True)
        (self.source / "instance.yaml").write_text(
            "machine_guid: preserved-machine-guid\n", encoding="utf-8")
        (self.source / "ensembles" / "3090.yaml").write_text(
            "models: []\n", encoding="utf-8")
        (self.source / "engines" / "cuda.yaml").write_text(
            "bin_dir: placeholder\n", encoding="utf-8")
        (self.source / "profiles" / "agent.yaml").write_text(
            "model: placeholder\n", encoding="utf-8")
        (self.destination / ".git").mkdir(parents=True)
        (self.destination / "src").mkdir()
        (self.destination / "src" / "dispatcher.py").touch()
        (self.destination / "instances").mkdir()
        self.legacy_db = self.source / "data" / "metrics.db"
        self.legacy = sqlite3.connect(self.legacy_db)
        self.legacy.execute("PRAGMA journal_mode=WAL")
        self.legacy.execute("PRAGMA user_version=9")
        self.legacy.execute("CREATE TABLE metrics_proxy_requests (id INTEGER PRIMARY KEY, client_id TEXT)")
        self.legacy.execute("INSERT INTO metrics_proxy_requests(client_id) VALUES('old-identity')")
        self.legacy.commit()

    def tearDown(self):
        self.legacy.close()
        self.workspace.cleanup()

    def test_dry_run_no_write_and_no_overwrite(self):
        path = stage(self.source, self.destination, "Speedy_Win", apply=False)
        self.assertFalse(path.exists())
        self.assertTrue(self.legacy_db.exists())
        stage(self.source, self.destination, "Speedy_Win", apply=True)
        self.assertEqual(
            (path / "instance.yaml").read_text().strip(),
            "machine_guid: preserved-machine-guid",
        )
        self.assertTrue((path / "ensembles" / "3090.yaml").exists())
        with closing(sqlite3.connect(path / "data" / "metrics.db")) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 9)
            self.assertEqual(db.execute(
                "SELECT client_id FROM metrics_proxy_requests").fetchone()[0], "old-identity")
        self.legacy.execute("INSERT INTO metrics_proxy_requests(client_id) VALUES('new-legacy-row')")
        self.legacy.commit()
        with closing(sqlite3.connect(path / "data" / "metrics.db")) as db:
            self.assertEqual(db.execute(
                "SELECT count(*) FROM metrics_proxy_requests").fetchone()[0], 1)
        with self.assertRaisesRegex(ValueError, "already exists"):
            stage(self.source, self.destination, "Speedy_Win", apply=True)

    def test_preserves_versioned_instance_git_repository(self):
        (self.source / ".gitignore").write_text("data/\n", encoding="utf-8")
        subprocess.run(["git", "init", "--quiet", str(self.source)], check=True)
        subprocess.run(["git", "-C", str(self.source), "add", "."], check=True)
        subprocess.run([
            "git", "-C", str(self.source),
            "-c", "user.name=CI Test", "-c", "user.email=test@example.invalid",
            "commit", "--quiet", "-m", "Synthetic old instance configuration",
        ], check=True)
        target = stage(self.source, self.destination, "Speedy_Win", apply=True)
        self.assertTrue((target / ".git").exists())
        def head(path):
            return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True)
        self.assertEqual(head(target), head(self.source))
        self.assertEqual((target / "instance.yaml").read_text(),
                         (self.source / "instance.yaml").read_text())
        self.assertTrue((target / "ensembles" / "3090.yaml").exists())
        with closing(sqlite3.connect(target / "data" / "metrics.db")) as db:
            self.assertEqual(
                db.execute("SELECT client_id FROM metrics_proxy_requests").fetchone()[0],
                "old-identity",
            )
        # Committed runtime data must not be cloned with configuration.
        subprocess.run(["git", "-C", str(self.source), "add", "-f", "data/metrics.db"],
                       check=True)
        subprocess.run([
            "git", "-C", str(self.source),
            "-c", "user.name=CI Test", "-c", "user.email=test@example.invalid",
            "commit", "--quiet", "-m", "Synthetic prohibited tracked data",
        ], check=True)
        with self.assertRaisesRegex(ValueError, "Tracked runtime data"):
            stage(self.source, self.destination, "tracked-data", apply=False)
        self.assertFalse((self.destination / "instances" / "tracked-data").exists())
        subprocess.run(["git", "-C", str(self.source), "rm", "--cached", "data/metrics.db"],
                       check=True, capture_output=True)
        subprocess.run([
            "git", "-C", str(self.source),
            "-c", "user.name=CI Test", "-c", "user.email=test@example.invalid",
            "commit", "--quiet", "-m", "Stop tracking synthetic runtime data",
        ], check=True)
        # Dirty versioned configuration must never be silently ignored.
        self.source.joinpath("ensembles", "3090.yaml").write_text("models: [dirty]\\n")
        with self.assertRaisesRegex(ValueError, "uncommitted"):
            stage(self.source, self.destination, "another-instance", apply=False)
        with self.assertRaisesRegex(ValueError, "uncommitted"):
            stage(self.source, self.destination, "another-instance", apply=True)
        self.assertFalse((self.destination / "instances" / "another-instance").exists())

    def test_preview_checks_destination_and_preserves_s03(self):
        s03 = self.destination / "instances" / "Speedy_S03_Stage" / "data"
        s03.mkdir(parents=True)
        sentinel = s03 / "metrics.db"
        sentinel.write_bytes(b"untouched S03 sentinel")
        self.assertEqual(stage(self.source, self.destination, "Speedy_Win", apply=False),
                         self.destination / "instances" / "Speedy_Win")
        self.assertEqual(list((self.destination / "instances").iterdir()), [s03.parent])
        with self.assertRaisesRegex(ValueError, "already exists"):
            stage(self.source, self.destination, "Speedy_S03_Stage", apply=False)
        stage(self.source, self.destination, "Speedy_Win", apply=True)
        self.assertEqual(sentinel.read_bytes(), b"untouched S03 sentinel")

    def test_linked_data_directory_rejected(self):
        real_data = self.source / "data"
        self.legacy.close()
        moved = self.root / "external-data"
        real_data.rename(moved)
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(real_data), str(moved)],
                           capture_output=True, check=True)
        else:
            real_data.symlink_to(moved, target_is_directory=True)
        try:
            with self.assertRaisesRegex(ValueError, "Linked path"):
                stage(self.source, self.destination, "Speedy_Win", apply=False)
            self.assertFalse((self.destination / "instances" / "Speedy_Win").exists())
        finally:
            if os.name == "nt":
                real_data.rmdir()
            else:
                real_data.unlink()

    def test_missing_destination_parent_rejected_in_preview(self):
        (self.destination / "instances").rmdir()
        with self.assertRaisesRegex(ValueError, "instances folder"):
            stage(self.source, self.destination, "Speedy_Win", apply=False)

    def test_missing_or_corrupt_source_rejected(self):
        broken = self.root / "corrupt" / "instances" / "broken"
        for folder in ("engines", "profiles", "ensembles", "data"):
            (broken / folder).mkdir(parents=True, exist_ok=True)
        (broken / "instance.yaml").write_text("machine_guid: none\n")
        (broken / "data" / "metrics.db").write_text("not sqlite")
        with self.assertRaises(sqlite3.DatabaseError):
            stage(broken, self.destination, "broken", apply=True)
        self.assertFalse((self.destination / "instances" / "broken").exists())


if __name__ == "__main__":
    unittest.main()
