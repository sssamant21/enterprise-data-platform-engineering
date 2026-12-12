# Chapter 038 lab — reconcile a redrive

Use CPython 3.13.15 with SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-038
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny redrive.py
python -B redrive.py
```

Expect five passing tests and OK. In test_redrive, compare B before and after enabling version 2. In test_equal_totals, observe that eight applied units still produce two discrepancies. Each test closes its in-memory database. Only the standard library is required and process exit completes cleanup.

[Chapter](../../chapters/038-replay-dead-letters-and-reconciliation.md) · [Evidence](VALIDATION.txt)
