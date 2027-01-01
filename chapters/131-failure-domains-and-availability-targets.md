# Chapter 131 — Failure domains and availability targets

**Draft · 50 minutes including the lab**  
[Chapter 130](130-security-and-governance-acceptance-lab.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A parcel lookup service runs in three zones. One zone goes offline for ten minutes during a shift change. Halfway through the interruption, a shared identity directory stops answering for one minute. The two incident owners estimate 12,000 and 7,200 failed lookups respectively. Should the service team charge 19,200 failures against its monthly budget?

The answer depends on which requests both incidents affected. This chapter builds a timeline that counts each unsuccessful lookup once and tests how much protection extra zonal capacity buys.

## Learning objectives

Identify shared failure domains, define a measurable availability objective, calculate the impact of overlapping failures and distinguish a capacity improvement from a dependency that still interrupts every request.

You need basic Python, the workload concepts from Chapter 113 and the authorization boundary from Chapter 122. The lab uses synthetic demand and fictional incidents.

## Define availability at the user boundary

A **service level indicator** (SLI) measures an outcome. A **service level objective** (SLO) sets its target over a specified window. The **error budget** is the amount of unsuccessful service the objective permits. The [Google SRE Workbook on implementing SLOs](https://sre.google/workbook/implementing-slos/) describes using good events divided by total eligible events.

For the carrier, define an eligible event as one valid, authorized logical lookup arriving at the service boundary. A good lookup returns the correct tenant-scoped answer within 500 milliseconds. Count overload rejections, timeouts and incorrect answers as bad. Count internal retries under the same logical request. A response sent after the deadline remains a miss even if the worker eventually succeeds.

The fixture assumes every offered lookup is eligible. In production, classify known invalid requests separately and preserve an explicit category for uncertain outcomes. If the directory fails, avoid excluding every affected request simply because authorization could not finish. Set a documented measurement rule for that uncertainty and keep the access check in force.

The target is at least **99.9% good lookups over a rolling 30-day window**. With 20,000,000 eligible requests in a completed window, this permits 20,000 bad outcomes. For a smaller population, round the permitted bad count down to a whole request. With zero eligible events, report insufficient observations.

A time-based 99.9% objective over 30 days permits 43.2 minutes of total unavailability. That conversion does not describe this request-based objective. A minute during shift change can affect more customers than an hour overnight. Use synthetic probes to observe quiet periods and report their results separately.

## Map the failure domains

A **failure domain** is a set of components that can become unavailable together because they share a dependency or event. Components can belong to several domains simultaneously. Replicas in separate zones can share the same software release, identity service or configuration pipeline.

| Domain | Example shared cause | Evidence to obtain |
|---|---|---|
| Process or host | One worker stops accepting traffic | Remaining capacity and time to remove the worker from routing |
| Zone | A local connectivity interruption affects every worker there | Actual placement, routing convergence and surviving throughput |
| Regional dependency | Every zone needs the same identity directory | Behavior during directory interruption and recovery |
| Rollout | A common configuration reaches all zones | Deployment sequence, health checks and rollback time |

[AWS's description of Availability Zones](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/availability-zones.html) illustrates infrastructure isolation within a region. Application dependencies need their own review. Draw the complete path for a lookup, including services used only on cache misses or connection renewal. Ask which components can serve an existing session and which are required to start a new one.

The example uses active workers in zones A, B and C. Every lookup requires the shared directory. Traffic can move between surviving zones immediately. Each zone can complete 50 lookups per second within the deadline. Excess work misses its deadline. These are planning assumptions, including the optimistic assumption of instantaneous routing.

## Worked example — count overlap once

During a 600-second peak, the service receives 120 lookups per second. Zone A is unavailable throughout. The directory is unavailable from second 300 up to, but excluding, second 360. No other failures occur in the 30-day window. The peak's 72,000 requests are already included in the 20 million total.

| Interval in seconds | Effective capacity per second | Bad requests per second | Bad requests |
|---|---:|---:|---:|
| [0, 300) | 100 | 20 | 6,000 |
| [300, 360) | 0 | 120 | 7,200 |
| [360, 600) | 100 | 20 | 4,800 |
| Total | | | 18,000 |

Zone A's loss alone would cause 600 × 20 = 12,000 misses. The directory interruption alone would cause 60 × 120 = 7,200 misses. Adding them counts 60 × 20 = 1,200 misses twice. During the overlap, no more than 120 distinct requests per second can fail.

```text
good requests = 20,000,000 − 18,000 = 19,982,000
availability  = 19,982,000 / 20,000,000 = 99.910%
budget left   = 20,000 − 18,000 = 2,000 requests
```

The service met its objective but consumed 90% of the budget. In the same fixed population, another 17 seconds of complete interruption at 120 requests per second would add 2,040 misses and breach the target. For a rolling window, recalculate as requests enter and leave the window.

### Decide what to improve

Raising each zone's measured capacity from 50 to 60 requests/s lets two surviving zones handle exactly 120 requests/s. The directory still interrupts all 7,200 requests during its outage. The modeled availability rises to 99.964%, leaving 12,800 requests in the budget.

The additional capacity removes 10,800 misses for this trace. It also leaves zero throughput margin during a zone loss at peak. Test above the expected peak before treating the result as a production commitment. If the directory causes most observed failures, improving its continuity may protect more requests than adding application workers.

| Option | Benefit | Remaining exposure or cost |
|---|---|---|
| Reserve capacity in every active zone | Absorbs redirected traffic promptly | Higher steady cost and shared service dependencies |
| Start standby workers on demand | Lower idle capacity cost | Startup, quota and routing delays consume the budget |
| Separate dependency paths | Can reduce common interruptions | More operational state, consistency work and recovery testing |
| Stage deployments by zone | Limits simultaneous rollout impact | Longer rollout and temporary version differences |

## Hands-on lab — replay failures offline

Use Python 3.13.15, the tested interpreter. Run the [standard-library simulator](../labs/chapter-131/lab.py) from the repository root.

```console
python -B labs/chapter-131/lab.py
```

Expect the version line, the following two rows and eight passing tests. Columns are capacity per zone, failed requests, window availability and remaining request budget.

```text
50 18000 99.910% 2000
60 7200 99.964% 12800
```

1. Trace impact through second 300. The set of unavailable domains includes A and the directory. The directory overrides surviving worker capacity for that second.
2. Inspect test_repeated_signal. The same zone incident appears twice. A set of unavailable domains prevents duplicate observations from subtracting the same zone twice.
3. Compare test_weighting's two traces. Losing one zone during a 20-request second costs nothing under the model. Moving the same interruption to a 120-request second costs 20 misses.
4. Read test_budget. With 999 requests the integer budget is zero. One miss puts the budget at −1. With 1,000 requests the same miss leaves exactly zero.
5. Inspect test_grid. Four domains each have two possible states. The sixteen combinations are evaluated against 201 offered rates from zero through 200, yielding 3,216 checks of completed work.

The simulator uses one-second bins and a capacity threshold. It does not simulate latency distributions, queue drain, detection delays or retries. The checks exercise arithmetic across possible states. They assign no probability to any incident. All data disappears on exit.

## Production monitoring and response

Collect logical outcomes at a boundary that observes rejected work. Reconcile counts with worker telemetry and independent client observations. Track window coverage, late events and duplicate identifiers. Preserve a restricted correlation reference without collecting parcel contents. Report tenant and operation breakdowns alongside the fleet indicator so a small carrier's outage remains visible.

The [SRE Workbook on SLO alerting](https://sre.google/workbook/alerting-on-slos/) defines burn rate relative to the error fraction allowed by the objective. During the ten-minute incident, 18,000 of 72,000 requests fail. The observed 25% error fraction divided by 0.1% yields a burn rate of 250. Traffic varies over the day, so estimate remaining request budget using observed counts and an explicit demand forecast. Pair short and long alert windows to distinguish continuing impact from a completed burst.

The service owner defines eligible outcomes. Platform operators maintain placement and capacity evidence. Dependency owners publish recovery behavior. During an incident, preserve authorization and tenant isolation, cap retries and prioritize essential requests. [Google's guidance on cascading failures](https://sre.google/sre-book/addressing-cascading-failures/) explains how overload can spread as surviving components take on more work.

| Observation | Inspect | Response |
|---|---|---|
| Separate incident totals exceed user failures | Overlapping windows and shared request IDs | Reconcile on a single timeline while retaining both causes. |
| Worker dashboards look healthy during a customer outage | Ingress rejections and shared dependencies | Restore visibility at the request boundary. |
| A restored zone triggers another latency spike | Retry volume, warm-up and queued work | Reintroduce traffic gradually and observe deadline success. |
| No events arrive in a normally busy interval | Collection health and independent probes | Label coverage unknown until evidence is reconciled. |

## Exercises and worked answers

1. **The directory outage lasts 120 seconds inside the same zone interruption. How many requests fail?** The remaining 480 seconds lose 20 each. The directory interval loses 120 each. Total misses reach 24,000, exceeding the budget by 4,000.
2. **How much capacity per zone supports 150 requests/s after one of three zones fails?** Each survivor must sustain at least 75 requests/s under the target workload. Add separately justified recovery margin.
3. **The directory recovers at second 360. Why might real failures continue?** Existing deadlines may already have expired. Retries, connection setup and accumulated queues can delay new requests. Measure user outcomes through recovery.

**Knowledge check.** Why keep two incident records when counting a failed lookup only once? The availability indicator measures the customer's outcome. The incident records identify separate causes that may need different corrective actions.

## Validation and references

[Execution evidence](../labs/chapter-131/VALIDATION.txt) records the offline results. The linked Google SRE and AWS architecture material was consulted on 2027-01-01 UTC. The exercise validates synthetic request accounting. Live failover, workload capacity, monitoring completeness and independent technical review remain unverified.

Next — Chapter 132, RPO, RTO and recovery dependencies.
