# Chapter 010 — Requirements, constraints and architecture trade-offs

A distribution supervisor has two complaints about the dispatch board. Sometimes the screen takes too long to open. Sometimes it opens immediately and shows a dock that closed half a minute ago. An engineer can improve the first measure by caching for longer and make the second complaint more frequent. Before selecting a design, the team needs to agree which delay the dispatcher can tolerate and what happens when that limit is crossed.

**Preparation.** Read [Chapter 009](009-cloud-and-on-premises-deployment-models.md). Allow 35 minutes with basic Python. By the end you can turn a stakeholder request into an acceptance scenario, compare designs against the same evidence, and record the condition that would change a decision.

## Define what the system owes the operator

A **functional requirement** describes a capability such as listing available docks. A **quality requirement** describes how well that capability must work under specified conditions. A **constraint** limits the acceptable design space. An existing terminal fleet may require a particular protocol. A **preference** determines which acceptable option the owner would choose. Lower operating cost is a preference here. A fixed spending ceiling would instead be a constraint. An **assumption** is a claim the decision depends on, such as projected peak traffic. Give it an owner and a verification date.

Specify a quality requirement as an observable scenario. During a 30-minute shift change, 40 board refreshes arrive per second. The operations team wants the 95th-percentile end-to-end refresh latency to be at most 200 ms and the oldest source watermark displayed during the exercise to be at most 10 seconds behind the observation time. These synthetic targets belong to the example. A production definition must also count failed or timed-out attempts and specify separate availability and overload criteria. A fast error response cannot qualify as a successful refresh.

Record what decisions depend on the screen. Dispatchers use it to plan the next move. A separate command against the authoritative dock service grants a reservation. Every candidate must preserve that ownership boundary and enforce facility-level authorization. A latency result says nothing about those two properties. Verify them with concurrent claim tests and cross-facility access tests before approving deployment.

## Compare like with like

Consider three implementations of the same board. Direct reads query the operational primary. A read replica exposes the same schema with asynchronous replication. An event-fed projection maintains a compact board representation keyed by facility. Run each against the same synthetic trace, dataset, access scope and refresh semantics. Include authorization, rendering, cache warm-up and the cost of operating each design. The figures below are illustrative inputs for reasoning, not benchmark results or vendor prices.

| Board design | p95 refresh | Maximum observed source age | Illustrative total per month | Main operational dependency |
|---|---:|---:|---:|---|
| Direct primary reads | 310 ms | 0 s | $800 | Headroom on the operational database |
| Read replica | 175 ms | 8 s | $1,100 | Replication can keep up and expose an applied position |
| Event-fed projection | 90 ms | 24 s | $950 | Consumer replay, lag monitoring and schema compatibility |

For this fixture the latency constraint eliminates primary reads and the age constraint eliminates the projection. The replica has 25 ms of latency margin and two seconds of freshness margin. A small deterioration in either dimension can change the answer. In a deployment, expose source age to the reader and route, wait or stop displaying the board when the feed exceeds its limit. Observing a maximum of eight seconds during a finite trial does not establish a future worst case.

Now change one requirement. If the dispatch supervisor accepts a 30-second age limit for this *planning* screen, both replica and projection qualify. The projection saves $150 per month in this example. Its eligibility begins at 24 seconds because the limit is inclusive. Keep the original 10-second policy in the decision record until its owner actually changes it. Reclassifying a requirement to make a favorite design win is a change to the business agreement.

## Account for uncertainty and failure

A spreadsheet can conceal weak evidence. Record whether each value came from a traffic replay, a supplier specification, an invoice or an estimate. An absent freshness measurement is unknown. Giving it the numeric value zero quietly turns missing evidence into the strongest possible result. If two feasible options have the same estimated cost, expose the tie and collect evidence about operational effort or recovery. If every option fails, revisit the design or negotiate the requirement with its owner.

| Experiment | Evidence to collect | Consequence for the decision |
|---|---|---|
| Pause replica application during shift change | Time to detect stale data, board behavior and load on any fallback | Reject an unbounded primary fallback that could delay authoritative reservations. |
| Replay events after a consumer restart | Oldest unapplied event, gaps, duplicate effects and elapsed recovery time | Estimate the projection’s catch-up capacity and budget for retained history. |
| Double one busy facility’s traffic | Per-facility latency, timeouts, primary write latency and cost | Reconsider a choice that passes fleet averages but fails the busiest facility. |

Have the service owner and dispatcher agree on the acceptable degraded experience. Have the platform team measure replication and replay, the security owner exercise tenant isolation, and finance check cost assumptions at the same demand level. Include monitoring, spare capacity, support and on-call labor. A simpler design can be economical at one traffic level and expensive at another.

## Leave a decision that another engineer can revisit

A short architecture decision record preserves the context, alternatives, decision, consequences and evidence. For this case, record a **proposed** replica-backed planning board, the 200 ms and 10 s limits, and the fixture that makes the replica the sole feasible candidate. Keep writes on the dock service. Before rollout, replace fixture values with repeated shift-change trials, exercise stale-read behavior and confirm access controls. Release to one facility first. Retain the prior read route behind a bounded traffic switch and test rollback under peak load.

Assign an owner to the decision. Review it after a service objective changes, a traffic increase consumes the measured margin, or the recurring cost exceeds the agreed budget. Keep superseded records so a later team can reconstruct why a once-rejected alternative became feasible. The Software Engineering Institute’s [ATAM report](https://www.sei.cmu.edu/library/atam-method-for-architecture-evaluation/) develops scenario-based reasoning about architectural risks and trade-offs. Michael Nygard describes the lightweight record format in [Documenting Architecture Decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions). Both were consulted December 4, 2026.

## Lab and worked questions

Run the [decision lab](../labs/chapter-010/README.md). It evaluates inclusive limits, reports missing evidence and identifies the lowest-cost feasible candidates. The [execution record](../labs/chapter-010/VALIDATION.txt) gives the tested scope.

1. **At a 200 ms latency limit and a 23-second age limit, which design qualifies?** The replica. The projection misses the age limit by one second. At 24 seconds the projection also qualifies and has the lower modeled cost.
2. **What if the replica’s freshness instrument stops reporting?** Mark its evidence unknown and investigate. With the original limits, the remaining evidence supports no qualified choice.
3. **Can a high weighted score offset a facility isolation failure?** The access constraint excludes the design until it is corrected and verified. Weights can help compare preferences among options that meet mandatory requirements.

This closes Part I. The next design question is who owns the dock facts and the decisions made from them, the subject of Part II.
