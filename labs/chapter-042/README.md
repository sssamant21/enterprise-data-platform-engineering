# Chapter 042 lab — verify a dispatch projection

Use CPython 3.13.15 and SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-042
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny workload.py
python -B workload.py
```

Expect four passing tests and OK. Compare queue() with reference(), then inspect test_line_change for the expected five-piece order. In test_rollback a synthetic interruption occurs before the card write. Both read paths must still show west/A as open. Each test closes its own in-memory database. Only the standard library is required and process exit completes cleanup.

[Chapter](../../chapters/042-workload-driven-schema-design.md) · [Evidence](VALIDATION.txt)
