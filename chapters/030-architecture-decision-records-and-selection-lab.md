# Chapter 030 — Architecture decision records and selection lab

**Draft · 50 minutes including lab**  
Prerequisites — [Polyglot persistence versus consolidation](029-polyglot-persistence-versus-consolidation.md), basic Python and percentile latency.

## Learning objectives

Write an architecture decision record (ADR) that another engineer can challenge, distinguish mandatory requirements from economic preferences, and reproduce the point at which a different architecture becomes attractive.

## The decision that survives a handover

A new engineer finds a read replica costing $2,100 per month. A shared database would cost $1,200. The diagram shows where the replica sits, but gives no reason to keep it. Six months earlier, promotion traffic had slowed reservations. Nobody recorded which latency threshold mattered or whether the shared deployment had been retested after tuning.

An ADR preserves one consequential choice in its original context. It identifies the owner, scope, alternatives, supporting evidence and consequences. A diagram explains the deployed system. A runbook explains how to operate it. The ADR explains why the team accepted its costs and what evidence would change the decision.

Write a record when reversing a choice would require coordination, migration or a change to a service promise. A reversible local refactor usually belongs in the code review. Keep proposals open to revision. Once accepted, preserve the rationale. When a later decision replaces it, link the records in both directions and mark the earlier one superseded.

## Set the rules before seeing the results

Return to the distributor in Chapter 029. The selection concerns catalog discovery only. The authoritative inventory transaction continues to own stock and reservation receipts in every design. This prevents a candidate from appearing faster by quietly weakening the purchase guarantee.

First establish **eligibility**. A candidate must satisfy every mandatory constraint. A weighted average could let a cheap service compensate for exposing another tenant's data. Reject that outcome before comparing money. Distinguish a measured failure from missing evidence in the record. Both block selection, but only the latter calls for completing the measurement first.

Then compare eligible designs over the same time horizon. Include setup work exactly once, use the same definition of operating labor, and subtract only benefits attributable to the change. Preserve ties. If every option fails, return to the design or renegotiate the requirement with its owner.

## Selection lab — three synthetic candidates

Assume a one-hour peak of 600 searches and 40 reservation attempts per second. The table supplies **invented inputs** for testing the decision rule. No infrastructure trial produced these numbers.

| Candidate | Reservation p99 (ms) | Search p95 (ms) | Relevant top three | Fresh within 5 s | Monthly USD | Setup USD |
|---|---:|---:|---:|---:|---:|---:|
| Shared | 180 | 240 | 92% | 100% | 1,200 | 0 |
| Replica | 120 | 250 | 91% | 99% | 2,100 | 0 |
| Specialist | 110 | 170 | 97% | 100% | 3,700 | 12,000 |

Require reservation p99 below 150 ms, search p95 below 300 ms, a relevant result in the first three for at least 90% of judged queries, and visibility within five seconds for at least 99% of edits. All three fixtures assume a passing tenant isolation check. In a real review, attach the test evidence behind that field.

Shared fails the reservation gate. Replica costs $25,200 over twelve months. Specialist costs $56,400 including migration. Its annual premium is $31,200. At $8 contribution per incremental fulfilled order, the specialist must generate 3,900 additional orders per year, or **325 per month**, to break even.

Run the [lab instructions](../labs/chapter-030/README.md) and inspect [selection.py](../labs/chapter-030/selection.py). The function subtracts twelve months of additional contribution from specialist cost. At 324 monthly orders the replica has a $96 annual advantage. At 325 both qualify at equal net cost. At 326 the specialist leads by $96. A forecast uncertain by dozens of orders cannot support a confident switch on a one-order margin.

The model assumes constant monthly volume, immediate benefit, no discounting and equal baseline revenue. A three-month migration that delays benefits leaves nine earning months. The threshold becomes $31,200 ÷ (9 × $8), or 433.33 additional orders per earning month. Round up to 434 for a constant whole-order forecast. Record assumptions that can reverse the result alongside the recommendation.

## Worked ADR 030 — isolate catalog reads

**Status** — Proposed for a controlled trial on 2026-12-07. The catalog engineering lead owns the decision. Inventory operations, security and finance have not approved it.

**Context and scope** — Promotion traffic competes with reservation work. Buyers can tolerate brief discovery lag. Checkout must validate stock and entitlement at the authority. The decision covers search routing and excludes changes to the reservation transaction.

