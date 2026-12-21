# Chapter 065 — Filters, sorting and aggregations

A buyer selects North and sees two offers, a heading that says “3 offers, 6 units” and a filter panel that still lists South. All three displays can be correct. The API must specify which records each number describes.

## Learning objectives

Allow 40 minutes. Review [field mappings](062-mappings-analyzers-and-keywords.md) and [relevance](064-full-text-search-and-relevance.md). You will specify the population behind a facet, paginate through tied prices, and explain why a deterministic order can still produce inconsistent pages when inventory changes.

## Define the populations first

A **filter** decides eligibility. A **sort** defines the order of eligible records. An **aggregation** summarizes a population, often by grouping records into buckets. A facet is a user-facing set of choices and counts derived from those buckets.

The service starts with a trusted tenant identity, in-stock offers and a price interval. Each row represents one offer in one warehouse zone. An offer can supply several units. All prices use integer USD cents. This example has a single zone selector and a page size of two.

| Response element | Population | Operation |
|---|---|---|
| Zone choices | Authorized, in-stock offers within the price interval | Group by zone and count offers |
| Heading | Same conditions plus the chosen zone | Count offers and sum available units |
| Page | Chosen-zone offers after the cursor | Order by price and ID, take two |

The zone facet deliberately omits its own selection. It answers “What would I see if I switched zones?” Applying the zone everywhere would hide alternatives. Removing tenant scope anywhere could expose another customer’s locations. Treat authorization as a mandatory condition on every branch, including suggestions, cached summaries and exports.

With more selectors, specify the rule for each one. For example, a zone facet may retain the selected brand while a brand facet retains the selected zone. A single aggregation over the broadest population cannot answer both questions. For multiple selections within a field, decide whether counts describe a replacement choice or the result of adding one more choice. Overlapping categories make those numbers different.

## Work through one response

Tenant A asks for at least $10 and less than $15. The stock rule requires a positive quantity.

| Offer ID | Tenant | Zone | Price in cents | Units | Base eligibility for A |
|---|---|---|---:|---:|---|
| 1 | A | North | 1000 | 2 | Yes |
| 2 | A | North | 1200 | 3 | Yes |
| 3 | A | North | 1200 | 1 | Yes |
| 4 | A | South | 1100 | 4 | Yes |
| 5 | A | South | 1500 | 8 | Upper bound excluded |
| 6 | A | West | 1050 | 0 | Out of stock |
| 7 | B | East | 1000 | 7 | Different tenant |
| 8 | A | South | 999 | 5 | Below lower bound |

The base population contains four offers. North contributes three and South one. Selecting North yields 2 + 3 + 1 = 6 units. The first page contains offers 1 and 2, which together supply only five units. Computing the heading from those visible rows would undercount inventory.

The facet counts sum to four because each eligible offer belongs to exactly one zone. If an offer can carry multiple tags, it can enter multiple tag buckets. A sum across those buckets can exceed the number of matching offers. Define how missing values are represented before using bucket totals for reconciliation.

## Continue through equal prices

The first page ends at price 1200 and ID 2. A cursor containing price alone loses offer 3 if the next query requires a strictly higher price. Including equal prices without an ID condition can repeat offer 2. Use the complete ordering tuple.

```sql
SELECT cents, id FROM eligible
WHERE zone = :zone AND (cents, id) > (:price, :key)
ORDER BY cents, id LIMIT 2;
```

Here eligible is the common table expression in the lab. SQLite compares the two values from left to right. Offer 3 qualifies because its price ties and its ID is greater. For descending price with ascending ID, use a lower price or an equal price with a greater ID. Reversing the entire tuple comparison would reverse both directions. Define a missing-price policy explicitly if the schema permits nulls.

A stable ID resolves ties within one snapshot. If offer 3 falls to 1100 between requests, it moves behind the first page’s cursor and a fresh read can miss it. Conversely, a price increase can bring an already displayed offer back into view. Choose between live browsing with documented drift and a snapshot-bound traversal for reconciliation. Record the filter set, sort version, tenant and snapshot identity with the continuation state. Reject reuse under a different scope.

## Map the contract to a search engine

