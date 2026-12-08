# Chapter 033 — Kafka topics, partitions and consumer groups

**Draft · 45 minutes including lab**  
Prerequisites — [Streaming and event-driven integration](032-streaming-and-event-driven-integration.md), basic Python and the distinction between delivery and processing.

## Learning objectives

Choose a partition key from an ordering requirement, calculate useful consumer parallelism, and derive a restart position when workers finish records out of order.

## The missing half of the audit trail

A distributor publishes loading scans to Kafka. Dispatch updates its dashboard, and a new audit service archives every scan. Both applications subscribe to the same topic. After deployment, each sees only some of the scans. The broker reports healthy consumers and little lag.

The engineers copied the dispatch configuration, including its group ID. Kafka treated the two applications as workers sharing one job. Give audit a separate group so it can read every partition independently. Then establish an explicit starting position for audit. Changing the group ID alone cannot recover records that have already aged out of retention.

## Three coordinates for reading a log

A **topic** names a stream of records. A **partition** is an ordered log within that topic. An **offset** identifies a position within one partition. Offset 42 in partition 0 has no ordering relationship with offset 42 in partition 1. Keep the producer's event identity for deduplication when data is republished.

A conventional subscribing **consumer group** distributes partitions among its active members. In a stable assignment, each assigned partition has one owner in that group. Another group can own the same partition independently. A committed position therefore belongs to a group, topic and partition. Reading an event does not remove it from the log.

This chapter uses the Apache Kafka 4.1 Java consumer subscription model. Manual partition assignment and share groups have different coordination behavior. The Python lab models checkpoint arithmetic only.

## Design the topic around a business promise

Use a synthetic topic named shipment.scans.v1. Dispatch and audit require the same facts with different processing schedules. Both use the same retained log, with separate group IDs and access grants. If audit requires longer preservation, archive verified records independently and reconcile counts before source retention expires.

| Ordering requirement | Candidate key | Consequence |
|---|---|---|
| Apply transitions for one shipment in sequence | Stable carrier and shipment identifier | One large shipment can occupy one partition heavily |
| Maintain a strict sequence for each dock | Facility and dock identifier | A busy dock limits throughput on its partition |
| Sum independent increments | Stable event identifier with broad distribution | Events for one shipment can land on different partitions |

For shipment transitions, serialize the composite key consistently and route equal keys to the same partition. Preserve producer order and process dependent transitions serially per key. Kafka log order reflects append order. A disconnected scanner can publish yesterday's scan today. Use source sequence numbers to detect missing transitions.

A partition-count increase can change hash-based routing for future records while history remains in the original partitions. For strict sequencing, rehearse a migration with a source cutoff, drain the old route through that cutoff and verify per-key continuity before releasing the new route. Adding partitions cannot split the work of one indivisible hot key.

## Worked design — six partitions on promotion day

Assume six partitions and 2,400 scans/s. Each consumer process sustains 600 scans/s across all its assigned partitions, including destination writes. With uniform traffic, each partition carries 400 scans/s. Under an illustrative balanced assignment, four processes receive 2, 2, 1 and 1 partitions. Two processes each receive 800 scans/s. Their combined backlog grows by 400 scans/s despite enough aggregate capacity on paper.

Six processes with one partition each operate at about 67% utilization. A seventh has no partition in this single-topic group. If one partition instead receives 900 scans/s, its owner falls behind by 300 scans/s, or 18,000 scans per minute. Investigate the key distribution and destination service time before adding processes.

At 500 bytes per scan, the incoming payload is 1.2 MB/s or 103.68 GB/day in decimal units. Three replicas and two days of retention imply about 622.08 GB before compression, indexes and operational headroom. Replicas improve fault tolerance. They do not turn six partitions into eighteen independent assignments for dispatch. Budget read traffic for audit separately.

## From poll to safe commit

The consumer's position advances as it receives records. The committed position tells a replacement consumer where to resume. A worker pool can be far behind the polling thread. For an external database, disable automatic offset commits and advance progress only after the required destination effects are durable.

Suppose a poll returns offsets 10, 11 and 12 for one partition. The next position is 13. The workers perform independent operations.

| Completed offsets | Safe resume position | Reason |
|---|---:|---|
| 12 | 10 | The first delivered record is unfinished |
| 10 and 12 | 11 | Restart must include 11 |
| 10, 11 and 12 | 13 | The whole batch is durable |

