# Normalize a synthetic two-line order

From the repository root use Python 3.13.15 and its standard-library sqlite3 module, tested with SQLite 3.50.4.

```sh
cd labs/chapter-015
python -B orders.py
python -B -m unittest -v orders
```

Both summary lines print (2, 1300), meaning two order lines totaling 1,300 cents. Six tests exercise join cardinality, catalog and buyer updates, uniqueness, foreign keys and rollback when one line in a batch is invalid. In the price-change test, compare the view's current list price with the total computed from agreed prices. The database is created in memory and each connection closes on completion.
