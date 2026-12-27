# Chapter 106 — Cross-store joins and aggregation

**Draft · 45 minutes including the lab**  
[Chapter 105](105-pagination-sorting-and-deduplication.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A retailer’s order system reports $15 in sales. Its payment ledger shows $9 collected. A dashboard joins the two and says $7 remains outstanding. Both sources have unique primary keys. Where did the extra dollar come from?

## Learning objectives

By the end you should be able to predict how many rows a join will produce, choose where to aggregate, reconcile measures independently and decide when a missing match makes a report unsafe to publish.

You need basic SQL joins, grouping, Python and the idea of a frozen release from Chapter 105.

## Start with what one row means

The **grain** of a table describes the business observation in one row. The sales store records one row per order line. The billing store records one row per posted payment event, including signed refunds. The analyst needs one row per order. The common key is (tenant, order ID). Each payment belongs to exactly one order in this example.

A join emits a row for each matching pair. For an order with L lines and P payments, an inner join generates L × P rows. Each line amount appears P times and each payment amount appears L times. This multiplication is called **fanout**. A left join preserves an unpaid order by producing L rows with missing payment columns when P is zero. See the [PostgreSQL 17 joined table examples](https://www.postgresql.org/docs/17/queries-table-expressions.html) and [SQLite SELECT semantics](https://sqlite.org/lang_select.html).

### Reconstruct the discrepancy

Assume release 7 covers the complete order history and all posted payments through the same cutoff. All amounts are integer USD cents. Tenant B also uses order x and has an 800-cent sale paid in full. The analyst is authorized for tenant A only.

| Order in A | Line amounts | Payments | Raw left join rows | Correct balance |
|---|---|---|---:|---:|
| x | 600, 400 | 450, 450 | 4 | 100 |
| y | 500 | none | 1 | 500 |

Order x contributes 2000 billed and 1800 received to the raw join. Order y adds 500 billed. Subtracting gives 700. The correct calculation is **1500 − 900 = 600 cents**. Both 450-cent payments are genuine. Using `SUM(DISTINCT cents)` would count just one of them. Chapter 105’s identity rule applies before aggregation.

Even a correct balance can hide bad inputs. If x were fully paid with two 500-cent payments, the raw join would double both measures on x and still show a zero balance. Reconcile sales and collections separately.

## Build the report at order grain

1. **Fix the scope.** Authorize the tenant and select compatible source revisions. Record the business cutoff, currency, inclusion rules and source coverage. A payment posted today against yesterday’s order belongs in an outstanding balance report. Filtering both feeds to today's events would lose its sale.
2. **Reduce each source independently.** Group each by tenant and order. Preserve event counts for diagnosis in a production pipeline. Each group now has one row per key, so each amount can enter the joined result once.
3. **Account for every key.** Form a distinct union of the two sets of keys. Left join both summaries to that list. A missing sale exposes an unassigned payment. The lab blocks publication until the owner resolves it. A missing payment means zero only when the ledger is complete for that scope.
4. **Reconcile before serving.** Compare the output key set with the expected orders and the two column sums with independent source controls. Compare per partition to localize errors. Publish the report with its revision and coverage only after the checks succeed.

Here is the sales portion of the [executable query](../labs/chapter-106/lab.py).

```sql
SELECT tenant, oid, SUM(cents) AS billed
FROM main.lines
WHERE tenant = :tenant
GROUP BY tenant, oid
```

The billing query follows the same pattern. The lab uses UNION on keys alone, preserving every payment in the preceding sum. The outer projection keeps a missing billed value visible for validation. SQLite [aggregate functions](https://sqlite.org/lang_aggfunc.html) ignore null inputs to SUM and return null when there are no non-null inputs. Enforce non-null source amounts so a malformed record cannot quietly disappear from a total.

### When aggregation loses information

Suppose a payment covers three invoices. Joining its full value to each invoice triples collections. Introduce an allocation table with one amount per payment and invoice, check that allocations sum to the payment and track unapplied cash separately. If finance cannot supply an allocation rule, report collections at account grain.

Some measures require additional state. To combine average payment sizes, carry signed sum and event count, then divide the combined sum by the combined count when positive. To count unique buyers across regions, a buyer appearing in two regions must be counted once. Regional counts alone cannot tell you the overlap.

## Choose where the work runs

| Plan | Good fit | Cost or failure to check |
|---|---|---|
| Batch lookups for a bounded order list | An agent views a few orders | Bound batch size, retries and concurrency. A lookup per line multiplies network calls. |
| Group in each source and join summaries in a coordinator | Many events per order | Verify actual remote queries and transferred bytes. A connector may fetch raw rows. |
| Partition both summaries by the composite key | Neither summary fits in one worker | Measure shuffle volume and the largest partition. A busy tenant can dominate a tenant-only partition. |
| Materialize a reconciled report | Many readers need the same cutoff | Budget for refresh lag, retained revisions and correction runs. |

For a sizing exercise, assume 12 million line rows and 4 million payment rows at 80 bytes each. Shipping all rows costs 1.28 GB before protocol overhead. If each side reduces to 2 million rows at 40 bytes, the payload falls to 160 MB. This eightfold reduction assumes the stores execute the grouping. It says nothing about their CPU cost. Inspect source load, spilled bytes and end-to-end latency before selecting the plan.

## Hands-on lab — catch a plausible wrong total

Use the standard library with CPython 3.13.15 and SQLite 3.50.4, the tested versions. From the repository root run

```console
python -B -c "import sqlite3,sys; print(sys.version,sqlite3.sqlite_version)"
python -B labs/chapter-106/lab.py
```

The script uses [SQLite ATTACH](https://sqlite.org/lang_attach.html) to open a second in-memory database on one connection. It needs no network or credentials. Expect the following output followed by eight passing tests.

```text
raw (5, 2500, 1800)
orders [('x', 1000, 900, 100), ('y', 500, 0, 500)]
```

Read the first tuple as row count, billed cents and received cents. The order tuples give ID, billed cents, received cents and balance. Follow three tests through the code.

- In `test_refund`, a −100 payment lowers receipts on x to 800. Its balance rises to 200.
- In `test_orphan`, payment c references an unknown order. The union keeps that key visible and the report raises an error.
- In `test_release_recovery`, the billing marker changes to 8. The reader refuses it. Rolling back the simulated change restores the 600-cent result.

The connections close after the demonstration and each test. Both databases disappear. Running again creates fresh fixtures.

## Production guardrails and troubleshooting

The sales owner certifies line completeness. The billing owner certifies posted events, refunds and allocations. The reporting owner records both source revisions and publishes or withholds the result. A matching revision number is meaningful only under a shared release contract. For independent stores, use an approved manifest mapping each source snapshot to a common cutoff. Pin those snapshots during reads and retries. Checking a mutable marker before a query leaves a race.

Derive tenant scope from the authenticated request. Enforce it in both stores and include it in join keys and cache keys. Limit access to temporary summaries and avoid recording individual payment details in logs. The lab's bound parameter does not authenticate a caller.

| Symptom | First check | Response |
|---|---|---|
| Sales climb when a customer splits payment | Compare match counts per order before and after grouping | Restore one row per key on both sides. |
| Every order appears unpaid | Check source availability and ledger coverage | Withhold the new report. Serve a dated prior release only if policy permits. |
| Payments disappear at midnight | Compare posting cutoff, time zone and order cohort | Rebuild affected partitions using compatible snapshots. |
| One worker finishes far later | Compare per-worker input bytes and key frequencies | Preaggregate in stages and distribute by the full key. |

Alert on unexplained reconciliation differences, unmatched payments and stale releases. Apply a deadline to both reads. Retry transient failures within that deadline against the same revisions. If a snapshot has expired, restart the whole report with a new approved pair.

## Exercises and worked answers

1. **Three lines and four payments total 1200 billed and 900 received. What does a raw inner join show?** Twelve rows, 4800 billed and 2700 received. The real balance is 300 cents.
2. **One region averages 200 cents over two payments and another averages 500 over eight. What is the combined mean?** Divide 400 + 4000 by ten to get 440 cents. Averaging the two means would give each region equal weight.
3. **Can a product manager request collections by SKU from this report?** Order totals lack the association between payments and products. Obtain line allocations or agree on an explicit attribution policy before calculating that metric.

**Knowledge check.** Why does an empty billing result require evidence of coverage? A complete empty ledger and an interrupted extract can yield identical rows. Only the first justifies reporting zero receipts.

## Validation and references

[Local validation evidence](../labs/chapter-106/VALIDATION.txt) covers synthetic data, join arithmetic and selected failure paths. The primary references linked above were accessed on 2026-12-27. SQLite 3.50.4 was exercised locally. PostgreSQL 17 is a reference for relational semantics. Distributed snapshot consistency, connector behavior, live access controls, load testing and independent review remain open.

Next — Chapter 107, Authorization and access policy enforcement.
