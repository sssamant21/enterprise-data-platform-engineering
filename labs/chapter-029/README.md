# Chapter 029 lab — transactional outbox

Use CPython 3.13.15 and SQLite 3.50.4 as tested. Only the standard library is required. From the repository root run:

```sh
cd labs/chapter-029
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny outbox.py
python -B outbox.py
```

Expect no indentation diagnostics, six passing tests and OK. Trace test_lag_and_repair to see the two independent commits. In test_duplicate the affected row count falls from one to zero. In test_withdrawal the destination retains (2, None) after the older event arrives.

If the UPSERT syntax fails, check the SQLite version linked to Python. Each test uses independent in-memory databases closed during unittest cleanup. No broker, credentials, network or manual cleanup is required.

[Chapter](../../chapters/029-polyglot-persistence-versus-consolidation.md) · [Evidence](VALIDATION.txt)
