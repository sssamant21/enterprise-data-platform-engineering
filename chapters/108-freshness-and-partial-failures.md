# Chapter 108 — Freshness and partial failures

**Draft · 45 minutes including the lab**  
[Chapter 107](107-authorization-and-access-policy-enforcement.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

The order service answers in 20 milliseconds. The payment service times out. A support dashboard still displays a balance of $15, the full value of the orders. The customer has already paid $9. Which response would have let the representative continue working without presenting a missing payment feed as a fact?

## Learning objectives

You will define a freshness contract for a derived measure, select a coherent fallback when one dependency fails, budget retries and test the boundaries between fresh, stale and unavailable results.

You need the order reconciliation model from Chapter 106, the authorization concepts from Chapter 107 and basic Python. The lab uses an artificial clock, so a five-minute outage takes no waiting.

## What time does the answer describe?

**Event time** describes when a business event occurred. **Processing time** describes when the platform handled it. A **coverage cutoff** T states which events a release is intended to include. Here the interval ends just before T. The producer must account for all required partitions and qualifying events under an agreed late-arrival policy.

At evaluation time N, the age in seconds is N − T. Use the same UTC time basis for both values. A negative age calls for checking clock alignment and metadata. Rebuilding a cache at noon from data covering only the interval before 11:40 leaves a twenty-minute-old answer.

A quiet store can have an old last sale and still be caught up. Conversely, one current sale says little about a stalled region. Record progress per partition, including an explicit signal for empty intervals. A stream processor's watermark can help estimate progress, as illustrated by [Apache Beam's discussion of watermarks and late data](https://beam.apache.org/documentation/basics/). A financial report may additionally require source control totals and a correction process before publication.

A **partial failure** occurs when some dependencies still work while others fail or return unusable data. Separate these questions before choosing a response.

- **Coverage.** Are the required partitions and sources complete under the contract?
- **Consistency.** Do the inputs belong to the same approved business snapshot?
- **Freshness.** Is that snapshot recent enough for the requested operation?
- **Access.** Does the caller currently have permission to receive this result?

A fast response might fail any of these checks. A timed-out primary can still leave a usable, independently stored release.

## Worked example — one outage, two consumers

Assume a synthetic tenant A and a clock reading 1000 seconds since a common UTC origin. Amounts are signed USD cents. The reporting team has approved two releases.

| Release | Exclusive cutoff (s) | Sales | Payments | Balance | Age (s) |
|---|---:|---:|---:|---:|---:|
| r8 | 970 | 1500 | 900 | 600 | 30 |
| r7 | 820 | 1200 | 800 | 400 | 180 |

For this exercise, both consumers accept complete data up to 60 seconds old. The support dashboard may show a visibly dated balance through 300 seconds. The reconciliation export refuses anything older than 60 seconds. These thresholds are illustrative business choices.

When r8 payments are unavailable, combining r8 sales with r7 payments produces 700 cents. Neither release ever reported that amount. Replacing the missing payment with zero produces 1500 cents. A verified payment total of zero would justify that calculation. A timeout supplies no such evidence.

The dashboard can instead show **$4.00 outstanding as of second 820, updated data unavailable**. The export returns no balance and schedules a bounded retry if its deadline permits. At second 1120 the dashboard can still show r7. One second later that option expires. Refreshing the page cannot extend the release's life.

### Decide which parts may degrade

An order page may display an independently authorized shipping status with its own timestamp while marking the balance unavailable. A balance depends on both sales and payments, so the service must treat those inputs as a unit. If a downstream workflow cannot preserve the distinction between missing and zero, withhold the entire dependent result.

| Strategy | Appropriate use | Main cost |
|---|---|---|
| Wait for every required source | A complete response is mandatory and the deadline allows it | The slowest dependency controls latency. |
| Return independent sections | Each section has a meaningful standalone interpretation | Clients must handle several statuses and timestamps. |
| Serve a bounded previous release | Users can act safely on a labeled historical value | Retention, authorization and age checks remain necessary. |
| Defer to a background job | A large export can finish later | The job needs durable state, expiry and delivery checks. |

## Architecture and failure handling

**Publish a release manifest.** Record tenant, cutoff, source snapshot IDs, expected partitions, validation results and revision. The publisher reconciles the inputs and exposes the manifest only after all mandatory checks pass. Retain the last verified release independently of the active build. A corrected release for an existing cutoff needs an explicit supersession rule so readers avoid withdrawn data.

**Pin the reads.** Resolve the manifest once and fetch its named versions. The earliest source cutoff sets an upper bound on common coverage. Taking the minimum of two timestamps cannot remove later transactions already included in a cumulative total. To use the earlier cutoff, recompute both totals for it or load a coherent prior pair.

**Evaluate on delivery.** Apply current access policy before serving any cached data. Check expiry again after a long operation. Expose the release, cutoff, evaluation time, units and section status to clients. Keep unavailable amounts absent or null. The lab returns age and release for brevity. Production clients need the cutoff to update the displayed age while the page stays open.

**Limit work during failure.** Suppose a request has 500 ms. Reserve 80 ms for authorization, 70 ms for assembly and delivery, and 50 ms for a local fallback. The remaining 300 ms is shared wall time for parallel source requests. A 180 ms attempt and 40 ms backoff leave at most 80 ms for another attempt. Skip it if a useful response is unlikely in that interval. Use a monotonic clock for elapsed budgets.

The [gRPC deadline guide](https://grpc.io/docs/guides/deadlines/) explains setting and propagating deadlines. Coordinate retries at one layer and add jitter to avoid synchronized demand. Three layers making three attempts each can drive 27 calls to the bottom dependency. The [Amazon Builders' Library](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) discusses this amplification and retry safety. Cancel unnecessary work and retry only operations safe to repeat.

## Hands-on lab — advance the clock

Use the tested Python 3.13.15 interpreter and the [standard-library lab](../labs/chapter-108/lab.py). From the repository root run

```console
python --version
python -B labs/chapter-108/lab.py
```

Expect these three results followed by nine passing tests.

```text
Result(status='fresh', release='r8', age=30, balance=600)
Result(status='stale', release='r7', age=180, balance=400)
Result(status='unavailable', release=None, age=None, balance=None)
```

1. Trace evaluate through the missing-payment case. It discards the incomplete pair before subtraction. The remaining candidate must independently pass every check.
2. Read test_all_ages. It visits each integer age from −1 through 301 under both policies, giving 606 comparisons. The test removes the fallback so it cannot hide an incorrect boundary.
3. Inspect test_delayed_primary. The primary can lag a retained copy. The selector picks the youngest eligible pair, preferring the primary on equal cutoffs. This assumes the publisher has already excluded superseded revisions.
4. Follow test_recovery through seconds 1120 and 1121. A complete r9 with cutoff 1100 restores a fresh answer at age 21 seconds.

The fixtures live in memory and disappear when the process exits. No services, credentials, waits or persistent data are required.

## Operations and troubleshooting

The source teams own partition coverage. The report owner approves acceptable age by operation. The serving team owns deadlines, fallback capacity and status propagation. Restrict cached releases by tenant and permitted projection. A missing authorization decision blocks both primary and fallback paths.

Track the share of eligible requests answered fresh within deadline. Count stale and unavailable responses separately. For 10,000 authorized requests with 9,800 timely fresh answers, 150 timely stale answers and 50 failures, fresh service is 98% while the dashboard delivers an eligible answer 99.5% of the time. Report both. Monitor release age independently during quiet periods. The [Google SRE Workbook on data processing](https://sre.google/workbook/data-processing/) discusses freshness objectives for pipelines.

| Symptom | Check | Response |
|---|---|---|
| Fast dashboard, growing age | Compare cache write time with source cutoffs | Investigate the slowest required partition. |
| Balance jumps during payment outages | Inspect missing-value conversion and release IDs | Withdraw mixed results and reconcile affected reports. |
| Load rises when a dependency slows | Count attempts per original request | Cap retries and reserve fallback capacity. |
| Recovery appears complete but one region is missing | Compare observed partitions with the manifest | Hold publication until coverage is verified. |

## Exercises and worked answers

1. **At second 1031, is r8 usable for export?** Its age is 61 seconds. The dashboard can show it as stale. The export must wait for a newer eligible release or fail within budget.
2. **Does an empty payment result prove a zero balance?** A complete empty ledger means zero payments. The balance still equals sales. An incomplete ledger leaves the balance unknown.
3. **A 2 GB release is produced every minute. What does keeping six full copies cost?** Allow 12 GB before replication and metadata, or 36 GB with three copies of each. Verify the retention window against publication delays and reader lifetimes.

**Knowledge check.** Why can a fresh fallback still be unsafe? A withdrawn revision, a missing partition or a revoked grant independently disqualifies it.

## Validation and references

[Execution evidence](../labs/chapter-108/VALIDATION.txt) records the local run. The linked primary documentation was consulted on 2026-12-27 for architectural guidance. The lab simulates missing inputs and trusts supplied metadata. It does not run Beam or gRPC, measure real outage latency, verify upstream completeness or exercise distributed recovery. Independent technical review and publication approval remain pending.

Next — Chapter 109, Semantic layers and data products.
