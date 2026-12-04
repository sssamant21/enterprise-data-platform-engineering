# Chapter 002 — Business requirements and data-driven applications

A clinic scheduler sees an open appointment, calls a patient, and clicks **Reserve**. Another scheduler has just booked the slot. What should the first scheduler have been able to rely on? A fast screen, a recent view of availability, and exclusive ownership of a confirmed booking are three different promises. Each needs an owner, a measurement, and a response when it fails.

**Prerequisites** · [Chapter 001](001-enterprise-data-platform.md) and basic Python. Allow 35 minutes including the lab. By the end you can turn a business decision into a testable requirement, distinguish a correctness invariant from a service objective, and choose an architecture using the cost of a wrong decision.

## Start with the decision

Ask the person doing the work to walk through the last time it went wrong. Record who acted, what they saw, which action committed the organization, and how they recovered. “We need real time” often hides two deadlines. A receptionist can tolerate discovering that an advertised slot has just disappeared. Issuing two confirmations for one slot requires calls, rescheduling and a decision about whose confirmation to honor.

For this synthetic clinic the scheduling lead owns the following acceptance criteria. The numbers are teaching assumptions. In a real rollout, measure abandonment and interview schedulers during busy shifts before agreeing to them.

| Business action | Required behavior | Evidence |
|---|---|---|
| Browse availability | Over a rolling 28 days, at least 99% of eligible board reads succeed within 400 ms with data at most 30 s behind the source | Client-observed duration, outcome and source watermark for the same read |
| Reserve one slot | At most one active booking may own a given slot, including during concurrent requests | Competing transactions and inspection of committed bookings |
| Retry after a timeout | Repeating a booking request with the same identity and payload returns its recorded outcome | Replay the request after commit but before the client receives its response |

The browse objective tolerates a measured fraction of failures. The exclusivity invariant applies to every committed state. A monthly average cannot establish it. A business outcome such as fewer abandoned bookings is a third kind of evidence. Better latency may help that outcome, but a shortage of available slots can dominate it.

## Follow a read and a write

Start with a booking service and one transactional store. Index active slots by clinic and start time. Read the board from that store while the peak workload and cost permit it. On reservation, authorize the caller for the clinic and claim the slot atomically. One design stores a single row per slot and conditionally changes its state from open to reserved. A zero-row update signals a conflict. Commit the request identity, normalized payload and outcome in the same transaction. A retry can then retrieve the outcome even after a lost response. Reuse of an identity with a different payload is an error.

If measured browse traffic threatens booking throughput, project committed slot changes into a separate board. This buys read capacity and adds a second failure path. Order changes per slot by source version, persist consumer progress with projection updates, and make replay idempotent. A board result remains advisory. Only the booking transaction can confirm ownership.

Define a watermark as the latest source time through which the projection has applied **all** relevant changes. For a sharded board use the oldest watermark among contributing shards. An idle source needs periodic progress markers. Taking the newest event timestamp can hide an entire stalled shard. Agree on clock synchronization and classify missing or impossible age measurements as failures. When the board falls behind, display its last confirmed update and offer a bounded direct refresh if the primary has capacity. Rate-limit that fallback so a stalled consumer cannot overload booking.

## Work the measurement by hand

Count one eligible read per user-initiated board refresh, including timeouts. Associate internal retries with that same operation. Measure from initiation to a usable board. A read is good only if it satisfies success, latency and freshness together. Instrument at initiation and reconcile incomplete operations against a deadline. Logging only completed reads would quietly drop some of the worst experiences.

In one synthetic sample, 990 of 1,000 reads meet all three criteria. Six are slow and four other reads are stale. The result is 99%, exactly on target. If one more otherwise good read becomes stale, 989 qualify and the sample falls below target. When a read is both slow and stale it consumes one failed operation. Keep both diagnostic labels. Evaluate the real objective using counts pooled over the full rolling window. Averaging daily percentages would give a day with ten requests as much weight as a day with ten thousand.

## Operate the contract

The scheduling lead owns the business thresholds. The booking team owns the invariant and retry behavior. The platform team owns watermark generation, consumer lag and recovery. Retain aggregate counts and bounded diagnostic samples with synthetic or opaque identifiers. Patient details add no value to the measurement.

| Symptom | First check | Response |
|---|---|---|
| Fast board, many reservation conflicts | Compare source versions at render and at claim. Separate competing requests for popular slots from projection lag. | Repair stalled consumption or revise the interaction for high contention. |
| Healthy freshness, complaints about timeouts | Reconcile started operations with terminal outcomes. | Include abandoned operations and investigate the client-to-service path. |
| Peak reads slow down reservations | Measure database wait time and query plans under representative concurrency. | Compare an index change with a projection, including replay storage and on-call cost. |

Before releasing the write path, test simultaneous claims, retry after lost acknowledgement, and recovery after a consumer restart. The [hands-on lab](../labs/chapter-002/README.md) isolates the browse calculation. It lets you change the evidence and predict the verdict before running it.

## Exercises and worked answers

1. Of 1,000 successful reads, eight are slow, seven are stale and five are both. Does the sample meet the objective? **Yes.** Ten distinct reads fail (8 + 7 − 5). The 990 remaining qualify.
2. A scheduler requires a *guaranteed* slot while on the phone. Can a fresher board meet this requirement? **A hold changes the model.** Record a time-limited exclusive claim in the authoritative store, define expiration and cancellation, and test the race between expiration and confirmation.
3. There were no board reads overnight. What should the dashboard report? **No observations.** Check an independent synthetic probe for reachability. Preserve the distinction between probe traffic and real demand.

## Reference and validation

Google’s *Site Reliability Workbook*, [Implementing SLOs](https://sre.google/workbook/implementing-slos/), describes user-oriented indicators, good-event ratios and budget policies (accessed 2026-12-03). The clinic thresholds and booking design are specific to this example. See the [execution record](../labs/chapter-002/VALIDATION.txt) for tested scope and open review gates.
