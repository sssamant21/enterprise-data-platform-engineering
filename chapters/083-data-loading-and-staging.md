# Chapter 083 — Data loading and staging

At 07:59 the invoice loader finds a valid file containing two lines worth $20.00. The file parses cleanly. At 08:01 a second file arrives with another $25.00. A dashboard refreshed between those events would have understated the delivery by more than half. What evidence should the loader require before releasing a batch?

## Learning objectives

- Distinguish a file stage, a staging table and an accepted delivery.
- Use a producer manifest to detect missing files, changed bytes and conflicting retries.
- Reconcile typed records against source controls before handing them to a reporting model.
- Recover from a partial load and explain the limits of replay protection.

Allow 50 minutes. Review the snapshot design in [Chapter 081](081-warehouse-architecture-and-olap.md) and the load window in [Chapter 082](082-storage-compute-and-virtual-warehouses.md). The local exercise uses Python 3.13.15 and SQLite 3.50.4 through the standard library.

## Define the boundary

A **file stage** is a location from which the loader reads files. A **staging table** holds records that can be queried, typed and reconciled. A **receipt** records which delivery passed the acceptance checks. These objects answer different questions. A file can be present while its batch is incomplete. All records can parse while their business total is wrong.

For this exercise the producer takes a complete snapshot and assigns a stable batch identifier. It creates the files and calculates independent row and amount controls from the same source snapshot. It publishes a **manifest**, a document listing the expected objects, their content digests, schema version and controls, after the objects are ready. The consumer retrieves the manifest from a trusted location. Recomputing the expected inventory from whatever arrived would make a missing file invisible.

```text
Source snapshot ──> immutable files + manifest
                               |
                       inventory and byte checks
                               |
                       parse into candidate rows
                               |
                    key, count and amount checks
                         /                  \
              reject and diagnose       accepted receipt
                                                |
                                      downstream publication
```

Use a dedicated prefix per delivery so an unrelated file cannot enter the batch. Bind the manifest to immutable object versions or enforce write-once paths. Otherwise an object could change between inspection and loading. A matching digest establishes agreement with the supplied manifest. It cannot establish who supplied that manifest. Restrict producer writes and keep consumer access to source objects read-only.

## Choose a loading strategy

Snowflake supports internal stages managed within Snowflake and external stages that reference storage outside it. A named internal stage is convenient for a team managing a self-contained feed. An external stage can reuse an existing governed landing area. The latter requires coordination with the storage owner over permissions, lifecycle and object versions.

For a scheduled finance snapshot, a bulk load can select an explicit set of files and reconcile them together. Continuous ingestion with Snowpipe can reduce the delay before individual files become queryable. A downstream completeness check still has to decide when a multi-file report is ready. If events are independent and consumers tolerate out-of-order delivery, enforcing a whole-day barrier can add avoidable latency.

In a Snowflake bulk workflow, prepare the target columns and a versioned file format. Specify encoding, header treatment, quoting, null conventions and the handling of column-count mismatches. A skipped header does not prove that the source retained its column order. Check the header against the contract separately.

For a standard COPY operation without transformations, the following example illustrates a validation pass. It assumes a preconfigured stage, a dedicated empty candidate table and a named CSV format. The local lab does not execute this statement.

```sql
COPY INTO invoice_candidate_42
FROM @invoice_stage/batch_42/
FILES = ('a.csv', 'b.csv')
FILE_FORMAT = (FORMAT_NAME = 'invoice_csv_v1')
VALIDATION_MODE = RETURN_ALL_ERRORS;
```

Inspect the returned errors. Validation mode does not insert rows. For the actual load, use the same immutable inputs and replace the validation clause with `ON_ERROR = ABORT_STATEMENT`. Capture the query identifier and per-file results, then run the business checks. Keep candidate rows inaccessible to report readers until the acceptance decision is recorded. If the load spans multiple statements, a failed statement can leave earlier successful work in place.

Snowflake tracks file load metadata for a target table. The documented 64-day metadata window matters when replaying historical inputs. Older files can have uncertain status and may be skipped by default. Investigate the receipt, target rows and load results before attempting a reload. Forcing a reload can duplicate accepted data. Retain business receipts for the required replay horizon independently of product metadata.

## Work through batch 42

The input is UTF-8 CSV. The exact header is `line_id,cents`. A line identifier contains one uppercase ASCII letter followed by one to six digits. Amounts are signed integer USD cents, with an optional minus sign and one to ten digits. Every line identifier is unique within a snapshot. The source expects four rows totaling 4,500 cents.

| File | Records | Count | Signed cents |
|---|---|---:|---:|
| a.csv | A1 = 1,200 and A2 = 800 | 2 | 2,000 |
| b.csv | B1 = 3,000 and C1 = −500 | 2 | 2,500 |
| Delivery | Four distinct lines | 4 | 4,500 |

The loader compares the file names and SHA-256 digests before parsing. It records the source file and one-based data record number for each line. A record number identifies a parsed record, which can span physical lines in a general CSV dialect. The primary key combines batch and line identifier so a duplicate across files fails.

