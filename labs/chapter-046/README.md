# Chapter 046 lab — snapshot-to-stream handoff

Use CPython 3.13.15 with SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-046
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny handoff.py
python -B handoff.py
```

Expect four passing tests and OK. Trace test_handoff to see A at five and C at zero after B is withdrawn. Compare test_recovery with test_duplicate to distinguish rollback from acknowledgment loss. The snapshot and token labels are synthetic. Each test closes its in-memory database. Process exit completes cleanup.

[Chapter](../../chapters/046-bulk-ingestion-and-change-streams.md) · [Evidence](VALIDATION.txt)
