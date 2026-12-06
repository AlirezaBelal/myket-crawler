"""Verify the committed tree and the report's local-only boundary."""
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode("utf-8").split(chr(0))
restricted = {".csv", ".xlsx", ".xls", ".db", ".sqlite", ".sqlite3", ".pem", ".key"}
if any(Path(path).suffix.lower() in restricted or Path(path).name == ".env" for path in paths):
    raise SystemExit("Unexpected committed data or key file")
template = (root / "src/report_template.html").read_text(encoding="utf-8")
script = (root / "src/report_interactions.js").read_text(encoding="utf-8")
if "connect-src 'none'" not in template:
    raise SystemExit("Report CSP must forbid outbound connections")
if any(token in script for token in ("fetch(", "XMLHttpRequest", "sendBeacon(", "localStorage", "indexedDB")):
    raise SystemExit("Unexpected report network or persistence API")
workflow = (root / ".github/workflows/tests.yml").read_text(encoding="utf-8")
if "live_smoke.py" in workflow or "schedule:" in workflow:
    raise SystemExit("Offline workflow contains a live or scheduled job")
print("Data safety checks passed.")
