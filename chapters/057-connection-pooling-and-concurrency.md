# Chapter 057 — Connection pooling and concurrency

A warehouse service doubles its application replicas to shorten checkout queues. Within minutes the database rejects new connections. The queries have barely changed. Each new process brought its own pool, and the deployment temporarily kept the old processes alive too.

## Learning objectives

Allow 40 minutes. You should understand transaction boundaries from [Chapter 053](053-transactions-and-isolation.md). You will calculate a fleet-wide connection budget, distinguish time waiting for a connection from time holding one, and test what survives when a connection returns to a pool.

## What a pool controls

A connection carries a session with transaction state, settings and possibly temporary objects. Opening a remote session can involve network setup, encryption negotiation and authentication. A pool keeps established sessions available. A borrower checks out a handle, uses it exclusively for a bounded operation and returns it through a cleanup path.

Three quantities matter. **Demand** counts requests that want a handle. **Occupancy** counts handles currently borrowed, including those held while application code waits. **Database activity** counts work executing or waiting inside the database. A saturated pool can coexist with an idle database if borrowers call other services while holding their handles.

A pool limit bounds simultaneous borrowers. Thousands of tasks can still accumulate outside it. Bound admission at the service entrance, give each checkout a deadline and shed excess work before it consumes the request budget. Increasing pool size when the database is already contending for locks can lengthen each transaction and make the queue worse.

## Choose where sessions are shared

| Design | What stays together | Cost or constraint |
|---|---|---|
| Application pool connected directly to the database | One borrowed handle maps to one server session | Idle sessions across many processes consume server slots |
| PgBouncer session pooling | Client retains a server session for its connection lifetime | Long-lived application connections can pin the available backends |
| PgBouncer transaction pooling | Client retains a server session through one transaction | The next transaction can run on a different backend |

Use a dedicated session for a listener that depends on LISTEN or a workflow that needs a preserved temporary table across commits. PgBouncer’s transaction mode cannot promise that affinity. A proxy can absorb large numbers of clients, but the proxy queue and the application queue each consume time. Measure them separately. Include every pool by database and user, plus every proxy replica, when estimating possible backend sessions.

Even an application pool with stable sessions can expose one borrower’s settings to the next. Rollback ends an unfinished transaction. A committed temporary table can survive it. Derive tenant identity from authenticated context on each request, prefer transaction-scoped settings where supported and verify the driver’s reset behavior. Discard a session when cleanup cannot establish a known state. Restrict the application role to its required privileges and keep emergency access separate.

## Worked example — budget for a rolling deployment

Assume a PostgreSQL 17 primary with 120 connection slots. Three are reserved for superusers and five more for roles entitled to reserved access. Allocate 22 ordinary slots to other services and leave ten ordinary slots as operating headroom. The checkout fleet can use at most 120 − 3 − 5 − 22 − 10 = **80 sessions**.

Eight steady replicas can grow to ten during rollout. Each runs two independent worker processes. With direct connections and one pool per process, 80 ÷ (10 × 2) gives **four per process**, including overflow. Six per process would demand 120 sessions at peak. A driver with a base size of four and two overflow connections has the same exposure. The other services’ allocation is a planning assumption that must be enforced or monitored.

Now estimate demand. At 800 completed checkouts per second, one lease per checkout and a mean hold time of 25 milliseconds, average occupancy in a stable interval is 800 × 0.025 = **20 connections**. This is Little’s law applied to the borrowed interval. It says nothing about how evenly work reaches workers or how long a burst waits.

If each borrower also waits 100 milliseconds for a shipping quote, sustaining the same rate would require 800 × 0.125 = **100 connections** on average. The 80-session budget cannot sustain that demand. Fetch the quote before borrowing when its validity permits, then recheck the business conditions inside the transaction. If the quote must follow a durable reservation, commit that reservation first and define how expired holds are released.

## Hands-on lab — observe a borrower under pressure

