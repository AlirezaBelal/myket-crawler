<img src="src/assets/myket-mark.svg" width="40" height="40" alt="">

# خزشگر مایکت | Myket Crawler

**A local Python and Selenium tool for collecting permitted public Myket app metadata into SQLite.**

[Product website](https://alirezabelal.ir/myket-crawler/) · [Source repository](https://github.com/AlirezaBelal/myket-crawler) · [Portfolio overview](https://alirezabelal.ir/work/lab/myket-crawler/) · [راهنمای سریع فارسی](QUICKSTART.fa.md)

## Offline operation

Python 3.11 or newer is the supported target for the offline release. Live collection is disabled pending verified provider authorization. The retained Selenium engine is exercised with local fixtures.

```sh
python -m pip install -r requirements.txt
python src/main.py --demo --db demo.db
python src/main.py --db demo.db --report report.html
python src/main.py --db demo.db --export-csv apps.csv
python src/main.py --db demo.db --export-json apps.json
```

Open the HTML directly in a browser. The report includes up to 500 records by default and has a 1,000-row cap. Local CSV and JSON imports accept up to 5 MiB and 5,000 rows. Exported CSV retains the ten-column UTF-8 BOM contract. Versioned JSON uses `schema_version: 1` and includes download quality.

[Security](SECURITY.md) · [Privacy](PRIVACY.md) · [Maintenance](MAINTENANCE.md) · [Changelog](CHANGELOG.md)


Myket Crawler runs on your computer. It is an independent project, not an official Myket service. The hosted product website documents the software; it does not run a crawler, accept datasets, or connect to the marketplace.

## Try it offline

Requires Python 3.11 or newer. The demo creates 12 fictional app records in a local SQLite database and a Persian right-to-left report. It does not launch Selenium or make a network request.

```bash
git clone https://github.com/AlirezaBelal/myket-crawler.git
cd myket-crawler
```

Create an environment and install dependencies:

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe src\main.py --demo
```

**macOS or Linux**

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python src/main.py --demo
```

Open `data/demo-report.html`. To use a different output path on a later demo run, provide a new database path, such as `--db data/demo-2.db`. The demo will not overwrite an existing default database.

## Live collection policy

Live collection returns a controlled refusal before starting Chrome. The engine retains a hard cap of 100 attempted Selenium navigations per run, including failed attempts. This cap excludes browser subresources and HTTP redirects.

## Local outputs

Generate an offline report or a spreadsheet-safe CSV from a database you control:

```bash
python src/main.py --db data/my-run.db --report data/my-report.html
python src/main.py --db data/my-run.db --export-csv data/my-apps.csv
```

Reports are standalone Persian RTL HTML with search, category filtering, sorting, and theme controls. Exports are written atomically and omit developer phone and email fields. Raw SQLite data may contain optional developer contacts; keep it private and assess obligations before sharing. The hosted product website is documentation, not an online analytics tool.

## Supported behavior

- Selenium browser navigation for public app or game listings, when deliberately invoked.
- Category, subcategory, app-count, and navigation limits.
- Package validation, duplicate handling, failure-aware stopping, and SQLite persistence.
- Offline synthetic demo, local HTML report, and CSV export.
- Python 3.11+ support, with deterministic tests on Ubuntu and Windows in GitHub Actions.

Myket markup and access conditions can change. The collector is best-effort and does not promise exhaustive coverage. Never bypass authentication, CAPTCHA, rate limits, or anti-bot controls.

## Documentation and development

- [Product scope, safety contract, and known limitations](PRODUCT.md)
- [Persian quickstart](QUICKSTART.fa.md)
- [Product roadmap](ROADMAP.md)
- [MIT license](LICENSE)

Run the offline checks:

```bash
python -m compileall -q src tests
python -m unittest discover -s tests -v
node --test tests/test_report_import.cjs tests/test_product_site.mjs
```

CI uses local fixtures and never runs live smoke.

## Project layout

```text
src/                  Python CLI, Selenium adapter, parser, SQLite, local reports
tests/                Offline regression, importer, product-site and visual checks
site/                 Static product website published through GitHub Pages
scripts/              Local launch helpers
data/                 Ignored local databases and generated reports
```

The Pages site uses only local static assets and browser navigation to public documentation links. It adds no telemetry, analytics, runtime package, or backend.

Licensed under [MIT](LICENSE).
