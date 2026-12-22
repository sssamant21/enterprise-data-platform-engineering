# Chapter 071 — Caching fundamentals and data structures

Three product descriptions account for every request at a packing station. A two-entry cache sends 301 of 500 reads to the catalog. Adding one entry cuts that number to three. Before buying more memory, the platform team needs to know which property of the workload made the extra slot so valuable.

## Learning objectives

Allow 40 minutes. Bring basic familiarity with dictionaries and the tenant boundaries in [Chapter 066](066-routing-aliases-and-multi-tenancy.md). You will trace a least-recently-used cache, separate expiration from capacity eviction, choose a data structure for a read pattern and estimate the load a cold cache sends upstream.

## What makes a value reusable?

A cache stores a result so a later request can reuse it at lower cost. A hit requires a matching key, a valid entry and permission to use that result. A miss sends the request down a more expensive path. The authoritative catalog must remain able to reconstruct every description after the cache disappears.

Reuse depends on locality. Temporal locality means a recently requested item is likely to be requested again soon. The **working set** is the collection of items actively reused over a chosen interval. A daily list of unique products can greatly overestimate the working set during one shift. A scan through a large export can also flood a cache with entries that will never be read twice.

Define the value before designing the key. A localized product description depends on tenant, SKU and locale. The lab uses an immutable tuple-like key containing all three. A service returning negotiated prices may also need a price-list revision and customer scope. If the service cannot reliably isolate or invalidate a personalized response, cache only the common public fields and assemble the rest after authorization.

## Choose the data structure from the operation

| Required operation | Candidate representation | Trade-off |
|---|---|---|
| Retrieve a complete description by key | String or serialized object | One lookup, but a small field change may rewrite the entire value |
| Read selected catalog attributes | Hash of field-value pairs | Field access is convenient, while separately updated fields can represent different revisions |
| Test membership in a reusable collection | Set of distinct IDs | Fast membership checks, with memory proportional to distinct members |
| Keep a bounded sequence of recent events | List or deque | Efficient end operations, with extra work to find an arbitrary member |
| Retrieve top products by score | Sorted set | Maintains order on updates and needs an explicit policy for ties and stale members |

Redis provides these structures in a shared service. A process-local cache avoids a network hop and duplicates entries across workers. A shared cache can increase reuse across workers but introduces connection, serialization and availability costs. For a tiny static lookup table, loading a versioned copy into each process may be easier to operate. For an inventory reservation, the authoritative transaction still decides whether stock is available.

## Two independent reasons to lose an entry

**Expiration** ends a value’s eligibility after a deadline. In this lab the time to live (TTL) is ten seconds from a successful fill. Reading at second nine updates recency while leaving the deadline at ten. At exactly ten the next read must fetch again. A sliding TTL would extend the deadline on access and could keep a frequently read obsolete description alive indefinitely.

**Eviction** makes space under a capacity limit. Least recently used (LRU) discards the live entry whose last access is oldest. A dictionary finds a key, while an ordered structure tracks recency. Python’s OrderedDict supports moving a hit to the newest end and removing the oldest entry. The lab scans for expired entries on each successful fill, so fill cost grows linearly with the entry count. At larger scale, consider an expiration heap with generation checks or a bounded background sweep. Always enforce the deadline on lookup even if reclamation runs late.

Least frequently used (LFU) favors entries with repeated access. Frequency needs aging when popularity changes. Redis approximates LRU and LFU to limit bookkeeping. Its exact victim under pressure can differ from the deterministic lab trace.

## Worked example — the third slot

Assume a single worker, successful loads, a frozen clock and capacity for two equal-size descriptions. Read A, B, A, C, B. The leftmost entry below is the oldest.

| Read | Result | Removed | Cache after read |
|---|---|---|---|
| A | Miss | None | A |
| B | Miss | None | A, B |
| A | Hit | None | B, A |
| C | Miss | B | A, C |
| B | Miss | A | C, B |

The first five reads yield one hit. The next repetition starts with C and B resident, so B hits on the second read of the new cycle. Across 100 repetitions, two slots produce 199 hits, 301 misses and 299 evictions. Three slots hold the entire working set after three compulsory misses. The observed hit rates are 39.8% and 99.4%.

