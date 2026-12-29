# Chapter 118 — Redis sizing

**Draft · 50 minutes including the lab**  
[Chapter 117](117-elasticsearch-sizing.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A parcel service has 6 GiB of cache entries and three Redis primaries with a 3 GiB memory limit each. The team expects 3 GiB of spare capacity. Yet one primary starts evicting entries while the others have space. During a cold restart, the database behind the cache also falls behind.

This chapter sizes three things independently. Can the busiest shard retain its intended keys? Can the host survive peak memory use? Can the backing service absorb the misses?

## Learning objectives

Estimate live key memory by family, reconcile Redis eviction accounting with host memory, quantify shard imbalance and derive the minimum hit rate that protects an upstream dependency.

You need the workload and capacity concepts from Chapters 113–114 and basic Python. The discussion targets self-managed Redis Open Source 7.2 with ordinary strings and hashes. The lab uses synthetic inputs without a Redis server.

## Decide what may leave memory

The parcel service keeps authoritative tracking history in a database. Redis holds a derived latest-status value and a summary for frequently viewed parcels. A missing cache entry triggers an authorized lookup against the database, called the **origin**. The service can reconstruct either entry.

A queue of unprocessed work has a different contract. Losing an item may lose a business operation. Separate workloads with incompatible eviction and durability requirements. Redis's [eviction policy documentation](https://redis.io/docs/latest/develop/reference/eviction/) describes policies that consider all keys, policies restricted to keys with expiration and noeviction. With noeviction, commands requiring additional memory can fail once the limit is reached. Applications must handle those errors.

For this reconstructible cache, compare allkeys-lru and allkeys-lfu against the same access trace. The first favors recent use and the second favors frequent use. Measure hit rate by key family and the resulting database work. A cheap status lookup and a costly history summary can contribute equally to the hit counter while imposing very different miss costs.

## Estimate the live population

Start with the number of distinct keys alive at a representative peak. Repeated updates to one parcel do not create a new key each time. For a steady stream of unique keys written once, an initial estimate is arrival rate times lifetime. For example, 2,000 new keys per second with a 600-second lifetime gives 1.2 million live keys after warm-up. Refreshing expiry on each access changes that estimate.

Measure representative short and long keys, field counts, value sizes and expiration patterns. [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/) estimates bytes attributable to a key and its value. Nested types use sampling by default. Limit exhaustive sampling to bounded fixtures. Weight family estimates by population rather than averaging a handful of convenient keys.

| Synthetic family | Live keys | Estimated bytes per key | Total MiB |
|---|---:|---:|---:|
| Status strings | 8,388,608 | 512 | 4,096 |
| Summary hashes | 1,048,576 | 2,048 | 2,048 |
| Total | 9,437,184 | — | 6,144 |

One MiB equals 1,048,576 bytes. The example uses assumed per-key estimates inclusive of key and value overhead. Compare the population estimate with the change in instance memory when loading the same mix into an isolated environment. Account separately for residual structures such as dictionaries, expiry tracking and client allocations. Avoid adding overhead already captured by the sample.

## Budget 1 — the busiest primary

Assume three primaries and one replica per primary. Each primary has a maxmemory setting of 3,072 MiB. Allow 256 MiB per primary for other memory counted toward eviction. That leaves 2,816 MiB per primary for the modeled entries.

With equal distribution, each primary holds 2,048 MiB of entries. The remaining margin is 768 MiB. If half of all entry bytes land on one primary, it needs 3,072 MiB for entries alone. Its margin becomes **−256 MiB** even though the total population is unchanged.

| Placement | Primary A | Primary B | Primary C | Smallest margin |
|---|---:|---:|---:|---:|
| Balanced | 2,048 MiB | 2,048 MiB | 2,048 MiB | 768 MiB |
| Skewed | 3,072 MiB | 1,536 MiB | 1,536 MiB | −256 MiB |

The [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/) explains how hash slots and hash tags determine placement. A shared tag can keep related keys together for multi-key operations. A large group sharing a tag can also concentrate memory and traffic. Measure bytes and request rates per shard. Equal slot counts do not guarantee equal demand.

If several independent slots account for the skew, evaluate moving selected slots. If a single group dominates, evaluate a finer partition key and review every operation that requires co-location. More shards alone cannot divide one indivisible group.

## Budget 2 — the host during persistence

Use [INFO memory and persistence statistics](https://redis.io/docs/latest/commands/info/) to separate allocations, resident memory and transient work. In particular, mem_not_counted_for_evict reports memory excluded from eviction accounting, including certain replication and append-only file buffers. The operating system still needs room for those bytes. Compare used_memory_rss with used_memory over time. Their difference can reflect allocator behavior and other resident overhead.

Assume one process per host, a 6,144 MiB host limit and an overlapping snapshot and write burst. The table projects the process at its eviction limit. All allowances are illustrative and mutually exclusive in this model.

| Component | MiB | Basis |
|---|---:|---|
| Eviction-accounted memory | 3,072 | Includes the 256 MiB already counted above |
| Excluded buffers | 256 | Increment beyond the eviction budget |
| Resident overhead | 384 | Additional parent residency beyond allocated bytes |
| Copy-on-write allowance | 1,024 | Incremental memory during background work |
| System allowance | 512 | Operating system and other local processes |
| Total | 5,248 | Leaves 896 MiB on this host |

During a fork-based snapshot or append-only file rewrite, writes can cause memory pages shared with the child to be copied. Measure incremental peak memory under representative write churn. Adding the full resident sizes of parent and child can count shared pages twice. Review [Redis persistence behavior](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/) and collect host or container memory alongside Redis metrics.

Raising the primary limit to 3,584 MiB would give the skewed shard 256 MiB of entry margin but reduce host margin to 384 MiB. A smaller 5,120 MiB host would already be short by 128 MiB at the original limit. Check both budgets before changing a setting.

Three primaries and three replicas on six equal hosts provision 36 GiB of host memory. The replicated entries occupy approximately 12 GiB before other allowances. Measure replicas separately during resynchronization and promotion. [Redis replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/) is asynchronous by default. A replica can lag, and a failover can lose recent updates. Define when a cached value must be refreshed from the authoritative store.

## Budget 3 — origin capacity

At peak, clients issue 20,000 cache lookups per second. The origin has 1,500 requests/s available after its other work. Assume one origin request per miss, no retries and no coalescing of concurrent misses.

```text
origin demand = lookups per second × (1 − hit fraction)
minimum hit fraction = 1 − 1,500 / 20,000 = 0.925
```

At 96% hits, 800 misses/s leave 700 requests/s spare. At 85%, 3,000 misses/s exceed the budget by 1,500. A fully cold cache could demand 20,000 requests/s. The **92.5% threshold** leaves no room for variation. Choose an operating target above it and test the transition from cold to warm.

Coalesce concurrent requests for the same authorized result, stagger expirations within the allowed freshness window and bound origin concurrency. If the origin cannot keep up, shed optional work or return an explicit unavailable result. Track application-level misses and origin calls separately because retries and request coalescing break the one-to-one assumption.

## Hands-on lab — compare the three margins

Run the [offline model](../labs/chapter-118/lab.py) from the repository root using the tested Python 3.13.15 interpreter. It requires only the standard library.

```console
python -B labs/chapter-118/lab.py
```

Expect a version line, the following margins and eight passing tests. A negative number indicates a shortfall.

```text
case cache_MiB host_MiB origin_requests_per_second
balanced 768 896 700
skew -256 896 700
churn 768 896 -1500
cold 768 896 -18500
```

1. Follow dataset through the two populations. It sums bytes before rounding up to MiB.
2. Compare balanced and skew. The model holds the hit rate fixed to isolate placement. A real eviction can also increase origin demand.
3. Read test_cap_tradeoff. The 512 MiB limit increase moves exactly that much margin from host to cache under the fixed overhead assumptions.
4. Inspect test_grid. It checks 101 integer hit percentages against 17 memory limits, giving 1,717 combinations. The hit percentage is an input. The lab does not predict it from cache size.

All fixtures disappear when Python exits. No Redis connection or cleanup command is required.

## Production readiness and troubleshooting

The application team owns key lifetime, correctness and fallback behavior. The platform team owns placement, memory limits and failover. The database team verifies sustainable miss traffic. Use synthetic records and restricted monitoring access. Avoid exposing key names, customer identifiers or payloads in shared diagnostic reports.

Replay steady and burst traffic with the intended persistence mode. Measure per-shard CPU, network bytes, eviction and expiration rates, client latency, resident memory and origin queue delay. Repeat during a snapshot and controlled replica recovery. Set stop conditions for memory pressure and origin saturation before starting. Compare the cost of additional hosts with the database capacity required by a smaller cache.

| Symptom | Inspect | Response |
|---|---|---|
| One primary evicts continuously | Bytes per slot and key-family distribution | Rebalance eligible slots or revisit oversized groups. |
| Host memory spikes while key count stays flat | Copy-on-write, buffer growth and resident overhead | Reproduce the overlap and revise host reserves. |
| Hit rate looks healthy while the origin slows | Miss cost by family, retries and synchronized expiry | Bound expensive misses and spread refresh work. |
| Latency rises with ample memory | Hot keys, large replies, CPU and network saturation | Benchmark the busiest command mix before expanding RAM. |

## Exercises and worked answers

1. **How much additional entry memory would doubling the hash population require?** Another 2,048 MiB across primaries, plus approximately the same amount for one replica per primary.
2. **What if each miss triggers two origin calls?** Only 750 misses/s fit. At 20,000 lookups/s the minimum hit rate becomes 96.25%.
3. **Can a 1,920 MiB copy-on-write peak fit the base host?** It consumes the entire 896 MiB margin. Any additional overlapping work exceeds the budget.

**Knowledge check.** Why does the cold scenario show positive cache and host margins? The model budgets room for the eventual population while independently testing the traffic generated before those entries are available.

## Validation and references

[Execution evidence](../labs/chapter-118/VALIDATION.txt) records the local run. Redis documentation linked above was consulted on 2026-12-29 UTC. The model uses synthetic estimates. Live Redis allocation, eviction behavior, persistence peaks, failover, hit rates and independent technical review remain unverified.

Next — Chapter 119, Snowflake, S3 and Kafka sizing.
