# Chapter 112 — Shared versus dedicated infrastructure

**Draft · 50 minutes including the lab**  
[Chapter 111](111-tenant-models-and-isolation-requirements.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

Three carriers use the same parcel platform. Two submit their largest batches at different times. The third requires exclusive processing workers. A proposal gives every carrier a separate deployment. How much of that proposal follows from the requirement, and how much buys additional isolation?

## Learning objectives

You will map an isolation requirement to the affected infrastructure, calculate capacity from coincident demand, compare three placements under the same failure assumption and design a reversible tenant move.

You need Chapter 111's tenant model, basic queueing concepts and Python. The lab evaluates a small deterministic model. Chapter 113 covers the measurements needed to replace its assumptions.

## Draw the boundary around the resource

A **pool** is a group of resources that can serve the same set of tenants. A **dedicated** pool admits work from one tenant. A **hybrid** design combines shared and dedicated components. State the component whenever you describe isolation. Exclusive application workers can still contend for a shared database, network link or identity service.

Start with the effect the customer needs to prevent. If an import consumes all worker slots, separating the work queues and reserving execution capacity may suffice. If a customer must restore a database independently, separate workers leave that requirement unresolved. If the requirement concerns physical hosts, a separate application process alone gives no evidence about host placement.

| Layer | Shared design | Reason to separate | Evidence to collect |
|---|---|---|---|
| Ingress | Common gateway with tenant-aware limits | One tenant consumes connection slots | Accepted and rejected traffic per tenant |
| Compute | Workers draw from per-tenant queues | Exclusive execution or predictable scheduling | Placement inventory and dispatch records |
| Storage | Shared tables with scoped access | Independent recovery or maintenance | Restore drill and impact on other tenants |
| Operations | Common rollout and configuration service | A bad rollout could affect every customer | Staged deployment and rollback results |

A repeated infrastructure unit serving a subset of tenants is often called a **deployment stamp**. [Microsoft's deployment stamp pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/deployment-stamp) describes this approach. A platform can assign several carriers to one stamp and dedicate another to a large carrier. Track dependencies outside each stamp. A single configuration change can still reach the entire fleet.

## Worked example — size the pools

Our synthetic carriers A, B and C submit equal-cost jobs. The four columns represent the **same four consecutive UTC minutes** for all carriers. Assume these rates are representative for the calculation. Four minutes would be insufficient for a purchasing decision.

| Jobs per minute | Minute 1 | Minute 2 | Minute 3 | Minute 4 | Individual peak |
|---|---:|---:|---:|---:|---:|
| A | 90 | 20 | 20 | 20 | 90 |
| B | 20 | 90 | 20 | 20 | 90 |
| C | 30 | 30 | 80 | 30 | 80 |
| All carriers | 140 | 140 | 120 | 70 | 140 combined |

Each worker can nominally complete 100 jobs per minute. We budget 80 jobs per minute per worker to allow for variability. Each pool must have at least one operating worker and enough provisioned capacity to lose one worker while serving its peak. Assume immediate redistribution and no other bottleneck. Each provisioned worker costs an illustrative $1.20 per hour, including the spare.

For each proposed pool, add the members' demand within each minute and take the largest sum. Call that peak P. Round P / 80 upward to a whole worker, enforce a minimum of one and add one worker for failure.

```text
workers = max(1, ceil(P / 80)) + 1
hourly cost = 1.20 × sum of provisioned workers across pools
```

The planning margin and the spare cover different events. The first limits normal load on a surviving worker. The second keeps enough workers available after a loss.

| Placement | Pool peaks in jobs/min | Workers | Hourly cost | C has exclusive workers |
|---|---|---:|---:|---|
| Shared ABC | 140 | 3 | $3.60 | No |
| Hybrid AB and C | 110, 80 | 3 + 2 | $6.00 | Yes |
| Dedicated A, B and C | 90, 90, 80 | 3 + 3 + 2 | $9.60 | Yes |

**Choose the hybrid placement for this case.** It meets C's worker requirement and costs $3.60 less per hour than three separate pools. Over 720 continuously provisioned hours, that difference is $2,592. Additional storage, traffic, licenses and operating labor are outside the model. A and B must still demonstrate acceptable performance under contention.

### What changes when bursts coincide?

Move each carrier's largest minute to minute 1 without changing any carrier's total volume. Shared peak demand rises to 260 jobs per minute. The shared design needs five workers. The hybrid design now needs four workers for AB and two for C. Dedicated demand remains eight workers. A change in timing alone reduces the hybrid savings against dedicated from three workers to two.

To measure this effect, retain timestamped demand series. Summing individual maxima assumes coincidence. Averaging across the entire day hides short overloads. Even aligned minute totals can conceal a burst concentrated in the first few seconds.

## Hands-on lab — challenge the placement

Use the tested Python 3.13.15 interpreter. The [lab](../labs/chapter-112/lab.py) uses the standard library and creates no infrastructure. From the repository root run

```console
python -B labs/chapter-112/lab.py
```

Expect the version and three placement lines followed by nine passing tests. Each tuple is (peak jobs per minute, provisioned workers). The final integer is cents per hour.

```text
3.13.15
shared {'ABC': (140, 3)} 360
hybrid {'AB': (110, 3), 'C': (80, 2)} 600
dedicated {'A': (90, 3), 'B': (90, 3), 'C': (80, 2)} 960
```

1. **Separate feasibility from pricing.** The demonstration prices all three arrangements. Inspect test_exclusive to see the planner reject ABC when C must be alone. The fixture uses single-character tenant IDs. Use structured membership lists for real identifiers.
2. **Check the input contract.** test_coverage rejects missing, extra and repeated assignments. test_samples checks sample counts and values. The model assumes that positions already refer to matching minutes. Production ingestion must verify timestamps and distinguish missing samples from observed zeros.
3. **Remove capacity.** In test_second_loss_and_recovery, ABC starts with three workers. With one failed worker the remaining budget is 160. With two failed workers the budget falls to 80, leaving a shortfall of 60 jobs per minute. Restoring one worker removes the ongoing shortfall.
4. **Check rounding.** test_minimum_size examines all integer demands from 0 through 400. For each pool above the two-worker minimum, removing one provisioned worker would violate the one-loss budget.
5. **Reorder the observations.** test_aligned_bursts sorts each series independently to construct a stress case. Compare the result with the unchanged dedicated cost. Preserve chronological order when estimating ordinary operating costs.

All calculations run in memory and finish when the process exits. The experiment models capacity arithmetic. It does not time actual requests or exercise an orchestrator.

## Production design and operation

**Contain interference.** Use per-tenant queue limits, fair scheduling and separate admission budgets for long imports. Track the oldest queued job alongside throughput. [Microsoft's noisy neighbor guidance](https://learn.microsoft.com/en-us/azure/architecture/antipatterns/noisy-neighbor/noisy-neighbor) discusses contention on shared resources. In Kubernetes, [multi-tenancy guidance](https://kubernetes.io/docs/concepts/security/multi-tenancy/) describes namespace quotas and other controls. A quota caps resource use. Demonstrate available capacity under load separately.

**Protect the routing decision.** The platform team owns a versioned directory mapping a tenant to its allowed pool. Derive tenant scope from a current authorization decision. Workers verify that the job belongs to a permitted tenant and placement generation. If C's pool is unavailable, queue within its approved limits or reject the work. Automatically sending C to AB would break the placement contract.

**Move a tenant deliberately.** Provision the target, verify its policies and capacity, and record a queue checkpoint. Pause dispatch for the moving tenant, drain or account for in-flight work, then switch the directory generation and resume from the checkpoint. Reject stale workers' attempts to commit results and deduplicate retries by tenant and job ID. Reconcile accepted jobs against completions, outstanding work and explicit failures. Roll back only to an eligible placement after accounting for work committed on the new pool. For C, that requires another exclusive pool or a controlled pause.

**Budget for recovery.** Suppose a two-worker loss lasts one minute at ABC's peak and excess jobs wait. The backlog reaches 60 jobs. After one worker returns, the spare processing budget is 160 − 140 = 20 jobs per minute. Clearing the queue takes three more minutes at that rate. A healthy worker count can coexist with delayed deliveries.

## Troubleshooting

| Symptom | Inspect | Response |
|---|---|---|
| Dedicated workers are idle while requests stall | Shared database waits and gateway queues | Address the saturated dependency before adding workers. |
| Mixed traffic misses the latency target | Tenant queue age and job duration distribution | Separate long jobs and replay the measured mix. |
| Fleet cost exceeds the estimate | Minimum pool sizes, idle hours and retained migration capacity | Reconcile billed worker-hours against the placement directory. |
| Jobs remain queued after a move | Placement generation and acknowledged checkpoint | Pause dispatch and reconcile ownership before resuming. |

## Exercises and worked answers

1. **C rises from 80 to 81 jobs per minute. What happens?** Its exclusive pool now requires two active workers and one spare. The original hybrid plan rises to six workers at $7.20 per hour.
2. **Can a second spare in AB protect C?** C cannot use it under the stated contract. To tolerate two simultaneous losses in C at 80 jobs per minute, provision three workers there.
3. **An outage removes a host holding both of C's workers. Was the arithmetic wrong?** The model assumed one worker loss. Design and test placement across independent failure domains for a host-loss requirement.

**Knowledge check.** Why can two workloads with identical daily volume need different pool sizes? The largest simultaneous demand and the allowable delay determine how much work must fit into each interval.

## Validation and references

[Execution evidence](../labs/chapter-112/VALIDATION.txt) records the offline checks. The linked Microsoft and Kubernetes guidance was consulted on 2026-12-28 for architecture concepts. No cloud product version, vendor price or measured throughput underlies the illustrative inputs. Live benchmarking, placement enforcement, failover drills and independent technical review remain pending.

Next — Chapter 113, Workload characterization and benchmarks.
