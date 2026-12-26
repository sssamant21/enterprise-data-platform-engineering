# Chapter 104 — Recent and historical data retrieval

A support agent asks for four days of account activity while the archive team moves two of those days into historical storage. Both stores return valid rows. Adding their results produces six entries and $26.00. The approved ledger contains four entries and $25.00.

The error is in the read plan. During a migration, two stores can hold the same event. A reader needs a rule for which copy owns each part of the answer.

## Learning objectives

- Split a request into disjoint recent and historical intervals.
- Use a verified coverage boundary to move reads between stores without changing the answer.
- Distinguish a verified empty interval from a coverage gap or pending restore.
- Test every interval in a small release against an independent list of expected events.

Allow 45 minutes. Review the source cutoffs in [Chapter 103](103-federated-queries-versus-materialized-views.md). The hands-on lab uses Python 3.13.15 and SQLite 3.50.4.

## Start with the time contract

A query asks for one authorized tenant’s events in an interval of **event time**. An event belongs to the day on which it took effect. Its ingestion date determines when the platform learned about it. Its storage location can change again during archival. Treating those clocks as interchangeable can hide a late posting.

For this exercise, days are integer UTC offsets from a fixed origin. The interval [28, 32) includes days 28 through 31. The upper bound is exclusive. A production interface should specify the timezone and precision of its boundaries. For a local business day, convert successive local midnights to UTC separately before planning the read.

A **release** identifies a reconciled population. A **coverage boundary** records how far a particular store can answer for that population. A **split** assigns responsibility to one store on each side of a chosen instant. A release can remain unchanged while the split moves.

| Release R7 property | Value | Meaning |
|---|---|---|
| Verified event interval | [20, 35) | Requests outside this interval need additional evidence |
| Historical coverage | [20, 31) | The archive includes day 30 |
| Recent coverage | [29, 35) | The operational store still includes day 29 |
| Selected split | 30 | History answers before day 30, recent storage from day 30 onward |

The overlap is intentional. It gives operators time to validate a copy before shifting traffic. The same boundary convention is used by PostgreSQL range partitions, which include their lower bound and exclude their upper bound. Across independent systems, the application must coordinate the assignments.

## Plan a spanning request

```text
Authorized tenant + requested interval + pinned release
                         |
                  coverage checks
                         |
                split at boundary B
                 /               \
      history [L, min(H,B))   recent [max(L,B), H)
                 \               /
              validate identities and order
                         |
                complete response
```

For request [L, H), skip any subinterval whose lower bound is greater than or equal to its upper bound. If the request ends at the split, history answers it alone. If it begins at the split, the recent store answers it alone. If it crosses the split, each instant belongs to exactly one subquery.

For continuous coverage, the recent start must be less than or equal to the split, and the split must be less than or equal to the historical end. With the R7 bounds, integer splits 29, 30 and 31 all work. If history ends at 29 and recent data begins at 30, no split can supply day 29. Preserve the gap as an explicit service condition.

These checks assume that both stores represent the same release wherever they overlap. Before changing the split, compare identities and values in the overlap. A high maximum timestamp does not establish completeness. If a late credit changes a sealed day, publish a revised release or a verified correction layer and invalidate the affected coverage claims.

## Work through the ledger

All amounts are signed USD cents. Each event identifier is unique within one tenant and release.

| Day | Tenant | Event | Cents | Physical copies | Selected source |
|---:|---|---|---:|---|---|
| 28 | A | p1 | 2,000 | History | History |
| 29 | A | p2 | −200 | History and recent | History |
| 30 | A | p3 | 300 | History and recent | Recent |
| 31 | A | p4 | 400 | Recent | Recent |
| 30 | B | p3 | 900 | History and recent | Excluded for A |

Reading the full requested interval from both stores yields 2,100 cents from history and 500 from recent. The duplicated credit and charge add a net 100 cents. With split 30, history returns 1,800 and recent returns 700. The complete answer is 2,500 cents.

A total alone is a weak test. If the duplicated credit were −300, the duplicates would cancel financially while the event count remained wrong. Verify membership, multiplicity and values. Including the tenant in every predicate also prevents B’s p3 from being mistaken for A’s p3.

## Hands-on lab — move the boundary

