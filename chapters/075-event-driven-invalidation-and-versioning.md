# Chapter 075 — Event-driven invalidation and versioning

A warehouse portal displays a pump for $12.00. The catalog changes the price to $13.50 and sends an invalidation. The cache removes the old quote. A moment later a slow reader finishes loading the $12.00 price and puts it back. The message arrived, and the handler ran successfully. What evidence should the cache have kept?

## Learning objectives

Allow 40 minutes. Review [miss coordination](072-cache-aside-and-read-through-patterns.md) and [expiry deadlines](073-cache-keys-ttl-and-eviction.md). You will trace an invalidation through a durable publication path, design a per-key revision check and test which guarantees survive eviction, replay and a failed cache fill.

## Remember the minimum acceptable revision

The catalog assigns a strictly increasing revision to each tenant and SKU. The value and revision come from the same committed source read. Each revision describes one complete, immutable price in integer USD cents. A retry must preserve the revision and amount. The service derives tenant scope from authorized context.

A **version fence** records the lowest revision a cache may accept for one key. If a notification says revision 8 committed, the cache can discard revision 7 without learning the new price. Retaining the number 8 lets it reject a delayed reader even while the price entry is absent.

| Operation | Decision |
|---|---|
| Receive invalidation r | Raise the fence to the greater of its current value and r. Remove any price older than r. |
| Receive a fill below the fence | Reject the fill and request a sufficiently recent source read. |
| Receive the same resident revision and amount | Treat the delivery as a duplicate. |
| Receive the same resident revision with another amount | Preserve the resident value and investigate the producer. |
| Accept a fresh fill | Store the revision and price together and advance the fence to that revision. |

A fill can advance the fence before its event arrives. The handler uses a strict less-than comparison when removing an entry. An invalidation for revision 8 arriving after a valid revision 8 fill should leave that fill available. A duplicate event then has no additional effect.

## Follow one delayed read

The north warehouse uses SKU A. A background refresh starts while the cache still holds revision 7. The source returns a snapshot to the refresh worker, which pauses before publishing it.

| Step | Action | Fence | Cached price |
|---|---|---:|---|
| 1 | Store revision 7 | 7 | 1200 cents |
| 2 | Refresh captures revision 7 | 7 | 1200 cents |
| 3 | Source commits revision 8 and the event reaches the cache | 8 | Empty |
| 4 | Refresh tries to publish revision 7 | 8 | Empty |
| 5 | A new read obtains revision 8 | 8 | 1350 cents |

The rejection at step 4 must also affect the caller. Returning the discarded $12.00 result directly to the client would defeat the freshness rule. Retry against an authoritative path within the request deadline or report that a current quote is unavailable.

There is still an interval between source commit and event processing. During that interval a cache can serve the old value. A caller that just committed revision 8 can carry a minimum revision for its next read. If the cache cannot satisfy it, consult the source. Confirm the price again when accepting an order.

## Publish and consume the change

Write the price and an outbox record in the same source transaction. A relay publishes the scoped key, revision, operation and event identity. Record publication progress durably. A relay crash after sending can produce a duplicate. A consumer should acknowledge only after its own update succeeds. The [CDC replay model](056-wal-replication-and-cdc.md) explains why per-key revisions and stream checkpoints answer different questions.

An invalidation carries little data and keeps price calculation inside the catalog service. It also shifts reload work to the next reader. A full-value event can avoid that miss, at the cost of a larger message, a shared serialization contract and more places where a sensitive price can appear. Use complete versioned values when skipping intermediate states is safe. A sequence of adjustments requires its own ordered application rules.

Redis Pub/Sub has at-most-once delivery. A disconnected worker can miss a notification. A retained stream gives consumers a replay path when retention and persistence cover the outage. Members of a Redis Streams consumer group divide work. If every process owns a private cache, one group distributing each event to a single worker leaves other copies stale. Use independent subscriptions with recovery positions, invalidate a shared tier and bound local lifetimes, or verify a shared generation before local reuse.

## Make comparison and publication atomic

A worker that reads a fence, waits and then writes unconditionally can cross a newer invalidation. The lab uses SQLite transactions to serialize those changes. The fill begins with BEGIN IMMEDIATE, reads the fence and updates both tables before committing. The invalidation raises the stored revision and removes an older price in one transaction.

