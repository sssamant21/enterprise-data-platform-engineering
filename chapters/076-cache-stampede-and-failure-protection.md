# Chapter 076 — Cache stampede and failure protection

A catalog entry expires just as a shift begins. Twenty callers arrive before the database can return the first description. A shared load solves that problem. Then a cache restart makes thousands of different entries cold at once. Which requests should the service admit while the database recovers?

## Learning objectives

Allow 40 minutes. Review [shared loads](072-cache-aside-and-read-through-patterns.md) and [version fences](075-event-driven-invalidation-and-versioning.md). You will estimate the demand behind a cache miss, bound concurrent source reads, and test recovery when requests fail or callers abandon a shared load.

## How a miss becomes an outage

A **cache stampede** occurs when many callers attempt to regenerate expired or unavailable data at the same time. For one popular key, estimate the arrivals during a fill by multiplying the request rate by the time the value is unavailable. At 800 requests per second and a 250 ms fill, roughly 200 requests arrive during that interval. If every caller issues a separate query, the database can slow down, extending the interval and admitting even more duplicate work.

There are three distinct pressures. Duplicate requests consume redundant work on one key. Distinct misses consume source capacity even with perfect coalescing. Retries add new arrivals precisely when the origin is struggling. Each pressure needs a separate control.

| Pressure | Control | Remaining exposure |
|---|---|---|
| Many requests for A | Share one pending load for A | Every waiter depends on the same outcome |
| Many different cold keys | Limit active loads and bound waiting | Rejected callers need a defined response |
| Rapid repeated failures | Delay the next attempt and add jitter | Other keys can still overwhelm the same dependency |
| Many entries expire together | Spread refreshes ahead of the deadline | A complete cache outage can still bypass the schedule |

A failing cache backend deserves its own short timeout. Treating each timeout as permission to call the database can transfer the entire outage upstream. Send fallback traffic through the same admission controls as ordinary misses.

## Put the checks in the right order

The service first authorizes the request and constructs a key that includes every dimension affecting the result. It returns a fresh value immediately. On a miss, it checks for an existing load before checking the source concurrency limit. Joining existing work requires no new database connection. A caller for a different key must obtain capacity or leave through a bounded fallback.

The lab permits two active source loads. A and B occupy both slots. A third caller for A can join the existing task. A caller for C receives a Busy exception. After A and B finish, C can try again. The policy deliberately avoids a queue for new keys. A short queue can absorb brief bursts, but each queued request needs a deadline and memory. Limit waiters per key separately. A single popular key can exhaust application memory while using only one source connection.

Sharing a task creates two deadlines. Each caller decides how long it can wait. The task has a separate source timeout. Cancelling one caller should leave other waiters able to use the result. If all callers leave, an inexpensive refresh may still be worth finishing. For expensive work, track subscribers and cancel only when doing so is safe. Always release the admission slot when the task ends.

## Work out the fleet budget

Assume database testing established a safe limit of 120 simultaneous reads for this workload. Reserve 48 for checkout and 12 for maintenance. That leaves 60 active catalog loads. With a peak of 15 worker processes, an equal allocation permits four per process. If a rolling deployment temporarily runs 20 workers at four each, they can generate 80 loads. Reducing the limit to three during overlap restores the budget.

Concurrency and rate measure different things. With 60 occupied slots and a mean 250 ms source time, an idealized steady rate is 60 ÷ 0.25 = 240 loads per second. At one second per read, the same admission cap permits about 60 completions per second. Conversely, a source that rejects requests in five milliseconds can receive an enormous attempt rate. Add a rate budget or dependency-wide circuit breaker when failures complete quickly.

A circuit breaker can suspend new work after a sustained failure threshold, then allow a small number of probes. Count failed source operations separately from failed waiters. One failed load shared by 200 callers represents one dependency observation and 200 affected users. Measuring both keeps dependency health and customer impact interpretable.

## Decide when a stale answer is acceptable

The synthetic portal permits a description to remain fresh for ten seconds after loading. From second 10 through just before second 15, a caller explicitly allowed to use stale content can receive it if a refresh fails or admission is denied. At second 15 the service must refuse that old value. The lab evaluates the hard deadline again after the attempted load.

