# Chapter 080 — Redis caching integration lab

A delayed catalog reader finishes loading yesterday’s price after a new price goes live. If both writes target the same cache key, the delayed reader can put the old price back. In this lab, the two prices have different addresses. You will test what that buys you and identify the remaining dependency on the catalog.

## Learning objectives

- Trace a tenant-scoped cache-aside read through a miss, fill, hit and expiry.
- Separate the promise of revision selection from the lifetime of a Redis key.
- Test a lost write reply without assuming that the write failed.
- Distinguish evidence from a local model from evidence collected against Redis.

Allow 45 minutes. Review [Chapter 079](079-cache-observability-and-benchmarking.md) and basic Python tests. Use Python 3.13.15. The live portion also needs a local Linux container engine compatible with Docker and the Redis 7.4.7 image.

## Architecture and consistency contract

An authenticated catalog service determines the authorized tenant. A trusted catalog snapshot supplies an immutable revision for SKU 42. The reader can retrieve the exact revision from a synthetic origin dictionary. All prices are integer cents in one currency. The tenant and revision are inputs to this exercise. The lab does not implement identity, permissions or revision discovery.

1. Construct a key such as `lab:blue:sku42:v2`. Both the cache and the origin must use the same scope.
2. Try `GET`. Accept a nonempty sequence of one to eight ASCII digits. Zero is a valid price. A malformed, nonempty string triggers a fresh origin lookup. A missing key is a miss.
3. On a miss, load the specified revision. If absent, surface the lookup failure. Substituting another revision could violate the quote.
4. Issue `SET lab:blue:sku42:v2 1300 PX 10000`. The value and its ten-second lifetime are assigned by one command. Separate write and expiry commands leave a failure window in which a key can persist indefinitely.

A slow fill for v1 can still complete, but a v2 reader never consults that key. This requires unique, immutable revisions. If a publisher reuses v1 for different content, a perfectly functioning cache can return the wrong price. If a routing service lags by a minute, repeated v1 fills can serve an old revision for that minute despite the ten-second TTL. Checkout should validate the binding quote at the authority.

A single mutable key with invalidation uses less space and can work for advisory displays. It needs protection against late fills if stale results matter. Revision keys trade extra storage and a revision lookup for simpler isolation. If acquiring the current revision costs as much as fetching the value, read the origin directly. A common useful case is a catalog page that already carries the revision in its manifest.

## Predict the trace

Start with empty storage. Complete the six reads before the first key expires. The fifth request deliberately replays an old snapshot.

| Read | Tenant | Revision | Cents | Result |
|---:|---|---:|---:|---|
| 1 | blue | 1 | 1250 | miss |
| 2 | blue | 1 | 1250 | hit |
| 3 | gold | 1 | 990 | miss |
| 4 | blue | 2 | 1300 | miss |
| 5 | blue | 1 | 1250 | hit |
| 6 | blue | 2 | 1300 | hit |

Expect three origin reads and a 50% hit share. Omitting the tenant would let read 3 reuse 1250. Omitting the revision would let read 4 reuse 1250. The sequence tests address separation. It does not schedule concurrent writers.

The seventh business read follows expiry of blue v2. It must fetch 1300 again. Count four origin reads across seven requests. Exclude diagnostic probes from the application denominator even when they affect server counters.

## Run the lab

From the repository root, inspect [lab.py](../labs/chapter-080/lab.py) and run the offline tests first.

```sh
python --version
python -B labs/chapter-080/lab.py
```

Expect seven tests and `OK`. The in-memory adapter advances a logical clock to exactly 10,000 ms. The lost-reply test writes the value and then raises a timeout. The second read uses an empty origin and must still hit. This demonstrates one possible outcome of an ambiguous write. A timeout before execution could instead leave the key absent.

For the integration step, select a disposable local Docker environment. Verify the context points to that environment before proceeding. Obtain the pinned image from your approved registry and record its digest for reproducibility.

```sh
docker context show
docker pull redis:7.4.7
docker image inspect redis:7.4.7 --format "{{.RepoDigests}}"
python -B labs/chapter-080/lab.py --live
```

