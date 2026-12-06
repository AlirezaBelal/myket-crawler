from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from urllib.parse import urlsplit
from enum import Enum
from pathlib import Path

from .price import PriceObservation, validate_amount
from typing import List, Optional


TEXT_FIELDS = (
    "name", "author_name", "homepage_url", "category", "sub_category",
    "short_description", "long_description", "version",
)
NUMERIC_FIELDS = (
    "installation_count", "average_score", "comment_count", "last_update", "price",
    "star_1_count", "star_2_count", "star_3_count", "star_4_count", "star_5_count",
)
CONTACT_FIELDS = ("author_phone_number", "author_email")
OBSERVED_FIELDS = (*TEXT_FIELDS, *NUMERIC_FIELDS, "tags")
STORED_FIELDS = (*OBSERVED_FIELDS, *CONTACT_FIELDS)
_PRICE_NOT_PROVIDED = object()
NUMERIC_QUALITIES = {"exact", "approximate", "lower_bound", "unknown-quality"}


def _fingerprint(value):
    encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def verified_observation(state, value):
    """Metadata survives only while it describes the actual SQLite value."""
    if not isinstance(state, dict) or not state.get("fingerprint"):
        return {}
    try:
        return state if state["fingerprint"] == _fingerprint(value) else {}
    except (TypeError, ValueError):
        return {}


def _text_valid(value):
    return isinstance(value, str) and bool(value.strip()) and "\x00" not in value


def _url_valid(value):
    try:
        url = urlsplit(value)
        return url.scheme in {"http", "https"} and bool(url.hostname) and url.username is None
    except ValueError:
        return False


class Source(Enum):
    BAZAR = "bazar"
    MYKET = "myket"


