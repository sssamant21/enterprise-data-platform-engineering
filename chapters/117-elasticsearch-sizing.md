# Chapter 117 — Elasticsearch sizing

**Draft · 55 minutes including the lab**  
[Chapter 116](116-postgresql-sizing.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A parcel search service can hold a week of tracking events on six data nodes. Its reliability target also requires restoring a replica of every shard while one of three zones remains offline. Can those same six nodes meet both requirements?

We will calculate the placement twice, then check whether the network can move the missing data before the recovery deadline.

## Learning objectives

Translate measured primary storage into shard counts, calculate per-zone disk requirements after a failure, estimate recovery time and identify the workload tests needed before approving a hot tier.

You need the workload measurements from Chapter 113, the forecasting concepts from Chapter 114 and basic Python. Product behavior refers to Elasticsearch 8.19. The lab models synthetic data and performs no cluster operations.

## Define the unit of capacity

A primary shard holds a partition of an index. A replica is another copy of that shard. With one replica, a primary store of 120 GiB implies about 240 GiB of shard data if copies are the same size. A **hot tier** here means the data nodes receiving new writes and serving recent searches. We budget its resources separately from master-eligible nodes, ingest processing, snapshots and older tiers.

Measure a representative synthetic sample using the intended mappings, analyzers, routing and document updates. Record input bytes and primary store bytes over comparable intervals, including the effects of segment merges. The [CAT indices reference](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/cat-indices.html) distinguishes primary storage from storage across copies. For automated collection use a structured statistics API. Measure representative shards individually because a large tenant can concentrate work on one shard.

Suppose a daily batch has 150 GiB of raw events and produces 120 GiB of primary storage. The measured ratio is 0.8. Use that ratio only for comparable data. Adding analyzed text fields or retaining more versions can change it. Multiplying the total store including replicas by the copy count again would double the estimate.

### Pick a candidate shard size

Elastic's [shard sizing guidance](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/size-your-shards.html) gives a typical starting range of 10–50 GB and recommends keeping document counts below 200 million per shard. Verify both dimensions with the actual workload. This exercise uses binary GiB throughout and a planning target of 40 GiB. Each daily index receives 120 GiB of primary data and 60 million evenly distributed documents.

- Three primary shards per daily index give 40 GiB and 20 million documents per primary.
- Seven daily indexes yield 21 primary shards and 21 replicas.
- A search spanning all seven indexes without routing can involve 21 shard groups. Usually one copy per group serves that search.

Smaller shards can shorten individual transfers while increasing search coordination and metadata overhead. Larger shards reduce the number of pieces but can make a single slow recovery dominate completion time. [Index lifecycle rollover](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/ilm-rollover.html) can use the largest primary shard as a condition when daily volume varies. Allow for growth between condition checks. The lab fixes one index per day so you can inspect the arithmetic.

## Worked example — size for loss of a zone

Assume three equal zones, one replica, one 500 GiB volume per hot node and identical 40 GiB copies. The operating policy limits planned occupancy to 75% and reserves another 55 GiB inside that limit for transient work and other files. Both values are synthetic. They are independent of Elasticsearch's configured [disk allocation watermarks](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/modules-cluster.html).

```text
planned occupancy per node = 500 × 0.75 = 375 GiB
available for shard copies = 375 − 55 = 320 GiB
whole copies per node      = floor(320 / 40) = 8
```

A placement must fit whole copies on eligible nodes. Spare space dispersed across several volumes cannot accommodate a shard larger than the usable space on any one eligible node.

### Healthy operation

Number the zones A, B and C. Rotate each shard group's pair of zones through AB, AC and BC. With 21 groups, each pair occurs seven times. Each zone therefore holds 14 copies. Two nodes per zone provide 16 slots, so **six nodes fit the healthy layout**.

### Rebuild while C is unavailable

Seven AB groups retain both copies. Seven AC groups need a new copy in B. Seven BC groups need a new copy in A. Restoring redundancy requires each surviving zone to hold all 21 groups, one copy per group. Two nodes provide just 16 slots. Three nodes provide 24.

| Configuration | Healthy slots per zone | Copies needed per surviving zone | Outcome after loss |
|---|---:|---:|---|
| Two nodes per zone | 16 | 21 | Five slots short in each surviving zone |
| Three nodes per zone | 24 | 21 | Three spare slots in each surviving zone |

**Nine hot data nodes** are the smallest symmetric deployment satisfying this model. The three additional nodes increase data-node count by 50%. The service owner must decide whether the recovery objective warrants that cost. Keeping a single available copy temporarily can reduce infrastructure cost but leaves some groups exposed to a second failure.

Review [allocation awareness and forced awareness](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/shard-allocation-awareness.html) before adopting this plan. Awareness rules, filters and tier eligibility can restrict placement. Some configurations intentionally leave replicas unassigned during a failure. The example requires permission to rebuild across the two remaining zones and assumes a functioning cluster management quorum.

## Check the recovery deadline

The failed zone held 14 copies, so a full rebuild transfers 14 × 40 = 560 GiB. Assume a sustained aggregate payload rate of 160 MiB/s across the tier after foreground traffic takes its share. One GiB equals 1,024 MiB.

```text
transfer seconds = 560 × 1,024 / 160 = 3,584
```

That is 59 minutes and 44 seconds. A one-hour objective leaves only 16 seconds for failure detection, allocation decisions, startup and final synchronization. Even though the nine-node layout fits, the timing estimate provides little confidence in a one-hour recovery.

If the team reserves ten minutes for other phases, moving 560 GiB in the remaining 3,000 seconds requires about 191.15 MiB/s. Benchmark at least 192 MiB/s of useful aggregate transfer while sustaining the search and ingestion targets. The [index recovery API](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/indices-recovery.html) provides evidence about recovery stages and bytes. Existing reusable segments can reduce transferred bytes. Ongoing writes and competition for disk can extend elapsed time.

## Hands-on lab — test every zone loss

Use the tested Python 3.13.15 interpreter and the [standard-library lab](../labs/chapter-117/lab.py). Run from the repository root.

```console
python -B labs/chapter-117/lab.py
```

Expect these rows after the version line, followed by eight passing tests.

```text
days primaries/day GiB/shard slots normal/zone resilient/zone seconds
7 3 40 8 2 3 3584
8 3 40 8 2 3 4096
9 3 40 8 3 4 4608
```

1. Read plan. The code rounds primary counts upward, recalculates the average shard size and rounds the number of whole slots downward. At 121 GiB/day the target implies four shards of 30.25 GiB each.
2. Trace verify. Each group skips one zone in rotation. If a zone fails, its lost copy moves to the previously omitted zone. The check counts copies per zone. Equal sizes make a slot count sufficient within each zone under the fixture's assumptions.
3. Compare test_steady_only and test_recovery. Both lose 14 copies. Only the three-node-per-zone layout can restore all of them without replacing the lost zone.
4. Inspect test_layout_grid. For 100 different group counts, it checks healthy placement and all three zone losses. It also checks that one fewer node per zone fails each minimum-size calculation.
5. Compare the eight- and nine-day results. At eight days, 24 groups fill all planned slots in each surviving zone. At nine days, 27 groups require a fourth node per zone.

The lab finishes in memory. It creates no indexes, services or persistent data. The simulated placement checks capacity under a specified policy. They cannot predict every decision of a live allocator.

## Validate the rest of the architecture

**Memory and CPU.** Review [Elasticsearch JVM sizing guidance](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/jvm-options.html) and account for filesystem cache and native memory. Test a representative mix of term searches, aggregations, bulk indexing and refreshes. Record heap pressure, garbage collection pauses, CPU, search queue depth and rejections. More storage alone cannot resolve an overloaded coordinating node.

**I/O and availability.** Repeat the workload with concurrent merges and recovery in an isolated environment. Compare the busiest node with the median. Record search deadline success, indexing lag, disk latency, network throughput and time to restore all replicas. Include a partially filled rollover index and retention overlap. Verify recovery from an independent snapshot separately.

**Ownership and access.** The search team owns mapping changes, rollover and shard distribution. The platform team owns zone placement, volume expansion and recovery bandwidth. Use scoped monitoring permissions and synthetic documents. Keep query contents and sensitive field values out of shared benchmark reports. Agree on stop conditions for disk pressure and request failures before a test.

| Symptom | Inspect | Response |
|---|---|---|
| Replicas stay unassigned despite free disk | Eligible zones, allocation decisions and per-node watermarks | Resolve the binding placement constraint and recheck redundancy. |
| One primary reaches the target early | Routing distribution and tenant volume | Reevaluate routing or rollover against the largest primary. |
| Recovery slows during imports | Aggregate payload rate and disk queueing | Limit competing background work and remeasure foreground deadlines. |
| Searches slow as retention grows | Shard groups touched and coordination time | Narrow the time range or benchmark a different rollover size. |

## Exercises and worked answers

1. **What if transient space grows to 75 GiB per node?** The shard budget falls to 300 GiB, or seven slots. Three nodes still hold 21 copies, with no spare planned slots after zone loss.
2. **What if useful recovery bandwidth halves?** At 80 MiB/s the transfer takes 7,168 seconds, or 1 hour 59 minutes 28 seconds, before other phases.
3. **Does eight-day retention fit the original time objective?** Disk placement fits nine nodes. The model needs 4,096 seconds for transfer alone, exceeding one hour.

**Knowledge check.** Why can a healthy six-node cluster serve searches after losing C yet fail the recovery requirement? Every group still has a surviving copy, but A and B lack space for all replacement copies.

## Validation and references

[Execution evidence](../labs/chapter-117/VALIDATION.txt) records the offline run. Linked Elasticsearch 8.19 documentation was consulted on 2026-12-29 UTC. Actual allocation, shard skew, heap and CPU requirements, query performance, snapshot restore, zone recovery and independent review remain unverified.

Next — Chapter 118, Redis sizing.
