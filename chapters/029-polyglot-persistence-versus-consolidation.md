# Chapter 029 — Polyglot persistence versus consolidation

**Draft · 45 minutes including lab**  
Prerequisites — SQL transactions, [search engine selection](025-search-engine-selection.md) and [consistency trade-offs](028-consistency-availability-and-latency-trade-offs.md).

## Learning objectives

Decide when a workload warrants a separate storage engine, calculate the operating cost and recovery capacity of a second store, and test how a derived index handles missing, repeated and reordered deliveries.

## One catalog, two workloads

At 09:00 a distributor launches a promotion. Buyers search for pumps while dispatchers reserve the last units. Search traffic triples. Reservations slow down even though order volume barely changes. The team proposes a dedicated search engine. Before approving it, ask which resource the searches consumed. A missing index, a shared connection pool and a saturated storage device call for different remedies.

**Consolidation** puts workloads on a smaller set of storage technologies. **Polyglot persistence** uses multiple technologies chosen for different access patterns. Deployment isolation is a separate decision. Two independent clusters of the same database can isolate failures while sharing operational expertise. Two different engines running on one constrained host can still compete for memory.

Start with the business rule. A confirmed reservation must consume inventory exactly once. Keep the conditional stock change and its durable receipt in one authoritative transaction. Search may advertise a candidate, but checkout must revalidate the current product, price and stock. That boundary makes a search outage survivable.

## Compare three designs

| Design | What it buys | What to measure before choosing |
|---|---|---|
| Shared database with native text search | One transaction can update searchable fields and product state | Query plans, index write cost, pool contention and reservation latency under peak search |
| Same engine with an isolated read deployment | Separate read capacity and familiar tooling | Replication delay, duplicated capacity and whether the native ranking meets buyer needs |
| Authoritative database plus specialist search | Independent indexing, language analysis and scaling | Relevance gain, delivery lag, access-policy parity, replay time and staff coverage |

A native index is a strong starting point when simple term matching meets the requirement. Try query and pool isolation before paying for another data pipeline. If the limiting factor is ranking quality, a larger replica may reproduce exactly the same poor results. Compare judged queries, including rare identifiers and terms that return accessories instead of equipment.

## Worked decision — price the second engine

Assume 600 searches/s and 40 reservation attempts/s at peak. Run a one-hour trial with the same catalog, request schedule and permissions for each candidate. That produces 2,160,000 searches and 144,000 reservation attempts. Require reservation p99 below 150 ms, search p95 below 300 ms, and at least 90% of judged queries to return a relevant product in the top three. For a derived store also require 99% of edits visible within five seconds. These are synthetic acceptance criteria.

Assume the following incremental monthly costs above the existing transactional service. Engineering time costs $100/hour.

| Option | Infrastructure and transfer | Operations | Monthly total |
|---|---:|---:|---:|
| Tune the shared deployment | $600 | 6 hours | $1,200 |
| Isolate reads on the same engine | $1,300 | 8 hours | $2,100 |
| Add specialist search and event delivery | $1,900 | 18 hours | $3,700 |

If isolated reads pass every gate, specialist search costs another $1,600 per month. At $8 contribution per additional fulfilled order, it needs 200 incremental orders per month to cover that premium. A $12,000 migration amortized over 12 months raises the threshold to 325 orders per month. Measure incremental orders with a controlled comparison. Clicks alone cannot establish the benefit.

Choose isolated reads if shared capacity fails and isolation satisfies the gates. Choose specialist search when it closes a demonstrated capability gap worth its operating cost and survives the recovery trial. If none passes, revise the design and rerun the trial. Cost cannot compensate for unauthorized results or overselling.

## When one edit must reach two stores

Suppose the application updates the catalog and then sends a message. A crash between the two leaves a permanent gap. Sending the message first permits an index entry for a transaction that later rolls back. A **transactional outbox** records the change and the intent to publish it in the same database transaction.

1. The catalog service validates an expected revision, allocates the next revision and commits both the product and an outbox row. Include tenant, SKU, revision, event identity, schema version and the approved search fields.
2. A relay reads committed rows and sends them to a durable channel. It records progress after acknowledgment. A crash between acknowledgment and checkpointing can duplicate a message.
3. The consumer atomically replaces the indexed document only when the incoming revision exceeds the stored revision for that tenant and SKU. Acknowledge delivery after the destination commits. Flag equal revisions with different payload hashes as a source integrity incident.
4. For a withdrawal, retain a revision marker with no searchable content. Keep that marker through the maximum replay window so delayed older records cannot republish a withdrawn item.

