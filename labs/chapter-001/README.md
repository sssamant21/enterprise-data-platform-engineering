# Lab 001 — Workload classification and logical data tiering

Use synthetic data only. Run with Python 3.10+; no packages or network access are needed.

```sh
python capacity.py
python capacity.py --total-tb 50 --history-years 10 --online-years 3 --historical-active-fraction 0.1
python -m unittest -v test_capacity.py
```

Default expected result: 10.00 TB recent, 0.00 TB older-but-active, 40.00 TB archived and 10.00 TB total online. The second scenario should show 15.00 TB recent, 3.50 TB older-but-active, 31.50 TB archived and 18.50 TB total online. This model assumes uniform annual growth, decimal TB, and no compression, replicas, indexes or operational overhead.

Classify each synthetic request: retrieve patient timeline (operational); book an appointment atomically (transactional); find a clinical note by text (search); calculate annual population metrics (analytical); retrieve a seven-year-old PDF (object retrieval, possibly operational). Explain which data is authoritative, and why age alone does not determine workload category.

No changes to a database are made. Cleanup: no persistent external resources were created. Python may create local `__pycache__` files, which can be removed if desired.
