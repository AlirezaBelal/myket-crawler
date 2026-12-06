import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from html_parser import (  # noqa: E402
    normalize_digits,
    parse_installation_count,
    parse_download_count,
    parse_rating,
    parse_last_update_to_epoch,
    parse_price,
)


class ParserTests(unittest.TestCase):
    def test_normalize_digits(self):
        self.assertEqual(normalize_digits("۱۲۳٤٥"), "12345")

    def test_parse_installation_count(self):
        self.assertEqual(parse_installation_count("۲ میلیون+"), 2_000_000)
        self.assertEqual(parse_installation_count("12 هزار"), 12_000)
        self.assertEqual(parse_installation_count("1.5 میلیون"), 1_500_000)

    def test_download_quality_and_full_string_validation(self):
        for text, expected in {
            "۰": (0, "exact"), "١٬٢٣٤": (1234, "exact"),
            "۱٫۲ میلیون": (1_200_000, "approximate"),
            "۲ هزار +": (2000, "lower_bound"),
            "نامشخص": (None, "unknown-value"),
            "۱,۲۳": (None, "invalid"), "حدود ۱۲ عدد": (None, "invalid"),
            "۰٫۰۰۰۱ هزار": (None, "invalid"),
        }.items():
            with self.subTest(text=text):
                self.assertEqual(parse_download_count(text), expected)
        self.assertEqual(parse_rating("۰"), 0)
        self.assertEqual(parse_rating("۴٫۵"), 4.5)
        for text in ("5.1", "4 of 5", "NaN", "Infinity"):
            self.assertIsNone(parse_rating(text))
        self.assertIsNone(parse_price("12000"))

    def test_parse_price(self):
        self.assertEqual(parse_price("رایگان"), 0)
        self.assertEqual(parse_price("۱۲,۰۰۰ تومان"), 12000)

    def test_parse_jalali_date(self):
        self.assertGreater(parse_last_update_to_epoch("۱۴۰۵/۰۶/۱۵"), 0)
        self.assertIsNone(parse_last_update_to_epoch("N/A"))


if __name__ == "__main__":
    unittest.main()
