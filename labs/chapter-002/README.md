# Chapter 002 lab — Evaluate a board-read contract

Use Python 3.13.15 and the standard library. From the repository root run:

```sh
cd labs/chapter-002
python -B contract.py
python -B -m unittest -v contract
```

Predict which sample spends more than its allowance of ten failed reads. The program reports `990/1000 good reads: PASS` and `989/1000 good reads: FAIL`. Four unit tests exercise the boundaries. Change one slow observation to a fast, stale observation and predict the result again. The same operation still fails. All observations live in memory. The commands use no external services and leave no generated files.
