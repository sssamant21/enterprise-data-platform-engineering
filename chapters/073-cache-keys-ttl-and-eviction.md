# Chapter 073 — Cache keys, TTL and eviction

A price service promises that a displayed quote is at most 30 seconds old. A shared cache receives the quote six seconds after the source produces it. At second 28, an application worker copies it into a local cache and starts a fresh 30-second timer. The worker can now display the quote until second 58. Every cache followed its own configuration, yet the service broke its promise.

## Learning objectives

Allow 40 minutes. Review [cache data structures](071-caching-fundamentals-and-data-structures.md) and [miss handling](072-cache-aside-and-read-through-patterns.md). You will design a collision-resistant field encoding, carry one freshness deadline across cache tiers and predict which entries survive a byte limit.

## Define when two requests can share a result

A key represents a claim that every authorized request mapped to it can use the same value. Start with the computation that produces the response. In this synthetic catalog each tenant has one price per SKU and currency. The response format has a schema version. Customers within a tenant receive the same price.

The lab encodes the ordered fields as a compact UTF-8 JSON array, for example `["v1","north","A","USD"]`. This key occupies 24 bytes. Its value is the four-byte ASCII representation of 1200 cents, or USD 12.00. Currency belongs in the key because the integer alone cannot tell a reader which monetary unit it represents.

A separator can create an ambiguous key. Tenant a:b and SKU c produce the same colon-joined text as tenant a and SKU b:c. A structured encoding preserves the boundaries. When multiple languages produce keys, publish test vectors covering order, escaping, Unicode, case and missing fields. JSON writers can differ in whitespace and escaping. Agree on the encoded bytes.

| Change | Decision for this service | Reason |
|---|---|---|
| Tenant or currency changes | Use a different key | The authorized price can change |
| Response representation changes | Move to a new schema namespace | Old readers may misinterpret the new value |
| Request trace ID changes | Keep the same key | A trace ID has no effect on the quote |
| Negotiated pricing is introduced | Add the approved price scope or bypass caching | Tenant alone no longer determines the answer |

Derive scope from authenticated context. Recheck permissions before serving cached content and keep raw sensitive inputs out of keys, diagnostics and metric labels. When moving to a new namespace, account for old and new entries coexisting. Stagger deployment so all workers do not start cold together.

## Give the result one deadline

A time to live (TTL) controls how long an entry may be reused. For a freshness promise measured from a trusted source observation, compute the deadline once. At each fill, calculate the remaining time as the deadline minus the current time. Skip admission when the result is zero or negative.

| Time in seconds | Action | Remaining budget |
|---:|---|---:|
| 0 | Source observes the price | 30 s |
| 6 | Shared cache receives the value | 24 s |
| 28 | Worker promotes it to local memory | 2 s |
| 29 | Local hit | 1 s |
| 30 | Local lookup must miss | 0 s |

The source observation must establish freshness. A price last edited yesterday can still be current if the authority verified it now. Conversely, reading an old replica now cannot justify a new full freshness window. Include upstream replication delay and clock uncertainty in the budget. If the estimate is unreliable, consult the authority for operations with a strict freshness requirement.

The lab shares one synthetic clock. In a distributed service, monotonic clock readings from different processes have unrelated origins. Carry a trusted absolute deadline with a clock-skew allowance, or transfer a conservative remaining duration after subtracting transit time. Inside a process, use a monotonic clock to measure elapsed time. Round down when converting to a coarser TTL unit. A subsecond remainder can require bypassing a whole-second cache.

To spread refresh work, subtract a bounded random interval from the allowed duration. Adding jitter beyond the deadline would violate the promise. For a quote already near expiry, bypassing another cache fill can be cheaper than writing a value that disappears immediately.

## Distinguish freshness from memory pressure

An entry may be fresh and still lose its place. The lab budgets encoded key and payload bytes. Two 24-byte keys with four-byte values occupy 56 bytes. Fill A and B, read A and then admit C. B is least recently used and leaves first. If B has already expired, reclaim it without counting a capacity eviction.

The admission policy also handles a single oversized replacement. Once the service accepts a newer source value, the old cached value for that key must stop serving. The lab removes that old copy, declines the oversized replacement and preserves unrelated entries. This assumes the publisher has already established revision order. A delayed obsolete write must fail its version check before reaching admission.

