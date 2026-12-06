"""Optional real-browser visual/interaction smoke for the offline HTML report.

Requires: pip install playwright && python -m playwright install chromium.
No CafeBazaar requests are made.
"""
from pathlib import Path
import subprocess
import sys
import json
import os
import tempfile

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts" / "visual-qa"


def main():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="myket-visual-") as tmp:
        database = Path(tmp) / "example.db"
        subprocess.run(
            [sys.executable, str(ROOT / "src" / "main.py"),
             "--demo", "--db", str(database)],
            check=True, cwd=ROOT,
        )
        report = database.with_name("example-report.html")
        with sync_playwright() as playwright:
            engine = os.environ.get("MYKET_QA_BROWSER", "chromium")
            executable = os.environ.get("MYKET_QA_EXECUTABLE") or None
            browser = getattr(playwright, engine).launch(headless=True, executable_path=executable)
            try:
                for label, width, height in (
                    ("desktop-1920", 1920, 1080),
                    ("desktop-1440", 1440, 900),
                    ("tablet-1024", 1024, 768),
                    ("tablet-768", 768, 1024),
                    ("mobile-390", 390, 844),
                    ("mobile-375", 375, 812),
                    ("mobile-320", 320, 740),
                ):
                    page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
                    external = []
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.on("request", lambda request: external.append(request.url) if request.url.startswith(("http:", "https:")) else None)
                    page.goto(report.resolve().as_uri(), wait_until="load")
                    page.locator("#inventory").scroll_into_view_if_needed()
                    assert page.locator("#apps tbody tr").count() == (8 if width <= 760 else 12)
                    assert page.locator("#apps tbody tr:visible").count() == (8 if width <= 760 else 12)
                    if width <= 760:
                        page.locator("#next-page").click()
                        assert page.locator("#apps tbody tr:visible").count() == 4
                        page.locator("#previous-page").click()
                        assert page.locator("#apps tbody tr:visible").count() == 8
                    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                    assert overflow <= 1, "horizontal overflow {}px on {}".format(overflow, label)
                    assert not external, "Report attempted external network access: {}".format(external)
                    assert not errors, "Unexpected browser JavaScript errors: {}".format(errors)
                    assert page.locator(".report-mode").is_visible(), "Demo label hidden on {}".format(label)
                    assert "ساختگی" in page.locator(".report-mode").inner_text()
                    page.screenshot(path=str(ARTIFACTS / (label + ".png")), full_page=True)
                    if label == "desktop-1440":
                        page.locator("#search").fill("یادداشت")
                        assert page.locator("#apps tbody tr:visible").count() == 1
                        page.locator("#search").fill("nonexistent-app-zz")
                        assert page.locator("#empty").is_visible()
                        page.locator("#empty-reset").click()
                        assert page.locator("#apps tbody tr:visible").count() == 12
                        page.locator("#category-filter").select_option(label="آموزش")
                        assert page.locator("#apps tbody tr:visible").count() == 2
                        page.locator("#reset-filters").click()
                        assert page.locator("#apps tbody tr:visible").count() == 12
                        page.locator("#sort-order").select_option("installs")
                        assert page.locator("#apps tbody tr:visible").first.get_attribute("data-installs") == "335000"
                        page.locator("#theme-toggle").click()
                        assert page.locator("html").get_attribute("data-theme") == "dark"
                        assert page.locator("#theme-toggle").get_attribute("aria-pressed") == "true"
                        page.screenshot(path=str(ARTIFACTS / "desktop-dark.png"), full_page=True)

                        import_file = Path(tmp) / "browser-import.csv"
                        import_file.write_text(
                            "package_name,name,category,sub_category,installation_count,average_score,comment_count,version,last_update,source,developer_email\n"
                            'ir.example.imported,"Imported, ""quoted""",QA,Sample,42,4.8,3,1.0,2026-10-01,MYKET,ignored@example.test\n'
                            'ir.example.unsafe,"<img src=x onerror=alert(1)>",QA,Sample,7,0,0,1.0,2026-10-02,MYKET,private@example.test\n',
                            encoding="utf-8-sig",
                        )
                        page.locator("#local-data-file").set_input_files(str(import_file))
                        expect(page.locator("#local-data-status")).to_contain_text("فقط در این زبانه پردازش شد.")
                        assert page.locator("#apps tbody tr").count() == 2
                        assert 'Imported, "quoted"' in page.locator(".app-title").all_text_contents()
                        assert page.locator("img").count() == 0, "Imported text must not become executable markup"
                        assert "private@example.test" not in page.locator("body").inner_text()
                        assert "بدون بارگذاری" in page.locator(".report-mode").inner_text()
                        page.locator("#search").fill("quoted")
                        assert page.locator("#apps tbody tr:visible").count() == 1
                        page.locator("#reset-filters").click()
                        assert page.locator("#apps tbody tr:visible").count() == 2
                        page.locator("#reset-local-data").click()
                        assert page.locator("#apps tbody tr:visible").count() == 12
                        assert "ساختگی" in page.locator(".report-mode").inner_text()
                        cancelled = page.locator("#cancel-local-data")
                        page.evaluate("""() => {
                            const original = File.prototype.arrayBuffer;
                            File.prototype.arrayBuffer = function () {
                                if (this.name === "slow.csv") {
                                    return new Promise(resolve => {
                                        window.finishRead = async () => resolve(await original.call(this));
                                    });
                                }
                                return original.call(this);
                            };
                        }""")
                        page.locator("#local-data-file").set_input_files({
                            "name": "slow.csv", "mimeType": "text/csv", "buffer": import_file.read_bytes()
                        })
                        cancelled.click()
                        page.evaluate("window.finishRead()")
                        assert page.locator("#apps tbody tr").count() == 12
                        assert "لغو" in page.locator("#local-data-status").inner_text()

                        large_report = {
                            "schema_version": 1,
                            "records": [
                                {"package_name": f"test.synthetic.app_{i}", "name": f"Fixture {i:04d}",
                                 "category": "Synthetic", "average_score": 0, "comment_count": None,
                                 "installation_count": i, "download_kind": "unknown-quality",
                                 "version": None, "last_update": None, "source": "myket"}
                                for i in range(5000)
                            ]
                        }
                        page.locator("#local-data-file").set_input_files({
                            "name": "large.json", "mimeType": "application/json",
                            "buffer": json.dumps(large_report).encode("utf-8")
                        })
                        expect(page.locator("#local-data-status")).to_contain_text("فقط در این زبانه پردازش شد.")
                        assert page.locator("#apps tbody tr").count() == 25
                        page.locator("#next-page").click()
                        assert page.locator("#apps tbody tr").count() == 25
                        assert page.locator(".app-title").first.inner_text() == "Fixture 0025"
                        page.locator("#search").fill("Fixture 4999")
                        assert page.locator("#apps tbody tr").count() == 1
                        assert page.locator("#next-page").is_disabled()
                        page.locator("#reset-local-data").click()
                        assert page.locator("#apps tbody tr").count() == 12

                    if label == "desktop-1440":
                        keyboard = browser.new_page(viewport={"width": width, "height": height})
                        keyboard.goto(report.resolve().as_uri())
                        trace = []
                        for key in ("Tab", "Tab", "Shift+Tab"):
                            keyboard.keyboard.press(key)
                            trace.append(keyboard.evaluate("""() => {
                                const element = document.activeElement;
                                const style = getComputedStyle(element);
                                return {target: element.id || element.className || element.tagName,
                                        focusVisible: element.matches(':focus-visible'), outline: style.outlineStyle};
                            }"""))
                        if trace[0]["target"] == "skip-link":
                            keyboard.keyboard.press("Enter")
                            assert keyboard.evaluate("document.activeElement.id") == "overview"
                        (ARTIFACTS / "keyboard.json").write_text(json.dumps({
                            "engine": engine, "keys": ["Tab", "Tab", "Shift+Tab"], "trace": trace
                        }, indent=2), encoding="utf-8")
                        keyboard.close()
                    page.close()
            finally:
                browser.close()
    print("Visual QA PASS: seven viewports, visible demo badge, no JS errors/network/overflow, interactive filters/sort/dark mode")


if __name__ == "__main__":
    main()
