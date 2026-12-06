import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from html_parser import parse_price_observation
from local_report import export_json
from models.AppDetails import AppDetails, OBSERVED_FIELDS

KEY = "test.synthetic.d1"
UTC = timezone.utc


class D1Observations(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "fixture.db"

    def write(self, day, **changes):
        stamp = day if isinstance(day, datetime) else datetime(2026, 1, day, tzinfo=UTC)
        AppDetails(package_name=KEY, observed_at=stamp, **changes).save_to_db(str(self.db))

    def snapshot(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.row_factory = sqlite3.Row
            row = dict(conn.execute("SELECT * FROM app_details").fetchone())
            meta = dict(conn.execute("SELECT * FROM app_observation_meta").fetchone())
            return row, meta, json.loads(meta["field_state_json"])

    def test_all_mutable_fields_and_stale_partial_observations(self):
        valid = dict.fromkeys(OBSERVED_FIELDS, 10)
        valid.update(name="Synthetic", author_name="Synthetic author", homepage_url="https://example.test/",
                     category="Demo", sub_category="Example", short_description="Synthetic",
                     long_description="Synthetic", version="2", tags=["sample"], average_score=4,
                     download_kind="approximate")
        self.write(4, **valid)
        before = self.snapshot()
        self.assertTrue(set(OBSERVED_FIELDS).issubset(before[2]))
        self.write(2, name="Stale", homepage_url="https://example.test/stale", tags=["old"], average_score=2)
        self.write(5, name="", homepage_url="javascript:fixture", average_score=6, author_email="synthetic@example.test")
        self.assertEqual(self.snapshot(), before)
        self.assertIsNone(before[0]["author_email"])
        self.assertEqual(before[2]["author_email"]["presence"], "disabled")
        self.write(6, tags=[], installation_count=0, download_kind="exact", removed_fields={"version"})
        row, _, fields = self.snapshot()
        self.assertEqual((row["tags"], row["installation_count"], row["version"]), ("", 0, None))
        self.assertEqual(fields["tags"]["presence"], "explicit-empty")
        self.assertEqual(fields["installation_count"]["presence"], "valid-zero")
        self.assertEqual(fields["installation_count"]["observed_at_utc"], "2026-01-06T00:00:00.000000+00:00")
        self.assertEqual(fields["installation_count"]["kind"], "exact")
        self.assertEqual(fields["version"]["presence"], "explicit-empty")

    def test_concurrent_writers_equal_instant_and_time_zone_order(self):
        self.write(1, name="First")
        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(self.write, day, name=f"Fixture {day}", tags=[str(day)]) for day in (3, 5)]
            for job in jobs:
                job.result()
        self.write(datetime(2026, 1, 5, 3, 30, tzinfo=timezone(timedelta(hours=3, minutes=30))), name="Equal")
        row, _, fields = self.snapshot()
        self.assertEqual((row["name"], row["tags"]), ("Fixture 5", "5"))
        self.assertEqual(fields["name"]["kind"], "exact")
        self.assertEqual(fields["name"]["observed_at_utc"], "2026-01-05T00:00:00.000000+00:00")

    def test_legacy_same_key_replace_invalidates_stale_quality(self):
        self.write(1, name="Fixture", installation_count=12, download_kind="lower_bound")
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO app_details (package_name, source, name, installation_count) VALUES (?, ?, ?, ?)",
                (KEY, "myket", "Synthetic legacy write", 7),
            )
            conn.commit()
        output = self.db.with_suffix(".json")
        export_json(self.db, output)
        record = json.loads(output.read_text(encoding="utf-8"))["records"][0]
        self.assertEqual((record["installation_count"], record["download_kind"]), (7, "unknown-quality"))
        self.write(2, installation_count=8, download_kind="exact")
        self.assertEqual(self.snapshot()[2]["installation_count"]["kind"], "exact")

    def test_exact_price_and_date_and_invalid_rollback(self):
        for text, expected in {
            "رایگان": (0, "free", "exact", 0), "۰ تومان": (0, "IRT", "exact", 0),
            "۱۱ ریال": (11, "IRR", "exact", None), "۲۰ ریال": (20, "IRR", "exact", 2),
            "۱۲": (None, None, "unknown-unit", None), "نامشخص": (None, None, "unknown", None),
            "عدد تومان": (None, None, "invalid", None),
        }.items():
            observation = parse_price_observation(text)
            self.assertEqual((*observation, observation.legacy_toman), expected)
        self.write(2, name="Fixture", price_kind="exact", price_original=11, price_currency="IRR",
                   last_update=1710880200, source_local_date="2024-03-20")
        before = self.snapshot()
        self.assertIsNone(before[0]["price"])
        self.assertEqual((before[1]["price_currency"], before[1]["source_local_date"]), ("IRR", "2024-03-20"))
        self.assertEqual(before[2]["price"]["original_amount"], 11)
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("CREATE TRIGGER reject_meta BEFORE UPDATE ON app_observation_meta BEGIN SELECT RAISE(ABORT, 'fixture failure'); END")
            conn.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.write(3, name="Changed", tags=["new"], price=2)
        self.assertEqual(self.snapshot(), before)