In the local implementation the staged rows and receipt commit in one SQLite transaction. A failure while parsing b.csv rolls back the rows from a.csv too. On an identical retry the loader finds the committed receipt and returns **already accepted**. A different manifest under the same accepted identifier raises a conflict. A corrected delivery after acceptance requires a new version and a documented supersession decision.

This protects one delivery identity in a single-writer database. It does not guarantee exactly-once effects in a separate dashboard refresh, notification service or other external system. Give downstream consumers a stable publication identifier and reconcile acknowledgements independently.

## Hands-on lab — lose an acknowledgement

Run the [loader](../labs/chapter-083/lab.py) from the repository root. The synthetic producer and consumer share a process so the exercise requires no storage account or credentials.

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-083/lab.py
```

The demonstration invokes the same request twice, as a scheduler might after losing the first acknowledgement. Expect the following output followed by eight passing tests.

```text
accepted
already accepted
[('a.csv', 2, 2000), ('b.csv', 2, 2500)]
```

1. Inspect the inventory test. A missing object and an unexpected object both stop the delivery before inserts.
2. Compare the changed-bytes test with the malformed-record test. The first preserves the original manifest and detects a byte change. The second constructs a matching manifest for a malformed file. The value `3.00` passes the byte check but violates the integer contract. The test verifies that neither rows nor a receipt remain, then retries successfully.
3. Run a second experiment from the lab directory. Change only the batch identity between calls.

```sh
cd labs/chapter-083
python -B -c "from lab import *; d=database(); print([load(d,b,EXPECTED,FILES) for b in ('42','43')]); print(d.execute('SELECT COUNT(*), SUM(cents) FROM staged').fetchone()); d.close()"
```

Both requests succeed. The historical table now contains eight rows totaling 9,000 cents. The two snapshots are individually valid. A consumer should select one approved batch before aggregating. Two consecutive snapshots may legitimately contain identical data, so rejecting every repeated digest would also be incorrect.

Return to the repository root with `cd ../..`. The lab closes all in-memory databases and leaves no staged files or cloud objects. Restarting the process loses the receipts. Production recovery requires durable storage.

## Production controls and troubleshooting

The producer owns the cutoff, schema and control totals. The ingestion team owns attempts, receipts and replay. The reporting owner decides whether a correction requires restatement. Record each failed attempt outside the transaction that rolls back. Keep its batch, attempt identifier, file reference, record number and reason code. Restrict access to rejected payloads and omit raw records from alerts.

A production orchestrator should serialize acceptance per feed and batch or use an enforced conditional claim. Check the target engine’s enforcement semantics before relying on a declared key. If a worker dies after writing candidate rows, check its receipt and reconcile the attempt before retrying. Keep the previous approved snapshot visible, show its cutoff and suspend decisions whose freshness limit has expired.

| Symptom | Evidence to examine | Bounded response |
|---|---|---|
| Manifest exists but an object is absent | Exact prefix, object version and access status | Retry reads until the delivery deadline, then escalate to the producer |
| A known file parses differently | Header, quoting, encoding and schema version | Hold the batch and test the proposed format on isolated samples |
| Row count matches but total differs | Credit signs, units and per-file sums | Reconcile with source controls before acceptance |
| Retry reports zero loaded rows | Table load history, receipt and staged counts | Confirm prior success or isolate the missing work |
| Loader slows while bytes stay flat | Object count, file size distribution and queue time | Compare bounded batches of larger files against the same deadline |

Track age from source cutoff to acceptance, incomplete deliveries, rejected records, bytes processed and compute credits per accepted batch including failed attempts. Too many small files increase per-file work. Too few large files can restrict parallelism and enlarge retries. Measure both completion time and cost on representative inputs. The lab reads entire files into memory. For large objects use streaming reads with bounded record sizes and preserve the binding between verified bytes and parsed bytes.

## Exercises and knowledge checks

1. Two lines change by equal and opposite amounts before the producer generates its manifest. Will the controls detect it?
2. A new file uses the same name and contains different bytes after a successful load. Can the scheduler treat this as a retry?
3. What if the source legitimately has no invoices?

**Worked answers**

1. The row count and total still match. The digest matches the producer’s changed file. Reconcile against independent line-level evidence or additional controls by account or region.
2. No. Preserve the accepted receipt, investigate the overwrite and require a separately identified correction.
3. The exercise rejects empty batches. A production feed can explicitly permit a zero-row manifest backed by a source completion signal. Missing files alone cannot establish a zero balance.

## Sources and validation

Consulted 2026-12-24. Snowflake references cover staged file loading and standard bulk COPY behavior.

- [Stages and ingestion options](https://docs.snowflake.com/en/user-guide/data-load-overview), [COPY INTO a table](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table) and [load metadata and older files](https://docs.snowflake.com/en/user-guide/data-load-considerations-load)
- Python 3.13 [CSV parsing](https://docs.python.org/3.13/library/csv.html) and [SQLite transaction handling](https://docs.python.org/3.13/library/sqlite3.html)

The [validation record](../labs/chapter-083/VALIDATION.txt) covers local parsing, reconciliation and recovery. Snowflake SQL execution, object storage permissions, concurrent writers and durable restart recovery remain untested. Independent review and publication approval are pending. Chapter 084 uses accepted data to build analytical models.
