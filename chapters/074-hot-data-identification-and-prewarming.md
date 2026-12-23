# Chapter 074 — Hot data identification and prewarming

At shift change, a warehouse portal loads its most requested catalog entry before opening the doors. That entry fills the entire prewarming budget. Three smaller entries would fit in the same space. Which choice saves more waiting time, and which one sends fewer requests to the catalog?

## Learning objectives

Allow 35 minutes. Review [shared cache fills](072-cache-aside-and-read-through-patterns.md) and [expiry deadlines](073-cache-keys-ttl-and-eviction.md). You will distinguish request volume from avoidable misses, select candidates under memory and source limits, and evaluate a warmup plan on a later traffic window.

## What makes a key worth loading?

A hot key attracts a large share of requests over a stated interval. Prewarming loads a value before the first foreground request. Its benefit depends on the work that would otherwise occur during that interval.

Suppose one key receives 500 reads in the first minute. If the first request fills the cache and all later requests hit, prewarming saves one foreground load. With 500 simultaneous callers sharing that load, it may spare many people the same wait. With independent workers and no shared cache, each process may instead incur its own miss. Decide whether the objective is source protection, aggregate user waiting time or first-request latency before ranking candidates.

Collect demand at the application boundary, including hits. Database logs omit popular keys already served from memory. Separate foreground traffic from refresh jobs, exports and prior warmups so the mechanism cannot inflate its own popularity estimate. Compare similar shifts by warehouse, day and season. Reserve a later interval for evaluation.

When Redis uses an LFU eviction policy, OBJECT FREQ exposes a logarithmic access counter for a resident key. Its approximate, decaying value can help identify candidates. It cannot reconstruct a complete history of requests for absent or evicted keys. For a large catalog, use bounded frequency summaries to nominate candidates and verify their behavior against sampled application traces.

## A budgeted selection rule

Assume one shared cache starts empty. A first miss loads a complete value. Later requests for that key hit during the short replay. Each key has a known payload size and an estimated incremental source cost in milliseconds. Foreground fills have separate capacity from the six KiB reserved for advance loading. There are no evictions during the replay.

Estimate the probability of at least one request by counting the historical windows containing each key. Count each key once per window. Divide the expected first-miss cost by its size to obtain a priority in milliseconds per KiB.

**Priority = fraction of windows containing the key × miss cost ÷ payload KiB**

This greedy rule is easy to explain and inexpensive to run. It can miss the optimal combination when objects are indivisible or when source-read limits dominate. It also values a key with a one-in-a-hundred chance of use positively. Add a minimum benefit threshold or an explicit charge for advance reads when unused loads are costly.

### Worked example

The four synthetic opening windows are AAAAABCD, AAAAABDE, AAAAABCD and AAAAABCDE. Each letter represents a complete authorized key. The planner may read at most three keys and load at most six KiB. Values must remain valid through second 30, including a request at that instant.

| Key | Windows seen | KiB | Miss cost in ms | Expires at second | Priority in ms/KiB |
|---|---:|---:|---:|---:|---:|
| A | 4/4 | 6 | 12 | 90 | 2 |
| B | 4/4 | 2 | 30 | 90 | 15 |
| C | 3/4 | 2 | 20 | 90 | 7.5 |
| D | 4/4 | 2 | 80 | 30 | 40 |
| E | 2/4 | 2 | 16 | 90 | 4 |

D has the highest score but expires exactly at the required instant. The planner excludes it. B, C and E fill the budget. A receives twenty requests across the four windows, yet its first miss costs only 12 ms. The selected set has an estimated benefit of 30 + 15 + 8 = 53 ms per opening under the model.

## Test against a later shift

The held-out sequence is AAABBCD. Four distinct keys appear. E was loaded but never requested. All requests in this short trace occur before second 30. A demand fill for D can therefore serve its request even though D failed the more conservative prewarming requirement.

| Strategy | Advance attempts | Foreground misses | Sum of foreground miss costs | Total source attempts |
|---|---:|---:|---:|---:|
| Cold start | 0 | 4 | 142 ms | 4 |
| Most requested key A | 1 | 3 | 130 ms | 4 |
| B, C and E | 3 | 2 | 92 ms | 5 |

