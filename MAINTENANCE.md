# Maintenance

Keep the existing protected master branch and strict checks. The historical Python 3.9 job remains a genuine test job while its context is required. Add and verify replacement Python 3.11+ contexts before separately updating Ruleset 26515148. Keep existing Windows 3.12 coverage while it is required.

At Gate F verify Security Alerts and Security Updates and disable periodic version PRs independently if authorized. Review branch ancestry before cleanup. The product site and its Pages workflow remain in service until the authorized cutover.

Before any writer upgrade, stop writers and take a SQLite online backup. Check both the source and backup with PRAGMA integrity_check. To roll back, first preserve a backup of the current data and then restore the verified snapshot with writers stopped. Use a fail-closed build for the rollback.

## Observation contract

The existing table and compound key remain unchanged. The additive metadata table stores the latest accepted observation per field. Missing inputs leave stored values and metadata intact. Invalid or unknown inputs can be recorded when the field has no known value and no prior accepted observation. Blank text is observed independently and cannot clear an existing value unless the caller explicitly requests removal. A supplied empty tag list clears tags; missing tags leave them untouched. Zero is valid. For the same UTC instant, the previously accepted observation wins. Identity is immutable, and new writes do not collect or replace historical contact values.

Fingerprints bind field metadata to SQLite values. A legacy writer replacing the same key with a different value invalidates the corresponding metadata. Readers treat legacy download counts as having unknown quality. Old metadata without a fingerprint is unverified. A legacy rewrite to an identical value cannot be distinguished from an unchanged value.

New price observations preserve the original integer amount and unit (IRR, IRT, or free) in the verified metadata record. The legacy `price` column remains an integer-toman projection when exact, including zero. It stays empty for fractional toman values. Values written by legacy CafeBazaar software are preserved with unverified units. `source_local_date` stores the Gregorian ISO calendar date of the source observation in Tehran, independently of the UTC observation timestamp.

For a new price observation the parser and model use the same validated projection.
An omitted legacy price is derived. A supplied legacy value, including explicit
NULL, must match that projection. Negative values, Boolean values and amounts
above 2⁵³−1 are rejected. Unavailable observations cannot carry an amount or
currency. A legacy-only integer is accepted with unknown quality. A price
contract error is raised before SQLite can write any part of the observation.
