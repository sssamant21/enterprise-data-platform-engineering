# Chapter 036 lab — test shipment readers

Use Python 3.13.15 and jsonschema 4.26.0. In an isolated Python environment, run from the repository root:

```sh
cd labs/chapter-036
python -m pip install jsonschema==4.26.0
python -B -m tabnanny compatibility.py
python -B compatibility.py
```

Expect the dependency version, six passing tests and OK. Inspect the four combinations in test_rolling_upgrade. Change allow_extra to False on V1 in a working copy and rerun. The rolling-upgrade assertion should fail on the new payload. Restore the original flag to return to the recorded baseline. All records are synthetic and in memory. Discard the isolated environment after use.

[Chapter](../../chapters/036-schema-evolution-and-compatibility.md) · [Validation](VALIDATION.txt)
