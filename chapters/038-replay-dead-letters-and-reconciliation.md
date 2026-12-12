# Chapter 038 — Replay, dead letters and reconciliation

**Draft · 35 minutes including lab**  
Prerequisites — SQL transactions and [Chapter 037 on ordering and idempotency](037-ordering-idempotency-and-duplicate-delivery.md).

## Learning objectives

Choose a recovery path from the failure cause, bound a redrive by identity and destination capacity, and prove that a recovered destination matches a closed source manifest.

## Eight units, one missing shipment

A carrier closes a synthetic dispatch window with shipment A carrying three units and B carrying five. The destination accepts A. B uses a newly introduced schema and lands in a dead-letter queue. A later query reports two shipments and eight units. Can receiving close the window?

The answer depends on the identities. An unrelated shipment C could account for five units while B is still missing. That substitution passes both count and sum checks. Compare the authoritative set of IDs and quantities with the destination at the same cutoff. A missing B requires redelivery. An unexpected C needs a separate investigation into routing or window assignment.

## Choose the recovery path

A **retry** repeats an attempt after a failure. A **dead-letter queue** holds messages a delivery path isolated under its failure policy. **Redrive** submits selected held messages for processing again. **Replay** reads a bounded portion of retained history and can include records that already succeeded. **Reconciliation** compares independently derived evidence for the same population.

| Evidence | Action | Completion criterion |
|---|---|---|
| Destination timed out and commit status is uncertain | Look up the durable receipt and retry with the same business ID | Exactly one accepted effect for the intent |
| Decoder rejects a supported producer's new schema | Preserve the original record and repair the decoder | Original record passes the new decoder and matches the source |
| Destination projection used a faulty aggregation rule for a week | Replay that window into an isolated projection | Key-level differences explained at the cutoff |
| Source manifest contains an ID absent from both destination and quarantine | Locate the source record in retained history | Restore the missing ID and investigate the capture gap |

Use bounded backoff for transient faults. A permanent schema rejection consumes capacity on every identical attempt. Capture the failure reason, schema, source identity, original position, first failure time and payload reference. Acknowledge only after durable quarantine succeeds. When quarantine is unavailable, retain the source checkpoint and apply backpressure.

## Design the redrive

1. **Freeze the population.** Record feed, tenant, window, offsets or immutable manifest ID, and the version of the failing consumer. Select held IDs within that scope. Preserve their original payloads and stable event IDs.
2. **Repair the cause.** Decode a representative record in isolation. Compare its normalized effect with the producer's intended units and identity. Recheck destination routing and permissions before granting a replay worker access.
3. **Preview the effects.** Join selected IDs to destination receipts. Classify identical receipts, missing effects and conflicts. Stop a conflicting ID from overwriting its previous effect. Keep a durable run record with selected count and expected control totals.
4. **Run a bounded canary.** Deliver a small subset through the repaired path. Reconcile those IDs before increasing throughput. Carry forward each original ID even if the broker assigns a fresh message identifier.
5. **Close against the source.** Compare missing, unexpected and changed keys. Publish a completion receipt containing the cutoff, decoder version, actual effects and unresolved IDs. Resolve held records through that receipt while retaining evidence according to policy.

For ordered deltas, a later event can depend on the held event. Pause or defer dependent work for that business key until the sequence is repaired. For independent shipment facts, healthy keys can proceed. A replay into a shadow destination avoids repeating customer notifications and gives operators a clean comparison before switching readers. Rebuild cost and additional storage grow with the replay window.

## Worked capacity estimate

Assume 18,000 held events, 150 live events/s and a destination tested at 250 successful effects/s under the same load mix. Reserving 40 effects/s for bursts leaves 60/s for redrive. At that rate the backlog takes 300 seconds, or five minutes. If live traffic rises to 220/s, the reserve leaves no budget for replay. Pause the redrive and keep the completed-ID ledger. Restart from that ledger when capacity returns.

Measure destination errors, live-event age and reconciled effects/s. A queue can drain quickly while a worker sends every message back to quarantine. Track oldest unresolved source event and repeat-failure counts. Include archived payload reads, destination writes and duplicate checking in the recovery cost estimate.

## Lab — recover the five-unit shipment

Run the five tests and trace B through the held and applied tables. The synthetic schema versions share the same units definition. The first consumer accepts only version 1. After support for version 2 is enabled, the same B record can be applied. A second redrive returns the existing receipt. The lab retains its held row as evidence, so a count of all historical held rows would overstate open incidents. [Runbook](../labs/chapter-038/README.md) · [Executable fixture](../labs/chapter-038/redrive.py)

Inspect test_equal_totals before running it. Predict the two differences after C replaces B in the destination. B has expected quantity five and no destination value. C has no expected value and destination quantity five. The manifest uses unique IDs and non-null units, allowing a missing value to represent absence unambiguously.

For a large window, partition both sides by the same stable key and compare within each partition. Run against pinned snapshots or a closed watermark. If late arrivals are valid, record their separate correction window. A comparison against moving inputs can manufacture discrepancies faster than an operator can resolve them.

## Production ownership and diagnosis

The producer owns the authoritative manifest and payload semantics. The integration team owns quarantine durability, retention and redrive pacing. The destination owner verifies effects and signs off reconciliation. Scope redrive permissions to the intended queues and destinations. Encrypt retained payloads and expose reason codes and opaque IDs in routine monitoring.

For Amazon SQS standard queues, message expiration in a dead-letter queue follows the original enqueue time. A record that spent most of its lifetime in the source queue may have little recovery time left. SQS redrive supports rate control. Include consumer processing capacity when choosing the rate and test interleaving with live messages. [SQS dead-letter queue retention](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html) · [SQS redrive](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-configure-dead-letter-queue-redrive.html)

| Symptom | Evidence to inspect | Recovery |
|---|---|---|
| Same ID repeatedly returns to quarantine | Decoder version on each worker | Stop redrive and finish rolling out the repair |
| Live latency rises during recovery | Sink saturation and redrive rate | Reduce or pause replay, retaining its completion ledger |
| Matching counts hide mismatches | Full outer comparison by scoped business ID | Isolate substitutions and reconcile original receipts |
| Historical payload has expired | Source archive coverage and manifest cutoff | Reconstruct from verified history or record the unrecoverable gap |

## Exercises and worked answers

1. **Would a fresh broker message ID identify a new shipment during redrive?** Use the producer's original shipment event identity. A redelivery can acquire a new transport ID.
2. **What if 600 held IDs already have matching receipts?** Classify 600 as resolved. At most 17,400 of the original 18,000 need new destination effects, subject to conflict checks.
3. **An operator changes B from five to six units while retaining its ID. What happens?** The lab rejects the identity conflict. A genuine correction needs its own authorized record linked to B.
4. **Can an empty dead-letter queue establish completeness?** Reconcile the independent source manifest. A record lost before quarantine would also be absent from that queue.

## Validation

The SQS references describe the managed service and were consulted on 2026-12-12. Five tests passed locally on CPython 3.13.15 and SQLite 3.50.4. The fixture models one consumer and a closed synthetic window. Live broker behavior, concurrent recovery and independent review await validation. [Test record](../labs/chapter-038/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 039, Pipeline security and observability
