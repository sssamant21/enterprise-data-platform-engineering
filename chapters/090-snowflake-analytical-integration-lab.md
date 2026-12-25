# Chapter 090 — Snowflake analytical integration lab

A finance team has two versions of the same report. Both contain four lines worth $46.00. One version shifts a dollar from West to East. Your job is to keep that version out of the dashboard, prove that a failed publication leaves the previous report available and release the corrected figures once.

## Learning objectives

- Integrate synthetic landing tables, regional controls and a published analytical view.
- Distinguish a successful SQL statement from an accepted release.
- Exercise rejection, rollback and retry on identical SQL inputs.
- Identify the evidence a local test leaves for a live Snowflake trial.

Allow 60 minutes. Review [Chapter 089](089-retention-recovery-and-cost.md) and SQL grouping and transactions. The offline path uses Python 3.13.15 and SQLite 3.50.4. The Snowflake path needs an approved disposable worksheet session with an existing warehouse and scratch schema.

## Architecture and contract

The unit of publication is a full snapshot. A line identifier is unique within its batch and can recur in the next snapshot. Each amount is signed USD cents. Region is already resolved at posting. An independently supplied control lists each expected region, its line count and its net cents. The exercise assumes nonempty snapshots, immutable inputs, increasing positive batch numbers and a single publisher.

```text
ch090_lines → ch090_totals ─┬── compare with ch090_controls → ch090_issues
                            │                                     |
                            └── eligible batch if no issues ←─────┘
                                          |
                                   ch090_releases
                                          |
                        latest accepted batch → ch090_current
```

The loader can stage future versions while reports continue to read the last accepted one. A release row identifies the approved snapshot. The current view selects totals for the largest released batch number. This avoids copying the reporting table at each cutover, but it depends on stable historical inputs. Changing a released line would change the displayed result without another approval. For mutable landing areas, persist an immutable candidate before exposing it.

We use direct INSERT statements to make every input inspectable and reproducible. A file-based pipeline would first verify a producer manifest and load the same columns from a stage. A very large, frequently changing source might favor incremental processing. Full snapshots make recovery and comparison simpler at the cost of repeated storage and aggregation.

## Work out the expected results

The opening snapshot has one line per region. Finance approves a 300-cent increase in East and a 200-cent decrease in West. Batch 2 instead applies +400 and −300. Batch 3 carries the approved values.

| Batch | East cents | West cents | Total cents | Expected action |
|---|---:|---:|---:|---|
| 1 | 2,000 | 2,500 | 4,500 | Publish baseline |
| 2 | 2,400 | 2,200 | 4,600 | Hold both regional mismatches |
| 3 | 2,300 | 2,300 | 4,600 | Rehearse rollback, then publish |

A full outer join preserves regions present on only one side. The comparison uses IS DISTINCT FROM so a missing count or amount becomes a visible discrepancy. Separate grouping checks detect duplicate line identifiers and duplicate regional controls. Snowflake standard tables do not enforce primary key or unique constraints, so the script checks multiplicity explicitly.

The publication statement selects a single distinct batch identifier from the candidate totals only when it exceeds the prior release and has no issue rows. A rejected candidate inserts zero rows. A retry of an accepted batch also inserts zero rows. Inspect both the issue view and the release history to distinguish those outcomes. A candidate missing from both inputs has no totals and cannot be selected. Track expected arrivals separately to alert on missing deliveries.

## Run the local lab

