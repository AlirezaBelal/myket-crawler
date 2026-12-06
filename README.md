<img src="src/assets/myket-mark.svg" width="40" height="40" alt="">

# خزشگر مایکت | Myket Crawler

**Offline Python software for reviewing local app metadata in SQLite and an interactive Persian report.**

[Source repository](https://github.com/AlirezaBelal/myket-crawler) · [Portfolio overview](https://alirezabelal.ir/work/lab/myket-crawler/) · [راهنمای سریع فارسی](QUICKSTART.fa.md)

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


Myket Crawler runs on your computer. It is an independent project, not an official Myket service.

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

Reports are standalone Persian RTL HTML with search, category filtering, sorting, and theme controls. Exports are written atomically and omit developer phone and email fields. Raw SQLite data may contain optional developer contacts; keep it private and assess obligations before sharing.

## Supported behavior

- Review app data offline using search, filtering, sorting and pagination.
- Import CSV or versioned JSON in the local report.
- Export SQLite records to CSV and JSON.
- Run a fictional demo with Python 3.11 or newer.

Live collection, historical provenance, redistribution and current live DOM compatibility are outside the verified offline scope.

## Documentation and development

- [Product scope, safety contract, and known limitations](PRODUCT.md)
- [Persian quickstart](QUICKSTART.fa.md)
- [Product roadmap](ROADMAP.md)
- [MIT license](LICENSE)

Run the offline checks:

```bash
python -m compileall -q src tests
python -m unittest discover -s tests -v
node --test tests/test_report_import.cjs
```

CI uses local fixtures and never runs live smoke.

## Project layout

```text
src/                  Python CLI, Selenium adapter, parser, SQLite, local reports
tests/                Offline regression, importer and visual checks
scripts/              Local launch helpers
data/                 Ignored local databases and generated reports
```

Development is in maintenance mode. The former standalone project site has been retired. The portfolio overview and repository are the public entry points.

Licensed under [MIT](LICENSE).