Run the [retrieval exercise](../labs/chapter-104/lab.py) from the repository root.

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-104/lab.py
```

The fixture stores two overlapping copies in separate SQLite tables. The query uses the composite key order of revision, tenant, day and event. Equality predicates constrain revision and tenant before the day range. The event identifier provides a stable order for ties. Table names come from the internal plan and request values use bound parameters.

Expect eight passing tests. The demonstration prints a plan, four rows and their sum.

```text
[('history', 28, 30), ('recent', 30, 32)]
[(28, 'p1', 2000), (29, 'p2', -200), (30, 'p3', 300), (31, 'p4', 400)]
2500
```

The script prints these three components on one line. Now move the split to 31 without changing the source records.

```sh
cd labs/chapter-104
python -B -c "import lab as m; d=m.setup(); print(m.retrieve(d,'A',28,32,m.replace(m.R7,split=31))); d.close()"
```

The historical read expands to [28, 31) and the recent read shrinks to [31, 32). Event p3 moves to the historical response. All four returned rows remain identical.

1. **Check every interval.** The fixture covers 15 days and therefore 15 × 16 / 2 = 120 nonempty integer intervals. The test compares every interval at all three valid splits with a direct filter over the original event list. That is 360 comparisons inside one test.
2. **Simulate an archive delay.** The restore test marks history unavailable. A spanning query fails explicitly. A request starting at day 30 still succeeds because it needs only the recent store. The original spanning request succeeds after readiness returns.
3. **Check empty results.** Days [32, 35) contain no tenant A events and lie inside verified coverage. Extending the end to 36 raises a coverage error. These outcomes require different caller behavior.
4. **Detect a misplaced copy.** The duplicate test adds p1 under a later day. The two selected ranges no longer overlap, but the logical event appears twice. The reader rejects the inconsistent result.

Return with `cd ../..`. The harness closes the in-memory database after each test. It creates no remote resources or persistent datasets. The fixture trusts its declared coverage and tenant input. It does not authenticate a caller or independently establish source completeness.

## Choose a production serving path

Use direct range reads when the historical data is online and the requested interval is bounded. For a large investigation, an asynchronous export can pin the release, track progress and deliver one verified artifact. A frequently repeated aggregate may justify a materialized report with a documented cutoff.

Some storage classes require restoration before access. Amazon S3 Glacier Flexible Retrieval and Deep Archive provide temporary access to restored copies. A reader that needs such an object should return a pending operation reference under an asynchronous contract or an explicit unavailability outcome. Do not return the recent portion as a complete financial report.

Suppose a 90-day request needs 75 historical days and 15 recent days. At 20 MiB per historical day, the historical scan is 1,500 MiB. At 100 MiB/s sustained throughput, transferring that portion alone takes about 15 seconds. A two-second interactive deadline is infeasible for this plan. Consider a narrower projection, a precomputed summary or a background export. Include restore delays, request charges, decompression and output transfer in the production estimate.

### Shift traffic without losing coverage

1. The archive publisher copies the next interval while recent storage still serves it. Record the exact release, schema and object versions.
2. The data owner compares both sources across the overlap. Include late arrivals, negative amounts, equal timestamps and known empty windows.
3. The routing service publishes a new version of the coverage map. A request pins the release and map version together. In-flight readers keep the old map until they finish.
4. Compare results and latency across a small cohort. If mismatches appear, restore the earlier routing map only while its sources remain verified and available.
5. Keep source retirement separate from routing. Preserve the old read path for outstanding requests and apply the authorized retention process independently.

Restrict direct access to both stores. Resolve tenant scope from trusted identity context and enforce it at each adapter. Recheck authorization before delivering a delayed export. Keep raw invoice identifiers out of shared telemetry. Track the fraction of requests crossing the split, bytes read per tier, coverage failures, pending restore age and p95 latency by interval size.

## Troubleshooting

| Symptom | Evidence to inspect | Response |
|---|---|---|
| Extra row on the handoff day | Predicates on both sides of the split | Use one exclusive upper bound and one inclusive lower bound |
| Historical day disappears after migration | Verified archive end and earliest recent day | Hold the new map and restore proven coverage |
| Same event appears on different days | Late corrections and release revisions | Reconcile the event identity before serving a combined result |
| Recent reads wait for an archive restore | Empty subplans and dependency checks | Skip the historical adapter for a recent-only interval |
| Old and new plans disagree only for one tenant | Tenant-scoped inventory and filter values | Isolate the affected release and compare exact records |

## Exercises and worked answers

1. **Which tiers serve [25, 30) with split 30?** History alone. The end is exclusive.
2. **Can the split move to day 32 under R7?** No. The archive is verified only up to day 31 exclusive. Day 31 would have no assigned source with proven coverage.
3. **Why keep a release identifier when the split changes?** It lets a reader distinguish a physical migration from a revision to the underlying facts. A migration should preserve the result for every supported interval.

## Sources and validation

Consulted 2026-12-26. See [PostgreSQL 17 range partitioning](https://www.postgresql.org/docs/17/ddl-partitioning.html), [Amazon S3 archive restoration](https://docs.aws.amazon.com/AmazonS3/latest/userguide/restoring-objects.html), [SQLite multi-column indexes](https://www.sqlite.org/queryplanner.html) and [Python 3.13 SQLite parameter binding](https://docs.python.org/3.13/library/sqlite3.html).

The [validation record](../labs/chapter-104/VALIDATION.txt) covers local interval routing and the boundary move. Live archive restoration, concurrent cutovers, distributed storage, access enforcement and independent technical review remain unverified. Publication approval is pending. Chapter 105 extends this contract to pagination, sorting and deduplication.
