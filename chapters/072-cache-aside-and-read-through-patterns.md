# Chapter 072 — Cache-aside and read-through patterns

Twenty packing stations request the same product description just after a cache restart. Each gets the right answer. The catalog database sees twenty identical reads. A second implementation serves the same burst with one read. Two design decisions explain the difference. Who owns a cache miss? Which requests can share the work?

## Learning objectives

Allow 40 minutes. Review the key and expiry model in [Chapter 071](071-caching-fundamentals-and-data-structures.md). You will choose where to handle a miss, trace a stale fill after invalidation, and test how a shared load behaves when one caller cancels or the source fails.

## Who owns the miss?

With **cache-aside**, application code looks up a key. On a miss it reads the authoritative store, decides whether to cache the result and returns the value. This gives the application a place to bypass caching for individual requests, combine several sources or use different failure policies. When multiple services implement their own versions, they can disagree about key scope, freshness and which errors are safe to cache.

With **read-through**, a caller asks a cache abstraction for a value. The abstraction invokes a configured loader on a miss. The loader can be application code inside a library or a component of a managed cache. The caller sees one read operation. The component owner must make loader deadlines, failures, invalidation and observability part of that contract.

| Decision | Cache-aside example | Read-through example |
|---|---|---|
| Public operation | Catalog handler reads cache and source | Catalog handler calls get on a loading cache |
| Admission | Handler caches only reusable descriptions | Loader policy accepts validated descriptions |
| Source failure | Handler chooses fallback per endpoint | Component exposes a defined failure to all waiters |
| Useful fit | Different requests need different source paths | Many callers share one lookup and freshness policy |

Both designs can combine concurrent misses for a key. This is called **request coalescing**. Both can also issue redundant reads if implemented without coordination. The lab deliberately compares an uncoordinated cache-aside handler with a coalescing read-through implementation. The call-count reduction comes from sharing the load.

## Trace the work behind a cold key

The synthetic catalog stores a pump under the pair (north, A). Each caller is already authorized for its tenant. A second tenant uses the same SKU for a seal. The loading cache maintains two maps. One stores completed values. The other stores the task currently loading each key.

1. A caller checks the completed map. On a miss, it checks for a pending task.
2. The first caller registers a loader task before yielding control to another caller. Later callers find that task and await it.
3. When the loader returns, it checks whether it still owns the pending entry. If so, it publishes the result and removes its pending entry.
4. If the loader fails, its waiters receive the failure. The pending entry is released so a later request can try again.

The example uses a single Python event loop with the default task scheduler. Registration contains no intervening await. A multi-threaded implementation needs a synchronized lookup and registration step. Keep slow source operations outside the shared lock so a delayed pump lookup cannot block an unrelated seal lookup.

A waiter can lose interest earlier than its peers. The lab uses asyncio.shield so cancelling one waiter leaves the shared task running. The cache keeps a strong reference until completion. In production, give that task its own deadline and decide whether to continue when every waiter has left. Bound pending keys and waiters per key to keep an outage from exhausting memory.

## The invalidation race

Suppose the source returns a snapshot taken at the start of a slow read. A write commits before the read finishes.

| Step | Source | Cache action |
|---|---|---|
| 1 | pump | A miss starts task T1, which captures pump |
| 2 | pump kit | The writer commits the correction |
| 3 | pump kit | Invalidation clears the stored value and detaches T1 |
| 4 | pump kit | T1 finishes with pump and fails its ownership check |
| 5 | pump kit | A fresh request loads and publishes pump kit |

Removing only the completed value at step 3 would leave T1 free to repopulate it with stale data. The lab rejects that result with a Superseded exception. The caller can retry within its remaining deadline. The old task’s cleanup checks ownership again so it cannot remove a newer task registered for the same key.

The guarantee begins once this process observes invalidation. Another worker might miss the event, or a replica might return old data to a newly started load. For stronger requirements, carry a committed source revision, retain the highest invalidation revision and conditionally publish only sufficiently recent results. Coordinate persistent change delivery with the write as described in [Chapter 056](056-wal-replication-and-cdc.md). A revision check needs an atomic comparison at the shared destination. Where a stale value could authorize a transaction, perform the decision against authoritative state.