This rule works for complete replacement documents. If revision 3 says “increase quantity by two,” skipping revision 2 could change the answer. For deltas, enforce sequence continuity and repair gaps from a snapshot or ordered history. A version check alone also cannot make an external side effect such as sending a notification happen exactly once.

## Lab — make the failure visible

Follow the [runbook](../labs/chapter-029/README.md) and inspect [outbox.py](../labs/chapter-029/outbox.py). Two independent in-memory SQLite connections represent the source and destination. The single SKU A7 starts at revision 1 with title Pump. The lab supplies revisions directly and models publication by calling a delivery function.

In the rollback test an exception interrupts the edit after the source row changes. The transaction restores revision 1 and leaves no revision 2 event. In the lag test the edit commits while the destination still says Pump. Delivering revision 2 repairs it. Compare this with the withdrawal test. There, revision 2 arrives first with a null title. The stored revision prevents a late revision 1 from restoring the product.

The distinction matters operationally. A rolled-back edit requires no delivery. A committed edit with a stale projection needs replay. Retrying the business command for both cases risks creating a new change.

## Production recovery and ownership

At 80 edits/s, a 15-minute relay outage creates 72,000 pending events. At 200 applied events/s with new arrivals continuing, net drain is 120/s. Recovery takes 600 seconds after restart. A five-minute catch-up target requires at least 320 applied events/s. Include retries, uneven keys and index refresh time in the trial. Measure source commit to searchable visibility using synthetic probes.

The catalog team owns source revisions and schema compatibility. The search team owns relevance, indexing and reconciliation. Platform operators own transport retention, backups and capacity. Give the relay access only to approved event fields. Enforce tenant filters on hits, counts and suggestions. If current permissions cannot be established, withhold protected content. Keep exact authorized lookups available during search outages.

| Symptom | Inspect | Response |
|---|---|---|
| Queue is empty but products are stale | Compare source, event and indexed revisions, then probe search visibility | Repair missing publication or refresh the affected projection |
| A withdrawn item returns | Check retained withdrawal revisions and replay age | Restore the marker and reconcile affected keys before reopening search |
| Orders slow during recovery | Inspect source connection occupancy and relay batch duration | Limit relay concurrency and reserve transaction capacity |
| Replay stops on one schema version | Compare writer and reader contracts | Isolate the failed event with its key and revision, repair the decoder and replay in order where required |

## A reversible exit

To consolidate later, build the replacement from a consistent snapshot with a recorded change position. Replay the tail while both paths serve comparison traffic. Compare authorized result sets, ranking judgments, latency and withdrawal visibility. Route a small share of reads to the replacement and expand only while gates hold. Keep the old path synchronized through the rollback window. Rehearse switching back before retiring any dependency. Record the owner, decision date and conditions for revisiting the architecture.

## Exercises and worked answers

1. **Knowledge check — does a separate read replica imply polyglot persistence?** No. It can isolate resources while using the same technology.
2. **Why can an outbox event appear twice?** A relay can publish successfully and stop before recording progress. The destination must handle repeated delivery.
3. **What happens at 80 applied events/s during recovery?** New arrivals consume all capacity. The 72,000-event backlog remains.
4. **Two tenants both sell A7. What changes in the lab?** Use tenant and SKU as the destination key, include both plus revision in the event key, and test that withdrawing one tenant's product leaves the other visible.

## Sources and validation

Accessed 2026-12-07. [AWS transactional outbox guidance](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) covers dual writes and duplicate delivery. [SQLite UPSERT](https://www.sqlite.org/lang_upsert.html) documents the conditional update exercised on SQLite 3.50.4.

[Validation evidence](../labs/chapter-029/VALIDATION.txt) records six local tests. The lab models the delivery boundary with one engine. A live broker, specialist search, concurrent writers, production permissions and performance remain untested. Independent review is pending.

[Master outline](../MASTER-TOC.md) · Next — Chapter 030, Architecture decision records and selection lab
