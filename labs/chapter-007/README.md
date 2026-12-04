# Consume dock status snapshots

Use Python 3.13.15 with the standard library. From the repository root:

```sh
cd labs/chapter-007
python -B dock.py
python -B -m unittest -v dock
```

Expect four decisions: applied, duplicate, applied, stale. The final line is `(3, 'closed')`. Five unit tests check optional fields, retries, out-of-order delivery, conflicting facts and malformed or unsupported messages. Compare the last two tests: both preserve the accepted view while surfacing an error. All state lives in memory and no cleanup is needed.
