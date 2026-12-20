# Chapter 060 — PostgreSQL transactional integration lab

A warehouse has five scanners. Checkout R1 reserves four, commits, and loses its response. The client retries. A second customer requests three. The fulfillment team needs exactly one reservation to pack, and the stock screen should show one available scanner. Which database records prove that happened?

## Learning objectives

Allow 50 minutes. Bring the guarded update from [Chapter 053](053-transactions-and-isolation.md) and the replay model from [Chapter 056](056-wal-replication-and-cdc.md). You will combine a request receipt, stock update and fulfillment event in one PostgreSQL transaction, test an ambiguous retry and verify rollback after a successful function call.

**Draft status.** Four offline checks passed. The PostgreSQL 17 integration run remains pending. The tables below describe expected results.

## Define the contract before the transaction

One request token identifies one immutable pair of SKU and positive quantity for a single synthetic tenant. The first valid submission records either acceptance or a stock decline. Retrying identical input returns that decision. Reusing the token with different valid input raises an error. A decline is final for that token, even if stock is replenished. A new purchase attempt needs a new token.

Three relations carry the evidence. Stock holds available units. Requests records the inputs and decision. An outbox records the intention to notify fulfillment, keyed by request token. The production publisher can join to the immutable receipt for the SKU and quantity. The lab stops at the outbox boundary.

For this fixture, available units plus quantities on accepted requests must equal five. Every accepted request needs one event. Every decline needs zero. A foreign key requires a matching request, but a decline also has a request row. Testing event ownership catches a mistake that a row count or foreign key alone would miss.

## Trace the write path

1. Insert a pending receipt using ON CONFLICT (token) DO NOTHING. The primary key arbitrates ownership. PL/pgSQL sets FOUND according to whether the statement affected a row. Inspect it before executing another SQL statement.
2. If the insert lost the claim, read the original receipt and compare inputs. A mismatch raises SQLSTATE 22023. An identical replay returns the stored decision before touching inventory.
3. For a new claim, subtract only where the SKU matches and units are sufficient. The input constraint rejects zero and negative quantities. The foreign key rejects an unknown SKU. A valid request matching no eligible stock row becomes a decline.
4. On acceptance, insert the fulfillment event. Finalize the receipt in the same transaction. The caller acknowledges success only after COMMIT. An exception anywhere before commit can still undo the operation.

A direct fulfillment call before commit could ship an order that rolls back. A call after commit can be lost if the process exits between those actions. A transactional outbox moves the delivery obligation into the database. It adds storage, publishing lag and a retry queue. Downstream consumers still need durable deduplication because a publisher can fail after sending and before recording delivery.

## Run the PostgreSQL lab

Use PostgreSQL 17 with a matching psql client and a disposable local database named edpe_lab. Use an existing local lab role with temporary object privileges and access to PL/pgSQL. If the database needs creating, run `createdb -h localhost edpe_lab` under a local role authorized to create databases. From the repository root, start a fresh client process.

```sh
psql -X -h localhost -d edpe_lab -v ON_ERROR_STOP=1 -f labs/chapter-060/lab.sql
```

The [SQL script](../labs/chapter-060/lab.sql) creates session-local tables and a function in pg_temp. The first transaction commits R1. The second transaction performs the replay, rejects a changed payload, records R2 and tests a failed R3. Run the entire file on one connection. A transaction-mode proxy may reassign the backend between commits and lose access to those objects.

Expect exit status zero and these final query results. Any unhandled exception should stop the script. Save the server and client versions, exit status and complete output with the test record.

| Relation | Expected rows |
|---|---|
| stock | S with 1 unit |
| requests | R1 accepted, R2 declined |
| outbox | R1 reserved |

The psql process exits after the file finishes. PostgreSQL then releases all temporary tables and the temporary function. A separately created empty lab database remains available for reruns. Each fresh session starts from five units. The two transactions exercise a retry across a commit while retaining one session. Real reconnect recovery requires persistent receipts.

### Inspect the failure boundaries