A crash after committing 11 can deliver 12 again. The destination needs a durable event identity check, as in Chapter 032. Committing 13 while 11 is unfinished would skip work. A safe checkpoint protects against omission but cannot undo an incorrectly ordered side effect.

Offsets can have gaps. For a delivered batch containing 20 and 24, once 20 finishes, 24 is the first unfinished offset. Waiting for work numbered 21 through 23 could stall forever. After the full batch completes, use the consumer-provided next position for that partition. If multiple polls are outstanding, track every earlier unfinished batch before advancing.

## Lab — predict the restart

Follow the [runbook](../labs/chapter-033/README.md) and inspect [offsets.py](../labs/chapter-033/offsets.py). Before running test_replay, list the offsets that will be delivered again if the checkpoint is 11. Both 11 and 12 return. Only 12 represents completed work repeated.

The model uses a separate Batch object per partition and one outstanding poll. Its active flag rejects stale callbacks after simulated ownership loss. It cannot stop an external write already in flight. A production sink needs idempotent writes or a generation check that rejects obsolete owners. The independent-group test illustrates separate keys in a map. It does not exercise a Kafka coordinator.

## Rebalancing and production operations

Keep Java consumer operations on the owning thread. Hand workers immutable records and return completions through a bounded queue. Pause saturated partitions while continuing to poll for group participation. Bound each poll's workload and measure the gap between polls against max.poll.interval.ms. Increasing the interval can delay recovery from a stuck worker.

When partitions are revoked, stop dispatching new work for them, settle completed work within the callback budget and commit only safe positions while ownership permits. If ownership is already lost, discard obsolete completion messages and let the new owner recover from the last valid checkpoint. Never assume a failed commit advanced the group.

Before launch, run a synthetic cluster trial with two groups. Interrupt one dispatch member during a slow destination write. Record assignment changes, committed positions, duplicate deliveries and time to restore normal lag. Reconcile unique destination IDs against the producer ledger for each group. Repeat with a deliberately slow partition. These are proposed tests.

| Symptom | Inspect | Response |
|---|---|---|
| Audit sees only some shipments | Group IDs and assigned partitions | Separate the groups and reconcile retained history |
| One partition falls behind | Per-key arrival rates and sink latency | Improve the slow path or change the key where ordering permits |
| Frequent reassignments | Poll gaps, blocked calls and worker queue depth | Limit outstanding work and isolate slow destinations |
| New group misses history | Committed positions, reset policy and earliest retained offsets | Recover missing ranges from verified archives |
| Low lag but missing output | Timing of commits relative to destination acknowledgment | Stop premature commits and replay a reconciled range |

Offset distance is an approximation of outstanding work when offsets have gaps. Monitor the age of the oldest unfinished event and destination visibility alongside lag. Grant producers write access only to intended topics and consumers read access only to required topics and groups. Protect replay permissions and avoid sensitive identifiers in keys. Platform operators own replication and retention. Application teams own key semantics, checkpoint rules and destination reconciliation.

## Exercises and worked answers

1. **Knowledge check — do two audit instances in the same group each archive every record?** They divide the partitions. Together they cover the topic under a healthy assignment.
2. **What if dispatch has eight members for six partitions?** At least two have no partition from this topic. Check subscriptions and assignment before buying capacity.
3. **A batch contains 40, 43 and 47. Only 43 remains unfinished. What can be committed?** Resume at 43. Make the repeated effect of 47 harmless.
4. **Can a replay group safely share production output tables?** Only if the destination handles duplicates and older revisions correctly. An isolated rebuild with reconciliation is safer when those guarantees are unknown.

## Sources and validation

Accessed 2026-12-07 US Eastern time. Apache Kafka 4.1 [KafkaConsumer API](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html) covers position, commits, group membership and threading. [Consumer configuration](https://kafka.apache.org/41/configuration/consumer-configs/) defines poll and offset settings.

[Validation evidence](../labs/chapter-033/VALIDATION.txt) records seven local model tests. No broker, Java client, live rebalance or production load was tested. Independent review is pending.

[Master outline](../MASTER-TOC.md) · Next — Chapter 034, Source-native CDC and Debezium
