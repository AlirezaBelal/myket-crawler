# Maintenance

Keep the existing protected master branch and strict checks. The historical Python 3.9 job remains a genuine test job while its context is required. Add and verify replacement Python 3.11+ contexts before separately updating Ruleset 26515148. Keep existing Windows 3.12 coverage while it is required.

At Gate F verify Security Alerts and Security Updates and disable periodic version PRs independently if authorized. Review branch ancestry before cleanup. The product site and its Pages workflow remain in service until the authorized cutover.

Before any writer upgrade, stop writers and take a SQLite online backup. Check both the source and backup with PRAGMA integrity_check. To roll back, first preserve a backup of the current data and then restore the verified snapshot with writers stopped. Use a fail-closed build for the rollback.
