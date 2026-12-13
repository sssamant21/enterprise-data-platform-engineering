# Chapter 040 lab — from landing file to receiving report

Use CPython 3.13.15 with SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-040
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny pipeline.py
python -B pipeline.py
```

Expect five passing tests and OK. To isolate recovery, run `python -B -m unittest -v pipeline.Pipeline.test_rollback_and_restart`. Inspect report() to see how the test checks publication from another connection. SQL SUM over an empty table returns null, represented by None in Python.

The standard library supplies all dependencies. Tests use a writable temporary directory for synthetic files and close database connections before automatic cleanup. If opening a file fails, verify temporary-directory access.

[Chapter](../../chapters/040-end-to-end-ingestion-lab.md) · [Evidence](VALIDATION.txt)
