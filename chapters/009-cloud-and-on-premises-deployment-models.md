# Chapter 009 — Cloud and on-premises deployment models

At 09:00 a packaging plant loses its wide-area link. The filling line keeps producing measurements. The shift supervisor needs the local defect count before releasing a batch. Headquarters can wait for its cross-plant report. Where should each computation run, and what must survive until the link returns?

**Preparation.** Read [Chapter 008](008-distributed-systems-fundamentals.md). Allow 35 minutes including the Python lab. By the end you should be able to place a workload using its disconnected operating requirements, assign responsibilities across a provider boundary, and size the local buffer and recovery path for a specific outage.

## Separate location from responsibility

On-premises describes where equipment runs. Cloud describes a service model with capabilities such as on-demand provisioning, resource pooling and measured use. A private cloud may run on premises or off premises. Moving a database onto a public-cloud virtual machine moves the hardware boundary while leaving the guest operating system and database in the operator’s care. Choosing a managed database moves additional responsibilities. The exact division depends on the service and agreement. NIST distinguishes service and deployment models in [SP 800-145](https://csrc.nist.gov/pubs/sp/800/145/final).

| Placement for this plant | What continues during a WAN outage? | Operating obligation |
|---|---|---|
| Plant-hosted platform | Local capture, local queries and batch release can continue if their identity, time and storage dependencies are also local. | Maintain hardware, spares, power, patching and recoverable copies outside the plant failure domain. |
| Public-cloud application with thin plant clients | Central reporting continues on previously received data. Synchronous plant operations depending on the WAN stall. | Validate the connectivity objective and define the operator’s procedure during loss of service. |
| Plant capture and release, central cloud analytics | The plant can continue quality decisions. Headquarters sees an explicitly dated partial view until replay completes. | Operate two environments, govern the transfer interface and rehearse resynchronization. |

The third design mixes site and cloud resources. In everyday operations teams often call it hybrid. In NIST’s formal terminology, a hybrid cloud combines distinct cloud infrastructures. A plant server by itself need not implement a private cloud.

## Trace one batch across the boundary

For this synthetic plant, the local quality application owns the batch-release decision. It records measurements durably, evaluates a locally available rule version and stores the decision with its input range. The site team owns the release workflow, rule availability and power-loss recovery. If a required rule expires during isolation, the documented fallback is to hold the batch for review. Moving compute close to the sensor accomplishes little if every release still requires a remote identity lookup or rule fetch.

Assign each event a stable site, stream and sequence identity. Commit the local event before acknowledging capture. A forwarder sends committed events to the central receiver. The receiver acknowledges a contiguous position after durable acceptance and handles redelivery by identity. Persist that position so the forwarder can resume after a lost reply. Keep gap counts and the last complete event time for each site. A fleet report that has data through 09:15 for nine sites and 08:59 for the tenth should disclose the missing interval.

Central analytics pools the histories for cross-site comparison. It never has to decide whether a local batch can ship during an outage. A fully on-premises central installation could use the same interface. If every plant already has reliable connectivity and its application can tolerate a WAN outage, the simpler centrally hosted application may meet the requirement with fewer components to maintain.

## Size for disconnection and recovery

Assume a constant ingest rate of 4 MiB/s, a 900-second outage, an initially empty buffer and 4,096 MiB of usable payload capacity *after* filesystem and operating reserves. During the outage the plant accumulates 3,600 MiB, leaving 496 MiB. At that rate the remaining space buys 124 more seconds. Under variable load, size from the integral of incoming bytes over a design outage and reserve margin for larger events, indexes, retries and existing backlog.

After reconnection the measured end-to-end forwarding capacity is 10 MiB/s, including receiver limits. New data still arrives at 4 MiB/s. Only 6 MiB/s is available to retire backlog, so catch-up takes another 600 seconds. If the receiver accepts just 4 MiB/s, the existing backlog never shrinks at constant load. A faster network interface alone will not change that result. A negative storage margin means the design cannot preserve the full input under the stated assumptions. Any calculated drain time in that case describes a hypothetical adequately sized buffer.

Choose an explicit full-buffer behavior. For quality evidence, design for durable admission or a declared capture failure that blocks the affected release. Silently dropping the oldest measurement can make an incomplete batch appear acceptable. Alert on remaining **time** as well as bytes and rehearse what the operator sees when free space reaches the admission threshold.

## Compare costs and failure domains

Evaluate alternatives over the same demand trace, retention horizon and recovery objective. For on-premises service include equipment amortization, spare capacity, power, facilities, network links and on-call labor. For a cloud service include provisioned or metered compute, storage, requests, transfer, support, backups and the work retained by the customer. Hybrid operation adds both the local minimum footprint and the cross-boundary transport. At 4 MiB/s around the clock, one site generates 337.5 GiB per day before compression or replication. Use that volume and measured compression when pricing the path. The direction of transfer and selected services affect the bill.

Map the dependencies of each candidate onto physical and administrative failure domains. Dual links sharing one conduit can fail together. A local replica on the same power circuit cannot protect against a building outage. A managed service can manage infrastructure while the customer still owns data classification, permissions and application recovery tests. Identify the operator who can restore an isolated site and the person authorized to accept delayed reporting. Verify with a timed restore and a loss-of-link drill. See the provider’s [shared responsibility model](https://aws.amazon.com/compliance/shared-responsibility-model/).

## Operating checks and exercises

| Symptom | Inspect first | Action |
|---|---|---|
| Local release stops as soon as WAN drops | Authentication, rule validity, DNS and license dependencies | Trace a release while isolated and remove or explicitly accept each remote dependency. |
| Link recovers but reports stay stale | Backlog slope, contiguous acknowledgement and receiver throughput | Resolve sequence gaps or increase the measured bottleneck until drain capacity is positive. |
| Reconnection produces duplicate counts | Event identity and receiver commit relative to acknowledgement | Reconcile against the site’s committed sequence range and repair replay handling. |

Run the [buffer planning lab](../labs/chapter-009/README.md) and answer these questions before changing the inputs.

1. **What happens at 8 MiB/s ingest during the same 900-second outage?** Required space doubles to 7,200 MiB. The configured buffer is short by 3,104 MiB. With sufficient storage and forwarding held at 10 MiB/s, drain would take 3,600 seconds.
2. **Would a larger buffer solve a daily increase in backlog?** It buys time. If average durable forwarding stays below average ingest, the queue will eventually fill.
3. **Which evidence supports a centrally hosted release service?** Measure end-to-end availability, peak release latency and observed outage length. Have the operations owner verify that the resulting interruption and recovery procedure are acceptable.

NIST SP 800-145 (2011) and the AWS shared responsibility documentation were consulted December 4, 2026. The [validation record](../labs/chapter-009/VALIDATION.txt) identifies tested arithmetic and assumptions that need site measurements.
