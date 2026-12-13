# Chapter 045 — Sharding and tenant-aware routing

**Draft · 35 minutes including lab**  
Prerequisites — Compound indexes, tenant-scoped identifiers and [replica read/write guarantees](044-replication-and-read-write-guarantees.md).

## Learning objectives

Choose a shard key from point-read, range-read and write workloads. Estimate per-shard load under tenant skew. Compute a tenant-wide first page across several shards and explain what happens when one owner is unavailable.

## One busy distributor changes the design

A shared order service handles 12,000 writes per second. West generates 55%, or 6,600 writes/s. Each shard can sustain 4,000 writes/s under the target latency in this illustrative capacity plan. Four shards offer 16,000 writes/s in aggregate, yet assigning all west orders to one shard overloads its owner. Adding empty shards leaves that assignment intact.

Sharding places different subsets of a collection on different owners. Replication maintains copies of each owner's data. A router maps a request's key or range to the relevant owners. A local index then locates records within each shard. The same tenant can have order number 17 as a neighbor, so the logical order identity includes both tenant and order number everywhere, including caches and uniqueness checks.

## Select a routing key

| Key or placement | Point lookup | Consequence for writes and listing |
|---|---|---|
| One owner per tenant | Tenant selects one owner | Tenant listings stay local. A large tenant can exhaust its owner. |
| Tenant plus order range | Tenant and order select a range | Range scans can target adjacent ranges. Increasing order IDs concentrate new writes near one edge. |
| Tenant plus stable order hash bucket | Tenant and order select one bucket | Distinct orders can spread across owners. A tenant-wide due-time queue can touch several owners. |

Evaluate cardinality, frequency, monotonic growth and query shapes on representative keys. Hashing a single tenant ID still maps all records with that ID to one hash value. Hashing distinct order IDs gives the large tenant more placement choices. One frequently rewritten order remains a hot key. Its update protocol and business invariant determine whether the work can be split. [MongoDB 8.0 shard key selection](https://www.mongodb.com/docs/v8.0/core/sharding-choose-a-shard-key/)

If west's orders distribute evenly over three owners, each gets about 2,200 west writes/s, leaving 1,800 writes/s per owner for other tenants before headroom. Check other traffic explicitly. A fourth owner receiving all 5,400 remaining writes/s would still overload. Trial the busiest five-minute interval with actual key frequencies and measure the maximum owner load, write latency and time spent moving data.

## Route a read from identity to result

Bind the tenant to authenticated request context. For a point read, derive the bucket using the specified hash, encoding and bucket count for that tenant. Resolve its current owner, then query by tenant and order. For a queue, enumerate distinct owners of the tenant's buckets. Each owner applies the tenant filter and the same sort, then returns its first K rows. Merge those candidates using the same comparison and take the global first K.

For a fixed snapshot and disjoint ownership, a row ranked below K on its owner already has K rows ahead of it globally. It cannot enter the global first K. Due time alone allows ties, so compare the pair (due, order ID) with a consistent collation. At K = 20 across three owners the router receives at most 60 candidates. At 500 queue refreshes/s this means up to 1,500 shard requests/s and 30,000 candidate rows/s. Include network transfer and slowest-owner latency in the queue budget.

MongoDB's mongos routes using cluster metadata. A query with sufficient shard-key constraints can target a subset of shards. A query whose predicates give the router insufficient placement information can require broadcast even when each shard has an efficient local index. Inspect participating shards and per-shard plans on the deployed version. The lab's explicit directory illustrates the routing decision. [MongoDB 8.0 query routing](https://www.mongodb.com/docs/v8.0/core/sharded-cluster-query-router/)

## Lab — compare local candidates with a global sort

The synthetic directory places east on s1 and west across four logical buckets owned by s1 and s2. The hash algorithm is fixed so separate processes agree. West has 40 orders with repeated due slots. East has one order sharing a west order number. Predict whether east's earlier due time can enter west's queue. Then run the fixture and compare the merged page against a direct sort of all west orders. [Runbook](../labs/chapter-045/README.md) · [Executable fixture](../labs/chapter-045/routing.py)

The failed-shard test removes s2 from the in-memory fixture. East's only owner remains available. West's query raises an error because its global page needs results from both owners. If a product accepts a partial queue, explicitly mark the missing owner and coverage time before allowing an operator to act. The fixture reads static data. Concurrent writes during pagination require an agreed snapshot boundary for an exact export.

## Move a bucket without losing writes

Separating logical buckets from physical owners lets operators relocate a bucket while preserving the hash function. Changing the bucket count itself changes routing for existing keys and requires a migration. Prefer the database's supported movement protocol for managed shards. For an application-owned directory, test the following handoff in isolation.

1. Copy a consistent bucket snapshot to a private destination and record the source position.
2. Replay changes through a chosen boundary. Fence old writers using a placement generation and confirm all accepted writes are present at the destination.
3. Compare tenant-scoped key sets, revisions and business totals. Publish the new owner through a conditional directory update. Stale-generation requests must refresh and retry with stable intent IDs.
4. Retain recovery evidence through the rollback window. Once the destination accepts new writes, reconcile those writes before routing back. Pointing at an old copy can discard acknowledged edits.

The platform team owns directory availability, capacity, movement throttling and backups. Application owners define queue completeness and tenant scope. Restrict directory updates, authenticate inter-shard traffic and apply tenant authorization even when a shard hosts only one tenant today. Rehearse a coordinated restore of placement metadata and owner data before relying on a recovery objective.

| Symptom | Inspect | Response |
|---|---|---|
| Balanced bytes but one owner saturates | Requests by tenant, order and bucket | Move splittable work and investigate the hottest individual key |
| Exact lookup contacts every shard | Query predicate, key types and router metadata | Restore the full scoped routing key |
| Rows repeat during migration | Placement generation and ownership overlap | Reconcile the bucket at a consistent boundary and fence stale routes |
| Global queue slows while local queries are fast | Fan-out count, tail latency and candidate bytes | Reduce fan-out or evaluate a maintained queue projection with a freshness contract |

## Exercises and worked answers

1. **How many candidates can four owners return for a page of 25?** At most 100 before the global merge.
2. **Does a tenant filter guarantee single-shard routing?** Tenant membership can span many buckets. The placement map determines the owner set.
3. **Can adding replicas solve west's single-owner write bottleneck?** With a primary-based shard, replicas support durability and eligible reads. The owner still accepts the writes.
4. **What makes a rollback after cutover different from an aborted copy?** After cutover the destination may hold new acknowledged writes. Preserve and reconcile them before returning ownership.

## Validation

Primary references above cover MongoDB 8.0 and were consulted on 2026-12-13. Five local model tests passed on CPython 3.13.15. Live sharding, concurrent migrations, authorization and independent technical review await validation. [Test record](../labs/chapter-045/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 046, Bulk ingestion and change streams
