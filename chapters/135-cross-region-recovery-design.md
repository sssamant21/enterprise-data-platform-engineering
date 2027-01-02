# Chapter 135 — Cross-region recovery design

**Draft · 50 minutes including the lab**  
[Chapter 134](134-backup-strategy-and-recovery-validation.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

Five minutes after a regional outage, the standby processes a test shipment. The dashboard turns green. Dispatchers still see thousands of shipments awaiting allocation. How much spare capacity must the standby provide to clear the queue before trucks leave?

## Learning objectives and prerequisites

By the end you can trace a regional failure through a business workflow, select a recovery architecture, size a standby for ongoing traffic and accumulated work, and define evidence for switching traffic in both directions.

Review recovery objectives, replica promotion and backup validation in Chapters 132–134. The lab uses basic Python and integer arithmetic.

## Define what must survive

A region is a geographic deployment boundary. The useful failure boundary for an application includes every dependency that can stop the workflow. Two regional clusters can still fail together if both need one identity issuer, one artifact repository or a key service reachable only through the failed region.

Start with a specific loss scenario. Assume region A becomes unreachable from the operations team, including its management APIs. Some clients might still reach A. Region B must be able to establish exclusive write authority, read its data and process a valid shipment with A unavailable. An inability to reach A supplies no evidence that A has stopped writing.

Specify three separate acceptance criteria.

- **Recovery point objective (RPO).** How much recent acknowledged state may be missing? Measure the age of a verified, contiguous recovery point at interruption. Specify this per data set.
- **Recovery time objective (RTO).** How long may the critical workflow remain unavailable? Start at interruption and stop at a successful end-to-end operation under the agreed load.
- **Catch-up deadline.** When must the deferred work be cleared? Measure from the same interruption. Track queue age as well as depth so a priority scheduler cannot hide stranded work.

A service can meet its first two objectives and still miss dispatch. Agree on degraded functionality in advance. The dispatch team might accept delayed reporting while requiring every shipment assignment to be unique.

## Choose the recovery pattern

The [AWS recovery strategy guide](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html) describes four common operating models. The following decisions apply to the shipment example.

| Pattern | What exists in B before failure | Main constraint |
|---|---|---|
| Backup and restore | Protected copies and deployment definitions | Retrieval and reconstruction time |
| Pilot light | Core state services, with application components to start or deploy | Provisioning depends on available management services |
| Warm standby | A functioning application at reduced capacity | Traffic may arrive faster than workers can scale |
| Active/active | Both regions process production traffic | Surviving capacity, ownership and conflicting updates |

Choose warm standby for this example. Keep a single allocator authorized to assign shipments. Concurrent regional writers require an ownership rule for every shipment and a way to resolve competing assignments. For a daily report with a generous deadline, restoring from tested copies may be more economical. If scaling cannot be relied on during an incident, pre-provision sufficient running workers. The [static stability guidance](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/static-stability.html) explains the advantage of continuing service with resources already in place.

### Walk the dependency path

| Component | Prepared in advance | Evidence required in B |
|---|---|---|
| Intake | Durable journal outside A's failure boundary, with stable request IDs | Read and reconcile acknowledged receipts without A |
| State | Replicated allocation database, independent backups and replay checkpoints | Verified history, recovery point and compatible schema |
| Execution | Regional images, configuration, worker pools and quotas | Cold worker starts and sustained processing under load |
| Access | Regional network paths, trusted identities and permitted key access | Authenticate and decrypt a synthetic record using recovery permissions |
| Delivery | Traffic controls, durable output records and receiver deduplication | Confirm one assignment per request across retries |

A checkpoint must describe work whose effects actually committed. Persist the allocation and its outbound delivery record in one transaction. On replay, enforce uniqueness by request ID and reject a repeated ID carrying different content. A receiver that cannot deduplicate needs an explicit reconciliation process before resending an uncertain delivery.

## Worked example — sizing the standby

Assume the intake journal preserves all acknowledged jobs and continues accepting 200 jobs per second during the outage. There is no initial backlog. The allocation database is 45 seconds behind a verified cutoff, within its 60-second RPO. Assume the journal can reconstruct all missing allocation effects and that this pre-outage reconciliation finishes within the recovery path below. It does not contribute to the post-start queue in this scenario.

After 60 seconds of detection, three paths start together.

| Path | Seconds |
|---|---:|
| Fence A, then promote and reconcile B | 90 + 120 |
| Scale workers | 150 |
| Verify identity, keys and connectivity | 75 |

Assume the database recovery process has its required access from the outset. The parallel access check covers application clients. Routing and an application probe take another 30 seconds after all paths finish. Readiness takes 60 + max(210, 150, 75) + 30 = **300 seconds**, within the 360-second RTO.

By then, 200 × 300 = 60,000 jobs await processing. At 350 successful jobs per second, new arrivals consume 200 of those slots each second. The remaining 150 clear the queue in 400 seconds. The system is current 700 seconds after interruption.

For a 900-second deadline, 600 seconds remain after readiness. Minimum sustained capacity is 200 + 60,000 / 600 = **300 jobs per second**. This leaves no margin for retries. At 280 jobs per second, catch-up takes 750 seconds after readiness, missing the deadline by 150 seconds. At 200, the queue never shrinks.

## Hands-on lab — test a capacity decision

Use Python 3.13.15 as tested. The [lab](../labs/chapter-135/lab.py) needs only the standard library. Run from the repository root.

```text
python -B labs/chapter-135/lab.py
```

Expect a version line, these results, eight test dots and a final OK.

```text
350 ('REVIEW', 300, 700)
280 ('LATE', 300, 1050)
200 ('SATURATED', 300, None)
```

Each tuple gives the first applicable decision, seconds until ready and seconds until current. REVIEW means the numerical criteria allow further evaluation. No output authorizes traffic switching. HOLD blocks missing fencing or key evidence. UNKNOWN flags invalid inputs. RPO and RTO identify objective breaches. SATURATED means capacity cannot sustain the required flow or drain outstanding work.

Read the deadline test. One extra waiting job at 300 jobs per second pushes the whole-second estimate to 901. The simulation test checks the division formula against a second-by-second countdown for 400 arrival and spare capacity combinations. Try changing the scale delay in a local copy and predict when scaling becomes the longest path.

The model assumes constant rates, immediate full throughput after readiness, no processing during recovery and equal job costs. Fencing and access are synthetic inputs. No network, resources or persistent fixtures are created. Exit finishes cleanup.

## Production rehearsal and return

1. **Prepare.** The service owner approves the failure scope, stop conditions and degraded features. Check permitted data locations, encrypted copies, least-privilege access, replication transfer costs and standby spend. Keep independent monitoring available outside A.
2. **Exercise isolation.** In an approved test environment, remove dependencies on A from the rehearsal path. Use synthetic receipts and a test delivery sink. Record client failure time, replication checkpoints and in-flight IDs. Stop if the exercise could reach production deliveries.
3. **Establish authority.** The incident commander obtains verified fencing evidence. The database owner checks history and reconciles missing receipts. Keep writes closed when ownership or loss exposure is unknown. Escalate a missed RTO without weakening those checks.
4. **Shift gradually.** Route a small test cohort, check request outcomes and stale connections, then increase traffic within measured capacity. Watch completed jobs per second, duplicates, oldest waiting job, retries and downstream throttling. Defer optional work before the critical queue becomes unstable.
5. **Return deliberately.** Treat B as authoritative while rebuilding A. Investigate divergent records, replicate toward A and verify checkpoints. During an approved window drain writes, fence B, establish A's authority and repeat application checks. Restore standby protection and record actual durations in both directions.

Repeat after changes in demand, routing, permissions or deployment dependencies. The [AWS recovery testing guidance](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_dr_tested.html) highlights how a formerly adequate secondary can become undersized.

## Troubleshooting

| Symptom | Investigation |
|---|---|
| Existing workers run but replacements fail | Trace image retrieval, identity issuance and regional quotas from a fresh worker |
| Routing changed but A still receives requests | Inspect pooled connections and cached addresses. Keep fencing enforced |
| Queue grows despite high worker throughput | Compare unique successful deliveries with attempts and inspect receiver limits |
| Database is current but assignments are missing | Compare journal offsets, committed assignments and outbound receipts by ID |

## Exercises and worked answers

1. Scaling takes 330 seconds. When is B ready? At 60 + 330 + 30 = 420 seconds. This exceeds RTO by a minute regardless of later throughput.
2. A prior backlog of 12,000 jobs remains at interruption. What capacity meets the original deadline? With 300 seconds to readiness, 72,000 jobs must drain in 600 seconds. Allow 320 successful jobs per second including arrivals.
3. B has the latest database copy but needs A to renew worker credentials. What should the drill test? Start a fresh worker and renew its identity with A unavailable. Verify access to protected state and the delivery sink.

**Knowledge check.** Is restoring the old routing configuration sufficient for failback? No. A must first incorporate writes committed in B and establish exclusive ownership before accepting work.

## References and validation

The linked AWS architecture whitepapers and Well-Architected Reliability Pillar guidance were consulted on 2027-01-02 UTC. The example uses illustrative timing assumptions independent of any cloud service guarantee.

[Execution evidence](../labs/chapter-135/VALIDATION.txt) covers the offline model. Regional isolation, throughput, receipt reconciliation, identity recovery, fencing and failback require live drills. Independent technical review remains pending.

Next — Chapter 136, Consistency and split-brain protection.
