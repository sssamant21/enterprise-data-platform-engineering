# Chapter 059 — Backup, recovery and HA

At 09:00 a warehouse import sets every stock balance to zero. At 09:01 the standby shows the same zeroes. Replication worked. The incident commander needs the last correct balances, a record of subsequent receipts and a way to keep checkout from accepting orders against bad data.

## Learning objectives

Allow 45 minutes. Review the replication paths in [Chapter 056](056-wal-replication-and-cdc.md) and the historical cutoffs in [Chapter 058](058-historical-transactions-and-archival.md). You will select a recovery path by failure type, calculate recovery limits and validate an isolated restore against an independent business expectation.

## Define the recovery contract

**High availability (HA)** keeps a service usable through specified failures. A standby can take over after a host failure if it has sufficient history and the previous writer can be fenced. **Backup** preserves a recoverable copy at a known point. **Recovery** reconstructs a usable state and returns the application to service. The same team may operate all three, but each needs its own test.

The recovery point objective (RPO) bounds acceptable data loss expressed in time. The recovery time objective (RTO) bounds acceptable disruption. Define the clock and acceptance test in the service contract. Here the clock starts when checkout becomes unavailable and stops when a client can reserve inventory, read the result and retry safely. Starting a database process completes only one part of that journey.

| Incident | First decision | Evidence required before resuming writes |
|---|---|---|
| Primary host lost | Fence the old writer and assess the standby | Known replication position, exclusive write authority and client routing |
| Incorrect committed import | Suspend affected writes and reconstruct an earlier state in isolation | Correct cutoff, validated balances and subsequent legitimate changes accounted for |
| Backup object damaged | Find another verified recovery chain | Readable base, required log coverage and a successful restore |
| Network partition | Establish which side holds write authority | Quorum or equivalent coordination plus confirmed fencing |

Fencing means preventing a superseded primary from accepting writes even if it comes back online. A failed heartbeat alone cannot distinguish a stopped server from a broken network path. When exclusive authority is uncertain, keep writes paused. Two divergent order histories are harder to reconcile than a bounded interruption.

## Build two recovery paths

The database owner maintains a standby in a separate failure domain for rapid takeover. Asynchronous replication permits acknowledged commits to be absent from a promoted standby. Synchronous acknowledgement can narrow that exposure at the cost of commit latency and possible waits when required replicas are unavailable. Test the exact acknowledgement policy under network loss. Place credentials, routing and the failover coordinator within the failure analysis too.

The recovery owner maintains an independently protected base backup and archived write-ahead log (WAL). PostgreSQL 17 point-in-time recovery requires a compatible base and uninterrupted WAL from at least the beginning of that backup through the required recovery point. Select a completed backup old enough to reach the target. Retain timeline history across promotions. A newer log segment cannot repair a gap earlier in the required chain.

For a bad import, identify the offending transaction from audit evidence. Rehearse the target and inclusion boundary on a separate instance. A wall-clock timestamp with uncertain time zone or multiple nearby commits can select the wrong transaction. Compare known good and bad markers before trusting the result. PostgreSQL physical recovery reconstructs the cluster. If only one inventory table needs repair, extract and reconcile the affected records from the isolated copy to avoid rolling back unrelated orders.

A logical export can simplify selective recovery when its snapshot is sufficiently recent. Rehearse restoration of dependencies, ownership and permissions. Store deployment configuration and recovery instructions separately so they remain available when the primary environment is inaccessible.

## Worked example — can the service recover in time?

Assume an infrastructure outage at 10:00 UTC, a five-minute RPO and a 30-minute RTO. The last verified recoverable transaction is at 09:56. The potential loss window is four minutes. Confirm which acknowledged orders fall in that interval using an independent request ledger. A four-minute window does not identify how many orders were lost.

A recovery rehearsal uses a 180 GiB base at an effective transfer rate of 300 MiB/s. With 1,024 MiB per GiB, transfer takes 614.4 seconds, or 10.24 minutes. Assume serial stages and no overlap.

| Stage | Minutes |
|---|---:|
| Detect and authorize recovery | 3 |
| Provision isolated destination | 4 |
| Transfer base | 10.24 |
| Replay WAL | 6 |
| Validate orders and balances | 5 |
| Route clients and confirm checkout | 3 |
| Total | 31.24 |