Keep [lab.sql](../labs/chapter-090/lab.sql) and [lab.py](../labs/chapter-090/lab.py) together. From the repository root run the following commands.

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-090/lab.py
```

The harness reads the companion SQL, runs it in a fresh in-memory database and prints seven query results. It then runs seven tests against fresh fixtures. The SQL uses a common subset of SQLite and Snowflake syntax. SQLite checks the relational logic. The live trial below is needed to verify Snowflake compilation, execution and session behavior.

| Result | What to inspect | Expected observation |
|---:|---|---|
| 1 | Baseline report | Batch 1, East 2,000 and West 2,500 |
| 2 | Exceptions | Two control issues for batch 2 |
| 3 | Report after rejection | Batch 1 remains visible |
| 4 | Report inside the trial transaction | Batch 3, two lines and 2,300 cents per region |
| 5 | Report after rollback | Batch 1 again |
| 6 | Report after final publication | Batch 3 again |
| 7 | Accepted identifiers | 1 and 3, each once |

Look for seven passing tests and `OK`. The retry test repeats the publication attempts within the same database. The duplicate-line test changes an identifier without disturbing the regional amounts. Two further tests introduce a region on only one side. These checks cover errors that a grand total alone misses.

The cancellation point in this exercise is an explicit ROLLBACK. The publishing session can see its own uncommitted change in result 4. Result 5 proves that the change was reversed. A single connection cannot establish what concurrent readers observed. The harness closes all databases when it exits.

## Run the Snowflake integration trial

Use a fresh, isolated session with a dedicated training role, an empty scratch schema and an existing small warehouse within the approved compute budget. The script creates three temporary tables and three temporary views. Use a schema where the role can create these objects and where no names beginning with CH090_ are already in use. Temporary objects can hide similarly named persistent objects within a session.

1. Confirm the active context in the worksheet. Record the service version and confirm that AUTOCOMMIT is true before starting. Use a new session with the expected settings if the context is unsuitable.

```sql
SELECT CURRENT_VERSION(), CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
```

2. Open the linked SQL file. Execute its statements in order in the same session, stopping on any error. The setup creates the objects before opening the data transaction. Snowflake DDL can commit an active transaction, so keep schema changes outside the rollback drill.
3. After the baseline and rejection, compare results 1–3 with the table. Stop if either regional exception is absent. Check the batch identifiers as well as the money columns.
4. Run the rollback block together, including the SELECT before ROLLBACK and the SELECT after it. Confirm the transition from 3 back to 1. Then execute the final release block and verify the two ledger rows.
5. For a retry check, repeat only the final block beginning at the comment `-- attempt 3`. Expect zero additional release rows and the same two identifiers. Record query IDs, result sets, elapsed times and any errors. Do not rerun setup in the same session.

If a statement fails inside an open transaction, roll back that transaction before ending the isolated session. End the session after collecting the evidence so its temporary objects expire. Closing a worksheet tab alone may leave a session active. No permanent tables, scheduled tasks, grants or shares are required. Compute used by the live trial can incur charges.

## Move from exercise to production

The single-session objects deliberately disappear at cleanup. Production reporting needs durable versioned inputs and a release ledger, a restricted writer and a reader-facing view. Keep the controls under a separate owner. Bind every release to its source cutoff, transformation version and approval evidence. Restrict the issue view to operators and expose only approved columns to report readers.

Serialize release attempts. Two concurrent writers could both observe the same previous maximum. The single-writer retry test cannot rule out that race. If a response is lost, read the durable release record before scheduling another attempt. A rollback can undo an open transaction. After commit, issue a reviewed replacement batch with a higher identifier and reconcile affected downstream reports.

Record time since the last accepted cutoff, number of expected and received regions, rejected batches and query cost. For a large history inspect the query profile to verify that a single release does not repeatedly scan unrelated snapshots. Compare persisted regional summaries with computing totals on demand. Include refresh cost and control freshness in that decision.

| Symptom | Investigate | Recovery |
|---|---|---|
| No inserted row and no issues | Candidate availability and current maximum | Distinguish an absent input from a retry or older batch |
| Batch 2 passes | Controls sourced from the same faulty transformation | Hold the candidate and obtain independent regional figures |
| Rollback leaves batch 3 visible | Statement order, transaction boundaries and session identity | Repeat from a clean session with no intervening DDL |
| Historical report changes unexpectedly | Mutations to released inputs or dimension mappings | Restore verified inputs into a new candidate and reconcile before cutover |

## Exercises and worked answers

1. **Would a unique line with zero cents in an unexpected region matter?** Yes. It changes the population, and the full outer join flags its missing control.
2. **What if both the source and controls omit North?** The comparison cannot discover a shared omission. Require an independent inventory of expected regions and check it before publication.
3. **Can a report pass every check with the wrong client assignment?** Yes. Swapping equal-value lines inside a region can preserve every control. Compare client-level membership when the report contract depends on it.

## Sources and validation

Snowflake documentation consulted 2026-12-25. See [temporary tables](https://docs.snowflake.com/en/sql-reference/sql/create-table), [temporary views](https://docs.snowflake.com/en/sql-reference/sql/create-view), [transaction boundaries](https://docs.snowflake.com/en/sql-reference/transactions), [session scope and naming](https://docs.snowflake.com/en/user-guide/tables-temp-transient), [null-safe comparison](https://docs.snowflake.com/en/sql-reference/functions/is-distinct-from) and [constraint enforcement](https://docs.snowflake.com/en/sql-reference/constraints-overview).

The [validation record](../labs/chapter-090/VALIDATION.txt) documents the local results. The installed Snowflake CLI failed during startup, so live execution, role checks, cleanup and metering remain unverified. Independent review and publication approval are pending. Chapter 091 turns to object storage fundamentals.
