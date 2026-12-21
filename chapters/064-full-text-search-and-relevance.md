# Chapter 064 — Full-text search and relevance

A service portal gives more weight to words in manual titles. The correct procedure moves to first place for two maintenance tasks. A third query now puts a training calendar ahead of the emergency procedure. The average score improved. Should the search team release the change?

## Learning objectives

Allow 40 minutes. Review [search engine fundamentals](061-search-engine-fundamentals.md) and [field analysis](062-mappings-analyzers-and-keywords.md). You will separate a retrieval failure from a ranking failure, calculate mean reciprocal rank from judged results and make a release decision using a critical-query requirement.

## Define success before changing the query

A search request contains words. A relevance judgment describes what a person needs to accomplish with those words. Someone typing “printer calibration” may need a technician procedure, a replacement part or a course schedule. An evaluator needs the intended task, the eligible audience and the version of the corpus that was judged.

The lab models a technician portal. Each task has one approved document. The portal displays two results. Its release rule requires a higher mean reciprocal rank across the three tasks and first place for the approved emergency procedure. Define that rule before examining the candidate. Otherwise an attractive aggregate can quietly change the acceptance criteria.

An enterprise evaluation set should include common requests, infrequent critical tasks, spelling variants, different languages and queries that legitimately have no answer. Ask subject owners to judge pooled results from several retrieval strategies with the originating strategy hidden. Record disagreements and review high-impact cases. Keep a separate test set for the final decision so repeated tuning does not simply memorize the examples.

## Trace a result from text to rank

1. **Interpret the request.** Normalize text according to the field contract. Route recognized identifiers to an exact path. For the lab, each fixed search expression requires both words anywhere in the indexed title and body.
2. **Retrieve candidates.** The inverted index finds documents containing both terms. A document missing a required term cannot gain entry from a larger title weight. Inspect tokenization and query operators first when an expected document is absent.
3. **Enforce eligibility.** Apply tenant, access and publication rules before the result limit. Keep ineligible content out of summaries, counts and caches too.
4. **Order the matches.** Score the eligible documents and break ties deterministically. A second-stage ranker can examine richer features on a bounded candidate set. Its ceiling is the quality of the candidates it receives.
5. **Evaluate against judgments.** Compare ordered document identities with the approved answers. A raw engine score depends on corpus statistics and query structure. Use task outcomes to compare changes across queries.

BM25 gives terms different importance based on their frequency in the collection. Within a document, repeated occurrences contribute diminishing gains, and document length affects the result. SQLite FTS5 weights occurrences by field and assigns better matches numerically lower scores. The lab orders scores ascending. A title weight of five multiplies the title contribution to weighted frequency. The final score need not increase fivefold.

## Worked example — a better mean hides a critical loss

The fixture has seven documents. Six belong to tenant A. One belongs to tenant B and shares the emergency vocabulary. Every A document contains four indexed words. Each query matches two A documents, one in the title and one in the body. Equal field weights produce ties, so the lower document ID comes first. That ordering is deliberately simple enough to audit.

| Task | Approved ID | Baseline order | Boosted order | Reciprocal rank change |
|---|---:|---|---|---|
| Scanner reset | 2 | 1, 2 | 2, 1 | 0.5 to 1 |
| Printer calibration | 4 | 3, 4 | 4, 3 | 0.5 to 1 |
| Battery smoke | 5 | 5, 6 | 6, 5 | 1 to 0.5 |

Reciprocal rank at two is one divided by the position of the first approved answer in the first two results. A miss scores zero. Mean reciprocal rank (MRR) gives each query equal weight here.

- Baseline MRR@2 = (0.5 + 0.5 + 1) / 3 = 0.667, rounded.
- Candidate MRR@2 = (1 + 1 + 0.5) / 3 = 0.833, rounded.

Reject the global boost under the stated rule. Manual 5 is titled “Emergency procedure” and contains “battery smoke” in its body. Document 6 puts those words in its title but describes a training calendar. The boost rewards where the words appear. It has no signal for document purpose.

