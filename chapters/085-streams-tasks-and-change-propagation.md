# Chapter 085 — Streams, tasks and change propagation

An invoice correction moves an 800-cent line from East to West and changes its amount to 900 cents. Finance also withdraws a −500-cent credit. The reporting job writes the new totals, then loses its connection before the scheduler receives a reply. Should the scheduler apply the same changes again?

The answer depends on what committed. This chapter couples the report update to the record of which changes it includes.

## Learning objectives

- Distinguish a Snowflake stream offset from a task invocation and an audit history.
- Translate corrections, withdrawals and region changes into signed adjustments.
- Keep a derived table and its consumption position consistent through failure and retry.
- Detect when successful processing still produces an incomplete report.

Allow 50 minutes. Review the posting-region model in [Chapter 084](084-data-modeling-for-analytics.md), SQL aggregation and transaction rollback. The exercise uses Python 3.13.15 and SQLite 3.50.4.

## What moves through the pipeline?

A **projection** is a derived representation of source data. Here the source has one row per active invoice line and the projection has one row per region with a count and signed USD cents. For a fixed source cutoff, a full aggregation and a correctly maintained projection must agree.

A Snowflake **standard stream** exposes changes between an offset in a source object's version history and a later transactional boundary. An ordinary SELECT can inspect changes without advancing the offset. When a data manipulation statement consumes the stream and the transaction commits, the offset advances. A rollback leaves the changes available. Within an explicit transaction the stream boundary is tied to the transaction start, so later commits can wait for the next run.

A **task** executes work. It can run on a schedule or respond to a condition such as `SYSTEM$STREAM_HAS_DATA`. A true result can occur even when the stream returns no rows. Design the normal consuming statement to succeed on empty input. A task that only checks the flag and exits without consuming the stream can repeatedly wake up.

```text
Approved line table
    ├── reporting stream → reporting task → regional totals
    └── quality stream   → quality task   → reconciliation results
```

Give independent consumers separate streams. If both share a stream, the first committed consumption can advance past changes the second still needs. If several targets must agree at exactly the same cutoff, update them from one stream within a single explicit transaction or first land a durable batch for coordinated publication. Separate streams alone do not synchronize cutoffs.

### Select the right representation

| Requirement | Design | Consequence |
|---|---|---|
| Maintain counts and sums over mutable rows | Standard stream and grouped adjustments | Must handle both sides of corrections |
| Process immutable observations that only arrive as inserts | Append-only stream | Updates and removals cannot repair the result |
| Retain every intermediate business transition | Durable event history with source event identifiers | More retention and ordering responsibilities |
| Refresh a small table with complicated rules | Rebuild and compare a fresh candidate | More scanning, simpler recovery |

A standard stream describes net differences. A row inserted and withdrawn between two offsets can disappear from the result. An update to an existing row typically contributes a DELETE image and an INSERT image marked by `METADATA$ISUPDATE`. An insert followed by an update in the same interval can appear as a single insertion. Counting update pairs therefore cannot establish how many edits a user made.

## Compute the correction

Start with East at 2,000 cents across two lines, North at 3,000 across one and West at −500 across one. The source already contains the posting region for each line. Treat an insertion as adding the supplied amount and a removal as subtracting the supplied amount, including its sign.

| Change image | Region | Old or new cents | Count adjustment | Cents adjustment |
|---|---|---:|---:|---:|
| DELETE old line | East | 800 | −1 | −800 |
| INSERT replacement | West | 900 | +1 | +900 |
| DELETE withdrawn credit | West | −500 | −1 | +500 |

West gains 1,400 cents with zero net change in line count. Dropping groups whose count adjustment is zero would silently lose the correction. The new total is 4,500 − 800 + 900 + 500 = **5,100 cents** across three active lines.

For this projection the images can be aggregated without pairing old and new rows. In Snowflake, the following read-only inspection assumes an existing standard stream named `invoice_changes` with non-null region and cents. It does not advance the offset.

```sql
SELECT region,
       SUM(CASE METADATA$ACTION WHEN 'INSERT' THEN 1 ELSE -1 END) AS line_delta,
       SUM(CASE METADATA$ACTION WHEN 'INSERT' THEN cents ELSE -cents END) AS cents_delta
FROM invoice_changes
GROUP BY region;
```

Use this grouped query directly as the source of the consuming MERGE. Avoid copying numbers out of an earlier inspection because new commits may have arrived. Require one target row per region and one grouped source row per key. Multiple source rows matching one target can make a MERGE ambiguous. For a missing target, accept an initial positive count with its signed amount. Reject impossible results before commit, including negative counts and nonzero balances with zero lines. The lab retains zero-count regions at zero cents. Normalize that convention when comparing with a full aggregation that omits empty regions.

A distinct account count does not support the same arithmetic. With two lines for one account, removing the first line leaves the account present. Maintain counts at the account-region grain or recompute affected groups.

## Design the commit boundary

