# Chapter 027 — Object storage and file formats

**Draft · 40 minutes including lab**  
Prerequisites — [Chapter 026](026-analytical-warehouse-and-lakehouse-selection.md), basic Python and familiarity with tabular data.

## Learning objectives

Choose a file format for a specific reader, estimate the operational effect of file size, and publish a collection of objects that a consumer can verify and replay.

## The extra file that changed revenue

A distributor exports two order lines worth 1,200 and 800 cents. The first upload succeeds but the acknowledgment is lost. A retry writes the same line under a new name. An analyst reads every file under the daily prefix and reports 3,200 cents. Every stored byte is correct. The analyst has read the wrong set of files.

Three contracts govern this pipeline. **Storage** determines how to address and retrieve bytes. **Format** determines how to interpret those bytes. **Publication** determines which objects belong to an approved release. Each contract requires a separate test.

## Objects, keys and versions

An object has a key, a byte payload and metadata within a storage namespace. In a flat namespace, slashes in a key such as orders/day=2026-11-30/run=42/part-01.jsonl give listing tools useful prefixes. They do not create a transaction boundary. If overwrites are allowed, the same key can refer to different bytes over time. Use enforced write-once keys or record and retrieve exact object versions.

Amazon S3 documents strong consistency for object writes and reads, including listings, and atomic updates to an individual key. A reader can still list a prefix between the first and second successful uploads. It sees an accurate picture of an unfinished job. Waiting an arbitrary number of seconds cannot prove that the job finished.

## Choose the representation from the read path

| Format | Suitable use | Contract to test |
|---|---|---|
| CSV | A partner imports a flat extract with a fixed column order | Encoding, quoting, embedded newlines, null versus empty string and leading zeros |
| JSON Lines | Operators inspect individual events or replay nested records | One JSON value per line, required fields, numeric types and schema version |
| Parquet | Analysts scan a few columns across many records | Logical types, row-group statistics, codec support and cross-engine results |

A CSV parser must understand quoting before counting records. A quoted field can contain a newline. For JSON Lines, distinguish a missing property from an explicit null. For the distributor, keep SKU as text and amounts as integer cents with a declared currency. A change from cents to dollars needs a new contract even if the numeric field still parses.

Parquet divides rows into row groups. Within a row group, values for a column occupy a column chunk containing pages. A reader can consult footer metadata to locate the chunks it needs. If useful statistics are present, a reader may skip groups whose ranges exclude the requested values. Randomly mixing every date into every group weakens that opportunity. Compare actual bytes fetched for sorted and unsorted samples before paying for a sort.

Compression and layout are separate choices. A single gzip stream over a large text export can limit independent reads from arbitrary offsets. Parquet readers can retrieve selected chunks and decompress pages with supported codecs. Test the oldest required reader as well as the writer. A smaller file is a poor trade if a downstream engine cannot open it.

## Worked design — a daily shipment feed

Assume 64 GiB of compressed data per day, delivered as 1 MiB objects. There are 65,536 objects. Rewriting the same byte volume into 256 MiB objects produces 256 objects. If the reader makes one metadata request per object, that is 65,280 fewer requests per full scan. Actual readers may cache metadata or issue several range requests per object. The arithmetic predicts request counts under the stated assumption, never a 256-fold speedup.

Keep the original feed for replay and produce a curated Parquet release partitioned by business day. Start trials at 64, 256 and 512 MiB per file. Measure planning time, request counts, bytes transferred, worker utilization and p95 elapsed time for a one-day aggregate and a single-customer investigation. A partition per customer would average only 0.64 MiB per day across 102,400 equally active customers. Skew would leave many even smaller. Try sorting within day before introducing that many partitions.

Compaction incurs a read and a write. At unchanged size this moves 128 GiB per day before verification. Compare the additional compute, storage overlap and request charges against savings over the expected number of scans. Retain the raw representation when replay obligations justify the cost.

## A release protocol for a batch export

