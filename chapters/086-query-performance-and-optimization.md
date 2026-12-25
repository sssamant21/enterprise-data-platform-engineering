# Chapter 086 — Query performance and optimization

A daily invoice report returns a net balance of zero. After a rewrite it finishes much faster and still returns zero. Did the team improve the report? An empty result interpreted as zero would pass that check. So would a report that silently omitted equal charges and credits.

## Learning objectives

- Distinguish client wait, warehouse queueing and query execution.
- Use operator evidence to choose between a SQL rewrite, a storage change and more compute.
- Verify that a date filter preserves every qualifying line, including day boundaries.
- Run a controlled comparison and identify which part of the improvement depends on the physical design.

Allow 45 minutes. Review SQL predicates and the source cutoffs in [Chapter 085](085-streams-tasks-and-change-propagation.md). The local lab uses Python 3.13.15 with SQLite 3.50.4. It requires no service or external packages.

## Define success before opening the query profile

Finance needs the identifiers and signed cents of all postings on December 15 UTC from one approved snapshot. The caller does not require ordering. Missing timestamps are excluded and counted separately for data quality. Duplicates must retain their multiplicity. Two queries are equivalent for this request if they return the same collection of pairs, including repeated pairs, for the same input.

Choose a user-facing objective as well. Suppose 95% of report requests must complete within two seconds at 20 concurrent users. Count timeouts as failures. A local median from one connection cannot establish this objective. It can help eliminate a bad candidate before a load test.

Follow the request through the system.

```text
Dashboard → connection pool → submission → compilation and queueing
          → scan → filter → join or aggregate → transfer → rendering
```

Record a client trace and the associated warehouse query identifiers. A dashboard can issue several statements in parallel. Follow the slowest dependency chain instead of summing overlapping durations. If the user waits eight seconds while the only statement finishes in 300 ms, inspect connection acquisition, transfer and rendering before buying compute.

## Read the evidence at the right level

Snowflake Query History exposes statement-level measurements. Use Query Profile or GET_QUERY_OPERATOR_STATS for the individual scan, join and aggregation steps in a completed query. Restrict access to these records because SQL text and literals can contain sensitive data.

| Observation | Question to answer | First controlled change |
|---|---|---|
| High QUEUED_OVERLOAD_TIME with stable execution | Are several workloads competing? | Move one batch outside the reporting burst |
| High QUEUED_PROVISIONING_TIME on first use | Is compute resuming during a request? | Compare first and subsequent requests separately |
| A narrow date filter reads most partitions | Can metadata exclude irrelevant storage? | Compare a direct range with the original expression |
| A join emits many more rows than expected | Are multiple versions matching each line? | Validate keys and effective dates before changing compute |
| A sort or aggregate spills heavily | How many rows and columns reach it? | Remove unnecessary columns or reduce rows at the correct grain |
| Server work is short but transfer dominates | Does the caller need the detailed result? | Offer a separate summary endpoint if detail is optional |

A high output-to-input ratio can be legitimate for an intentional one-to-many expansion. Compare the observed row counts with the business grain. A faster plan that multiplies financial amounts is still a failed release.

### Why physical design matters

Snowflake maintains metadata about micro-partitions, including value ranges. If the latest posting in a partition precedes the lower bound, the engine can exclude that partition from a time-range scan. If every partition contains records from the entire month, a one-day request may touch nearly all of them. **Selectivity** describes how many rows qualify. **Pruning** describes how much storage can be skipped.

Consider a hypothetical single-table profile with 9,600 partitions. One plan scans 8,640 and another scans 480. Their scanned fractions are 90% and 5%. The second touches one eighteenth as many partitions. That ratio alone predicts neither bytes nor elapsed time. Column selection, compression, caching and downstream work also matter. Compare the same scan operator and snapshot, and record bytes scanned alongside partition counts.

A direct predicate can expose useful bounds to an optimizer. Some engines can rewrite expressions automatically. Check the observed plan before attributing a gain to SQL spelling. The lab uses an ordered SQLite index to make this dependency visible. Snowflake standard tables use a different storage mechanism.

## Rewrite a daily filter safely

The local table stores UTC timestamps as fixed-width text such as `2026-12-15T09:30:00Z`. The default binary ordering of this specific encoding agrees with chronological order. Every populated value in the fixture uses the same precision and offset.

```sql
SELECT id, cents FROM posting
WHERE substr(ts, 1, 10) = '2026-12-15';

SELECT id, cents FROM posting
WHERE ts >= '2026-12-15T00:00:00Z'
  AND ts <  '2026-12-16T00:00:00Z';
```

The second query includes the start and excludes the next midnight. Adjacent days then share a boundary without sharing a line. An inclusive upper bound would count the first posting of December 16 twice across two reports. Both predicates exclude a null timestamp under SQL null semantics.

Do not extend the text-order assumption to mixed offsets or arbitrary precision. For a typed warehouse timestamp, bind lower and upper bounds of the appropriate type. For a local business day, derive both midnights in the business timezone and convert each to the storage timeline. Adding exactly 24 hours to the first instant can select the wrong interval across a daylight-saving transition.

## Hands-on lab — identify the source of the speedup

