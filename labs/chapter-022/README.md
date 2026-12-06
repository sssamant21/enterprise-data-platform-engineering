# Reconcile a dispatch board

Use Python 3.13.15 and its standard library. From the repository root:

```sh
cd labs/chapter-022
python -B reconcile.py
python -B -m unittest -v reconcile
```

Expected output:

```text
Before: {'L7': 'behind', 'L8': 'missing'}
After: {}
Released: ['L8']
```

Six tests cover missing and stale decisions, repeatable reconstruction, an ahead-of-snapshot row, an equal-revision conflict, an extra lot and invalid state. Inspect the original BOARD after the rebuild to confirm the candidate was built separately. The fixture assumes one complete, frozen source snapshot. No external services or cleanup are required.
