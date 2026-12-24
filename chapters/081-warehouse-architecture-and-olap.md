# Chapter 081 — Warehouse architecture and OLAP

Finance closed a report at $45.00. A late invoice brings the revised total to $52.00. An analyst runs a perfectly valid SUM over the warehouse and gets $97.00. The warehouse kept both versions of the report, and the query treated both versions as independent sales.

This chapter builds a publication boundary that lets finance reproduce the first number while the dashboard serves the second.

## Learning objectives

- Specify what one row represents and which rows may be added together.
- Trace an invoice from operational storage to a published analytical view.
- Use grouping, filtering and drill-down to explain a changed total.
- Reject a faulty delivery, recover and identify errors that survive the controls.

Allow 50 minutes. You need basic SQL joins and transactions, Python 3.13.15 and the standard library. [Chapter 080](080-redis-caching-integration-lab.md) used a revision to select one cached price. Here a version selects a consistent collection of rows.

## Two workloads, two contracts

An online transaction processing (OLTP) service records an invoice and its lines, enforces uniqueness and answers questions about an individual transaction. Its critical path includes concurrent updates and short lookups. Online analytical processing (OLAP) groups observations across dimensions such as time and region. A single question can touch a year of history while reading only a few columns.

A **warehouse** integrates data for analysis under shared definitions and publication rules. A **fact** records an observation, a **measure** quantifies it and a **dimension** supplies context. The **grain** states precisely what one row represents. Decide the grain before choosing a primary key or writing a dashboard.

Our business grain is one posted invoice line. Its physical representation includes a batch number because every delivery contains the complete reporting period. The key is (batch, invoice, line). The measure is signed USD cents, including credits. A sale is assigned to its UTC posting day and region at posting. No currency conversion, tax calculation or revenue recognition is implied.

Cents add across disjoint lines within a snapshot. Distinct invoices require more care. One invoice can occupy several product categories. Adding category-level invoice counts would count it repeatedly. Compute the distinct count at the requested level using the underlying identifiers.

## From source to publication

```text
Invoice service ── full extract + control totals ──> restricted landing
                                                        |
                                               typed candidate facts
                                                        |
                                              validate and reconcile
                                                        |
                                          publish one batch identifier
                                                 /             \
                                        current view       dated history
                                             |                  |
                                         dashboard          close review
```

The source owner supplies a batch identifier, cutoff time and independently calculated controls from the same source snapshot. Record receipt time separately. The warehouse team retains the input under a retention policy, checks schema and uniqueness, and compares the candidate with the controls. The reporting owner approves the measure definition and correction policy.

Only a validated batch becomes current. In the lab one transaction inserts lines and moves a single pointer. A failed check rolls back the candidate. The prior version remains queryable. A report spanning multiple statements should capture one batch identifier and use it throughout, or use a suitable consistent read transaction. Two separate reads of a current view can otherwise straddle publication.

For a real close, retain the selected batch, metric definition version and source cutoff with the report. Changing a region mapping after close can change history even when every fact is immutable. Store the region at posting or join to an explicitly versioned dimension. Verify that each fact matches exactly one dimension row.

### Choose the physical design

| Approach | Good fit | Cost or limitation |
|---|---|---|
| Indexed operational query or read replica | Small bounded reports with familiar source semantics | Replica lag and limited historical reconstruction |
| Full snapshots with a publication pointer | Modest periods, straightforward reconciliation and reproducible closes | Repeated storage and loading of unchanged lines |
| Incremental changes with periodic checkpoints | Large histories with relatively few changes | Requires ordering, deduplication, deletion handling and replay tests |
| Precomputed daily totals | Repeated dashboard queries at a stable grain | Late changes require refreshing affected groups and detail is needed for investigation |

Snowflake standard tables use compressed columnar storage. Selecting three measures from a wide fact table can avoid reading unrelated columns. Compute resources execute the query, while metadata and other services support planning and coordination. These are physical implementation choices. A columnar engine will still sum two snapshots if the query selects both.

At ten million rows per snapshot and an assumed 80 bytes per row before compression, thirty daily copies contain 24 GB decimal of logical data. That estimate excludes indexes, backups and intermediate results. Compare measured storage, bytes scanned, elapsed time and compute consumption per refresh before adopting an incremental pipeline. For a small service that only looks up one invoice, the operational query may already meet the requirement.

## Explain the changed report

Batch 1 contains invoice A with two East lines of 1,200 and 800 cents, invoice B with one West line of 3,000 and credit C with one East line of −500. Batch 2 repeats all four lines and adds invoice D for 700 cents. D arrived late but belongs to December 1.

| UTC day | Region | Batch 1 cents | Batch 2 cents | Change |
|---|---|---:|---:|---:|
| 2026-12-01 | East | 2,000 | 2,000 | 0 |
| 2026-12-01 | West | 3,000 | 3,700 | +700 |
| 2026-12-02 | East | −500 | −500 | 0 |
| Total | All | 4,500 | 5,200 | +700 |

