# Chapter 054 — Indexing and query optimization

A warehouse operator opens the last five stock movements for one item. The screen returns five rows whether the database holds forty thousand events or forty million. How much work does the database do to find them?

## Learning objectives

Allow 40 minutes. You should understand SQL filtering, ordering and the rollback example in [Chapter 053](053-transactions-and-isolation.md). You will design an index from a query, distinguish search from sorting and coverage, and decide whether an extra index column earns its write cost.

## Start with a result contract

The inventory service records signed changes in whole units. Each event has a globally unique integer ID, a tenant, a stock keeping unit (SKU) and a timestamp measured in seconds from a synthetic shift origin. The operator chooses a half-open interval. Including the start and excluding the end lets adjacent intervals share a boundary without counting a movement twice.

```sql
SELECT id, tick, delta FROM events
WHERE tenant = ? AND sku = ? AND tick >= ? AND tick < ?
ORDER BY tick DESC, id DESC LIMIT 5;
```

Several movements can occur in one second. The product owner wants larger IDs first when timestamps tie. This rule determines which event survives at the fifth position. Without it, changing the access path could change the displayed set while still satisfying the SQL. An ID supplies a deterministic tie-breaker here. Establish a separate event sequence if business causality matters.

## How an ordered index answers the query

A B-tree index keeps keys in order. Branch pages direct the search toward a range of leaf entries. The engine can seek to a boundary and walk neighboring entries. In a SQLite rowid table, an ordinary secondary index can then use the rowid to retrieve columns from the table. Each extra lookup can touch a different page.

```sql
CREATE INDEX feed ON events(tenant, sku, tick DESC, id DESC, delta);
```

Read this key from left to right.

1. Equality on tenant and SKU fixes one contiguous group. Either equality column could come first for this query. Tenant first also groups all of a tenant’s items together.
2. Within that group, descending time puts the latest eligible event at the beginning of the requested range. The engine can stop after five qualifying entries.
3. Descending ID orders ties within each second. A key ordered by time alone leaves the required tie order unresolved.
4. The final delta supplies the remaining output value. The index **covers** this query because every value needed for filtering, ordering and projection is available in its entries.

Search, order and coverage are separate benefits. Remove delta and the index can still find the right five entries in order. Reading five table rows may be cheap enough to justify a narrower index. Add a large description to the projection and the existing index loses coverage. Copying that description into every index entry would reduce the number of entries per page and consume cache and storage.

## Read a plan against known data

The synthetic fixture contains 10 tenants × 20 SKUs × 100 seconds × 2 movements per second, or 40,000 events. Tenant 3 and SKU 7 have 200 events. The interval [20, 80) covers 60 seconds, giving 120 candidates. The expected output has times 79, 79, 78, 78 and 77. The two movements per second are −1 and +2 units. The larger ID belongs to +2.

| SQLite 3.50.4 observation | What it tells the operator |
|---|---|
| SCAN events and USE TEMP B-TREE FOR ORDER BY | SQLite scans the table and uses temporary sorting storage to select the ordered result. |
| SEARCH events USING INDEX narrow | The four-column key supports the range and order. The table supplies delta. |
| SEARCH events USING COVERING INDEX feed | The five-column key also supplies delta. The separate sorting step is absent. |

EXPLAIN QUERY PLAN describes the chosen strategy. It gives neither elapsed time nor an exact count of pages read. The temporary structure may fit in memory. Its presence alone cannot establish a disk spill. A scan can also be economical when a report consumes most rows and needs many table columns.

## Hands-on lab

Run `python labs/chapter-054/lab.py` from the repository root. The [lab](../labs/chapter-054/lab.py) uses Python 3.13.15 and SQLite 3.50.4 as tested. The standard library creates a fresh in-memory database for each test and closes it during cleanup. No server or persistent database is required.

Expect four passing tests. The first prints the baseline and covering plans, runs ANALYZE after index creation and checks that both queries return the same ordered rows. The next two check exact IDs, both time boundaries and an empty interval. The last inserts a new highest ID at second 79, checks that it takes first place and rolls back. The original five rows must return.

To reproduce the narrower plan, use a disposable copy. Replace the index definition with `CREATE INDEX narrow ON events(tenant, sku, tick DESC, id DESC)` and change the expected plan fragment from `SEARCH events USING COVERING INDEX feed` to `SEARCH events USING INDEX narrow`. Run the copy again. Keep every result assertion intact. SQLite can change its plan text across releases, so review the printed plan before adapting a version-specific assertion.

## Production decision and rollout

The inventory service owns both the append path and the operator feed. Capture query frequency, rows returned, p95 read latency, sustained inserts per second, commit latency and database size on the same workload. Compare the narrow and covering designs separately on equivalent snapshots. Include a hot tenant, a quiet tenant, empty windows, bursts of writes and both cold and warm caches. Report the sampling interval and concurrency. A faster warm read can coexist with slower ingestion.

Choose the narrow key if it meets the read target and preserves more write capacity. Favor coverage when table lookups materially affect the read budget and the additional write and storage cost fits. Every insert maintains the index. An update to delta also changes the covering key. A second nearly identical index needs its own workload justification.

Before rollout, test the build against a restored copy, measure writer delays and reserve space for construction. Assign the database owner responsibility for the migration and a tested reversal. If writer latency exceeds the agreed budget, stop expansion, restore the prior index configuration through the migration process and recheck both plans and results. Restrict schema changes to authorized operators. Derive tenant scope from authenticated context and bind query parameters. An index prefix provides no access control.

## Troubleshooting

- **A new sort appears on the tenant-wide feed.** Removing the SKU predicate leaves events grouped by SKU before time. For a frequent cross-SKU feed, evaluate a separate key beginning with tenant, time and ID.
- **A bulk load changes the plan.** Inspect the data distribution and planner statistics. SQLite documents PRAGMA optimize for routine maintenance. Recheck representative parameter values after statistics change.
- **The plan looks good but the endpoint stays slow.** Compare database execution time with connection waits, response serialization and network latency. Confirm the deployed projection matches the lab query.
- **A release changes the fifth row.** Compare both runs on a consistent snapshot and inspect the complete ordering clause before attributing the difference to the optimizer.

## Exercises and worked answers

1. **How many rows qualify for [20, 21)?** Two. Both have tick 20, with ID 13442 before 13441. The limit is an upper bound.
2. **Would placing delta before ID preserve the requested tie order?** No. Within each second the index would group movements by delta before comparing IDs. The fixture’s correlation between delta and ID can hide ordering mistakes in other designs.
3. **Can this index serve the earliest five events?** With the same equality predicates, reversing the scan reverses both time and ID. That suits ascending time and ascending ID. Mixed directions deserve a separate plan check.

## References and validation

Consulted 2026-12-16 for SQLite 3.50.4. See the SQLite [query planner guide](https://www.sqlite.org/queryplanner.html), [EXPLAIN QUERY PLAN documentation](https://www.sqlite.org/eqp.html) and [ANALYZE guidance](https://www.sqlite.org/lang_analyze.html).

The [validation record](../labs/chapter-054/VALIDATION.txt) includes the observed plans. The lab establishes behavior on a small uniform fixture. Production latency, disk usage and concurrent write cost remain unmeasured. Independent review and publication approval are pending.
