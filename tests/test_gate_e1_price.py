"""Regression coverage for inconsistent direct model price observations."""
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from models.AppDetails import AppDetails, verified_observation
from models.price import MAX_PRICE

KEY = 'test.synthetic.price'


class PriceContractTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def write(self, db, day=1, **fields):
        AppDetails(
            package_name=KEY, observed_at=datetime(2026, 1, day, tzinfo=timezone.utc), **fields
        ).save_to_db(str(db))

    def snapshot(self, db):
        with closing(sqlite3.connect(db)) as conn:
            return tuple(
                conn.execute(f"SELECT * FROM {table}").fetchall()
                for table in ("app_details", "app_observation_meta")
            )

    def price(self, db):
        with closing(sqlite3.connect(db)) as conn:
            price, metadata, currency = conn.execute(
                "SELECT price, field_state_json, price_currency FROM app_details "
                "JOIN app_observation_meta USING (package_name, source)"
            ).fetchone()
        return price, verified_observation(json.loads(metadata)["price"], price), currency

    def test_exact_price_derives_legacy_without_losing_original_unit(self):
        cases = (
            (20, "IRR", 2), (11, "IRR", None), (1000, "IRT", 1000),
            (0, "IRR", 0), (0, "IRT", 0), (0, "free", 0), (MAX_PRICE, "IRT", MAX_PRICE),
        )
        for index, (amount, currency, legacy) in enumerate(cases):
            with self.subTest(amount=amount, currency=currency):
                db = self.root / f"valid-{index}.db"
                self.write(db, price_original=amount, price_currency=currency, price_kind="exact")
                stored, state, stored_currency = self.price(db)
                self.assertEqual(stored, legacy)
                self.assertEqual(stored_currency, currency)
                self.assertEqual(state["original_amount"], amount)
                self.assertEqual(state["kind"], "exact")
                self.assertEqual(state["presence"], "valid-zero" if amount == 0 else "valid")
        # A supplied NULL agrees with an unprojectable amount, but not with 20 rial.
        db = self.root / "explicit-null.db"
        self.write(db, price=None, price_original=11, price_currency="IRR", price_kind="exact")
        self.assertIsNone(self.price(db)[0])
        with self.assertRaises(ValueError):
            self.write(db, price=None, price_original=20, price_currency="IRR", price_kind="exact")

    def test_rejects_all_five_gate_e_inputs_and_invalid_boundaries_before_writing(self):
        candidates = [
            (999, 20, "IRR", "exact"), (1, 11, "IRR", "exact"),
            (0, 10, "free", "exact"), (-5, 5, "IRT", "exact"),
            (4, 4, "IRT", "unknown"),
            (None, 5, None, "exact"), (None, None, "IRT", "exact"),
            (None, -1, "IRR", "exact"), (None, True, "IRT", "exact"),
            (None, float("nan"), "IRT", "exact"), (None, float("inf"), "IRT", "exact"),
            (None, 2.0, "IRT", "exact"), (None, "2", "IRT", "exact"),
            (None, MAX_PRICE + 1, "IRT", "exact"), (None, None, None, "unrecognized"),
            (True, 1, "IRT", "exact"), (None, None, None, ["exact"]),
        ]
        for index, (legacy, amount, unit, kind) in enumerate(candidates):
            with self.subTest(index=index):
                target = self.root / "uncreated" / f"invalid-{index}.db"
                with self.assertRaises(ValueError):
                    self.write(target, price=legacy, price_original=amount, price_currency=unit, price_kind=kind)
                self.assertFalse(target.parent.exists())

    def test_legacy_price_and_unavailable_quality_never_gain_exact_quality(self):
        for index, (kind, fields) in enumerate((
            ("unknown-quality", {"price": 5}), ("unknown", {"price_kind": "unknown"}),
            ("unknown-unit", {"price_kind": "unknown-unit"}), ("invalid", {"price_kind": "invalid"}),
        )):
            with self.subTest(kind=kind):
                db = self.root / f"quality-{index}.db"
                self.write(db, **fields)
                legacy, state, currency = self.price(db)
                self.assertEqual(state["kind"], kind)
                self.assertEqual(legacy, fields.get("price"))
                self.assertIsNone(currency)
                self.assertNotIn("original_amount", state)

    def test_invalid_multifield_observation_and_stale_price_preserve_full_snapshot(self):
        db = self.root / "state.db"
        self.write(db, day=3, name="Synthetic", price_original=20, price_currency="IRR", price_kind="exact")
        before = self.snapshot(db)
        with self.assertRaises(ValueError):
            self.write(db, day=4, name="Changed synthetic", tags=["different"],
                       price=999, price_original=20, price_currency="IRR", price_kind="exact")
        self.assertEqual(self.snapshot(db), before)
        self.write(db, day=2, price_original=17, price_currency="IRT", price_kind="exact")
        self.assertEqual(self.snapshot(db), before)

    def test_injected_metadata_failure_rolls_back_price_and_other_fields(self):
        db = self.root / "rollback.db"
        self.write(db, name="Synthetic", price_original=20, price_currency="IRR", price_kind="exact")
        before = self.snapshot(db)
        with closing(sqlite3.connect(db)) as conn:
            conn.execute(
                "CREATE TRIGGER reject_price_meta BEFORE UPDATE ON app_observation_meta "
                "BEGIN SELECT RAISE(ABORT, 'fixture price metadata failure'); END"
            )
            conn.commit()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "fixture price metadata failure"):
            self.write(db, day=2, name="Changed synthetic",
                       price_original=11, price_currency="IRR", price_kind="exact")
        self.assertEqual(self.snapshot(db), before)

    def test_legacy_writer_cannot_reuse_verified_price_for_a_different_amount(self):
        db = self.root / "old-writer.db"
        self.write(db, price_original=20, price_currency="IRR", price_kind="exact")
        with closing(sqlite3.connect(db)) as conn:
            conn.execute("INSERT OR REPLACE INTO app_details (package_name, source, price) VALUES (?, ?, ?)",
                         (KEY, "myket", 9))
            conn.commit()
        self.assertEqual(self.price(db)[:2], (9, {}))
