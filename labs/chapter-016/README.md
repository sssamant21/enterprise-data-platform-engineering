# Rebuild a bounded dispatch card

Use Python 3.13.15 and its standard library. From the repository root:

```sh
cd labs/chapter-016
python -B dispatch.py
python -B -m unittest -v dispatch
```

Expected output:

```text
Total scans: 3
Embedded stations: ['sort', 'dock']
```

Six tests cover a bounded display, total count, replay, conflicting input, missing sequence and repair, parcel isolation, empty input and an invalid display limit. Compare the replay and conflict tests: a repeated identity is acceptable only when it carries the same fact. All fixtures are synthetic and in memory. No cleanup is required.
