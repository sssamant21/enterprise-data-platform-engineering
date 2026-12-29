# Chapter 116 — PostgreSQL sizing

**Draft · 50 minutes including the lab**  
[Chapter 115](115-mongodb-sizing.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A parcel platform runs transaction lookups and end-of-day reports on a 32 GiB PostgreSQL server. Several reports spill sorts to disk. A developer suggests doubling work_mem for everyone. A single report might finish sooner, but what happens when sixteen reports run together?

## Learning objectives

Estimate memory from concurrent plan operations, budget disk for relations and retained write-ahead logs, compare admission controls with hardware expansion and design a workload test for a proposed configuration.

You need basic SQL execution plans, the workload measurements from Chapter 113 and the capacity arithmetic from Chapter 114. Product behavior refers to PostgreSQL 17. The lab uses synthetic inputs and Python.

## Start with the work that overlaps

A connection is a session. An active query can contain several memory-consuming operations, and parallel execution can distribute work across processes. An idle connection still has overhead but does not continuously consume the full allowance for every possible sort. Count simultaneous operations by workload class.

Separate the demand into three parts.

- **Shared and host memory.** Include shared_buffers once, allow room for the operating system and filesystem cache, and account for other services sharing the host or container.
- **Session and maintenance memory.** Measure backend overhead, connection pool sizes and concurrent maintenance activity. Include autovacuum workers and planned index builds. A session pool can limit backends while leaving a queue of waiting application requests.
- **Query memory.** Inspect the representative plan shapes and identify sorts, hash operations and parallel participants likely to overlap. PostgreSQL's [resource consumption documentation](https://www.postgresql.org/docs/17/runtime-config-resource.html) explains work_mem, hash_mem_multiplier and parallel worker behavior.

For an initial estimate, assign one work_mem unit to each active sort and hash_mem_multiplier units to each private hash table. Include the leader only where it participates. Shared parallel hash structures, phases that run sequentially, and plans that launch fewer workers require a different count. These allowances describe a scenario. They do not bound the process's entire memory footprint.

## Worked example — the concurrency multiplier

The following allowances are planning choices for a synthetic host. One GiB equals 1,024 MiB.

| Allowance | MiB | What it covers |
|---|---:|---|
| Shared buffers | 8,192 | One shared allocation |
| Host reserve | 8,192 | Operating system and filesystem cache |
| Other memory | 4,096 | Backend overhead, other shared structures and agents |
| Maintenance | 2,048 | Combined allowance for overlapping maintenance |
| Total before query operations | 22,528 | Leaves 10,240 MiB of the 32,768 MiB budget |

Assume sixteen active transactions each run one sort. Each of sixteen concurrent reports has a leader and two workers. For this stress scenario, each participant uses two private sorts and one private hash table at the same time. Set the hash multiplier to 2. The model assumes enough parallel workers are available. Validate that assumption against actual worker limits and launched workers.

```text
units per report = 3 × (2 + 2) = 12
total units      = 16 + 16 × 12 = 208
query allowance  = 208 × 32 MiB = 6,656 MiB
remaining margin = 32,768 − 22,528 − 6,656 = 3,584 MiB
```

At 64 MiB per unit the allowance rises to 13,312 MiB. The resulting plan exceeds the host budget by **3,072 MiB**. At that setting twelve reports consume all remaining margin. The thirteenth adds another 768 MiB.

| Scenario | Concurrent reports | work_mem (MiB) | Total budgeted (MiB) | Margin (MiB) |
|---|---:|---:|---:|---:|
| Baseline | 16 | 32 | 29,184 | 3,584 |
| Global increase | 16 | 64 | 35,840 | −3,072 |
| Limited reports | 8 | 64 | 29,696 | 3,072 |

**Test a bounded reporting queue first.** Start with eight reporting slots and measure both queue wait and execution time. A separate reporting role can receive a different allowance from transaction sessions. The table holds work_mem uniform to isolate the effect of concurrency. If the queue misses its delivery window, compare rescheduling, query changes and a separate reporting replica. A replica adds infrastructure cost and requires an explicit tolerance for stale reads and recovery conflicts.

## Build a per-volume disk budget

For each volume, inventory the files that can coexist at the busiest point in the maintenance cycle. The [PostgreSQL 17 size functions](https://www.postgresql.org/docs/17/functions-admin.html) distinguish a table's storage from its indexes. pg_total_relation_size includes indexes and TOAST data. Adding index bytes to that total counts them twice. For partitioned tables, inventory the physical partitions and avoid counting the same storage again through overlapping summaries.

An update can leave an older row version behind. [Routine vacuuming](https://www.postgresql.org/docs/17/routine-vacuuming.html) generally makes that space reusable inside the relation. Filesystem free space can remain unchanged. Forecast from a representative churn cycle and track long-running transactions that delay reclamation.

The parcel service uses one volume. Assume 480 GiB for all projected relation files, 80 GiB for coincident temporary and maintenance files, and 40 GiB for other local files. The latter two allowances exclude write-ahead logging (WAL). Backups and archived WAL live elsewhere and need separate budgets.

### A stalled consumer changes the result

WAL records changes needed for recovery. A lagging replication slot can retain older segments on the primary. For this example, assume a consumer starts caught up, then stops advancing for six hours while the primary generates 20 GiB/h. The slot requires approximately 120 GiB of history.

Assume the ordinary 32 GiB WAL footprint covers the newest part of that same history. Use the larger of the two values to avoid counting the common interval twice. If a slot already has a backlog, include it in the retained history estimate. Inspect actual segment allocation, recycling and archive backlog before committing to a volume size.

```text
WAL allowance = max(32, 20 × 6) = 120 GiB
used          = 480 + 120 + 80 + 40 = 720 GiB
minimum       = 720 / 0.75 = 960 GiB
provisioned   = 1,000 GiB in 100 GiB increments
```

At twelve hours the model requires 840 GiB used and 1,200 GiB provisioned after rounding. PostgreSQL documents [max_wal_size as a soft limit](https://www.postgresql.org/docs/17/runtime-config-wal.html). The [replication settings](https://www.postgresql.org/docs/17/runtime-config-replication.html) describe how max_slot_wal_keep_size limits slot retention at checkpoints. A consumer can lose required history if it falls too far behind. Coordinate a recovery procedure with that consumer's owner before choosing a retention limit.

At the six-hour mark the 1,000 GiB volume has 30 GiB left before reaching its 75% planning threshold. If retained WAL alone continues growing at 20 GiB/h, the team has **90 minutes** before crossing the threshold. This is an operational warning point. Actual disk exhaustion occurs later if the assumptions hold.

## Hands-on lab — find the first failing combination

Run the [standard-library model](../labs/chapter-116/lab.py) from the repository root with the tested Python 3.13.15 interpreter.

```console
python -B labs/chapter-116/lab.py
```

Expect the version line followed by this table and eight passing tests.

```text
case memory_MiB margin_MiB WAL_GiB used_GiB disk_GiB
base 29184 3584 120 720 1000
large 35840 -3072 120 720 1000
limited 29696 3072 120 720 1000
stall 29184 3584 240 840 1200
```

1. Trace estimate from concurrent sessions to units. Compare test_serial with the baseline. Removing the two extra workers reduces budgeted memory to 25,088 MiB. It may also lengthen the overlap between reports.
2. Inspect test_concurrency_boundary. Twelve reports at 64 MiB give zero margin. A plan that consumes the entire allowance leaves no room for estimation error.
3. Check test_disk_threshold. At 110 GiB of scratch space the base volume reaches its 750 GiB occupancy threshold. One additional GiB requires another whole block.
4. Follow test_grid across 33 report counts and thirteen stall durations. All 429 cases check memory accounting, WAL coverage and the smallest disk increment meeting the occupancy rule.

The model holds scratch space constant across memory settings. An actual change in spill volume would change that input. The script uses only in-memory objects, opens no database connection and requires no cleanup.

## Validate the candidate before deployment

The database team owns plans, maintenance and WAL retention. Application owners provide transaction deadlines and report completion windows. Infrastructure owners verify CPU, storage latency, volume expansion lead time and capacity after promotion of a standby.

1. Build a restricted test environment with synthetic tables, realistic row widths, indexes and churn. Record the exact PostgreSQL build, hardware limits, pool settings and durability configuration. Keep credentials and query literals out of reports.
2. Measure the transaction workload alone, then add reports in steps. Capture actual worker counts, queue wait, temporary writes, CPU saturation, disk latency and successful requests within the deadline. [PostgreSQL 17 pgbench](https://www.postgresql.org/docs/17/pgbench.html) supports rate-controlled workloads and reports schedule lag. Use scripts representing the service's operations.
3. Compare changes in wal_bytes from pg_stat_wal over a known interval. Divide by elapsed hours and 2³⁰ to obtain GiB/h. Check statistics resets. Use the [monitoring reference](https://www.postgresql.org/docs/17/monitoring-stats.html) to distinguish cumulative bytes written to temporary files from simultaneous disk occupancy.
4. Exercise maintenance overlap and a controlled replication interruption on the isolated target. Monitor retained bytes and time to recover. Stop before the test volume reaches its agreed free-space floor. Require the candidate standby to meet foreground objectives after promotion.

| Symptom | Inspect | Response |
|---|---|---|
| Reports speed up while transactions slow | Running plans, memory pressure and CPU queue | Reduce reporting concurrency and compare end-to-end deadlines. |
| Disk usage grows while row counts stay flat | Retained WAL, temporary files and dead row versions | Identify the growing file class before revising capacity. |
| WAL grows after a downstream outage | Slot progress, archive health and generation rate | Restore the consumer or archive path and verify that backlog drains. |
| More memory leaves latency unchanged | Lock waits, storage latency and plan selectivity | Address the measured bottleneck and repeat the trial. |

## Exercises and worked answers

1. **Only the eight reports receive 64 MiB. Transactions retain 32 MiB. What margin remains?** The reports consume 6,144 MiB and transactions 512 MiB. The remaining margin is 3,584 MiB.
2. **What if the WAL consumer stalls for eight hours?** Retained WAL reaches 160 GiB. Total use becomes 760 GiB. At 75% occupancy the smallest 100 GiB increment that fits is 1,100 GiB.
3. **Can identical storage capacity on a standby establish readiness for promotion?** The promoted host must also sustain foreground writes, reads and maintenance with acceptable latency. Test those demands together.

**Knowledge check.** Why does a report count matter more than a connection count in this example? Each modeled report represents twelve work_mem units. A transaction uses one. The workload mix determines how much execution memory can overlap.

## Validation and references

[Execution evidence](../labs/chapter-116/VALIDATION.txt) records the local run. PostgreSQL 17 manual pages linked above were consulted on 2026-12-29 UTC. The tests cover synthetic planning arithmetic. Live PostgreSQL plans, memory use, WAL retention, recovery, workload performance and independent review remain unverified.

Next — Chapter 117, Elasticsearch sizing.
