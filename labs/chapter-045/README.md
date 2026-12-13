# Chapter 045 lab — route tenant orders

Use CPython 3.13.15 as tested. From the repository root run:

```sh
cd labs/chapter-045
python -V
python -B -m tabnanny routing.py
python -B routing.py
```

Expect five passing tests and OK. Inspect test_merge for the independent global-sort reference, then compare the two tenants in test_failed_shard. Orders use string IDs, so tied due slots sort lexicographically. The directory and shards are synthetic, in memory and discarded on exit. Only the standard library is required.

[Chapter](../../chapters/045-sharding-and-tenant-aware-routing.md) · [Evidence](VALIDATION.txt)