The capacity increase is 50% in entry count. The reduction in source reads is 298 ÷ 301, about 99%. This result depends on a fixed three-key workload with no expiry. If traffic cycles through thousands of mostly unique keys, an extra slot may have little effect. Replay representative traces before projecting savings.

## Hands-on lab

Run `python labs/chapter-071/lab.py` from the repository root. The [lab](../labs/chapter-071/lab.py) uses Python 3.13.15 and the standard library. Each test creates a fresh in-memory cache with a manually advanced clock. No external services or persistent files require cleanup. Expect six passing tests.

Trace the expiration test where A enters at second zero, B at second five, and A is read again at second five. A is now the most recently used entry. At second ten, loading C must reclaim expired A and preserve live B. A design that evicts solely from the oldest end would discard B unnecessarily.

The failure test removes C from the synthetic source while both slots are occupied. The loader raises an error. A and B remain available because admission happens only after a successful load. Once C returns, retrying fills the cache. The miss counter includes the failed attempt. Track source errors separately when reporting service health.

To reproduce the capacity experiment, run the following in a Python session from the lab directory.

```python
from lab import A, B, C, Cache

for capacity in (2, 3):
    cache = Cache(capacity, ttl=10)
    for key in (A, B, A, C, B) * 100:
        cache.read(key, lambda item: item.sku)
    print(capacity, cache.hits, cache.misses, cache.evictions)
```

Expected rows are `2 199 301 299` and `3 497 3 0`. Repeat with a one-second advance after each read to explore whether the same three slots can prevent expiration misses.

## Production design and reliability

At 8,000 reads/s and a 95% hit rate, one source call per miss implies 400 calls/s in steady state. A cold restart can expose the source to 8,000 calls/s, twenty times the usual demand. If the catalog can sustain 1,000 calls/s, limit concurrent loads, coalesce simultaneous requests for the same key and reserve capacity for essential operations. Stage restarts and add bounded variation to expiration times within the permitted freshness window.

The TTL measures time since insertion. A delayed replica can already be stale at fill time, and an older in-flight load can finish after an invalidation. Where freshness matters, carry a source revision and reject obsolete fills. Use a monotonic clock for elapsed time within one process. Keep authorization decisions current even when serving previously cached content.

Budget bytes as well as entries. At 200,000 values averaging 2 KiB, payload alone occupies about 391 MiB. Include keys, metadata, allocator overhead, replication and temporary buffers in measurements. A local cache replicated across ten workers can consume ten copies of the same working set. Track hit rate by request class, bytes served, load latency, evictions, expirations and the busiest keys. Avoid raw tenant identifiers and sensitive values in metric labels.

| Symptom | Investigation and recovery |
|---|---|
| High hit rate but slow responses | Separate cache network time, decoding cost and miss latency. Inspect the largest values. |
| Evictions rise during exports | Compare one-time scans with repeated reads. Bypass admission for the scan or isolate its capacity. |
| A correction remains invisible | Check source revision, fill time and whether hits extend TTL. Invalidate the affected scoped entry and verify the next fill. |
| Cache outage saturates the catalog | Bound fallback requests, favor essential reads and rebuild the working set gradually. |

## Exercises and worked answers

1. **What happens if the second A read is removed from the five-read trace?** A, B, C, B evicts A when C enters. The final B hits, yielding one hit in four reads.
2. **Can a ten-second TTL guarantee a value is at most ten seconds behind the primary?** A replica already five seconds behind at fill can supply a value approaching fifteen seconds old before expiry.
3. **Which counter rises when C displaces a recently touched but expired A?** Expirations rise by one. Capacity evictions stay at zero because an expired slot was reclaimed.

## Sources and validation

Consulted 2026-12-22 UTC. Python 3.13 documents [OrderedDict operations](https://docs.python.org/3.13/library/collections.html#ordereddict-objects). Redis documents [data structures](https://redis.io/docs/latest/develop/data-types/) and [eviction policies](https://redis.io/docs/latest/develop/reference/eviction/).

The [validation record](../labs/chapter-071/VALIDATION.txt) covers single-threaded local behavior. Redis execution, concurrent loads, production memory and authorization remain untested. Independent technical review and publication approval are pending.
