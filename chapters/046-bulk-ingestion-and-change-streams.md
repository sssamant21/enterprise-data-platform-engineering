# Chapter 046 — Bulk ingestion and change streams

**Draft · 35 minutes including lab**  
Prerequisites — Document keys, transaction boundaries and [source-native change capture](034-source-native-cdc-and-debezium.md).

## Learning objectives

Establish a common boundary between a bulk copy and a live feed, choose a bulk-write recovery policy, and demonstrate how a destination resumes after an interrupted change. Estimate the retention and processing capacity needed to complete a cutover.

## The item that arrives during the copy

At noon, a distributor starts copying inventory into a reporting store. The scanner reads eight pumps for SKU A. Before the scanner reaches the end of the collection, dispatch reduces A to five. Starting a change stream after the scan finishes misses that update. Reading the whole collection again moves the same race to a later time.

The bulk load supplies state at an agreed boundary. The change stream supplies committed changes after that boundary. A reader can safely switch to the new store when the bulk copy is complete, every required change through the chosen cutover point is durable, and source and destination reconcile at that point.

## Establish the boundary

For a planned migration, one straightforward design uses a short application write fence. Drain outstanding writers, establish a consistent snapshot and a supported stream starting position while the source is stationary, and verify both are usable before releasing writers. The bulk reader must continue reading the pinned snapshot after the fence lifts. A long ordinary scan at the default read setting can observe several source versions.

If the deployment cannot pin a snapshot for the required duration, consider a backup with a documented recovery point and compatible change history. Another approach starts capture before scanning, durably buffers changes, and resolves overlaps with versioned full images and withdrawals. That design needs reliable per-key ordering, snapshot completion markers and explicit handling of keys created or withdrawn during the scan. Select it only when those contracts can be demonstrated.

| Component | Durable evidence | Recovery decision |
|---|---|---|
| Snapshot reader | Source identity, boundary, range manifest and completed ranges | Retry incomplete ranges from the same snapshot |
| Capture worker | Stream definition, saved resume token and durable buffered events | Resume with the compatible stream configuration |
| Bulk writer | Batch identity and per-operation outcomes | Reconcile partial writes before marking a range complete |
| Change applier | Last committed delivery position beside the projection | Restart after the last durable effect |
| Cutover controller | Counts, key differences and matched source position | Expose the verified destination generation |

MongoDB change streams on replica sets and sharded clusters provide resumable notifications. Preserve the complete resume token in its native representation. Its availability depends on retained history and the type of stream interruption. Treat invalidation and history loss as explicit recovery decisions. [MongoDB 8.0 change streams](https://www.mongodb.com/docs/v8.0/changestreams/)

## Size batches for the recovery you can afford

Suppose the snapshot contains 12 million inventory documents averaging 2 KiB. At a measured sustained 10,000 documents/s, the copy takes 1,200 seconds before verification. With 400 changes/s, 480,000 changes accumulate in those twenty minutes if the destination waits for the bulk phase to finish. Applying 1,000 changes/s while another 400/s arrive drains that backlog in 800 seconds. The earliest estimated convergence is 33 minutes 20 seconds after the start. Reserve additional history for stalls, reconciliation and a failed restart.

Batching 500 average documents puts about 1,000 KiB of payload in a request before framing and metadata. Measure the largest encoded documents as well as the average. Limit batches by bytes and operation count, then cap concurrent batches by destination latency and replication lag. Ordered MongoDB bulk operations stop after a write error. Unordered operations can continue with independent operations. Either mode can leave successful writes when another operation fails. Record which operations succeeded and retry by stable source identity. [MongoDB 8.0 bulk writes](https://www.mongodb.com/docs/v8.0/core/bulk-write-operations/)

## Apply the live feed

Serialize dependent changes for each key. For an insert or replacement, use the identified document image. For an update, handle changed fields, removed fields and array changes according to the event contract. MongoDB's updateLookup option can return a later majority-committed document when another update intervenes. Exact historical reconstruction needs suitable event data or retained pre/post-images. A withdrawal must remove the key from the visible projection even when the last observed stock was positive.

Commit the projection effect and its checkpoint together when they share a transactional store. With a separate sink, use idempotent effects and durable receipts, then advance progress after acknowledgment. Keep the destination private during rebuilding. External business actions such as dispatching a truck require their own replay protection.

## Lab — interrupt one inventory update

The local fixture starts at a trusted synthetic snapshot with A at eight pieces and B at three. The tail sets A to five, withdraws B and introduces C with zero stock. Predict the final visible records. A and C should be present, and C must have quantity zero. A SQL null marks a withdrawal under this fixture's non-null quantity contract. [Runbook](../labs/chapter-046/README.md) · [Executable fixture](../labs/chapter-046/handoff.py)

The simulated adapter supplies an explicit predecessor label for each delivery. It checks equality against the checkpoint. Tokens z, b and x deliberately arrive out of alphabetical order. The predecessor is a fixture field, not part of the MongoDB event format. The real driver resumes a compatible stream from the saved token. The model assumes immutable events, one applier and immediate replay of the last event. Broader replay windows require a receipt ledger or reconciliation from a known boundary.

Run the failure test and inspect the transaction after the injected exception. Updating A and then interrupting the applier before checkpointing rolls back the new value. The same delivery succeeds on retry. In the duplicate test, a retry after commit recognizes the saved token. These cases exercise different recovery paths for the same source update.

## Operate and reconcile

Track range completion, oldest unprocessed event age, captured versus applied position, write error class and remaining retention headroom. Count-based reconciliation alone can miss a swapped key or an incorrect quantity. Compare per-tenant key sets and typed inventory values against a source view at the same checkpoint. Record the generation and code version used to produce the destination.

| Symptom | Inspect | Response |
|---|---|---|
| Copy completes but the tail never catches up | Sustained apply rate versus arrivals | Increase effective apply capacity or reduce contention |
| Duplicate-key errors during bulk retry | Source identity and previous successful operation results | Verify identical payloads and isolate conflicts |
| Resume fails after a long outage | Stream configuration, source generation and retained history | Rebuild an isolated baseline if continuity cannot be established |
| Destination shows withdrawn products | Delete handling, checkpoint order and reader generation | Reconcile affected keys and test withdrawals before reopening reads |

Platform operators own source retention, snapshot load and recovery drills. Integration engineers own the adapter and checkpoints. Data owners approve field scope and reconciliation rules. Restrict the capture identity to the required collections and protect buffered change payloads with retention controls equivalent to the source. During a trial, restart the worker at each boundary, including after a successful sink commit and before its acknowledgment.

## Exercises and worked answers

1. **What happens at an apply rate of 400 changes/s?** New arrivals consume all available throughput and the initial backlog persists.
2. **Why preserve zero units on C?** C is an existing catalog item with no available stock. A withdrawal changes membership in the catalog.
3. **Can a fresh snapshot repair historical audit records after stream history expires?** It can reestablish current state. Missing historical transitions require retained events or an independent archive.
4. **What does a bulk acknowledgment establish?** Interpret it under the configured write concern and inspect individual failures. A verified batch receipt also needs its intended source range and reconciliation results.

## Validation

Primary references cover MongoDB 8.0 and were consulted on 2026-12-13. Four SQLite model tests passed. Live stream establishment, snapshot consistency, driver resumption and independent review await validation. [Test record](../labs/chapter-046/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 047, Operational data lifecycle and archive catalog
