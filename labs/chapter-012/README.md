# Project a synthetic inspection

Use Python 3.13.15 and its standard library. From the repository root:

```sh
cd labs/chapter-012
python -B inspection.py
python -B -m unittest -v inspection
```

Expected output:

```text
Inspection: I7 | readings: 2 | note: N7-v1
Mean sensor temperature: 5.0 C
```

Six tests check parent and child grain, empty versus missing arrays, repeated sensors, numeric type drift, evidence integrity and version handling. Read the evidence-repair test and predict which input must be restored before the same event can be projected again. All fixtures live in memory. No external services or cleanup are needed.
