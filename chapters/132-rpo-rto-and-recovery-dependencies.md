# Chapter 132 — RPO, RTO and recovery dependencies

**Draft · 50 minutes including the lab**  
[Chapter 131](131-failure-domains-and-availability-targets.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

At 10:00 UTC the carrier's settlement service stops accepting requests. The order team can restore a snapshot from 09:56. The payment team has one from 09:58. Can the incident lead promise that no more than four minutes of business activity are at risk?

Only if the teams can reconstruct a consistent state that recent. The newest verified release shared by both stores in this exercise covers activity through 09:48. Finding that release answers one recovery question. Determining when customers can use it answers another.

## Learning objectives

Define recovery objectives for a business operation, identify a common recovery point across stores, calculate elapsed time from a dependency graph and distinguish a planning estimate from the result of a recovery exercise.

You need the release and reconciliation concepts from Chapters 106 and 126, the failure domains from Chapter 131 and basic Python. The lab uses synthetic release manifests and integer minutes.

## Put two clocks on the incident timeline

The [recovery point objective (RPO)](https://csrc.nist.gov/glossary/term/recovery_point_objective) specifies the point to which data must be recoverable. Teams often express it as the maximum tolerable gap between a disruption and the recovered data cutoff. The [recovery time objective (RTO)](https://csrc.nist.gov/glossary/term/recovery_time_objective) sets the time available to restore an agreed service capability. Define the start and finish events explicitly so every team measures the same interval.

For this exercise, the business owner sets an RPO of 15 minutes and an RTO of 60 minutes. The clock starts when service is interrupted. Recovery ends when the service can process authorized settlement requests using reconciled balances at the agreed minimum load. Detection, isolation and validation count toward elapsed time.

```text
09:45          09:48           10:00                  10:52       11:00
oldest         verified        disruption             modeled     service
acceptable     cutoff                                 return      deadline
```

The 12-minute gap is potential exposure. Determining which transactions are actually missing requires comparing acknowledged work with restored records and any replayable history. At a steady 40 accepted operations per minute, 480 operations fall in that interval. Some may still be recoverable from a separate journal.

A monthly availability target from Chapter 131 measures accumulated service outcomes. A single incident can exceed its recovery deadline even when the monthly objective remains achievable. Track both.

## Choose an objective the business can evaluate

Ask the settlement owner how long dispatch can operate without current balances, how much manual reconciliation the team can handle and what happens when a payment status is uncertain. Document the operation, failure scenario, required data, minimum throughput and acceptable degraded behavior. [AWS Well-Architected guidance on recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html) connects downtime and data loss targets to business needs.

| Recovery design | Benefit | Dependency or cost to test |
|---|---|---|
| Restore a verified backup | Lower standing infrastructure cost | Provisioning, transfer, replay and validation time |
| Maintain a warm standby | Less work to start serving | Replication delay, configuration drift and spare capacity |
| Operate multiple active locations | Surviving locations can continue some operations | Consistency, routing, conflict handling and shared dependencies |

Select a design per scenario. A standby can help during a host outage. If an incorrect business update has propagated, a prior verified release and selective reconciliation may be necessary. Retain evidence for both paths.

## Worked example — select a common release

The synthetic catalog records four business cutoffs. Each release ID represents a coordinated manifest with compatible order and payment positions. A check mark means that the corresponding team has verified its component of that release.

| Release | UTC cutoff | Orders | Payment ledger |
|---|---|---|---|
| r1 | 09:30 | Yes | Yes |
| r2 | 09:48 | Yes | Yes |
| r3 | 09:56 | Yes | No |
| r4 | 09:58 | No | Yes |

Intersect the verified release sets, exclude any cutoff after the incident and select the newest remaining release. The intersection is r1 and r2. At 10:00, r2 meets the 15-minute objective with three minutes to spare. If the ledger team can verify only r1, the gap increases to 30 minutes.

The common release convention is an assumption of the exercise. Independent databases do not automatically share a transaction boundary. In production, record each source position, schema revision, transaction inclusion rule and verification result in a manifest. If the stores use different positions, prove that the replay procedure accounts for every business event across the boundary. Equal timestamps alone cannot establish that property.

## Calculate the time to restore service

A **critical path** is a dependency chain that sets the earliest possible finish. Independent tasks can overlap if the necessary people, capacity and permissions are available. A task with multiple prerequisites must wait for the last one to finish.

| Step | Prerequisites | Duration, minutes | Finish after disruption |
|---|---|---:|---:|
| Detect and declare | None | 4 | 4 |
| Isolate affected writes | Detect | 6 | 10 |
| Establish authorized key access | Isolate | 5 | 15 |
| Prepare recovery network | Isolate | 8 | 18 |
| Restore both stores | Keys and network | 20 | 38 |
| Verify current access policy | Network | 12 | 30 |
| Reconcile balances | Restore and policy | 9 | 47 |
| Validate and return traffic | Reconcile | 5 | 52 |

The rows sum to 69 minutes. The modeled schedule takes **52 minutes** because key access overlaps network preparation and policy verification overlaps restoration. The slowest chain runs through detection, isolation, network preparation, restoration, reconciliation and service validation.

The key team normally finishes three minutes before the network team. If key access takes 20 minutes, restoration begins at minute 30. Service returns at minute 64, four minutes late. At a key duration of 16 minutes, service returns at the exact deadline. That leaves no margin for a retry.

If one operator must perform both network and key preparation sequentially, their durations add. Record that resource constraint as an ordering dependency. The planner otherwise assumes both tasks can start at minute 10.

## Hands-on lab — evaluate both objectives

Use the tested Python 3.13.15 interpreter. Run the [standard-library lab](../labs/chapter-132/lab.py) from the repository root.

```console
python -B labs/chapter-132/lab.py
```

Expect the version line, these four rows and eight passing tests. The columns are scenario, selected release, gap in minutes, elapsed minutes, RPO met and RTO met.

```text
baseline r2 12 52 True True
older r1 30 52 False True
delay r2 12 64 True False
boundary r2 12 60 True True
```

1. Inspect recovery_point. The fixture uses minutes since midnight UTC. The incident is minute 600 and r2 covers minute 588. A missing store, unknown release or empty intersection stops the calculation.
2. Follow schedule. Each step finishes at its duration plus the greatest finish time among its parents. When no pending step can start, the function reports a missing prerequisite or a cycle.
3. Read test_independent_goals. The older release changes only the recovery point. The key delay changes only elapsed time. The exercise holds restoration duration fixed across releases. A real older release may require more replay.
4. Inspect test_grid. It varies key access and policy verification independently from zero through 30 minutes. For each of 961 combinations, it compares the graph result with the longest of three explicit paths.

```text
key path     = 44 + key minutes
network path = 52
policy path  = 32 + policy minutes
```

The model uses in-memory records and requires no cleanup. It neither opens a database nor performs a failover. It assumes every mandatory activity leads to the final serve step. Review that property whenever changing the graph. A missing edge can make a schedule look faster even if every named task appears in the inventory.

## Turn the estimate into recovery evidence

Use [NIST SP 800-34 Revision 1](https://csrc.nist.gov/pubs/sp/800/34/r1/upd1/final) as a reference for contingency planning. Assign a business owner to each target and a technical owner to each dependency. Rehearse in an isolated environment with synthetic transactions and record observed times separately from the plan.

- **Before the exercise**, verify the inventory of backups, manifests, replay positions, recovery identities, keys, network paths and operator assignments. Establish the permitted scope and stop conditions.
- **During restoration**, keep the recovered environment isolated from live writers and external dispatch. Record the last acknowledged transaction and the recovered position for each source. Enforce current access and preservation decisions before reopening any data.
- **At reconciliation**, compare order identities, payment references and totals independently. Identify pending transactions and confirm how retries avoid duplicate settlement. Keep unresolved items out of automatic delivery.
- **At service return**, verify an authorized workflow, a denied workflow, the minimum throughput and the response deadline. Record when all acceptance conditions hold. Continue monitoring queued work until normal service resumes.

Keep evidence references and timestamps in restricted records. Separate the person authorizing a return to service from the person operating the recovery environment where the release policy requires it. Review the cost of standby resources against measured minutes saved on the critical path.

| Observation | Investigate | Decision |
|---|---|---|
| Each database is recent but no release matches | Manifest completeness and replay boundaries | Keep the service isolated until a consistent state is established. |
| A faster restore does not improve the finish | Policy, identity and network completion times | Recalculate the critical path before adding capacity. |
| Database checks pass but clients cannot transact | Routing, authorization and connection initialization | Continue the recovery clock until the business operation works. |
| Recovered totals agree but transaction IDs differ | Duplicate and omitted events | Reconcile by identity before accepting settlement. |

## Exercises and worked answers

1. **Detection takes 14 minutes instead of four. Does the baseline meet its RTO?** Every subsequent step shifts by ten minutes. Elapsed time becomes 62 minutes, two minutes over target.
2. **Only r1 is available. Would reducing restore time by ten minutes fix the RPO?** The gap remains 30 minutes. Recover a later consistent position or escalate the unmet objective to the business owner.
3. **Policy verification takes 31 minutes while key access takes five. When does service return?** The policy branch ends at minute 49. Reconciliation and validation add 14 minutes, producing a 63-minute schedule.

**Knowledge check.** Why record the data cutoff and service return separately? One measures the business history available after recovery. The other measures the time users waited for a usable service.

## Validation and references

[Execution evidence](../labs/chapter-132/VALIDATION.txt) records local results. The linked NIST and AWS materials were consulted on 2027-01-02 UTC. The exercise validates release selection and schedule arithmetic. Live recovery, transaction completeness, access enforcement, throughput and independent technical review remain unverified.

Next — Chapter 133, Database replication and failover.
