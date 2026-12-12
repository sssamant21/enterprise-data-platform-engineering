# Chapter 037 — Ordering, idempotency and duplicate delivery

**Draft · 35 minutes including lab**  
Prerequisites — SQL transactions and the per-partition restart rules in [Chapter 033](033-kafka-topics-partitions-and-consumer-groups.md).

## Learning objectives

Choose the scope within which operations need ordering, distinguish a repeated intent from a second valid movement, and recover an interrupted consumer while preserving its inventory balance and original response.

## The delivery that arrives twice

A bin holds two pumps. A receiving clerk records five arrivals. A picker then removes four. The correct final balance is three. If the receiving acknowledgment is lost and a retry applies the arrival again, the balance rises to eight. If the pick arrives first, it asks the system to remove four pumps from a bin holding two.

Those failures require different evidence. The receiving receipt answers whether an operation already succeeded. The bin sequence answers which movement may execute next. A timestamp by itself answers neither question. Two scanners can share a timestamp, and a disconnected scanner can deliver an older scan after a newer one.

## Specify the operation

A producer assigns a stable event ID when it first records an intent. A single authority for each bin allocates consecutive movement numbers as it commits movements. The example assumes that every allocated number represents a committed event available for replay. Database sequences that permit gaps after aborted transactions require another continuity mechanism, such as an explicit predecessor revision.

| Field | Example | Contract |
|---|---|---|
| Scope | distributor west, bin A7 | Scope identifies the ledger whose stock must stay nonnegative |
| Event ID | arrival-101 | Every attempt to publish this movement carries the same identity |
| Sequence | 1 | The destination requires the previous movement to have committed |
| Signed quantity | +5 pieces | Units and direction form part of the immutable intent |
| Receipt | balance 7 at sequence 1 | A retry can recover the original result after later movements |

An operation is idempotent when repeating it preserves the effect of applying it once. Adding five is inherently repeatable only with an identity check or equivalent state. Two trucks may each deliver five pieces. Hashing the quantity and SKU alone would suppress a legitimate delivery. Bind the ID to authenticated producer scope and compare the immutable payload when an ID reappears. [AWS guidance on retryable APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)

## Commit the decision and its evidence together

1. Acquire a transaction protecting the bin and its receipt namespace. Look up the event ID before checking the current bin sequence. A successful old event can arrive long after its successor.
2. On an identical replay, return the stored result. If the ID names a different quantity, sequence or bin, quarantine the conflict and retain the first receipt.
3. For a new event, require the expected successor and check the projected balance. Treat a future sequence as a gap. A second ID claiming an applied sequence needs reconciliation with the producer.
4. Write the balance, new sequence and receipt in the same transaction. Acknowledge after commit. A crash before commit rolls back both records. A crash after commit leaves a receipt the retry can find.

The lab uses SQLite BEGIN IMMEDIATE to acquire a write transaction before reading the receipt. A production store with row-level locks can serialize work per bin. Put a uniqueness constraint on the scoped ID and on the bin/sequence pair. Handle transaction conflicts by retrying the whole transaction within a bounded deadline. [SQLite transaction semantics](https://www.sqlite.org/lang_transaction.html)

## Follow the receipts

| Delivery | Decision | Stored bin | Response |
|---|---|---|---|
| pick, sequence 2, −4 | Defer until sequence 1 is available | 2 at sequence 0 | Gap |
| arrival, sequence 1, +5 | Commit | 7 at sequence 1 | 7 |
| pick, sequence 2, −4 | Commit | 3 at sequence 2 | 3 |
| arrival, sequence 1, +5 | Retrieve original receipt | 3 at sequence 2 | 7 |
| arrival, sequence 1, +6 | Reject conflicting intent | 3 at sequence 2 | Conflict |

The last successful retry returns seven because the caller asked about the receiving operation. A separate current-balance query returns three. Giving both responses explicit revision fields prevents a client from displaying an old receipt as live stock.

Partitioning by bin can reduce reordering while preserving parallelism across bins. A transfer that removes four from one bin and credits another spans two ordering scopes. Use an atomic transfer when both balances share a transaction boundary. Across services, model a reservation, transfer ID and settlement state, then reconcile outstanding transfers. A receipt in one database cannot prove that the other side settled.

## Lab — replay a pick ahead of its arrival

Run the six tests, then trace test_original_receipt. Predict both its return value and the stored balance before reading the assertions. Compare test_rollback with a lost acknowledgment. In the first case, retry executes the movement. In the second, retry reads its receipt. [Runbook](../labs/chapter-037/README.md) · [Executable fixture](../labs/chapter-037/ledger.py)

The exercise uses one bin, a trusted producer, integer pieces and an ordered source ledger. Its injected exception exercises transaction rollback. The receipt covers one local state change. For an external shipment notification, write an outbox entry in that transaction and propagate its stable identity to the receiving system.

## Operating the consumer

Track the oldest missing sequence per bin, conflict counts, duplicate rates and the age of the last confirmed movement. Store deferred deliveries durably or arrange redelivery. When a gap closes, apply waiting movements in order. Limit buffered work per bin and reserve processing capacity for healthy bins. If a gap shares a Kafka partition with other bins, advance a cumulative checkpoint past it only after the deferred record has a durable recovery path.

At 200 accepted movements/s, seven days produce 120,960,000 receipts. At 160 bytes per receipt that is about 19.35 GB in decimal units before indexes, backups and replication. Choose retention from the longest permitted retry or replay window. After receipts expire, a retained high-water mark can still reject old sequences, but reproducing their original responses requires archived receipts. Restore balances, sequences and receipts from a consistent checkpoint.

| Symptom | Inspect | Recovery |
|---|---|---|
| Increasing gaps on one bin | Producer ledger, missing sequence and routing changes | Retrieve the missing movement, then drain deferred work |
| Duplicate IDs with different quantities | Producer scope, units and request payload | Isolate affected keys and resolve the authoritative intent |
| Low broker lag but inflated stock | Receipt and balance transaction boundaries | Rebuild a shadow ledger from verified movements and compare per-bin totals |
| Retry storm after failover | Commit latency, timeouts and receipt lookups | Bound retries with backoff and confirm committed outcomes through the authority |

Inventory operations owns physical reconciliation. The producer team owns identity allocation and sequence continuity. The destination team owns atomic application, retention and replay. Enforce tenant scope before a receipt lookup, since a receipt reveals historical stock. Log opaque identifiers and restrict access to quarantined payloads.

## Exercises and worked answers

1. **Why check the receipt before the successor rule?** A valid duplicate at sequence 1 can arrive when the bin already holds sequence 2. The receipt identifies the accepted intent and supplies its result.
2. **Can all bins share one global sequence?** They can if a single authority supplies it and all consumers see the necessary history. That requirement couples unrelated bins and increases coordination cost.
3. **What if transport preserves order but a worker pool completes a later movement first?** Serialize dependent movements by bin or enforce the expected predecessor in the destination transaction.
4. **Knowledge check — when may a balance snapshot replace missing deltas?** When the contract permits a current-state rebuild and the snapshot has a verified boundary. Historical inventory disputes still require movement evidence.

## Validation

Primary references were consulted on 2026-12-12. Six tests passed with CPython 3.13.15 and SQLite 3.50.4. Broker behavior, concurrent writers, crash durability and independent technical review await validation. [Test record](../labs/chapter-037/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 038, Replay, dead letters and reconciliation
