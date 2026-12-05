# Hold a bad publication even when its totals match

From the repository root, use Python 3.13.15 and its standard library:

```sh
cd labs/chapter-019
python -B quality.py
python -B -m unittest -v quality
```

Expected output:

```text
Published R1: 30 cartons
Held R2: missing B, duplicate A
Published runs: ['R1']
```

Six tests exercise input lineage, offsetting errors, a corrected run, replay and run conflicts, validity, zero counts and unexpected sites. The fixture stores synthetic inputs alongside each run to make replay inspectable. It models a single shift in one process. All state disappears on exit.
