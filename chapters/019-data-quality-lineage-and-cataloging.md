# Chapter 019 — Data quality, lineage and cataloging

Three depots report 30 cartons for the evening shift. Yesterday’s trial file also had three rows and 30 cartons. The new file looks fine until the dispatcher notices that depot A appears twice and depot B is missing. Could the analyst who found the total in the catalog have spotted the error before assigning trucks?

**Preparation.** Read [Chapter 018](018-time-versions-and-historical-corrections.md). Allow 30 minutes including the Python lab. You will define a quality check at the grain of a decision, trace a published value to the inputs used by its producing run, and design a catalog entry that explains whether a dataset serves a particular use.

## Measure what the decision requires

The dispatcher needs a complete count from each scheduled depot. Define the grain as one observation per depot per shift, in whole cartons. The shift roster supplies the expected population independently of the counts feed. Comparing an extract with a roster inferred from that same extract could conceal every missing depot.

| Dimension | Test for this shift | Evidence and limitation |
|---|---|---|
| Completeness | Count the expected depots represented at least once, divided by expected depots. | Identifies absent coverage; an explicit zero is a reported value. |
| Uniqueness | Count keys with more than one row at the declared grain. | Investigate repeated keys before deciding whether a record is a duplicate or a correction. |
| Validity | Require a nonnegative integer carton count and membership in the roster. | A plausible but incorrect count can pass. |
| Timeliness | Compare source cut-off and publication time with the dispatch deadline. | A freshly rebuilt result can still use an old extract. |
| Accuracy | Reconcile to independently recorded loading evidence on a defined sample or population. | A structural check alone cannot establish the physical count. |

In run R1, A reports 12, B reports 12 and C reports 6. In R2 the rows are A=12, A=12 and C=6. Both totals are 30. R2 covers two of three depots, about 66.7%, and has one repeated key. Removing one A row produces 18 cartons across two sites; it cannot recover B’s observation. For dispatch, hold the candidate and identify the missing source. For an exploratory view, an explicitly labeled partial result may be useful if consumers can see the covered sites. Write the publication rule with the decision owner. The [W3C Data Quality Vocabulary](https://www.w3.org/TR/vocab-dqv/) distinguishes a quality metric from a measurement made using it.

## Trace a value to a run

A design diagram showing “depot feed → shift total” gives dataset-level lineage. To investigate a particular report, capture the exact input editions and transformation that ran. Treat the roster as an input: a changed roster can change the meaning of completeness while leaving all carton rows untouched.

| Manifest field | Synthetic R1 value | Question it answers |
|---|---|---|
| Output and grain | Evening-shift carton total; one total for one shift | What decision can use it? |
| Run identity | R1 | Which execution produced this edition? |
| Inputs | roster/4, counts/7 | Which population and observations were read? |
| Transformation | sum-cartons/v1 | Which aggregation defined the result? |
| Evidence | Three expected sites covered, zero repeated keys, 30 cartons | Which acceptance conditions were met? |

A run manifest should also record the rule-set version, input cut-offs, execution time, output identity and evidence location. Pin immutable objects, snapshot IDs or content digests that resolve to retained inputs. A mutable path labeled “latest” makes historical replay unreliable. Dataset-level edges are inexpensive for impact analysis. Column-level lineage helps distinguish a change to carton units from a change to an unused display field. Full row-level traces increase storage and exposure. Use them selectively where disputed decisions require that detail. The W3C provenance model provides concepts for the data entities, activities and agents in this chain. [PROV Data Model](https://www.w3.org/TR/prov-dm/)

## Make the catalog useful during an incident

Publish a catalog entry under a stable dataset identity. Include the business definition, grain, unit, owner, source scope, refresh schedule, access procedure, quality contract, last successful edition and known limitations. A distribution is one way to obtain the dataset, such as a versioned file or table. Two distributions of the same shift total can have different publication lags. Identify the specific distribution and edition a consumer actually read. [W3C Data Catalog Vocabulary, version 3](https://www.w3.org/TR/vocab-dcat-3/)

When R2 fails, preserve the last accepted edition and show its shift and age. The latest attempted run, its failure reason and its owner should also be discoverable. Serving yesterday’s accepted number as today’s result would turn a detected defect into an invisible one. Store failed-run diagnostics separately from the public edition. Avoid copying raw records or private values into searchable catalog descriptions and alerts. Apply authorization when a user follows a lineage link to detailed evidence.

## Publish and recover

Stage a candidate output with its run manifest. Evaluate blocking rules against the same input snapshots used for aggregation. Publish one pointer to the verified output and evidence together, using a transaction or conditional pointer update. This prevents a newer run’s green checks from appearing beside an older run’s data. For independent catalog infrastructure, persist a publication event and reconcile the catalog asynchronously against authoritative publication state. Surface catalog lag when it matters.

For R2, the data producer checks the original depot receipts, publishes corrected counts/9 and identifies which earlier edition it supersedes. Analytics reruns with the pinned roster and records a fresh run identity. Compare the corrected key set and site-level amounts before releasing it. A replay of an identical publication should leave the same result. Reuse of a run identity with different inputs is a conflict worth investigating.

| Symptom | First evidence to inspect | Production response |
|---|---|---|
| Totals match while a depot disputes coverage | Expected and observed key sets, repeated keys and roster edition | Hold the affected shift and reconcile with depot receipts. |
| Catalog shows green but dispatch sees stale data | Last accepted edition, latest attempt and source cut-off | Show the actual coverage window and alert the publication owner. |
| Rebuild differs from an earlier report | Input versions, rule version, transformation and late corrections | Reproduce the original before labeling the difference a restatement. |

Run inexpensive schema and key checks on each publication. For larger histories, partition by shift and reconcile affected partitions after a correction. Sampling can reduce the cost of expensive physical accuracy checks, but it cannot guarantee every expected depot is present. Track the time from detection to correction and repeated incidents by owner. A dashboard full of passing checks is useful only when its checks correspond to the downstream decision.

## Lab and worked questions

Run the [quality-gated publication lab](../labs/chapter-019/README.md). Predict the fate of R2 using only its count and sum, then using the independent roster. Inspect the corrected-run test to see which source version becomes part of the new publication.

1. **Can an empty expected roster produce 100% coverage?** The ratio has a zero denominator. Determine whether the shift is legitimately inactive or the roster failed. The fixture rejects an empty roster.
2. **A depot reports zero cartons. Is it missing?** Its observation is present and contributes zero. Investigate accuracy separately if the zero conflicts with physical receipts.
3. **Which owner should investigate a correct extract and an incorrect aggregate?** Use the pinned inputs to reproduce the producing run. If those inputs reconcile, route the transformation or publication defect to the derived dataset’s owner.

The three W3C references were consulted December 5, 2026. The [execution record](../labs/chapter-019/VALIDATION.txt) describes the in-memory experiment and the production controls still requiring validation.
