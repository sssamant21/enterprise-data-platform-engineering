# Chapter 133 — Database replication and failover

**Draft · 50 minutes including the lab**  
[Chapter 132](132-rpo-rto-and-recovery-dependencies.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier settlement service loses contact with its writer. Standby B can show one more settlement than standby A. The incident commander wants to switch to B. Which records would that decision put at risk?

## Learning objectives

After this chapter you can distinguish durability from visibility, choose a replication policy for a failure domain, and explain what evidence an operator needs before switching writers.

Prerequisites include transaction commits, write-ahead logging and the recovery point and recovery time objectives (RPO and RTO) from Chapter 132.

## How a commit travels

Replication maintains another copy of database state. In physical log shipping, a writer records changes in a write-ahead log (WAL). A standby receives log bytes, writes them, flushes them to durable storage and replays them to reconstruct database state. Each step answers a different question. A network receipt proves delivery. A durable flush tells us what can survive a restart under the storage contract. Replay determines what a fresh read snapshot can see once the transaction commits.

Failover transfers write authority after a failure. A planned switchover can first stop new writes and drain outstanding transactions. An unexpected partition removes that convenience. The writer may still be serving clients on the other side. Two writable copies can accept incompatible changes to the same settlement, a condition called split brain. Fencing means preventing the previous writer from accepting further writes, including after it restarts.

## Architecture and trade-offs

Consider a writer in zone 1, a synchronous standby in zone 2 and an asynchronous disaster recovery copy in another region. Applications use one writer endpoint. A separate control service coordinates elections across independent failure domains. The election identifies a candidate. The system must also enforce exclusive write authority and establish which history that candidate holds.

| Policy | What a successful commit can establish | Operational cost |
|---|---|---|
| Local durable commit with asynchronous shipping | Local persistence, with a possible gap on another server | Low foreground latency, possible loss after writer failure |
| Required remote durable flush | Persistence on the required remote copies as well | Network and storage delay, blocked acknowledgements if too few copies respond |
| Required remote replay | Visibility to new snapshots on the acknowledging standbys | Replay stalls can delay foreground commits |

In [PostgreSQL 17 streaming replication](https://www.postgresql.org/docs/17/warm-standby.html), synchronous standby selection can use priority or a quorum. With synchronous standbys configured and ordinary durability settings, [synchronous_commit](https://www.postgresql.org/docs/17/runtime-config-wal.html) set to **on** waits for the required remote flushes. **remote_apply** waits for replay. An empty synchronous standby list removes the remote wait. Audit transaction-level overrides. A successful synchronous commit in zone 2 gives no guarantee about the asynchronous regional copy.

For a product catalog with tolerable staleness, asynchronous readers can absorb browsing load. Route a customer's immediate post-update read to the writer if the selected reader cannot demonstrate sufficient replay. For an infrequently updated internal directory with a generous RTO, tested restoration may cost less than continuously operating a standby. Replication also copies mistaken updates. Preserve independently recoverable backups.

## Worked example — carrier settlements

Use a synthetic ledger with exactly one event per transaction, consecutive IDs starting at 1, no gaps or concurrent writers, and an independently verified final acknowledged prefix through 500. Assume no ambiguous commits, a common history, verified fencing and no other log source. The business permits zero missing acknowledged settlements.

| Candidate | Durable through | Replayed through | Missing from durable copy | Awaiting replay |
|---|---:|---:|---:|---:|
| A | 500 | 497 | 0 | 3 |
| B | 498 | 498 | 2 | 0 |

B shows a newer row, yet lacks events 499 and 500. A has both. Wait for A to replay through 500 and reconcile the ledger before authorizing writes. At a constant one event per second with no new arrivals, replay takes three seconds. If detection, fencing, routing and application checks take 12, 8, 7 and 15 seconds sequentially, total interruption is 45 seconds. A 60-second RTO leaves 15 seconds of margin.

This event budget cannot establish a time-based RPO. Two missing events could span a minute or a day. Real database sequences can skip values and commit out of order. WAL positions measure bytes. Compare positions only with verified compatible histories and map transactions to business receipts separately. When an acknowledgement is lost, a client timeout leaves the outcome unknown. Resolve the original request by its idempotency key before resubmitting it.

## Hands-on lab — compare candidates

Use Python 3.13.15 and the standard library. From the repository root inspect the [lab script](../labs/chapter-133/lab.py), then run it offline.

```text
python -B labs/chapter-133/lab.py
```

Expect the Python version, then these decisions and eight passing tests ending in OK.

```text
A WAIT
B SEEK_COPY
A-ready REVIEW
```

The script assumes trusted fencing and lineage by default for these fixtures. Pass **fenced=False** in a test to simulate a partition. HOLD blocks consideration when evidence is missing. RECONCILE flags inconsistent positions or a copy ahead of the assumed final receipt. SEEK_COPY means the durable deficit exceeds policy. WAIT keeps a replay backlog visible. REVIEW permits human evaluation only. No branch promotes a database.

Inspect the boundary test. Raising the event budget to two admits B for review. This counterfactual makes the cost of that policy explicit. The grid checks 1,331 combinations of flush position, replay position and budget for a fixed acknowledged prefix of ten. Fixtures disappear on exit. No services or persistent data require cleanup.

## Production runbook

1. **Contain the incident.** The incident commander records the outage start and pauses settlement submissions and automated retries. Confirm the failure from independent network locations. If authority is uncertain, keep writes closed.
2. **Establish exclusivity.** The platform owner verifies fencing through the approved cluster manager and checks restart behavior. A routing change leaves existing sessions possible. Follow the [PostgreSQL failover guidance](https://www.postgresql.org/docs/17/warm-standby-failover.html) and the deployed manager's recovery procedure.
3. **Select a history.** The database owner checks cluster identity, timeline ancestry, durable WAL availability and replay progress. Preserve timestamps for each observation. A last-known writer sample may be stale. If loss cannot be bounded within policy, seek archived logs or another copy and escalate to the business owner.
4. **Switch and verify.** Use the authorized manager to promote one candidate. Refresh connection pools, verify the writer role and run an approved synthetic write and read through the application endpoint. Compare receipts, totals and downstream payouts before releasing queued requests in bounded batches.
5. **Restore redundancy.** Keep the former writer isolated. Preserve divergent records for investigation and rebuild or safely resynchronize against the selected history. Confirm standby coverage and acknowledgement policy before declaring normal service. Record actual interruption, unresolved requests and reconciliation results.

Restrict replication identities to required hosts and privileges. Encrypt transport and protect archived logs like database contents. Separate promotion privileges from application access. Budget for standby compute, cross-region traffic and retained WAL during outages. Monitor free disk against peak log generation rate. A stalled replication slot can exhaust writer storage.

## Troubleshooting

Use [PostgreSQL 17 replication statistics](https://www.postgresql.org/docs/17/monitoring-stats.html) on the sender while available. Compare successive samples under load.

| Observation | Investigation and response |
|---|---|
| Sent position advances while write position stalls | Inspect receiver health and network throughput before increasing sender capacity |
| Write advances while flush stalls | Check standby storage latency and saturation |
| Flush advances while replay stalls | Check recovery conflicts, paused replay and CPU pressure. Move expensive reads if necessary |
| Commits stall after zone loss | Check required synchronous responders. Escalate any proposed durability reduction for explicit approval |

Lag intervals can become null when idle. Avoid interpreting a missing sample as zero loss or a past lag measurement as a catch-up forecast.

## Exercises and worked answers

1. A receives three events per second and replays five. How long to clear 40 queued events? Net drain is two per second, so allow 20 seconds at stable rates. At five arrivals per second there is no spare capacity.
2. A quorum requires one of two standbys. Only B survives. Can you promise every acknowledged transaction is on B? No. A alone may have acknowledged the final commit. Obtain evidence for B's actual history.
3. Fencing takes 26 seconds instead of eight in the example. What changes? Interruption reaches 63 seconds, exceeding the RTO by three. Improve detection or fencing latency during drills while retaining the exclusivity check.

**Knowledge check.** Does a fully replayed copy prove that it is safe to accept writes? No. It can be fully caught up with its own received log while missing acknowledged work, or the previous writer may still be active.

## References and validation

The linked PostgreSQL 17 manual sections on standby servers, failover, WAL configuration and monitoring were consulted on 2027-01-02 UTC. The event model is a teaching example independent of PostgreSQL.

[Execution evidence](../labs/chapter-133/VALIDATION.txt) covers compilation and local policy tests. Live replication, fencing, application reconciliation, timing and independent review remain unverified.

Next — Chapter 134, Backup strategy and recovery validation.