class DriverLifecycle(unittest.TestCase):
    def test_driver_start_quit_and_interrupt_are_controlled(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from selenium.common.exceptions import WebDriverException
        from crawler import CrawlStats
        from main import run_crawler

        args = SimpleNamespace(section="apps", db="unused.db", headful=False, max_apps=1,
                               category_limit=None, subcategory_limit=None)
        with patch("crawler.MyketCrawler", side_effect=WebDriverException("fixture startup")):
            self.assertEqual(run_crawler(args), 2)
        with patch("crawler.MyketCrawler") as factory:
            crawler = factory.return_value
            crawler.crawl.return_value = CrawlStats(saved=1)
            crawler.close.side_effect = WebDriverException("fixture shutdown")
            self.assertEqual(run_crawler(args), 1)
            crawler.crawl.side_effect = KeyboardInterrupt
            crawler.stats = CrawlStats(saved=1)
            self.assertEqual(run_crawler(args), 130)
            self.assertEqual(crawler.close.call_count, 2)


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux link semantics required")
class LinuxExportAliases(unittest.TestCase):
    def test_link_aliases_cannot_replace_any_sqlite_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = root / "synthetic.db"
            AppDetails(name="Fixture", package_name=KEY).save_to_db(str(db))
            sidecars = [Path(str(db) + suffix) for suffix in ("-wal", "-shm", "-journal")]
            for sidecar in sidecars:
                # An unrelated inert sentinel verifies the guard without asking SQLite to open it.
                sidecar.write_bytes(b"fixture-sidecar")
            for target in [db, *sidecars]:
                before = hashlib.sha256(target.read_bytes()).hexdigest()
                for kind, link in (("hardlink", os.link), ("symlink", os.symlink)):
                    for mode, extension in (("--export-csv", "csv"), ("--export-json", "json"), ("--report", "html")):
                        with self.subTest(target=target.name, kind=kind, mode=mode):
                            output = root / ("alias." + extension)
                            link(target, output)
                            self.assertTrue(os.path.samefile(target, output))
                            command = [sys.executable, str(Path(__file__).resolve().parents[1] / "src/main.py"),
                                       "--db", str(db), mode, str(output)]
                            result = subprocess.run(command, capture_output=True, check=False)
                            self.assertEqual(result.returncode, 2, result.stderr)
                            self.assertIn(b"must not overwrite", result.stderr)
                            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), before)
                            self.assertTrue(os.path.samefile(target, output))
                            output.unlink()
                            print(f"{kind} {mode} {target.name}: link created; exit=2; SHA256 before=after={before}")
