# Chapter 096 — PostgreSQL transactional archival

An exporter reads an invoice header for 1,800 cents. A billing transaction then adds a 100-cent adjustment and updates the header to 1,900 cents. The exporter reads the lines and gets 1,900. Both queries returned committed data. Together they describe an invoice that never existed.

## Learning objectives

- Define an archive boundary across related PostgreSQL tables.
- Export headers and lines from one consistent snapshot using PostgreSQL 17.
- Coordinate parallel readers and handle the loss of a snapshot.
- Restore a synthetic archive and detect missing, duplicated and financially inconsistent records.

Allow 55 minutes. Review SQL joins, transactions and the publication protocol in [Chapter 095](095-mongodb-to-s3-archival.md). The offline exercise uses Python 3.13.15 and SQLite 3.50.4. The PostgreSQL examples describe a separate implementation path.

## Define the archive unit

The business request is to preserve tenant A’s invoices closed before day 30, including every line belonging to those invoices as of the extraction snapshot. Day numbers are integers from a fixed UTC epoch. Amounts are signed USD cents. For this contract each invoice has at least one line and its header amount equals the line sum.

Use the composite key (tenant, invoice ID) throughout the export. Tenant B can reuse invoice number 1. A join on invoice number alone would mix customers. The line key adds a sequence number unique within the invoice.

Select parents using the business cutoff. Select children by membership in that parent set. Applying a separate age filter to lines could discard a later adjustment on an older invoice. Extend the dependency inventory to payments, allocations and reference data when the restore contract requires them. For shared reference tables, decide whether to archive the referenced version or record a stable external dependency.

A logical archive supports selective retrieval and replay. PostgreSQL continuous archiving uses a base backup and write-ahead log records for physical recovery. Keep that recovery path for database incidents. A pair of CSV exports lacks the database-wide state needed for point-in-time recovery.

## What a transaction guarantees

Under PostgreSQL’s default READ COMMITTED isolation, each statement obtains a fresh snapshot. Placing two reads inside an ordinary transaction still permits a committed correction to appear between them. At REPEATABLE READ, the first non-transaction-control statement establishes the transaction’s snapshot. Subsequent reads use that view of other transactions’ changes.

| Step | Exporter | Billing writer |
|---|---|---|
| 1 | Read header 1,800 | Idle |
| 2 | Keep the extraction transaction open | Add line +100 and set header to 1,900 in one transaction |
| 3 | Wait for the test writer to commit | Commit both changes |
| 4 | Read the line set | Complete |

The repeatable reader sees 2,000 and −200. A fresh statement snapshot also sees +100. If the correction committed before the first snapshot, the valid result would instead be 1,900 on both sides. Pinning a snapshot preserves consistency. The reporting owner still decides whether the chosen point meets the freshness requirement.

### Single-session PostgreSQL 17 export

Use a dedicated read-only source role with access to the approved rows of both tables. The example assumes a controlled schema named `archive_source`, the columns shown below and a client that consumes each COPY stream fully before issuing the next command.

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;

COPY (
  SELECT tenant, id, closed_day, cents
  FROM archive_source.invoice
  WHERE tenant = 'A' AND closed_day < 30
  ORDER BY tenant, id
) TO STDOUT WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

COPY (
  SELECT i.tenant, i.invoice_id, i.seq, i.cents
  FROM archive_source.item AS i
  JOIN archive_source.invoice AS h
    ON h.tenant = i.tenant AND h.id = i.invoice_id
  WHERE h.tenant = 'A' AND h.closed_day < 30
  ORDER BY i.tenant, i.invoice_id, i.seq
) TO STDOUT WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

COMMIT;
```

Route the two streams to separate immutable candidate objects. STDOUT sends data through the client connection. Record column order, encoding, null conventions, schema version and byte digests. Capture independent source controls inside the same snapshot before COMMIT. Use a separately reviewed reconciliation query so the exporter and verifier do not repeat the same faulty join.

The database transaction cannot retract bytes already transferred. If one stream fails, roll back the source transaction, mark the attempt incomplete and withhold the manifest. A completed stream is transport evidence. A verified release also needs a complete dependency set and a successful restore.

### Parallel extraction

A single session is easiest to reason about. If its measured throughput misses the window, use coordinated readers on the same PostgreSQL database.

1. The coordinator begins a read-only REPEATABLE READ transaction and calls `SELECT pg_export_snapshot()`. Keep the transaction open while workers import the snapshot.
2. Each worker begins its own read-only REPEATABLE READ transaction and immediately issues `SET TRANSACTION SNAPSHOT 'snapshot_identifier'` with the coordinator’s returned identifier. Import before running a query, including connection-pool health checks inside that transaction.
3. Split the parent keys into nonoverlapping half-open ranges. Every worker uses the same tenant and cutoff and derives line membership from its assigned parents. Record assigned ranges, including verified empty ranges.
4. Once all workers have imported the snapshot, they can continue in their own transactions. A new worker can import that identifier only while the exporter remains open. If replacement workers may be needed, budget for the coordinator’s longer lifetime.

A snapshot identifier is temporary. If an attempt loses its common read point, restart the coordinated release or resume from an independently frozen source. Reusing yesterday’s parent files with today’s child query can reproduce the opening incident.

## Publish and restore

```text
One source snapshot
  ├── invoice stream ──┐
  ├── item stream ─────┼── immutable candidate → isolated restore
  └── source controls ─┘                         |
                                      reconcile and approve
                                                 |
                                        release manifest