1. **Stage.** Assign a unique run ID and write immutable objects. Record each successful key, exact version where needed, byte length, SHA-256 digest and row count. Compute the digest over the stored payload bytes before decompression.
2. **Reconcile.** Compare the candidate release with an independent source checkpoint. Verify schema, unique business IDs, record count and amount totals by currency. Two matching checksums cannot establish that a missing source row ever arrived.
3. **Publish.** Write an immutable manifest with the object entries, schema version, source checkpoint and control totals. Advance a catalog pointer conditionally against the previously observed generation. If another publisher wins, reconcile the competing releases before retrying.
4. **Read.** Resolve the pointer once, pin the manifest and read only its entries. Validate each object and the complete result before exposing output. For large jobs, write to a private staging table and promote it after reconciliation.
5. **Recover.** If an object is missing, stop the release. Recover the recorded version and validate it again. If the bytes cannot be recovered, issue a new reconciled release with a new identity. Keep the last approved release available with a visible freshness timestamp when policy permits.

A digest detects a change relative to a trusted reference. Anyone able to replace both payload and manifest could produce matching hashes. Separate upload and publication permissions, restrict direct access to staging, encrypt data in transit and at rest, and audit pointer changes. Avoid customer identifiers in keys because paths often appear in logs. For concurrent table updates, use a table format and catalog with documented conflict handling instead of extending a batch manifest into a transaction manager.

## Lab — distinguish correct bytes from correct membership

Follow the [runbook](../labs/chapter-027/README.md) and inspect [objects_lab.py](../labs/chapter-027/objects_lab.py). An in-memory dictionary represents object keys and bytes. The trusted manifest contains key, digest and row count. Predict the total when the extra retry object appears. It remains 2,000 cents because the manifest excludes it.

Next inspect the duplicate-ID test. It deliberately gives a second object a valid digest for the repeated record. The digest passes and the business-key check fails. The schema test also rejects a JSON Boolean as money. In Python, checking the exact integer type prevents a Boolean from passing as an integer.

The model retains every ID in memory. For a large release, partition by a stable hash of the business ID and check duplicates within each partition, ensuring equal IDs always meet. The lab assumes a trusted complete manifest and simple line records. It does not implement a catalog, cloud permissions or independent source reconciliation.

## Operational checks and troubleshooting

The ingestion team owns source checkpoints and retry behavior. The data product owner approves schema changes and totals. Storage operators own retention, version recovery and key access. Before changing a lifecycle policy, inventory the versions referenced by retained manifests and restore a sampled historical release under the reader's actual permissions.

| Symptom | Evidence to collect | Action |
|---|---|---|
| Totals rise after retries | Compare listed keys, manifest entries and duplicate line IDs | Pin the approved manifest and reconcile affected reports |
| Planning takes longer than scanning | File-size distribution, request traces and planning duration | Trial compaction on one day and compare equal query results |
| One engine reads different amounts | Logical type, scale, currency and reader versions | Quarantine the release and compare a small golden fixture across readers |
| An older report cannot open | Referenced versions, archive state and encryption key access | Restore the exact dependencies and time recovery through reconciliation |

## Exercises and worked answers

1. **Knowledge check — does a complete listing prove a complete export?** No. The producer may still be writing, or a retry may have introduced an extra object.
2. **What if a trusted manifest omits B entirely?** The remaining object passes its digest check. An independent source count of two and total of 2,000 cents expose the omission.
3. **How many 128 MiB files hold 64 GiB at unchanged size?** 64 × 1,024 ÷ 128 = 512. Measure whether extra parallelism offsets the request overhead.
4. **Can two equivalent Parquet exports have different digests?** Yes. Row order, compression or metadata can change bytes. Verify exact recovery with a digest and logical equivalence with typed records and control totals.

## Sources and validation

Accessed 2026-12-06 in US Eastern time. [Amazon S3 consistency model](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html#ConsistencyModel) covers the service's key-level guarantees. [Apache Parquet file format](https://parquet.apache.org/docs/file-format/) describes the physical layout. Both are rolling references. Confirm specific service and reader capabilities in the deployment trial.

[Validation evidence](../labs/chapter-027/VALIDATION.txt) records seven local tests. Cloud storage, Parquet interoperability, performance and independent review remain open.

[Master outline](../MASTER-TOC.md) · Next — Chapter 028, Consistency, availability and latency trade-offs
