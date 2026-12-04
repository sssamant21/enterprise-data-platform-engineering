# Chapter 008 — Distributed systems fundamentals

A dispatcher reserves two of the last five loading bays. The request times out. Should she submit it again? In one possible history the request never reached the reservation service. In another the service assigned two bays and its reply was lost. The clock on the dispatcher's screen reads the same in both histories. Guessing wrong can strand a truck or reserve twice the capacity she needs.

**Preparation.** Read [Chapter 007](007-platform-components-and-interfaces.md). Allow 35 minutes including the lab. By the end you should be able to trace an ambiguous write, choose a read guarantee for a decision, and explain when a replicated service can safely resume writes after losing contact with a member.

## Reason from what each participant knows

A distributed system has independently executing participants that communicate through messages. A process can remain healthy while a link fails in one direction. A slow disk, a paused process and a dropped request can all look like silence to a caller. A timeout bounds the caller’s wait. It gives the caller insufficient evidence to decide whether the change committed.

Define safety and progress separately. For the bay service, the total number of outstanding assignments must stay within capacity. A second safety requirement binds one client intent to one reservation result. Progress means an eligible request eventually receives a decision under stated assumptions about connectivity and available capacity. A system can preserve both safety properties while temporarily declining to accept writes.

| Failure point | Authoritative state after the deadline | Client recovery |
|---|---|---|
| Request lost before evaluation | Five bays remain and no receipt exists | Retry the same intent with its original identity |
| Reply lost after commit | Three bays remain and the receipt records success | Recover the original receipt by identity |
| Replica still shows five | The authority may already have allocated two | Submit the reservation to the authority for a conditional decision |

## Give retries a durable meaning

Have the client generate a request identity once and retain it across its retry window. At the authority, scope that key to the authorized caller and operation. In one atomic transaction, compare the normalized intent, evaluate capacity, record the outcome and commit the allocation if granted. Repeating the same request returns the stored outcome. Reusing its identifier with a different quantity is a conflict. A definitive decline also deserves a receipt if the API promises a stable result. A later attempt after capacity changes is a new business decision.

Publish the receipt lifetime and the longest supported retry interval. A delayed request that outlives the deduplication record can be mistaken for new work. One remedy is an expiring request protocol that can reject an old identity even after its receipt is purged. Check authorization again before disclosing an old receipt. Track duplicate outcomes, mismatched intent and unresolved timeouts without logging private payloads. AWS discusses caller-provided identifiers, late arrivals and atomic recording in [Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/).

## Choose where a read can come from

A follower can absorb board traffic by serving the last revision it has applied. After the reservation commits at revision 1, a follower at revision 0 still advertises five bays. Eventual convergence depends on continued delivery or repair. It gives the dispatcher no fixed upper bound on the wait. Return the committed revision in the receipt. A board that promises read-your-writes can wait until its copy reaches that revision within a deadline, or route the read to an authority able to satisfy it. Scope revisions to the stream that issued them.

A linearizable reservation interface makes each completed operation appear to take effect at one point between invocation and response, respecting real-time precedence. This is a stronger requirement than one client seeing its own writes. A database leader can lose authority while isolated. Directing a read to a process that *believes* it is leader requires an additional mechanism to prove it can serve that guarantee.

## Replicate the decision

If a single durable reservation store already meets the outage budget, it keeps ownership and recovery simple. If writers must survive the loss of a node, place the allocation and receipt in the same replicated state machine. Under Raft with a fixed membership of three voting nodes, election and commit rules rely on majorities. Any two majorities share at least one member. Log-matching, term and voting rules give that overlap its safety properties. Counting two independent database responses alone provides no equivalent guarantee. See the original [Raft paper](https://raft.github.io/raft.pdf), especially sections 5 and 8.

During a two-versus-one split, the connected pair may elect a leader and commit once protocol conditions hold. The isolated member cannot independently promise the remaining bays. A partition that leaves no communicating majority stops new commitments. A local read may still serve an advisory view when its freshness is clearly identified. A timeout or an operator's wall-clock reading is insufficient evidence to promote a second independent writer.

Distribution has a price. With three voters, a stable leader generally needs replication to at least one follower as part of committing a new current-term entry. Measure the latency of the acknowledgement path, durable writes and queueing under realistic load. Count failure domains as well as machines: three replicas behind one power supply share an outage. A replicated log also propagates mistaken application writes. Recovery from such an error needs a separately tested restore or correction procedure.

## Operate under partial failure

Suppose 100 original writes per second each allow three total attempts. If every attempt times out quickly enough for all retries to run, steady offered load can reach 300 attempts per second. A service provisioned for 150 attempts per second will build a backlog. Use an end-to-end deadline, jittered backoff, a retry budget and one designated retry layer. Estimate catch-up from spare processing capacity. Capacity already consumed by new traffic cannot also drain the backlog.

| Symptom | First evidence to collect | Decision |
|---|---|---|
| Many client timeouts, steady commit rate | Join request identities to authoritative receipts and reply latency | Recover outcomes before dispatching new intents |
| Receipts confirm success, board looks stale | Compare receipt revision to the serving replica’s applied position | Route or wait within the read deadline and investigate replication lag |
| Writes stall after a node outage | Check voting membership, reachable majority, leadership and durable storage latency | Restore safe quorum connectivity and reconcile unresolved requests |

## Lab and worked questions

Run the [reservation failure lab](../labs/chapter-008/README.md). It injects two failures on opposite sides of the commit and produces the same timeout for both. Compare authoritative state immediately after each timeout and again after a retry.

1. **A second request uses a new identity after the first reply disappears. How many bays might remain?** If both requests for two bays commit, one remains. The authority sees two distinct intents.
2. **Two successful requests reach different nodes. Can wall-clock timestamps alone establish the allocation order?** Clocks can differ and messages can arrive late. Use the authority’s committed ordering and explicit atomic capacity check.
3. **What would change if each site could keep allocating while disconnected?** One design preallocates disjoint quotas whose sum stays within global capacity. A site can grant from its local quota until exhausted. That buys local availability at the cost of stranded capacity and a coordination protocol for transfers.

The cited paper and API design reference were consulted December 4, 2026. The [validation record](../labs/chapter-008/VALIDATION.txt) distinguishes the deterministic model from deployment-level failover testing.