R1 takes four units. Its identical retry should succeed even though only one unit now remains. Rechecking availability before looking up the receipt would return the wrong result. The next call deliberately changes R1 to three units. The nested exception handler accepts only the expected invalid-parameter error. If the function silently accepts the change, the test raises a different exception and stops.

R2 needs three units and sees one. It leaves a decline and no event. R3 then takes the last unit inside a PL/pgSQL block with an exception handler. The test raises a dedicated error after the function returns. Catching that error rolls back the block’s database changes while retaining R2 from the enclosing transaction. A successful function return alone would have been premature evidence of a sale.

### Offline checks

Run `python labs/chapter-060/check.py` with Python 3.13.15 and SQLite 3.50.4 as tested. The [checker](../labs/chapter-060/check.py) extracts the table definitions, token claim and guarded update from the SQL file, adapting parameter syntax for SQLite. Expect four passing checks for the unique claim, guarded decrement, invalid quantity and orphan event. The checker closes each in-memory connection. PostgreSQL function compilation, exception handling and commit behavior require the psql run above.

## What changes with competing sessions?

The fixture isolates each session. To reason about production, imagine two transactions sharing persistent tables at Read Committed. R1 updates five units to one and holds the row lock. R2, with its own token, attempts to reserve three. If R1 commits, PostgreSQL rechecks the update predicate against the changed row and R2 declines. If R1 rolls back, R2 can take three and leave two. A second submission of R1 instead competes first on the unique receipt key. After a committed conflicting insert, the next statement can read the winner under Read Committed.

Keep receipts stable through the retry horizon. At stronger isolation levels, a conflicting operation can require a full transaction retry. For an order spanning several SKUs, lock rows in a consistent order and define whether a shortage rejects the entire order. A single conditional update cannot enforce a cross-row allocation rule.

## Production operation and troubleshooting

The checkout owner should use durable, schema-qualified tables, derive tenant identity from authorization and include it in request, inventory and event keys. Restrict direct writes so callers cannot commit pending receipts outside the intended workflow. Keep the publisher’s permissions narrow. Retain receipts through the maximum replay window and budget for their indexes and cleanup.

Monitor lock wait, transaction duration, duplicate claims, declines and oldest unpublished event age. A popular SKU serializes competing updates. Adding connections can increase waiting. Keep network calls outside the transaction and use bounded retries with the same token after an uncertain result.

| Symptom | Investigation and response |
|---|---|
| Temporary relation missing after commit | Check for a session change or a client that ran only part of the file. Rerun in one fresh direct session. |
| R1 returns a different decision on retry | Verify receipt retention and input identity. Check the authoritative writer before submitting new work. |
| Stock is correct but fulfillment is late | Compare accepted tokens with outbox keys and delivery acknowledgements. Repair the publisher without repeating the decrement. |
| Lock timeout or deadlock | Roll back the failed transaction, inspect competing lock order and retry within the request deadline. |

## Exercises and worked answers

1. **What if R3 commits instead of raising the test error?** Stock becomes zero, R1 and R3 each have an event, and R2 remains declined. The original reconciliation must then fail.
2. **Why store a decline?** Without a durable decision, the same retry could become an acceptance after replenishment. That changes the client contract.
3. **Can two independent runs of this file demonstrate contention?** Each connection has its own temporary tables. A concurrency test needs a shared isolated fixture and explicit coordination of two sessions.

## Sources and validation

Consulted 2026-12-19 UTC for PostgreSQL 17. See [INSERT and conflict handling](https://www.postgresql.org/docs/17/sql-insert.html), [Read Committed](https://www.postgresql.org/docs/17/transaction-iso.html), [PL/pgSQL exception handling](https://www.postgresql.org/docs/17/plpgsql-control-structures.html) and [psql script execution](https://www.postgresql.org/docs/17/app-psql.html).

The [validation record](../labs/chapter-060/VALIDATION.txt) documents the unavailable PostgreSQL runtime. Live integration, concurrent execution, delivery recovery and independent technical review remain pending.
