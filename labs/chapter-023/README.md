# Chapter 023 lab — fixed-slot bookings

Use CPython 3.13.15 with SQLite 3.50.4 as tested. Only the standard library is required. Use a writable local temporary directory. No server, network, credentials or input files are needed.

From the repository root run:

```sh
cd labs/chapter-023
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B selection.py
```

Expect six tests and OK. Each test creates a fresh file, enables foreign keys on both connections and uses zero lock wait. The writer test deliberately holds A open, checks B's busy result, commits A and retries B. The collision test instead checks that A remains the sole owner. The rollback test checks visibility before rollback and availability afterward.

If results differ, record both versions and verify that the temporary directory supports local file locking. Connections close before temporary directories are removed by unittest cleanup. No manual database cleanup is needed after normal execution.

[Chapter 023](../../chapters/023-relational-database-selection.md) · [Recorded run](VALIDATION.txt)
