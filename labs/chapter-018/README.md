# Query one service day at two knowledge cut-offs

Use Python 3.13.15 and its standard library. From the repository root:

```sh
cd labs/chapter-018
python -B history.py
python -B -m unittest -v history
```

Expect 120 cents/carton for February 1 as known on February 1, and 150 for the same service as known on February 10. Six tests cover restatement, unchanged days, absent coverage, exclusive ends, replay, conflicting publications, backdating and atomic rejection of overlaps. Inspect the conflicting-edition test to see how the prior view survives a failed attempt. The ledger is synthetic and in memory; no cleanup is required.