**Proposed decision** — Route discovery to an isolated read replica of the existing database. Keep writes and exact reservation lookups on the authority. Use a bounded search connection pool. If freshness falls outside the agreed window, suppress availability claims. If permissions cannot be verified, withhold protected results.

**Alternatives** — Retain the tuned shared deployment as a benchmark because it costs least. Its synthetic reservation p99 misses the target by 30 ms. Specialist search offers better judged relevance, but no evidence currently establishes the required increase in fulfilled orders. Preserve it as a candidate for a controlled experiment.

**Consequences** — The team gains separate read capacity and inherits replica lag, additional infrastructure and another recovery path. Heavy replication can still affect the writer. The team must measure that effect during catch-up. The replica alone provides no independent backup against erroneous source updates.

**Evidence and uncertainty** — The [validation record](../labs/chapter-030/VALIDATION.txt) establishes how the selection rule handles boundaries and invalid inputs. The candidate metrics remain hypothetical. Approval requires workload traces, permission tests, a recovery drill and a reviewed cost estimate.

**Review triggers** — Reopen the decision if a peak trial breaches a mandatory gate, if a tuned shared deployment passes all gates, or if measured incremental contribution covers the specialist premium under a conservative forecast. Review again after the next promotion even if no alarm fires.

## Turn the proposal into production evidence

1. **Freeze the comparison.** Record engine versions, configuration, corpus revision, load-generator seed, client region and cache state. Replay the same one-hour schedule of 2,160,000 searches and 144,000 reservation attempts. Record timeouts beside latency percentiles so a candidate cannot improve its ranking by dropping slow requests.
2. **Check correctness.** Use synthetic tenants with overlapping SKUs. Verify results, counts, suggestions and cache entries after access revocation. Track an edit from source commit to the first correct query response. Reconcile confirmed units against inventory after the run.
3. **Test degradation.** Pause the trial's replica feed, observe the freshness alarm, then resume and time recovery. Verify checkout remains available. The platform team owns replication and capacity. The catalog team owns degraded responses and the security team reviews isolation evidence.
4. **Release gradually.** Compare shadow results without exposing them to customers. Route a small authorized cohort to the replica. On a gate violation, return traffic only to a tested path with sufficient capacity. If the shared database cannot absorb peak search, limit discovery traffic and protect reservations. Rehearse this fallback before expanding the cohort.
5. **Record the outcome.** Attach dated evidence, dissent, approver roles and the next review date. Keep sensitive traces in controlled storage. Reference sanitized aggregates and stable artifact identifiers in the ADR.

## Troubleshooting the decision

| Symptom | Investigate | Response |
|---|---|---|
| Cheapest option wins despite failed isolation | Whether the ranking runs before eligibility | Enforce the gate and retain a failing fixture |
| Two teams reach different totals | Currency, setup period, labor and contribution assumptions | Reconcile one annual cash-flow table before voting |
| Averages improve while checkout stalls | Queue time, timeout counts and peak-window p99 | Repeat the mixed workload with identical arrival times |
| No candidate survives | Missing evidence versus measured violations | Complete missing trials or redesign the failing path |

## Exercises and worked answers

1. **Knowledge check — does an accepted ADR prove that the deployment passed its rollout checks?** No. Record the decision status and deployment evidence separately.
2. **The shared option improves to 149 ms reservation p99. What changes?** With all other inputs fixed and zero incremental orders, shared qualifies at $14,400 annually. Verify the improvement under repeatable peak load.
3. **The replica reports exactly 150 ms. Does it pass?** No. The latency requirement is strict. The 99% freshness requirement is inclusive.
4. **A specialist forecast predicts 500 extra orders but isolation is untested. What wins?** The specialist remains ineligible. Under the original inputs the replica leads until the missing security evidence is supplied.

## Sources and validation

Michael Nygard's [Documenting Architecture Decisions](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions) (2011-11-15, accessed 2026-12-07) explains context, status, decision, consequences and supersession. The thresholds and cost model here are specific to this exercise.

Seven local tests passed on CPython 3.13.15. No production benchmark, commercial forecast validation or independent technical review occurred.

[Master outline](../MASTER-TOC.md) · Next — Chapter 031, Batch ingestion and file delivery
