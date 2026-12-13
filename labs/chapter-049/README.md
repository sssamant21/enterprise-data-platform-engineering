# Chapter 049 lab — calculate recovery capacity

Use CPython 3.13.15 as tested. From the repository root run:

```sh
cd labs/chapter-049
python -V
python -B -m tabnanny capacity.py
python -B capacity.py
```

Expect five passing tests and OK. Compare test_recovery with test_retry_load and inspect the backlog after 20 seconds of recovery. test_error_budget checks both twice-normal budget consumption and an empty observation window. All inputs are synthetic. Only the standard library is required and process exit completes cleanup.

[Chapter](../../chapters/049-performance-ha-and-monitoring.md) · [Evidence](VALIDATION.txt)
