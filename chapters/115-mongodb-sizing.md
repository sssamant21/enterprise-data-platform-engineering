# Chapter 115 — MongoDB sizing

**Draft · 55 minutes including the lab**  
[Chapter 114](114-growth-forecasting-and-capacity-models.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A parcel platform has room for its projected documents and indexes. During a planned four-hour maintenance window, one replica goes offline. When it returns, how long will it take to catch up? Can the surviving members retain enough history while continuing to serve customers?

These questions connect storage sizing to write throughput. In the example below, doubling the rate of new replication work quadruples catch-up time even though the application dataset stays the same size.

## Learning objectives

Build a per-member disk budget, estimate the recovery impact of sustained writes, distinguish disk allocation from memory demand and specify the measurements required before approving a MongoDB deployment.

You need the workload and growth models from Chapters 113–114, basic replication concepts and Python. Product references target MongoDB 8.0 with WiredTiger. The executable lab is an offline planning model.

## Start with topology and service objectives

Assume a replica set with three data-bearing members, one primary and two secondaries. Each member stores a copy of the application dataset. A secondary eligible to become primary needs enough capacity for the primary workload after a role change. Read [MongoDB's replication overview](https://www.mongodb.com/docs/v8.0/replication/) for the roles of the members.

Record the target query mix, acceptable tail latency, write concern, read preference, expected growth, maintenance duration and recovery objective. Include index builds, imports and backup activity in the test calendar. A storage plan can pass the disk check while a secondary falls progressively behind.

Keep units consistent. One GiB is 2³⁰ bytes. This chapter uses GiB for storage and GiB per hour of equivalent oplog work for both generation and application rates. Operations per second alone cannot tell you the volume of replication history.

## Measure the footprint

Start from a representative synthetic collection with the intended document shapes, array lengths, indexes and update churn. Capture measurements at the same point in the workload cycle on each member. The [MongoDB 8.0 dbStats reference](https://www.mongodb.com/docs/v8.0/reference/command/dbStats/) distinguishes several quantities.

| Quantity | Meaning for planning | Common error |
|---|---|---|
| dataSize | Uncompressed document volume | Treating it as occupied disk |
| storageSize | Allocated document storage, excluding indexes | Applying another compression discount to it |
| indexSize | Allocated index storage | Omitting secondary indexes or adding them twice |
| totalSize | Document and index allocation together | Adding this to storageSize and indexSize |

Measure the application databases separately from the local replication log. Reconcile database allocations against actual filesystem consumption. Account for the journal, internal files and temporary space on the volume where each resides. Reserve additional room for the largest planned maintenance operation that can overlap normal demand. Keep independent backups in a separate budget.

For a forecast, divide observed document allocation and index allocation by logical document bytes. Project each ratio separately. A changing index set can invalidate yesterday's ratio. Recheck after realistic churn because reusable space can remain allocated.

### Memory, CPU and I/O

[WiredTiger uses an internal cache and the operating system's filesystem cache](https://www.mongodb.com/docs/v8.0/core/wiredtiger/). The filesystem can retain compressed disk pages while collection data in the internal cache has a different representation. A 400 GiB document allocation cannot tell you how much RAM a workload needs.

Identify the frequently accessed documents and index ranges. Replay hot lookups, long scans and writes at the forecast mix. Compare candidate memory sizes while recording eviction activity, bytes read into cache, storage latency, CPU, replication lag and application p95 and p99. Reserve memory for the operating system, connections, queries and maintenance. Test under the actual container limits if applicable.

Inspect [execution statistics](https://www.mongodb.com/docs/v8.0/reference/explain-results/) for representative query shapes. When documents examined rise sharply relative to results returned, investigate selectivity and indexing before purchasing memory. A new index may reduce reads while increasing disk allocation and write work. Repeat the mixed workload after changing it.

## Worked example — budget for a returning replica

The synthetic application reaches 800 GiB of logical documents at the forecast horizon. Assume document allocation equals 50% of logical volume and indexes consume another 20% of logical volume. This gives 400 GiB of documents and 160 GiB of indexes per member. Allow 64 GiB per member for other local files and workspace. The occupancy ceiling is 75% and storage is purchased in 100 GiB increments.

### Step 1 — estimate the recovery time

The [replica set oplog](https://www.mongodb.com/docs/v8.0/core/replica-set-oplog/) records changes used for replication. Let G be the sustained rate of new oplog work, A the recovering member's sustained application capacity while catching up and D the offline duration. Assume the same operation mix throughout, no initial lag and sufficient network and source read capacity.

```text
initial backlog = G × D
net drain rate = A − G
catch-up hours = initial backlog / net drain rate, when A > G
```

At 12 GiB/h for four hours, 48 GiB accumulates. The returning member applies 36 GiB/h while 12 GiB/h continues to arrive. The backlog shrinks by 24 GiB/h, clearing in two hours. If application capacity equals or falls below incoming demand, the model has no positive drain rate. More log space can buy time but cannot clear that backlog.

### Step 2 — translate time into a history budget

For this exercise the team chooses a conservative history target covering the entire outage, catch-up interval and two additional hours. This policy allows for delayed progress. A secondary that is fetching history continuously may need a shorter window. Check actual fetch behavior and the oldest required operation on eligible sync sources.

The base target is 4 + 2 + 2 = 8 hours. At 12 GiB/h this is 96 GiB of logical history. The lab assumes one allocated GiB for every logical GiB of oplog. Replace that assumption with measured physical allocation. For variable traffic, calculate the largest cumulative generation over a rolling target window and test whether apply capacity also changes.

A configured oplog size does not promise a fixed time window. MongoDB can also let the oplog grow beyond its configured size to preserve the majority commit point. Monitor actual history coverage and volume free space together.

### Step 3 — round the per-member requirement

| Input or result | Base | Sustained burst |
|---|---:|---:|
| New work, GiB/h | 12 | 24 |
| Application capacity, GiB/h | 36 | 36 |
| Initial backlog, GiB | 48 | 96 |
| Catch-up time, hours | 2 | 8 |
| Target history, hours | 8 | 14 |
| Oplog budget, GiB | 96 | 336 |
| Used space per member, GiB | 720 | 960 |
| Provisioned per member, GiB | 1,000 | 1,300 |
| Three-member fleet, GiB | 3,000 | 3,900 |

For the base case, add 400 + 160 + 96 + 64 = 720 GiB. Divide by 0.75 to obtain 960 GiB and round up to 1,000 GiB. For the burst, divide 960 by 0.75 and round 1,280 up to 1,300 GiB. The fleet difference is nine additional 100 GiB increments. Price the corresponding I/O and network capacity separately.

If the business requires catch-up within four hours after restart, the burst design fails even with 1,300 GiB available. Draining 96 GiB in four hours while accepting 24 GiB/h requires at least **48 GiB/h of sustained application capacity**. Reproduce that rate under load or revise the maintenance plan.

## Hands-on lab — test the model boundaries

Use the tested Python 3.13.15 interpreter. The [lab](../labs/chapter-115/lab.py) uses exact fractions and synthetic inputs. From the repository root run

```console
python -B labs/chapter-115/lab.py
```

Expect the version, this table and eight passing tests.

```text
case catchup_h window_h oplog_GiB used_GiB member_GiB fleet_GiB
base 2 8 96 720 1000 3000
burst 8 14 336 960 1300 3900
```

1. Compare BASE and BURST. Only incoming work changes. Trace its effect on both the initial backlog and the remaining drain rate.
2. Inspect test_no_convergence_and_recovery. Apply rates of 11 and 12 fail the planning check at 12 GiB/h of incoming work. A 60 GiB/h rate clears the original backlog in one hour.
3. Read test_threshold. When other space reaches 94 GiB, used space is exactly 750 GiB. One additional GiB requires another 100 GiB increment under the occupancy rule.
4. Follow test_capacity_grid through 36 generation rates and five occupancy limits. Each of 180 cases checks the backlog equation and verifies that the selected disk fits while one smaller increment fails.

The model's zero-write case produces zero incremental history demand. Retain actual allocated oplog space and product minimums in a deployment plan. The script opens no database connections and leaves no persistent fixtures.

## Architecture choices and production readiness

Prefer a replica set while one primary can meet the write objective and each member can hold the data and recover in time. If the workload outgrows one set, evaluate sharding. Model the busiest shard individually, include replicas per shard, and budget for routers, configuration servers and migration traffic. [MongoDB's shard key guidance](https://www.mongodb.com/docs/v8.0/core/sharding-choose-a-shard-key/) covers cardinality, frequency and monotonically changing values. A few dominant tenants can invalidate an even-split estimate.

The database team owns replication and storage measurements. The application team supplies query shapes and service targets. The platform team verifies failure-domain placement, volume limits and expansion lead times. Use scoped monitoring access and synthetic test data. Keep document contents and sensitive query literals out of shared reports.

Before approving a candidate, run a sustained mixed workload in an isolated environment, exercise an approved failover and recovery drill, and verify that the restored member converges while foreground operations stay within target. Track free-space runway against expansion lead time. Include independent restore tests because replication can propagate an unwanted application change.

| Symptom | Inspect | Action |
|---|---|---|
| Lag grows despite ample disk | Applied work versus incoming work, network and storage waits | Address the bottleneck and remeasure net drain. |
| Oplog window contracts | Rolling generation and write mix | Recalculate coverage and verify available space. |
| Read latency spikes during imports | Eviction, queue depth and query plans | Isolate the competing load and repeat the benchmark. |
| One shard fills early | Key frequency and per-shard allocation | Revisit data distribution before buying equal capacity everywhere. |

## Exercises and worked answers

1. **Indexes grow to 30% of logical data. What changes in the base case?** Indexes consume 240 GiB. Used space reaches 800 GiB, requiring 1,100 GiB per member at the same occupancy ceiling.
2. **Can maintenance last six hours at the base rates?** Backlog becomes 72 GiB and catch-up takes three hours. The policy calls for eleven hours of history, or 132 GiB. Used space reaches 756 GiB, exceeding the current 750 GiB budget.
3. **What if the burst lasts only one hour?** Integrate work over each phase of the outage and recovery. The fourteen-hour sustained-burst estimate assumes elevated generation throughout. A shorter burst needs a timeline and corresponding apply rates.

**Knowledge check.** Why multiply the rounded disk size by three? Each data-bearing member must fit its own files. Unused space on a peer cannot satisfy a local allocation.

## Validation and references

[Execution evidence](../labs/chapter-115/VALIDATION.txt) records the local run. MongoDB 8.0 manual pages linked above were consulted on 2026-12-29 UTC. The tests validate planning arithmetic only. Live MongoDB measurements, physical oplog allocation, query performance, failover, restore and independent technical review remain pending.

Next — Chapter 116, PostgreSQL sizing.
