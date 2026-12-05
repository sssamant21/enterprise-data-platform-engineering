# Evaluate a synthetic recovery drill

From the repository root use Python 3.13.15 with the standard library:

```sh
cd labs/chapter-013
python -B drill.py
python -B -m unittest -v drill
```

Expected output:

```text
Public board: ['loss exceeds target']
Sealed bids: ['restore destination outside approved scope']
```

Six tests cover independent findings, exact boundaries, absent evidence, invalid duration and a corrected destination. The audience field documents intended readers. The code compares named destinations supplied by the contract and does not grant access or check live identities. Run the corrected-drill test alongside the restricted-route test and identify the one input that changes. No external resources or cleanup are required.
