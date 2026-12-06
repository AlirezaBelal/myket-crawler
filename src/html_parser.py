import re
from datetime import datetime
from decimal import Decimal, localcontext
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
from typing import NamedTuple, Optional

import jdatetime
from selenium.webdriver.common.by import By

from models import AppDetails, Source


_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_NUMBER = r"(?:[0-9]{1,3}(?P<group>[,٬])[0-9]{3}(?:(?P=group)[0-9]{3})*|[0-9]+)"
_SCALES = {"هزار": 1000, "میلیون": 1000000, "میلیارد": 1000000000}
_MAX_SAFE_INTEGER = 2 ** 53 - 1


class DownloadCount(NamedTuple):
    value: Optional[int]
    kind: str


def normalize_digits(value: str) -> str:
    return (value or "").translate(_PERSIAN_DIGITS)


def parse_integer(value: str) -> Optional[int]:
    text = normalize_digits(value).strip()
    if len(text) > 24 or not re.fullmatch(_NUMBER, text):
        return None
    number = int(text.replace(",", "").replace("٬", ""))
    return number if number <= _MAX_SAFE_INTEGER else None


def parse_download_count(value: str) -> DownloadCount:
    text = normalize_digits(value).strip()
    if text in ("", "—", "نامشخص") or text.casefold() == "n/a":
        return DownloadCount(None, "unknown-value")
    match = re.fullmatch(
        rf"(?P<number>{_NUMBER}(?:[.٫][0-9]+)?)[ \u200c]*(?P<scale>هزار|میلیون|میلیارد)?[ \u200c]*(?P<plus>\+)?",
        text,
    ) if len(text) <= 64 else None
    if not match:
        return DownloadCount(None, "invalid")
    number = Decimal(match["number"].replace(",", "").replace("٬", "").replace("٫", "."))
    scale = match["scale"]
    if scale is None and "." in match["number"].replace("٫", "."):
        return DownloadCount(None, "invalid")
    with localcontext() as context:
        context.prec = 80
        result = number * _SCALES.get(scale, 1)
    if result > _MAX_SAFE_INTEGER or result != result.to_integral_value():
        return DownloadCount(None, "invalid")
    kind = "lower_bound" if match["plus"] else "approximate" if scale else "exact"
    return DownloadCount(int(result), kind)


def parse_installation_count(value: str) -> Optional[int]:
    return parse_download_count(value).value


def parse_rating(value: str) -> Optional[float]:
    text = normalize_digits(value).strip().replace("٫", ".").replace(",", ".")
    if len(text) > 32 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text):
        return None
    rating = Decimal(text)
    return float(rating) if 0 <= rating <= 5 else None


class PriceObservation(NamedTuple):
    amount: Optional[int]
    currency: Optional[str]
    kind: str

    @property
    def legacy_toman(self) -> Optional[int]:
        if self.currency in {"IRT", "free"}:
            return self.amount
        if self.currency == "IRR" and self.amount % 10 == 0:
            return self.amount // 10
        return None


def parse_price_observation(value: str) -> PriceObservation:
    text = normalize_digits(value).strip()
    if not text or text.casefold() in {"نامشخص", "n/a", "—"}:
        return PriceObservation(None, None, "unknown")
    if text == "رایگان":
        return PriceObservation(0, "free", "exact")
    match = re.fullmatch(r"(.+?)\s+(تومان|ریال)", text)
    if not match:
        kind = "unknown-unit" if parse_integer(text) is not None else "invalid"
        return PriceObservation(None, None, kind)
    amount = parse_integer(match[1])
    if amount is None:
        return PriceObservation(None, None, "invalid")
    return PriceObservation(amount, "IRT" if match[2] == "تومان" else "IRR", "exact")


def parse_price(value: str) -> Optional[int]:
    """Compatibility projection into the integer-toman legacy column."""
    return parse_price_observation(value).legacy_toman


