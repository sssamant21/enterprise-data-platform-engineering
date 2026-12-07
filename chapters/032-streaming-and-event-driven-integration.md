# Chapter 032 — Streaming and event-driven integration

**Draft · 45 minutes including lab**  
Prerequisites — [Batch ingestion and file delivery](031-batch-ingestion-and-file-delivery.md), SQL transactions and basic Python.

## Learning objectives

Distinguish event identity from delivery position, design a consumer that tolerates retries, calculate five-minute totals from out-of-order scans and size recovery capacity for a stalled stream.

## When the midnight file arrives too late

A distributor uses a daily carrier file to reconcile shipments. Dispatchers also need to know within 30 seconds when a loading dock starts falling behind. A correct file delivered tomorrow cannot guide tonight's staffing. Keep the file as an independent control and add a feed of individual scans for the live view.

An **event** records an occurrence, such as a completed scan. A **command** requests an action, such as assigning a worker. Several applications may interpret the same event differently. Dispatch updates a workload display, billing checks billable activity and audit retains evidence. Assign responsibility for a command to a specific handler so that two subscribers cannot independently allocate the same worker.

Event-driven integration describes how components react to facts. Stream processing describes how a computation handles a potentially unbounded sequence of records. A notification handler may act on one event. A rolling throughput estimate requires state across many events. That state needs a policy for ordering, recovery and late arrivals.

## Design the handoff

The scanner service commits its scan and an [outbox entry](029-polyglot-persistence-versus-consolidation.md) together. A relay publishes committed entries to a retained log. Dispatch and audit maintain independent progress. The dispatch consumer writes an inbox of processed identities and a table of five-minute totals. The dashboard reads those totals.

| Field | Example | Purpose |
|---|---|---|
| Source and event ID | west, A | Identify one occurrence across retries |
| Business key | shipment 001 | Correlate multiple valid scans of one shipment |
| Event type and schema version | units.loaded, 1 | Select the payload contract |
| Event time | 00:04:59 UTC on the reporting date | Assign the scan to a business interval |
| Units | 3 | Add a positive quantity to the interval |
| Delivery position | A cursor within one log partition | Resume transport consumption after interruption |

The producer must reuse an event ID when retransmitting the same occurrence. If it assigns a fresh ID to every retry, the inbox cannot distinguish that retry from another legitimate scan. Conversely, deduplicating solely by shipment ID loses valid partial loads. A delivery position can change when an event is republished. Keep these three identities separate.

Use a retained log when several consumers require independent replay. A work queue can be simpler when interchangeable workers divide a single task stream. A batch remains attractive for closed totals and inexpensive periodic processing. Consider whether consumers actually need replay before funding long retention and a permanent on-call rotation.

## Worked example — which five minutes?

Use UTC windows that include their start and exclude their end. The start in seconds is floor(event seconds ÷ 300) × 300. Event time describes when the scan happened. Processing time describes when this consumer handled it.

| Arrival order | Event | Event time | Units | Result after processing |
|---|---|---|---:|---|
| 1 | west/A | 00:04:59 | 3 | First window totals 3 at revision 1 |
| 2 | west/B | 00:05:00 | 5 | Second window totals 5 at revision 1 |
| 3 | west/A retry | 00:04:59 | 3 | Both totals stay unchanged |
| 4 | west/C | 00:04:00 | 2 | First window rises to 5 at revision 2 |

The final result is ten units. Counting deliveries yields thirteen. Assigning C by arrival time after 00:05 would preserve the daily sum while misrepresenting staffing demand. Reconcile by interval as well as by day.

A **watermark** estimates the progress of event time. Suppose the display emits an initial total when the watermark reaches 00:05 and accepts revisions until the watermark reaches 00:15. A scan for 00:04 arriving at watermark 00:07 revises the first result. At watermark 00:16 it goes to a correction workflow. Publish the window identifier, revision and replacement total so downstream readers replace three with five instead of adding five to three.

A quiet source can hold back a combined watermark. Marking it idle allows progress but increases the chance of corrections when it resumes. Set the idle threshold from observed reporting gaps and test a disconnected scanner returning with buffered data. The lab accepts all valid events for one day and implements no watermark cutoff.

## Close the failure window

