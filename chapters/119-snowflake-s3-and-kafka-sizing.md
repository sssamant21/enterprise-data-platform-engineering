# Chapter 119 — Snowflake, S3 and Kafka sizing

**Draft · 55 minutes including the lab**  
[Chapter 118](118-redis-sizing.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier wants parcel events searchable in its analytics warehouse within seven minutes. The team proposes loading once a minute to be safe. Would a five-minute batch meet the same deadline? How much Kafka history, S3 storage and Snowflake compute would either schedule require?

## Learning objectives

Translate one workload into three capacity budgets, distinguish average retention demand from peak throughput, evaluate batch timing against a freshness objective and estimate catch-up time after an interruption.

You need the workload and forecasting concepts from Chapters 113–114 and familiarity with partitions, object storage and SQL warehouses. The model uses Apache Kafka 4.0 concepts, Amazon S3 general purpose buckets and a single Snowflake virtual warehouse performing scheduled bulk loads.

## Follow one event through the pipeline

The producer sends a synthetic tracking event to Kafka. A consumer group reads the topic and writes compressed files to S3. A scheduled loader selects completed files and loads them into Snowflake. A reconciliation step checks the load before making the batch visible.

Each stage has its own unit of work. Kafka retains log bytes and distributes ordered partitions. S3 stores objects and serves requests. Snowflake consumes compute while processing files and executing queries. An event can occupy different numbers of bytes at every stage. Measure those conversions with representative payloads and the intended encoding.

| Boundary | Synthetic assumption | Evidence to collect in a trial |
|---|---|---|
| Producer to Kafka | 4 MiB/s average, 12 MiB/s peak before replication | Compressed log growth and busiest partition rate |
| Kafka to S3 | Files occupy half the Kafka bytes | Completed object bytes divided by source bytes for the same offsets |
| S3 to Snowflake | 30 seconds of warehouse runtime per batch | Resume, queue, execution and commit timestamps |
| Publication | 420 seconds maximum event age | Event creation to first successful query of the published batch |

One MiB is 2²⁰ bytes and one GiB is 1,024 MiB. The exercise assumes steady average flow for storage and file counts. It uses peak flow for throughput. Check sustained bursts separately because they can change both budgets.

## Kafka — partitions, copies and replay

A benchmark of the intended message mix gives a hypothetical planning budget of 3 MiB/s per partition. At 12 MiB/s, balanced traffic requires at least four partitions. The service also wants six active consumers in one conventional consumer group. Each partition has one assigned reader in that group at a time, so start with six partitions.

Averages can mislead here. If one routing key contributes 40% of peak traffic, its partition receives at least 4.8 MiB/s. Adding partitions while retaining that key's single-partition ordering cannot bring its contribution below 3 MiB/s. Revisit the required ordering boundary or raise the measured capacity of that path.

Assume a delete-policy topic with 48 hours of history, no tiered storage and replication factor three. The [Kafka 4.0 design documentation](https://kafka.apache.org/40/design/design/) describes partition replication. Count the primary log volume once and multiply by the total number of copies.

```text
one copy = 4 MiB/s × 3,600 s/h × 48 h ÷ 1,024 = 675 GiB
all copies = 675 × 3 = 2,025 GiB
```

This is a retained payload estimate. Budget separately for indexes, segment boundaries, delayed cleanup, reassignment and free space. With three brokers each holding one copy of every partition, each holds about 675 GiB of payload. Restoring three distinct broker copies after losing a broker requires another eligible broker.

Review [Kafka topic retention settings](https://kafka.apache.org/40/configuration/topic-level-configs/). A byte limit applies per partition. A busy partition can exhaust its byte allowance before the intended replay interval. Monitor the oldest available offsets and verify coverage during a burst. Test broker disk and network throughput with replication, consumer reads and recovery active together.

## S3 — storage and object counts

The synthetic writer emits 2 MiB/s after transforming the Kafka stream. At steady state that gives 168.75 GiB per day and **5,062.5 GiB over 30 days**. This assumes one retained copy of each output object. Account separately for [S3 object versions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html), replication, temporary output and retention overlap.

A five-minute batch contains 600 MiB. With a 120 MiB target, a writer pooling all six partitions produces five objects. Across 288 batches that is 1,440 objects per day. The calculation rounds up within each batch because a partial object cannot be shared with a later closed batch.

Writer architecture matters. If each partition flushes independently and receives an equal share, six writers each emit one 100 MiB file per interval. The result is 1,728 objects per day at the same byte volume. Pooling reduces fragmentation but requires a durable mapping from each file to the source partitions and offset ranges it covers.

[Snowflake's file preparation guidance](https://docs.snowflake.com/en/user-guide/data-load-considerations-prepare) recommends compressed files around 100–250 MB for efficient parallel loading in many cases. A 120 MiB file is about 126 decimal MB. Test the file distribution alongside the number of files available to load concurrently. For S3, count PUT, GET, listing and retry requests separately. A five-object batch can produce more than five requests. Use [Amazon S3 performance guidance](https://docs.aws.amazon.com/AmazonS3/latest/userguide/optimizing-performance.html) to plan concurrency and watch request bursts at batch close.

## Snowflake — compute and freshness

Assume an illustrative warehouse rate of two credits per running hour. Each batch independently resumes a suspended warehouse, runs for 30 seconds and suspends immediately. [Snowflake's warehouse overview](https://docs.snowflake.com/en/user-guide/warehouses-overview) describes the minimum billed minute on each start or resume and per-second billing thereafter. Under these assumptions each batch consumes 60 billed seconds.

```text
daily credits = batches per day × max(60, runtime seconds) × 2 ÷ 3,600
```

| Interval | Files per batch | Files per day | Daily compute credits | Time left from 420 s after interval and 30 s runtime |
|---|---:|---:|---:|---:|
| 60 s | 1 | 1,440 | 48.0 | 330 s |
| 300 s | 5 | 1,440 | 9.6 | 90 s |
| 600 s | 10 | 1,440 | 4.8 | −210 s |

**Trial the five-minute schedule.** An event arriving just after a batch opens can wait almost the full interval. File finalization, queueing, startup beyond the modeled runtime, reconciliation and publication must fit the remaining 90 seconds. The ten-minute schedule can violate the target before loading begins.

The table holds runtime constant to expose the billing effect. More data per batch may increase runtime. Idle time before automatic suspension and other queries can also change billed time. Compare actual metering with the model. If the warehouse stays up continuously at the example rate, its daily compute consumption is 48 credits. Include storage, data transfer and any other billed services separately. Credits are a usage unit. Convert them to currency using the applicable agreement.

For a slowly executing load, inspect file parallelism, spill and execution time before increasing warehouse size. For concurrent workloads that queue, compare separate warehouses with [multi-cluster warehouses](https://docs.snowflake.com/en/user-guide/warehouses-multicluster) where available. A larger warehouse and another cluster address different bottlenecks.

## Hands-on lab — vary one boundary at a time

Run the [offline model](../labs/chapter-119/lab.py) from the repository root with Python 3.13.15, the tested interpreter. It uses only the standard library.

```console
python -B labs/chapter-119/lab.py
```

Expect a version line, these results and eight passing tests.

```text
batch_s partitions kafka_GiB objects/day S3_GiB credits/day
60 6 2025 1440 5062.5 48.0
300 6 2025 1440 5062.5 9.6
600 6 2025 1440 5062.5 4.8
catchup_s 1200
```

1. Inspect test_peak. Raising the peak to 19 MiB/s needs seven partitions. The unchanged average leaves the retention estimate fixed.
2. Follow test_small_files. A 30 MiB target creates 5,760 objects per day without changing stored payload bytes.
3. Compare test_billing at 60 and 90 seconds. The five-minute schedule increases from 9.6 to 14.4 daily credits.
4. Read test_grid. It checks five intervals and 121 file targets, including partial batches. Each of the 605 combinations must fit the batch in the smallest whole file count while preserving total bytes.
5. Inspect test_recovery. A consumer that drains no faster than incoming traffic cannot clear an existing backlog.

The lab runs entirely in memory and leaves no persistent fixtures. It contacts no brokers or cloud services and incurs no cloud usage.

## Recovery and operational ownership

A 30-minute writer outage at 4 MiB/s accumulates 7,200 MiB of Kafka work. At restart the writer can process 10 MiB/s of source data. New records still arrive at 4 MiB/s, so the backlog drains at 6 MiB/s. Clearing it takes 1,200 seconds. The writer catches up 50 minutes after the outage began. This misses the seven-minute objective even though the log retains enough history for replay.

During recovery, the modeled output can reach 5 MiB/s. Validate that S3 writers and warehouse loads can accept that burst. Record the source offset range, object identity and publication state in a durable manifest. Advance the writer checkpoint only after output is durable. On retry, reconcile completed files and previously loaded ranges before publishing. Preserve event IDs so duplicate or missing records can be detected across boundaries.

The streaming team owns partition skew, broker headroom and replay coverage. The storage team owns object retention and access. The analytics team owns load correctness, warehouse metering and publication delay. Use scoped workload identities, approved storage paths and synthetic data for tests. Limit replay concurrency and alert on the age of the oldest unpublished event.

| Symptom | First check | Response |
|---|---|---|
| One consumer remains behind | Per-partition rates and key concentration | Reassess ordering and partition capacity. |
| S3 requests climb with stable byte volume | Writer count, flush timing and retries | Review file sizes and batch manifests. |
| Credits exceed the estimate | Actual running intervals and repeated resumes | Reconcile warehouse history with scheduled batches. |
| Kafka lag clears but reports stay stale | Completed files awaiting load or reconciliation | Bound catch-up traffic and restore downstream throughput. |

## Exercises and worked answers

1. **A steady 6 MiB/s replaces 4 MiB/s. What changes?** At the same retention and replication, Kafka payload becomes 3,037.5 GiB. At the same conversion ratio S3 holds 7,593.75 GiB over 30 days.
2. **The five-minute job takes 90 seconds. What remains for other delays?** The budget is 420 − 300 − 90 = 30 seconds. Validate the tail of the combined delay.
3. **What if the recovering writer sustains 8 MiB/s?** The net drain is 4 MiB/s, so 7,200 MiB takes 1,800 seconds to clear after restart.

**Knowledge check.** Why do the three schedules produce identical daily object counts? Each batch contains an exact multiple of 120 MiB under the pooled writer assumption. Independent writers or partial batches break that equality.

## Validation and references

[Execution evidence](../labs/chapter-119/VALIDATION.txt) records the local results. The linked Kafka 4.0, Amazon S3 and Snowflake documentation was consulted on 2026-12-29 UTC. The tests validate arithmetic with fixed inputs. Service throughput, account-specific metering, recovery behavior, access controls and independent technical review remain unverified.

Next — Chapter 120, Multi-tenant capacity calculator lab.
