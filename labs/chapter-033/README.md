# Chapter 033 lab — calculate safe Kafka restart positions

Use CPython 3.13.15 as tested. The model requires only the standard library. From the repository root run:

```sh
cd labs/chapter-033
python -V
python -B -m tabnanny offsets.py
python -B offsets.py
```

Expect no indentation diagnostics, seven passing tests and OK. Trace test_gap_in_work for checkpoints 10, 11 and 13. In test_sparse_offsets the checkpoints are 24 and 27. Compare the first unfinished offset with the maximum completed offset to diagnose any mismatch.

Each fixture models one nonempty poll per partition. No Kafka installation, credentials, network or manual cleanup is needed. All state expires with the process.

[Chapter](../../chapters/033-kafka-topics-partitions-and-consumer-groups.md) · [Evidence](VALIDATION.txt)
