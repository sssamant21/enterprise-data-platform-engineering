# Chapter 027 lab — verify an object release

Use CPython 3.13.15 as tested. Only the standard library is required. From the repository root run:

```sh
cd labs/chapter-027
python -c "import sys; print(sys.version.split()[0])"
python -B -m tabnanny objects_lab.py
python -B objects_lab.py
```

Expect no indentation diagnostics, seven passing tests and OK. The retry and restored releases each return (2, 2000), representing two lines and 2,000 cents. Compare test_corrupt with test_duplicate_id. Only the latter updates the expected digest, allowing the duplicate check to run.

If a digest differs, compare the exact UTF-8 bytes including the final newline. The fixture uses byte literals in memory. No network, credentials, external files or manual cleanup are required.

[Chapter](../../chapters/027-object-storage-and-file-formats.md) · [Evidence](VALIDATION.txt)
