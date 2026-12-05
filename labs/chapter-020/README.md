# Match a workload to an authorized dataset

Use Python 3.13.15 with the standard library. From the repository root:

```sh
cd labs/chapter-020
python -B classify.py
python -B -m unittest -v classify
python -B -c "from classify import *; print(evaluate(BOARD, replace(LOOKUP, max_age_s=5)))"
```

Expected baseline:

```text
release -> ['release ledger']
lookup -> ['loading board']
aggregate -> ['daily summary']
```

Six unit tests exercise the baseline, authority, freshness evidence, field and audience restrictions, and invalid limits. The last command should print ['freshness']. Try changing just the board's audience or lag and predict which rejection reasons remain. All values are synthetic declarations in memory. No cleanup or service configuration is required.
