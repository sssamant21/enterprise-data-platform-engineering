# Compare dispatch-board designs

Use Python 3.13.15 and its standard library. From the repository root:

```sh
cd labs/chapter-010
python -B decision.py
python -B -m unittest -v decision
```

The demonstration selects replica at 10 seconds of allowed source age and projection at 30 seconds. Six tests exercise the baseline, a changed requirement, exact thresholds, absent evidence, ties, infeasibility and invalid measurements. Try `python -B -c "from decision import *; print(cheapest(OPTIONS, 200, 24))"` to locate the crossover. Expected result: ['projection'].

All prices and measurements are synthetic. The script evaluates supplied evidence in memory and creates no resources.
