# Chapter 066 — Routing, aliases and multi-tenancy

Two distributors use part number 7. One sells a pump and the other sells a valve. Both catalogs share a search cluster. During a rebuild, the valve moves to a different shard while the pump stays put. How can the service keep the same public address, find both products and show each distributor only its own catalog?

## Learning objectives

Allow 40 minutes. Review [shard sizing](063-index-design-and-shard-sizing.md) and [filter scope](065-filters-sorting-and-aggregations.md). You will trace a tenant-scoped request, explain a routing collision, evaluate a candidate index and rehearse a rollback after new writes.

## Four decisions in one lookup

| Decision | Question | Catalog example |
|---|---|---|
| Identity | Which logical record is this? | The pair of tenant 3 and local part 7 |
| Routing | Where should the engine look? | Use tenant 3 as the routing value |
| Alias | Which physical generation serves this request? | The catalog read name resolves to green |
| Authorization | Which records may this caller see? | The caller is entitled to tenant 3’s catalog |

An **alias** is a stable name that resolves to one or more physical indexes. A **routing value** helps the engine select a shard or subset of shards within each target. Many distinct routing values can land on the same shard. A document identity must survive a change in physical placement. Authorization must hold even when unrelated tenants share every storage resource.

Derive the tenant from an authenticated, authorized context. If an operator can choose among multiple accounts, check membership before resolving the requested account. Construct the document ID from an unambiguous encoding of tenant and local ID. For two integer components, a string such as 3:7 works. Arbitrary strings need escaping or a length-delimited representation to avoid collisions.

## Follow the read and write paths

The catalog database owns the record. A publisher copies its tenant, stable ID, source revision and searchable fields into the current write index. With custom routing, use the same routing value for creation, retrieval, update and removal. Elasticsearch 8.19 can require routing in the mapping. That catches omission. The publisher must still verify that the supplied value belongs to the document.

Elasticsearch permits the same document ID to exist on different shards under different custom routing values. A write sent with a changed route can create a second copy. Treat a tenant reassignment as a controlled migration with a new identity, verified removal of obsolete visibility and reconciliation of both accounts.

For a search, the service resolves the alias, supplies routing where appropriate and constrains results to authorized records. Use the same constraints for counts, suggestions and exports. Elasticsearch applies alias filters to Query DSL searches but omits them on retrieval by ID. For direct lookups, authorize the operation, construct the tenant-scoped identity and verify ownership before returning content. Restrict direct access to underlying indexes. Cache entries must include the applicable access scope and index generation.

## Choose a tenancy model

| Layout | Useful when | Pressure to measure |
|---|---|---|
| Shared index with default routing | Many small tenants have similar schemas | Single-tenant queries may visit many shards |
| Shared index with tenant routing | Most requests target one tenant | A large customer can dominate one shard |
| Dedicated index for selected tenants | A customer needs a distinct mapping or lifecycle | More shards, metadata and migration paths |
| Dedicated deployment | Independent failure or administrative boundaries are required | Extra capacity, upgrades and recovery drills |

Suppose an eight-primary index receives 600 single-tenant searches per second. If each search visits all eight groups, the coordinator can issue 4,800 shard searches per second. A single routed group per request reduces that count to 600 under these assumptions. If one tenant accounts for 70% of requests, its group receives at least 420 searches per second. That is 5.6 times the evenly distributed average of 75. A lower aggregate task count can coexist with a longer queue on one shard.

Measure per-shard service time, indexing bytes, queue depth and rejected requests. Consider partitioned routing to spread one routing value across a subset of shards or move a dominant tenant to a dedicated index. Either choice changes fan-out and requires a placement and recovery test.

## Worked example — a generation change

The lab uses tenant number modulo shard count so the placement is easy to verify by hand. Elasticsearch uses its own routing algorithm. The synthetic blue generation has two buckets and green has three.

| Tenant | Local ID | Title | Blue bucket | Green bucket |
|---|---:|---|---:|---:|
| 1 | 7 | pump | 1 | 1 |
| 3 | 7 | valve | 1 | 0 |
| 2 | 9 | sensor | 0 | 2 |

