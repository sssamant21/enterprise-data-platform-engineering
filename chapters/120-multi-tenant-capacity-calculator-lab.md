# Chapter 120 — Multi-tenant capacity calculator lab

**Draft · 60 minutes including the lab**  
[Chapter 119](119-snowflake-s3-and-kafka-sizing.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

Two carriers plan to move their nightly imports to the same time. Neither expects the change to increase daily volume. The platform team has already budgeted for 25% growth. Will the existing six nodes still suffice?

In this lab you will run a calculator that compares two eligible placements, identifies which resources determine the node count and shows how one scheduling decision changes the cost.

## Learning objectives

Turn tenant requirements into a placement check, aggregate time-aligned demand, combine throughput and storage constraints, verify a one-node failure allowance and explain where the model needs operational evidence.

You need Python, basic arithmetic and the workload concepts from Chapters 111–114. Chapters 115–119 supply examples of how to estimate inputs for individual services.

## Define the capacity contract

A **pool** contains interchangeable nodes assigned to a set of tenants. Each node supplies processing, memory and disk at the same time. A pool must meet all three requirements after losing one node. Tenant C requires exclusive nodes. A and B may share.

The calculator compares a hybrid placement, with A and B together and C alone, against one pool per tenant. It rejects a pool containing C and another tenant before computing a price. [Microsoft's deployment stamp pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/deployment-stamp) describes how repeated infrastructure units can serve different tenant groups.

Assume each node supplies the following usable budgets after ordinary operating reserves.

| Resource | Per surviving node | Evidence needed before adoption |
|---|---:|---|
| Processing | 100 requests/s | Sustained mixed workload at the agreed latency and error targets |
| Memory | 16 GiB | Measured working set and concurrent background activity |
| Disk | 200 GiB | Usable storage after free-space and maintenance allowances |
| Price | 120 cents per provisioned hour | Comparable rate for the same node type and purchasing terms |

These are synthetic inputs. The throughput budget assumes comparable request costs across tenants. A reporting query and a key lookup may need separate workload classes. Convert them into measured resource demand before combining them.

### Tenant observations

Each sample is the mean offered rate in the same five-minute UTC interval for all three tenants. Memory and disk represent simultaneous requirements. Disk already includes the required data copies. A GiB equals 2³⁰ bytes.

| Tenant | Interval 1 | Interval 2 | Interval 3 | Memory GiB | Disk GiB | Exclusive |
|---|---:|---:|---:|---:|---:|---|
| A | 90 | 20 | 20 | 8 | 150 | No |
| B | 20 | 90 | 20 | 10 | 130 | No |
| C | 40 | 40 | 40 | 24 | 90 | Yes |

For A and B, add each column before taking the maximum. Their pooled series is 110, 110, 40 requests/s. Adding their individual peaks gives 180 requests/s, which describes a different schedule. Three intervals make a useful exercise. Production planning requires enough history to capture rare overlaps, seasonal demand and short bursts.

## Build the calculator

The [Python implementation](../labs/chapter-120/lab.py) follows four steps.

1. Validate unique tenant identities, complete assignment, matching series lengths, nonnegative demands and exclusive placement. Equal lengths assume aligned timestamps. A production importer must check the timestamps themselves.
2. For each pool, find the largest simultaneous rate. Sum the memory and disk requirements. Multiply all three by the scenario growth factor. The lab applies one increase to the baseline. A 25% scenario means multiplying by 1.25 once.
3. Divide each requirement by its per-node budget and round upward. Use the largest count, with a floor of one active node. Add one spare **per pool**.
4. Add provisioned nodes across pools and multiply by the hourly price. Charge for the spare even while it is idle.

```text
rate nodes   = ceil(peak requests per second / 100)
memory nodes = ceil(memory GiB / 16)
disk nodes   = ceil(disk GiB / 200)
pool nodes   = max(1, rate nodes, memory nodes, disk nodes) + 1
```

Why take the maximum? Two surviving nodes provide 200 requests/s, 32 GiB of memory and 400 GiB of disk together. Adding the three counts would purchase separate machines for resources already supplied by the same nodes. If compute and storage scale independently, run separate calculations for the respective services.

The calculator uses [Python 3.13 fractions](https://docs.python.org/3.13/library/fractions.html) to preserve exact values at rounding boundaries. A resource label appears when its rounded count equals the largest active count. Tied labels can have very different remaining margins.

## Hands-on lab

Use the tested Python 3.13.15 interpreter. All commands run from the repository root with the standard library. They read synthetic fixtures, print results and leave no persistent data or infrastructure.

### 1. Reconcile the baseline

```console
python -B labs/chapter-120/lab.py
```

After the version line, expect the following hybrid results. The tuple lists active counts for rate, memory and disk. The final number on each pool line includes its spare.

```text
hybrid A+B (2, 2, 2) rate+memory+disk 3
hybrid C (1, 2, 1) memory 3
hybrid nodes 6 cents/hour 720
```

A+B requires 110 requests/s, 18 GiB and 280 GiB. Two survivors provide margins of 90 requests/s, 14 GiB and 120 GiB. C requires two survivors because its 24 GiB working set exceeds one node's memory budget. Both pools therefore require three nodes.

Dedicated A and B each need one active node and one spare. C still requires three. The seven-node dedicated layout costs $8.40 per hour versus $7.20 for hybrid. The one-node difference comes from sharing the failure allowance for A and B.

### 2. Apply growth without moving the imports

```console
python -B labs/chapter-120/lab.py --growth 25
```

A+B now needs 137.5 requests/s, 22.5 GiB and 350 GiB. Two survivors still fit all three. C needs 30 GiB of memory, leaving just 2 GiB across two survivors. The hybrid plan stays at six nodes.

In dedicated pools, A and B each peak at 112.5 requests/s. Each crosses its one-node processing limit and requires a third provisioned node. Dedicated capacity rises to nine nodes even though the hybrid count stays flat.

### 3. Move both bursts to interval 1

```console
python -B labs/chapter-120/lab.py --growth 25 --aligned
```

The flag moves B's peak to coincide with A's. Its total across the equal-duration intervals stays unchanged. Their combined peak becomes (90 + 90) × 1.25 = 225 requests/s. Three survivors are now necessary. With only two, demand exceeds the processing budget by 25 requests/s despite sufficient memory and disk.

| Scenario | Hybrid nodes | Hybrid cost/hour | Dedicated nodes | Dedicated cost/hour |
|---|---:|---:|---:|---:|
| Baseline | 6 | $7.20 | 7 | $8.40 |
| Growth, staggered | 6 | $7.20 | 9 | $10.80 |
| Growth, aligned | 7 | $8.40 | 9 | $10.80 |

**Keep the imports staggered if the schedule can be enforced.** If both imports must coincide, budget a fourth A+B node before the change. At 720 provisioned hours the incremental node costs $864. Compare that cost with the value of synchronized delivery and the operational burden of enforcing staggered starts.

### 4. Check the calculations

```console
python -B labs/chapter-120/lab.py --test
```

Expect eight passing tests. Inspect test_grid. It independently compares demand with the capacity of the proposed survivors for 101 integer growth percentages across two hybrid pools. For each of the 202 cases it also checks that removing one more survivor would leave insufficient capacity.

In test_boundary, C's memory reaches 31.92 GiB at 33% growth and 32.16 GiB at 34%. The second value crosses the two-survivor limit. In test_exclusive, combining all three tenants fails the placement rule even if the fleet has enough aggregate capacity.

## Take the plan into production

The calculator assumes evenly divisible demand, immediate redistribution and interchangeable healthy nodes. A node count cannot establish that a shard fits, that replicas occupy distinct failure domains or that the application can resume within its deadline. If C's 24 GiB working set belongs to one indivisible process, a 16 GiB node is unsuitable regardless of the pool size.

Translate the earlier sizing chapters into explicit checks before approving a plan.

| Component | Additional check |
|---|---|
| MongoDB and PostgreSQL | Account for replication history, maintenance overlap and promotion capacity on the actual host. |
| Elasticsearch | Place whole shard copies on eligible nodes and measure rebuild time. |
| Redis | Check the busiest shard, host memory during persistence and database load during a cold start. |
| Kafka, S3 and Snowflake | Preserve separate budgets for retained bytes, object requests and warehouse credits. |

The service team owns latency and throughput measurements. Tenant owners approve isolation and scheduling constraints. The platform team records inventory, failure domains, quotas and lead times. Maintain a dated input snapshot and compare the forecast with actual demand after every material workload change. [Google's SRE capacity planning case study](https://sre.google/sre-book/software-engineering-in-sre/) describes why these decisions need recurring review.

Use aggregated measurements with restricted access. Keep tenant placement and price data out of public diagnostics. Test the proposed layout in an isolated environment using synthetic load. Verify tenant routing, per-tenant deadlines, queue drain and steady behavior after losing one worker. Stop the trial if correctness fails or resource limits are approached. Restore the missing capacity and verify backlog recovery before declaring the trial complete.

## Troubleshooting

| Symptom | First check | Response |
|---|---|---|
| Six nodes fit the model but import latency spikes | Timestamp alignment and short bursts | Replay at finer resolution and check schedule drift. |
| Total disk fits but a replica remains unplaced | Largest indivisible copy and eligible hosts | Validate actual placement or choose larger nodes. |
| More nodes leave throughput unchanged | Shared downstream bottleneck | Benchmark the dependency separately and revise the limiting budget. |
| A new tenant changes no totals | Assignment coverage and input snapshot | Verify the tenant appears exactly once with current measurements. |

## Exercises and worked answers

1. **At 25% growth, how far can A+B rise before a third active node is needed for processing?** The staggered peak is 137.5 requests/s. Two survivors provide 200, leaving 62.5 requests/s.
2. **When does disk first require a third survivor for staggered A+B at whole growth percentages?** At 42% growth the pool needs 397.6 GiB. At 43% it needs 400.4 GiB, exceeding the two-node budget.
3. **What if C must survive two simultaneous node losses at 25% growth?** Its 30 GiB working set still requires two survivors. Provide four C nodes and verify that the failure domains allow two to remain available.

**Knowledge check.** Can A+B's spare serve C during an outage? The exclusive placement contract forbids that transfer. C needs its own eligible recovery capacity.

## Validation and references

[Execution evidence](../labs/chapter-120/VALIDATION.txt) records all three scenarios and the test run. Linked sources were consulted on 2026-12-29 UTC. The local checks verify model arithmetic and input constraints. Real workload benchmarks, placement enforcement, failover, pricing and independent technical review remain pending.

Next — Chapter 121, Threat modeling and defense in depth.
