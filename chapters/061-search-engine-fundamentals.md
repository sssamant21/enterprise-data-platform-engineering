# Chapter 061 — Search engine fundamentals

A technician types “scanner reset” into a service portal. A maintenance checklist mentions both words in different places. A field procedure has the exact phrase in its body. A third manual puts it in the title. Which documents should appear, in what order, and what should happen the instant a technician loses access?

## Learning objectives

Allow 40 minutes. Familiarity with SQL joins and the ordered indexes in [Chapter 054](054-indexing-and-query-optimization.md) will help. You will trace a query through an inverted index, distinguish matching from ranking, measure the effect of phrase search and repair a stale local index.

## From documents to postings

A document is the unit returned to the reader. Here it is one manual with a stable ID, a title and a body. An analyzer converts text into searchable terms. The lab uses SQLite FTS5’s unicode61 tokenizer with its defaults. For the English words in this fixture, “Scanner” and “scanner” produce the same term. Whether “restart” should also match “reset” is a separate vocabulary decision.

An **inverted index** maps a term to a list of document occurrences called postings. A posting can carry a document ID, field, frequency and positions. Positions cost space but let a search engine tell adjacent words from scattered mentions. Consider these four of the eight synthetic manuals.

| ID | Tenant | Title | Body |
|---|---|---|---|
| 1 | A | Scanner reset | field procedure |
| 2 | A | Field procedure | scanner reset |
| 3 | A | Scanner maintenance | reset procedure |
| 4 | B | Scanner reset | field procedure |

The postings for both scanner and reset contain IDs 1, 2, 3 and 4. A conjunction intersects those lists. A phrase query also requires the terms in order at adjacent positions within one field. Document 3 fails that test because scanner is in its title and reset is in its body. Tenant A’s technician can see IDs 1, 2 and 3 for the conjunction and 1 and 2 for the phrase.

For an exact equipment identifier, a normalized key lookup may be simpler and more predictable. For a manual with several pages of prose, an ordinary index on the full title cannot by itself locate every body containing a particular word. Choose the access path from the question the user asks.

## Rank eligible results

Matching determines which documents qualify. Ranking chooses their order. BM25 combines the rarity of a query term with its frequency in a document and a correction for document length. Repeating a word has diminishing benefit. A common term usually contributes less evidence than a distinctive one. Scores depend on the indexed collection, so a fixed score threshold needs evaluation whenever the corpus changes.

The lab uses the following query. The application supplies a search expression, a tenant derived from authenticated context and a bounded result count.

```sql
SELECT m.id FROM docs JOIN manuals AS m ON m.id = docs.rowid
WHERE docs MATCH ? AND m.tenant = ?
ORDER BY bm25(docs, 5.0, 1.0), m.id LIMIT ?;
```

SQLite FTS5 assigns better BM25 matches numerically lower values. The title weight is five and the body weight is one. These weights adjust occurrence contributions inside the scoring function. They do not make a title hit worth exactly five times the final score. IDs 1 and 2 have equal length and one phrase occurrence each. The title weight places 1 first. Ordering by ID breaks ties consistently for a fixed index state.

Apply access rules before limiting results. A global top-one lookup followed by application filtering could return nothing to B even though B owns an equally strong match. Use the same scope for counts, suggestions, highlights and caches. The shared index still uses collection-wide scoring statistics. Evaluate separate indexes when tenant-specific ranking or stronger separation justifies extra memory, deployment and rebuild costs.

## Measure the effect on readers

Suppose a reviewer labels only manuals 1 and 2 useful for the reset task. For tenant A, the conjunction returns two useful manuals among three results. Precision is 2/3 and recall is 2/2. The phrase returns both useful manuals and nothing else, giving precision and recall of 1. These values describe one synthetic judgment set.

Now suppose the checklist in manual 3 contains a required prerequisite. With all three relevant, phrase recall falls to 2/3. The engine behaved identically. The task changed. Collect judgments from service owners for frequent queries, rare failures, abbreviations and legitimate zero-result cases. Compare the first page at a fixed result count, and track whether the right procedure appears first. An empty page caused by an authorization failure requires separate investigation from a vocabulary mismatch.

## Hands-on lab — reproduce stale results