The script starts one temporary container with no external network or published ports. It runs the bundled CLI on container loopback and waits for PONG. It prints the container ID and server version, compares the six reads with the expected trace, then checks the remaining lifetime using `PTTL`. Expect a positive value no greater than 10,000 ms. After waiting that interval plus 200 ms, it requires -2 (absent), an empty raw GET reply and a successful refill. A result of -1 indicates a key without an expiry. Raw CLI output conflates empty values and missing keys, which is acceptable here because every valid price contains digits.

Expected final line on success:

```text
Live routing, expiry and refill passed
```

The harness stops its own container in a finally block and Docker removes it on exit. Verify the printed ID is absent from `docker ps -a --no-trunc`. After an interruption, inspect the exact printed ID and confirm the image and creation time before stopping that lab container with `docker stop <printed-id>`. Leave other containers and the shared image alone. Offline state disappears at process exit.

## Operate the read path

| Symptom | Evidence to collect | Response |
|---|---|---|
| A current request returns an old price | Compare the selected revision with the authoritative manifest | Route binding decisions to the authority and measure manifest lag |
| Origin load grows after cache timeouts | Count bypasses, concurrent loads and rejected work | Coalesce by full scoped key, cap concurrent fallback and shed excess work |
| An acknowledged fill appears to expire immediately | Compare elapsed time, PTTL and eviction counters | Check container startup overhead and memory pressure before changing TTL |
| Live run fails while offline tests pass | Check Docker context, image availability, PING and reported version | Restore the isolated environment and rerun from empty storage |

The catalog team owns revision correctness and fallback capacity. The platform team owns memory, latency and availability. At 200 distinct new keys per second with ten-second retention, steady occupancy is roughly 2,000 keys before eviction. At an assumed 600 bytes per resident entry that is 1.2 MB decimal, excluding replication, allocator overhead outside the estimate and persistence buffers. Measure real allocations before sizing.

In production, authenticate clients, encrypt traffic and limit cache access to necessary operations and key prefixes. Tenant selection must precede lookup. Numeric validation alone cannot establish that a value belongs to the right tenant. Keep raw keys and prices out of telemetry. Track outcome counts, response deadlines, origin starts and revision lag. Roll back a faulty reader by limiting its traffic and restoring a known compatible version while watching origin saturation.

The CLI starts a process per command. Its elapsed time is unsuitable for service benchmarks. Live command failures surface as harness errors. The offline timeout branches model application policy independently of Docker errors. A production client needs bounded connection and command deadlines and explicit handling of transport failures.

## Exercises and knowledge checks

1. A price fill times out. Should the caller retry until Redis confirms the write?
2. A snapshot must remain readable for 24 hours. Can a ten-second cache lifetime support this?
3. How would you test the late-fill race deterministically?

**Worked answers**

1. Return the authoritative result and count the uncertain fill. Repeated writes can extend retention and consume capacity during an outage.
2. Yes, if the authoritative store retains the snapshot for the full period and can serve misses. Cache retention cannot provide that guarantee.
3. Pause the v1 reader after its origin fetch, complete a v2 fill, then release the v1 write. Read v2 again and assert both 1300 and a hit. Use synchronization events instead of timing guesses. This is an extension beyond the sequential lab.

## Sources and validation

Consulted 2026-12-23 for the [Redis 7.4.7 target](https://github.com/redis/redis/releases/tag/7.4.7). See [GET](https://redis.io/docs/latest/commands/get/), [SET with PX](https://redis.io/docs/latest/commands/set/), [PTTL return codes](https://redis.io/docs/latest/commands/pttl/), [Redis CLI options](https://redis.io/docs/latest/develop/tools/cli/) and [Docker network isolation](https://docs.docker.com/engine/network/drivers/none/).

[Validation evidence](../labs/chapter-080/VALIDATION.txt) records seven passing offline tests. The Docker engine was unreachable, so live integration and container cleanup remain unverified. Independent review and publication approval are pending. Chapter 081 begins warehouse architecture and OLAP.