The [experiment](../labs/chapter-086/lab.py) generates 30 days beginning December 1, 2026, with one posting per UTC minute. It adds a 999-cent row with no timestamp. The 43,200 timed rows cycle through −2, −1, 0, 1 and 2 cents. December 15 begins after 14 × 1,440 minutes, so the expected identifiers are 20,160 through 21,599 inclusive. The day contains 288 complete cycles, totaling zero cents.

From the repository root run the following commands.

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-086/lab.py
```

The script compares sorted results outside the timed section. It checks both queries against one another and independently tests the expected identifiers. It captures EXPLAIN QUERY PLAN and counts progress callbacks requested every 100 SQLite virtual-machine instructions. These callbacks approximate execution work. They are neither rows scanned nor a measurement of CPU cycles.

After the instrumented runs, the script disables callbacks and alternates query order across ten pairs. Each timed interval includes fetching all rows into Python. Database creation, index construction and correctness checks are excluded. Expect 1,440 rows, zero net cents and seven passing tests.

Now repeat the comparison without the index. This command creates a new in-memory fixture and removes only its synthetic index.

```sh
cd labs/chapter-086
python -B -c "import lab as m; d=m.setup(); d.execute('DROP INDEX by_time'); m.compare(d); d.close()"
```

The recorded local run produced these results.

| Fixture | Predicate | Plan | Progress callbacks | Median ms |
|---|---|---|---:|---:|
| Indexed | Date prefix | SCAN | 1,771 | 4.734 |
| Indexed | Range | SEARCH using by_time | 86 | 0.971 |
| No index | Date prefix | SCAN | 1,771 | 4.443 |
| No index | Range | SCAN | 1,800 | 3.782 |

With the index, the range took about one fifth of the original median time. Removing the index restored a scan even though the SQL stayed the same. The unindexed range recorded slightly more callbacks yet a lower median than the prefix query. Different instructions have different costs, and short measurements are noisy. Use plan shape and repeated timings together. Exact plan text and elapsed times can vary by build and machine.

Return with `cd ../..`. The connections close and the in-memory tables disappear. The cancellation test interrupts a read using the progress handler, clears the handler in a cleanup block and verifies that the next query retrieves all 1,440 rows.

## Decide what to deploy

A reporting team can now test the typed range against representative Snowflake data. Preserve the original statement as the rollback option. Hold the role, policy context, snapshot, warehouse size and workload mix constant. Include quiet periods, peak concurrency, a busy month-end and dates with no matching rows.

1. **Verify results first.** Compare identifiers, values and occurrence counts in both directions. For ordered pagination, include a stable tie-breaker and compare the ordered pages. Verify timestamp boundaries and missing-value handling.
2. **Separate cache effects.** In an isolated benchmark session, control persisted result reuse with USE_CACHED_RESULT. Record the prior setting and restore it after the trial. Disabling result reuse can still leave a warm warehouse data cache. Measure first-use and repeated requests separately.
3. **Inspect resource use.** Record queue and execution times, partitions scanned, bytes read, local and remote spill, result size and failures. Capture the slowest operators. When joins dominate, reduce their inputs only if the change preserves the intended relationships.
4. **Compare operating cost.** Include compute for the measured window and maintenance for any added clustering or precomputed summaries. Divide by successful reports meeting the deadline. Report a failed trial if none qualify. If monthly maintenance costs 40 credits and measured savings are 0.02 credits per report, 2,000 reports merely break even.
5. **Release gradually.** The report owner approves equivalence. The platform owner limits trial concurrency and spend. Route a small cohort to the candidate. Revert routing on any unexplained result mismatch or sustained deadline regression. Verify recovery against the original workload.

A clustering change deserves a separate trial when large tables repeatedly scan unrelated data for the same selective predicates. For a broad month-end export, most rows may genuinely be needed. A summary table can serve a recurring aggregate cheaply but introduces refresh work and a freshness dependency. A larger warehouse can help a resource-bound operation after unnecessary work is removed. None of those alternatives fixes time spent waiting in the dashboard’s own connection pool.

## Exercises and worked answers

1. **Why can the wrong day pass a count and net-total comparison?** Every complete day in this fixture contains 1,440 rows and sums to zero. Compare the independent identifier interval.
2. **What happens with an inclusive ending midnight?** The report returns 1,441 rows, including identifier 21,600. Its amount is −2 cents.
3. **A trial scans fewer bytes but p95 latency rises. What should you inspect?** Separate queueing from execution, inspect spill and skew at the slowest operator, then compare client transfer and concurrency under matched cache conditions.

## Sources and validation

Consulted 2026-12-25. Snowflake references cover [micro-partition pruning](https://docs.snowflake.com/en/user-guide/tables-clustering-micropartitions), [query history fields](https://docs.snowflake.com/en/sql-reference/account-usage/query_history), [persisted results](https://docs.snowflake.com/en/user-guide/querying-persisted-results) and [operator statistics](https://docs.snowflake.com/en/sql-reference/functions/get_query_operator_stats). The lab uses [SQLite query plans](https://sqlite.org/eqp.html) and the [Python 3.13 SQLite progress handler](https://docs.python.org/3.13/library/sqlite3.html).

The [validation record](../labs/chapter-086/VALIDATION.txt) covers local correctness, timing, index removal and cancellation. No live Snowflake profile, concurrent load or production cost measurement was collected. Independent review and publication approval are pending. Chapter 087 examines authoritative client data and reconciliation.
