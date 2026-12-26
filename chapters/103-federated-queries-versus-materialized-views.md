# Chapter 103 — Federated queries versus materialized views

A customer pays $4.00 toward an invoice. The support screen immediately shows $26.00 outstanding. The finance dashboard still shows $30.00. Both calculations are correct for their respective inputs. Which amount should a collections service use before sending a reminder?

[Chapter 102](102-query-routing-and-storage-abstraction.md) selected one source for a lookup. Here the answer depends on two sources, and the design decision is when to combine them.

## Learning objectives

- Choose between joining source data at request time and serving a previously computed result.
- Prevent duplicated amounts when both inputs have multiple rows per invoice.
- Define a freshness limit using source coverage and test it during an outage.
- Compare the recurring cost of federation with the cost of refreshing a materialized result.

Allow 50 minutes. Review SQL aggregation, outer joins and publication transactions. The offline exercise uses Python 3.13.15 and SQLite 3.50.4. The production examples refer to PostgreSQL 17.

## Two ways to answer the same question

A **federated query** uses a coordinator to read across independently managed sources. The coordinator may send filters and calculations to each source, transfer selected rows and finish the join locally. Each request depends on the sources needed for its answer.

A **materialized view** stores the result of a defining query. Readers access those stored rows until a refresh publishes new ones. A service can also maintain its own versioned summary table when it needs release identifiers, validation before publication or historical results.

```text
Billing lines ──┐
                ├─ aggregate each source by invoice ── join ── answer now
Payments ───────┘                                     |
                                                       └── validate and publish
                                                                  |
                                                           dashboard reads
```

These choices can coexist. A federated query can supply the input to a materialized dashboard. The refresh job then carries the dependency on both sources. An outage may leave an earlier report available for a limited period.

| Decision | Federated read | Materialized result |
|---|---|---|
| When is the join paid for? | Each request | Each refresh |
| What determines freshness? | Visibility and coverage of each source at read time | Cutoffs of the published inputs |
| What happens during a source outage? | The complete answer may be unavailable | A verified prior release may still meet its age limit |
| Where is capacity needed? | Source systems, connections and coordinator | Refresh workers, storage and serving database |
| Which workload fits? | Selective lookups with low repetition | Repeated reads of a common calculation |

For a payment reminder, require an authoritative payment check sufficiently close to the action. If confirmation is unavailable, defer the reminder. A dashboard designed for trend analysis might permit fifteen minutes of lag. Document these decisions per use case so a dashboard fallback cannot silently become a collections decision.

## Get the grain right first

The billing source records one row per invoice line. The cash source records one row per payment receipt. The requested output has one row per tenant and invoice. Each invoice uses a single currency, USD. Assume every payment belongs to one known invoice and that the payment feed is complete through the declared cutoff.

| Tenant | Invoice | Billed cents | Paid cents | Outstanding cents |
|---|---|---:|---:|---:|
| A | 01 | 2,000 + 2,500 | 1,000 + 500 | 3,000 |
| A | 02 | 800 | 0 | 800 |
| B | 01 | 900 | 900 | 0 |

A direct join of the two lines and two receipts for A 01 produces four pairs. Each line appears twice, as does each payment. The resulting calculation is 9,000 − 3,000 = 6,000 cents, twice the correct balance. Storing this query in a materialized view would reproduce the error on every refresh.

Aggregate the two inputs independently. The lab uses SQLite parameter markers and binds the same authorized tenant twice.

```sql
WITH billed AS (
    SELECT tenant, invoice, SUM(cents) AS due
    FROM billing.lines WHERE tenant = ?
    GROUP BY tenant, invoice
), paid AS (
    SELECT tenant, invoice, SUM(cents) AS amount
    FROM cash.payments WHERE tenant = ?
    GROUP BY tenant, invoice
)
SELECT b.invoice, b.due - COALESCE(p.amount, 0) AS balance
FROM billed b LEFT JOIN paid p USING (tenant, invoice)
ORDER BY b.invoice;
```

The left join preserves invoice 02. A missing payment group can mean zero only after establishing source completeness. A failed cash query must surface as an unavailable result. Independently reconcile payment keys without matching invoices, because this billing-led query would omit them. Keep both components of the join key even when the example filters to one tenant.

## Make the time boundary explicit

A source cutoff records how far the owner has verified the feed. A refresh completion timestamp records when the computation finished. A refresh completed at 10:20 using payments complete through 09:45 already has 35 minutes of payment lag.

The lab uses integer minutes from a shared origin. Release 1 covers both inputs through minute 10. A new payment of 400 cents is visible by minute 20. The live balance for A 01 falls to 2,600 cents. Release 1 still reports 3,000 cents until publication of release 2.

The fixture requires both declared cutoffs to equal the requested release boundary. Equal labels cannot establish that two independent databases expose the same business state. In production, require a common batch identifier, verified snapshots or an explicit method for reconstructing both inputs through the agreed cutoff. If one source is ahead, taking the smaller timestamp alone does not remove newer rows from the other input.

Measure serving age from the verified cutoff. With a fifteen-minute allowance, release 1 remains eligible at minute 25 and expires at minute 26. A failed refresh must not reset that clock.

## Choose an implementation

PostgreSQL 17 can expose remote PostgreSQL tables through postgres_fdw. Eligible predicates and projections can run remotely. Some joins between tables on the same foreign server can also run there. Use EXPLAIN VERBOSE to inspect the remote SQL. Two sources on different servers may send substantial intermediate results to the coordinator. Measure actual transferred rows and bytes under representative filters.

