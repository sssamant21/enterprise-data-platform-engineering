# Chapter 037 lab — recover inventory movements

Use CPython 3.13.15 with SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-037
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny ledger.py
python -B ledger.py
```

Expect no indentation diagnostics, six passing tests and OK. Inspect test_gap_then_retry for the transition from two to seven to three units. In test_original_receipt, the historical response is seven while the stored balance is three. Each test closes its own in-memory database. Only the Python standard library is required and process exit completes cleanup.

[Chapter](../../chapters/037-ordering-idempotency-and-duplicate-delivery.md) · [Evidence](VALIDATION.txt)