Run `python labs/chapter-061/lab.py` from the repository root. The [lab](../labs/chapter-061/lab.py) uses Python 3.13.15 and SQLite 3.50.4 with FTS5 as tested. Each test creates a fresh in-memory source table and an external-content index. A registered cleanup closes the connection. No persistent service or manual cleanup is required.

Expect six passing tests. The fixture includes four unrelated manuals to provide background vocabulary. Inspect the following sequence in the recovery test.

1. The initial rebuild indexes the source rows. Tenant A’s phrase query returns [1, 2].
2. Change the title of manual 1 to “Scanner restart” in the source. The fixture deliberately omits synchronization triggers. The old phrase still returns [1, 2], and the new phrase has no match.
3. Rebuild from the source. The old phrase now returns [2] and the new phrase returns [1].

Compare this with the access test. Moving manual 1 to tenant B immediately removes it from A’s results because the query reads the tenant from the current source row. Text matching still depends on stored postings. The two paths have different freshness properties.

For a ranking experiment, swap the weights to 1.0 and 5.0 in a disposable copy. Predict the order before running the suite. The body occurrence in manual 2 should win. Update the ordered expectations for both the initial phrase and stale phrase together. Keep the membership and authorization checks intact.

## Operate the index as a derived data set

The manual service owns the text and access policy. The search owner maintains a reproducible projection. For a small application, SQLite triggers can update postings in the same transaction as the source edit. Existing rows still need initial indexing. This design adds work to the writer but keeps the consistency boundary local.

A dedicated search service can scale queries independently. Publish committed changes through a durable stream as in [Chapter 056](056-wal-replication-and-cdc.md). Include stable IDs and source versions. Reject obsolete updates and retain deletion markers long enough to prevent delayed events from recreating withdrawn documents. Track the delay from source commit to searchable visibility with a synthetic probe. A consumer acknowledgement alone cannot establish that a query can see the update.

For a large rebuild, capture a consistent source snapshot and stream position, populate a separate generation, replay later changes and compare representative queries against both generations. Verify access revocations and removals before switching readers. Retain a rollback path that also accounts for updates since the switch. Budget space for both generations, temporary build files and incoming changes. During an outage, a restricted exact-ID lookup can keep known manuals available if the source has spare capacity. Fail closed when access cannot be established.

## Troubleshooting

| Symptom | First investigation | Response |
|---|---|---|
| Source row exists but search misses it | Compare analyzed terms, source version and indexed version | Repair missing events or rebuild the affected generation |
| A phrase misses a conjunction hit | Inspect field boundaries and positions | Decide whether the task needs adjacency or broader matching |
| A user sees stale restricted content | Trace authorization through caches, snippets and source reads | Stop affected responses and invalidate stale entries before restoring access |
| Broad queries become slow | Measure candidate count, scoring work and result limits | Bound query complexity and isolate expensive requests |
| SQLite reports no such module fts5 | Check the SQLite build loaded by Python | Rerun with an FTS5-enabled runtime |

Parameter binding separates the expression from SQL syntax. FTS5 still interprets its own query language. For a plain text search box, deliberately encode literal input, handle malformed expressions and cap request size. The lab uses fixed expressions.

## Exercises and worked answers

1. **Does boosting the title bring manual 3 into the phrase results?** No. The phrase condition excludes it before score ordering can help.
2. **Why add a document ID to the ordering?** Equal scores otherwise leave page order ambiguous. A changing corpus can still shift page boundaries, so stable multi-page exports also need a consistent snapshot.
3. **What fails if a rebuild starts after the last captured change and misses an edit?** The new generation can serve an obsolete title indefinitely. Bind the snapshot to a replay position and verify changes across that boundary.

## Sources and validation

Consulted 2026-12-20 UTC for SQLite 3.50.4. SQLite documents [phrase and Boolean queries](https://www.sqlite.org/fts5.html#full_text_query_syntax), [BM25 weighting](https://www.sqlite.org/fts5.html#the_bm25_function) and [external-content consistency](https://www.sqlite.org/fts5.html#external_content_tables).

The [validation record](../labs/chapter-061/VALIDATION.txt) covers local search, scope changes and rebuild recovery. Distributed indexing, production authorization and load testing remain unverified. Independent technical review and publication approval are pending.
