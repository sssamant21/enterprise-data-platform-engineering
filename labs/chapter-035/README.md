# Chapter 035 lab — publish a net inventory change

Use CPython 3.13.15 and SQLite 3.50.4 as tested. From the repository root run:

```sh
cd labs/chapter-035
python -B -m tabnanny publish.py
python -B publish.py
```

Expect five passing tests and OK. Compare test_net_change (one publication row) with test_two_intervals (four rows). In test_rollback_and_recovery, inspect the empty publication and checkpoint zero after interruption, then the two rows after retry. Each test closes its in-memory database. The Python standard library suffices and process exit completes cleanup.

[Chapter](../../chapters/035-snowflake-change-publication-patterns.md) · [Recorded results](VALIDATION.txt)