From the repository root run `python labs/chapter-057/lab.py`. The [lab](../labs/chapter-057/lab.py) uses Python 3.13.15 and SQLite 3.50.4 as tested. It creates two connections to one temporary database per test. A thread-safe queue hands out each handle to one borrower at a time. The fixture permits cross-thread handoff explicitly. Never use a handle after returning it. The test runner closes both connections and removes the temporary directory.

Expect five passing tests. Read the saturation test first. The main thread holds both handles while a worker tries to borrow one. Its 50 millisecond checkout deadline expires. The five-second limit on waiting for the worker is a separate test safeguard. After both handles return, a fresh worker request reads ten units. This arrangement controls ownership without relying on a sleep to guess when the pool is full.

The transaction tests show that a committed balance of seven survives return, while an uncommitted update disappears. A failed second update rolls back the earlier change and the same handle returns with ten units. The final test deliberately finds a committed temporary marker with value 42 on the next checkout. It holds the other handle to guarantee reuse. That passing assertion demonstrates a session-state hazard.

For a variation, release the second handle before submitting the worker and predict the result. The worker should read ten immediately, so replace the timeout expectation with an assertion on the returned value. The difference isolates checkout contention from SQL execution.

The fixture has a fixed number of handles. If rollback fails, it keeps that connection out of circulation. A production pool also needs health checks, replacement with bounded backoff, cancellation handling and shutdown coordination.

## Operate against a deadline

For a synthetic 300 ms request budget, reserve 40 ms for acquisition, up to 200 ms for all database work and 60 ms for response handling. Carry an absolute deadline through each layer. Reapplying the entire 200 ms to every statement can exceed the request budget. If a client disconnects, finish cancellation and transaction cleanup before returning the connection. Resolve an uncertain commit using the durable request identity described in [Chapter 056](056-wal-replication-and-cdc.md).

The service owner should record acquisition and hold-time distributions, waiter counts, rejected requests and reset failures by pool. The database owner should correlate server sessions, active queries, lock waits, CPU and I/O with those measurements. Test a range of pool caps with realistic request mixes, rolling overlap and a deliberately slow dependency. Choose a cap that meets throughput and tail-latency objectives within the fleet budget. Track idle session memory and proxy overhead alongside compute cost.

| Symptom | Investigation and response |
|---|---|
| High checkout wait, low database activity | Trace long leases, remote calls and missed returns. Narrow the borrowing scope. |
| Every worker holds one handle while requesting another | Pass the existing transaction to nested operations. A second checkout can make every worker wait for itself or a peer. |
| Database rejects connections only during deployment | Count old and new workers, per-process overflow and background jobs. Reduce rollout overlap or per-worker caps. |
| Broken connections recur after failover | Evict failed handles, stagger reconnects and verify the writer endpoint before resuming writes. |
| A request sees another request’s temporary state | Quarantine affected sessions, inspect reset behavior and verify isolation using consecutive borrowers. |

## Exercises and worked answers

1. **The rollout expands to twelve replicas with two processes each. What uniform integer cap fits?** Three. Twenty-four pools at three use 72 sessions. Four would use 96.
2. **Mean hold time falls to 15 ms at 800 leases per second. What changes?** Mean occupancy falls to twelve. Bursts and uneven routing still determine checkout delays.
3. **Does a checkout timeout mean the reservation committed?** That attempt acquired no handle and issued no SQL through it. A previous attempt may have committed, so reconcile the request identity before retrying.
4. **Can a successful rollback certify an empty session?** The marker test shows why a committed temporary object can remain. Test the specific session features used by the application.

## Sources and validation

Consulted 2026-12-16. PostgreSQL 17 documents [connection limits and reserved access](https://www.postgresql.org/docs/17/runtime-config-connection.html). The [PgBouncer feature matrix](https://www.pgbouncer.org/features.html) describes pooling compatibility. Python 3.13 documents [queue timeouts](https://docs.python.org/3.13/library/queue.html) and [SQLite connection behavior](https://docs.python.org/3.13/library/sqlite3.html).

The [validation record](../labs/chapter-057/VALIDATION.txt) covers local handle reuse and contention. PostgreSQL, PgBouncer, network failover and production throughput remain untested. Independent review and publication approval are pending.
