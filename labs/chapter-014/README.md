# Resolve a facility alias at the shipment date

From the repository root, use Python 3.13.15 and its standard library:

```sh
cd labs/chapter-014
python -B identity.py
python -B -m unittest -v identity
```

Expected output:

```text
2026-06-30 dispatch/007 -> F-A
2026-07-01 dispatch/007 -> F-B
2026-06-30 billing/007 -> F-C
```

Six tests cover reassignment boundaries, issuer scope, multiple aliases, unresolved lookups, overlapping assignments and invalid intervals. Compare dispatch/007 with dispatch/7 before changing any normalization rule. The fixture contains synthetic records and builds its index in memory. No cleanup is required.