The physical table contains nine rows. The current view contains five. Roll up by removing region from the grouping to obtain daily totals of 5,700 and −500 cents for batch 2. Slice the result to West, then drill down to invoice identifiers to locate D.

```sql
SELECT day, region, COUNT(*) AS lines,
       COUNT(DISTINCT invoice) AS invoices, SUM(cents) AS net_cents
FROM current_lines
GROUP BY day, region
ORDER BY day, region;
```

For a historical comparison, include the batch explicitly. This query returns B in both versions and D only in the second.

```sql
SELECT batch, invoice, SUM(cents) AS net_cents
FROM fact
WHERE batch IN (1, 2) AND day = '2026-12-01' AND region = 'West'
GROUP BY batch, invoice
ORDER BY batch, invoice;
```

## Hands-on lab — publish and recover

Run the [lab](../labs/chapter-081/lab.py) from the repository root. The tested environment used SQLite 3.50.4. No service or third-party package is needed.

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-081/lab.py
```

1. Read each output tuple as day, region, line count, invoice count and cents. East on December 1 has two lines but one invoice. Confirm West changes from one invoice to two.
2. Inspect the recovery test. It supplies a faulty control of 5,201 cents. The current view still returns 4,500. Retrying batch 2 with 5,200 succeeds. A replay after successful publication raises an error. A scheduler must distinguish a confirmed prior success from a conflicting delivery.
3. In a scratch copy, add the historical query above inside the connection block after the version loop using `print(connection.execute(query).fetchall())`, with `query` set to the SQL string. Compare it with `SELECT SUM(cents) FROM fact`. The unrestricted sum is 9,700.
4. In another fresh database, increase A’s first line by 100 and reduce B’s line by 100 before publishing batch 1. Leave its controls unchanged. Publication succeeds with East at 2,100 and West at 2,900 on December 1. Add regional controls or compare line identifiers and values against an independent extract to catch this error.

The original run should report six tests and `OK`. The script closes in-memory databases on completion. Discard scratch copies. SQLite demonstrates SQL semantics and single-writer rollback here. It does not simulate a distributed warehouse or validate concurrent publication.

## Production operation and troubleshooting

Give the loader write access only to its staging scope. Separate publication authority from analyst access. Grant dashboard readers the approved view and restrict raw history to authorized reviewers. Validate access with separate test roles before rollout. The lab has no role enforcement.

Track source cutoff age, time since last successful publication, rejected batches, changes in totals by region and query cost. For an illustrative hourly feed, alert the data owner when the published cutoff is over 90 minutes old. Show the cutoff on dashboards. If stale figures could drive a binding decision, suspend that decision until the owner reconciles the feed.

| Symptom | First check | Recovery |
|---|---|---|
| A total jumps to 9,700 | Group by batch before inspecting individual lines | Restore the approved view and refresh affected extracts |
| The total is correct but regions disagree | Compare regional controls and dimension match counts | Correct the mapping and publish a new audited version |
| A batch fails halfway | Inspect candidate counts and the published pointer | Confirm rollback, then replay the verified input |
| Two publishers overlap | Compare expected and actual predecessor identifiers | Serialize publication or condition the pointer update on the predecessor and reject conflicts |

For a bad batch discovered after publication, preserve its evidence. Rebuild a known-good snapshot under a new batch number, reconcile and republish it. Record which reports need restatement. A prior snapshot restores earlier knowledge and may omit valid late entries, so disclose its cutoff.

## Exercises and knowledge checks

1. Can an empty extract ever be correct?
2. An invoice contains both books and stationery. Each category reports one distinct invoice. What is the combined count?
3. Would the lab work unchanged if batch 2 contained only D?

**Worked answers**

1. Yes. A closed site might have no transactions. The lab rejects empty deliveries by policy. A production exception needs an explicit zero control and evidence of source completeness.
2. One. Recompute the distinct count over both categories. The group counts overlap.
3. No. Moving the pointer to a delta would expose only 700 cents. Apply the delta to a validated prior state or reconstruct a complete version before publication.

## Sources and validation

Consulted 2026-12-24. The [Kimball Group grain definition](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/grain/) informs the logical model. [Snowflake architecture](https://docs.snowflake.com/en/user-guide/intro-key-concepts) describes standard tables and compute. The lab uses [SQLite aggregate functions](https://sqlite.org/lang_aggfunc.html) and [Python 3.13 transaction handling](https://docs.python.org/3.13/library/sqlite3.html).

[Validation evidence](../labs/chapter-081/VALIDATION.txt) covers the local SQL and recovery tests. Distributed execution, production permissions, independent technical review and publication approval remain pending. Chapter 082 explores storage, compute and virtual warehouses.
