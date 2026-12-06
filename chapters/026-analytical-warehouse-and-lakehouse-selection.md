# Chapter 026 — Analytical warehouse and lakehouse selection

**Draft · 45 minutes including lab**  
Prerequisites — SQL aggregation, window functions and the distinction between an [authoritative record and a derived view](022-authoritative-systems-and-derived-representations.md).

## Learning objectives

Choose an analytical platform from workload evidence, calculate the scan budget of a dashboard, and demonstrate how a corrected transaction can coexist with a reproducible financial close.

## Which November total is correct?

A distributor reports $20.00 for November. On December 1 a correction reduces one November sale by $3.00. Finance needs to reproduce the signed report. Operations needs the corrected $17.00. Both groups ask for November revenue. A date filter alone cannot distinguish their requests.

Define the **grain** first. Each source row represents one revision of one order line. Each revision carries the full replacement amount in integer cents. The business date determines the reporting period. The publication sequence determines what a reader could know. For a chosen release, take the highest visible revision per line and then aggregate by business date. An additive adjustment ledger would require different arithmetic.

An analytical warehouse typically gives a team a managed SQL environment for ingesting, transforming and serving governed tables. A lakehouse adds table metadata, transaction management and catalog services to files in object storage so compatible engines can work with shared tables. These capabilities overlap. Ask who owns each commit, which readers see it and how an auditor can reopen it.

## Two designs for the same reporting contract

| Decision | Managed warehouse design | Lakehouse design |
|---|---|---|
| Publish | Load staging tables, reconcile and expose an approved release through a supported transaction or versioned view | Write files, commit table metadata through a catalog and publish a manifest identifying approved snapshots |
| Serve dashboards | Reserve capacity for interactive SQL and maintain daily aggregates | Use a SQL engine over curated tables and isolate its compute from maintenance |
| Share with another engine | Verify connector behavior, export lag and transfer costs | Verify both engines interpret the same schema, updates and deletes |
| Recover | Restore a retained version or backup and reconcile against source totals | Recover catalog metadata and all referenced files, then reopen the recorded snapshots |

An Iceberg table snapshot identifies a table state through metadata. An atomic metadata change lets a reader resolve a committed state while a writer prepares the next one. The catalog implementation supplies the commit mechanism. A successful commit to sales alone says nothing about whether exchange rates advanced with it.

For a multi-table close, publish a release record containing the sales and rates versions, transformation revision, source watermarks, currency convention, row counts and control totals. Validate each dependency before making that record visible. Readers resolve it once per report. Protect referenced versions for the required retention period. A saved snapshot ID becomes useless if maintenance expires the files it needs.

## Worked selection — the cost of a seven-day dashboard

Assume 40 GiB of compressed facts per UTC day, 365 days online, evenly sized partitions and 600 uncached dashboard queries per day. Each query requests seven days and columns accounting for 10% of compressed bytes.

- The year occupies 14,600 GiB before replicas, revisions and derived tables.
- With ideal partition pruning and column projection, one query reads 7 × 40 × 0.10 = **28 GiB**.
- Without date pruning, reading those columns costs 1,460 GiB per query. Across 600 queries the estimates are 16,800 versus 876,000 GiB per day.

These estimates describe data volume. Actual billing depends on the service, compression, caching and pricing model. Inspect query plans and measured bytes. For BigQuery, use a qualifying predicate on the partition column and compare dry-run estimates before scheduling the query.

Here is the trap. A corrected line can move from November to December. Filtering the revision history to November before choosing the latest revision resurrects the superseded November row. Maintain a current-state table for fast dashboards, with a change process that repairs both affected dates. Keep immutable history for pinned reports. Verify that the fast path agrees with the full-history calculation after each correction.

**Decision for this distributor.** Start with a managed warehouse if the consumers use SQL, the team already operates that service and the close can be reconstructed within retention limits. Trial a lakehouse if multiple engines must read the same large history in place. Require a second engine to reproduce the signed totals after a schema change and a correction. If the proposed solution needs a second serving copy, include its refresh delay, access policies and reconciliation labor in the comparison.

## Lab — publish, correct and replay

Follow the [runbook](../labs/chapter-026/README.md) and read the [SQL and tests](../labs/chapter-026/analytics.py). SQLite models the reporting rules in memory. The published table is a list of approved batches. Assume immutable facts, strictly increasing publication order and no retroactive insertion into closed batches.