In Redis, a short server-side function can compare and mutate colocated state without another command interleaving. Validate inputs before mutation. Redis scripts do not provide the SQLite rollback behavior demonstrated below. Keep the function bounded because its execution delays other server work. A separate durable ledger and a disposable cache need explicit coordination if they cannot share an atomic operation.

If the fence disappears when a price is evicted, an old fill may enter an empty cache. Budget for the marker independently. At 10 million keys, even an eight-byte revision alone uses 80 MB before keys and storage overhead. Keep the fence through the longest possible stale delivery, including delayed refreshes, replica lag and replay after recovery. When that bound is unknown, restore a trusted baseline or start a new generation and reject work from prior generations before reopening reads.

## Hands-on lab — replay every delivery order

Run `python labs/chapter-075/lab.py` from the repository root. The [lab](../labs/chapter-075/lab.py) uses Python 3.13.15 and SQLite 3.50.4 as tested. Each case creates a disposable database with a fence table and a price table. Registered cleanup closes connections and removes the temporary directory. Expect six passing tests.

1. **Delayed fill.** Watch revision 8 remove the old price and block the pending revision 7 fill. Revision 8 can then supply the new amount.
2. **All delivery orders.** Permute an old fill, the invalidation and a new fill. Each of the six orders uses a distinct SKU. Every final price must be revision 8 at 1350 cents.
3. **Duplicate and conflict.** Replay the same revision and then supply a different amount at that revision. The second submission raises an error and preserves the accepted amount.
4. **Eviction and reopen.** Remove the disposable price for revision 9 and reopen the file. A delayed event for revision 8 cannot lower the fence. A revision 9 refill succeeds.
5. **Failed admission.** A negative amount violates the price constraint after the attempted fence write. SQLite rolls back both operations. The valid revision 9 fill then succeeds because the invalid revision 10 never committed.
6. **Tenant scope.** A north invalidation at revision 8 has no effect on south’s revision 2 for the same SKU.

The fixture assumes trustworthy, immutable source revisions. After eviction it retains only a number, so equal-revision payload conflicts can be detected only while the value is resident. Persist a canonical payload digest with the fence if detection must survive eviction. The permutations exercise sequential schedules. They do not simulate network partitions or simultaneous writers.

## Operate and troubleshoot

The source owner defines version order and ensures that every write path publishes committed changes. The cache owner monitors oldest unprocessed event age, consumer lag, stale-fill rejections, conflicts and reload traffic. Restrict publication privileges. A bogus high revision can block valid fills for a key. Avoid logging private values when investigating conflicts.

| Symptom | Investigation and response |
|---|---|
| Price reverts after a restart | Check fence recovery and old worker generations. Suspend reuse until a trusted source position is restored. |
| One process stays stale | Inspect subscription membership and local checkpoints. Reconcile every private copy affected by a delivery gap. |
| Reloads return revisions below the fence | Measure replica progress. Route bounded retries to a current source and coalesce requests. |
| Repeated equal-revision conflicts | Compare source identity, revision assignment and currency scope. Quarantine contradictory messages for the source owner. |

## Exercises and worked answers

1. **Revision 11 is cached when invalidation 10 arrives. What changes?** The fence stays at 11 and the value remains available.
2. **A product is withdrawn at revision 12. Can an ordinary revision 12 price fill be accepted?** The lab models price changes only. For withdrawal, record the operation with the fence and reject live values at that revision. Require an authorized later revision for relisting.
3. **A consumer is offline for nine hours and the stream retains six. Is replay sufficient?** The earliest three hours may be missing. Rebuild affected state from an authoritative snapshot and resume from a coordinated stream position.

## Sources and validation

Consulted 2026-12-23 UTC. Redis documents [Pub/Sub delivery](https://redis.io/docs/latest/develop/pubsub/), [Streams and consumer groups](https://redis.io/docs/latest/develop/data-types/streams/) and [server-side execution](https://redis.io/docs/latest/develop/programmability/).

The [validation record](../labs/chapter-075/VALIDATION.txt) covers the local SQLite model. Redis execution, distributed delivery, production authorization and load testing remain unverified. Independent review and publication approval are pending.
