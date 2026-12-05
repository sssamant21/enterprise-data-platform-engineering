# Chapter 018 — Time, versions and historical corrections

On February 1 a depot charges 120 cents per carton. On February 10 the pricing team confirms that a signed amendment raised the rate to 150 cents effective February 1. A supervisor asks what the operator saw on February 1. An analyst asks what the corrected February report should show. Both questions concern the same depot, service day and currency. They need different answers.

**Preparation.** Read [Chapter 017](017-events-schemas-and-contracts.md). Allow 35 minutes including the Python lab. By the end you can distinguish the time a fact applies from the time a system accepted it, write an unambiguous historical lookup, and scope a restatement without changing an earlier publication.

## Give each time a job

**Valid time** identifies the interval during which a fact applies in the business domain. **Record time** identifies when a particular system accepted that assertion into its history. These two dimensions support a bitemporal question: “What rate applied on service day D, according to the evidence accepted by cut-off K?” Specify whose history K refers to. A supplier may record an amendment on Monday and the depot may accept it on Thursday. [Martin Fowler, Bitemporal History](https://martinfowler.com/articles/bitemporal-history.html)

A message's occurrence time, receipt time and processing time also answer different questions. Receipt time measures delivery delay if the clocks are comparable. Processing time helps diagnose a backlog. Neither automatically determines the effective date of a contract. An event schema version identifies a decoding contract; a rate publication revision identifies a particular assertion. Keep both when decoding and business interpretation can change independently.

For the example, use whole business dates and allow one complete rate publication per date for one depot, service class and currency. Intervals include the start and exclude the end. The January 1 edition covers January 1 through February 28. The February 10 edition preserves the January rate and replaces only the February rate.

| Service day | Known on | Applicable rate | Reason |
|---|---|---:|---|
| January 31 | February 10 | 120 cents/carton | The correction leaves January unchanged. |
| February 1 | February 1 | 120 cents/carton | The January edition was the latest accepted edition. |
| February 1 | February 10 | 150 cents/carton | The revised edition includes the February amendment. |
| March 1 | February 10 | Unknown | Both editions end at the start of March 1. |

## Select the publication before the business interval

First choose the latest complete edition recorded on or before K for the requested scope. Within that edition, select the single interval whose start is at or before D and whose end is after D. If no eligible interval exists, return unknown. Falling back to an older edition can resurrect a rate deliberately withdrawn from the current one.

Check for overlapping valid intervals **within** an edition. Overlap *between* editions is expected: each can describe February using a different state of knowledge. Validate the entire incoming edition before publishing it. Historical rows may also be represented with both valid-time and record-time intervals. A query then constrains both axes. Preserve a deterministic publication sequence if several changes share a wall-clock timestamp. Specify the business timezone and calendar for service days, and use an explicit offset for instants crossing systems. PostgreSQL documents inclusive and exclusive range bounds and exclusion constraints in its [version 17 range-type reference](https://www.postgresql.org/docs/17/rangetypes.html).

## Follow a correction to its consumers

Suppose 40 cartons were handled on February 1. The original calculation is 4,800 cents. The restated calculation is 6,000 cents, a difference of 1,200 cents. Keep the quantity, currency, formula version, service day and rate edition with each run. A report generated after February 10 can reproduce either figure by selecting its cut-off. An already issued invoice is a separate business artifact. Finance decides whether to issue an adjustment under its procedures. Rerunning an analytical report should never silently alter a posted charge.

The pricing owner approves the amendment, effective interval, reason and source evidence. The publication service records the actual acceptance position and makes the new schedule visible atomically. Downstream consumers identify affected service dates and depot keys, rebuild a shadow result at a pinned input cut-off, reconcile changed totals, and publish a new report version. Keep the original report discoverable to authorized readers. A repeated delivery of the same edition should have no additional effect. Two different payloads claiming the same edition require investigation.

A latest-value table is adequate for a display that only promises today's rate. Valid-time intervals also support a future scheduled change. Add a record-time dimension when audits, simulations or restatements need to reproduce what was knowable earlier. Full editions are easy to check and replay, but copying an entire nationwide tariff for every single-depot correction can be expensive. Scope editions to independently publishable units or store changes plus periodic verified snapshots. When combining independent sources, record the input positions used by the report; a single timestamp may not identify a consistent view across them.

## Operate historical data

| Symptom | Evidence to inspect | Response |
|---|---|---|
| Replaying February's issued report changes its total | Report cut-off, input positions, rate scope and formula version | Rebuild using the original publication and compare line-level differences. |
| One shipment matches two rates | Interval boundaries, missing key dimensions and duplicate publications | Hold the affected result and have the owner resolve the ambiguity. |
| A correction restates unaffected January lines | Effective interval and the batch selection predicate | Narrow the rebuild and verify control totals for neighboring dates. |

Restrict amendment and publication privileges, preserve provenance, and apply the source's access and retention rules to historical copies and replay logs. Set the supported historical query horizon with the business owner. Retention that expires an input earlier than the reports that cite it limits reproducibility. Measure the oldest unprocessed correction, impacted rows, and time to reconcile a large backfill. Bound concurrent restatements so an exceptional historical amendment cannot starve current pricing.

## Lab and worked questions

Run the [two-date rate lookup lab](../labs/chapter-018/README.md). Predict both February 1 results before running the example. Then examine the test that rejects an overlapping edition. A failed publication must leave the last accepted schedule queryable.

1. **A correction effective February 1 arrives on February 10. Which date belongs in the acceptance record?** Record the actual February 10 acceptance and keep February 1 as the valid-time boundary. Backdating acceptance would misrepresent what the operator could have known.
2. **A rate ends at March 1 and its successor begins at March 1. Which applies on that day?** The successor under the half-open interval convention. Without a successor, coverage is unknown.
3. **How can the same February report be both 4,800 and 6,000 cents?** The first figure uses the original knowledge cut-off and the second uses the amended publication. Label both cut-offs and reconcile the 1,200-cent difference before anyone uses the result for billing.

Both references were consulted December 5, 2026. The [validation record](../labs/chapter-018/VALIDATION.txt) documents the boundaries exercised and the remaining deployment checks.
