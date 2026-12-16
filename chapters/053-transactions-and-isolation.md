# Chapter 053 — Transactions and isolation

A warehouse has five scanners left. One checkout reserves four. Another reserves three. The inventory table now says two are available, and its nonnegative balance constraint still passes. Where did the first reservation go?

## Learning objectives

Allow 45 minutes. Bring basic SQL and the constraint model from [Chapter 052](052-constraints-and-business-invariants.md). You will trace two database sessions, identify a lost update, choose a transaction boundary and distinguish a retryable conflict from an ordinary stock rejection.

## What must happen together?

A transaction groups operations into one decision. **Atomicity** makes the changes succeed or fail together. **Isolation** defines what concurrent transactions can observe and which combinations of operations can commit. **Durability** concerns the survival of an acknowledged commit under a specified failure model. The business supplies the consistency rule. Here, with no deliveries or returns, remaining units plus accepted quantities must equal the five units we started with.

Suppose checkout A reads five in a standalone query. Checkout B subtracts four and commits. A then writes the value it calculated earlier, five minus three. The database executes each statement correctly, but the two units now recorded plus seven promised units total nine. Even a database that serializes every write can accept this sequence. A split its decision across two transactions and carried the stale value in application memory.

For one stock row, move the condition and arithmetic into the same statement. The service validates a positive integer quantity and binds it to both parameters.

```sql
UPDATE stock SET units = units - ?
WHERE sku = 'S' AND units >= ?;
```

One affected row means the decrement succeeded within the current transaction. Zero means the predicate found no eligible row. In this lab the SKU always exists, so zero means insufficient stock. A production endpoint must define how it handles missing SKUs. A negative quantity would add inventory, which explains the input check.

## How isolation changes the outcome

A **dirty read** sees another transaction’s uncommitted work. A **nonrepeatable read** sees a different committed value when the same row is read again. A **phantom** changes the set matching a repeated predicate. A stable snapshot can prevent these observations while still allowing decisions based on old data.

At Read Committed in PostgreSQL 17, successive ordinary SELECT statements can see different committed states. Repeatable Read gives a stable transaction snapshot after the first qualifying statement. A stronger requirement is **serializability**. Successful transactions must produce an outcome consistent with some serial execution. An engine may abort a transaction to preserve that guarantee. Applications must be prepared to repeat the decision from its inputs.

Consider two depots that must keep at least one emergency scanner available between them. Both start with one. Each transaction reads a total of two and takes the unit at a different depot. Under snapshot isolation with only same-row write conflicts, both can commit. This is **write skew**. Each local balance is valid and the combined reserve is zero. Options include a shared reserve row updated by every allocation, or serializable transactions covering the total and the decrement. The shared row concentrates contention. Serializable execution needs a retry budget. This example illustrates a multi-writer risk. SQLite serializes writers, so the lab demonstrates a different outcome.

## Two sessions in SQLite

The lab uses a local file in write-ahead logging (WAL) mode. Readers can retain an older snapshot while a writer commits. Only one writer can hold the write transaction at a time. A deferred BEGIN acquires its read snapshot at the first read in this example.

| Step | Session A | Session B | Committed units |
|---|---|---|---:|
| 1 | BEGIN, read 5 | Idle | 5 |
| 2 | Keep snapshot | Reserve 4 in one autocommitted statement | 1 |
| 3 | Read 5 again | Read 1 | 1 |
| 4 | Try to reserve 3, receive SQLITE_BUSY_SNAPSHOT | Idle | 1 |
| 5 | Roll back, BEGIN IMMEDIATE, retry and match zero rows | Idle | 1 |

Waiting longer cannot turn A’s old snapshot into the latest state. Release it and evaluate the request again. The new result is a business rejection. Repeating that rejection in a tight loop would waste capacity.

BEGIN IMMEDIATE requests writer access up front. It suits a short operation known to write. Using it for a slow report would keep other writers waiting. The lab sets the busy timeout to zero so a second writer immediately receives SQLITE_BUSY. Production timeouts should reflect the caller’s deadline and measured lock duration.

## Hands-on lab

From the repository root run `python labs/chapter-053/lab.py`. The [lab](../labs/chapter-053/lab.py) uses Python 3.13.15 and SQLite 3.50.4 as tested. Use a writable local temporary directory with WAL support. The standard library opens two connections per test and explicitly orders their operations. Connection cleanup runs before temporary directory removal.

Expect five tests and a final OK. In the rollback test, the writer sees one unit and the observer sees five. After rollback both see five. The stale-write test deliberately asserts the erroneous balance of two to reproduce the original incident. The snapshot test instead ends at one with only B accepted.

In a disposable copy, replace the stale absolute UPDATE in the stale-write test with `self.assertFalse(reserve(self.a, 3))`. Predict the new balance. The old assertion should fail because one remains. Change the expected value to one and rerun. This experiment isolates the effect of evaluating availability at write time.

## Production design and troubleshooting

The inventory service should own the stock mutation. Authorize access to the warehouse and SKU before opening the transaction. Within it, claim a unique request identifier, conditionally decrement stock and record the outcome. Associate the identifier with the original request parameters so a reused key cannot silently reserve a different quantity. Persist any fulfillment event in an outbox in the same commit. A separate publisher delivers it, and consumers deduplicate by event ID. Keep remote calls outside the writer’s critical section.

| Observation | Interpretation and response |
|---|---|
| Writer acquisition fails | Measure time holding the writer slot. Back off with jitter within a bounded deadline and shed excess load. |
| Snapshot upgrade fails | Roll back and replay all dependent reads and writes with a fresh snapshot. |
| Connection drops during commit | Outcome is uncertain. Look up the durable request record on the authoritative database before retrying with the same key. |
| WAL file keeps growing | Inspect long-lived readers and checkpoint progress. Bound report duration and monitor disk headroom. |
| Stock and promises diverge | Reconcile accepted quantities against inventory movements at a common cutoff. Trace imports and administrative writes as well as checkout. |

Track attempts per request, commit latency, transaction duration and conflicts separately from stock rejections. If a single writer becomes the throughput limit, measure queueing before partitioning by warehouse. Partitioning helps independent orders but moves cross-warehouse reservations into a coordination problem. Define who releases partial holds after a failure before adopting it.

## Exercises and worked answers

1. **A reserves three first. Can B reserve four?** Two remain. B matches zero rows. Either arrival order preserves the five-unit conservation rule, although different customers succeed.
2. **Does a stable read guarantee a later write will succeed?** No. The lab’s reader keeps seeing five after B commits, then fails when it tries to upgrade its snapshot.
3. **Would retrying only the final write repair write skew?** The decision depends on both depots. Recompute the total inside a fresh transaction with the chosen coordination mechanism.
4. **Can a successful UPDATE trigger immediate shipment?** A later operation can still abort the transaction. Release fulfillment from a committed event and make delivery retries safe.

## Sources and validation

Consulted 2026-12-16 UTC. SQLite documents [isolation and snapshot upgrades](https://www.sqlite.org/isolation.html), [transaction modes](https://www.sqlite.org/lang_transaction.html) and [WAL checkpointing](https://www.sqlite.org/wal.html). The comparison uses [PostgreSQL 17 transaction isolation](https://www.postgresql.org/docs/17/transaction-iso.html).

The [validation record](../labs/chapter-053/VALIDATION.txt) covers five ordered two-connection SQLite tests. PostgreSQL behavior, load, crash durability and fulfillment delivery remain outside the lab. Independent review and publication approval are pending.
