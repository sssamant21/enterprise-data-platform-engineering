# Chapter 011 — Business domains and dataset ownership

A buyer orders ten cartons. The warehouse records six shipped. A shortage report shows four outstanding. That afternoon a signed dispatch record confirms that eight cartons left the warehouse. Three teams can edit a number on a screen. Which team can correct the shipment, and who owes the buyer a corrected report?

**Preparation.** Read [Chapter 010](010-requirements-constraints-and-architecture-trade-offs.md). Allow 35 minutes including the lab. By the end you can assign authority for a fact, specify the contract for a derived dataset, and use source revisions to route a discrepancy to the team able to resolve it.

## Find the business decision behind the field

A business domain groups related activities and decisions. Sales accepts an order and negotiates amendments. Fulfillment confirms physical dispatch. Analytics publishes a shortage measure that combines both. A bounded context gives a model a specific vocabulary and scope. For Sales, “complete” might mean the order was accepted and priced. For Fulfillment, it might mean every promised carton left the dock. Joining on a common order number does not make these meanings interchangeable. Martin Fowler illustrates this problem in [Bounded Context](https://martinfowler.com/bliki/BoundedContext.html).

Start a boundary workshop with a disputed event. Ask who can inspect the original evidence, authorize a correction, explain the rule to the buyer and answer a page if the feed stops. The answers may name different people. Assign one accountable team for each published fact at its declared grain, and identify its correction and support paths. A team that operates a database may have privileged access while the business decision belongs elsewhere.

| Published fact | Grain and meaning in this example | Accountable team and correction evidence |
|---|---|---|
| Accepted quantity | Cartons agreed for one order line at a sales revision | Sales checks the accepted amendment and publishes a new line revision. |
| Dispatched quantity | Cumulative cartons shipped for that line at a fulfillment revision | Fulfillment reconciles dispatch records and publishes the corrected cumulative count. |
| Outstanding shortage | Positive remainder of accepted minus dispatched cartons for the named pair of revisions | Analytics owns the formula, join, refresh and status presented to buyers. |

These boundaries imply logical authority. The three datasets may live in one database with controlled write interfaces. Separate deployment can support independent releases, scale and access boundaries, but adds network delivery, schema compatibility and on-call work. A central platform team can provide cataloging, access enforcement and replay infrastructure while the domains retain responsibility for meanings and corrections. Zhamak Dehghani describes domain ownership and shared platform responsibilities in [Data Mesh Principles and Logical Architecture](https://martinfowler.com/articles/data-mesh-principles.html).

## Publish enough context to reproduce a decision

For this example, both sources share an immutable order-line identity. Counts are nonnegative whole cartons of the same pack size. Each source issues its own increasing revision for that line. The shipment feed is cumulative, so adding successive revisions would double-count earlier shipments. A missing shipment record is unknown unless Fulfillment explicitly guarantees complete coverage and defines absence as zero. Preserve an “awaiting fulfillment data” state where that guarantee is unavailable.

The Analytics contract should declare its audience, row grain, formula, missing-data rule, source identities, expected refresh interval and incident contact. For line L7 it publishes the Sales and Fulfillment revisions it used. Those revisions belong to independent streams. In a multi-line aggregate, also record the materialization run and source cut-offs so a historical report can be reconstructed. Version the formula separately when meaning changes. A new input revision calls for recomputation. A new business definition may require a new measure or restated history agreed with consumers.

## Trace the correction

| Step | Sales fact | Fulfillment fact | Shortage visible to buyer |
|---|---|---|---|
| Original publication | Revision 1, 10 cartons | Revision 1, 6 cartons | 4 cartons, lineage (1, 1) |
| Dispatch evidence reconciled | Revision 1, 10 cartons | Revision 2, 8 cartons | Existing report still shows 4 at (1, 1) |
| Analytics refresh completes | Revision 1, 10 cartons | Revision 2, 8 cartons | 2 cartons, lineage (1, 2) |

Fulfillment records the reason for the correction and publishes revision 2. Analytics rebuilds the affected line, checks its lineage and informs consumers if a prior publication needs restatement. Editing only the buyer-facing report would leave the source error in place and the next refresh could reintroduce it. Editing Sales down to eight would change the commercial agreement.

Lineage also provides a cheap incident triage sequence. First compare identity and units. If the report uses older input revisions, check propagation and refresh. If it uses the same revisions but the arithmetic differs, inspect the transformation. If the report references a later revision than the investigator has, retrieve the matching history before drawing a conclusion. If everything reconciles and a person still disputes the physical count, route the evidence to Fulfillment. Reproducing an answer establishes how it was computed. It does not establish how many cartons actually left the building.

## Operate ownership through change

- **Access.** Authenticate publishers and restrict writes to the owner’s interface. Give consumers the minimum published fields and scope required. The dispatch receipt can remain controlled by Fulfillment while Analytics receives the count, line identity, revision and a reference for authorized investigation.
- **Reliability.** Measure age of the oldest unprocessed correction and count unreconciled lines. Define an owner and response deadline for both a missing source publication and a stalled consumer. Make replay repeatable by line and source revision. Load-test backfills against the source's capacity budget.
- **Cost.** Keep the evidence needed for the supported restatement window. Estimate history size from changed lines per day, bytes per revision and retention days. Full daily snapshots simplify historical reads but can duplicate many unchanged rows.
- **Handover.** When reorganizing teams, transfer the publishing contract, correction rights, dashboards, incident contact and replay procedure together. Have the incoming team resolve a synthetic discrepancy and publish a verified correction before switching the on-call route.

## Lab and worked questions

Run the [ownership and reconciliation lab](../labs/chapter-011/README.md). Before running it, decide whether the initial discrepancy needs a source correction, a report refresh or a formula fix. Observe how the answer changes once the warehouse has already issued its new revision.

1. **The report says zero shortage at (1, 1), and the pinned sources still say ten and six. Who acts first?** Analytics reproduces the join and formula. Neither source owner needs to manufacture a new revision to repair this transformation.
2. **Twelve cartons shipped against ten accepted. How much shortage should be published?** Zero under this contract. The two-carton overage is a separate measure. Preserve the underlying counts so the warehouse can investigate.
3. **A buyer claims only seven cartons arrived, although eight were dispatched. Who owns the eighth carton?** Dispatch and receipt are different observations. Identify the receiving domain and proof-of-delivery workflow, then reconcile the two events. Changing the dispatch count requires evidence about dispatch itself.

The linked architecture references were consulted December 4, 2026. The [validation record](../labs/chapter-011/VALIDATION.txt) identifies the checks executed on the synthetic example and the controls requiring deployment evidence.
