# Chapter 113 — Workload characterization and benchmarks

**Draft · 55 minutes including the lab**  
[Chapter 112](112-shared-versus-dedicated-infrastructure.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A parcel service handles 100 lookups in a second. Every lookup takes four milliseconds of worker time. Can it finish 95% of requests within 20 milliseconds of arrival?

The answer depends on when those requests arrive. This lab holds the number of requests and the work per request constant. Moving the arrivals into batches changes the share meeting the deadline from 100% to 50%.

## Learning objectives

Build a workload description from operational evidence, select an arrival model, measure latency without hiding queueing and distinguish a local query optimization from a service capacity estimate.

You need basic SQL, Python and the worker pool concepts from Chapter 112. The lab combines a deterministic queue model with a timed SQLite experiment. Each answers a different question.

## Describe the demand a system must serve

A **workload** is a sequence of operations with arrival times, data access patterns and resource demands. A **benchmark** fixes enough of those properties to compare systems against a stated decision. For the parcel platform, the immediate decision is whether to index a tenant-scoped lookup. The larger decision is how much traffic a worker pool can support while another tenant imports parcels.

Build a workload profile before choosing the tool. Preserve the relationships between dimensions. An expensive lookup that disproportionately occurs during a batch import can disappear from a test that samples operation type and time independently.

| Dimension | Capture | Risk if omitted |
|---|---|---|
| Arrival pattern | Counts in aligned intervals, burst size, spacing, concurrency | A smooth replay hides queues. |
| Operation mix | Reads, inserts, scans, retries and transaction boundaries | A read-only test misses write contention. |
| Data shape | Rows, bytes, key popularity, tenant skew and working set | Repeated hot keys make cache behavior look unusually favorable. |
| Service contract | Deadlines, consistency, correctness and allowable errors | Fast incomplete responses can count as successes. |
| Background activity | Imports, checkpoints, maintenance and recovery | A quiet test misses recurring interference. |

Use aggregate observations from authorized telemetry to build synthetic fixtures. Include quiet periods, known peaks and transitions into recovery. Record the collection window, sampling method and missing intervals. A trace of completed calls alone cannot reveal demand rejected before the application saw it.

## Choose the load model and measurement boundary

In a **closed model**, a client finishes an operation before starting its next one. This fits a fixed number of sequential workers. When the service slows, the same clients issue fewer requests. In an **open model**, scheduled arrivals proceed independently of previous completions. This fits an external stream of parcel scans. [Grafana k6 explains the two scheduling models](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/).

Suppose a generator schedules a lookup at 10 ms, actually submits it at 18 ms and receives a correct response at 31 ms. Its observed call duration is 13 ms. Its delay relative to the schedule is 21 ms. Eight milliseconds were lost before submission. Retain both measurements so the team can distinguish generator delay from service time. [PostgreSQL 17 pgbench](https://www.postgresql.org/docs/17/pgbench.html) illustrates scheduled starts and schedule lag under rate limiting.

A generator that waits through a stall can omit the observations that would have accumulated during that stall. This is called **coordinated omission**. For an independent arrival stream, keep the intended schedule and count unsent work explicitly. If the generator cannot sustain it, fix the generator before assigning the shortfall to the service.

For each test window, reconcile scheduled operations with unsent, failed, late and timely correct outcomes. Follow the scheduled cohort through completion or mark outstanding requests explicitly. Count retries separately from logical operations. Define the deadline success fraction as timely correct logical operations divided by scheduled logical operations. A rejected request contributes zero to the numerator.

## Worked example — equal volume, different queues

One first-in, first-out worker starts idle. Each job occupies it for exactly 4 ms. No job abandons the queue. A completion at exactly 20 ms after arrival meets the deadline. We use a one-second arrival window.

- **Steady traffic** arrives at 0, 10, 20 and so on through 990 ms.
- **Batch traffic** arrives in groups of ten at 0, 100, 200 and so on through 900 ms.

For each job, start at the later of its arrival and the previous finish. Add four milliseconds to find its finish. Subtract its arrival time to get latency.

| Result | Steady | Batched |
|---|---:|---:|
| Scheduled jobs | 100 | 100 |
| Total busy time | 400 ms | 400 ms |
| 95th percentile latency | 4 ms | 40 ms |
| Correct completions within 20 ms | 100 | 50 |
| Last finish from window start | 994 ms | 940 ms |

Within each batch the ten latencies are 4, 8, 12, 16, 20, 24, 28, 32, 36 and 40 ms. Five meet the deadline. Across all batches the 95th observation in ascending order is 40 ms. The batched workload finishes earlier overall because its final arrival is earlier. That wall-clock result conceals the worse experience of individual requests.

## Hands-on lab — measure the lookup separately

Use CPython 3.13.15 with SQLite 3.50.4, the tested combination. The [lab](../labs/chapter-113/lab.py) uses the Python standard library. From the repository root run

```console
python -B labs/chapter-113/lab.py
```

The script prints versions, queue results, query plans, timing samples summarized by run and eight test outcomes. Expect this deterministic replay line.

```text
steady (4, 100, 994) burst (40, 50, 940)
```

Each tuple holds p95 latency in milliseconds, the number meeting the deadline and the final completion time in milliseconds. The queue simulation does no sleeping. The next experiment measures real elapsed time.

### Step 1 — hold the query and rows constant

Two independent in-memory databases contain 5,000 synthetic parcels each. Five tenants each have references 0 through 999. One database adds a unique index on (tenant, ref). Both execute the same parameterized query.

```sql
SELECT units FROM parcels WHERE tenant=? AND ref=?
```

Read the plans using [SQLite's EXPLAIN QUERY PLAN guide](https://sqlite.org/eqp.html). The tested build scanned the unindexed table and searched the indexed table through route. Inspect the access path on your build instead of depending on exact plan text.

### Step 2 — separate setup, measurement and validation

Each case warms up with 200 deterministic keys. Four measured rounds repeat those keys, alternating which case runs first. The script uses [Python 3.13 perf_counter_ns](https://docs.python.org/3.13/library/time.html) around execution and fetching all rows. It then verifies exactly one result with the expected quantity. A wrong answer aborts the run. Setup, index creation and checking the returned value are outside the timed region.

The nearest-rank percentile selects observation ceil(p × n / 100) in sorted order, counting from one. With 200 observations, p95 selects rank 190. Timing units in the raw output are nanoseconds. The table converts to microseconds by dividing by 1,000.

| Round | Scan p50 (µs) | Scan p95 (µs) | Index p50 (µs) | Index p95 (µs) |
|---|---:|---:|---:|---:|
| 1 | 205.4 | 359.9 | 3.1 | 8.0 |
| 2 | 251.9 | 278.2 | 2.9 | 4.3 |
| 3 | 194.3 | 310.8 | 3.0 | 6.2 |
| 4 | 180.2 | 270.8 | 2.5 | 2.7 |

### Step 3 — decide what the result supports

The indexed lookup had a lower p95 in every measured round. Keep it as a candidate for a mixed-workload trial. The serial loop has no network, competing writes or external request queue. The 4 ms service time in the earlier simulation was an independent assumption. Substituting a local median for that assumption would omit most of a production request.

Compare repeated runs and report their spread. Do not average per-worker p95 values to obtain a fleet p95. Combine raw observations or compatible histogram bucket counts first. [Prometheus histogram guidance](https://prometheus.io/docs/practices/histograms/) explains the aggregation limits of precomputed quantiles. Place bucket boundaries at business deadlines when measuring the proportion meeting them.

The script closes both databases and each test fixture on exit. All data is in memory. No external services or cleanup commands are required.

## From a local result to a production decision

The service owner sets acceptance criteria before the trial. The platform team provisions an isolated target and a separate load generator. The data team verifies the synthetic population and expected answers. Use limited test identities, block production destinations and keep sensitive identifiers out of traces.

Run a baseline, raise offered load in controlled steps, hold each step long enough to observe queue behavior, then reduce load and measure recovery. Repeat with a neighboring import and a realistic dataset. Record generator saturation, per-tenant queue age, CPU, storage waits, lock waits, memory, errors and completed work. Stop on incorrect results, a breached safety limit or unexpected traffic outside the test boundary.

For a sample decision rule, require at least 95% timely correct lookups per tenant within 20 ms, no incorrect responses and no sustained backlog growth. Compare index storage and write cost at the same accepted load. Report cost per million timely correct operations using all provisioned costs in the window. Include warm-up policy, versions, test duration and excluded costs so another team can repeat the comparison.

| Symptom | Inspect | Next experiment |
|---|---|---|
| Reported latency improves during overload | Rejected requests and unsent arrivals | Reconcile the scheduled cohort against all outcomes. |
| First round is much slower | Cache state, connection setup and compilation | Measure cold starts separately from warmed runs. |
| Server is idle while schedule lag rises | Generator CPU and connection limits | Verify generation capacity against a controlled lightweight target. |
| Lookup improves but imports slow | Index maintenance and transaction waits | Compare the full read/write mix with identical data. |

## Exercises and worked answers

1. **What changes if the deadline becomes 24 ms?** Six jobs in each batch qualify. The batched success fraction rises to 60%. The latency distribution stays unchanged.
2. **Of 1,000 scheduled calls, 20 were unsent, 10 failed and 30 finished late. What fraction met the deadline if the remaining results were correct?** The disjoint losses sum to 60. The timely correct share is 940/1,000, or 94%.
3. **Why repeat the index trial with a larger working set?** The small fixture fits in memory. Larger tables can change page access, cache hit rates and the cost of maintaining the index.

**Knowledge check.** Does 40% average worker occupancy guarantee the 20 ms target? Both traces used 400 ms of worker time. Only the steady trace met the proposed 95% objective.

## Validation and references

[Execution evidence](../labs/chapter-113/VALIDATION.txt) preserves the observed output. Linked documentation was consulted on 2026-12-28. PostgreSQL 17, k6 and Prometheus are methodological references. Only the local Python and SQLite workload ran. Distributed load, sustained capacity, production reliability and independent review remain unverified.

Next — Chapter 114, Growth forecasting and capacity models.
