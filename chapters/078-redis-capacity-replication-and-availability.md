# Chapter 078 — Redis capacity, replication and availability

A Redis replica reconnects after a 90-second interruption. The primary kept a gigabyte of recent changes, yet the replica needs a full synchronization. An engineer proposes increasing the backlog by 512 MiB. That would cover the missing history and consume the node’s entire remaining memory allowance. Which constraint should the team address first?

## Learning objectives

Allow 45 minutes. Review [cache eviction](073-cache-keys-ttl-and-eviction.md) and [failure protection](076-cache-stampede-and-failure-protection.md). You will build a per-node memory budget, estimate when a replica can catch up and distinguish the votes needed for failover from the conditions needed to resume service.

## Start with the failure contract

The warehouse uses Redis for reconstructible product descriptions. The catalog owns the durable records. During a cache failure, the portal can serve a limited number of authorized reads directly from the catalog. It can also decline excess requests while the cache recovers. If a promoted replica has missed a withdrawal, the portal must revalidate the affected entry before displaying it.

The example uses one primary, two replicas and three Redis Sentinel processes in separate failure domains. Each replica holds a copy of the data. Replication can provide a promotion candidate and serve reads that tolerate lag. Adding replicas does not divide the primary’s dataset among smaller machines. Sharding distributes distinct keys across primaries and introduces routing, placement and recovery decisions for each group.

For a small disposable cache, a single instance with bounded fallback may be sufficient if a cold restart meets the service objective. Choose replication when the cost of a cold start, reduced read capacity or prolonged interruption justifies maintaining additional copies. Keep the source recovery path independent of cache availability.

## Build a per-node budget

Redis maxmemory governs eviction decisions. A host or container also needs room for allocator behavior, client buffers, replication, operating-system activity and transient work. Inspect INFO memory, including used_memory, used_memory_rss and mem_not_counted_for_evict. These measurements overlap. Reconcile them before adding estimates so a buffer already included in a measured total is counted once.

The lab uses disjoint synthetic allowances on each promotion-capable node. All sizes are binary, with 1 GiB equal to 1,024 MiB. The transient allowance represents peak extra memory during work such as a copy-on-write snapshot under load. Its actual size depends on write activity and the time the child process runs.

| Component | MiB per node |
|---|---:|
| Dataset | 10,240 |
| Other measured overhead, excluding the backlog | 1,536 |
| Transient allowance | 2,048 |
| System reserve | 1,024 |
| Replication backlog | 1,024 |
| Total allowance | 15,872 |
| Margin on a 16 GiB node | 512 |

Three full copies of the dataset alone need 30 GiB across the fleet. The three 16 GiB nodes provide 48 GiB in total. Spare memory on a different node cannot rescue a primary exceeding its local limit. Evaluate each replica under the load and memory profile it would inherit after promotion.

## Work through a reconnect

The primary sends an ordered replication stream. A replica reconnecting with a recognized replication history and an offset still covered by the backlog can request the missing portion. If the required bytes have aged out or the history is incompatible, Redis can require a full synchronization. That path transfers a dataset and applies subsequent changes, increasing work precisely when the service may already be degraded.

Estimate the gap from the replica’s existing lag plus the stream generated during disconnection. Measure replication bytes over representative busy intervals. A client request count cannot tell you the size of the replicated changes.

- The replica starts caught up. The primary generates 12 MiB/s for 90 seconds, producing 1,080 MiB.
- The 1,024 MiB backlog falls short by 56 MiB. At this rate it covers about 85.3 seconds from a fully caught-up position.
- A 1,536 MiB backlog leaves 456 MiB of history margin. With an effective apply rate of 30 MiB/s and 12 MiB/s still arriving, the replica drains 18 MiB/s. The 1,080 MiB gap takes 60 seconds to clear after reconnection.
- The larger backlog also reduces the modeled node margin to zero. Increasing node capacity to 20 GiB with the same allowances restores 4 GiB of margin.

The transfer estimate assumes stable rates, matching history and enough sender and network capacity. If apply throughput only matches the incoming rate, a positive gap persists. A larger backlog buys more time to reconnect. It cannot increase the rate at which the replica applies changes.

Treat the 20 GiB configuration as a candidate for a load test. Another option is to reduce the resident dataset, then measure the additional misses at the origin. A third option is to accept occasional full synchronization if repeated drills show it meets the recovery budget without exhausting the primary.

## Decide what failover can promise

