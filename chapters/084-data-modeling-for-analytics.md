# Chapter 084 — Data modeling for analytics

Four accepted invoice lines total $45.00. An analyst adds account region to the report and the total becomes $60.00. No invoice changed. One account moved, and the query matched its lines to both regions in the account history.

## Learning objectives

- Define the grain of an analytical table and choose measures that aggregate correctly.
- Resolve each invoice line to the account version effective when it posted.
- Detect missing and overlapping versions before publishing a report.
- Distinguish a change in attribution policy from a change in the underlying transactions.

Allow 50 minutes. Review [Chapter 083](083-data-loading-and-staging.md) and SQL joins, grouping and null handling. The lab uses Python 3.13.15 and SQLite 3.50.4 with no external packages.

## Start with the question

Finance asks which region owned the account when each line posted. Sales asks how today’s territories would divide the same business. Both questions are useful. They require different joins and distinct metric names.

The **grain** of our fact table is one posted line in one approved snapshot. Each row carries a line identifier, posting day, account version key and signed USD cents. We build one candidate database per snapshot. If several snapshots share a table, include the snapshot identifier in the physical key and scope the report to one version.

A **dimension** describes an entity used to group or filter facts. An account code identifies an account across changes. A **surrogate key** identifies one stored version of that account. The distinction matters whenever the same code appears more than once in the dimension.

```text
Accepted lines ──┐
                 ├─ match code and posting day ──> line fact
Account history ─┘                                     |
                                               account version key
                                                       |
                                                account dimension
                                                       |
                                                region report
```

This is a small star schema. A larger star might also connect the line fact to product, calendar and currency dimensions. A shared calendar definition lets several teams agree on fiscal periods. Keep measures at their native grain. Joining three invoice lines to two payments by invoice identifier produces six combinations. Aggregate each side to one row per invoice first, or define and reconcile an explicit allocation if the report needs payment amounts by line.

### Which measures can be added?

| Measure | Safe aggregation | Common error |
|---|---|---|
| Signed posted cents | Sum disjoint lines in the same currency and snapshot | Counting a line once per matching version |
| Closing balance | Sum comparable accounts at one cutoff | Adding successive daily balances |
| Discount rate | Divide total discount by total eligible amount, guarding a zero denominator | Averaging percentages from unequal bases |
| Distinct accounts | Recompute over the requested population using stable account identities | Counting versions or summing regional counts |

A report containing $10 discounted by 50% and $90 discounted by 10% has $14 of discounts on $100. The effective rate is 14%. The unweighted average of the two rates is 30%.

## Preserve the history that matters

A Type 1 dimension update overwrites an attribute. It fits a spelling correction when reports should use the corrected spelling everywhere. A Type 2 change inserts a new version with a new key and an effective interval. It fits the transfer of account P from East to West.

Use integer UTC days since December 1, 2026. Day 0 is December 1. Include the start day and exclude the end day. An absent end means the interval remains open.

| Version key | Account | Region | Start | End exclusive |
|---:|---|---|---:|---:|
| 11 | P | East | 0 | 1 |
| 12 | P | West | 1 | Open |
| 21 | Q | North | 0 | Open |

Day 1 belongs to version 12 alone. An inclusive test at both ends would assign the transfer day twice. If territories can change during a day, retain the effective instant and agree on a timezone and precision. Rounding two changes to midnight destroys the ordering needed to resolve them.

The following synthetic enrichment adds account and posting information to the line amounts from Chapter 083. These attributes require an authoritative source in a real pipeline.

| Line | Account | Posting day | Cents | Selected version |
|---|---|---:|---:|---:|
| A1 | P | 0 | 1,200 | 11 |
| A2 | P | 0 | 800 | 11 |
| B1 | Q | 0 | 3,000 | 21 |
| C1 | P | 1 | −500 | 12 |

The credit belongs to West under the posting policy. A policy that charges credits to the original sale would require a link from the credit to that sale. The account history alone cannot identify it.

Joining on account code alone matches three P lines twice and one Q line once. That produces seven rows worth 2 × (1,200 + 800 − 500) + 3,000 = 6,000 cents. Deduplicating equal monetary values would also discard legitimate purchases of the same amount.

## Resolve keys before publication

The loader first checks the dimension for overlapping intervals, even where no current fact uses the affected dates. It then builds candidate matches with a left join.

```sql
SELECT i.line, i.posted, i.cents, a.sk
FROM incoming i LEFT JOIN account a
  ON i.code = a.code AND i.posted >= a.start_day
 AND (a.end_day IS NULL OR i.posted < a.end_day);
```

Keep the date conditions in the join so an unresolved line survives with a null key. The lab exposes this query as the view `matches`. Check the number of actual version keys per line.

```sql
SELECT line FROM matches GROUP BY line HAVING COUNT(sk) <> 1;
```

