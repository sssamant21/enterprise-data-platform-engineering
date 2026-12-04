# Search, cache and restore a synthetic manual

Use Python 3.13.15 and its standard library. From the repository root:

```sh
cd labs/chapter-005
python -B read_paths.py
python -B -m unittest -v read_paths
```

Expected output from the first command:

```text
Index before refresh: []
First and second read: miss hit
Restored revision 1: amber valve
```

The second command runs five tests. Inspect the corruption test: the lookup key exists, yet the bytes belong to the wrong revision. Predict the exception before reading the assertion. Compare it with the missing-object case. All fixtures are synthetic and live in memory. Both commands finish without writing data files.
