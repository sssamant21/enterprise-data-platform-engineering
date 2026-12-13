# Chapter 040 — End-to-end ingestion lab

**Draft · 40 minutes**  
Prerequisites — Python, SQL transactions, [batch delivery](031-batch-ingestion-and-file-delivery.md) and [reconciliation](038-replay-dead-letters-and-reconciliation.md).

## Learning objectives

Trace a shipment from a landed file to a reader-visible report. Use independent source controls to detect a substitution that preserves aggregate totals. Determine whether a retry should publish or return a receipt after an interruption.

## Acceptance contract

A receiving team closes dispatch window W1 with two shipments. Shipment A carries three units and B carries five. The carrier provides a UTF-8 JSON Lines file and an independent manifest listing those IDs and quantities. Each ID represents one shipment for the lifetime of this single-carrier ledger. Quantities are positive integer pieces. Extra descriptive fields may appear. The manifest and window identity are trusted inputs.

The reader must see two shipments totaling eight units after success. If the importer stops halfway, the reader must see the previous complete state. A retransmission of the same window may carry a different filename. Its payload bytes must match the committed receipt. A corrected export requires an explicit correction contract because silently replacing an accepted shipment would invalidate receiving reports.

## Follow the file through the system

| Boundary | Evidence | Decision |
|---|---|---|
| Landed file to parser | Exact bytes, UTF-8 decoding, JSON record per line | Reject malformed records before publication |
| Parser to staging | Unique shipment IDs and positive integer quantities | Preserve the mapping of ID to units |
| Staging to destination | Equality with the closed source manifest | Block missing, unexpected or changed shipments |
| Destination to reader | Business rows and receipt committed together | A fresh connection can read a complete release |
| Retry to destination | Window identity and stored SHA-256 digest | Accept byte-identical replay or flag a conflict |

The manifest establishes which shipments belong in the release. A digest computed by the receiver identifies the bytes it accepted. Recomputing that digest on a retry detects byte drift, including harmless whitespace changes. Authenticating the first delivery requires a trusted source identity and transport or signed manifest. Production feeds often include an independently supplied digest for that first check.

The program buffers a small file, validates every row, then starts a write transaction. It queries the receipt under the same transaction that inserts shipments. A uniqueness constraint prevents overlapping batches from inserting the same shipment twice. A transaction failure rolls back all business rows. Connection cleanup runs on success, replay and error. [Python 3.13 SQLite connection semantics](https://docs.python.org/3.13/library/sqlite3.html#how-to-use-the-connection-context-manager)

## Run the experiment

Run the five scenarios from the repository checkout. Each creates a real temporary landing file and an on-disk SQLite database when publication begins. Each report opens a fresh database connection. [Runbook](../labs/chapter-040/README.md) · [Executable lab](../labs/chapter-040/pipeline.py)

1. **Publish and replay.** Follow A and B into the shipment table. Observe the first return value, committed. On the second invocation the receipt produces replay. Querying both rows yields eight units.
2. **Interrupt before the receipt.** Predict what another connection will see after an exception between the shipment insert and the receipt write. The report returns zero rows and a SQL null sum. Reopen the file and retry. The completed report returns two rows and eight units.
3. **Substitute C for B.** Keep the five-unit quantity. The payload still contains two shipments and eight units. Manifest comparison rejects the extra C and missing B. A sum-only gate would publish an incorrect receiving ledger.
4. **Repeat an ID.** Two rows now claim A. The parser catches the collision before converting the manifest comparison into an accidental last-write-wins rule.
5. **Change the encoding of an accepted batch.** Add whitespace within the first JSON object. The decoded records satisfy the manifest, but the new digest conflicts with the receipt. The report still totals eight units.

For a bounded batch, publishing all records in one transaction gives the reader a simple visibility rule. Large files increase memory demand and transaction duration. A larger deployment can stream records into private staging keyed by run ID, reconcile there, then commit a release pointer. Every reader must resolve that pointer for the staging design to preserve atomic visibility. A streaming feed can reduce arrival latency while the closed manifest still provides an independent completeness check.

## Operate the release

Suppose 2.4 million records arrive in a 20-minute window. Reserving four minutes for reconciliation and publication leaves 960 seconds for loading, which requires 2,500 records/s sustained. A second full loading attempt within the same allowance raises the target to 5,000 records/s. Benchmark representative row sizes, index maintenance, disk flushes and contention. The local test duration measures fixture execution only.

The carrier owns source controls and stable batch identity. Data engineering owns parsing, staging and receipt retention. Receiving owns shipment meaning and approval of corrections. Restrict landing access by producer and keep raw shipment fields out of monitoring labels. Give report readers read-only access to accepted releases. Measure expected windows, first visible publication, rejected batches and age of the oldest unresolved mismatch.

| Symptom | Inspect | Recovery |
|---|---|---|
| Timeout after loading | Receipt for W1 and its digest | Return the stored result or retry the identical payload |
| Correct total but failed controls | Compare shipment IDs and quantities | Resolve the source discrepancy before publishing |
| Frequent digest conflicts | Compare transfer mode and producer serialization | Request the originally committed bytes or use a versioned correction |
| Rows visible after a failed production run | Reader access path and transaction scope | Isolate the affected release and reconcile before reopening it |

For a deployment drill, restore receipts and shipments together to an isolated destination, replay a known window and compare per-ID quantities against the trusted manifest. Test real workload identity, abrupt process termination, disk exhaustion and the report's production connection path separately. Record the exact database settings and restore duration.

## Exercises and worked answers

1. **What evidence distinguishes a lost acknowledgment from an interrupted import?** A committed receipt with the matching digest identifies an accepted window. In the interruption fixture, rollback permits a fresh commit.
2. **What if two carriers both use shipment A?** Include authenticated carrier identity in shipment and receipt keys, then reconcile each carrier's window separately.
3. **Could a header-free empty file be a successful batch?** Under this lab contract an empty manifest and empty file can commit a zero-row release. The receipt distinguishes it from an absent delivery.
4. **How would a report distinguish W1 from W2?** Filter by the batch stored on each shipment and check its receipt. The fixture's aggregate query covers a database containing a single window.

## Validation

The Python 3.13 documentation was consulted on 2026-12-12. Five file-to-database tests passed on CPython 3.13.15 and SQLite 3.50.4. Production transport, crash durability and independent technical review await validation. [Test record](../labs/chapter-040/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 041, Document database fundamentals
