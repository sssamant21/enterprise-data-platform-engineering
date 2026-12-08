# Chapter 034 — Source-native CDC and Debezium

**Draft · 45 minutes including lab**  
Prerequisites — SQL transactions, [event-driven integration](032-streaming-and-event-driven-integration.md) and [Kafka offsets](033-kafka-topics-partitions-and-consumer-groups.md).

## Learning objectives

Choose between polling, native replication and connector-based change data capture (CDC). Explain the boundary between an initial snapshot and subsequent changes, apply row events safely and estimate how long a stalled connector can retain source logs before storage becomes critical.

## The inventory row that vanished

At noon a reporting job reads eight units for SKU A. At 12:01 a sale reduces the balance to five. At 12:02 the distributor withdraws the SKU and removes its row. A poll at 12:05 requesting rows modified since noon returns nothing for A. The report still advertises eight units.

A timestamp query can retrieve only rows the source still exposes. An explicit withdrawal flag or a periodic full comparison could repair this design. If downstream systems also need intermediate committed changes, capture the source's change history while it is available. A new snapshot at 12:05 can recover current state but cannot reconstruct the missing sale.

## Choose the integration boundary

| Approach | Good fit | Responsibility to budget for |
|---|---|---|
| Incremental query with a stable cursor | Low-frequency exports with explicit deletion markers | Equal timestamps, late commits, source query cost and reconciliation |
| PostgreSQL logical replication to a subscriber | Selected tables needed in another PostgreSQL database | Schema coordination, subscriber conflicts and replication lag |
| Debezium PostgreSQL connector through Kafka Connect | Several consumers need independently replayable row changes | Connector offsets, replication slots, topic retention and consumer compatibility |
| Transactional outbox | Consumers need a business fact such as OrderAccepted | Application ownership of event meaning and publication |

For the distributor, choose Debezium for a shared current-state feed if operations can support the source and broker together. Keep order intent in the [transactional outbox](029-polyglot-persistence-versus-consolidation.md). A change from eight to five could be a sale, a stock correction or a warehouse transfer. Decoding a row does not establish which business action occurred.

## Follow one change through PostgreSQL 17 and Debezium 3.2

PostgreSQL writes a write-ahead log (WAL) for recovery. Logical decoding turns relevant log records into logical changes. With the pgoutput plugin, a publication identifies the published tables and operations. A logical replication slot retains the source history required by its consumer. Each independent connector needs an appropriately managed slot.

Debezium reads logical changes and emits keyed records. In a Kafka Connect deployment, the source connector records its progress through Connect offsets. Kafka assigns each produced record a position within a topic partition. The reporting consumer separately tracks which records it has applied.

| Position | Question it answers |
|---|---|
| PostgreSQL log sequence number (LSN) | Where in this WAL history is the change or checkpoint? |
| Connector source offset | Where should this connector resume capture? |
| Kafka group offset | Where should this consumer group resume in this partition? |
| Destination checkpoint | Which work is durable in the reporting store? |

These coordinates have different scopes. A group can reach the end of its topic while the connector is hours behind the source. A PostgreSQL LSN measures a WAL position. Subtracting two LSNs gives a byte distance, never a count of changed rows. Preserve connector-managed offsets and source identity across restarts.

## Establish a consistent starting point

For a first load, use the connector's supported initial snapshot procedure. Conceptually, it coordinates a consistent source view with a log position, reads the selected rows and streams subsequent changes from the recorded boundary. Verify the snapshot mode, publication membership and key coverage before starting. A hand-built export followed by starting capture at the end of the export can lose changes committed during the scan.

Suppose the consistent view sees A at eight units. During the scan A falls to five and B is inserted with zero units. The snapshot read for A supplies eight. The subsequent update replaces eight with five. The create for B must preserve zero. Expose the new projection only after it catches up to an agreed source checkpoint and passes reconciliation. Comparing it with an advancing source at unrelated times can produce false discrepancies.

For a cross-table report, two changes in one source transaction can reach separate Kafka partitions at different times. If the report requires an atomic business view, use transaction metadata and a verified completeness rule before publishing a coordinated release, or read from a transactionally consistent source. A per-key upsert alone cannot provide that guarantee.

## Decode the record before applying it

| Input | Meaning | Current-state action |
|---|---|---|
| r | Snapshot read | Seed the row without counting a new sale |
| c | Insert | Store the new image |
| u | Update | Apply the required fields from the new image |
| d | Delete | Withdraw the old key |
| Key with null Kafka value | Compaction tombstone | Handle separately from a row envelope |

