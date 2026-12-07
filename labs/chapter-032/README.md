# Chapter 032 lab — replay synthetic loading scans

Use CPython 3.13.15 with SQLite 3.50.4 as tested. Only the standard library is required. From the repository root run:

```sh
cd labs/chapter-032
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny consumer.py
python -B consumer.py
```

Expect no indentation diagnostics, six passing tests and OK. In test_boundary_and_late the rows are (0, 5, 2) and (300, 5, 1), each representing window start in seconds, units and revision. Compare the replay outcomes in test_recovery and test_lost_ack.

If the transaction control constant is missing, check the Python version. The fixture covers one UTC day and uses in-memory databases closed during test cleanup. No broker, credentials, network or manual cleanup is required.

[Chapter](../../chapters/032-streaming-and-event-driven-integration.md) · [Evidence](VALIDATION.txt)