Apply each validated event in a single destination transaction. Check the source and ID, record the payload, update the total and commit. Only then acknowledge delivery. An identical redelivery leaves the total unchanged. A changed payload under an existing identity requires investigation. An intentional correction needs its own identity and a defined adjustment rule.

| Interruption | Durable state | Restart behavior |
|---|---|---|
| Before destination commit | Neither inbox row nor increment | Replay the event |
| After commit, before acknowledgment | Both rows committed | Recognize the duplicate and acknowledge |
| After acknowledgment | Destination already reflects the event | Resume at the next outstanding position |

Acknowledging before commit can lose an event. With parallel handlers, advance a cumulative checkpoint only across a contiguous range of completed positions. If positions 10 and 12 finish while 11 is outstanding, committing progress through 12 could skip 11 on restart. External notifications need their own delivery protocol because the local SQL transaction cannot roll back a separate service.

## Lab — replay without inflating the count

Follow the [runbook](../labs/chapter-032/README.md) and inspect [consumer.py](../labs/chapter-032/consumer.py). Compare the recovery test with the lost-acknowledgment test. The first raises an exception between the inbox insert and aggregate update. A retry must return applied. The second retries a committed event and must return duplicate.

The boundary test uses complete, independent increments. Addition is commutative, so event order does not change the final total once duplicates are removed. The same strategy would fail for a sequence of status transitions such as dispatched and delivered. Enforce per-shipment sequencing or rebuild from authoritative state when a transition is missing.

## Production capacity and operations

Assume 1,200 events/s and an eight-minute consumer outage. The backlog is 576,000 events. At 2,000 events/s sustained processing capacity, new traffic leaves 800 events/s for recovery. Catch-up takes 720 seconds, or twelve minutes. A six-minute recovery target requires at least 2,800 events/s before retries and skew. Test with a busy dock that concentrates updates on one key. Extra workers cannot remove contention on a single aggregate row. Consider per-dock subtotals followed by a second aggregation.

At 500 bytes per event, one day produces 51.84 GB of raw payload in decimal units. Seven days at three copies require 1,088.64 GB before compression, indexes and overhead. Budget inbox storage separately. Retain identities through the longest permitted replay or rebuild into an empty isolated destination. Replaying old increments into existing totals after their inbox entries expire inflates the result.

The producer team owns event identity and schema evolution. Platform operators own retention and restore drills. Dispatch owns correction policy and dashboard freshness. Bind source identity to authenticated publishers, restrict subscriptions by role and keep personal data out of metrics. Use a restricted quarantine for invalid records. Record the reason and original position before advancing past a rejected event, and make incomplete totals visible.

| Symptom | Check first | Response |
|---|---|---|
| Dashboard is stale despite low delivery lag | Event time, clock skew and scanner buffering | Display data age and investigate the source |
| Daily total agrees but shifts disagree | Boundary rules and processing-time assignment | Replay affected windows with the correct UTC contract |
| Duplicate rate spikes after restart | Destination commits versus acknowledgment timing | Verify inbox retention and checkpoint progress |
| Backlog grows as workers increase | Lock waits and traffic per key | Limit concurrency and split hot aggregates where valid |

## Exercises and worked answers

1. **Knowledge check — can east/A and west/A both count?** Yes. The source is part of the event identity. Their quantities both contribute to the shared distributor total.
2. **A reader receives revisions 2, 1 and 2 for the same window. What should it display?** Keep the replacement total at revision 2. Flag conflicting payloads at the same revision.
3. **What happens if recovery capacity equals the arrival rate?** Existing backlog never drains. Add capacity or reduce incoming work.
4. **Can the daily file be added to the live total?** It describes the same shipments. Compare equivalent populations and investigate differences before applying explicit corrections.

## Sources and validation

Accessed 2026-12-07. [CloudEvents specification v1.0.2](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md) defines source and ID semantics. The [Apache Beam programming guide](https://beam.apache.org/documentation/programming-guide/#watermarks-and-late-data) describes watermarks and late data. The lab uses a simplified local event shape and no Beam runtime.

[Validation evidence](../labs/chapter-032/VALIDATION.txt) records six local tests. Broker delivery, live watermark behavior, concurrency and independent review remain open.

[Master outline](../MASTER-TOC.md) · Next — Chapter 033, Kafka topics, partitions and consumer groups
