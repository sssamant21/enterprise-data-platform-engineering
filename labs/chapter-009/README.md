# Size a plant buffer and its recovery path

Use Python 3.13.15 with the standard library. From the repository root:

```sh
cd labs/chapter-009
python -B buffer_plan.py
python -B -m unittest -v buffer_plan
```

Both demonstration rows require 3,600 MiB and leave 496 MiB of usable headroom. The 10 MiB/s forwarding case drains in 600 seconds. At 4 MiB/s, drain_seconds is None, indicating no finite catch-up at the given steady rates. Six tests cover the reference case, storage boundary, insufficient spare throughput, empty backlog, whole-second rounding and invalid inputs.

Try increasing the outage by 125 seconds. Predict the storage shortfall before evaluating estimate(4, 1025, 10, 4096). All values are whole MiB or seconds and the model starts with an empty queue. No services, credentials or cleanup are required.
