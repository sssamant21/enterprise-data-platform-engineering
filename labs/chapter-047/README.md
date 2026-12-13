# Chapter 047 lab — retrieve an immutable archive version

Use CPython 3.13.15 as tested. From the repository root run:

```sh
cd labs/chapter-047
python -V
python -B -m tabnanny archive.py
python -B archive.py
```

Expect five passing tests and OK. Compare test_integrity and test_control_total. The former changes the pinned bytes, while the latter preserves the bytes and changes the independent expected count. In test_preview observe how verification, day cutoff and hold status affect the read-only result. Only the standard library is required. All state is in memory and process exit completes cleanup.

[Chapter](../../chapters/047-operational-data-lifecycle-and-archive-catalog.md) · [Evidence](VALIDATION.txt)
