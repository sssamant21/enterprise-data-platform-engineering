# Chapter 041 lab — query and update an order document

Use CPython 3.13.15 with JSON-enabled SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-041
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny documents.py
python -B documents.py
```

Expect five passing tests and OK. Inspect test_total to see how json_each expands the array. Both the orders table and json_each expose an id column, so the query qualifies orders.id. For the conditional write, trace the revision predicate and rowcount after each invocation. Each test closes its own in-memory database. Only the Python standard library is required and process exit completes cleanup.

[Chapter](../../chapters/041-document-database-fundamentals.md) · [Evidence](VALIDATION.txt)
