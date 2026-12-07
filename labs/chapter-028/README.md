# Chapter 028 lab — session reads under replica lag

Use CPython 3.13.15 as tested. Only the standard library is required. From the repository root run:

```sh
cd labs/chapter-028
python -V
python -B -m tabnanny replicas.py
python -B replicas.py
```

Expect no indentation diagnostics, seven passing tests and OK. Compare test_exact_deadline at 75 and 74 ms. In test_partition, remote_ms=None removes the route. In test_catch_up_and_reordering the replica catches up and ignores a delayed old snapshot. The lost-reply test retries the same intent after commit.

Times are fixed model inputs. Test suite runtime measures Python execution only. Each test uses fresh in-memory state. No external files, services, credentials or cleanup commands are required.

[Chapter](../../chapters/028-consistency-availability-and-latency-trade-offs.md) · [Evidence](VALIDATION.txt)