Redis replication is asynchronous by default. An acknowledged write can be missing from a replica selected for promotion. WAIT reports how many replicas acknowledged the preceding writes on the same client connection within the requested wait. Check the returned count. A shortfall leaves the original write potentially applied. Even a successful wait cannot guarantee that every future promotion preserves the write.

For a non-clustered deployment, Sentinel monitors the primary and coordinates failover. The configured quorum determines how many Sentinels must agree that the primary is down. A leader also needs authorization from a majority of the known Sentinels, subject to the configured quorum. With five Sentinels and quorum two, two observers can agree on failure while three votes are needed to authorize failover.

The lab checks whether enough Sentinels are reachable to meet both numerical thresholds. It assumes those voters can communicate and agree. It cannot prove that a replica is eligible, that an election succeeds or that clients discover the new primary. Distribute voters across independent failure domains. Test discovery through the same connection pool and client configuration used by the application.

## Hands-on lab — compare two capacity plans

From the repository root run `python labs/chapter-078/lab.py` using Python 3.13.15 as tested. The [calculator](../labs/chapter-078/lab.py) uses the standard library and in-memory scenarios. It requires no server or cleanup. Expect two printed plans and six passing tests.

| Output | Baseline | Larger backlog |
|---|---:|---:|
| Node margin in MiB | 512 | 0 |
| Backlog margin in MiB | −56 | 456 |
| Partial catch-up seconds | None | 60 |
| Enough voters | True | True |

None means the model cannot give a finite partial catch-up estimate for that scenario. Check the history gap and surplus rate separately. The calculator does not estimate full synchronization duration.

Inspect the prior-gap test. One extra MiB increases the estimate to 61 whole seconds because the model rounds up. A prior gap of 457 MiB exceeds the expanded backlog by one MiB. The voter test then increases the Sentinel population to five while keeping two reachable and checks that the numerical gate closes.

For a variation, run this from a Python session in the lab directory.

```python
from dataclasses import replace
from lab import LARGER, assess

print(assess(replace(LARGER, disconnected=120, apply_rate=24)))
```

The gap reaches 1,440 MiB. The remaining 96 MiB covers little additional interruption. A surplus of 12 MiB/s clears the gap in 120 seconds. Node margin remains zero.

## Production drill and troubleshooting

The platform owner should capture a baseline of peak resident memory, replication offsets, backlog history length, synchronization counts and client latency. Run a controlled replica interruption in an isolated environment with representative writes. Record the time until the replica reconnects, catches up and becomes eligible for the intended read workload. Repeat with a longer interruption to characterize full synchronization.

In a separate failover drill, measure from the first failed client operation through successful discovery and a verified application read. Check that the old primary cannot continue serving independent writes. Reconcile recently changed cache keys against the source, restore redundancy and confirm that the catalog stayed within its fallback budget. Restrict replication and Sentinel endpoints to authorized network paths, use authenticated encrypted connections and test credential rotation during a drill.

| Symptom | Investigation and response |
|---|---|
| Frequent full synchronizations | Compare requested offsets with retained history and replication IDs. Check prior lag before enlarging the backlog. |
| Gap grows while connected | Compare sustained apply and stream rates. Inspect network saturation, CPU and slow storage during synchronization. |
| Host memory rises below the eviction limit | Inspect resident memory, buffer growth and transient copy-on-write demand. Recalculate disjoint allowances. |
| Sentinel reports failure but service stays unavailable | Check voter reachability, promotion candidates and client discovery separately. Verify the active writer before retrying changes. |

## Exercises and worked answers

1. **What happens at 16 MiB/s for 90 seconds with the expanded backlog?** The gap is 1,440 MiB. At 30 MiB/s apply throughput, the 14 MiB/s surplus clears it in 103 whole seconds.
2. **Can two reachable Sentinels authorize failover in a three-Sentinel deployment with quorum three?** No. Two satisfy the majority requirement but fall short of the configured quorum.
3. **Does another replica fix the zero memory margin?** Each replica also needs a full copy. Increase local capacity or reduce the per-node footprint and measure the resulting workload.

## Sources and validation

Consulted 2026-12-23 UTC. Redis Open Source documents [replication and partial synchronization](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/), [Sentinel quorum and failover](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/), [WAIT semantics](https://redis.io/docs/latest/commands/wait/) and [eviction memory accounting](https://redis.io/docs/latest/develop/reference/eviction/).

The [validation record](../labs/chapter-078/VALIDATION.txt) covers the planning model. Live Redis and Sentinel behavior, production memory and failover times remain unverified. Independent review and publication approval are pending.
