# Chapter 023 — Relational database selection

**Draft · 45 minutes including lab**  
Prerequisites — [Chapter 022](022-authoritative-systems-and-derived-representations.md), basic SQL and Python.

## Learning objectives

Translate a business rule into keys and constraints, distinguish a rejected booking from a temporary write conflict, and design a workload test that can overturn a database recommendation.

## Start with the promise

Two dispatchers see the same empty loading bay on a dashboard. Both click Reserve. The dashboard may be a perfectly accurate snapshot and still be useless as the final arbiter. Between reading and writing, another transaction can claim the bay.

A relation represents facts with a common set of attributes. A candidate key is a minimal set of attributes that identifies one fact. In our booking relation, **(dock, slot)** identifies the capacity being sold. A separate unique request identifier identifies the caller's intent. A generated booking number alone would allow two different numbers to describe the same occupied slot.

The booking service sends an insert to the authoritative database. A foreign key ties the dock to the facility inventory. A composite primary key prevents duplicate allocation. The service confirms only after commit. A dashboard can refresh asynchronously. A stale view may disappoint a dispatcher, but it cannot authorize an extra booking.

The key works because slots are fixed and aligned. For arbitrary intervals, 09:00–09:45 and 09:30–10:00 have distinct starts and still overlap. Either allocate every covered fixed slot in one transaction or evaluate an engine with interval exclusion constraints. Define whether an end instant belongs to the booking before implementing either design.

## Worked decision — a synthetic freight terminal

Assume 40 docks, 30-minute slots, continuous operation and one facility. Slot numbers count half-hours from a fixed UTC epoch. The daily ceiling is 40 × 48 = **1,920 confirmed dock-slots**. A burst of 100 independent requests for the same free slot can produce at most one confirmation. With no faults and all requests processed, expect one success and 99 conflicts. Daily capacity says little about peak write contention.

| Candidate | Good fit | Reason to reconsider |
|---|---|---|
| Embedded SQLite | One offline kiosk with a local file and short writes | Independent kiosks with separate files cannot enforce global uniqueness. Even unrelated writes to one file serialize. |
| PostgreSQL 17 service | Several dispatch applications share inventory and join bookings to docks | Network failures can obscure commit outcomes. Connection pools, maintenance and recovery need owners. |
| Key-value service with conditional creation | Every claim concerns one independently addressed slot | Enforcing request uniqueness across slots or booking a group may require additional transaction support. |

Choose a shared PostgreSQL service for the connected terminal, subject to a load and recovery trial. For a single disconnected kiosk that owns its entire inventory, SQLite may be simpler. If disconnected sites can promise the same dock, partition the inventory ahead of time or label offline requests tentative. No local constraint reconciles competing promises after the fact.

## Follow a request through failure

1. Authenticate the dispatcher and check facility access. Derive the facility from authorized scope. For multiple facilities include facility identity in the dock reference and allocation key.
2. Normalize the requested time to a validated slot. In a short transaction insert the reservation with a stable request ID. Keep calls to external services outside the transaction.
3. On success, return the committed booking. On a uniqueness error, roll back and look up the request on the authoritative writer. An identical replay returns the original result. Reject reuse with a different payload. If another request owns the slot, offer another time.
4. On a lost response, reconcile using the same ID. Bound retries by the caller's deadline and add jitter. Preserve request history across cancellation for the promised replay window. The lab models active bookings only.

A rule such as “no more than ten active bookings per carrier” spans rows. Two transactions can both count nine and insert different slots. Protect a shared carrier quota row with an atomic conditional update in the booking transaction, or evaluate serializable isolation with whole-transaction retries. Test that the eleventh claim fails under contention.

## Lab — observe two different conflicts

Follow the [runbook](../labs/chapter-023/README.md). Predict what happens when connection A holds a write transaction for dock 1 and B requests dock 2. Then compare the writer retry and collision tests in [selection.py](../labs/chapter-023/selection.py).

B first encounters SQLITE_BUSY even though its key is free. After A commits, B succeeds. In the collision test the first booking has already committed and the second violates the key. Waiting cannot make the occupied slot available without a change in inventory. Counting both outcomes as outages would mislead the on-call team.

## Production acceptance and troubleshooting

Use a synthetic replay with 100 attempts per second for ten minutes (60,000 attempts). Run separate uniform and hot-slot trials against equivalent initial inventories using future dates. Record the arrival schedule, data size, engine build, durability settings, pool limit and client location. Measure end-to-end p99 including retries, separate business conflicts from technical errors, and reconcile successful responses against stored claims. A proposed gate is p99 under 250 ms, zero duplicate allocations and zero unexplained outcomes. These are targets, not measurements.

| Observation | Check first | Action |
|---|---|---|
| Rising latency with idle database CPU | Pool wait versus transaction duration | Bound admission and remove slow work from transactions before adding connections |
| High conflict count for a few slots | Requests per key and dashboard age | Refresh availability after rejection and offer alternatives |
| Timeout after failover | Request ID on the recovered writer and replication position | Reconcile before confirming or resubmitting |
| Slow daily manifest | Query plan and rows scanned by date | Trial a slot-leading index and measure its write and storage overhead |

The platform team owns backups, failover and restore drills. The booking team owns reconciliation and customer communication. For an illustrative 15-minute recovery time objective and zero acknowledged bookings lost during a single-node failure, test that failure with a durable client receipt log. Time recovery through successful reconciliation. If replication cannot preserve those receipts, revise the architecture or the promise before launch.

Restrict the runtime role to required operations, separate migration privileges, encrypt connections and backups, and omit dispatcher details from metrics. Compare monthly compute, standby, storage, backup, network and operator costs per thousand confirmed bookings at the same service level. Report cost per attempt too, since contention changes the denominator.

## Exercises and worked answers

1. **Can the same dock be used at slot 9 after slot 8?** Yes. The composite key differs. Use a new request ID for the new intent.
2. **A truck needs 90 minutes. Slot 10 is taken. What happens to claims for slots 8 and 9?** Attempt all three inserts in one transaction and roll the entire transaction back on conflict. Use a parent request record with child slot rows so the request ID can cover multiple slots.
3. **Knowledge check — does a passing SQLite test establish PostgreSQL throughput?** No. It demonstrates the selected invariants and SQLite's observed locking behavior. Repeat concurrency, durability and recovery tests on the deployed engine.

## Sources and validation

Accessed 2026-12-06. [SQLite isolation](https://www.sqlite.org/isolation.html) describes writer serialization, observed locally on 3.50.4. [PostgreSQL 17 constraints](https://www.postgresql.org/docs/17/ddl-constraints.html) covers composite keys, foreign keys and exclusion constraints.

[Validation record](../labs/chapter-023/VALIDATION.txt) — six local tests passed. Production trials and independent technical review remain open.

[Master outline](../MASTER-TOC.md) · Next — Chapter 024, Document and key-value database selection
