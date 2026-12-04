# Warehouse workload lab

From the repository root, use Python 3.13.15 with standard-library SQLite (tested with SQLite 3.50.4).

```sh
cd labs/chapter-004
python -B warehouse.py
python -B -m unittest -v warehouse
```

Expect `Available A: 6` and `Shipped: [('A', 4), ('B', 2)]`, followed by four passing tests. The report groups the complete synthetic ledger. It has no time filter. To explore a shortage, change the second shipment in a scratch copy to nine B and rerun. Predict which call raises an error and why the report is never printed. Each run uses new in-memory tables and closes its connection. No cleanup is required.