A better candidate could use reviewed document types or a dedicated procedure collection for the technician workflow. That adds metadata ownership and a risk of excluding a newly published procedure with missing classification. Test classification coverage and the fallback path before relying on that signal. The baseline also needs attention because its success on the critical task depends on an ID tie-break.

## Hands-on lab

Run `python labs/chapter-064/lab.py` from the repository root. The [lab](../labs/chapter-064/lab.py) uses Python 3.13.15 and SQLite 3.50.4 with FTS5 as tested. The standard library creates an isolated in-memory index per test. Registered cleanup closes the connection. Expect six passing tests.

Read the document list and task judgments before looking at the assertions. The query uses a bound title weight, a fixed body weight of one and an unindexed tenant field.

```sql
SELECT rowid FROM manuals
WHERE manuals MATCH ? AND tenant = ?
ORDER BY bm25(manuals, ?, 1.0, 0.0), rowid
LIMIT 2;
```

Follow the baseline and candidate scores in the table above. The regression test passes when it detects that the candidate loses the approved first result and switching back restores it. The membership check shows that the same two IDs remain available in this fixture. In a larger corpus, rescoring can change membership at a fixed cutoff.

The empty-result case asks for scanner AND turbine. Neither weight can supply the missing word. Tenant B’s search for battery AND smoke returns only ID 7. In production the service derives the tenant from authenticated context. The local test checks query behavior with supplied labels.

For a variation, use the first result only by changing LIMIT 2 to LIMIT 1 in a disposable copy. Predict which tests will need new expectations. The first-place success rates become one out of three and two out of three. The critical failure persists. The ordered membership assertions now expose the effect of trimming the list.

## Production evaluation and reliability

Version the query rules, corpus snapshot, judgments and access policy together. Compare candidates against the same snapshot. Review per-query changes alongside the mean, and report results by task class. MRR suits a user who needs one useful answer. When several documents matter, measure recall at a fixed cutoff. For graded judgments, discounted cumulative gain rewards more useful documents near the top. Normalize against the ideal ordering when comparing tasks with different available gains.

Run expensive features only after measuring candidate recall, latency and cost. At 200 queries per second, rescoring 100 documents per query requires 20,000 document evaluations per second. Doubling that window doubles evaluation demand at the same arrival rate. Measure CPU, queueing and tail latency under peak traffic. Reserve time for a tested fallback if a remote ranker times out.

The search owner should retain the previous query configuration and release to a small traffic share first. Monitor zero-result rate, reformulations, successful task completion, errors and latency. Clicks are biased by position. Compare them with reviewed judgments before drawing conclusions. Keep raw sensitive query text out of routine telemetry. Scope cached results by authorization context and configuration version.

## Troubleshooting

| Symptom | First check | Response |
|---|---|---|
| Approved answer absent | Search a deeper eligible result set and inspect analyzed terms | Repair ingestion, vocabulary or eligibility before tuning weights |
| Correct answer appears below a calendar | Compare field matches and document purpose | Test a reviewed type signal against the same judgments |
| Offline gain disappears in production | Compare corpus versions, traffic mix and fallback rate | Replay the affected query classes and restore prior settings if required |
| Result order changes across identical requests | Inspect tie-breaking and index refreshes | Use stable IDs and a fixed snapshot for evaluation |

## Exercises and worked answers

1. **What if the candidate drops the emergency procedure below rank two?** Its contribution becomes zero. Candidate MRR@2 falls to 2/3, tying the baseline while still failing the critical rule.
2. **Would recall at two distinguish the original two configurations?** Each retrieves every approved answer within two positions. Recall is one for both, so it misses the order change.
3. **Why avoid tuning against only these three queries?** Two paired wins can dominate a tiny sample. Hold out representative tasks and inspect critical failures individually before generalizing.

## Sources and validation

Consulted 2026-12-21 UTC. SQLite documents [FTS5 BM25 scoring and column weights](https://www.sqlite.org/fts5.html#the_bm25_function). Elasticsearch 8.19 documents [judged rankings and evaluation metrics](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/search-rank-eval.html).

The [validation record](../labs/chapter-064/VALIDATION.txt) covers the synthetic SQLite experiment. Production relevance, distributed execution, authorization and load testing remain unverified. Independent technical review and publication approval are pending.
