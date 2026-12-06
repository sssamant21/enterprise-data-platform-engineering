# Chapter 026 lab — reproducible financial releases

Use CPython 3.13.15 and SQLite 3.50.4 as tested. Only the standard library is required. From the repository root run:

```sh
cd labs/chapter-026
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny analytics.py
python -B analytics.py
```

Expect no indentation diagnostics, six passing tests and OK. Inspect test_correction for November's change from 2,000 to 1,700 cents. In test_day_change the daily amounts become 900 and 1,200. The failed publication must leave November at 2,000.

If the window function fails, check the linked SQLite version. Each test starts with a new in-memory database. Connections close during unittest cleanup. No persistent data, credentials, network or manual cleanup are required.

[Chapter](../../chapters/026-analytical-warehouse-and-lakehouse-selection.md) · [Evidence](VALIDATION.txt)
