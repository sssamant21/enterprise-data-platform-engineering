# Chapter 055 — Partitioning and data lifecycle

At midnight a warehouse team archives Monday’s stock movements. At 00:04 a scanner reconnects and uploads a receipt recorded at 23:58. The archive checksum still matches. The inventory report is now short by one receipt.

## Learning objectives

Allow 40 minutes. You should understand the range predicates and indexes in [Chapter 054](054-indexing-and-query-optimization.md). You will choose a partition key, calculate which intervals qualify for archive review, and recover from a late arrival without losing the original evidence.

## What belongs together?

Partitioning divides one logical data set into physical groups using a routing rule. A useful group is one that frequent queries can skip or operations staff can manage as a unit. For a stock movement ledger, event time tells us when inventory changed. Ingestion time tells us when the platform learned about it. The receipt above belongs to Monday for reconciliation and Tuesday for ingestion monitoring. Preserve both clocks.

A daily UTC partition covers midnight inclusive through the following midnight exclusive. Adjacent intervals share a boundary, and each instant has one destination. Convert offset-aware timestamps to UTC before deriving a date. A scanner reading 02:00 on April 7 at offset +02:00 belongs to April 7 UTC. One second earlier belongs to April 6. Reject an ambiguous local timestamp unless a documented source rule resolves its time zone.

| Layout | Useful when | Operational cost |
|---|---|---|
| Range by event day | Reports and retention follow business events | Delayed events revisit old ranges |
| Range by ingestion day | Append and replay follow arrival order | A historical event query may span many arrival days |
| Hash by tenant | Work is spread across many similarly sized tenants | One large tenant can still dominate a bucket, and expiry crosses buckets |
| Single indexed table | Workload and maintenance already meet targets | Large age-based maintenance jobs may compete with writes |

At 12 million events per day and 200 bytes per event, a day contains about 2.4 GB of raw payload in decimal units. A 30-day group contains 72 GB before indexes, replicas and overhead. At an assumed sustained 80 MB/s, transferring the payload alone takes 30 seconds versus 15 minutes. Actual recovery also needs provisioning, validation and index construction. Use a measured restore budget to choose the interval. Very small partitions increase planning and catalog work.

## Routing and query execution

In PostgreSQL 17, a range-partitioned parent routes inserts to a matching child. With no matching partition or default, an insert fails. Create future ranges ahead of demand and monitor the remaining coverage horizon. A default partition keeps unexpected events available for inspection, but it needs an owner, an alert and a reconciliation process before new overlapping ranges can be attached.

Partition pruning uses bounds to exclude children. A query for events at or after April 6 UTC and before April 7 UTC can exclude surrounding daily ranges when the predicate matches the partition key and pruning is enabled. An index within the remaining child can locate one tenant’s SKU. A lookup by event ID alone may still visit every child. Check the plan with representative parameters, including prepared queries where pruning can occur during execution.

PostgreSQL 17 requires a partitioned table’s primary or unique constraint to include all partition key columns, with restrictions on expressions. A unique pair of event day and event ID permits the same ID on two days. If upstream retries can change the timestamp, use a stable source identity and a transactionally maintained receipt registry keyed by that identity. Budget for the registry’s growth and retain its entries through the replay window.

## Work out the archive boundary

Assume four daily partitions beginning April 5 through April 8, 2026. Operations wants events before April 8 moved to colder storage. The ingestion owner has reconciled all required sources through April 6 inclusive, so the **watermark** is April 7 at 00:00 UTC, the first instant outside the confirmed interval. A hold protects April 5.

A whole partition is a candidate when its exclusive end is at or before both the cutoff and the watermark, and it has no hold. Unknown hold status or an unavailable watermark suspends selection. With multiple required sources, use the earliest confirmed boundary. The maximum observed timestamp alone says little about a disconnected scanner.

| UTC day | Exclusive end | Decision |
|---|---|---|
| April 5 | April 6 | Held |
| April 6 | April 7 | Eligible for verification |
| April 7 | April 8 | Await source reconciliation |
| April 8 | April 9 | Inside the active window |

