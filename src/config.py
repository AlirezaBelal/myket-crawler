import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("MYKET_DATA_DIR", str(BASE_DIR / "data")))
RESULT_FILE = Path(os.getenv("MYKET_DB_PATH", str(DATA_DIR / "myket_results.db")))

def crawl_setting(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} must be an integer") from None
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def ensure_data_dir() -> None:
    RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)
