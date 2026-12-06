"""Local-only demo data, CSV export, and an offline browser report.

This module never makes network requests. All SQL queries are read-only except
for the explicit synthetic demo builder, and the report omits developer contacts.
"""
import base64
import csv
import html
import json
import os
import re
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Dict, Iterator, List

from models.AppDetails import AppDetails, Source, verified_observation


COLUMNS = (
    "package_name", "name", "category", "sub_category", "installation_count",
    "average_score", "comment_count", "version", "last_update", "source",
)
MAX_REPORT_ROWS = 1000


def create_demo(db_path: Path) -> int:
    """Create twelve unmistakably fictional apps in a caller-selected database."""
    examples = (
        ("ir.example.demo.weather", "آب‌نمای روز", "آب‌وهوا", 125000, 4.7, "2.4"),
        ("ir.example.demo.notes", "یادداشت‌یار", "بهره‌وری", 83500, 4.5, "3.1"),
        ("ir.example.demo.learn", "کلاس‌خانه", "آموزش", 72000, 4.8, "1.9"),
        ("ir.example.demo.budget", "حساب‌بان", "مالی", 45000, 4.2, "2.2"),
        ("ir.example.demo.maps", "مسیرنما", "سفر", 198000, 4.6, "4.0"),
        ("ir.example.demo.music", "آوای من", "سرگرمی", 335000, 4.4, "2.7"),
        ("ir.example.demo.read", "کتابک", "آموزش", 66500, 4.9, "1.5"),
        ("ir.example.demo.focus", "تمرکز پلاس", "بهره‌وری", 21800, 4.3, "1.4"),
        ("ir.example.demo.food", "آشپزباشی", "سبک زندگی", 164000, 4.5, "3.0"),
        ("ir.example.demo.fit", "تندرست", "سلامت", 57000, 4.7, "2.8"),
        ("ir.example.demo.puzzle", "پازلستان", "سرگرمی", 291000, 4.1, "5.1"),
        ("ir.example.demo.travel", "سفرنامه", "سفر", 38200, 4.6, "1.8"),
    )
    if Path(db_path).exists() or Path(db_path).is_symlink():
        raise FileExistsError("Demo destination already exists; choose a new --db path")
    for package, name, category, installs, score, version in examples:
        AppDetails(
            package_name=package, name=name, category=category,
            installation_count=installs, average_score=score,
            comment_count=12, version=version, source=Source.MYKET,
            tags=["DEMO", "synthetic"],
            short_description="Synthetic example; not collected from Myket.",
        ).save_to_db(str(db_path))
    return len(examples)


def _iter_rows(db_path: Path, limit: int = 0, *, with_quality: bool = False) -> Iterator[Dict]:
    path = Path(db_path).expanduser().resolve()
    if not path.is_file():
        raise ValueError("SQLite file does not exist: {}".format(path))
    # Read-only mode: do not create an empty database as a side effect.
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        found = {row[1] for row in connection.execute("PRAGMA table_info(app_details)")}
        missing = set(COLUMNS) - found
        if missing:
            raise ValueError("Database does not contain the expected app_details schema")
        selection = ", ".join("app_details." + column for column in COLUMNS)
        query = "SELECT " + selection + " FROM app_details"
        if with_quality and connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_observation_meta'"
        ).fetchone():
            query = (
                "SELECT " + selection + ", app_observation_meta.field_state_json FROM app_details "
                "LEFT JOIN app_observation_meta USING (package_name, source)"
            )
        query += " ORDER BY app_details.name, app_details.package_name, app_details.source"
        params = ()
        if limit:
            query += " LIMIT ?"
            params = (limit,)
        for row in connection.execute(query, params):
            record = dict(row)
            if with_quality:
                metadata = json.loads(record.pop("field_state_json", None) or "{}")
                count = record["installation_count"]
                observation = verified_observation(metadata.get("installation_count"), count)
                if count is None:
                    record["download_kind"] = "invalid" if observation.get("kind") == "invalid" else "unknown-value"
                elif type(count) is int and 0 <= count <= 2**53 - 1:
                    record["download_kind"] = observation.get("kind", "unknown-quality")
                else:
                    record["installation_count"] = None
                    record["download_kind"] = "invalid"
                for field, maximum in (("average_score", 5), ("comment_count", 2**53 - 1)):
                    value = record[field]
                    types = (int, float) if field == "average_score" else (int,)
                    if type(value) not in types or not 0 <= value <= maximum:
                        record[field] = None
            yield record


