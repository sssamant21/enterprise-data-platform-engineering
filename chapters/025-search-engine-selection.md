# Chapter 025 — Search engine selection

**Draft · 45 minutes including lab**  
Prerequisites — [Chapter 024](024-document-and-key-value-database-selection.md), basic SQL and Python.

## Learning objectives

Route identifier lookups and discovery queries to appropriate indexes, measure ranking quality against buyer intent, and design a search service that remains safe when its index falls behind.

## Three requests for the same product

A scanner sends A-7. A buyer types blue pump. A purchasing agent asks for the exact phrase “blue pump” from a contract. The scanner needs punctuation preserved. The buyer may welcome a blue water pump. The contract search requires adjacent words in order. One default text analyzer can silently break at least one of these promises.

An analyzer converts text into searchable tokens. An inverted index maps each token to a list of documents containing it. Intersecting the lists for blue and pump finds documents containing both. Positions let the engine distinguish adjacency from simple co-occurrence. Phrase matching operates on analyzed tokens, so it need not reproduce literal punctuation or case. Keep a separate exact field for identifiers and define its normalization with the catalog owner.

Retrieval produces candidates. Ranking orders them. BM25 rewards informative matching terms, limits the benefit of repetition and accounts for document length. It has no knowledge that a pump stand is an accessory. A score measures evidence under a particular index and query. Treating it as a probability of purchase, or comparing raw scores across index versions, invites mistakes.

## Worked example — choosing a parts catalog index

The synthetic distributor from Chapter 024 has two million products. Assume 500 discovery requests per second, 100 edits per second and a five-second freshness target. Buyers need phrase search and category filters. Scanners already have an exact lookup. The operations team supports PostgreSQL 17.

| Candidate | Evidence in its favor | Reason to move on |
|---|---|---|
| SQLite FTS5 | A technician searches a downloaded catalog on one device | A shared service needs coordinated refresh, access control and availability across clients |
| PostgreSQL full-text search with GIN | Product rows and permissions already live together. A transaction can maintain the searchable representation | Broad searches may require expensive ranking and compete with order processing |
| Dedicated search cluster | Independent scaling, specialized language analysis or large facet workloads justify a separate service | Replication lag, additional failure modes and rebuild capacity increase operating cost |

Start with a PostgreSQL trial using a stored search vector, GIN index and explicit language configuration. Keep a composite unique key on tenant and SKU. Test selective and common terms independently. A fast index lookup can still leave hundreds of thousands of candidates to score. Measure the impact on order latency while indexing edits. Move to a separate cluster if the shared deployment misses the agreed isolation or relevance targets and the alternative passes them.

For requests such as “equipment to move water,” collect examples where token matching misses relevant pumps. Compare curated synonyms with semantic retrieval on those examples. Keep exact SKU routing and authorization in both trials. A synonym that improves one product family can introduce irrelevant accessories elsewhere.

## Measure the buyer's task

For the query pump, a reviewer labels two actual pumps relevant and a stand irrelevant. The first two results are a pump and a stand. **Precision at two** is one relevant result divided by two positions, or 50%. **Recall at two** is one retrieved relevant product divided by two known relevant products, also 50%. These values happen to coincide. If ten products were relevant, recall would be 10%.

| Query | Intended result | Failure to investigate |
|---|---|---|
| A-7 | Only the authorized A-7 | A7 appears after punctuation removal |
| blue AND pump | Both blue pump and blue water pump | A phrase restriction loses the second product |
| "blue pump" | Only the adjacent phrase | An unordered token query admits intervening words |
| pump | Equipment before accessories | Short accessory titles outrank equipment |

Create a versioned judgment set with merchandising staff. Include rare identifiers, misspellings, empty results and multiple languages. Reserve a held-out set before tuning. Compare per-query changes and report each query class separately. For large catalogs, pooled judgments can miss relevant products. Label recall estimates accordingly. An empty result for an invalid SKU is correct and belongs in a separate exact-match test.

## Lab — watch a relevant product disappear

Follow the [runbook](../labs/chapter-025/README.md) and inspect [search_lab.py](../labs/chapter-025/search_lab.py). The fixture contains four products across two tenants. A short title and an accessory tie on the one-term query. A stable ID breaks the tie. The longer title falls outside the first two results. Adding blue improves precision for a buyer who wants blue equipment.

