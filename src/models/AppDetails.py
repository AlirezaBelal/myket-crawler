from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import List, Optional


class Source(Enum):
    BAZAR = "bazar"
    MYKET = "myket"


class AppDetails:
    def __init__(
        self,
        name: str = "",
        package_name: str = "",
        author_name: str = "",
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
        category: str = "",
        sub_category: str = "",
        last_update: Optional[int] = None,
        tags: Optional[List[str]] = None,
        price: Optional[int] = None,
        source: Source = Source.MYKET,
        short_description: str = "",
        long_description: str | None = None,
        homepage_url: str = "",
        version: str = "",
        download_kind: Optional[str] = None,
        observed_at: Optional[datetime] = None,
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
        self.tags = tags or []
        self.price = price
        self.source = source
        self.short_description = short_description
        self.long_description = long_description
        self.homepage_url = homepage_url
        self.version = version
        if observed_at is not None and observed_at.utcoffset() is None:
            raise ValueError("Observation timestamp requires a time zone")
        self.observed_at = (observed_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        self.download_kind = download_kind

    def save_to_db(self, db_name: str) -> None:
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
            previous = cursor.execute(
                "SELECT field_state_json FROM app_observation_meta WHERE package_name=? AND source=?", key
            ).fetchone()
            field_states = json.loads(previous[0]) if previous else {}
            timestamp = self.observed_at.isoformat()
            observed_fields = ("installation_count", "average_score", "comment_count", "last_update", "price")
            stored = cursor.execute(
                "SELECT installation_count, average_score, comment_count, last_update, price "
                "FROM app_details WHERE package_name=? AND source=?", key
            ).fetchone()
            values = {}
            for index, field in enumerate(observed_fields):
                value = getattr(self, field)
                kind = (self.download_kind or "unknown-quality") if field == "installation_count" else "exact"
                if field_states.get(field, {}).get("observed_at_utc", "") > timestamp:
                    values[field] = None
                    continue
                maximum = 5 if field == "average_score" else 2**53 - 1
                types = (int, float) if field == "average_score" else (int,)
                valid = type(value) in types and 0 <= value <= maximum
                if not valid:
                    values[field] = None
                    if stored is None or stored[index] is None:
                        invalid = value is not None or (field == "installation_count" and kind == "invalid")
                        field_states[field] = {
                            "kind": "invalid" if invalid else "unknown-value",
                            "observed_at_utc": timestamp,
                        }
                    continue
                if kind not in {"exact", "approximate", "lower_bound", "unknown-quality"}:
                    raise ValueError("Numeric observation has incompatible quality")
                values[field] = value
                field_states[field] = {"kind": kind, "observed_at_utc": timestamp}
            cursor.execute(
                """
                INSERT INTO app_details (
                    name, package_name, author_name, author_phone_number, author_email,
                    homepage_url, installation_count, average_score, comment_count,
                    star_1_count, star_2_count, star_3_count, star_4_count, star_5_count,
                    category, sub_category, last_update, tags, price, source,
                    short_description, long_description, version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(package_name, source) DO UPDATE SET
                    name = COALESCE(NULLIF(excluded.name, ''), app_details.name),
                    author_name = COALESCE(NULLIF(excluded.author_name, ''), app_details.author_name),
                    author_phone_number = COALESCE(excluded.author_phone_number, app_details.author_phone_number),
                    author_email = COALESCE(excluded.author_email, app_details.author_email),
                    homepage_url = COALESCE(NULLIF(excluded.homepage_url, ''), app_details.homepage_url),
                    installation_count = COALESCE(excluded.installation_count, app_details.installation_count),
                    average_score = COALESCE(excluded.average_score, app_details.average_score),
                    comment_count = COALESCE(excluded.comment_count, app_details.comment_count),
                    star_1_count = COALESCE(excluded.star_1_count, app_details.star_1_count),
                    star_2_count = COALESCE(excluded.star_2_count, app_details.star_2_count),
                    star_3_count = COALESCE(excluded.star_3_count, app_details.star_3_count),
                    star_4_count = COALESCE(excluded.star_4_count, app_details.star_4_count),
                    star_5_count = COALESCE(excluded.star_5_count, app_details.star_5_count),
                    category = COALESCE(NULLIF(excluded.category, ''), app_details.category),
                    sub_category = COALESCE(NULLIF(excluded.sub_category, ''), app_details.sub_category),
                    last_update = COALESCE(excluded.last_update, app_details.last_update),
                    tags = excluded.tags,
                    price = COALESCE(excluded.price, app_details.price),
                    short_description = COALESCE(NULLIF(excluded.short_description, ''), app_details.short_description),
                    long_description = COALESCE(excluded.long_description, app_details.long_description),
                    version = COALESCE(NULLIF(excluded.version, ''), app_details.version)
                """,
                (
                    self.name,
                    self.package_name,
                    self.author_name,
                    self.author_phone_number,
                    self.author_email,
                    self.homepage_url,
                    values["installation_count"],
                    values["average_score"],
                    values["comment_count"],
                    self.star_1_count,
                    self.star_2_count,
                    self.star_3_count,
                    self.star_4_count,
                    self.star_5_count,
                    self.category,
                    self.sub_category,
                    values["last_update"],
                    ",".join(self.tags),
                    values["price"],
                    self.source.value,
                    self.short_description,
                    self.long_description,
                    self.version,
                ),
            )
            cursor.execute(
                """
                INSERT INTO app_observation_meta (package_name, source, field_state_json, observed_at_utc)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(package_name, source) DO UPDATE SET
                    field_state_json = excluded.field_state_json,
                    observed_at_utc = MAX(app_observation_meta.observed_at_utc, excluded.observed_at_utc)
                """,
                (*key, json.dumps(field_states, sort_keys=True), timestamp),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()
