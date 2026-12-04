# Reconcile an inventory snapshot

From the repository root, use Python 3.13.15 with its standard library:

```sh
cd labs/chapter-003
python -B snapshot.py
python -B -m unittest -v snapshot
```

Expect `On hand: 73 each` and six passing tests. The fixture fixes one SKU and one instant. Try a different packaging version without editing the fixture:

```sh
python -B -c "from snapshot import *; print(total_each(SITES, [('north', 4, 'case-v2'), ROWS[1]]))"
```

Expect 65. Compare the missing-site and reported-zero cases in the tests. A rejected batch publishes no result. Correct the inputs and replay the complete scope. All data lives in memory and the commands require no cleanup.
