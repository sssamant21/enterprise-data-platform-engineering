# Chapter 048 lab — historical price lookup

Use CPython 3.13.15 and SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-048
python -c "import sys,sqlite3; print(sys.version.split()[0],sqlite3.sqlite_version)"
python -B -m tabnanny history.py
python -B history.py
```

Expect six passing tests and OK. Compare test_as_reported and test_corrected for the two day 7 answers. Inspect test_later_effective_boundary for the day 10 transition. All fixtures use synthetic in-memory data. Each test closes its database and process exit completes cleanup.

[Chapter](../../chapters/048-historical-updates-and-online-retrieval.md) · [Evidence](VALIDATION.txt)