| Time | Event | Result |
|---|---|---|
| 0 s | Load description A | Store fresh deadline 10 and hard deadline 15 |
| 9 s | Read A | Fresh hit |
| 10 s | Refresh fails | Eligible caller receives stale A. Retry delayed until second 13 |
| 10 s | Strict caller requests A | Busy during cooldown |
| 15 s | Source still unavailable | Error, even for the stale-tolerant caller |

This policy waits for a refresh attempt before serving stale content on failure. A background refresh policy can return eligible stale content immediately while one task refreshes it. That improves response time at the cost of serving older values even when the origin is healthy. RFC 5861 describes related HTTP cache controls. The local service sets its own eligibility rules.

Never extend a hard deadline because a refresh failed. A new authorization decision or withdrawal can make content ineligible earlier. For a production cache, recheck the current policy and revision fence before returning a saved fallback or publishing a refresh. Reserve stock and authorize purchases through the authoritative path.

## Hands-on lab — hold two loads open

Run `python labs/chapter-076/lab.py` from the repository root. The [lab](../labs/chapter-076/lab.py) uses Python 3.13.15 and its standard library. Each test creates a fresh event loop and disposable in-memory state. No external service or cleanup is required. Expect five passing tests.

1. **Hot key.** Twenty readers request A while the synthetic source waits on a release event. All receive the description from one source invocation.
2. **Full capacity.** Hold A and B open, try C, then add another A waiter. Verify C is refused, the three accepted callers finish from two source calls and C succeeds after release.
3. **Cooldown.** Fail a cold load at second zero. A request at second two makes no new source call. Restore the source and confirm that second three admits a successful probe.
4. **Stale boundary.** Compare the strict and tolerant responses in the table. The second failure occurs after the stale window closes.
5. **Cancellation.** Cancel the initiating caller. A subsequent reader joins the still-running task and receives the value without a second source call.

The fixture advances policy time manually. The five-second asyncio timeouts protect the tests from a stuck source on the real event loop. The fixture models one process, ordered clock changes and synthetic keys. Its dictionaries have no capacity reclamation. A production implementation needs bounded entry and failure metadata, per-tenant controls and explicit shutdown behavior.

## Production operation and troubleshooting

The cache owner should measure admitted loads, joined callers, admission refusals, stale responses, timeouts and the age of returned data. The database owner should compare those figures with query latency, connection occupancy and useful completions. Keep high-cardinality keys and private payloads out of metrics.

| Observation | Investigation and recovery |
|---|---|
| Database calls stay low while application memory grows | Count waiters on each pending task. Cap fan-in and expire abandoned requests. |
| Traffic returns in waves every three seconds | Inspect synchronized cooldowns across workers. Add bounded randomized backoff and stagger recovery probes. |
| Distinct cold keys bypass per-key cooldown | Apply a shared origin budget and reserve capacity for critical reads. |
| Clients retry every Busy response | Assign retry ownership to one layer, cap attempts and honor the original request deadline. |

Recover in stages. Admit a small probe population, verify origin latency and successful fresh responses, then raise the cap gradually. Restart background prewarming only after foreground traffic has stable capacity. Rehearse cache loss with a synthetic workload before increasing production concurrency.

## Exercises and worked answers

1. **Twenty workers each coalesce a simultaneous miss for the same key. How many source calls can still occur?** Up to twenty if each process owns its own pending map and receives a request.
2. **Why can an aggressive retry policy defeat coalescing?** One failure wakes all waiters. If they independently retry across processes, they can create another burst. Coordinate the next attempt and bound retries.
3. **A refresh starts at second 14 and fails at second 16. Can the stale value be returned?** No. The hard deadline passed while the caller waited. Check eligibility at response time.

## Sources and validation

Consulted 2026-12-23 UTC. See [AWS guidance on timeouts, retries and jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/), [RFC 5861 on serving stale HTTP responses](https://www.rfc-editor.org/rfc/rfc5861.html) and [Python 3.13 task shielding](https://docs.python.org/3.13/library/asyncio-task.html#shielding-from-cancellation).

The [validation record](../labs/chapter-076/VALIDATION.txt) covers local asynchronous behavior. Distributed coordination, live Redis, production load and authorization remain untested. Independent technical review and publication approval are pending.
