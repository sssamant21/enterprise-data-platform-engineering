# Chapter 044 — Replication and read/write guarantees

**Draft · 35 minutes including lab**  
Prerequisites — Document updates, request deadlines and [consistency, availability and latency trade-offs](028-consistency-availability-and-latency-trade-offs.md).

## Learning objectives

Translate an order confirmation into a write acknowledgment policy, choose a read policy for the confirmation screen and diagnose a stale secondary read. Use a timeline to distinguish a missed acknowledgment deadline from a failed business operation.

## The order that reopens after dispatch

A warehouse operator marks an order shipped. The application returns success, then loads the order from a nearby secondary. The status says open. Before investigating a lost write, establish which member served the read, what evidence the writer required before returning, and whether the reader carried the session that observed the write.

A replica set has several copies of a logical history. In a primary-based design the primary accepts a change and followers receive and apply it. Receiving a log entry, persisting it and applying its effects to a readable document are distinct milestones. The client also spends time sending requests and receiving replies. A local disk timestamp alone cannot establish when a user saw success.

| Decision | What the application specifies | Dispatch example |
|---|---|---|
| Write concern | Evidence required before a write acknowledgment | Require majority acknowledgment for shipment confirmation |
| Read preference | Which members are eligible to serve the read | Allow a nearby secondary for an advisory queue |
| Read concern | Which data a read may observe | Read majority-committed data for a confirmation |
| Session dependency | Which earlier operation the next read must include | Reuse the dispatcher's causally consistent session |

For MongoDB 8.0, majority acknowledgment can occur once a majority of data-bearing voting members durably record the oplog entry, before a secondary finishes applying it. Confirm journaling settings and the actual topology when specifying durability. Arbiters vote in elections and store no order data. The numerical examples below assume three data-bearing voters and journaled replication. [MongoDB 8.0 write concern](https://www.mongodb.com/docs/v8.0/reference/write-concern/)

## Follow one write

Assume all three nodes start at revision zero. Revision one sets the order status to shipped. Times below are synthetic milliseconds since submission. The model omits network return time and additional writes.

| Member | Entry durable | New state locally readable |
|---|---:|---:|
| A, primary | 4 | 5 |
| B, secondary | 18 | 32 |
| C, secondary | 70 | 85 |

At 18 ms two copies have recorded the entry. At 20 ms B still serves revision zero to an unconstrained local read. If B must serve revision one, it needs another 12 ms before its local state qualifies. C needs 65 ms. These times explain how the operator can receive a successful acknowledgment followed by an old view. They also explain the cost of requiring every copy before confirming a write.

In a three-voter deployment, losing one member can still leave two available for a majority. Losing two prevents new majority acknowledgments. Availability also depends on election progress, connectivity and member eligibility. Choosing a smaller write concern reduces the acknowledgment requirement and permits writes that may later roll back after a leadership change. Choose the failure model before publishing a durability promise.

## Choose a policy for each reader

The shipment workflow changes status using an expected revision and records a stable operation ID. To provide read-your-writes with MongoDB across members, issue the write and following read in the same causally consistent session, using majority write concern and majority read concern. Serialize the dependent operations within that session. These settings preserve the dependency while allowing a secondary to wait until it can satisfy the read. A new unrelated session lacks that dependency. [MongoDB 8.0 causal consistency guarantees](https://www.mongodb.com/docs/v8.0/core/causal-consistency-read-write-concerns/)

The dispatch queue may tolerate a stated freshness delay. Display its observation time, and revalidate state at the authority when claiming an order. A replica can return an old document after another operator claims it. An atomic predicate on status and revision prevents a second successful claim. For an independently issued read requiring real-time ordering of a single document, evaluate primary reads with linearizable read concern and majority writes. Bound the read deadline and rehearse behavior during loss of quorum.

A write concern timeout leaves the outcome uncertain. The write can still propagate after the deadline. Preserve the operation ID and consult its receipt at the required consistency level before deciding whether to retry. A durable idempotency record keeps a repeated request from scheduling a second shipment. An external carrier call needs the same protection at its own delivery boundary.

## Lab — move the deadline by one millisecond

Run the fixture, then trace the tests in timestamp order. The 17 ms deadline misses the second durable copy. Raising it to 18 succeeds. An unconstrained B read at 20 still returns zero. The minimum-revision check at C fails at 84 and succeeds at 85. The code evaluates eligibility at a supplied instant. A real driver may wait or return an error according to its timeout settings. [Runbook](../labs/chapter-044/README.md) · [Executable timeline](../labs/chapter-044/guarantees.py)

The uncertain-outcome test checks the same scheduled write at two deadlines. Its later success demonstrates why it is unsafe to infer cancellation from an acknowledgment timeout. The fixture uses one fixed history, so elections, divergent histories, journal configuration, network round trips and driver session propagation require separate deployment tests.

## Production acceptance and troubleshooting

Run an isolated synthetic order trial on the intended server and driver versions. Record topology, requested and effective concerns, session use, operation ID, serving member, elapsed time and visible revision. Include ordinary load, one delayed follower and a scheduled primary transition. Reconcile each acknowledged shipment with durable receipts after recovery. Measure end-to-end p99 latency including unsuccessful attempts and track errors separately. Count the additional storage and inter-region traffic needed to keep independent copies.

| Observation | Inspect | Response |
|---|---|---|
| Queue is current but confirmation shows open | Session continuity, cache and serving member | Restore the dependency through the confirmation path |
| Acknowledgments slow while primary CPU is low | Journal latency and the second reachable voter's replication progress | Repair the limiting member or network path |
| Retry creates a second carrier booking | Operation ID and carrier receipt | Reconcile uncertain requests and enforce durable replay protection |
| A deployment change increases read timeouts | Eligible members, applied progress and deadline budget | Route dependent reads to a qualifying member and retest peak load |

Platform operators own replica placement, failover and backup restoration. The order service owns session propagation and the user-visible promise. Authenticate every read route, encrypt replication traffic and keep session credentials out of traces. Restore backups in isolation and compare receipts with a trusted external ledger. Replication propagates accidental application changes as well as intended writes.

## Exercises and worked answers

1. **At 30 ms, can a majority acknowledgment coexist with a stale local B read?** Yes. B applies the change at 32 ms.
2. **How much extra time does C need at 75 ms?** Ten milliseconds in the fixture. Network travel and command scheduling increase the client's elapsed time.
3. **Can an advisory stale read authorize a second shipment?** Require the authoritative conditional update and a unique operation receipt before dispatch.
4. **What does a 10 ms write timeout prove here?** The second durable copy missed that deadline. At 18 ms the same write meets the two-copy requirement.

## Validation

Primary references above cover MongoDB 8.0 and were consulted on 2026-12-13. Five deterministic tests passed on CPython 3.13.15. Live replica-set behavior, driver sessions, production latency and independent technical review await validation. [Test record](../labs/chapter-044/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 045, Sharding and tenant-aware routing