class AppDetails:
    def __init__(
        self,
        name: Optional[str] = None,
        package_name: Optional[str] = None,
        author_name: Optional[str] = None,
        author_phone_number: str | None = None,
        author_email: str | None = None,
        installation_count: Optional[int] = None,
        average_score: Optional[float] = None,
        comment_count: Optional[int] = None,
        star_1_count: Optional[int] = None,
        star_2_count: Optional[int] = None,
        star_3_count: Optional[int] = None,
        star_4_count: Optional[int] = None,
        star_5_count: Optional[int] = None,
        category: Optional[str] = None,
        sub_category: Optional[str] = None,
        last_update: Optional[int] = None,
        tags: Optional[List[str]] = None,
        price=_PRICE_NOT_PROVIDED,
        source: Source = Source.MYKET,
        short_description: Optional[str] = None,
        long_description: str | None = None,
        homepage_url: Optional[str] = None,
        version: Optional[str] = None,
        download_kind: Optional[str] = None,
        observed_at: Optional[datetime] = None,
        price_original: Optional[int] = None,
        price_currency: Optional[str] = None,
        price_kind: Optional[str] = None,
        source_local_date: Optional[str] = None,
        removed_fields=(),
        unavailable_fields=None,
    ):
        self.name = name
        self.package_name = package_name
        self.author_name = author_name
        self.author_phone_number = author_phone_number
        self.author_email = author_email
        self.installation_count = installation_count
        self.average_score = average_score
        self.comment_count = comment_count
        self.star_1_count = star_1_count
        self.star_2_count = star_2_count
        self.star_3_count = star_3_count
        self.star_4_count = star_4_count
        self.star_5_count = star_5_count
        self.category = category
        self.sub_category = sub_category
        self.last_update = last_update
        self.tags = tags
        self._legacy_price_supplied = price is not _PRICE_NOT_PROVIDED
        self.price = price if self._legacy_price_supplied else None
        self.source = source
        self.short_description = short_description
        self.long_description = long_description
        self.homepage_url = homepage_url
        self.version = version
        if observed_at is not None and observed_at.utcoffset() is None:
            raise ValueError("Observation timestamp requires a time zone")
        self.observed_at = (observed_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        self.download_kind = download_kind
        self.price_original = price_original
        self.price_currency = price_currency
        self.price_kind = price_kind
        self.source_local_date = source_local_date
        self.unavailable_fields = dict(unavailable_fields or {})
        if self.unavailable_fields.keys() - set(OBSERVED_FIELDS) or (
            set(self.unavailable_fields.values()) - {"invalid", "unknown"}
        ):
            raise ValueError("Invalid unavailable observation")
        self.removed_fields = frozenset(removed_fields)
        if self.removed_fields.difference(OBSERVED_FIELDS) or "name" in self.removed_fields:
            raise ValueError("Field cannot be explicitly removed")

    def _observation(self, field):
        value = getattr(self, field)
        if field in self.removed_fields:
            return ("" if field == "tags" else None), "explicit-empty", "exact", {}
        if field in self.unavailable_fields:
            presence = self.unavailable_fields[field]
            return None, presence, presence, {}
        if field == "installation_count" and self.download_kind in {"invalid", "unknown-value"}:
            unavailable = "invalid" if self.download_kind == "invalid" else "unknown"
            return None, unavailable, self.download_kind, {}
        if value is None:
            return None, "absent", None, {}
        if field == "tags":
            if not isinstance(value, (list, tuple)) or not all(_text_valid(tag) for tag in value):
                return None, "invalid", "invalid", {}
            return ",".join(value), "valid" if value else "explicit-empty", "exact", {}
        if field in TEXT_FIELDS:
            if isinstance(value, str) and value.strip().casefold() in {"نامشخص", "n/a", "—"}:
                return None, "unknown", "unknown", {}
            if isinstance(value, str) and not value.strip():
                return None, "explicit-empty", "exact", {}
            if not _text_valid(value) or (field == "homepage_url" and not _url_valid(value)):
                return None, "invalid", "invalid", {}
            return value, "valid", "exact", {}
        maximum = 5 if field == "average_score" else 2**53 - 1
        types = (int, float) if field == "average_score" else (int,)
        if type(value) not in types or not 0 <= value <= maximum:
            return None, "invalid", "invalid", {}
        if field == "average_score":
            value = float(value)
        kind = (self.download_kind or "unknown-quality") if field == "installation_count" else "exact"
        if kind not in NUMERIC_QUALITIES:
            raise ValueError("Numeric observation has incompatible quality")
        extra = {}
        if field == "last_update" and self.source_local_date is not None:
            extra["source_local_date"] = self.source_local_date
        return value, "valid-zero" if value == 0 else "valid", kind, extra

    def _price_observation(self):
        if self.price is not None:
            validate_amount(self.price)
        if self.price_kind is None:
            if self.price_original is not None or self.price_currency is not None:
                raise ValueError("Price amount and currency require an observation quality")
            if self.price is None:
                return self._observation("price")
            value = self.price
            kind = "unknown-quality"
            extra = {}
        else:
            observation = PriceObservation(self.price_original, self.price_currency, self.price_kind)
            value = observation.legacy_toman
            if (self._legacy_price_supplied or self.price is not None) and self.price != value:
                raise ValueError("Legacy price does not match the amount and currency")
            kind = observation.kind
            if kind != "exact":
                return None, kind, kind, {}
            extra = {"original_amount": observation.amount, "currency": observation.currency}
        if "price" in self.removed_fields or "price" in self.unavailable_fields:
            raise ValueError("A supplied price cannot also be removed or unavailable")
        amount = extra.get("original_amount", value)
        return value, "valid-zero" if amount == 0 else "valid", kind, extra

    def save_to_db(self, db_name: str) -> None:
        price_observation = self._price_observation()
        db_path = Path(db_name)
        db_path.parent.mkdir(parents=True, exist_ok=True)

        connection = sqlite3.connect(db_path)
        cursor = connection.cursor()
        try:
            cursor.execute("BEGIN IMMEDIATE")
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS app_details (
                    name TEXT,
                    package_name TEXT,
                    author_name TEXT,
                    author_phone_number TEXT,
                    author_email TEXT,
                    homepage_url TEXT,
                    installation_count INTEGER,
                    average_score REAL,
                    comment_count INTEGER,
                    star_1_count INTEGER,
                    star_2_count INTEGER,
                    star_3_count INTEGER,
                    star_4_count INTEGER,
                    star_5_count INTEGER,
                    category TEXT,
                    sub_category TEXT,
                    last_update INTEGER,
                    tags TEXT,
                    price INTEGER,
                    source TEXT,
                    short_description TEXT,
                    long_description TEXT,
                    version TEXT,
                    PRIMARY KEY (package_name, source)
                )
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_installation_count "
                "ON app_details (installation_count)"
            )
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS app_observation_meta (
                    package_name TEXT NOT NULL,
                    source TEXT NOT NULL,
                    field_state_json TEXT NOT NULL DEFAULT '{}',
                    observed_at_utc TEXT,
                    source_local_date TEXT,
                    price_currency TEXT,
                    PRIMARY KEY (package_name, source)
                )
            """)
            key = (self.package_name, self.source.value)
            if not _text_valid(self.package_name):
                raise ValueError("Package identity is required")
            previous = cursor.execute(
                "SELECT field_state_json FROM app_observation_meta WHERE package_name=? AND source=?", key
            ).fetchone()
            saved_states = json.loads(previous[0]) if previous else {}
            row = cursor.execute(
                f"SELECT {', '.join(STORED_FIELDS)} FROM app_details WHERE package_name=? AND source=?", key
            ).fetchone()
            values = dict(zip(STORED_FIELDS, row)) if row else dict.fromkeys(STORED_FIELDS)
            timestamp = self.observed_at.isoformat(timespec="microseconds")
            states = dict.fromkeys(CONTACT_FIELDS, {"presence": "disabled", "policy": "preserve-only"})
            for field in OBSERVED_FIELDS:
                state = verified_observation(saved_states.get(field), values[field])
                if state:
                    states[field] = state
                value, presence, kind, extra = price_observation if field == "price" else self._observation(field)
                removal = field in self.removed_fields or (field == "tags" and presence == "explicit-empty")
                supplies_value = presence in {"valid", "valid-zero"} or removal
                if presence == "absent":
                    continue
                if timestamp <= state.get("observed_at_utc", ""):
                    continue
                if not supplies_value and (values[field] is not None or state):
                    continue
                if supplies_value:
                    values[field] = value
                states[field] = {
                    "presence": presence, "kind": kind, "observed_at_utc": timestamp,
                    "fingerprint": _fingerprint(values[field]), **extra,
                }

            columns = ", ".join((*STORED_FIELDS, "package_name", "source"))
            placeholders = ", ".join("?" for _ in range(len(STORED_FIELDS) + 2))
            updates = ", ".join(f"{field}=excluded.{field}" for field in OBSERVED_FIELDS)
            cursor.execute(
                f"""INSERT INTO app_details ({columns}) VALUES ({placeholders})
                    ON CONFLICT(package_name, source) DO UPDATE SET {updates}""",
                (*(values[field] for field in STORED_FIELDS), *key),
            )
            state_times = [state["observed_at_utc"] for state in states.values() if "observed_at_utc" in state]
            cursor.execute(
                """
                INSERT INTO app_observation_meta
                    (package_name, source, field_state_json, observed_at_utc, source_local_date, price_currency)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(package_name, source) DO UPDATE SET
                    field_state_json = excluded.field_state_json,
                    observed_at_utc = excluded.observed_at_utc,
                    source_local_date = excluded.source_local_date,
                    price_currency = excluded.price_currency
                """,
                (*key, json.dumps(states, sort_keys=True), max(state_times, default=None),
                 states.get("last_update", {}).get("source_local_date"),
                 states.get("price", {}).get("currency")),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()
