import shutil
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from _sqlite_test_support import sqlite_temp_directory
from s06_history_review import ROOT, build, digest, readonly
from test_s04_provenance import SCHEMA, MetricsDatabase, fixture


class HistoryReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(sqlite_temp_directory())).resolve()
        self.old = self.tmp / "legacy"
        self.legacy = self.old / "instances/Speedy_Win/data/metrics.db"
        self.legacy.parent.mkdir(parents=True)
        fixture(self.legacy, 8)
        self.services = self.tmp / "Services"
        self.stage = self.services / "instances/Speedy_S03_Stage/data/metrics.db"
        self.stage.parent.mkdir(parents=True)
        fixture(self.stage, 9)
        with closing(sqlite3.connect(self.stage)) as db, db:
            for table in (
                "execution_runs",
                "serve_model_instances",
                "metrics_serve",
                "metrics_lifecycle",
                "metrics_bench",
                "metrics_eval",
                "metrics_proxy_requests",
            ):
                db.execute(f"UPDATE {table} SET run_id='stage-run'")
            db.execute("UPDATE metrics_proxy_requests SET client_id='strata-client'")

    def test_all_generations_ids_relationships_and_views(self):
        old_data = self.old / "data"
        old_data.mkdir()
        for name in ("metrics.db", "metrics_v2.db", "metrics_v3.db"):
            shutil.copyfile(ROOT / "data" / name, old_data / name)
        MetricsDatabase(self.stage, SCHEMA)
        with closing(sqlite3.connect(self.stage)) as db, db:
            db.execute("""INSERT INTO backend_sessions(session_id,machine_id,backend_kind,ownership,
                          dispatcher_platform,recorded_at) VALUES('s','machine','strata','attached','Windows','now')""")
            db.execute("""INSERT INTO backend_request_provenance(request_id,session_id,outcome)
                          VALUES(9,'s','complete')""")
            db.execute("""INSERT INTO backend_native_scrapes(id,session_id,collected_at,endpoint_path,outcome,
                          duration_ms) VALUES(1,'s','now','/metrics','ok',1)""")
            db.execute("""INSERT INTO backend_native_requests(endpoint,server_epoch,native_request_id,
                          first_scrape_id,output_tokens) VALUES('local',1,'native-id',1,42)""")
        previous = self.tmp / "previous.db"
        shutil.copyfile(self.stage, previous)
        paths = [self.legacy, self.stage, previous, *old_data.iterdir()]
        hashes = [digest(p) for p in paths]
        result = build(self.old, self.stage, self.services, previous_stage=previous)
        self.assertEqual(hashes, [digest(p) for p in paths])
        with closing(readonly(result)) as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("SELECT count(*) FROM history_review_sources").fetchone()[0], 6)
            self.assertEqual(
                dict(db.execute("SELECT history_source,client_id FROM v_history_review_proxy")),
                {"strata_stage": "strata-client", "legacy_instance": None},
            )
            self.assertEqual(
                db.execute("SELECT run_id,runtime_instance_id FROM metrics_serve ORDER BY id").fetchall(),
                [("stage-run", 4), ("old-run", 8)],
            )
            self.assertEqual(
                db.execute(
                    "SELECT p.run_id FROM backend_request_provenance q JOIN "
                    "metrics_proxy_requests p ON p.id=q.request_id"
                ).fetchall(),
                [("stage-run",)],
            )
            self.assertEqual(
                db.execute(
                    "SELECT history_source,output_tokens FROM v_history_review_inference "
                    "WHERE observation='native history' ORDER BY history_source"
                ).fetchall(),
                [("previous_stage", 42), ("strata_stage", 42)],
            )
            for n, label in (
                ("metrics.db", "root_original"),
                ("metrics_v2.db", "root_v2"),
                ("metrics_v3.db", "root_v3"),
            ):
                with closing(readonly(old_data / n)) as source:
                    table = "benchmark_runs" if n == "metrics.db" else "metrics_bench"
                    expected = source.execute(f"SELECT count(*) FROM {table}").fetchone()
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM v_history_review_bench WHERE history_source=?", (label,)
                    ).fetchone(),
                    expected,
                )
        second = build(self.old, self.stage, self.services)
        self.assertNotEqual(second, result)
        self.assertTrue(result.is_file())

    def test_shared_run_refuses_publication_and_leaves_sources_intact(self):
        with closing(sqlite3.connect(self.legacy)) as db, db:
            db.execute("UPDATE execution_runs SET run_id='stage-run'")
        hashes = list(map(digest, [self.legacy, self.stage]))
        with self.assertRaises(sqlite3.IntegrityError):
            build(self.old, self.stage, self.services)
        self.assertEqual(list(self.services.glob("instances/S06*/data/metrics.db")), [])
        self.assertEqual(hashes, list(map(digest, [self.legacy, self.stage])))

    def test_existing_legacy_orphan_stays_dangling_or_fails_on_accidental_join(self):
        with closing(sqlite3.connect(self.legacy)) as db, db:
            db.execute("UPDATE metrics_serve SET runtime_instance_id=999")
        result = build(self.old, self.stage, self.services)
        with closing(readonly(result)) as db:
            self.assertEqual(len(db.execute("PRAGMA foreign_key_check").fetchall()), 1)
        with closing(sqlite3.connect(self.stage)) as db, db:
            db.execute("UPDATE metrics_proxy_requests SET run_id='old-run'")
        with self.assertRaisesRegex(ValueError, "foreign-key violation"):
            build(self.old, self.stage, self.services)

    def test_unmapped_legacy_rows_and_nonignored_git_destination_refused(self):
        with closing(sqlite3.connect(self.legacy)) as db, db:
            db.executescript("CREATE TABLE unexpected(id); INSERT INTO unexpected VALUES(1)")
        with self.assertRaisesRegex(ValueError, "additional populated"):
            build(self.old, self.stage, self.services)
        subprocess.run(["git", "init", "-q", str(self.services)], check=True)
        with self.assertRaises(subprocess.CalledProcessError):
            build(self.old, self.stage, self.services)