| Visible release | November 30 | December 1 | Explanation |
|---|---:|---:|---|
| 1 | 2,000 cents | No rows | A contributes 1,200 and B contributes 800 |
| 2 | 1,700 cents | 400 cents | A becomes 900 and C arrives |
| 3 | 900 cents | 1,200 cents | B moves to December without changing amount |

Before running the tests, predict the result of summing every November revision in release 2. It is 2,900 cents. The excess is exactly A's superseded 1,200 cents. The window function avoids that error by ranking visible revisions before grouping. The failed-publication test raises an exception inside a transaction and checks the previous result after rollback.

In a real deployment, enforce immutability and publication order through the writer protocol or use explicit release membership. Otherwise, publishing a missing earlier batch later could silently change a report pinned by a numeric cutoff.

## Production trial and acceptance

Run both candidates against the same synthetic history and a fixed query suite. Replay a month-end burst of 40 simultaneous dashboard sessions while loading corrections every five minutes. Separate cold and warm runs. Record engine and connector builds, table format, file layout, compute limits, queue time, execution time, scanned bytes and refresh lag. Include an analyst's full-year query during the burst to test isolation.

Proposed gates are p95 dashboard latency under three seconds including queueing, corrected figures visible within 15 minutes and exact agreement in cents for every approved close. Fail the trial if a reader sees a partially published release. Compare monthly compute, storage, catalog, transfer, maintenance and staffing costs at the same service level. Divide by successful dashboard refreshes to expose the cost of retries.

Finance owns measure definitions and signs control totals. Data engineering owns deduplication, release manifests and replay. Platform operators own capacity, backups and restore drills. Separate staging writers from report readers. Enforce access on underlying files as well as SQL views and test that a second engine cannot bypass masking. Audit who published each release.

During a catalog outage, serve the last approved release only when permissions can still be enforced and display its age. For a 60-minute recovery objective, reserving 15 minutes for validation leaves 2,700 seconds to restore. Copying 14,600 GiB in that window would require at least 5.41 GiB/s sustained throughput. Test whether restoring metadata against protected existing files can meet the objective, and rehearse independent recovery for loss of the storage itself.

## Troubleshooting

| Symptom | First check | Corrective action |
|---|---|---|
| Old close changes on rerun | Compare release membership, code revision and dimension versions | Reopen pinned dependencies and block mutation of closed inputs |
| Dashboard scans a year | Inspect partition filters and actual bytes | Apply a direct date range to corrected current state and reconcile results |
| File count grows while bytes stay flat | Compare planning time and file-size distribution | Trial compaction outside peak hours and verify retained snapshots |
| Two engines disagree | Compare snapshot IDs, decimal types, time zones and delete support | Pin identical inputs and isolate the first differing line before approving the connector |

## Exercises and worked answers

1. **Knowledge check — does a directory of columnar files define an approved release?** No. Readers need an agreed file set, schema and publication boundary.
2. **Only 5% of columns by compressed size are needed. What is the ideal seven-day scan?** 7 × 40 × 0.05 = 14 GiB. Confirm the projection in the engine statistics.
3. **Why can a grand-total check miss a date error?** Releases 2 and 3 both total 2,100 cents. Compare counts and amounts by business date as well as overall.
4. **A reader needs a seven-year audit trail but online history lasts one year. What changes?** Preserve approved inputs, code and metadata in a governed archive. Reconstruct a sampled close from that archive before accepting the retention design.

## Sources and validation

Accessed 2026-12-06. The [Apache Iceberg specification](https://iceberg.apache.org/spec/) describes snapshots and atomic metadata commits applicable to format v2. [BigQuery partitioned table queries](https://docs.cloud.google.com/bigquery/docs/querying-partitioned-tables) documents pruning for the managed service. Verify the deployed catalog and engine combination separately.

[Validation evidence](../labs/chapter-026/VALIDATION.txt) records six local tests. Warehouse and lakehouse performance, distributed commits, retention and access controls remain untested. Independent review is pending.

[Previous chapter](025-search-engine-selection.md) · [Master outline](../MASTER-TOC.md) · Next — Chapter 027, Object storage and file formats
