# Chapter 102 — Query routing and storage abstraction

A support request has 29 milliseconds left. The cache takes five milliseconds to check. The database takes 25 milliseconds to answer. If the requested line is absent from the cache, trying the fastest store first can make the entire request fail.

[Chapter 101](101-api-and-data-access-service-design.md) defined what a caller can request. This chapter follows one authorized request through the storage choices behind that API.

## Learning objectives

- Translate a request into a tenant, a pinned release and a logical record key.
- Decide which stores can answer a query and which can establish absence.
- Bound fallback work and reject results that violate the requested identity.
- Compare two routing policies using an in-process cache, SQLite and a JSON archive.

Allow 45 minutes. Review SQL point lookups and release identifiers. The lab uses Python 3.13.15 and SQLite 3.50.4 through the standard library.

## What the router must preserve

**Query routing** selects a data source capable of answering a particular request. A **storage adapter** translates the request into a backend operation and converts the reply into a shared result type. The router owns the choice. The adapter owns the backend details.

For the invoice API, a lookup means “return the signed USD cents for this tenant, release and line code.” A caller requesting release 1 needs the original value even if release 2 is faster to retrieve. The service resolves a request for current once, before routing. Retries carry that concrete revision.

```text
Authenticated request → authorization and release resolution
                                     |
                       tenant + release + line code
                                     |
                        eligible routes and budget
                         /           |           \
                 partial cache    SQL store    archive reader
                         \           |           /
                         identity and type checks
                                     |
                           application response
```

Use a separate operation for a regional sum or a full-text search. A backend that can look up one line might lack a complete population for a sum. A text search can match several documents under an analyzer’s rules while an exact identifier lookup requires one specific record. An adapter should declare which operations it can support.

For one database with one access pattern, a parameterized query and a small repository class may suffice. A router earns its operational cost when several stores cover different releases, serve different latency targets or provide verified alternatives during an outage.

## Build a capability inventory

The lab uses three storage mechanisms and four routes. The database holds two tenant scopes, each with its own coverage declaration. Costs are synthetic time charges for a deterministic experiment.

| Route | Scope | Coverage | Budget charge |
|---|---|---|---:|
| cache | A, release 2 | Only line 01 | 5 ms |
| sql | A, release 2 | All approved lines | 25 ms |
| branch-sql | B, release 1 | All approved lines | 25 ms |
| archive | A, release 1 | All approved lines | 70 ms |

**Complete** means every approved line in that exact scope is represented and readable under the stated query semantics. The data owner must establish that claim through independent reconciliation. A responsive database can still lack the latest release. PostgreSQL hot standbys, for example, can lag the primary. If the reader needs a newly committed revision, require evidence that it is visible before treating an empty result as authoritative.

A partial cache can return a positive result when the key and value are trusted for the selected immutable revision. A cache miss tells the router to keep looking. If a complete source reports absence, the search can stop. If a source times out, its coverage claim cannot convert the timeout into absence.

| Internal outcome | Meaning | Service response |
|---|---|---|
| found | A matching key and integer amount were returned | Return the value with the pinned revision |
| absent | A complete eligible source confirmed no match | Apply the API’s missing-resource policy |
| unavailable | No eligible source finished within the modeled constraints | Signal a temporary failure if recovery is expected |
| denied | The principal lacks the requested grant | Apply the disclosure policy before reading storage |
| invalid | An adapter returned an inconsistent identity or type | Withhold the value and investigate the route |

Keep attempted backend names in restricted diagnostics. The external API can communicate a temporary failure using HTTP 503 without exposing the topology. A permanent configuration error requires operator attention and should not trigger an endless retry loop.

## Walk through the decisions

The synthetic finance principal can read tenant A releases 1 and 2. Support can read only A release 2. The branch principal can read B release 1. The same line code 01 maps to 2,000 cents in A’s original report, 2,300 in its corrected report and 900 in B’s report.

1. **Authorize.** Resolve the tenant from trusted context and verify the requested revision. The fixture grants all lines within an approved release. A service with narrower grants must also check the requested object.
2. **Filter.** Remove sources that cannot serve the exact tenant and release. Keep the code as text so leading zeros survive.
3. **Plan.** Compare eligible attempts with the remaining time. The lab tries them in a fixed order and charges each attempt, including a timeout.
4. **Read.** The SQL adapter binds all three key components as parameters. The archive adapter decodes a small synthetic JSON collection. The cache uses the same composite identity as a dictionary key.
5. **Verify.** Check the returned identity and the amount type. A wrong revision is an integrity incident. Continuing silently could conceal an incorrect data path.

Checking identity alone cannot detect a plausible but incorrect amount under the right key. Use versioned publication evidence, sample comparisons and reconciliation before enabling a new backend. Avoid serving partial populations as complete while a migration is in progress.

## Hands-on lab — find the cost of a miss