The PostgreSQL replica identity controls what previous values are available for updates and deletes. Check primary keys and required before-images table by table. Unchanged large TOASTed values can appear as unavailable placeholders under some configurations. Treating a placeholder as a new business value corrupts the projection. Test large fields explicitly or exclude them from a narrow feed.

With tombstones enabled, a primary-key change can yield a delete and tombstone for the old key followed by a create for the new key. Consumers that only upsert new images leave the old identity visible. A compacted topic may eventually discard older records and tombstones. A consumer restoring a stale database must verify its replay coverage before assuming every withdrawal remains available.

## Lab — replay the boundary

Run the [lab](../labs/chapter-034/README.md) and inspect [cdc.py](../labs/chapter-034/cdc.py). The fixture starts with a snapshot read of A at eight. One test applies an update and a create, producing A at five and B at zero. Another withdraws A and then processes a null record. The projection uses a null units marker for withdrawal because the synthetic contract forbids null inventory quantities.

The model commits each projection change and its checkpoint in the same SQLite transaction. An injected failure between the two rolls both back. A repeated delivery at an already applied position has no effect. This assumes an immutable, ordered fixture with dense sequence numbers. **Never require consecutive PostgreSQL LSNs or Kafka offsets.** The fixture's gap detector belongs only to this teaching model. A connector can also republish an older source change at a new Kafka offset. Validate source ordering and deduplication for that case separately.

## Production guardrails and recovery

Assume the cluster generates 12 MiB of WAL per second while capture stalls. A 45-minute outage generates 32,400 MiB, about 31.6 GiB. With 90 GiB available above a protected reserve, the simple runway is 90 × 1,024 ÷ 12 = 7,680 seconds, or 128 minutes. This estimate assumes constant generation and no competing disk growth. A configured retention limit can invalidate the slot earlier. Measure cluster-wide WAL generation even when the publication contains one quiet table.

Monitor each slot's active state, restart_lsn, confirmed_flush_lsn and WAL status alongside free storage, connector failures, topic age and destination visibility. The oldest required WAL position affects storage pressure. Avoid adding overlapping byte ranges from several slots as though each held a separate physical copy. Budget snapshot read I/O, broker replication and downstream storage independently.

| Symptom | Evidence to inspect | Response |
|---|---|---|
| Source disk falls while Kafka lag is zero | Slot progress, connector task state and WAL generation | Restore capture capacity and protect the source reserve |
| Restart repeats recent updates | Connector offsets and destination event history | Reconcile duplicate effects before resuming non-idempotent consumers |
| Required WAL is unavailable | Slot validity and last verified downstream checkpoint | Stop claiming continuity and rebuild current state in an isolated target |
| Source and sink disagree after a key change | Old and new keys, delete handling and topic routing | Reconcile both identities and test the entire transition |

For a rebuild, retain the existing projection for comparison, establish a fresh consistent boundary and reconcile key sets, withdrawn rows and totals at a matching checkpoint. Switch readers only after validation. If missing history was required for audit, recover it from a separate retained source or report the gap. A fresh snapshot cannot certify historical completeness.

Database operators own slot capacity and failover readiness. Integration engineers own connector configuration and offset recovery. Data owners approve captured tables and fields. Restrict replication and snapshot privileges, encrypt connections, isolate topic readers and protect before-images in logs and quarantine. Run a synthetic failover drill with the exact server and connector builds before promising uninterrupted capture.

## Exercises and worked answers

1. **Knowledge check — is an r event evidence of a new order?** No. It reports a row visible to a snapshot.
2. **What if WAL generation doubles?** At 24 MiB/s the estimated 90 GiB runway falls to 64 minutes.
3. **Why might an empty consumer backlog conceal a stale report?** The connector may have stopped producing. Compare a source-side probe with its destination visibility.
4. **Can a full snapshot repair a missing sequence of price changes?** It restores current prices. Earlier transitions require retained logs, archived events or another historical record.

## Sources and validation

Accessed 2026-12-08. [PostgreSQL 17 logical decoding concepts](https://www.postgresql.org/docs/17/logicaldecoding-explanation.html) describes slots, retained resources and possible replay after crashes. [Debezium 3.2 PostgreSQL connector](https://debezium.io/documentation/reference/3.2/connectors/postgresql.html) documents snapshots, row envelopes, replica identity and primary-key changes.

[Validation evidence](../labs/chapter-034/VALIDATION.txt) records seven local model tests. PostgreSQL, Debezium, Kafka and failover behavior were not exercised. Independent review is pending.

[Master outline](../MASTER-TOC.md) · Next — Chapter 035, Snowflake change publication patterns
