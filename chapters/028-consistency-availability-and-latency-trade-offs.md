# Chapter 028 — Consistency, availability and latency trade-offs

**Draft · 40 minutes including lab**  
Prerequisites — [Authoritative systems and derived representations](022-authoritative-systems-and-derived-representations.md), basic Python and familiarity with request timeouts.

## Learning objectives

Specify what each caller must observe, calculate when a remote read can meet a deadline, and distinguish a failed reservation from a successful reservation whose reply was lost.

## One unit, two answers

A distributor has one pump left. At 09:00:00.000 the inventory service commits buyer A's reservation at revision 41. At 09:00:00.020 A receives confirmation. Ten milliseconds later A refreshes the page. A nearby replica still reports one unit at revision 40. Buyer B sees the same page and submits an order.

There are two distinct problems. A has seen the system contradict its own confirmation. B might receive a promise the distributor cannot keep. Routing A's next read to a sufficiently recent copy fixes the first problem. Only enforcing the stock rule at the point of reservation fixes the second.

## Define the promise per operation

**Linearizability** means each operation on an object appears to take effect at one point between invocation and response, respecting the order of operations that do not overlap. A linearizable read begun after the reservation completes must reflect that reservation or a later state. A later restock could legitimately return the quantity to one.

**Read-your-writes** gives a session visibility of its own completed changes. A minimum revision can enforce that floor for one record with an ordered history. Another buyer may already have committed a newer revision. **Monotonic reads** additionally prevent the session from moving backward after observing a newer version, even if someone else wrote it. Track the highest revision seen, including reads, to obtain that behavior.

**Eventual convergence** means replicas agree eventually if changes stop and propagation succeeds. It supplies no five-second deadline. A time bound requires evidence of replication progress. An unchanged product can have an old update timestamp on a fully current replica. Use an applied source watermark that advances even during idle periods, accounting for clock uncertainty when comparing wall times.

| Operation | Required evidence | When evidence is unavailable |
|---|---|---|
| Browse the catalog | Advisory stock with an explicit freshness policy | Hide quantity and keep descriptions available |
| Reopen a reservation | Authorized receipt at or above the session revision | Route to the authority or return pending within budget |
| Reserve the final unit | Atomic check and decrement with a durable request record | Withhold confirmation and reconcile an uncertain outcome |
| Read restricted account data | Current permission decision | Withhold protected fields |

## Why a partition changes the answer

Imagine two sites that cannot exchange messages. From the isolated site's perspective, a completed reservation at the other site and no reservation at all can look identical. Returning the local quantity immediately gives the same answer in both histories. That answer must be wrong in one history if the contract requires a linearizable read.

This is the tension in the CAP result. During a partition, a system cannot guarantee both linearizability and a successful response to every request at every nonfailed node for a replicated read/write register. Formal availability allows unbounded delay for eventual completion. An operational service objective usually sets a deadline. A service can miss that deadline on a healthy network through queueing alone.

For the pump, use one authoritative reservation path with a failover protocol that prevents the former writer from continuing to commit. If disconnected sites must sell locally, allocate exclusive inventory quotas in advance. The site holding zero rights must decline even if stock exists elsewhere. With one indivisible unit, only one site can hold the right to sell it.

## Worked design — budget the fallback

Assume a local probe costs 5 ms and an authoritative round trip including processing costs another 70 ms. The service receives 100 ms after upstream work. A stale local result leaves 95 ms, so fallback completes at 75 ms with 25 ms spare. If only 74 ms remain at entry, the same route misses by 1 ms. Propagate the remaining deadline and reserve time for serialization and return travel in a real service.

Suppose 9,800 of 10,000 session reads finish locally in 5 ms and 200 require 75 ms. The mean is 6.4 ms. The nearest-rank p99 is 75 ms because observation 9,900 lies in the slower group. During a partition that prevents every fallback, only 98% meet the session contract. A 99.9% target permits ten misses in this window. Returning stale data as success would hide 200 violations.

At 2,000 reads/s, a 2% fallback rate sends 40 reads/s to the authority. At 30% it sends 600. Reserve capacity for writes, cap fallback concurrency and monitor cross-region transfer costs. For sessions that have just written, direct routing can save the local probe. For unrelated browsing, that policy would pay remote latency unnecessarily.

