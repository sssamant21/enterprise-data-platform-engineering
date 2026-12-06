# Chapter 024 lab — catalog visibility

Use CPython 3.13.15 as tested, standard library only. No network, database, credentials or persistent data required. From the repository root:

```sh
cd labs/chapter-024
python -V
python -B -m tabnanny catalog.py
python -B catalog.py
```

Expect no indentation diagnostics, five passing tests and OK. In test_repair, trace the tools listing before and after project. The source changes immediately. The listing changes only when refreshed. The second refresh leaves one entry. In test_stale_editor, check that the failed edit leaves revision 2 intact.

Each test starts with a fresh synthetic catalog. Process exit releases all state. The -B option avoids bytecode files. No cleanup command is needed.

[Chapter](../../chapters/024-document-and-key-value-database-selection.md) · [Evidence](VALIDATION.txt)