def _read_rows(db_path: Path, limit: int) -> List[Dict]:
    return list(_iter_rows(db_path, limit, with_quality=True))


def _safe_int(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError, OverflowError):
        return 0


def _validate_output(db_path: Path, output: Path) -> Path:
    source = Path(db_path).expanduser().resolve()
    target = Path(output).expanduser().resolve()
    if target == source or (target.exists() and os.path.samefile(source, target)):
        raise ValueError("Output path must not overwrite the input SQLite database")
    # SQLite recovery files belong to the input database too.
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(source) + suffix)
        if target == sidecar or (
            target.exists() and sidecar.exists() and os.path.samefile(target, sidecar)
        ):
            raise ValueError("Output path must not overwrite SQLite recovery files")
    return target


@contextmanager
def _atomic_output(db_path: Path, output: Path, *, encoding: str, newline=None):
    target = _validate_output(db_path, output)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding=encoding, newline=newline,
            dir=str(target.parent), prefix=".myket-export-", delete=False
        ) as handle:
            temp_path = Path(handle.name)
            yield handle
        os.replace(str(temp_path), str(target))
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def _safe_csv(value) -> str:
    value = "" if value is None else str(value)
    # Protect spreadsheet consumers against formula execution in untrusted names.
    if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        value = "'" + value
    return value