Change a title from blue to red in the source while leaving the index untouched, as the refresh test does. The query joins against current ownership and revision before limiting results. The old match disappears immediately, and the new match appears only after refresh. This deliberately trades temporary completeness for protection against obsolete results. The lab uses fixed query expressions. SQL parameter binding still allows the search engine to interpret query syntax. For a public service, parse permitted operators, bound expression size and execution time, and handle invalid input explicitly.

## Production architecture and recovery

For a separate search service, commit product changes with a durable change record. An indexer applies changes by product ID and monotonically increasing revision. Track removals with versioned tombstones long enough to reject delayed older events. Measure freshness from source commit to visibility through the actual query path. Queue depth alone misses refresh delays.

Derive tenant identity from authenticated context. Apply permissions during retrieval and verify current entitlement before returning sensitive fields. Protect snippets, autocomplete, caches and facet counts as well as hits. If authorization is unavailable, withhold protected results. Never use a stale search result to approve a price or reserve inventory.

At 100 edits/s a 20-minute outage accumulates 120,000 edits. At 300 applied edits/s with arrivals continuing, net recovery is 200 edits/s. Catch-up takes another 600 seconds under steady conditions. A five-minute catch-up objective requires at least 500 applied edits/s including new arrivals. Allow additional headroom for retries and skew.

For an analyzer migration, build a second index from a consistent snapshot with a recorded change position. Replay subsequent changes, compare sampled IDs and revisions, run held-out queries and verify access revocations. Switch the read target only after lag and quality gates pass. Keep the old index current through the rollback window. Budget for both copies, replicas, temporary build space and replay traffic. A stale fallback can undo a permission correction.

## Trial and troubleshooting

Run each candidate for 30 minutes at the stated rates, recording engine build, analyzer configuration, hardware, corpus revision and cache state. That is 900,000 discovery requests and 180,000 edits. Proposed gates include p99 search under 250 ms, p99 visibility within five seconds, no unauthorized results and under 5% regression in order p99 against a matched baseline. Compare cost per million queries including index maintenance, backups and operator time. These are acceptance targets.

| Symptom | Inspect | Response |
|---|---|---|
| Common terms time out | Candidate counts and ranking time | Test earlier category filters and bound deep pagination |
| New products are absent | Source revision, consumer checkpoint and visible revision | Repair the stalled stage and replay from a verified checkpoint |
| Relevance drops after rollout | Token output and held-out query differences | Revert to the synchronized prior index and isolate analyzer changes |
| Search fails during checkout | Dependency traces | Keep authoritative SKU lookup available and explicitly mark discovery unavailable |

The catalog team owns judgments and field definitions. The platform team owns replay, capacity and restore drills. Security reviewers validate isolation across all response surfaces. Record an owner and a rollback trigger before each ranking release.

## Exercises and worked answers

1. **Knowledge check — does a phrase query guarantee an exact SKU?** No. Tokenization may discard punctuation. Use the tenant-scoped exact key.
2. **What happens if replay manages only 100 edits/s?** It matches arrivals and never drains the backlog. Increase sustained capacity or reduce arrivals.
3. **How would you promote pumps over stands without hiding accessories?** Add a reviewed product-type signal for equipment intent. Compare held-out pump and pump stand queries before deploying the boost.
4. **Can the lab prove strong tenant isolation?** No. It checks row filtering in one database. Shared ranking statistics, result counts, cached responses and remote authorization failures require separate tests.

## Sources and validation

Accessed 2026-12-06. [SQLite FTS5](https://www.sqlite.org/fts5.html) describes phrase queries and its lower-is-better BM25 ordering, tested here with SQLite 3.50.4. [PostgreSQL 17 text search indexes](https://www.postgresql.org/docs/17/textsearch-indexes.html) describes GIN and GiST choices.

[Validation record](../labs/chapter-025/VALIDATION.txt) — six local tests passed. PostgreSQL, distributed recovery, load and independent technical review remain open.

[Master outline](../MASTER-TOC.md) · Next — Chapter 026, Analytical warehouse and lakehouse selection