```

Restore into a restricted, empty target with the matching schema. Load parents first, then children with foreign keys enabled. Compare full key inventories in both directions. A foreign key rejects an orphan but permits a parent with no children. The following check identifies missing lines and amount mismatches in the restored fixture.

```sql
SELECT h.tenant, h.id, h.cents, COUNT(i.seq) AS line_count,
       SUM(i.cents) AS restored_cents
FROM invoice AS h
LEFT JOIN item AS i ON h.tenant = i.tenant AND h.id = i.invoice_id
GROUP BY h.tenant, h.id, h.cents
HAVING COUNT(i.seq) = 0 OR SUM(i.cents) <> h.cents;
```

The query assumes non-null line sequence and amount columns. Expect no rows. An empty target would also pass, so compare the result with independent expected population controls. If two lines change from 2,000 and −200 to 1,900 and −100, the invoice remains balanced. Only detailed line comparisons reveal the substitution.

## Hands-on lab — reproduce the mixed snapshot

Run the [two-connection exercise](../labs/chapter-096/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-096/lab.py
```

The script creates two disposable source databases in SQLite write-ahead logging mode. In each case a second connection commits the adjustment between the header and line reads. The first experiment uses separate autocommit reads. The second holds a SQLite read transaction across both statements. This demonstrates the visibility problem using SQLite’s own snapshot behavior. It does not run PostgreSQL COPY or import an exported snapshot.

Expect the following output and seven passing tests.

```text
SQLite 3.50.4
pinned False header 1800 lines 1900
pinned True header 1800 lines 1800
restored cents 1800
workspace removed True
```

1. Inspect the source fixture. Tenant A’s second invoice closes exactly on day 30 and falls outside the interval. Tenant B’s invoice shares the selected ID but belongs to another scope.
2. Follow the mixed-read test. The restore detects the 100-cent discrepancy and rolls back. A fresh fixture repeats the experiment with a pinned snapshot and restores the approved 1,800 cents.
3. Inspect the orphan and duplicate tests. The target rejects violations of foreign and primary keys. The remaining negative cases cover missing children, empty input and offsetting line changes.
4. Compare the successful result with the control tuples. The only approved header is A 1 and its line sequences are 1 and 2. A post-correction release would require a revised control set.

The source connections close before the temporary directories are removed. The restore uses an in-memory database that closes after each attempt. No production data or external storage is involved.

## Production guardrails and troubleshooting

Long-lived snapshots can delay removal of obsolete row versions by vacuum. Monitor transaction age, dead tuple trends, source disk headroom and application latency. At 25,000 lines per second, 90 million lines need 3,600 seconds before transfer retries and control queries. If that exceeds the operational window, evaluate a restored backup or a coordinated parallel plan. Parallel workers can increase I/O pressure and may not reduce elapsed time proportionally.

The database owner sets the workload budget and approves the source scope. The archive team records artifact sizes, query versions, cutoff, counts, checksums and restore duration. Review effective row-level security on both source tables. A restricted role could consistently omit the same tenant from the data and controls. Reconcile the approved scope with an independently maintained inventory.

| Symptom | First check | Response |
|---|---|---|
| A header and its lines disagree | Isolation level and snapshot import order | Hold publication and rerun against one verified point |
| A worker cannot import a snapshot | Coordinator lifetime and prior worker statements | Restart the worker before any query if the exporter is still open, otherwise restart the release |
| Child counts exceed expectations | Composite join keys and overlapping worker ranges | Reconcile key sets and rebuild affected candidates consistently |
| Vacuum falls behind during export | Oldest active snapshot and source write rate | Stop the attempt at its agreed limit and reschedule on a suitable source |

Keep prior releases available under the recovery policy. Source retirement is a separate authorized operation requiring explicit scope, a dry-run inventory, dependency and hold checks, verified restore evidence, bounded execution and post-action reconciliation. This lab performs no source retirement.

## Exercises and worked answers

1. **Would READ ONLY alone prevent the discrepancy?** No. It limits writes by the exporter. READ COMMITTED can still observe a newer commit on the next statement.
2. **Can a worker import the snapshot after the coordinator commits?** No. An already imported snapshot remains usable in its worker transaction, but the exported identifier is no longer available for new imports.
3. **Why check lines individually after validating the invoice total?** Equal and opposite changes can preserve the total while altering the financial history.

## Sources and validation

PostgreSQL 17 documentation consulted 2026-12-26. See [transaction isolation](https://www.postgresql.org/docs/17/transaction-iso.html), [SET TRANSACTION](https://www.postgresql.org/docs/17/sql-set-transaction.html), [snapshot synchronization](https://www.postgresql.org/docs/17/functions-admin.html), [COPY](https://www.postgresql.org/docs/17/sql-copy.html), [routine vacuuming](https://www.postgresql.org/docs/17/routine-vacuuming.html) and [continuous archiving](https://www.postgresql.org/docs/17/continuous-archiving.html). The offline lab follows [SQLite isolation semantics](https://sqlite.org/isolation.html).

The [validation record](../labs/chapter-096/VALIDATION.txt) covers the local visibility and restore experiments. PostgreSQL server execution, parallel snapshot import, COPY transport, permissions and independent review remain unverified. Publication approval is pending. Chapter 097 examines the Elasticsearch historical search lifecycle.
