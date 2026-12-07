# Chapter 030 lab — reproduce a storage decision

Use CPython 3.13.15 as tested. The standard library is sufficient. From the repository root run:

```sh
cd labs/chapter-030
python -V
python -B -m tabnanny selection.py
python -B selection.py
```

Expect no indentation diagnostics. The first four lines show replica at 0 and 324 incremental monthly orders, both candidates at 325 and specialist at 326. Expect seven passing tests and OK.

For a sensitivity check in the same directory run:

```sh
python -B -c "from selection import *; print(shortlist((replace(SHARED, order_p99=149), REPLICA, SPECIALIST)))"
```

Expect ['shared']. If your result differs, check the strict latency thresholds and whether setup cost was counted once. Percentages use a 0–100 scale. fresh_pct is the percentage of edits visible within five seconds.

All inputs are synthetic and in memory. No services, packages, credentials or cleanup commands are needed.

[Chapter](../../chapters/030-architecture-decision-records-and-selection-lab.md) · [Evidence](VALIDATION.txt)
