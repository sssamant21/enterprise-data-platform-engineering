# Chapter 079 — Cache observability and benchmarking

A catalog team tests a new cache client. Its dashboard shows a higher hit ratio and fewer reads against the catalog database. Checkout engineers see more deadline failures. Both teams have the right numbers. The release decision depends on which requests made it into each denominator.

## Learning objectives

After this chapter you can design a measurement boundary for cache-aside reads, reconcile client and server counters, compare latency distributions and reject a misleading benchmark.

**Prerequisites.** Review [Chapter 078](078-redis-capacity-replication-and-availability.md), cache-aside reads and basic percentiles. Allow 45 minutes including the offline lab.

## Follow a single read

A **logical read** is one application decision to retrieve a value. A **cache attempt** is one interaction with the cache. One logical read might issue two attempts after a retry, join another caller's in-flight fetch or bypass the cache entirely. An **origin request** consumes capacity at the authoritative service. It can outlive its caller.

Consider a price lookup. The client waits for a connection, sends a lookup, decodes a value and checks freshness. An expired price may still occupy a key. The server can record a hit while the application rejects the value and queries the origin. A pool timeout might leave no server record at all.

| Measurement point | Record | Question it answers |
|---|---|---|
| Application boundary | Terminal status, elapsed time, freshness verdict | Did the caller receive a usable price within budget? |
| Cache client | Pool wait, attempt duration, hit, miss, timeout, error or bypass | Where did the read spend time? |
| Redis node | Changes in keyspace hits, misses, evictions and expirations | What work reached this node? |
| Origin client | Starts, completions, cancellations, retries and concurrency | How much backend capacity did we consume? |

Emit one terminal event per logical read, even when the caller gives up. Record each attempt separately. Use monotonic time for elapsed durations within a process. Link sampled spans through the request trace. Parallel spans can overlap, so summing their durations can overstate wall time.

At the server, compute the ratio of the increase in `keyspace_hits` to the combined increase in `keyspace_hits` and `keyspace_misses` over the same interval. Handle resets per node before summing increases across nodes. Mark missing coverage during a topology change. A zero denominator means no observed answers. Redis counts dictionary lookups and cannot judge the application's freshness policy.

At the client, keep a duration histogram with a bucket boundary at the service target. Aggregate compatible bucket counts across instances before estimating a percentile. Averaging per-instance p99 values loses the distribution and traffic weights. For a precise threshold decision, count qualifying successes directly. A fast error still consumes the error budget.

Use bounded dimensions such as operation, deployment cohort and region. Keep keys, customer identifiers, payloads and raw exception text out of labels. Restrict trace access and retention. Counters provide inexpensive coverage while sampled traces help reconstruct an individual slow path. Always-on detailed tracing can distort the workload under test.

## Compare two releases

Assume 1,000 scheduled catalog reads in ten seconds. Each read makes one cache attempt. A hit supplies a valid price. A miss fetches a valid price from the origin. A timeout triggers one fallback that fails to deliver before the caller gives up at 120 ms. Both misses and timeouts start origin work. There are no retries or shared fetches.

The release requires at least 99% valid responses within 50 ms inclusive and at most six origin starts per second averaged over the window. These are illustrative constraints for this service.

| Outcome | Control | Candidate |
|---|---:|---:|
| Hit | 950 at 4 ms | 970 at 3 ms |
| Miss | 50 at 40 ms | 10 at 40 ms |
| Timeout | 0 | 20 at 120 ms |
| Hit share among answered lookups | 95% | 98.98% |
| Good responses per scheduled read | 100% | 98% |
| Origin starts per second | 5 | 3 |
| p99 terminal time | 40 ms | 120 ms |

The candidate's answered ratio is 970 / 980. Its twenty timeouts disappear from that denominator. Sort all terminal times and take rank ceil(0.99 × 1,000), counting from one. The candidate's first 980 observations end within 40 ms. Rank 990 falls inside the timeout group. Dropping timed-out reads would hide the regression. Among the 980 answers, rank 971 lands in the miss group at 40 ms.

Reject the candidate. It spends twenty failures against an allowance of ten. The lower origin rate is useful evidence for capacity planning, but the release requires both conditions. The table cannot tell us whether the delay came from pool contention, transport or server work.

## Design a benchmark that can expose a stall