A byte limit on encoded data excludes dictionary entries, expiry metadata, allocator overhead and transient buffers. At one million such 28-byte pairs the raw total is 28 MB in decimal units. Measure process memory on a representative population before sizing a deployment. Keys containing accented characters can occupy more bytes than their character counts suggest.

## Redis behavior to verify

Redis supports attaching expiry during SET with EX or PX. An ordinary successful SET overwrites the previous TTL unless an expiry option or KEEPTTL applies. Setting a value and its deadline in one operation avoids a crash window between two commands. KEEPTTL is appropriate only when the existing deadline is still correct. On a missing key there is no previous expiry to retain.

For Redis 2.8 and later, TTL returns −2 for a missing key and −1 for a present key without expiry. Investigate a persistent key in a namespace where every quote should expire. A missing key alone cannot tell you whether it was evicted, expired or never populated.

Redis allkeys-lru considers the full keyspace using approximate recency. A volatile policy restricts eviction candidates to keys with expiration. When no eligible keys remain, writes that need more memory can fail. A noeviction policy also requires an explicit write-failure path. Keep independently durable data and disposable cache entries in separate resource budgets when their failure requirements differ. The deterministic local LRU trace cannot predict a particular Redis victim.

## Hands-on lab

From the repository root run `python labs/chapter-073/lab.py` with Python 3.13.15 as tested. The [lab](../labs/chapter-073/lab.py) uses the standard library and disposable in-memory objects. No server, credentials or cleanup are required.

Expect the first line to report 24 key bytes and a 56-byte two-entry budget, followed by six passing tests.

1. Inspect the boundary test. It compares ambiguous separator inputs, currency changes and a schema revision. An empty tenant is rejected.
2. Trace promotion at second 28. Both tiers share the original deadline. A read at second 29 succeeds, a read at 30 misses and an attempted admission at 31 fails.
3. Compare the byte-pressure and expiration tests. Both admit C, but only the first counts a live eviction.
4. Follow the oversized replacement. The previous A becomes unavailable, B remains, and the accounting falls to 28 bytes. The UTF-8 test confirms that café adds one byte compared with cafe.

The model scans resident entries during admission to reclaim expired values. That linear scan is suitable for this small trace. A larger cache can use an expiry queue or bounded background reclamation while still checking deadlines on every lookup.

## Production troubleshooting

| Symptom | What to measure | Response |
|---|---|---|
| Stale quotes persist after promotion | Source observation time and each tier’s deadline | Preserve the earliest allowed deadline and reject expired fills |
| Hit rate collapses after deployment | Key bytes by client version and active namespace count | Compare encoding test vectors and stage the rollout |
| Evictions rise while many keys remain idle | Value-size distribution and eligible eviction pool | Cap oversized fills and check the configured policy |
| Cache writes fail and origin traffic surges | Rejected fills, source concurrency and queue delay | Bound fallback work and combine identical misses |

The pricing service owns freshness and identity rules. The platform team owns memory pressure and admission telemetry. Monitor both source age at delivery and origin traffic during cache loss. Revalidate at purchase time against the authoritative pricing contract.

## Exercises and worked answers

1. **A worker receives a quote at second 27 with a two-second uncertainty allowance. How much time remains?** One second. Subtract 27 and the two-second allowance from 30.
2. **Can a 56-byte budget hold two 24-byte keys if each payload grows to five bytes?** The pair needs 58 bytes. Only one fits under this accounting rule.
3. **Would adding a unique request ID prevent incorrect sharing?** It would eliminate reuse across requests. Identify the actual pricing dimension and encode it or bypass admission when the result is private.

## Sources and validation

Consulted 2026-12-23 UTC. Redis documents [SET expiry options](https://redis.io/docs/latest/commands/set/), [TTL return values](https://redis.io/docs/latest/commands/ttl/) and [memory eviction policies](https://redis.io/docs/latest/develop/reference/eviction/). The examples assume Redis 6.0 or later for KEEPTTL.

The [validation record](../labs/chapter-073/VALIDATION.txt) covers a local model. Redis execution, distributed clock behavior, concurrency and production memory usage remain unverified. Independent technical review and publication approval are pending.