A missing version yields zero because COUNT ignores null keys. COUNT(*) would count the preserved row and hide that failure. More than one match signals ambiguity. The check assumes unique incoming line identifiers, which the lab separately enforces. A gap without any incoming fact passes this check. If an account must have continuous coverage, compare each end with the next start across the required coverage window.

Assign the resolved key once during loading. The reporting query now uses an equality join and does not have to reinterpret the interval on each read. This reduces repeated work but makes retroactive changes a controlled rebuild. An alternative is a view that resolves history at query time. It can reflect corrections immediately, at the cost of repeating the join and allowing historical results to move when the dimension changes.

## Hands-on lab — reproduce the extra $15

Run the [SQLite exercise](../labs/chapter-084/lab.py) from the repository root.

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-084/lab.py
```

Expect two reports followed by seven passing tests.

```text
Code-only join (7, 6000)
Posting region [('East', 2, 2000), ('North', 1, 3000), ('West', 1, -500)]
```

1. Trace the boundary test. It reverses input order. The credit still resolves to key 12 because posting time governs the lookup.
2. Inspect the unused-overlap test. A new interval for P from day 8 up to but excluding day 9 conflicts with the open West version. No fact is that recent, yet the dimension check rejects it.
3. Inspect the recovery test. Removing the West version leaves C1 unmatched. The transaction rolls back. Restoring the full history lets the same connection build a clean candidate.
4. Test a harder error. Change the label on the first version to West while keeping its key and interval intact.

```sh
cd labs/chapter-084
python -B -c "import lab as m; d=m.setup(); m.build(d, [(11,'P','West',0,1), *m.VERSIONS[1:]]); print(d.execute(m.REPORT).fetchall()); d.close()"
```

North retains 3,000 cents and West receives 1,500. The four-row and 4,500-cent controls still pass. This is the same distribution that current-territory reporting would produce for this fixture. To distinguish a mislabeled version from a valid policy change, compare the mapping with approved transfer records and verify which metric the consumer requested.

Return with `cd ../..`. Connections close at the end of each run. No persistent warehouse, files or credentials are required.

## Production controls and troubleshooting

The account steward owns effective dates and corrections. Finance owns credit attribution and restatement decisions. The modeling team owns key resolution, tests and publication. Grant dashboard consumers access to approved views and keep raw account mappings restricted. Use counts and batch identifiers in operational alerts.

SQLite enforces the lab’s primary keys and the connection explicitly enables foreign keys. Snowflake standard tables do not enforce primary, unique or foreign key constraints. Run duplicate, orphan and match-count checks as release gates on that platform. A declared relationship alone cannot protect the totals.

| Symptom | Discriminating check | Recovery |
|---|---|---|
| Net cents rise after a join | Count matches per line and inspect interval boundaries | Hold the candidate and repair overlapping versions |
| Credits vanish | Compare accepted identifiers with resolved keys before filtering | Recover missing history and replay the affected lines |
| Totals agree but a region shifts | Compare version labels and posting dates with the approved transfer log | Correct the mapping or publish a separately named current-territory metric |
| Refresh time rises with history depth | Measure candidate pairs per code and inspect unusually long histories | Limit incremental checks to changed accounts while including all relevant neighboring versions |

For a late correction, record the affected codes and effective interval. Identify facts whose posting times fall in the changed range, including previously resolved facts. Build a replacement candidate, reconcile by region and overall, and preserve the prior approved release until sign-off. Retain both the mapping version and the publication time to reproduce what users saw. An effective date alone cannot tell when the organization learned of a change.

Track unresolved lines, ambiguous lines, changed assignments, refresh duration and compute per accepted batch. The lab’s pairwise overlap check can become expensive for accounts with many versions. For larger histories compare starts with the maximum prior end per account, treating open ends as unbounded. Checking only the immediately preceding end can miss a long interval that encloses several shorter ones.

## Exercises and worked answers

1. **How many accounts appear across the three regions?** Two. P appears in both East and West. Count distinct stable codes across the full set.
2. **Can a matching total prove that every fact joined once?** No. A duplicated positive line and a missing line of the same amount can cancel. Check membership and multiplicity by line.
3. **What should happen when a late day-0 invoice for P arrives on day 3?** Resolve it to key 11 under posting-time attribution. Apply the close policy before restating an already issued report.

## Sources and validation

Consulted 2026-12-24. The Kimball Group describes [grain](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/grain/), [Type 2 history](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/type-2/) and [measure additivity](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/). Compare [Snowflake constraint enforcement](https://docs.snowflake.com/en/sql-reference/constraints-overview) with the [SQLite join semantics](https://www.sqlite.org/lang_select.html) used in this exercise.

The [validation record](../labs/chapter-084/VALIDATION.txt) covers local SQL, failure handling and a label-change experiment. Live Snowflake execution, production-scale performance, independent review and publication approval remain pending. Chapter 085 follows changes through streams and tasks.
