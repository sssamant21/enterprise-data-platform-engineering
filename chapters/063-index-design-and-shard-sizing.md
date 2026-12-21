# Chapter 063 — Index design and shard sizing

A search cluster has 420 GiB of spare capacity. One node fails. Queries still return results, yet the cluster cannot rebuild all missing copies within its storage budget. The same design passed a capacity review a week earlier. What did the review miss?

## Learning objectives

Allow 40 minutes. Review the field representations in [Chapter 062](062-mappings-analyzers-and-keywords.md). You will choose an index boundary, calculate storage and query fan-out, test the loss of a node and use the largest observed shard to estimate recovery time.

## Decide which documents belong together

An index groups documents under common mappings and operational settings. A primary shard owns a subset of those documents. A replica holds another copy of that subset. A primary and its replicas form one shard group. Distinguish the number of groups a query may visit from the number of copies the operator must store.

Suppose the warehouse indexes equipment manuals and a stream of scanner events. Manuals change in place and users search the current catalog. Scanner events arrive continuously and investigations usually cover the last few hours. Give the catalog a stable read name backed by a versioned index. Give the event stream successive time-bounded indexes so a narrow search can target recent data and older generations can follow their own lifecycle.

A separate index per small tenant can multiply metadata and leave hundreds of nearly empty shards. A shared index reduces that overhead but makes tenant isolation and noisy-neighbor controls essential. Routing by tenant can narrow the search when every request supplies the correct routing value. A single large tenant can then dominate one shard. Enforce authorization independently of routing and test large tenants separately.

## What a query costs

A coordinating node sends work to eligible shard copies and merges the responses. In Elasticsearch 8.19, a search generally runs on one CPU thread per participating shard during the query phase. More primaries can expose parallelism, but they also create more tasks, per-shard results and coordination work. A slow shard can delay the whole response. Additional replicas give independent searches more copies to choose from and add indexing and storage work.

Consider seven daily indexes with four primaries each. A full-window search can target 28 groups before pruning. With one replica there are 56 stored copies. A normal search needs one successful response per participating group. If a request reaches just one daily index, it can target four groups. A six-hour request crossing midnight can touch eight. Count actual targeted generations when estimating load.

## Worked example — reserve capacity for recovery

Assume the following synthetic planning inputs. GiB and MiB are binary units, with 1,024 MiB per GiB.

- A representative day occupies 120 GiB of primary index storage after indexing. Each of seven retained generations has the same size.
- Four primaries initially hold 30 GiB each. Each has one replica.
- Four eligible nodes each provide 700 GiB of disk. The operator budgets 75% for shard data, leaving 525 GiB per node for the calculation. This is a local planning assumption.
- A single recovering copy can sustain 80 MiB/s. The transfer budget is eight minutes, or 480 seconds.

The retained primaries occupy 7 × 120 = 840 GiB. Restoring one replica for every primary requires 1,680 GiB in total. Evaluate the target copy count after failure, even while some copies are temporarily missing.

| Scenario | Eligible nodes | Budget in GiB | Margin after restoring all copies |
|---|---:|---:|---:|
| Four healthy nodes | 4 | 2,100 | +420 GiB |
| One of four lost | 3 | 1,575 | −105 GiB |
| One of five lost | 4 | 2,100 | +420 GiB |

The four-node design fails the storage requirement after one loss. A fifth node passes this arithmetic test. Actual placement still depends on free space per node, tier eligibility, failure domains and allocation rules. Even unlimited disk on one surviving node cannot provide two distinct nodes for a primary and its replica.

The calculation also assumes all data remains available somewhere. A replica that was already missing before the outage can invalidate that assumption. Check copy health and maintain independently recoverable snapshots.

## Why the largest shard matters

At 80 MiB/s, a 30 GiB shard takes 30 × 1,024 ÷ 80 = 384 seconds to transfer. Now keep the daily total constant but change the four sizes to 40, 30, 30 and 20 GiB. The mean stays at 30 GiB. The largest transfer takes 512 seconds, exceeding the budget by 32 seconds.

