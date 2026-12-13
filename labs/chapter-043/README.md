# Chapter 043 lab — inspect a dispatch queue plan

Use CPython 3.13.15 and SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-043
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny plans.py
python -B plans.py
```

Expect three passing tests and OK. In the plan output find the sort after adding by_filter. Compare with the covering queue index. If a newer SQLite release chooses a different plan, record its version and inspect the projection and key order. The fixture compares actual result rows with an independent calculation. Each test closes its in-memory database and process exit completes cleanup.

[Chapter](../../chapters/043-indexing-and-query-plans.md) · [Recorded plans](VALIDATION.txt)