The selected plan saves 50 ms of modeled foreground miss cost and moves two successful loads out of the opening burst. It also spends one extra source attempt on E. For a system capped at four total attempts, selecting only B and C produces the same 92 ms result on this trace. Use multiple held-out shifts before excluding E permanently.

The sum measures modeled service costs. Concurrent requests can overlap, so an observed change in wall-clock latency or p99 requires a timed workload. The model also assumes a fixed cost per key. A recovering database with a cold buffer cache may behave differently.

## Hands-on lab

Run `python labs/chapter-074/lab.py` from the repository root with Python 3.13.15 as tested. The [lab](../labs/chapter-074/lab.py) uses the standard library and synthetic in-memory traces. It requires no network access or cleanup.

Expect `Plan: ['B', 'C', 'E'] Replay: (2, 92, 5)` followed by six passing tests. The tuple reports foreground misses, summed miss cost in milliseconds and all source attempts.

1. Inspect the repeated-burst test. Adding 100 A requests to each opening leaves the selection unchanged because A already appears in every window.
2. Change the last required instant from 30 to 29. D becomes eligible and leads the ranking. This boundary is especially important when deployment time consumes most of a value’s remaining lifetime.
3. Follow the failed B load. B returns to the foreground miss set. The result becomes three misses, 122 ms and six attempts, including the failed advance read. The next successful run restores the original result.
4. From a Python session in the lab directory, run the smaller plan below. Compare the result with the three-read plan.

```python
from lab import HISTORY, OPENING, plan, replay

small = plan(HISTORY, max_reads=2)
print(small, replay(small, OPENING))
```

Expect B and C with (2, 92, 4). The held-out trace is used only during replay. Selecting directly from it would give an unrealistically favorable estimate.

## Operate prewarming without overwhelming the source

The catalog owner sets a sustainable read budget. The platform team reserves capacity for foreground work and assigns a shared allowance across workers. With 1,000 safe reads/s, 750 expected foreground reads/s and 150 reads/s of reserve, at most 100 reads/s remain. Loading 12,000 keys takes at least 120 seconds at that rate. If the values live for only 60 seconds, the earliest fills can expire before launch. Shrink the candidate set, stagger by expected first use or let demand populate the cache.

Generate a versioned candidate list containing scoped identifiers and estimated sizes. Recheck authorization, source revision and remaining lifetime when fetching. Keep sensitive payloads out of planning logs. Use the normal cache key encoder and the same conditional publication rules as a foreground load. Coordinate overlapping workers so a restart does not multiply the planned read rate.

Pause warming when source latency, errors or queue depth exceed the operating budget. Permit partial completion and let ordinary reads recover missing entries under bounded concurrency. Record advance attempts, successful fills, values used before expiry, unused bytes and demand misses by cohort. Keep a cold comparison group where capacity permits. Count displaced useful entries when prewarming competes with an existing working set.

## Troubleshooting

| Observation | Investigation and response |
|---|---|
| Warmup succeeds but the first request misses | Check namespace, tenant scope, worker locality and the original deadline. Verify through the real read path. |
| Hit rate rises while origin load grows | Include advance attempts and unused fills. Reduce marginal candidates and compare total attempts. |
| One tenant consumes the allowance | Apply per-tenant budgets and compare benefit per byte within each allocation. |
| Popularity changes after a promotion | Shorten the training window, separate campaign traffic and retain a held-out comparison. |

## Exercises and worked answers

1. **What if only one advance read is available?** B wins under the original deadline. Its hit saves 30 ms, leaving 112 ms of foreground cost and four total attempts.
2. **What if E also appears once in the held-out trace?** Cold cost rises to 158 ms. The three-key plan still leaves 92 ms. Both paths now make five source attempts.
3. **Why might the highest-volume key still deserve priority?** Many callers can wait behind one slow fill. A user-wait objective should account for the number of overlapping waiters and their individual delays.

## Sources and validation

Consulted 2026-12-23 UTC. Redis documents [OBJECT FREQ](https://redis.io/docs/latest/commands/object-freq/) and [LFU eviction behavior](https://redis.io/docs/latest/develop/reference/eviction/). Python 3.13 documents [Counter](https://docs.python.org/3.13/library/collections.html#collections.Counter).

The [validation record](../labs/chapter-074/VALIDATION.txt) covers a deterministic planning and replay model. Live Redis, production trace quality, concurrency and measured latency remain unverified. Independent review and publication approval are pending.