The maximum size under these assumptions is 480 × 80 ÷ 1,024 = 37.5 GiB. This leaves no time for allocation, verification or catching up with new writes. If those stages consume 96 seconds of the same deadline, only 384 seconds remain for transfer, reducing the size budget to 30 GiB. Concurrent recoveries may also divide the available bandwidth.

Elasticsearch 8.19 offers a rollover condition named max_primary_shard_size that observes the largest primary. A size condition can react to spikes earlier than a daily schedule. Allow for growth between lifecycle checks. Earlier rollover also creates more generations within seven days. Recalculate fan-out and storage from the new generation counts. Existing oversized shards still need a separate remediation plan.

## Hands-on lab — test the assumptions

From the repository root run `python labs/chapter-063/lab.py`. The [calculator and tests](../labs/chapter-063/lab.py) use Python 3.13.15 and its standard library. The program works in memory and needs no service or cleanup.

Expect two printed scenarios and six passing tests. The baseline reports 56 copies, 28 full-window groups and 430,080 MiB of spare budget. The loss case reports −107,520 MiB. Its transfer check still passes because the model holds the per-copy rate constant. Treat each result as an independent constraint.

The skew test preserves total bytes and changes the largest transfer to 512 seconds. The boundary test adds one MiB to a 30 GiB shard and rounds the transfer up to 385 seconds. The placement test demonstrates a positive aggregate margin with only one eligible node.

For a variant, run this from the lab directory.

```sh
python -c "from lab import Layout, GIB, screen; print(screen(Layout(primary_mib=(15*GIB,)*8), 1))"
```

Predict 112 stored copies, 56 groups, 192 seconds per largest copy and the same 105 GiB deficit. Splitting shards changes transfer granularity and query work. The model holds total indexed bytes fixed and excludes additional segment overhead.

## Validate a production candidate

The search owner should sample primary sizes and document counts by generation using the intended mappings, including multi-fields. Replay realistic ingest and query mixes against candidates with the same corpus, replica count and hardware. Include broad aggregations, short time windows and hot tenants. Record indexing throughput, p95 and p99 latency, rejected searches, merge activity, heap pressure and disk usage.

In an isolated environment, rehearse loss of an eligible node. Measure time to restore redundancy while writes continue, verify every required group returns results and compare representative document identities against the source. Record partial responses separately from successful complete queries. A fast partial answer can hide a missing warehouse.

Keep topology changes under the platform operator’s role. Use read-only telemetry for routine sizing. Test a new primary count on a fresh generation and retain a replayable source and a verified previous read target. Before reversing a cutover, account for writes accepted since the switch. Include temporary overlap between generations in the storage budget.

## Troubleshooting

| Symptom | Investigate | Response |
|---|---|---|
| Replicas remain unassigned despite free disk | Inspect allocation decisions, eligible tiers and distinct nodes | Restore eligible capacity and recheck placement |
| One shard grows much faster | Compare tenant volume and routing distribution | Revisit routing or isolate the dominant workload |
| Broad searches slow down after rollover | Count generations and shard tasks per request | Narrow the target window and benchmark fewer primaries |
| Recovery misses the estimate | Measure concurrent throughput, queue time and catch-up | Recalculate from sustained rates under load |

## Exercises and worked answers

1. **Can doubling replicas fix the one-node storage deficit?** Two replicas require three copies, or 2,520 GiB. Even the four healthy nodes offer only 2,100 GiB of budget.
2. **What happens if two simultaneous transfers share 80 MiB/s equally?** Each gets 40 MiB/s. A 30 GiB copy takes 768 seconds before other recovery work.
3. **Can a fifth node solve the 40 GiB transfer problem?** It addresses aggregate capacity. At the same per-copy rate, the largest transfer still takes 512 seconds.

## Sources and validation

Consulted 2026-12-21 UTC. Elasticsearch 8.19 documents [shard sizing and search overhead](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/size-your-shards.html), [index settings](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/index-modules.html) and [rollover conditions](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/ilm-rollover.html).

The [validation record](../labs/chapter-063/VALIDATION.txt) covers planning arithmetic. Elasticsearch placement, live recovery and workload latency remain untested. Independent review and publication approval are pending.