1. **Bootstrap consistently.** Establish a common source version for the initial aggregate and stream position. If the baseline already contains a change, applying it again inflates the report. If consumption begins after the baseline cutoff, intervening changes can be lost.
2. **Consume and validate.** Within one transaction apply the stream-derived adjustments, validate the resulting groups and record the run evidence. Abort the transaction on failure. A filter that silently excludes bad images can still consume the interval. Route rejected data to durable review or stop the transaction.
3. **Resolve uncertain completion.** If acknowledgement is lost, consult committed run evidence and the current stream state. Re-executing the normal stream consumer after a successful commit can process newer work. Replaying an exported set of old adjustments directly would double-count them.
4. **Separate external effects.** Write an outbound record with a stable identifier in the same transaction if another system must be notified. A dispatcher can retry delivery and the receiver can deduplicate the identifier. A database rollback cannot recall an external message.

## Hands-on lab — interrupt and replay

Run the [local exercise](../labs/chapter-085/lab.py) from the repository root.

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-085/lab.py
```

The lab supplies immutable, consecutively numbered change windows. A SQLite progress row stands in for each consumer’s position. The first window builds the baseline from empty state. The second applies the correction. The third is empty. Real Snowflake streams manage their own offsets and do not require these application sequence numbers.

| Window request | Expected result | Active lines | Total cents |
|---|---|---:|---:|
| 1 | applied | 4 | 4,500 |
| 2 | applied | 3 | 5,100 |
| 2 again | already applied | 3 | 5,100 |
| 3 | applied | 3 | 5,100 |

Expect seven passing tests. In the rollback test an exception occurs after changing totals but before writing progress. Check that the old totals survive and the next attempt applies the correction once. In the lost acknowledgement test both changes committed before the retry. The second call skips that window. Another test advances a separate consumer only to window 1, where it still sees 4,500 cents.

Now omit the final credit withdrawal from a fresh run.

```sh
cd labs/chapter-085
python -B -c "import lab as m; d=m.setup(); m.apply(d,'report',1); m.apply(d,'report',2,{2:m.WINDOWS[2][:2]}); print(m.state(d,'report')); d.close()"
```

West now has two lines and 400 cents. The grand total is 4,600 cents. The sequence is gapless and the transaction succeeds. Only a comparison with independent source controls reveals the missing image. A checkpoint proves how far the consumer progressed through its input, not that the input was complete.

Return with `cd ../..`. All databases are in memory and close after use. No service, persistent table or cloud task is created. The exercise assumes one writer and stable window contents. It cannot detect a changed payload under an already accepted number.

## Production operation and troubleshooting

The data owner defines which corrections may restate a close. The pipeline owner monitors progress and recovery. The platform team limits compute and grants the task owner only the source, target and execution privileges needed. Keep run logs to identifiers, counts, timing and reconciliation results. Restrict access to source images.

Monitor the age of the last reconciled source cutoff, task failures, run duration, credits per processed window and time remaining before the stream’s reported `STALE_AFTER`. Budget for detection, investigation and recovery before that boundary. A ten-minute processing target is meaningless if the source itself is an hour late. Measure both delays.

| Symptom | First check | Recovery |
|---|---|---|
| Repeated triggers with no output | Compare the trigger condition with actual consuming DML and commit status | Allow the usual transaction to consume an empty interval |
| Totals drift after a transfer | Compare both images by region, including negative amounts | Rebuild affected groups from authoritative lines and reconcile |
| Task succeeds but reports remain stale | Check consumed source, filters and downstream publication cutoff | Restore the intended route and replay from a verified boundary |
| Offset history is unavailable | Establish the last trusted cutoff and available source history | Build a replacement baseline and aligned stream, reconcile, then switch readers |

If the account dimension changes independently, a stream on invoice lines alone may never see the correction. Capture dimension changes separately, determine which posting intervals and accounts are affected, and recompute those facts before refreshing regional totals. Compare this cost with rebuilding the projection. Frequent tiny runs can cost more than batched processing when the freshness target allows a delay.

## Exercises and worked answers

1. **A line changes from 700 to 650 cents in East. What changes?** The count remains constant and the amount falls by 50 cents.
2. **Can a stream shared by two tasks guarantee that both see every correction?** No. Use independent streams or a durable shared batch with separate consumer progress.
3. **What should happen if the source shows 5,100 cents but the projection shows 4,600?** Hold publication. Compare counts and signed totals by region at the same cutoff. In the experiment, West contains one extra negative line. Rebuild from the verified source before resuming.

## Sources and validation

Consulted 2026-12-24 for Snowflake standard table streams and triggered tasks. See [stream offsets and change images](https://docs.snowflake.com/en/user-guide/streams-intro), [triggered tasks](https://docs.snowflake.com/en/user-guide/tasks-triggered), [stream condition semantics](https://docs.snowflake.com/en/sql-reference/functions/system_stream_has_data) and [MERGE behavior](https://docs.snowflake.com/en/sql-reference/sql/merge). The local transaction model uses [Python 3.13 SQLite](https://docs.python.org/3.13/library/sqlite3.html).

The [validation record](../labs/chapter-085/VALIDATION.txt) covers local replay and reconciliation limits. Snowflake SQL, scheduling, retention, concurrent execution and durable restart recovery remain untested. Independent review and publication approval are pending. Chapter 086 examines query performance and optimization.
