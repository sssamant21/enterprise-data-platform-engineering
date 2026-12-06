# Chapter 025 lab — search quality and freshness

Use CPython 3.13.15 with SQLite 3.50.4 and FTS5 enabled as tested. No external service, credentials or packages are required. From the repository root:

```sh
cd labs/chapter-025
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny search_lab.py
python -B search_lab.py
```

Expect no indentation diagnostics, six passing tests and OK. The term query returns IDs 1 and 2, the phrase returns 1, and pump returns 1 and 4. The last pair gives precision and recall of 0.5 each. The refresh test observes no red match before synchronization and ID 1 afterward.

If SQLite reports no such module: fts5, use a Python build linked to an FTS5-enabled SQLite. For ranking differences, compare versions, tokenization, fixture and tie order before changing assertions. Each test closes its own in-memory database. No manual cleanup is necessary.

[Chapter](../../chapters/025-search-engine-selection.md) · [Evidence](VALIDATION.txt)