## Architecture and failure handling

1. The API authenticates the caller and scopes an idempotency key to tenant, operation and payload. In one transaction the authority checks available stock, records the outcome and changes inventory when eligible. Persist the result for the entire retry window.
2. The response carries an opaque revision token scoped to the record and its history. Validate scope and integrity before routing. A sequence counter that resets during migration needs a generation identifier or a translation rule.
3. The read service checks the local applied revision. When it falls short, wait briefly or route to the authority within the deadline. If neither path qualifies, report pending. A token proves no entitlement to the underlying data.
4. If a write times out, look up its durable outcome or replay with the same key. A missing receipt on a lagging replica cannot establish failure. Reconcile against the authority before issuing a new intent.

Product behavior matters. The etcd 3.6 API distinguishes linearizable reads from potentially stale serializable reads. DynamoDB supports strongly consistent reads on tables and local secondary indexes. A global secondary index cannot supply that option. Trace the actual query path, including application caches, before promising a guarantee.

## Lab — replay the partition

Follow the [runbook](../labs/chapter-028/README.md) and inspect [replicas.py](../labs/chapter-028/replicas.py). The model starts at revision zero and uses the pair (revision, units). After A reserves the unit, the local copy still returns (0, 1). A session carrying revision 1 obtains (1, 0) from the authority in 75 simulated milliseconds.

Disconnect the remote path mentally before reading the partition test. Advisory browsing still succeeds. The session read times out. Once revision 1 reaches the replica, the same session succeeds locally even while disconnected. A late revision 0 cannot reverse progress. This comparison assumes complete replacement snapshots in a single ordered history. Skipping an intermediate increment in a stream of deltas would lose data.

## Production trial and troubleshooting

Run an isolated trial with synthetic inventory. Record client invocation and completion times, operation IDs, observed revisions and final receipts. Exercise normal replication, delayed delivery, a lost response and a controlled failover. Check that confirmed units never exceed initial stock plus restocks, each successful intent has one receipt, and no successful session read falls below its floor. Use a history checker for a linearizability claim. These simpler checks alone cannot prove it.

| Symptom | Inspect | Response |
|---|---|---|
| Confirmation disappears on refresh | Token propagation, cache key and applied revision | Bypass ineligible caches and preserve the session floor |
| p99 rises while median stays flat | Fallback share, queue time and remote round trips | Protect write capacity and bound retries |
| Stock returns after failover | Writer generation, durable receipts and replication position | Suspend affected allocations until reconciliation completes |
| Old quantity persists after recovery | Consumer checkpoint and missing changes | Rebuild from a verified snapshot and replay the tail |

Inventory engineering owns reservation correctness. Platform operators own failover and replication health. Product owners decide which degraded responses count as successful. Measure latency and contract violations separately for each operation, including timed-out requests in the availability denominator. Log opaque correlation IDs and avoid storing session tokens in traces.

## Exercises and worked answers

1. **Knowledge check — does revision 41 prove that no revision 42 exists?** No. The floor prevents regression below 41. It says nothing about later writes.
2. **What if the remote route takes 96 ms?** With the 5 ms probe, total time is 101 ms. Direct routing fits a 100 ms budget under these fixed assumptions, with only 4 ms spare.
3. **A session writes revision 3, reads revision 7 and then sees 5. Which guarantee failed?** Read-your-writes still holds for revision 3. Monotonic reads failed because the session moved backward from 7.
4. **Can a timeout safely release a reserved unit?** No. The transaction may have committed. Resolve its receipt and use an explicit authorized cancellation if required.

## Sources and validation

Accessed 2026-12-07. [etcd 3.6 API guarantees](https://etcd.io/docs/v3.6/learning/api_guarantees/) covers operation ordering, revisions and uncertain outcomes. [DynamoDB read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html) documents supported read paths for the managed service.

[Validation evidence](../labs/chapter-028/VALIDATION.txt) records seven deterministic tests. All latency values are synthetic. No live replication, concurrent writer, authorization or failover trial was performed. Independent review is pending.

[Previous chapter](027-object-storage-and-file-formats.md) · [Master outline](../MASTER-TOC.md) · Next — Chapter 029, Polyglot persistence versus consolidation