def export_csv(db_path: Path, output: Path) -> int:
    count = 0
    with _atomic_output(db_path, output, encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        with closing(_iter_rows(db_path)) as rows:
            for row in rows:
                writer.writerow([_safe_csv(row[column]) for column in COLUMNS])
                count += 1
    return count


def export_json(db_path: Path, output: Path) -> int:
    count = 0
    with _atomic_output(db_path, output, encoding="utf-8") as handle:
        handle.write('{"schema_version":1,"records":[')
        with closing(_iter_rows(db_path, with_quality=True)) as rows:
            for row in rows:
                if count:
                    handle.write(",")
                json.dump(row, handle, ensure_ascii=False, allow_nan=False)
                count += 1
        handle.write("]}\n")
    return count


def _format_int(value) -> str:
    return format(_safe_int(value), ",")


def _format_date(value) -> str:
    try:
        stamp = int(value or 0)
        if stamp <= 0:
            return "نامشخص"
        return datetime.fromtimestamp(stamp, tz=ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")
    except (OverflowError, OSError, TypeError, ValueError):
        return "نامشخص"


def create_report(db_path: Path, output: Path, limit: int = 500) -> int:
    if not 1 <= limit <= MAX_REPORT_ROWS:
        raise ValueError("Report limit must be between 1 and {}".format(MAX_REPORT_ROWS))
    # Fetch only a bounded number of rows for a responsive standalone report.
    _validate_output(db_path, output)
    rows = _read_rows(db_path, limit + 1)
    truncated = len(rows) > limit
    rows = rows[:limit]
    total = len(rows)
    categories = Counter(str(row.get("category") or "نامشخص") for row in rows)
    ratings = [row["average_score"] for row in rows if row["average_score"] is not None]
    mean = sum(ratings) / len(ratings) if ratings else 0.0

    # The HTML remains a single self-contained, offline file. No external fonts,
    # images, scripts, data sources, or local servers are required.
    resource_dir = Path(__file__).resolve().parent
    template = (resource_dir / "report_template.html").read_text(encoding="utf-8")
    style = (resource_dir / "report_style.css").read_text(encoding="utf-8")
    script = (resource_dir / "report_interactions.js").read_text(encoding="utf-8")
    for marker, filename in (("__FONT_DATA__", "Vazirmatn.woff2"), ("__LOGO_DATA__", "myket-mark.svg")):
        asset = (resource_dir / "assets" / filename).read_bytes()
        style = style.replace(marker, base64.b64encode(asset).decode("ascii"))

    def fmt(value):
        return html.escape("" if value is None else str(value), quote=True)

    table_rows = []
    for idx, row in enumerate(rows):
        name = str(row.get("name") or "بدون نام")
        package = str(row.get("package_name") or "")
        category = str(row.get("category") or "نامشخص")
        version = str(row.get("version") or "—")
        installs_value = row["installation_count"]
        rating_value = row["average_score"]
        rating_text = "{:.1f}".format(rating_value) if rating_value is not None else "—"
        search_text = " ".join((name, package, category, str(row.get("sub_category") or "")))
        table_rows.append(
            '<tr data-name="{name}" data-search="{search}" data-category="{category}" '
            'data-installs="{installs}" data-rating="{rating}">'
            '<td class="app-cell" data-label="اپلیکیشن"><div class="app-details">'
            '<span class="app-monogram tint-{tint}" aria-hidden="true">{initial}</span>'
            '<span><strong class="app-title" dir="auto">{name}</strong>'
            '<small class="app-package" dir="ltr">{package}</small></span></div></td>'
            '<td data-label="دسته‌بندی"><span class="category-pill" dir="auto">{category}</span></td>'
            '<td class="data-num" data-label="دانلود گزارش‌شده">{formatted_installs} <small>{download_label}</small></td>'
            '<td data-label="امتیاز"><span class="rating-chip"><span class="rating-star" aria-hidden="true">★</span>{rating_text}</span></td>'
            '<td data-label="نظرات">{comments}</td>'
            '<td class="data-num" data-label="نسخه"><bdi>{version}</bdi></td>'
            '<td class="data-num" data-label="به‌روزرسانی"><bdi>{updated}</bdi></td></tr>'.format(
                name=fmt(name),
                search=fmt(search_text),
                category=fmt(category),
                installs=fmt(installs_value),
                rating=fmt(rating_value),
                tint=idx % 4,
                initial=fmt(name[:1]),
                package=fmt(package),
                formatted_installs=fmt(_format_int(installs_value) if installs_value is not None else "—"),
                download_label={
                    "exact": "دقیق", "approximate": "تقریباً", "lower_bound": "حداقل",
                    "unknown-quality": "دقت نامشخص", "unknown-value": "مقدار نامشخص", "invalid": "نامعتبر"
                }[row["download_kind"]],
                comments=fmt(_format_int(row["comment_count"]) if row["comment_count"] is not None else "—"),
                rating_text=fmt(rating_text),
                version=fmt(version),
                updated=fmt(_format_date(row.get("last_update"))),
            )
        )

    category_rows = []
    category_options = []
    for category, count in categories.most_common(5):
        percent = (100.0 * count / total) if total else 0
        category_rows.append(
            '<div class="category-row">'
            '<div class="bar-info"><span dir="auto">{category}</span>'
            '<span>{count} برنامه · {percent:.0f}٪</span></div>'
            '<div class="bar-track" role="meter" aria-label="{category}" '
            'aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent:.0f}">'
            '<div class="bar-fill" style="--bar:{percent:.1f}%"></div></div></div>'.format(
                category=fmt(category), count=count, percent=percent,
            )
        )
    for category in sorted(categories, key=lambda value: value.casefold()):
        category_options.append('<option value="{0}">{0}</option>'.format(fmt(category)))

    if not category_rows:
        category_rows.append('<p class="section-helper">هنوز برنامه‌ای برای نمایش وجود ندارد.</p>')

    cutoff = (
        "این گزارش تنها {} ردیف نخست را نشان می‌دهد. برای همهٔ داده‌ها از CSV استفاده کنید.".format(limit)
        if truncated else "تمام ردیف‌های موجود در این پایگاه داده نمایش داده می‌شوند."
    )
    # Demo data is always clearly labelled and never presented as live data.
    is_demo = bool(rows) and all(
        str(row.get("package_name") or "").startswith("ir.example.demo.")
        for row in rows
    )
    replacements = (
        ("__REPORT_STYLE__", style),
        ("__REPORT_SCRIPT__", script),
        ("__REPORT_COUNT__", fmt(_format_int(total))),
        ("__REPORT_CATEGORIES__", fmt(_format_int(len(categories)))),
        ("__REPORT_MEAN__", fmt("{:.1f}".format(mean))),
        ("__REPORT_MODE__", "دموی ساختگی · غیرواقعی" if is_demo else "گزارش داده‌های محلی"),
        ("__REPORT_CUTOFF__", fmt(cutoff)),
        ("__REPORT_CATEGORY_BARS__", "\n".join(category_rows)),
        ("__REPORT_CATEGORY_OPTIONS__", "\n".join(category_options)),
        ("__REPORT_ROWS__", "\n".join(table_rows)),
    )
    # Replace only template tokens once. Values containing token-like strings
    # must remain literal user data, not be re-interpreted as template syntax.
    mapping = dict(replacements)
    page = re.sub(r"__REPORT_[A-Z_]+__", lambda match: mapping[match.group(0)], template)
    with _atomic_output(db_path, output, encoding="utf-8") as handle:
        handle.write(page)
    return total
