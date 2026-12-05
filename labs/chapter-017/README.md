# Exercise a writer/reader compatibility matrix

Use Python 3.13.15 with its standard library. From the repository root:

```sh
cd labs/chapter-017
python -B contracts.py
python -B -m unittest -v contracts
```

Expected output:

```text
parcel.weighed.v1 -> 1250000 mg
parcel.weighed.v1 -> 1250000 mg
parcel.weighed.v2 -> 1250500 mg
```

Seven tests cover additive fields, historical replay, fractional-gram precision, rejection by an old reader, invalid values, a mislabeled payload and equivalent physical quantities. Compare the new-precision and equivalence tests: their v2 inputs differ by 500 mg. The fixture uses decoded Python dictionaries and in-memory results. No cleanup is needed.
