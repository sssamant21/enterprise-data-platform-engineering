# Chapter 056 — WAL, replication and CDC

A warehouse moves three scanners from east to west. The primary database confirms the transfer, a standby still shows the old balance, and the reporting service receives the transfer twice. All three observations are possible in a healthy system. Which one should the next checkout trust?

## Learning objectives

Allow 45 minutes. Bring the transaction model from [Chapter 053](053-transactions-and-isolation.md) and the reconciliation concepts from [Chapter 055](055-partitioning-and-data-lifecycle.md). You will trace a commit through recovery, replication and change data capture (CDC), design a replay-safe consumer, and estimate the storage impact of a stalled reader.

## What survives a commit?

A database modifies pages in memory. Forcing every affected page to storage at each commit would scatter writes across many locations. Write-ahead logging (WAL) records enough information to redo changes. The database must persist the relevant log records before writing the corresponding changed pages to durable storage. Under normal durable local commit settings, PostgreSQL can acknowledge a transaction after flushing its commit record while some data pages still await writes.

A checkpoint establishes a recovery starting point for redo. Recovery can replay logged changes after a crash. Transaction status determines which changes are visible. Seeing a record in the log alone cannot establish that a business transaction committed.

PostgreSQL identifies a byte position in WAL with a log sequence number (LSN). The distance between two positions on one continuous history measures bytes. It says little about how many orders changed. One transaction may generate many records, and unrelated work also advances the log.

## Three paths from the same write

| Path | What travels | Decision it supports |
|---|---|---|
| Local crash recovery | WAL records needed to reconstruct database state | Can this server resume from durable storage? |
| Physical streaming replication | WAL for a compatible standby initialized from the same cluster history | How far has a standby received, flushed and replayed the primary’s history? |
| Logical decoding and CDC | Changes interpreted through an output plugin and consumer contract | Which committed changes has a downstream system applied? |

In asynchronous replication the primary can acknowledge a write before the standby receives it. Promoting a lagging standby can lose acknowledged work. With PostgreSQL 17 synchronous standbys configured, synchronous_commit set to on waits for the required standby flush acknowledgements. The remote_apply setting waits for replay on those standbys. This adds network and replay delay. If the required standbys become unavailable, commits can wait. A read sent to another replica can still be stale.

Route an immediate inventory decision to the authoritative writer and reserve stock transactionally. A dashboard can tolerate a stated freshness budget. If reads must move to a replica after a write, require evidence that the chosen replica has replayed through a known post-commit position on the correct history, with a bounded wait and fallback. A successful database commit gives no assurance that an external dashboard has refreshed.

Physical replication also propagates accidental application writes. Maintain independently recoverable backups and rehearse restoration to a time before an unwanted change.

## Bootstrap and replay

The reporting owner needs both a starting balance and subsequent changes. Copying tables first and subscribing later leaves a gap. Subscribing first and blindly replaying everything after a copy can double count. PostgreSQL logical slot creation can export a consistent snapshot. Coordinate the snapshot reader with the slot’s starting point, keep the snapshot valid through import, and retain changes while loading the baseline. Record the source identity, schema version and position together. Reconcile the baseline before switching readers.

Use committed source transactions as the unit of application. A connector that streams fragments of a large transaction must stage them until the commit outcome is known and discard aborted work. A transfer should never appear as a lone debit. If the business needs a named event such as TransferApproved, record that event in an outbox in the source transaction. A pair of row updates alone may have several business meanings.

For a direct consumer, apply all changes and advance its durable position in one destination transaction. Acknowledge upstream only after that commit succeeds. A crash between commit and acknowledgement permits redelivery. PostgreSQL can also resend recent changes after a slot position rolls back to its last persisted checkpoint. Consumers must recognize already applied work.

When a durable broker sits between source and destination, the connector may acknowledge after durable broker acceptance. The final consumer then owns a separate checkpoint. Monitor both boundaries. If several workers finish out of order, advance the shared position only through a fully completed prefix. A maximum observed position can skip unfinished work.

## Worked example and hands-on lab

The synthetic source supplies one ordered stream of immutable committed batches numbered consecutively from 1. Each quantity is a whole scanner. The destination stores the balances and last applied batch together.

| Event | East | West | Applied batch |
|---|---:|---:|---:|
| Baseline | 10 | 2 | 0 |
| Transfer three east to west | 7 | 5 | 1 |
| Redelivery after lost acknowledgement | 7 | 5 | 1 |
| Receive four new units at west | 7 | 9 | 2 |