The candidate list answers a scheduling question. Authorization to change the live data path requires additional evidence.

## From candidate to verified archive

1. **Record a source revision.** The ledger owner captures partition bounds, schema version, source offsets and a consistent snapshot identifier. Route subsequent corrections into a tracked revision or capture them in a change log.
2. **Write a versioned copy.** Record byte count, row count, signed unit total and digest in a separately protected manifest. The digest checks bytes against the recorded value. An attacker able to replace both could defeat this check. Limit manifest writes and audit access.
3. **Restore in isolation.** Read the archive using the recovery identity. Validate schema, bounds, identities and quantities against the same source revision. A total alone misses offsetting errors. Measure time until the report is usable.
4. **Recheck before switching readers.** Under a coordinated write fence or an atomic revision check, verify the hold state, source revision and captured changes. If any changed, keep the live route and build a new revision. Publish one active revision per interval so readers cannot count both copies.
5. **Reconcile after cutover.** Compare results across the boundary, monitor failed reads and retain the previous mapping for reversal. If the new route fails, restore the previous mapping and account for corrections received since the switch. Any later disposal requires its own approved retention decision.

A detached PostgreSQL partition remains a table. Readers of the parent lose visibility into it. Plan routing before detachment and rehearse lock behavior on a representative copy. Ordinary detachment takes an ACCESS EXCLUSIVE lock on the parent. The concurrent variant reduces the parent lock level and carries restrictions. Bound lock waits and defer maintenance if it threatens ingestion availability.

## Hands-on lab

Run `python labs/chapter-055/lab.py` from the repository root with Python 3.13.15 as tested. The [lab](../labs/chapter-055/lab.py) uses standard-library JSON, SHA-256 and temporary directories. Each test creates synthetic files and registers directory cleanup. The selector returns a dry-run list. All source records stay in memory.

Expect six passing tests. Follow the late-arrival test closely. The first copy contains movements of +8 and −3 units. Its digest still verifies after a +1 receipt reaches the source. Comparing restored rows with the current source detects the change. A second file restores three rows totaling six units. The first file survives until temporary cleanup.

The sorted JSON representation makes full comparison inexpensive for three rows. For a large partition, stream records in stable key order and compare bounded chunks or reconcile key ranges against a consistent snapshot. Record how duplicates and schema evolution are handled. The lab models the policy and file round trip. It does not implement a database write fence or exercise native partition operations.

## Troubleshooting

- **Writes fail near midnight.** Check UTC bounds, the next child and the source offset. Preserve rejected events in a durable retry queue and replay with stable IDs once routing is repaired.
- **Archive digest passes but totals drift.** Compare source revisions, late-event offsets and the active manifest. Rebuild the affected revision before republishing.
- **An archive is readable only by its creator.** Test the recovery role, key access and schema reader in isolation. Keep the live route until a restore succeeds.
- **Queries slow down as partitions accumulate.** Separate planning time from execution time. Inspect the number of visited children and the time predicate before adding more indexes.

## Exercises and worked answers

1. **The watermark advances to April 8 and the hold remains. Which days qualify?** April 6 and 7. April 5 is held and April 8 ends after the cutoff.
2. **The cutoff moves to noon April 7. Can the entire April 7 partition move?** No. Its exclusive end is April 8. Wait for the full interval or use an independently reviewed finer-grained process.
3. **Two missing rows have deltas +4 and −4. Which checks catch the loss?** The signed total stays constant. A row count and a comparison of identities against the source reveal the discrepancy.

## References and validation

Consulted 2026-12-16. PostgreSQL 17 documents [range routing, pruning and maintenance](https://www.postgresql.org/docs/17/ddl-partitioning.html) and [ALTER TABLE locking and restrictions](https://www.postgresql.org/docs/17/sql-altertable.html). Python 3.13 documents [timestamp parsing and conversion](https://docs.python.org/3.13/library/datetime.html).

The [validation record](../labs/chapter-055/VALIDATION.txt) covers local policy tests and file recovery. Native PostgreSQL execution, cloud permissions, concurrent cutover and production recovery timing remain unverified. Independent review and publication approval are pending.
