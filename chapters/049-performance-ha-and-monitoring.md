# Chapter 049 — Performance, HA and monitoring

**Draft · 35 minutes including lab**  
Prerequisites — Query plans, replica sets and [read/write guarantees](044-replication-and-read-write-guarantees.md).

## Learning objectives

Define a user-visible availability indicator, estimate recovery time under continuing traffic, and distinguish an election from full service recovery. Use a controlled workload to tell apart slow queries, pool contention and replication delays.

## The primary is back. Why are orders still late?

A distributor accepts dispatch requests through a durable queue. During a ten-second interruption, 80 new orders arrive each second. The database elects a primary and starts draining work. The operations dashboard reports a healthy primary, yet the dispatchers still see delayed confirmations. At the moment writes resume, 800 orders are waiting.

High availability (HA) starts with a promise about an operation. Here a good request produces one authorized, durable dispatch receipt within two seconds of entering the service. Count a logical request once, including any retries in its elapsed time. Count errors and timeouts against the objective. Exclude a caller cancellation only if the written service contract specifies it. Track accepted work that has yet to reach its deadline as pending.

## Budget for recovery

Assume independent requests, a durable queue large enough for the interruption, constant arrival rate and 120 completed operations/s after recovery. At 80 arrivals/s, spare capacity is 40/s. The backlog drains in 800 ÷ 40 = **20 seconds after writes resume**. The system reaches an empty queue 30 seconds after the interruption began. Some orders have already missed the deadline. Clearing the queue restores capacity for future work.

| Recovery scenario | Work arriving per second | Applied per second while busy | Backlog after 20 seconds of recovery |
|---|---:|---:|---:|
| Normal load | 80 | 120 | 0 |
| Capacity matches arrivals | 80 | 80 | 800 |
| Additional retry attempts | 100 | 120 | 400 |

The retry scenario assumes each extra attempt consumes the same work as a new request. Idempotent receipt lookups can cost less. Measure their actual cost. Bound admission, stagger retries within their remaining deadlines and reserve capacity for receipt reconciliation. A retry budget expressed in attempts protects capacity only when attempt costs are comparable.

## Build a measurement path

| Observation point | Record | Diagnostic question |
|---|---|---|
| Client or gateway | Logical requests, first submission, final outcome, end-to-end histogram | How many users received the promised result in time? |
| Service | Queue age, queue depth, connection checkout and server selection duration | Was the delay incurred before a database command began? |
| Database | Query shape, examined documents, execution duration, lock waits and disk latency | Did access cost increase for the same result? |
| Replica set | Primary transitions, applied progress, replication lag and acknowledgment latency | Can the selected read and write policies still complete? |

Label metrics by bounded operation and outcome. Keep individual IDs in restricted diagnostic records. Limit access to captured query samples and avoid logging customer documents. Observe synthetic probes from the same network and authorization path as the application. An independent probe can distinguish a quiet service from a broken telemetry pipeline.

A 99.9% good-request objective allows ten bad outcomes per 10,000 requests. If 9,980 succeeded within the deadline, 20 were bad. The observed bad fraction is 0.2%, twice the allowed 0.1%. A burn rate of two describes budget consumption relative to traffic in the measured window. Use short and long windows together to detect sustained harm while preserving sensitivity to severe incidents. With zero observed traffic, the fraction is undefined. Report coverage and probe health separately. [Google SRE Workbook on alerting against SLOs](https://sre.google/workbook/alerting-on-slos/)

## Test the failure path

In a three-member deployment with three voting data-bearing members, place members across failure domains and verify network paths between them. Election requires an eligible candidate and majority votes. Write availability during a primary transition also depends on discovery, connection pools, deadlines and the chosen write concern. A recovering member can compete for disk and network capacity. Measure throughput after failover with a member down. [MongoDB 8.0 replica set elections](https://www.mongodb.com/docs/v8.0/core/replica-set-elections/)

For a staging trial, predeclare a workload, service deadline and stop conditions. Use synthetic dispatch IDs and retain client-side receipts. Run a baseline with representative key skew, read/write mix and payload sizes. Conduct a controlled primary transition under the same arrival schedule. Record the last good response, election completion, first successful write, return of deadline compliance and completion of receipt reconciliation. Compare successful dispatch IDs and quantities against the client ledger. An acknowledged write with an uncertain external side effect requires its own reconciliation.

If the service must recover within 60 seconds, allocate that budget across detection, transition, discovery and queue drainage. Verify acknowledged data against the recovery-point objective separately. A service can regain throughput while still missing receipts. Restore backups in a separate environment to cover data corruption that replication could propagate.

## Lab — calculate the queue after failover

Run the discrete-time fixture, then inspect the last two queue depths in the baseline recovery. They are 40 and zero. Change recovery capacity on paper to 100/s while arrivals stay at 80/s. The initial 800 requests now require 40 seconds to drain. Compare this with the retry scenario, which produces the same spare capacity by increasing arrivals. [Runbook](../labs/chapter-049/README.md) · [Executable fixture](../labs/chapter-049/capacity.py)

The simulation counts work in one-second buckets. It assumes no drops, no priority classes and a fixed cost per attempt. It cannot infer a per-request latency percentile from queue depth alone. The error-budget test takes independently supplied good and total counts. Production instrumentation needs both measurements.

## Troubleshooting and ownership

| Symptom | Check first | Response |
|---|---|---|
| Client p99 rises while command execution stays flat | Checkout wait, server selection and queue age | Bound concurrent work and locate the saturated dependency before enlarging pools |
| A few query shapes dominate disk reads | Examined-to-returned counts, working set and indexes | Test a scoped index against both query and update costs |
| Primary returns but backlog stays level | Arrival rate including retries versus completion rate | Reduce duplicate work or add measured spare capacity |
| Good-request chart goes blank | Exporter age, ingress counts and independent probes | Restore observation coverage and preserve the uncertain interval |

The database team owns election and restore drills. The service team owns request identity, retry behavior and the definition of good. The on-call team owns actionable alerts with a bounded response. Budget for standby compute, replica traffic, telemetry retention and load-test capacity. Compare candidate topologies at the same recovery target and write durability.

## Exercises and worked answers

1. **How much spare throughput drains 800 requests within eight seconds?** 100 operations/s above continuing arrivals. At 80 arrivals/s, the service needs 180 completions/s.
2. **Can a healthy election satisfy a two-second deadline by itself?** The client still needs discovery, queue service and acknowledgment within the deadline.
3. **What if the dashboard drops timed-out requests from the denominator?** The reported fraction becomes optimistic precisely when users experience failures. Reconcile request starts with terminal outcomes.
4. **When is a larger connection pool appropriate?** When measurement shows pool limits constrain useful concurrency and the database has capacity to serve it. Otherwise additional concurrency can lengthen queues.

## Validation

Sources above were consulted on 2026-12-13. Five deterministic tests passed on CPython 3.13.15. Live failover, measured load, security controls and independent review await validation. [Test record](../labs/chapter-049/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 050, MongoDB production integration lab
