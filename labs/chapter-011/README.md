# Reconcile a shortage report against its owners

From the repository root use Python 3.13.15 and its standard library:

```sh
cd labs/chapter-011
python -B ownership.py
python -B -m unittest -v ownership
```

Expected example output:

```text
Published shortage: 4
analytics: refresh and reconcile
Rebuilt shortage: 2
```

Six tests cover a reconciled value, an upstream correction, a transformation error, unavailable source history, incompatible line identities, invalid units and overshipment. Compare the upstream-correction and transformation-error tests. Both start with a disputed number, but only the first changes an input revision. All records are synthetic and in memory. No cleanup is required.
