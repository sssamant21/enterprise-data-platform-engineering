# Chapter 031 — Batch ingestion and file delivery

**Draft · 45 minutes including lab**  
Prerequisites — SQL transactions, basic Python and [object storage and file formats](027-object-storage-and-file-formats.md).

## Learning objectives

Define when a file delivery is complete, distinguish a retry from a correction, and demonstrate that a failed import can be replayed without counting the same shipment twice.

## The acknowledgment that never arrived

A carrier sends a shipment file at 01:00 UTC. The distributor commits eight units to its receiving ledger at 01:04. The acknowledgment never reaches the carrier. At 01:10 the same file arrives under a new name. A loader that remembers only filenames adds another eight units. A loader that ignores every second delivery for the day can lose a legitimate additional batch.

A **batch** is a bounded set of records with an agreed identity and completion rule. A **delivery attempt** is one effort to transport that set. Several attempts can represent one batch. Keep the business identity of each shipment separate from both. A batch receipt handles repeated attempts. A shipment constraint catches overlap between different batches.

Batch delivery suits a carrier that closes a dispatch window and supplies independent totals. If dispatch must act within seconds of each scan, a daily export cannot meet that requirement. An event feed can serve the immediate workflow while the closed batch provides a reconciliation baseline.

## Write the delivery contract first

For a synthetic carrier, define each input row as one newly dispatched shipment. Corrections travel through a separate approved adjustment process. The batch covers the half-open UTC interval from midnight inclusive to the next midnight exclusive.

| Contract element | Example | Receiver action |
|---|---|---|
| Identity | Carrier C1, feed dispatch, batch B1 | Keep this identity stable through retries and filename changes |
| Manifest | Schema v1, one immutable file version, SHA-256, two records, eight units | Verify membership and bytes against a trusted manifest |
| Encoding | UTF-8, comma delimiter, double-quoted fields, exact header id,units,note | Parse logical CSV records and retain leading zeros |
| Row rules | Three ASCII digits for ID, integer units from 1 to 999,999 | Reject duplicate IDs and malformed quantities |
| Completion | Producer publishes the manifest after all parts are ready | Treat a missing part as incomplete |
| Outcome | Receipt records committed identity and digest | Return the same committed outcome on an identical retry |

A header-only file with declared zero records and zero units is an explicit empty batch. An absent file says nothing about activity. A scheduler that treats both as success masks outages. Maintain an expected-delivery calendar with holidays, deadlines and an owner for missing submissions.

## From landing to acknowledgment

**Land.** Give each producer a limited, authenticated landing location. With managed file transfer, agree on a temporary name and a completion operation whose semantics the service supports. With object storage, use immutable object versions and a final manifest. An arrival notification starts discovery. The manifest determines membership. Poll expected deliveries periodically to recover missed notifications.

**Validate.** Resolve the exact versions, verify digests over the delivered bytes, then decode and parse. Validate the header before accepting rows. Count parsed records because a quoted note may span physical lines. Compare business totals with a control report generated at the producer's source checkpoint. A receiver that computes both its expected and observed totals from the same file cannot detect upstream omission.

**Stage.** For large deliveries, stream records into private staging keyed by batch and attempt. Bound input size, decompressed size, record length and worker concurrency. Keep a source row ordinal for investigations. Reject the whole shipment batch on a bad row because partial acceptance would break the agreed totals. A feed that permits partial acceptance needs explicit accepted and rejected totals and a resubmission rule.

**Commit.** Serialize claims for the same batch identity. Within one destination transaction, check the receipt, enforce shipment uniqueness, publish the accepted records and write the receipt. Readers see the committed result together. If a large merge would hold locks too long, stage an immutable release and let readers resolve a single transactional publication pointer. Verify that every reader observes that pointer before relying on this design.

**Acknowledge.** Issue success only after commit. On uncertain completion, query the durable receipt through an authoritative read. If an external notification must be delivered reliably, record its intent in the transaction and use the [outbox pattern](029-polyglot-persistence-versus-consolidation.md). The guarantee here is one committed destination effect per accepted batch. Transport may repeat.

## Worked example — the retry decision

B1 contains shipment 001 with three units and shipment 002 with five. The note for 001 includes a comma and a line break. A line counter finds three physical data lines. A CSV parser finds two records totaling eight units.

