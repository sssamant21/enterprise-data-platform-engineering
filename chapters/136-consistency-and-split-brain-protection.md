# Chapter 136 — Consistency and split-brain protection

**Draft · 50 minutes including the lab**  
[Chapter 135](135-cross-region-recovery-design.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A dispatcher in region A sends a booking for the last loading dock. The request stalls. Region B takes over and publishes a new schedule. Then A's request arrives. Which component can still keep two trucks from receiving the same slot?

## Learning objectives and prerequisites

You will define a consistency requirement for a business operation, explain the limits of leader election, design a handoff that rejects delayed writes and test how retries interact with ownership changes.

Review replication and regional recovery in Chapters 133 and 135. The lab assumes familiarity with Python functions, tuples and unit tests.

## Start with the promise to the customer

Consider one dock for a fixed 15-minute interval. Once a booking is confirmed, **at most one truck may hold that slot**. Assume no cancellations or reassignment during the interval. This is a safety property. A separate liveness goal says that a valid request for an empty slot should eventually succeed once communication and authority are restored. Blocking every request preserves safety while failing that second goal.

A split brain occurs when multiple actors act as independent authorities over the same state. Two allocators that each enforce a local unique constraint can still both confirm the same slot if their databases accept independent writes. Resolving the rows later cannot recall a truck already dispatched.

Choose a consistency contract for each operation.

| Operation | Required behavior | Cost or consequence |
|---|---|---|
| Display likely availability | A stale view is acceptable if clearly provisional | A customer may select a slot that has just filled |
| Reserve a slot | Atomically claim it only if empty and the writer is authorized | Requests may wait or fail during a partition |
| Confirm an earlier request | Return its durable outcome, preserving the original payload | Retain request identity across retries and handoffs |

A **linearizable** operation appears to occur at a single instant between invocation and response. If a booking finishes before a fresh linearizable read starts, the read must reflect that booking under our no-cancellation assumption. Two separately linearizable calls to read and then write still leave a race. Use one conditional operation covering the decision and its effect.

## Election, leases and fencing

In a fixed group of five voting members, a majority is three. Any two majorities intersect because six votes cannot come from five distinct members. Consensus protocols use that overlap with voting and log rules to maintain a common history. Counting reachable hosts in an application health check supplies none of those rules.

For example, [etcd 3.6 failure behavior](https://etcd.io/docs/v3.6/op-guide/failures/) allows the majority side to make progress after an election in a 3–2 partition. Losing a majority stops new commits. The [API guarantees](https://etcd.io/docs/v3.6/learning/api_guarantees/) distinguish default linearizable key reads from potentially stale serializable reads and asynchronous watch delivery. A watch can tell a worker to refresh its view. It cannot certify that a later write is still authorized.

A lease grants authority for a limited period. While a worker is paused, its lease can expire and a successor can take over. A previously transmitted request may still arrive. Even checking the lease immediately before sending leaves time for a pause.

A **fencing token** is an ordered generation number associated with ownership. The protected resource must enforce it. [Hazelcast 5.5 FencedLock](https://docs.hazelcast.com/hazelcast/5.5/data-structures/fencedlock) illustrates this pattern for an external service. The following design uses explicit installation of the new generation before opening traffic.

## Architecture — put the decision beside the effect

Use one authoritative transactional store for the dock's current generation, authenticated owner, booking and request result. The grant path is restricted to the coordinator. A worker cannot install its own generation. All writers, including repair jobs, pass through the same check.

1. The coordinator authorizes a successor and issues a strictly increasing generation for this resource. Stop admitting requests during handoff.
2. The store serializes the authorized installation against bookings for the same slot. It preserves prior bookings and rejects older or repeated installations. If the reply is lost, read the authoritative grant before retrying.
3. The successor verifies installation and reconciles outstanding requests before accepting traffic. A delayed operation from the previous owner can have committed before installation. Include that result in reconciliation.
4. Each booking checks both owner and generation, checks occupancy and records the outcome in one atomic transition. Duplicate requests with identical content return the saved success. Reusing an ID with changed content raises a conflict.

The handoff boundary here is the installation commit. The model allows A to commit until that boundary. If the contract requires immediate revocation at lease expiry, this mechanism alone is insufficient. Put the live entitlement and mutation in the same transactional authority or block the old write path through independently verified isolation.

The [etcd 3.6 transaction API](https://etcd.io/docs/v3.6/learning/api/) supports conditional updates to keys inside its own store. A separate database update after such a transaction is outside that atomic operation. Where state lives elsewhere, enforce the generation at the destination. If two disconnected stores can accept the same booking, a generation row in each cannot provide global exclusion. Use a shared consensus-backed authority or keep writes closed until the other destination is fenced.

### Alternatives and trade-offs

For a single transactional database, a conditional slot claim with a unique constraint may be sufficient without a separate coordinator. For independent regional operation, preassign disjoint dock inventories. This avoids cross-region coordination on each booking but can leave one region empty while another has unused capacity. Transferring inventory needs its own safe handoff. For append-only telemetry, merging distinct events later may be acceptable. A last-writer-wins rule is unsafe for exclusive physical commitments.

## Worked example — dock D4, 10:00–10:15 UTC

A holds generation 7. B receives generation 8. Assume a single durable store and identities established outside the request payload.

| Seconds from start | Operation at the store | Outcome |
|---:|---|---|
| 0 | A sends request r1 for truck T1, delayed in transit | No state change yet |
| 4 | Coordinator installs B at generation 8 | Slot still empty |
| 5 | A's generation 7 request arrives | FENCED |
| 6 | B books T2 with r2 | ACCEPT |
| 9 | B retries r2 after a lost reply | REPLAY |

One booking exists. If r1 reached the store at second 3 instead, A would have succeeded and B would receive OCCUPIED. The new owner inherits the occupied slot. Counting only stale-write rejections would miss this earlier success.

## Hands-on lab — reorder the requests

Use Python 3.13.15 as tested. The [lab](../labs/chapter-136/lab.py) uses only the standard library. From the repository root run the following command.

```text
python -B labs/chapter-136/lab.py
```

Expect the version, the following trace, eight test dots and a final OK.

```text
INSTALLED FENCED ACCEPT REPLAY
```

Inspect **test_orders**. Event I installs B. Events a and b are attempts for A's request. Events c and d are attempts for B's request. Five labeled events produce 5 × 4 × 3 × 2 × 1 = 120 orders. The test checks the expected fencing decision after every attempt, verifies the stored winner and requires a successful claim whenever an eligible attempt occurs.

Trace **cdIab** by hand. Both B attempts arrive too early and both A attempts arrive too late. Zero bookings is correct. B must retry after installation for progress. Compare **test_return** to see why A needs a fresh generation when it takes ownership again.

Each method represents one indivisible operation. The authorization flag stands in for a trusted coordinator decision. Python objects here offer no distributed locking, durable storage or authentication. All fixtures disappear on exit. No cleanup is required.

## Production guardrails and recovery

- **Platform owner.** Place voters across independent failure domains. Measure quorum latency, election frequency and write unavailability during drills. Budget for cross-region round trips and additional voters. Keep dashboards off the critical write path.
- **Storage owner.** Persist the generation with the protected state. After restoring an older snapshot, isolate prior clients and establish a generation beyond every previously issued value before reopening. If that bound is unknown, require a new trusted authority identity and invalidate the old one at every destination.
- **Application owner.** Bind writer identity to authenticated service credentials and restrict grant installation. Record a delivery intent atomically with the booking. Deduplicate at the dispatch receiver and reconcile uncertain deliveries before retrying.
- **Incident commander.** If conflicting confirmations appear, suspend dispatch for affected slots, preserve both histories and compare accepted requests with actual dispatch receipts. Resolve physical conflicts with operations before reopening. Document the affected interval and verify the restored writer path.

## Troubleshooting

| Signal | Check and response |
|---|---|
| Old owner repeatedly receives FENCED | Inspect queued retries and stale worker pools. Stop the obsolete worker |
| New owner receives FENCED | Verify installation, resource scope and authenticated identity before routing traffic |
| No bookings despite a healthy minority | Confirm quorum from independent locations. Restore connectivity without creating a second authority |
| One booking but two notifications | Inspect delivery retries and receiver deduplication by durable booking ID |

## Exercises and worked answers

1. Five voters are distributed 3–1–1. Can the remaining regions commit after losing the largest region? Two votes remain. A 2–2–1 placement retains at least three after any single region loss, assuming the survivors can communicate.
2. A caller presents generation 50 when the installed generation is 8. Should the booking advance ownership? No. Only the trusted installation path can change the grant.
3. Why retain r1 after a handoff? Its commit may have succeeded before the response was lost. The new owner can return the original result without issuing a second assignment.

**Knowledge check.** Can a successful election retract an in-flight write to an independent service? No. The service needs a way to reject obsolete authority or the old writer must be isolated before handoff.

## References and validation

The linked etcd 3.6 and Hazelcast 5.5 documents were consulted on 2027-01-02 UTC. The lab is a teaching model independent of either implementation.

[Execution evidence](../labs/chapter-136/VALIDATION.txt) covers sequential state transitions and enumerated delivery orders. Concurrent storage transactions, crash recovery, identity checks, real partitions and independent technical review remain unverified.

Next — Chapter 137, Pipeline replay and reconciliation.
