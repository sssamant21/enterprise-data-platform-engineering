# Chapter 039 — Pipeline security and observability

**Draft · 35 minutes including lab**  
Prerequisites — Batch receipts, UTC reporting windows and [reconciliation](038-replay-dead-letters-and-reconciliation.md).

## Learning objectives

Assign permissions at pipeline boundaries, instrument a publication without copying its payload into telemetry, and distinguish a missed publication deadline from an unavailable monitor.

## The dashboard that skipped a delivery

At 10:12 UTC the dispatcher sees that the 10:10 batch arrived. The dashboard displays the latest timestamp in green. A downstream operator is still waiting for the window ending at 10:05. A maximum timestamp answers when *some* batch last succeeded. The dispatcher needs evidence for *each expected window*.

A second issue emerges during diagnosis. An operator wants the failed shipment's free-text note added to a metric label. That would distribute the note to monitoring storage and create a distinct time series for each distinct value. Use a bounded reason code in telemetry. Give authorized investigators a separate route to the retained record. [Prometheus instrumentation guidance](https://prometheus.io/docs/practices/instrumentation/) · [OpenTelemetry sensitive data guidance](https://opentelemetry.io/docs/security/handling-sensitive-data/)

## Place controls where data crosses a boundary

| Boundary | Identity and permitted action | Evidence |
|---|---|---|
| Carrier to landing area | Authenticated carrier writes only its assigned feed | Verified producer identity, receipt and expected window |
| Staging to publication | Workload identity reads validated staging and commits to its target | Policy decision, transaction outcome and control totals |
| Pipeline to telemetry collector | Exporter submits a fixed set of approved fields | Collector delivery count, rejects and last successful export |
| Operator to quarantine | Scoped investigator reads records for an assigned incident | Access decision, case reference and access expiry |

Derive identity from the authenticated connection or verified workload token. Resolve the tenant, feed and destination through a trusted mapping. A producer-controlled destination field must never grant authority. Use short-lived credentials and encrypted transport. Separate the role that publishes data from the role that grants privileges. Restrict direct access to staging and archive objects as well as the application endpoint.

Commit the release and its receipt atomically. Include the window, release revision, producer identity and reconciliation result in restricted durable evidence. A successful receipt for zero rows is meaningful if it agrees with a signed-off empty manifest. Revisions allow an approved correction to replace an earlier result. The lab simplifies this contract to one authorized publisher and one accepted release per window.

## Measure what the dispatcher experiences

Define the service objective as the fraction of scheduled five-minute windows whose reconciled release becomes visible by two minutes after window end. Build the denominator from the expected-delivery calendar. Record first successful visibility time so a later recovery can restore completeness while preserving evidence of a missed deadline. A successful retry counts once.

A 30-day month with continuous five-minute intervals has 8,640 expected windows. At 99.9% on time, eight misses leave the service above target. Nine misses give 8,631 / 8,640, approximately 99.896%. Record missing evidence as unknown and report measurement coverage. Dropping unobserved windows from the denominator would improve the apparent score during a monitoring outage.

| Signal | Diagnostic question | Implementation detail |
|---|---|---|
| Reconciled receipt per window | Which publication is missing? | Join the schedule to durable receipts |
| Stage duration histogram | Where does latency accumulate? | Measure queue wait and processing separately |
| Authorization outcome counter | Which stage began denying work? | Use fixed pipeline, stage and outcome values |
| Observation timestamp | How current is the dashboard's evidence? | Timestamp the last successful read of the destination |
| End-to-end synthetic probe | Can the reader see an authorized publication? | Exercise the normal read path using a dedicated synthetic feed |

A polling monitor should advance its observation timestamp only after a successful read. Otherwise, its own timer can make cached data look fresh. Alert separately on missing observations and on a known overdue window. A late-arriving receipt resolves the operational incident after reconciliation. Store the original timestamps for the service-level calculation.

## Walk through one incident

1. At 10:06 the observer successfully reads the destination. The 10:05 receipt is absent. Its deadline is 10:07, so the window is waiting.
2. At 10:07 a fresh observation still lacks the receipt. Mark it overdue and notify the publishing team with the window and a restricted incident reference.
3. At 10:10 a newer window commits. The outstanding 10:05 incident stays open because receipt membership is evaluated per window.
4. At 10:12 the collector's last observation is over a minute old. Show unknown current state and retain the earlier incident history. Check the observer's permissions and exporter health before replaying business data.
5. After recovery, reconcile the 10:05 shipment IDs and totals against the manifest. Close the incident when the authorized reader can see the corrected release.

## Lab — exercise the monitor's decision

The fixture supplies a trusted role string, an aligned window end and an in-memory set of receipts. Run the seven tests, then trace test_later_window and test_monitor_silence. The first has fresh evidence for a missing window. The second has a receipt but an observation timestamp outside the permitted age. The outcomes are overdue and unknown respectively. [Runbook](../labs/chapter-039/README.md) · [Executable fixture](../labs/chapter-039/monitor.py)

Inspect test_allowed_fields. It compares the entire telemetry dictionary with an expected record. A change that copies a synthetic note into the event fails that assertion even if all required fields are still present. The denial test also checks that receipt state remains empty. These tests exercise application decisions. Production authentication, durable audit and cardinality controls require deployment trials.

## Operate the monitoring path

The platform team owns identities, rotation, transport and collector capacity. The data product team owns the schedule, reconciliation rules and freshness objectives. Security operations owns restricted audit access and retention. Record authorization decisions using stable reason codes. Keep detailed audit events in access-controlled storage with append permissions for producers and separate administrative privileges. Debug logs may be sampled. Assign explicit durability and retention requirements to audit records needed for investigation.

For ten pipelines, four stages and three outcomes, one counter family can produce 120 label combinations before infrastructure labels. Adding 50,000 shipment IDs could raise that ceiling to six million. Track run IDs in scoped logs or traces with retention limits. Use bounded exporter buffers and monitor dropped telemetry. Decide whether publication can proceed during a monitoring outage from the durable evidence contract. If a mandatory audit write shares the release transaction, its failure must prevent release acknowledgment.

| Symptom | Examine | Recovery |
|---|---|---|
| Denials spike after rotation | Workload identity, grant scope and rollout version | Restore the intended scoped grant and verify a synthetic publication |
| Throughput looks normal but data is late | Expected windows, first visibility and reconciliation | Identify missing windows and replay only confirmed gaps |
| Monitoring costs jump | Series counts by label and exporter traffic | Remove unbounded dimensions and relocate approved detail to scoped logs |
| Collector reports success while users see stale data | Reader-path probe and destination receipt visibility | Trace replication or caching delay and verify the affected reader |

## Exercises and worked answers

1. **Is a recent heartbeat enough to prove an empty batch succeeded?** An empty release needs an expected window, source controls and a matching committed receipt.
2. **What happens at exactly 120 seconds after window end?** With a fresh observation and missing receipt, the lab marks the window overdue. An older observation can yield unknown instead.
3. **Can the observer publish a repair?** The proposed role grants observation only. An authorized publisher applies the repair and creates a receipt.
4. **How would you measure the monthly objective using the lab?** Extend receipts with first visibility timestamps and persist the expected calendar. Current receipt membership alone cannot reconstruct historical latency.

## Validation

Primary references above were consulted on 2026-12-12. Seven local tests passed on CPython 3.13.15. Live identity enforcement, telemetry export, persistence and independent review await validation. [Test record](../labs/chapter-039/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 040, End-to-end ingestion lab
