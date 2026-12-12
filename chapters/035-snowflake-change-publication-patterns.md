# Chapter 035 — Snowflake change publication patterns

**Draft · 35 minutes including lab**  
Prerequisites — SQL transactions and the snapshot and change-feed concepts in [Chapter 034](034-source-native-cdc-and-debezium.md).

## Learning objectives

Choose a publication contract, predict what a consumer can reconstruct from two inventory snapshots, and recover a publication interrupted between capture and delivery.

## What should a subscriber learn?

At noon the distributor has eight pumps under SKU A. At 12:01 it has six and introduces SKU B with zero stock. At 12:02 it has five pumps and withdraws B. A replenishment dashboard needs the latest quantities. An auditor investigating the withdrawal needs the intermediate records too. The required history determines where publication begins.

| Consumer promise | Pattern | Operational consequence |
|---|---|---|
| Current state at query time | Governed view or share over curated tables | Readers needing reproducibility must pin or archive a release |
| Incremental synchronization of a projection | Standard stream and a transactional publication table | Consumers can replay retained publications with independent checkpoints |
| Every accepted business action | Producer writes immutable event rows with stable IDs, consumed through an append-only stream | Producer owns event completeness and corrections |

A Snowflake standard stream describes row changes between its offset and a later table version. An existing row update can surface as a DELETE and INSERT pair carrying METADATA$ISUPDATE. An insertion followed by deletion within one interval can disappear from the net result. An append-only stream exposes inserts and suits an immutable event table. Capturing inserts from a mutable inventory table would miss later withdrawals. [Snowflake stream semantics](https://docs.snowflake.com/en/user-guide/streams-intro)

## Publish once inside Snowflake

Give the inventory publisher its own stream. A plain SELECT lets an operator inspect pending rows. A committed DML statement that consumes the stream advances its offset. Different jobs that need independent consumption positions can each own a stream, or read from one shared durable publication table. The latter gives external consumers a replay window independent of source-stream consumption.

For a raw change feed, precreate the publication table with columns for batch ID, business key, units, action, update flag and source row ID. The following transaction assumes a temporary test schema, an existing stream and a publisher-supplied batch identifier in a session variable. It illustrates the capture step.

```sql
BEGIN TRANSACTION;
INSERT INTO inventory_publication
    (batch_id, sku, units, action, is_update, source_row_id)
SELECT $batch_id, sku, units, METADATA$ACTION,
       METADATA$ISUPDATE, METADATA$ROW_ID
FROM inventory_stream;
COMMIT;
```

Keep DDL outside this transaction. If validation fails before commit, roll back. Capture every required row before filtering for individual subscribers. Filtering in the consuming DML can advance the stream beyond excluded records. A task can wake on SYSTEM$STREAM_HAS_DATA. Handle a successful run with zero output because the predicate permits false positives. [Stream transactions](https://docs.snowflake.com/en/user-guide/streams-intro) · [Task predicate](https://docs.snowflake.com/en/sql-reference/functions/system_stream_has_data)

Use one active publisher per stream and register the batch identity in the capture transaction. After a lost commit response, look up that identity before retrying. Reusing a committed ID for the next interval can mix two releases. Source row ID identifies a row across changes and may recur in later batches. Give each published record its own persistent delivery ID before sending it outside Snowflake.

For a current-state contract, transform the captured batch by business key. Under a stable unique SKU, the INSERT side supplies the new image of an update. A standalone DELETE withdraws a key. Handle key changes explicitly by withdrawing the old business key and publishing the new key. Quarantine ambiguous duplicates before exposing the normalized batch. SQL result order cannot resolve competing images. Publish typed operations when null stock is a legitimate business value.

## Worked example and lab

| Capture interval | Endpoint changes under the current-state contract |
|---|---|
| Noon to 12:01 | Set A to 6. Set B to 0. |
| 12:01 to 12:02 | Set A to 5. Withdraw B. |
| Noon to 12:02 | Set A to 5. |

A subscriber initialized from noon can reach the same final inventory through either route. Only the first two releases show that B existed. Recording more frequent snapshots reduces the interval in which transitions can disappear. An immutable event source supplies evidence for every withdrawal.

Run the fixture and compare the two-interval test with the single-interval test. Then inspect the failure between writing the publication and advancing the checkpoint. Both changes roll back, allowing a retry to write one complete release. The fixture calculates business-key differences locally and reserves null for withdrawal. It models the normalized contract. Snowflake itself supplies the raw metadata and stream offset. [Lab instructions](../labs/chapter-035/README.md) · [Executable fixture](../labs/chapter-035/publish.py)

## Delivery, recovery and operating cost

Send external messages from the committed publication table. The relay marks progress after acknowledgment. If it stops after sending and before recording progress, the destination can see the same delivery twice. Store the delivery ID and destination effect together. Keep progress per subscriber so a slow billing reader can catch up independently of the dashboard.

Assume 60,000 published records per hour at 400 bytes each. Seven days of replay requires about 4.032 GB of payload before metadata and compression. A two-hour relay outage accumulates 120,000 records. At 90,000 deliveries per hour with arrivals continuing, catch-up takes four hours. Size retention for the outage, recovery and investigation time. Measure warehouse credits per successful batch alongside commit-to-destination visibility. Frequent small batches trade lower latency for more execution overhead.

| Symptom | Evidence | Recovery |
|---|---|---|
| Task runs and publishes zero rows | Inspect predicate result and captured interval | Accept a valid empty batch and verify the next synthetic change |
| Destination applies two withdrawals | Compare delivery IDs and destination receipts | Replay through a deduplicating consumer and reconcile affected keys |
| Stream approaches staleness | Inspect STALE_AFTER, task history and oldest unprocessed interval | Restore consumption within retention and verify source-to-sink progress |
| Stream has gone stale | Identify last verified release and retained evidence | Establish a new consistent baseline and stream boundary, catch up and reconcile before cutover |

For a rebuild, compare source and destination key sets and quantities at the same boundary. A fresh baseline can restore today's state. Historical reconstruction requires retained publications or events. Data owners approve exported columns and tenant scope. The platform team owns retention, task privileges and compute budgets. Consumer owners test delivery replay. Use separate read roles for each subscriber and exercise access revocation during the deployment trial.

## Exercises and worked answers

1. **Would the longer interval support an audit of B's withdrawal?** Its endpoint delta omits B. Read the immutable business events for the interval.
2. **How long does catch-up take at 120,000 deliveries per hour?** Spare capacity is 60,000 per hour, so the backlog drains in two hours.
3. **A relay sees the same source row ID in two releases. Can it discard the second record?** The row may have changed again. Deduplicate using the publication's delivery identity.
4. **Knowledge check — what happens after an operator previews the stream with SELECT?** The pending changes remain available to the consuming transaction.

## Validation

Snowflake references above describe the managed service and were consulted on 2026-12-12. Five local model tests passed. Live Snowflake stream metadata, task scheduling, permissions and independent technical review remain pending. [Validation record](../labs/chapter-035/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 036, Schema evolution and compatibility