| Incoming attempt | Evidence | Outcome |
|---|---|---|
| B1, first attempt | No receipt and valid controls | Commit two rows and one receipt |
| B1, renamed retry | Same digest and valid controls | Return the receipt, leaving eight units |
| B1, changed note | Same totals, different digest | Quarantine the identity conflict |
| B2, repeats 001 | Different batch, existing shipment | Reject the overlap and investigate the source window |

A checksum distinguishes byte sequences. Even a harmless line-ending change can produce a different digest. Require byte-identical retries under this contract. For a genuine quantity correction from three to four, issue an authorized adjustment referencing 001 with its own unique ID and a delta of one. Preserve the original receipt so operators can explain why the current total is nine.

## Lab — interrupt the commit

Follow the [runbook](../labs/chapter-031/README.md) and open [ingest.py](../labs/chapter-031/ingest.py). The fixture is a byte string. Two SQLite tables hold shipments and receipts. The lab assumes one producer and one feed, so batch alone identifies a delivery. Use the full composite identity for multiple producers.

Compare the recovery and lost-acknowledgment tests. The first raises an exception after insertion but before the receipt. SQLite rolls back the transaction. The next attempt returns committed. In the second, the first transaction has already succeeded. The retry returns replay. Both paths finish with one accepted batch.

The helper computes a matching digest for most test fixtures to isolate downstream checks. The digest test supplies a separately retained expectation. In production the authenticated manifest supplies that expectation. The in-memory example buffers the entire CSV and cannot establish crash durability or transfer security.

## Production sizing and recovery

Assume the full daily delivery is 48 GiB and must be available in 60 minutes. Reserve 15 minutes for validation, commit and acknowledgment. A sequential transfer must sustain 49,152 MiB ÷ 2,700 s = **18.2 MiB/s** approximately. If a complete retry must fit in the same transfer window, budget at least 36.41 MiB/s before protocol overhead. Measure actual throughput and validate the 15-minute reserve under peak load. Per-part retry reduces retransmission cost when a manifest pins every part.

Track expected versus committed batches, oldest missing window, accepted units, duplicate attempts, quarantine age and time from source close to visible commit. Measure storage for landing, staging and retained evidence separately. Keep receipts through the agreed replay horizon. Restore receipts and business rows to a consistent point during recovery drills.

The carrier owns source totals and corrected submissions. Ingestion operators own delivery deadlines and quarantine. The receiving team approves adjustments. Limit quarantine access, encrypt transfers and stored files, and log reason codes and opaque batch IDs instead of raw notes. An integrity hash cannot authenticate a producer who controls both payload and manifest.

## Troubleshooting

| Symptom | Check first | Response |
|---|---|---|
| No batch at cutoff | Expected calendar, manifest and transfer status | Mark the window overdue and contact the feed owner |
| Digest fails after transfer | Exact object version and newline conversion | Quarantine the attempt and request the original bytes |
| Valid totals but duplicate shipment | Previous receipts and adjacent source windows | Reconcile the overlapping IDs before accepting a replacement |
| Worker stopped after commit | Authoritative receipt and control totals | Repeat the acknowledgment without importing again |
| Staging succeeds but commit stalls | Lock waits, transaction size and competing attempts | Bound concurrency and test a smaller publication transaction |

## Exercises and worked answers

1. **Knowledge check — can a stable file size prove completion?** No. A paused transfer can have the same size across multiple polls. Require the agreed completion signal.
2. **Two submissions total eight units but contain different IDs. Are they equivalent?** No. Compare identity, digest and shipment membership. Equal sums can hide substitutions.
3. **A daily transfer sustains 24 MiB/s. Can it fit two full attempts in 45 minutes?** One takes 2,048 seconds. Two take 4,096 seconds, exceeding the 2,700-second allowance.
4. **Why preserve 001 as text?** Converting it to an integer loses the agreed representation and can break reconciliation with the producer.

## Sources and validation

Accessed 2026-12-07. The Python 3.13 [CSV reader documentation](https://docs.python.org/3.13/library/csv.html) covers newline handling and dialects. The [SQLite connection context manager](https://docs.python.org/3.13/library/sqlite3.html#how-to-use-the-connection-context-manager) describes commit and rollback behavior. The lab explicitly selects legacy transaction control and opens a transaction before checking receipts.

[Validation evidence](../labs/chapter-031/VALIDATION.txt) records eight local tests. Live delivery, concurrent workers, durable crash recovery and independent review remain open.

[Previous chapter](030-architecture-decision-records-and-selection-lab.md) · [Master outline](../MASTER-TOC.md) · Next — Chapter 032, Streaming and event-driven integration
