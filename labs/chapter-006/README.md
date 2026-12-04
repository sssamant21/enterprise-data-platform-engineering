# Review a synthetic ticket lifecycle

From the repository root, use Python 3.13.15 and its standard library.

```sh
cd labs/chapter-006
python -B lifecycle.py
python -B -m unittest -v lifecycle
```

Expected example output:

```text
Ticket T17: eligible for review
After hold: held
Outstanding: ['backup', 'index']
```

Six tests cover the calendar boundary, a new hold, unknown hold status, missing or invalid closure, partial receipts and scope mismatch. Trace the partial-evidence test: predict the effect of a receipt from version 2 when the request names version 3. This fixture holds one ticket in memory. A production receipt would also identify its tenant, record, request and destination. No files or services need cleanup.
