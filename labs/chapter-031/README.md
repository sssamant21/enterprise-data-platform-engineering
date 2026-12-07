# Chapter 031 lab — replay a shipment delivery

Use CPython 3.13.15 with SQLite 3.50.4 as tested. Only the standard library is required. From the repository root run:

```sh
cd labs/chapter-031
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny ingest.py
python -B ingest.py
```

Expect no indentation diagnostics, eight passing tests and OK. Compare test_lost_ack with test_recovery. The first returns replay on retry and retains eight units. The second retries a rolled-back import and receives committed. The CSV test preserves ID 001 and a quoted multiline note.

If CSV assertions differ, inspect the fixture's CRLF bytes and newline handling. If the transaction control constant is unavailable, check the Python version. Each test closes its own in-memory database. No files are transferred and no credentials, external packages or manual cleanup are needed.

[Chapter](../../chapters/031-batch-ingestion-and-file-delivery.md) · [Evidence](VALIDATION.txt)
