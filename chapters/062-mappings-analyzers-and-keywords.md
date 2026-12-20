# Chapter 062 — Mappings, analyzers and keywords

A technician scans AX-007. The parts portal offers two bins. One holds AX-007 and the other holds AX 007. Even a quoted phrase finds both. The search engine preserved word order, but the warehouse depends on the separator between the words.

## Learning objectives

Allow 40 minutes. Review the inverted index and phrase queries in [Chapter 061](061-search-engine-fundamentals.md). You will specify field behavior from business rules, inspect indexed terms, diagnose an identifier collision and evaluate an analyzer change before routing traffic to it.

## A field is a contract with its readers

A **mapping** defines how a document field becomes searchable. A source value can support several operations, each with its own representation. A technician needs a scan to resolve to one part. A buyer wants related products by title. A planner wants counts grouped by warehouse zone.

| Field | Operation | Contract for this catalog |
|---|---|---|
| Tenant | Access scope | Match the trusted tenant ID on every path |
| Part code | Scanned lookup | Ignore ASCII letter case, preserve separators and zero padding |
| Title | Discovery | Allow cafe to find Café |
| Zone | Facet and sort | Group by the complete canonical label, including spaces |

An **analyzer** transforms text into a sequence of terms. A tokenizer finds boundaries. Filters may change case, fold accents or add equivalents. Positions support tests of order and adjacency. The source can retain spelling that the searchable terms have lost.

A **keyword** representation treats the whole value as one unit. A normalizer can transform the value while retaining a single token. Exact matching then means equality under the chosen normalization rule. If two valid identifiers normalize to the same key, scoring cannot reconstruct the distinction. Preserve source spelling for display and audit.

## Follow the tokens

The SQLite FTS5 lab uses unicode61 with remove_diacritics set to 2. AX-007 produces ax at position 0 and 007 at position 1. AX 007 produces the same sequence. Neither separator survives as a term. AX-7 produces ax and 7, so it stays outside the phrase result.

| ID | Tenant | Code | Title | Zone |
|---|---|---|---|---|
| 1 | A | AX-007 | Café pump | North Bay |
| 2 | A | AX 007 | Cafe filter | North Bay |
| 3 | A | AX-7 | Water pump | South Bay |
| 4 | B | AX-007 | Café pump | East Bay |

The lab also creates a unique constraint on tenant and code. The lookup accepts two ASCII letters, a space or hyphen, and one to three ASCII digits. It uppercases letters. The fixture already stores canonical codes. Production ingestion must apply the same rule before writing, including during imports.

For tenant A, scanning ax-007 selects ID 1. A quoted phrase on the analyzed code yields IDs 1 and 2. A lookup for AX-07 finds nothing. Converting the suffix to an integer would collapse 007, 07 and 7 into one number. Automatically choosing a nearby code could turn a failed lookup into a picking error.

Whole zone labels yield North Bay twice and South Bay once for A. Counting individual terms would also produce Bay three times. That bucket cannot identify a destination.

## Choose the representation

Route scans to a structured lookup and prose queries to a text index. Offer an explicit discovery action after an exact miss. Keep fulfillment tied to an authorized catalog ID and recheck tenant membership at the point of action, especially when indexing trails the source.

Elasticsearch 8.19 supports multiple representations through multi-fields. A title can use text for discovery and a keyword subfield for grouping. A code can use a keyword field with a lowercase normalizer when the application enforces the ASCII grammar. The SQLite lab uses uppercase canonical keys. Pick one convention for each deployed contract and test it end to end.

Every extra representation adds indexing work and storage. A title used only for discovery may need no whole-title field. A unique serial number is useful for lookup but produces one facet bucket per item. Estimate distinct values and measure grouping costs before exposing a facet. Explicit mappings also keep numeric-looking identifiers from acquiring arithmetic semantics.

## Hands-on lab — inspect the indexed representation

Run `python labs/chapter-062/lab.py` from the repository root. The [lab](../labs/chapter-062/lab.py) uses Python 3.13.15 and SQLite 3.50.4 with FTS5 as tested. Each test creates an isolated in-memory database and closes it during cleanup. Expect six passing tests.

1. Inspect the vocabulary test. The fts5vocab table in instance mode exposes the actual term, document, column and token offset. For document 1 the following query yields (ax, 0) and (007, 1).

   ```sql
   SELECT term, offset FROM terms
   WHERE doc = 1 AND col = 'code'
   ORDER BY offset;
   ```

2. Compare the phrase collision with the exact lookup. Tenant B can reuse AX-007 while retaining a different identity. The input test rejects a missing separator, leading whitespace and full-width digits. Those are explicit catalog choices.
3. Inspect the migration test. A candidate title index preserves accents by setting remove_diacritics to 0. The unaccented query now yields only ID 2. The original index still yields IDs 1 and 2. Reject this candidate under the stated discovery requirement.
4. Check the facet test. Its counts sum to three eligible rows. East Bay is absent because the query scopes the population before grouping.

For a variation, query the candidate with the accented word Café. With accents preserved and case folded, only ID 1 should qualify for A. Review that behavior with speakers of each supported language before applying a global rule.

## Rollout and reliability

The catalog owner defines identifier equivalence. The search owner versions field definitions, analyzer settings and query behavior together. Keep a reviewed set of code pairs that must remain distinct and prose pairs that should match.

Before a migration, group existing identifiers by tenant and proposed canonical key. Resolve collisions with the catalog owner. Build a separate generation from a consistent snapshot, replay intervening edits and compare eligible result IDs and facet counts. Query-time changes cannot reconstruct characters already discarded during indexing. Adding a representation requires populating it for older documents too.

Budget for both generations and replay traffic. Monitor lookup misses, ambiguous results, rejected documents and indexing delay by mapping version. If a scan changes identity, halt the switch and route back to a generation that has received intervening updates. During a search outage, preserve the authorized exact path if its source can support the load.

## Troubleshooting

| Symptom | First check | Response |
|---|---|---|
| Quoted code returns two bins | Inspect term positions for both values | Use the canonical whole-code key |
| New facet misses older items | Compare coverage by ingestion date | Backfill the representation and reconcile counts |
| Accented names disappear | Compare index and query token streams | Restore reviewed settings and rebuild affected terms |
| Another tenant’s label appears in suggestions | Trace aggregation scope and cache keys | Suppress affected output and retest with overlapping codes |

## Exercises and worked answers

1. **Would keeping hyphens inside tokens solve every code problem?** It can separate these phrases, but input grammar, uniqueness and tenant scope still need enforcement.
2. **What is the cost of accepting AX007 as an alias?** It could refer to either separator. Require an alias with one approved target per tenant or present an explicit choice.
3. **Why compare IDs as well as counts?** A candidate could lose one item and gain another. The count would stay constant while the selected part changed.

## Sources and validation

Consulted 2026-12-20 UTC. SQLite documents [unicode61 options](https://www.sqlite.org/fts5.html#unicode61_tokenizer) and [vocabulary inspection](https://www.sqlite.org/fts5.html#the_fts5vocab_virtual_table_module). Elasticsearch 8.19 documents [multi-fields](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/multi-fields.html) and [keyword normalizers](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/normalizer.html).

The [validation record](../labs/chapter-062/VALIDATION.txt) covers SQLite and Python. Elasticsearch execution, production authorization and migration load remain untested. Independent review and publication approval are pending.
