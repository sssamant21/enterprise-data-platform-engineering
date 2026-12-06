# Chapter 022 — Authoritative systems and derived representations

The loading board lists one released lot. The quality ledger also lists one released lot. The dispatcher is about to load L7, but the ledger says L7 was recalled and L8 was released. Both totals are correct. Which system can settle the dispute, and how can an engineer repair the board without losing a newer decision?

**Preparation.** Read [Chapter 021](021-reference-architecture-and-system-boundaries.md). Allow 35 minutes including the Python lab. You will identify the authority for a specific fact, classify disagreements between two representations and decide when a rebuild can proceed safely.

## Assign authority to a fact

An authoritative system accepts and records the decisions that establish a fact within a declared scope. The quality service can approve and recall a lot. Dispatch can record whether a truck actually departed. A dashboard may display both, but updating a dashboard cell cannot perform either business operation. If a supervisor disputes a recall, the quality owner investigates the decision and issues a correction through the original workflow.

A derived representation is computed from other facts under a transformation rule. Document its inputs, transformation version, source position and audience. A representation can be authoritative for a separate fact. For example, Analytics owns the statement “report edition 12 displayed one release.” Quality owns which lot was eligible to ship at the report's cut-off.

| Representation | Question it answers | Repair path |
|---|---|---|
| Quality ledger | Which release or recall did the authorized owner commit? | Correct through Quality with evidence and a new revision. |
| Loading board | Which decisions has Dispatch incorporated? | Replay or rebuild from a verified source position. |
| Search index | Which visible lots match these terms? | Reindex permitted fields and validate known queries. |
| Published report | What count was issued for this time and definition? | Preserve the issued edition and publish a labeled restatement if required. |

A replica can hold the same schema as the primary and still lag behind it. A projection can intentionally omit fields or combine several sources. Define the comparison at the projection's grain. Comparing an entire restricted source row to a public summary would flag correct omissions as defects.

## Decide when to store a copy

A direct service lookup offers a short path from decision to reader. It depends on that service's availability and capacity. A database view can centralize the projection rule for readers sharing a database. A materialized view stores the computed result, trading refresh work and a freshness interval for potentially cheaper reads. PostgreSQL 17 documents how a materialized view retains its results until refreshed. [PostgreSQL 17 materialized views](https://www.postgresql.org/docs/17/rules-materializedviews.html)

An independently maintained board lets Dispatch serve frequent lookups while Quality processes commands. That choice also creates a recovery obligation. Budget for the feed, checkpoints, monitoring, replay capacity and the second copy. If the board receives 100 lookups per second and the source can accept only 20 additional lookups per second, redirecting every request during a board outage would exceed spare capacity fivefold. Reserve authority checks for consequential operations, throttle fallback traffic and expose stale status to planning users. [Microsoft Azure Architecture Center, Materialized View pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/materialized-view)

## Reconcile identities, revisions and values

For the lab, each lot has a positive revision that increases within that lot. Revisions cannot be compared across lots. The authoritative snapshot is complete for one synthetic facility. The board stores both releases and recalls internally, then filters for released lots when displaying the list.

| Lot | Quality snapshot | Board before repair | Finding |
|---|---|---|---|
| L7 | Revision 2, recalled | Revision 1, released | Board is behind. Suppress the outdated release. |
| L8 | Revision 1, released | Absent | Board is missing a source decision. |

The released count stays at one after repair, yet the entire list changes. Reconcile the union of keys so a missing row on either side remains visible. For shared keys compare revisions first, then compare the expected projected values at matching revisions. Retain the recall revision even if the user interface hides that row. Otherwise a delayed delivery of revision 1 could make L7 visible again.

Three findings need investigation before a bulk replacement. A board ahead of the snapshot may contain a legitimate later commit. A different state at the same revision may indicate a transformation error, a reused revision or corruption. An extra lot can signal a partial extract, a facility filter error or a retirement that needs explicit evidence. In each case preserve the conflicting observations and establish scope before publishing a replacement.

## Rebuild while changes continue

1. **Pin a cut-off.** Obtain a consistent snapshot and a corresponding change-stream position. Verify facility scope, expected partitions and transformation version. Establish a position for each stream partition if the source has no global ordering.
2. **Build an isolated candidate.** Project only authorized fields. Reconcile key sets, revisions and business totals. Keep the current board available under its freshness policy while the candidate is incomplete.
3. **Catch up.** Replay changes after the snapshot position. Apply each revision conditionally and retain evidence for removals and recalls. If the required stream history expired, acquire a newer consistent snapshot.
4. **Publish conditionally.** Coordinate the handoff with the live writer. Fence the old writer, drain through an agreed position and switch readers only when the candidate covers that position. Recheck a sample of released and recalled IDs. A rollback target must also incorporate intervening decisions before it can serve traffic.

A full rebuild is practical for a small board. At larger scale, compare per-partition manifests and investigate mismatched ranges before scheduling a full scan. Restrict access to diagnostic samples, especially if the original mismatch suggests cross-facility exposure. Measure oldest unapplied change, unresolved differences by reason and time to recover. A flat queue depth can hide one permanently stalled lot.

## Lab and worked questions

Run the [reconciliation lab](../labs/chapter-022/README.md). Predict which lot will be displayed after repair and which inputs will block a rebuild. The fixture uses a fixed source snapshot and an isolated candidate dictionary. The [execution record](../labs/chapter-022/VALIDATION.txt) identifies checks that require a live deployment.

1. **The board shows revision 3 and the extract shows revision 2. Should an operator replace the board row?** First locate revision 3 in the source history and compare cut-offs. Replacing it immediately could reverse a valid correction.
2. **Both representations show revision 4 but disagree on the release status. Will a retry settle the dispute?** Reproduce the projection from the pinned source and rule version. Repeating a faulty transformation can reproduce the same disagreement.
3. **The board is empty during an outage. Can Dispatch safely infer that no lot is released?** An empty response needs evidence of scope and completeness. Obtain a verified decision from Quality before acting, or follow the approved hold procedure.

Both primary references were consulted December 6, 2026. The next chapter considers which workloads benefit from relational constraints and transactions.
