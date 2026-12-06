# Trace a local transaction and an independent relay

From the repository root, use Python 3.13.15 and its standard-library SQLite module, tested with SQLite 3.50.4.

```sh
cd labs/chapter-021
python -B boundary.py
python -B -m unittest -v boundary
```

Expected output:

```text
Committed lots: 1
Visible before relay: 0
Visible after relay: ['L7']
```

Four tests exercise an interrupted local transaction, board outage and recovery, lost acknowledgement and two distinct lots. Compare the rollback test with the outage test. Only the latter leaves a committed obligation to deliver. All data lives in memory. Each connection closes on completion.