From the repository root run the [routing exercise](../labs/chapter-102/lab.py).

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-102/lab.py
```

Each tuple contains the outcome, amount in cents and attempted routes. Expect these examples and nine passing tests.

```text
('found', 2300, ['cache'])
('found', 2500, ['cache', 'sql'])
('found', 2000, ['archive'])
```

The first request hits the cache. The second requests line 02, which exists only in the complete SQL store for that release. The third asks for historical release 1. Both current routes are excluded before the archive reader runs.

Inspect the timeout test. A simulated cache timeout permits a matching SQL fallback. With only the failed cache available, the outcome is unavailable. Compare this with the wrong-revision test, where the router stops after receiving an inconsistent record. The denial test verifies an empty attempt list.

Now give line 02 a budget of 29 ms. Run the same query first with the cache and then with the cache removed from the candidate list.

```sh
cd labs/chapter-102
python -B -c "import lab; db,r=lab.fixture(); print(lab.route('finance',2,'02',r,29)); print(lab.route('finance',2,'02',r[1:],29)); db.close()"
```

Expected output follows.

```text
('unavailable', None, ['cache'])
('found', 2500, ['sql'])
```

The first attempt consumes five units and leaves 24. The second policy spends 25 directly on SQL and has four left. At exactly 30 ms the original policy succeeds in this model. The test suite exercises both sides of that boundary.

Return with `cd ../..`. The script closes its in-memory connections. No service, credentials or persistent data are required. The printed attempts are actual adapter calls. The time charges are inputs, and the lab neither sleeps nor measures wall-clock latency.

## Improve the policy without losing correctness

For a current-release workload, let the cache hit probability be p. With enough time for both attempts, expected modeled cost is 5 + (1 − p) × 25 milliseconds. Direct SQL costs 25. Cache-first wins on average when p exceeds 20%. At an 80% hit rate the expected cost is 10 ms.

Under the 29 ms deadline, that same cache-first policy completes only the hits. Direct SQL completes every request under the fixed assumptions. A planner optimizing completion can reserve the complete source’s budget and skip a partial cache when there is insufficient slack. If the database cannot absorb the additional traffic, add admission limits and measure the impact before deployment.

Real latencies vary. Propagate a deadline through the call chain and recompute remaining time from a monotonic clock. Include connection acquisition, queueing, retries and response serialization. Cancel outstanding work when the caller abandons the request. A routing estimate cannot enforce an actual backend timeout.

For 1,000 eligible requests per second and an 80% hit rate, the normal SQL demand is about 200 reads per second. A cache outage can raise it to 1,000. Establish concurrency limits per backend, cap retry work and reserve capacity for critical operations. Where no safe fallback exists, return an explicit failure.

## Operate and troubleshoot

The service owner maintains the request contract and fallback rules. Data owners publish coverage evidence by release. The platform team tracks route latency, queue time, cost per completed lookup, timeout rate and fallback volume. Restrict route configuration changes and keep tenant identifiers and invoice amounts out of general metrics.

| Symptom | Evidence to inspect | Response |
|---|---|---|
| Missing lines after a rollout | Coverage declarations and source reconciliation | Withdraw the incomplete route’s authority to confirm absence |
| A historical request returns current data | Resolved revision, cache key and adapter result | Isolate the route and compare against the approved historical release |
| SQL queues surge during a cache outage | Fallback rate and available connections | Limit concurrent work and protect critical requests |
| Tail latency rises while average cost falls | Deadline misses by hit and miss path | Reserve fallback time and test under representative load |

Before replacing an adapter, replay synthetic fixtures and compare values, absence semantics and failures. Where permitted, sample read-only comparisons against the old path under a bounded capacity budget. Roll back routing if discrepancies emerge. Preserve the selected revision throughout recovery.

## Exercises and worked answers

1. **Can the archive answer a release 2 request if SQL is unavailable?** No. It covers A release 1 only. Returning its value would silently change the question.
2. **Why does tenant B need a separate route when both tenants use SQLite?** Coverage and authorization apply to the logical scope. Sharing physical infrastructure does not merge those scopes.
3. **A lookup returns zero cents. Should the router try another source?** No. A verified integer zero is a successful value. The adapter uses a separate absence signal.
4. **What changes for a query requiring rows from multiple stores?** The planner must align cutoffs, combine results and account for incomplete inputs. Chapter 103 compares federated queries with materialized views.

## Sources and validation

Consulted 2026-12-26. See [Python 3.13 SQLite parameter binding](https://docs.python.org/3.13/library/sqlite3.html), [PostgreSQL 17 hot standby behavior](https://www.postgresql.org/docs/17/hot-standby.html), [gRPC deadline propagation](https://grpc.io/docs/guides/deadlines/), [HTTP service availability semantics](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.6.4) and [OWASP object-level authorization guidance](https://api-security.owasp.org/editions/2023/en/0xa1-broken-object-level-authorization/).

The [validation record](../labs/chapter-102/VALIDATION.txt) covers the local adapters and budget comparison. Live replication, authorization infrastructure, network timeouts, concurrency and independent review remain unverified. Publication approval is pending.