1. **Specify the decision first.** Freeze the release criteria, dataset seed, request mix, payload sizes, popularity distribution, TTL spread and permitted staleness. Include a cache-disabled reference only if the isolated origin can absorb it. Direct reads may be cheaper for low-reuse traffic once network and serialization costs enter the budget.
2. **Separate component and application trials.** A Redis benchmark can isolate command throughput. Match connection count, pipeline depth and key range to the client. Deep pipelines amortize round trips but cannot represent dependent reads issued one at a time. Replay the application path to include pooling, decoding, freshness checks and fallback.
3. **Control arrivals.** For external demand, schedule a read every 10 ms at 100 reads/s. Measure from intended arrival to terminal outcome and track dispatch delay separately. A loop that waits for each reply issues fewer requests during stalls, hiding waiting time through coordinated omission. A closed loop is appropriate when a fixed population really waits before sending more work.
4. **Account for every arrival.** Bound the generator queue. Record skipped sends separately and invalidate a run if the generator saturates. Reconcile unique scheduled IDs against terminal records before aggregation. Keep IDs in temporary test data only. Drain in-flight work after the window and attribute outcomes to the original cohort.
5. **Repeat under comparable conditions.** Pin server, client and generator builds, machine sizes, network placement, TLS, persistence and replica settings. Use independent synthetic namespaces. Measure cold fill, steady state and expiry bursts separately. Alternate release order across paired trials. Report trial counts, per-trial tails and spread. Ten seconds of synthetic data demonstrates arithmetic, with too little evidence to estimate rare production stalls.

## Hands-on lab — audit the release gate

Use Python 3.13.15 and the standard library. From the repository root run the [experiment](../labs/chapter-079/lab.py) in a disposable checkout.

```sh
python --version
python -B labs/chapter-079/lab.py
```

Expect the control to print `'accept': True` and the candidate to print a false decision, followed by seven passing tests. The fixture groups identical observations for readability. It encodes elapsed times directly and performs no network calls. It checks total row count but cannot detect a duplicate replacing a missing ID.

In a scratch copy, change ten candidate timeouts to ten additional misses at 40 ms. Keep the total at 1,000. Predict the outcome before running the modified copy. The good share rises to 99%, rank 990 lands at 40 ms and origin demand stays at 3/s. The decision flips. The original regression assertions should now fail because they describe the original fixture. Discard the scratch copy. The unmodified command creates no service, keys or persistent dataset.

## Production response and troubleshooting

The application owner should page on sustained loss of timely, valid reads. The cache team owns node saturation and eviction analysis. The origin owner sets a safe fallback concurrency cap. Agree on a stop condition before a canary and reserve capacity for rollback. During a regression stop expanding the cohort, restore the previous client gradually and watch both origin concurrency and good responses through a full expiry cycle. A simultaneous cache flush can turn a client regression into an origin outage.

| Symptom | Discriminating check | Bounded response |
|---|---|---|
| Client p99 rises while server times remain flat | Compare pool wait and dispatch delay by cohort | Pause rollout and inspect connection lifetimes before increasing pool size |
| Misses fall while origin starts rise | Count bypasses, retries and background refreshes separately | Cap retries and stagger refresh work |
| Throughput plateaus with idle Redis CPU | Check generator saturation, payload bandwidth and outstanding requests | Repeat with a second isolated generator at the same combined offered rate |
| Tail spikes recur at fixed intervals | Align expiration deltas with origin concurrency and deployment times | Trial jitter within the freshness allowance |

Track cost per thousand timely valid reads, including cache replicas, backend work, telemetry and network transfer over the same interval. A denominator of zero warrants a failed-service indicator. Suppress the cost ratio in that case.

## Exercises and knowledge checks

1. One node answers 90 of 100 lookups with hits, another 9 of 10,000. What is the fleet hit ratio?
2. If five groups of ten simultaneous misses each share one fetch, what changes in the control?
3. Why record a timeout at 120 ms even when the backend finishes at 180 ms?

**Worked answers**

1. The fleet records 99 hits in 10,100 lookups, about 0.98%. Giving the two nodes equal weight would greatly overstate effectiveness.
2. The control starts five fetches in ten seconds, or 0.5/s. Measure follower waits again before inferring the good share. Replace the model's one-fetch-per-miss assumption with observed starts.
3. The caller waited 120 ms. The backend consumed resources until completion. Record both durations at their respective boundaries and count the logical failure once.

## Sources and validation

Consulted 2026-12-23. The Redis links describe current OSS behavior. Confirm field availability and benchmark options against the deployed build. The histogram guidance applies to Prometheus histogram aggregation. The lab uses exact samples.

- [Redis INFO statistics](https://redis.io/docs/latest/commands/info/)
- [Redis benchmarking and pipelining](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/)
- [Prometheus histograms and summaries](https://prometheus.io/docs/practices/histograms/)

The [validation record](../labs/chapter-079/VALIDATION.txt) covers the offline release gate. Live Redis measurements, independent technical review and publication approval remain pending. Chapter 080 applies these ideas in the Redis caching integration lab.
