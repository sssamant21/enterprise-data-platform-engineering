# Chapter 105 — Pagination, sorting and deduplication

**Draft · 50 minutes including the lab**  
[Previous chapter](104-recent-and-historical-data-retrieval.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A reconciliation analyst downloads two pages of transactions. Every row on each page looks valid. The total is still wrong by 200 cents. How could a refund appear twice when both source systems enforce unique event IDs?

## Learning objectives

After this chapter you should be able to define identity across sources, design a stable order for ties, implement a resumable range query and distinguish repeatable reads across pages from exactly-once processing at a destination.

You need familiarity with SQL ordering, composite indexes, transactions and the recent and historical retrieval patterns in Chapter 104. The lab uses Python and an in-memory database.

## Define the result before splitting it

A **release** is a named, frozen collection of records. A **page** is a consecutive slice of an ordered result. A **cursor** records where to resume. For a fixed release, scope and filter, concatenating all pages in order must yield precisely the same sequence as one complete query. Compare the sequences directly. Equal totals can hide an omission and a duplicate of equal value.

Three decisions determine whether this contract holds.

1. **Identity.** Decide which observations describe one business event. A payment and its reversal have separate IDs. Two replicas of the payment share an ID. If systems allocate unrelated IDs independently, qualify them by origin or use an authoritative mapping.
2. **Order.** Give every surviving row a unique position. Within a tenant and release, sort by UTC minute and then event ID. Both are non-null. Fix the text comparison rules across requests and keep the original time precision when constructing cursors.
3. **Visibility.** Specify which changes the reader can see. A stable order alone cannot prevent a correction from moving a previously returned event ahead of the cursor. Pin the release at the first request.

### Worked example — overlapping feeds

Two regional feeds overlap during a handoff. Integers denote minutes since a common UTC origin. Amounts are signed USD cents. Within a tenant the producer guarantees a shared event namespace. Query tenant A over the half-open interval [28, 32) in release 7.

| Tenant | Event | Minute | Cents | Observed in |
|---|---|---:|---:|---|
| A | p1 | 28 | 2000 | EAST |
| A | p2 | 29 | -200 | EAST and WEST |
| A | p3 | 29 | 300 | WEST |
| A | p4 | 31 | 400 | WEST |
| B | p2 | 29 | 900 | EAST |

Adding all five observations for A yields 2300 cents. Counting the refund once gives **2500 cents across four events**. Tenant B keeps its own p2. Deduplicating by event ID alone could discard that payment.

[SQLite's compound SELECT rules](https://sqlite.org/lang_select.html) explain why UNION ALL preserves duplicates and UNION compares projected rows. Including the feed name makes the two copies different under UNION. Projecting away the ID can collapse two legitimate purchases with identical timestamps and amounts. Neither operation establishes which payload is authoritative when copies disagree.

## Publish once, then page

The publisher stages the feeds together. For each (release, tenant, event) it accepts the first observation, ignores exact repeats and rejects conflicting minutes or amounts. Validate before filtering by time so an inconsistent timestamp cannot hide a conflict outside the requested window. The release marker and rows commit together. If publication fails, readers can continue using the previous complete release.

In a large deployment, partition staging by identity, record source watermarks and reconcile raw counts against accepted events, repeats and exceptions. Expose a manifest only after every required partition succeeds. A frozen release can still be incomplete if a source was late. Report its coverage separately.

### Seek from the last delivered row

For a page size of two, read up to three rows. Return p1 and p2. Seeing p3 proves another page exists. Save **(29, p2)** as the boundary. The next request runs the following query with parameters 7, A, 28, 32, 29, p2 and 3.

```sql
SELECT minute, event, cents
FROM events
WHERE rev = ? AND tenant = ? AND minute >= ? AND minute < ?
  AND (minute, event) > (?, ?)
ORDER BY minute, event
LIMIT ?;
```

[SQLite row comparisons](https://sqlite.org/rowvalue.html) compare components left to right. At minute 29, p3 sorts after p2. A strict comparison on minute alone would lose p3. Saving the extra row as the boundary would also lose it. Page two returns p3 and p4 with no continuation.

The first request omits the cursor predicate. Each later request excludes exactly the prefix already delivered because the sort key is unique and the result is fixed. Every nonterminal page advances the boundary. This argument also holds if the client changes page size within the allowed range. For descending time and ascending ID, expand the condition to `minute < ? OR (minute = ? AND event > ?)` in parentheses and match the ordering.

### Choose a retrieval strategy

| Requirement | Approach | Trade-off |
|---|---|---|
| Jump to a numbered page in a small fixed report | Ordered LIMIT and OFFSET | Deep offsets can require computing many skipped rows. |
| Traverse a large report sequentially | Indexed keyset query | Arbitrary page jumps require saved boundaries or another index. |
| Browse a live feed | Seek against current state | Late arrivals behind the cursor need a refresh or reconciliation pass. |
| Export a whole release repeatedly | Publish a checked file with a manifest | Storage and publication latency increase. |

[PostgreSQL 17 documents the cost of skipped rows](https://www.postgresql.org/docs/17/queries-limit.html). A new row inserted before an offset can also shift a previous row onto the next page. For Elasticsearch 8.19, consult its [point-in-time and search_after guidance](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/paginate-search-results.html). Keep the complete returned sort values and latest point-in-time ID. The lab uses a materialized release and does not exercise a search cluster.

## Hands-on lab — split a tie

From the repository root use CPython 3.13.15 with SQLite 3.50.4, the tested combination. The [lab](../labs/chapter-105/lab.py) uses only the standard library. No network, service or persistent database is required.

```console
python -B -c "import sys,sqlite3; print(sys.version,sqlite3.sqlite_version)"
python -B labs/chapter-105/lab.py
```

Expect the two pages below followed by eight passing tests.

```text
[(28, 'p1', 2000), (29, 'p2', -200)] (29, 'p2')
[(29, 'p3', 300), (31, 'p4', 400)] None
```

Read test_all_sizes. Its oracle is a hand-written sequence independent of the query. It checks termination and exact equality for every allowed size from 1 through 100. Then inspect test_new_release. Release 8 adds an earlier event while a release 7 reader is between pages.

In a terminal opened in `labs/chapter-105`, reverse feed order and switch from one row to three between calls.

```console
python -B -c "import lab as m; d=m.setup(); m.publish(d,7,m.WEST+m.EAST); q=m.Query('A',7); a,t=m.page(d,q,1); b,t=m.page(d,q,3,t); print(a+b,t); d.close()"
```

Expect p1, p2, p3 and p4 in order and a final None. Connections close on completion and their in-memory databases disappear. The -B runtime commands avoid writing bytecode caches.

## Operating the service

- **Access.** The lab trusts in-process objects. In an API, issue an opaque random handle to server-side state containing the caller scope, filters, order version, release, last key and expiry. Reauthorize each request, reject mismatches and avoid logging handles. [Google AIP-158](https://google.aip.dev/158) describes opaque page tokens and authorization.
- **Availability.** Retain releases through the supported export window. If the release expires, return an explicit restart result. Silently switching to current data breaks reconciliation. Replicate cursor state if failover must preserve downloads.
- **Delivery.** A lost response invites a retry. The same cursor and page size reproduce the page. Have the consumer commit rows and its checkpoint atomically or make writes idempotent by export and event identity. Advance the checkpoint only after durable acceptance.
- **Capacity.** The timeline index starts with release and tenant, followed by minute and event. Compare query plans, rows examined per returned row and tail latency at shallow and deep boundaries. Cap response bytes as well as rows. Balance index maintenance and retained release storage against repeated sorting costs.
- **Ownership.** The feed owner resolves conflicts. The export team monitors release age, rejected publications, cursor expiry and reconciliation failures. Keep the last good release visible with its timestamp while investigating a failed refresh.

## Troubleshooting

| Symptom | Check | Corrective action |
|---|---|---|
| Missing rows at a busy timestamp | Compare the saved boundary with the final delivered row | Preserve both components and exclude only the delivered prefix. |
| Short pages followed by repeated refunds | Inspect whether deduplication occurs per page | Resolve identities across the release before slicing. |
| Retry produces different rows | Compare release and sort versions | Pin both and restart explicitly if unavailable. |
| Publication fails after a correction | Compare the conflicting payloads with the producer contract | Obtain an authoritative correction and republish a complete revision. |

## Exercises and worked answers

1. A page contains exactly the requested two rows. Is there another page? **Answer.** The count alone is inconclusive. In the lab the third row proves continuation. On page two only two rows are fetched, proving exhaustion.
2. A consumer writes p3 and crashes before saving the checkpoint. What happens on retry? **Answer.** It receives p3 again. A uniqueness constraint on export, tenant and event can prevent a second insertion. Verify that the existing payload agrees before acknowledging it.
3. Can a reader resume release 7 on release 8 to include p0? **Answer.** The old boundary excludes p0. Start a new traversal of release 8 or consume a separately defined change stream.

**Knowledge check.** Why keep two indexes? The identity key enforces one event per tenant and release. The timeline index supports chronological traversal. A chronological key alone could admit conflicting copies at different minutes.

## Validation and references

[Execution evidence](../labs/chapter-105/VALIDATION.txt) covers local SQLite behavior. Immutability is a publisher convention in this example. Database permissions, concurrent writers, token handling, failover and scale require separate validation. Independent review and publication approval remain pending.

Primary sources linked above were consulted on 2026-12-26. PostgreSQL 17 and Elasticsearch 8.19 are comparison targets. SQLite behavior was exercised with 3.50.4. AIP-158 is API design guidance.

Next — Chapter 106, Cross-store joins and aggregation.