## Hands-on lab — control the timing

Run `python labs/chapter-072/lab.py` from the repository root. The [lab](../labs/chapter-072/lab.py) uses Python 3.13.15 and the standard library. Each test gets an isolated event loop and fresh in-memory state. No network or persistent resources are required. Expect six passing tests.

The source sets a started event after capturing a value and waits on a release event. The test can therefore change the source or cancel a caller while a read is in progress. The two-second waits are safeguards against a stuck test. They are unrelated to a production latency objective.

- **Burst.** Twenty callers read the cold key. The uncoordinated path starts twenty source loads. The shared path starts one. A subsequent warm read leaves that count at one.
- **Invalidation.** Change pump to pump kit while the first load is suspended. Verify that the old caller receives Superseded and the next read returns the correction.
- **Failure and retry.** Simulate a connection error. Both the completed and pending maps must be empty afterward. Restore the source and repeat successfully.
- **Cancellation.** Cancel the first waiter and release the loader. The remaining caller receives pump from the original source call.
- **Tenant isolation.** Read the same SKU under north and south. The two results differ and require two loads.

The fixture omits expiry and capacity eviction to isolate coordination. A long-lived implementation needs both. It also needs a cache-backend failure policy when the lookup or fill itself can time out.

## Capacity and production operation

For the twenty-request burst, source calls fall by 19, or 95%. This measures load amplification. It cannot establish a 95% latency improvement because all waiters still depend on the same source response. With four independent worker processes receiving five simultaneous requests each, process-local coordination can still produce four loads for one cold key.

A shared coordination service can reduce duplicate work across processes, at the cost of another dependency and lease management. If a lease expires during a slow load, a second worker can begin. Protect publication with a revision or ownership check. For inexpensive reads, tolerating one fill per worker may cost less than distributed coordination.

The application owner should measure warm hits, cold callers, distinct loads, joined waiters, source latency, rejected stale fills and retry outcomes. Compare cold callers divided by source loads over the same completed cohort. A ratio of twenty in the shared test means one source request served twenty callers. Pair that metric with tail latency and failed waiters. A single slow loader can delay an entire group.

Use a bounded fallback when the cache service is unavailable. Reserve source capacity for critical operations and shed excess work before connection pools saturate. A confirmed missing product may merit a short negative entry that is invalidated on creation. A timeout supplies no evidence of absence. Keep failures distinct from missing records in both cache values and metrics.

## Troubleshooting

| Symptom | Investigation and response |
|---|---|
| Several source reads per cold key | Check worker boundaries and whether the complete keys match. Inspect registration for a yield before ownership is established. |
| Updated value reverts | Compare source commit, invalidation and fill completion order. Reject obsolete owners and verify source revision. |
| Requests keep receiving the same failure | Inspect cleanup of failed tasks and cached error values. Release only the failed task’s own entry and bound retries. |
| Unrelated tenants share a result | Stop serving affected entries, inspect both pending and completed keys and validate authorization before reuse. |

## Exercises and worked answers

1. **Would moving the plain cache-aside code into a library guarantee one source call?** No. The library must also coordinate concurrent misses.
2. **What if the source changes before the writer commits and an invalidation arrives early?** A new loader could still read the prior committed value. Publish invalidation from committed changes and check the returned revision.
3. **How many source calls can twenty simultaneous requests for twenty distinct cold keys generate?** Twenty. Coalescing only combines identical keys. Use a separate concurrency budget for distinct misses.

## Sources and validation

Consulted 2026-12-22 UTC. Microsoft documents [cache-aside and read-through behavior](https://learn.microsoft.com/en-us/azure/architecture/patterns/cache-aside). Python 3.13 documents [task cancellation and shielding](https://docs.python.org/3.13/library/asyncio-task.html#shielding-from-cancellation) and [isolated asynchronous tests](https://docs.python.org/3.13/library/unittest.html#unittest.IsolatedAsyncioTestCase).

The [validation record](../labs/chapter-072/VALIDATION.txt) covers local asynchronous behavior. Distributed invalidation, live Redis, production authorization and load testing remain unverified. Independent technical review and publication approval are pending.