The modeled path misses the RTO by 74.4 seconds. A pre-provisioned destination that saves three minutes brings the estimate to 28.24 minutes. Price the idle capacity against the outage budget and measure repeated drills under contention. The transfer estimate alone gives no guarantee of completion.

For the opening import incident, the recovery target precedes the bad commit. A valid receipt at 09:02 still belongs in the repaired state. Track legitimate post-target work separately, deduplicate it by source identity and reconcile external effects such as shipments before releasing checkout.

## Hands-on lab — recover a stock snapshot

From the repository root run `python labs/chapter-059/lab.py`. The [lab](../labs/chapter-059/lab.py) uses Python 3.13.15 and SQLite 3.50.4 as tested. It needs a writable temporary directory and the standard library. Each test creates its own database and backup. Cleanup closes connections and removes the temporary directory.

Expect six passing tests. Start with the isolated restore. The synthetic ledger expects seven units in east and five in west. SQLite’s backup API copies the database before a bad update. The drill verifies the file digest, reserves a new destination, copies from a read-only source and reopens the result. The recovered rows match the ledger while the damaged live fixture still contains zeroes. Recovery can therefore be inspected before a routing decision.

Follow the remaining checks in the [execution record](../labs/chapter-059/VALIDATION.txt).

- A legitimate two-unit receipt after the snapshot produces a two-unit reconciliation gap. The test detects it and leaves replay to the operator.
- A truncated copy fails digest verification before the destination is created. An existing destination is preserved even when the backup is valid.
- A six-and-six distribution passes the twelve-unit total but fails the depot comparison. Structural integrity alone cannot detect that business error.
- An intentionally orphaned row in a disposable fixture triggers the separate foreign-key check. SQLite’s integrity check omits foreign-key violations.

The expected balances are fixed test inputs. In a real drill, obtain them from a separately controlled ledger at the same cutoff. Protect the digest manifest independently and pin the exact object version during verification and restore. The small local file fits in memory. Stream checksums for large images. This lab restores a snapshot and exercises no WAL replay or standby promotion.

## Production runbook and troubleshooting

1. **Contain and classify.** The incident lead records the impact time, affected tenants, last known good activity and suspected failure. Pause affected writers and downstream jobs that could repeat the damage.
2. **Choose and isolate.** The database owner records the backup ID, source history, target and key version. Restore to a fresh environment with outbound notifications and fulfillment disabled. Use a restricted recovery identity. Test key availability independently of the production login path.
3. **Verify.** Check storage integrity, constraints, business totals by identity and the last expected transaction. Exercise a synthetic reservation and retry in isolation. Quarantine failed destinations. Preserve the original inputs and use a fresh target for each attempt.
4. **Cut over.** Confirm one writer, refresh stale connection pools and verify through the normal application endpoint. Record the first successful transaction. If the destination accepts writes, reconcile those writes before any reversal to the previous system.
5. **Rebuild protection.** Establish a new standby and verify backup and archive continuity on the active history. Record actual recovery time, the latest recovered commit, missing request IDs and unresolved discrepancies.

If restore stalls, separate object retrieval, decryption, storage writes and log replay timings. If replay stops, identify the first missing segment and timeline before selecting another chain. If checkout still points at the old writer, inspect service discovery and long-lived pool connections. Monitor archive age, failed uploads, available storage and time since the last successful end-to-end drill.

## Exercises and worked answers

1. **The backup job succeeded, but the restore role cannot decrypt it. Does this copy meet the RTO?** Recovery remains unproven. Include key access in the next timed rehearsal and count the delay.
2. **Transfer throughput halves. What happens to the modeled total?** Transfer rises to 20.48 minutes. The other stages take 21 minutes, giving 41.48 minutes overall.
3. **Why could a perfectly current standby be the wrong destination?** It may already contain the bad import. Recover an earlier state in isolation and reconcile valid later work.

## Sources and validation

Consulted 2026-12-17 UTC. PostgreSQL 17 documents [continuous archiving and recovery targets](https://www.postgresql.org/docs/17/continuous-archiving.html) and [failover coordination](https://www.postgresql.org/docs/17/warm-standby-failover.html). SQLite documents its [online backup API](https://www.sqlite.org/backup.html) and [integrity checks](https://www.sqlite.org/pragma.html#pragma_integrity_check).

The local drill provides evidence for SQLite snapshot recovery only. PostgreSQL recovery, live failover, key rotation and production recovery objectives remain unverified. Independent technical review and publication approval are pending.
