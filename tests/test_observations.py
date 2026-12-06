"""Regression tests for the offline database and export contracts."""
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from local_report import export_json
from models.AppDetails import AppDetails, Source


class ObservationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "fixture.db"

    def write(self, value, day, *, source=Source.MYKET, kind="exact"):
        AppDetails(
            name="Synthetic fixture", package_name="test.synthetic.app", source=source,
            installation_count=value, download_kind=kind,
            observed_at=datetime(2026, 1, day, tzinfo=timezone.utc),
        ).save_to_db(str(self.database))

    def observe(self, source="myket"):
        with closing(sqlite3.connect(self.database)) as conn:
            return conn.execute(
                """SELECT installation_count, field_state_json FROM app_details
                JOIN app_observation_meta USING (package_name, source) WHERE source=?""",
                (source,),
            ).fetchone()

    def test_missing_and_stale_observations_and_valid_zero(self):
        self.write(100, 2, kind="lower_bound")
        baseline = self.observe()
        self.write(None, 3, kind="invalid")
        self.assertEqual(self.observe()[0], baseline[0])
        self.assertEqual(json.loads(self.observe()[1])["installation_count"],
                         json.loads(baseline[1])["installation_count"])
        self.write(50, 1)
        self.assertEqual(self.observe()[0], 100)
        self.write(0, 4)
        self.assertEqual(self.observe()[0], 0)
        self.assertEqual(json.loads(self.observe()[1])["installation_count"]["kind"], "exact")
        self.write(25, 4, source=Source.BAZAR)
        self.assertEqual(self.observe("bazar")[0], 25)
        self.assertEqual(self.observe()[0], 0)

    def test_atomic_rollback_and_sqlite_backup(self):
        self.write(100, 1)
        original = self.observe()
        backup = self.database.with_name("backup.db")
        with closing(sqlite3.connect(self.database)) as conn, closing(sqlite3.connect(backup)) as target:
            conn.backup(target)
            self.assertEqual(target.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            conn.execute("""CREATE TRIGGER reject_meta BEFORE UPDATE ON app_observation_meta
                BEGIN SELECT RAISE(ABORT, 'fixture failure'); END""")
            conn.commit()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "fixture failure"):
            self.write(150, 2)
        self.assertEqual(self.observe(), original)
        with closing(sqlite3.connect(backup)) as conn:
            self.assertEqual(conn.execute("SELECT installation_count FROM app_details").fetchone()[0], 100)

    def test_versioned_export_keeps_quality_and_omits_contact_columns(self):
        self.write(100, 1, kind="approximate")
        output = self.database.with_suffix(".json")
        self.assertEqual(export_json(self.database, output), 1)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)
        record = data["records"][0]
        self.assertEqual(record["download_kind"], "approximate")
        self.assertEqual(record["installation_count"], 100)
        self.assertNotIn("author_email", record)
