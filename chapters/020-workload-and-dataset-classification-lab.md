# Chapter 020 — Workload and dataset classification lab

At a cold-chain depot, a quality supervisor releases a lot, a dispatcher looks up its status, and a planner counts yesterday’s releases. All three screens use the word “released.” Only one can make it true. In this Part II lab, your deliverable is an access-path decision for each screen, with enough evidence for another engineer to challenge it.

**Preparation.** Read [Chapter 011 on ownership](011-business-domains-and-dataset-ownership.md), [Chapter 013 on sensitivity and criticality](013-data-sensitivity-and-criticality.md), and [Chapter 019 on quality and lineage](019-data-quality-lineage-and-cataloging.md). Allow 45 minutes. You will classify an operation separately from its inputs, choose a dataset that fits the decision, and explain what to do when no candidate qualifies.

## Task 1 — Inventory the facts

Use one synthetic depot, one facility-local business calendar and stable lot identities. Quality owns the release decision. Dispatch needs to plan loading and cannot authorize release. Planning needs counts by business day. The following dataset cards are assumptions for the exercise. In a design review, each field needs an owner and evidence.

| Dataset | Grain and authority | Audience and content | Update path |
|---|---|---|---|
| Release ledger | One current decision per lot, backed by its decision history. Quality owns transitions. | Quality service; lot ID and status | Conditional write at the authority. Its decision uses current committed state. |
| Loading board | One latest observed status per lot. Rebuildable projection. | Dispatch and Quality; lot ID and status | Committed changes arrive through a feed with an assumed 15-second maximum lag. |
| Daily summary | One count per business day for this depot and report edition. Analytics owns the computation. | Planning; day and count | Daily publication, modeled with an 86,400-second freshness bound. |

The inspection note lives in a separate restricted evidence store. Its prose is unstructured for purposes of computing a release count, even though its lot ID and version are structured. Leave the note out of the board and summary. The shares are deliberately narrow. An operator who may read a status does not automatically gain permission to see the underlying investigation.

**Write down the counting rule.** For this exercise, count the first accepted release of each lot, grouped by effective release day. If the same event is delivered twice, the count stays unchanged. If a correction changes the effective day, recompute both affected partitions, preserve the prior edition and disclose the restatement. A current board that discards history cannot reconstruct that measure just by counting its green rows.

## Task 2 — Classify decisions under load

| Request | Workload and governing rule | Candidate |
|---|---|---|
| Release lot L7 | Transactional command. Quality must authorize it against the current authoritative state. | Release ledger |
| Show L7 to the dispatcher | Operational point lookup. Only lot and status are needed and up to 15 seconds of lag is acceptable. | Loading board |
| Count yesterday’s releases | Analytical aggregation. Planning accepts daily publication and needs the declared counting rule. | Daily summary |

An authoritative source can be represented by relational tables or documents. Format alone does not convey authority. The lab uses sets of operations, fields and audiences to make these decisions inspectable. It gives the authority a lag value of zero relative to its own committed state. This is **not** a zero-millisecond response-time objective. Measure request latency and arrival-to-commit delay separately.

Before running the [executable lab](../labs/chapter-020/README.md), predict the rejection reasons for directing the release command to the board. Then run the three baseline cases and read the negative tests. An exact freshness threshold passes. An unknown bound leaves the path unqualified. Even if the board becomes instantaneous and exposes a release operation, it still lacks decision authority.

## Task 3 — Change the requirements

1. **Dispatch now needs updates within five seconds.** The board's declared 15-second bound fails. Dispatch lacks access to the quality ledger and the summary lacks lot grain. Record “no qualifying path.” Evaluate an authorized narrow lookup or a faster projection, then measure its failure behavior before changing the catalog.
2. **Planning asks for inspection notes alongside the daily count.** One day aggregates many lots and notes. Adding a column cannot preserve that grain and the audience has no approved evidence route. Ask which decision needs the note, define a separately authorized lot-level workflow if warranted, and keep the aggregate contract intact.
3. **The board receives 12,000 lookups per minute during a shift change.** This averages 200 lookups per second. If a stale-board fallback redirects all of them to a ledger with 50 spare reads per second, demand exceeds spare capacity by a factor of four. Bound fallback concurrency and present the last verified status with its age when the planning workflow permits it. Keep the release command at the authority.

## Task 4 — Prove the classification before rollout

Start with a shared transactional store and separate write and read interfaces when authorization, query load and freshness permit. A separate projection can isolate dispatcher traffic and narrow the exposed fields. It costs storage, replay capacity, monitoring and an additional on-call responsibility. A daily aggregate can make planning queries cheap, but each stored edition needs lineage to its source cut-off and transformation. These logical datasets can share infrastructure. Separate deployment should solve a demonstrated operating problem.

| Failure drill | Evidence to obtain | Owner and response |
|---|---|---|
| Pause the board feed | Compare the latest complete source position with the position the dispatcher actually sees. | Board owner marks stale data and recovers from a checkpoint; Quality verifies release commands still use the authority. |
| Replay the same release twice | Reconcile by lot, event identity and effective day. | Analytics verifies the published count and edition before promoting the rebuild. |
| Change a role or add a note field | Exercise allowed and denied requests against the deployed interfaces. | Data owner confirms audience and field scope; service owner verifies enforcement. |
| Lose one input partition | Compare observed partitions with an independent depot roster and identify the last complete report. | Report owner holds incomplete output and exposes its actual coverage. |

Treat declared capabilities as claims. A catalog entry can identify the producer, grain, distribution, audience and evidence location. It cannot enforce a permission or guarantee a lag bound. Classify disclosure, integrity and availability impact separately, then attach the operational controls and their test results. See [W3C DCAT 3](https://www.w3.org/TR/vocab-dcat-3/) and [NIST FIPS 199](https://csrc.nist.gov/pubs/fips/199/final), consulted December 5, 2026.

**Completion check.** Hand another engineer the three dataset cards, the request-to-dataset table, one rejected alternative per request and the evidence you would need before deployment. Ask them to explain why a zero-lag status copy still cannot release L7. That answer connects Part II’s ownership, modeling and classification decisions to Part III’s architecture choices.

The [execution record](../labs/chapter-020/VALIDATION.txt) identifies the classification rules exercised locally. Live access, freshness and recovery require independent deployment evidence.
