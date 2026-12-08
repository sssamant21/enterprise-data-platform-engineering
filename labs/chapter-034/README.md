# Chapter 034 lab — replay synthetic row changes

Use CPython 3.13.15 with SQLite 3.50.4 as tested. Only the standard library is required. From the repository root run:

```sh
cd labs/chapter-034
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny cdc.py
python -B cdc.py
```

Expect no indentation diagnostics, seven passing tests and OK. Compare test_snapshot_and_tail with test_delete_and_tombstone. Zero units remains visible. Withdrawal hides the row and a later null value advances only the checkpoint. In test_rollback, the interrupted transaction leaves position 1 and eight units intact.

The supplied sequence numbers are consecutive fixture IDs. Real LSNs and Kafka offsets can have gaps. The code consumes simplified records and assumes one ordered stream. If transaction control is unavailable, check the Python version. Each test closes its own in-memory database. No services, credentials, files to remove or network access are required.

[Chapter](../../chapters/034-source-native-cdc-and-debezium.md) · [Evidence](VALIDATION.txt)