In Elasticsearch 8.19 a query-level filter can restrict both hits and aggregations. For this single-selector design, keep tenant, availability and price in the query. Compute the zone buckets on that population. Use a filtered aggregation for the selected zone’s unit sum and apply the zone as a post_filter to narrow hits. The post_filter leaves aggregation scope intact. For several independent facets, give each aggregation its own explicit filter context.

For deep traversal, search_after carries the last hit’s sort values. Pair it with a point in time when a consistent view is required. Preserve the returned sort tuple, including any engine-supplied tie-breaker, and the latest point-in-time ID. Bound the lifetime and close the view promptly. If it expires, restart a consistency-sensitive export from a fresh view.

A distributed terms aggregation can omit buckets or return approximate counts because shards supply a limited set of candidates. Inspect the reported error and omitted-document information. Increasing shard candidate counts costs memory and network traffic. When every zone must be reconciled, use explicit buckets for a small known zone list or enumerate all keys against a consistent view. Do not infer a global zero from absence in a top-bucket response.

## Hands-on lab — browse and reconcile

Run `python labs/chapter-065/lab.py` from the repository root. The [lab](../labs/chapter-065/lab.py) uses Python 3.13.15, SQLite 3.50.4 and a writable local temporary directory with WAL support. Two connections share a disposable file. The test runner closes both connections and removes the directory.

Expect six passing tests. Inspect the shared eligibility expression and the three statements inside browse. A single read transaction keeps the facet, heading and page consistent within one call. The optional cursor clause comes from fixed SQL, and the values are bound parameters. Each new call starts a fresh transaction.

1. Verify the first page and heading for North. Continue after (1200, 2). Only (1200, 3) remains, and both summaries stay the same.
2. Select West. Its page is empty and the heading returns zero offers and zero units. North and South remain available as alternatives. The sum uses COALESCE because an empty SQL sum would otherwise return null.
3. Follow the two-connection test. A reader establishes a snapshot, then a writer sets offer 3’s stock to zero and commits. The original reader still sees one unit for offer 3. After releasing the snapshot, a new North request sees two offers and five units.

The snapshot experiment isolates visibility within a transaction. The lab implements live browsing across requests. A long-lived production export needs an explicit snapshot lifecycle.

## Production operation and troubleshooting

The search owner should allowlist supported sort fields, cap page size and bucket cardinality, and measure aggregation latency separately from hit retrieval. A small page can still require grouping millions of eligible records. Repeated low-cardinality summaries may justify precomputation if the business accepts the freshness delay. Include authorization scope, filter semantics and data version in cache keys.

| Symptom | Investigation and response |
|---|---|
| Heading shrinks on page two | Check whether the cursor predicate reached the summary query. Restrict it to the page. |
| Equal-price rows disappear | Compare the returned cursor with every sort component and direction. Replay against a fixed snapshot. |
| A facet exposes another tenant | Suspend the affected output, check every aggregation branch and invalidate incorrectly scoped cache entries. |
| A top-bucket count changes with shard layout | Inspect candidate truncation and compare with exhaustive counts on the same data revision. |
| A shard times out | Mark the result incomplete or fail the request according to the contract. Keep partial counts out of reconciliation reports. |

## Exercises and worked answers

1. **What changes if $15 becomes inclusive?** South gains offer 5 and rises to two offers. The North heading remains three offers and six units.
2. **How many units does tenant A have across all eligible zones under the original rule?** Ten. North supplies six and South supplies four.
3. **Can a cache keyed only by price range and zone serve both tenants?** No. Tenant B has a different eligible population. Derive the cache scope from the authenticated request and include the applicable access policy version.

## Sources and validation

Consulted 2026-12-21 UTC. Elasticsearch 8.19 documents [filter and post-filter scope](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/filter-search-results.html), [pagination](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/paginate-search-results.html) and [terms aggregation accuracy](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/search-aggregations-bucket-terms-aggregation.html). SQLite documents [row-value comparisons](https://www.sqlite.org/rowvalue.html).

The [validation record](../labs/chapter-065/VALIDATION.txt) covers the local SQLite implementation. Distributed aggregation accuracy, Elasticsearch execution, production authorization and load remain untested. Independent review and publication approval are pending.