def parse_last_update_to_epoch(value: str) -> Optional[int]:
    text = normalize_digits(value).strip()
    match = re.fullmatch(r"([0-9]{4})([/-])([0-9]{1,2})\2([0-9]{1,2})", text)
    if not match:
        return None
    try:
        year, month, day = int(match[1]), int(match[3]), int(match[4])
        gregorian = jdatetime.date(year, month, day).togregorian()
        local_midnight = datetime.combine(gregorian, datetime.min.time(), ZoneInfo("Asia/Tehran"))
        return int(local_midnight.timestamp())
    except (TypeError, ValueError):
        return None


def _optional_text(driver, by: str, selector: str, default: str = "") -> str:
    elements = driver.find_elements(by, selector)
    return elements[0].text.strip() if elements else default


def _detail_text(driver, label: str, default: str = "") -> str:
    xpath = (
        f"//td[contains(normalize-space(.), '{label}')]/following-sibling::td[1]"
    )
    return _optional_text(driver, By.XPATH, xpath, default)


def _detail_link(driver, label: str, default: str = "") -> str:
    xpath = (
        f"//td[contains(normalize-space(.), '{label}')]/following-sibling::td[1]//a"
    )
    elements = driver.find_elements(By.XPATH, xpath)
    if not elements:
        return default
    return (elements[0].get_attribute("href") or elements[0].text or "").strip()


def create_app_details_from_html(driver, url: str) -> AppDetails:
    name = _optional_text(driver, By.XPATH, "//h1")
    package_name = urlparse(url).path.rstrip("/").split("/")[-1]

    author_name = _detail_text(driver, "سازنده")
    download = parse_download_count(_detail_text(driver, "تعداد دانلود"))
    raw_score = _detail_text(driver, "امتیاز")
    raw_comments = _detail_text(driver, "تعداد نظرات")
    average_score = parse_rating(raw_score)
    comment_count = parse_integer(raw_comments)
    version = _detail_text(driver, "نسخه")

    category = _detail_text(driver, "دسته‌بندی")
    raw_date = _detail_text(driver, "آخرین بروزرسانی")
    last_update = parse_last_update_to_epoch(raw_date)
    unavailable = {
        field: "unknown" if raw.casefold() in {"نامشخص", "n/a", "—"} else "invalid"
        for field, raw, parsed in (
            ("average_score", raw_score, average_score),
            ("comment_count", raw_comments, comment_count),
            ("last_update", raw_date, last_update),
        )
        if raw and parsed is None
    }
    tags = [
        item.text.strip()
        for item in driver.find_elements(By.CSS_SELECTOR, ".tags a")
        if item.text.strip()
    ]
    if driver.find_elements(
        By.XPATH,
        "//div[contains(@class,'topApp-title') and contains(.,'منتخب سردبیر')]",
    ):
        tags.append("منتخب سردبیر")

    price = parse_price_observation(_optional_text(driver, By.CSS_SELECTOR, ".price"))
    meta_description = driver.find_elements(By.CSS_SELECTOR, "meta[name='description']")
    short_description = (
        (meta_description[0].get_attribute("content") or "").strip()
        if meta_description
        else ""
    )
    homepage_url = _detail_link(driver, "وب‌سایت")

    return AppDetails(
        name=name,
        package_name=package_name,
        author_name=author_name,
        installation_count=download.value,
        download_kind=download.kind,
        average_score=average_score,
        comment_count=comment_count,
        star_1_count=None,
        star_2_count=None,
        star_3_count=None,
        star_4_count=None,
        star_5_count=None,
        category=category,
        sub_category="",
        last_update=last_update,
        tags=tags or None,
        price=price.legacy_toman,
        price_original=price.amount,
        price_currency=price.currency,
        price_kind=price.kind,
        unavailable_fields=unavailable,
        source_local_date=(
            datetime.fromtimestamp(last_update, ZoneInfo("Asia/Tehran")).date().isoformat()
            if last_update is not None else None
        ),
        source=Source.MYKET,
        short_description=short_description,
        homepage_url=homepage_url,
        version=version,
    )
