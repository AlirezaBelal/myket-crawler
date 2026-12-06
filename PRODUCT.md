# خزشگر مایکت | Myket Crawler

Myket Crawler reviews app metadata stored in a local SQLite database. The offline release provides a fictional demo, a standalone Persian RTL report, and CSV and versioned JSON exports. Live collection is disabled before a Selenium driver can be created.

## Offline use

Follow the [installation guide and demo](README.md#try-it-offline) or the [Persian quickstart](QUICKSTART.fa.md). Open the generated HTML file directly in the browser. The report supports search, filtering, sorting, pagination, and import/reset for local CSV and JSON. No account or outbound request is needed to use it.

The shared SQLite compound key and the 10-column UTF-8 BOM CSV format are preserved. Export writes are guarded against database and sidecar aliases. Exports omit developer phone and email fields. Keep source databases private, as historical records may still contain contact fields. The demo is fictional.

## Boundaries and verification

- The browser report is capped at 1,000 records, with a default of 500. The importer accepts up to 5 MiB and 5,000 rows.
- The retained navigation budget counts application-level Selenium navigations. It does not measure HTTP subrequests or redirects. Live operations are gated off.
- Historical provenance, live access permission, redistribution permission, and current live DOM compatibility are inconclusive.
- The Windows WebKit first-Tab discrepancy remains open. Actual Safari, assistive technology, and native 200% zoom in Firefox/WebKit were not verified. The automated checks do not certify WCAG conformance.
- A legacy writer replacing the identical value cannot be distinguished from an unchanged observation. See the [observation contract](MAINTENANCE.md#observation-contract).

For launch commands and the offline test matrix, see the [README](README.md). For the public project summary, see the [portfolio](https://alirezabelal.ir/work/lab/myket-crawler/).
