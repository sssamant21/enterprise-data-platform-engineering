# Chapter 044 lab — observe replication milestones

Use CPython 3.13.15 as tested. From the repository root run:

```sh
cd labs/chapter-044
python -V
python -B -m tabnanny guarantees.py
python -B guarantees.py
```

Expect five passing tests and OK. Inspect NODES to compare the durable and applied milestones. Trace test_secondary_after_ack, then test_uncertain_outcome. Every time is simulated and every event belongs to the same operation. The fixture requires only the standard library. Process exit releases its in-memory state.

[Chapter](../../chapters/044-replication-and-read-write-guarantees.md) · [Evidence](VALIDATION.txt)