PostgreSQL also supports native materialized views. REFRESH MATERIALIZED VIEW replaces the stored result. The CONCURRENTLY option permits reads during refresh under documented conditions, including an already populated view and a qualifying unique index on plain columns covering all rows. Only one refresh at a time can run against a particular materialized view. Concurrent refresh does not supply a shared cutoff across unrelated sources.

When the reporting owner must inspect a candidate before release, a versioned summary table can be simpler to operate. Write the candidate under a new revision, validate it, then publish the revision in the same local transaction as the final writes. Readers pin that revision. This approach consumes additional storage and requires retention rules for previous releases.

## Hands-on lab — compare both paths

From the repository root run the [integration exercise](../labs/chapter-103/lab.py).

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-103/lab.py
```

The fixture attaches two in-memory SQLite databases named billing and cash. A third database stores summary rows and publication receipts. The query crosses the attached databases inside one process. The materialized path uses ordinary tables with explicit refresh logic. No remote connector or native PostgreSQL materialized view is involved.

Expect these lines and eight passing tests.

```text
live [('01', 2600), ('02', 800)] published (1, [('01', 3000), ('02', 800)])
refreshed (2, [('01', 2600), ('02', 800)])
```

1. Inspect the equivalence test. At the original cutoff, both paths return the same ordered invoice balances. The separate tenant test confirms that B 01 has a valid zero balance.
2. Trace the fanout test. Its intentionally incorrect join returns 6,000 cents. Compare its input grain with the grouped query.
3. Follow the interrupted refresh. The worker inserts release 2 rows and fails before recording publication. The transaction rolls back. A new read still selects release 1 and the corrected retry publishes release 2.
4. Inspect the outage test. Detaching the synthetic cash database causes the live query to fail. The local release remains readable at minute 20. The expiry test confirms the boundary after which it must be withheld.
5. Compare the skew and control tests. One rejects incompatible source cutoffs. The other receives aligned labels but discovers that the underlying balances are wrong.

The harness closes the connections after each test. The in-memory databases disappear with their connections. It creates no persistent tables, scheduled refreshes or network listeners.

## Calculate the workload crossover

Assume a federated request costs 12 work units, a summary lookup costs one unit and a complete hourly refresh costs 2,200 units. These are illustrative units over one hour, including one refresh.

```text
Federated work    = 12 × requests
Materialized work = 2,200 + requests
Equal work        = 2,200 / (12 − 1) = 200 requests
```

At 500 requests the two paths cost 6,000 and 2,700 units respectively. But one hourly refresh cannot support a fifteen-minute freshness requirement throughout the hour. Four refreshes raise the crossover to 800 requests. Even that cadence leaves no allowance for source lag, execution time or retries. Measure those delays and budget a shorter interval where necessary. If incremental refresh is available, include correction handling, backfills and periodic full reconciliation in its cost.

## Production safeguards and troubleshooting

Grant the federation identity only the approved source columns and tenant scope. A materialized result creates another copy of the data. Apply serving permissions, retention, revocation and auditing to that copy independently. Restrict refresh workers separately from dashboard readers. Keep raw identifiers out of routine telemetry.

Track source cutoff skew, age of the last verified release, refresh failures, rows transferred, remote query time and latency by serving path. A switch from a failed summary to live federation can suddenly move the full dashboard workload to operational databases. Limit concurrent fallback requests and test the receiving capacity before enabling it.

| Symptom | First evidence | Response |
|---|---|---|
| Balances grow with receipt count | Join cardinality before aggregation | Group each source at the intended grain |
| Recent refresh contains old payments | Payment cutoff and publication time | Hold the release if it exceeds the freshness contract |
| Remote scans dominate latency | Remote SQL and transferred rows | Push eligible filters or precompute source summaries |
| A failed refresh leaves no report | Transaction boundary and prior release state | Restore the last verified revision if still eligible |
| Live and stored paths disagree | Tenant, cutoff, input versions and rules | Reconcile the same input pair before declaring a defect |

## Exercises and worked answers

1. **Can an absent payment group establish that an invoice is unpaid?** Only when the source is complete for the selected population and period. Missing coverage is an unknown state.
2. **At minute 26 the cash source fails and only release 1 exists. What should the dashboard do?** Withhold the expired result under this contract and report the availability problem.
3. **Which design supports a reproducible close?** Preserve an approved result and its source versions. Federation can reproduce it only while both historical inputs and the calculation remain available.

## Sources and validation

Consulted 2026-12-26. See PostgreSQL 17 [foreign data access](https://www.postgresql.org/docs/17/postgres-fdw.html), [materialized views](https://www.postgresql.org/docs/17/rules-materializedviews.html) and [refresh requirements](https://www.postgresql.org/docs/17/sql-refreshmaterializedview.html), plus [SQLite attached databases](https://www.sqlite.org/lang_attach.html) and [Python 3.13 transaction handling](https://docs.python.org/3.13/library/sqlite3.html).

The [validation record](../labs/chapter-103/VALIDATION.txt) covers the local relational exercise. Distributed consistency, network latency, native PostgreSQL refresh behavior, production permissions and independent review remain unverified. Publication approval is pending. Chapter 104 examines recent and historical data retrieval.