In blue, tenants 1 and 3 share a bucket and reuse a local ID. The composite key preserves both records. The tenant predicate selects the correct title. Copying blue’s buckets directly into green would put two of the three records in the wrong location. Recompute placement from each logical document for the target generation.

Now change pump to pump kit at revision 2 after green has been built. Both generations still contain three records. The source and blue have the new title, while green has the old one. A count-only check would approve a stale generation. Compare identities, revisions, content and placement at a consistent source boundary.

## Hands-on lab — rehearse the switch

Run `python labs/chapter-066/lab.py` from the repository root. The [lab](../labs/chapter-066/lab.py) uses Python 3.13.15 and the standard library. Every test builds a fresh in-memory catalog. There are no files or services to clean up. Expect six passing tests.

1. Trace the collision test. The bucket objects for tenants 1 and 3 are identical, yet each search returns just its own title. A separate test rejects missing and invalid tenant context.
2. Inspect the changed-placement test. After the switch, the valve is retrievable from green bucket zero.
3. Follow the stale-content test. A failed comparison leaves blue active. Replaying the revised record into green allows the switch, and the next search returns pump kit.
4. Follow the guarded return. A sensor update lands after green becomes active. The attempted return to blue fails until the same update reaches blue. The final search must return sensor kit.
5. The stale-operator test checks the expected active name. A second operator working from an obsolete view must inspect the new state before deciding what to do.

The model executes one operation at a time. Its comparison and assignment cannot establish distributed atomicity. Its positive-integer check assumes an upstream authorization decision. The fixture also assumes ordered publication. Chapter 067 examines how to handle delayed versions.

## Production cutover and recovery

The platform operator owns alias changes. The publisher owns source progress, and the search owner verifies tenant-specific results. Agree on a pause or reversal condition before the migration.

- **Build.** Pin a source snapshot and change-stream position. Populate the candidate, replay changes including withdrawals and record a verified high-water mark. Budget for overlapping indexes, replicas, merge space and replay traffic.
- **Close the race.** Serialize deployment operations. Briefly fence publication or coordinate it through a durable sequence so changes between comparison and cutover have a known destination. Wait for the candidate to become searchable. Check overlapping IDs, recently revoked access and representative counts.
- **Switch.** Submit related alias removals and additions together using the aliases API. Require expected removals to succeed, inspect action results and read back the resolved targets. Explicitly designate the write index when a write alias covers several indexes. Keep reads on one complete generation unless the application defines overlap handling.
- **Verify.** Resume publication from the recorded boundary. Confirm a fresh revision is visible through the ordinary client path. Check tenants on different shards and track missing IDs, stale versions and unexpected changes in hit counts.
- **Recover.** If the alias request times out, read the actual state before retrying. Before reversing, replay post-cutover changes into the old target and repeat the checks. A name change alone cannot transfer missing writes.

## Troubleshooting

| Symptom | Investigation and response |
|---|---|
| Search finds a document but direct lookup misses it | Compare the identity, routing value and generation used by each path. Repair the publisher or lookup contract. |
| Counts double during migration | Inspect read-alias membership for overlapping generations. Restore the verified single target. |
| One tenant experiences long queues | Compare its traffic share with shard placement. Apply bounded admission and test a less concentrated layout. |
| A result crosses tenant boundaries | Suspend affected responses, invalidate scoped caches and audit direct lookups, aggregations and underlying index privileges before restoring access. |

## Exercises and worked answers

1. **Where does tenant 5 land in the lab?** Bucket 1 in blue and bucket 2 in green. It shares blue with tenants 1 and 3.
2. **Does a mandatory routing field prevent an incorrect tenant value?** It enforces presence. The service must bind the value to trusted tenant context and validate the indexed record.
3. **Why retain a source position for rollback?** It identifies the changes the former generation must receive before it can serve current results again.

## Sources and validation

Consulted 2026-12-21 UTC. Elasticsearch 8.19 documents [custom routing, uniqueness and routing partitions](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/mapping-routing-field.html) and [alias filters, actions and write indexes](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/aliases.html).

The [validation record](../labs/chapter-066/VALIDATION.txt) covers the local model. Elasticsearch execution, concurrent cutover, production authorization and load tests remain pending, along with independent technical review and publication approval.