A duplicate transfer would leave four at east and eight at west. The total would still be twelve. Reconcile by depot and source position as well as total quantity.

Run `python labs/chapter-056/lab.py` from the repository root. The [lab](../labs/chapter-056/lab.py) uses Python 3.13.15 and SQLite 3.50.4 as tested. Each test creates a temporary file-backed destination. Registered cleanup closes connections and removes the temporary directory. No external service is required.

Expect five passing tests. Trace the lost-acknowledgement test through a close and reopen. The saved cursor suppresses the second decrement. The gap test offers batch 2 first, verifies an unchanged baseline, then applies both in order. Two failure tests show that an unknown depot or an invalid negative balance rolls back earlier changes and leaves the cursor untouched.

The consecutive-number check belongs to this synthetic protocol. PostgreSQL LSNs are byte positions with variable distances. Adding one to an LSN cannot predict the next transaction. Use the connector’s documented resume token and ordering guarantees. Bind the cursor to its source and stream generation. A reset source reusing batch 1 would otherwise look like a duplicate. The lab assumes stable payloads and one writer. For mutable deliveries, retain an identity and digest and investigate conflicting duplicates.

## Capacity and incident response

A replication slot can keep old WAL available while a consumer is offline. At a sustained 8 MiB/s, a 45-minute outage generates 21,600 MiB, about 21.1 GiB. If a recovering reader processes 12 MiB/s of equivalent WAL while 8 MiB/s continues arriving, the backlog shrinks at 4 MiB/s. Catch-up takes another 5,400 seconds, or 90 minutes. At 8 MiB/s it never catches up. These estimates assume stable rates and exclude segment rounding, other retention requirements and safety margin.

In PostgreSQL 17, inspect this read-only view on the primary using an authorized monitoring role.

```sql
SELECT slot_name, active, restart_lsn, confirmed_flush_lsn, wal_status
FROM pg_replication_slots
WHERE slot_type = 'logical';
```

The restart position identifies the oldest WAL the slot may still need. The confirmed position reports consumer acknowledgement. They can diverge. Inspect actual free space as well as position differences. A retention cap can limit exposure while making an overdue slot unusable. Assign each slot an owner, an outage budget and a tested resnapshot procedure.

| Symptom | Investigation and recovery |
|---|---|
| Standby has flushed changes but reads lag | Compare replay progress with flush progress. Check replay conflicts and I/O pressure. Route freshness-sensitive reads to the writer. |
| Slot is active but disk usage climbs | Measure acknowledgement progress, restart position and generation rate. Check blocked destination writes and long-running source transactions. |
| Required WAL is gone | Stop advancing the affected projection. Rebuild from a coordinated snapshot and stream, then reconcile before cutover. |
| Failover changes the source history | Fence the former writer, verify slot continuity and compare the destination cursor with the promoted source. Rebuild if continuity cannot be established. |

Restrict replication credentials to the connector, encrypt transport and limit the published data to approved fields. Protect retained logs, snapshots and broker copies under the same data policy. Test schema changes with the consumer before rollout. Alert separately on source disk headroom, replica replay delay and the age of the last successfully applied business event. An idle source can make event age misleading, so compare it with source activity.

## Exercises and worked answers

1. **A consumer acknowledges first and then fails before its destination commit. What can happen?** Upstream may resume beyond the missing transfer. Reconcile against a trusted snapshot and repair the gap before resuming.
2. **Does remote_apply make the reporting consumer current?** It establishes replay on the required synchronous standbys. The consumer still has its own delivery and commit path.
3. **How much catch-up capacity clears the example backlog in 30 minutes?** Divide 21,600 MiB by 1,800 seconds for 12 MiB/s of surplus. Add the incoming 8 MiB/s for 20 MiB/s total.

## Sources and validation

Consulted 2026-12-16 for PostgreSQL 17. See [WAL fundamentals](https://www.postgresql.org/docs/17/wal-intro.html), [streaming and synchronous replication](https://www.postgresql.org/docs/17/warm-standby.html), [logical decoding and exported snapshots](https://www.postgresql.org/docs/17/logicaldecoding-explanation.html) and [replication slot fields](https://www.postgresql.org/docs/17/view-pg-replication-slots.html).

The [validation record](../labs/chapter-056/VALIDATION.txt) covers local destination behavior. PostgreSQL streaming, slot recovery, network failure and actual crash durability remain untested. Independent review and publication approval are pending.
