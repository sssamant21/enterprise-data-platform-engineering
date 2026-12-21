# Chapter 067 — Mutable records and versioned indexing

A distributor withdraws a valve from its catalog at noon. At 12:03 a worker retries an older update after a network timeout. The valve reappears in search. Both messages carried the correct item ID. What information did the index lose when it removed the valve?

## Learning objectives

Allow 45 minutes. Review [CDC replay](056-wal-replication-and-cdc.md) and [tenant routing](066-routing-aliases-and-multi-tenancy.md). You will design an ordering rule for one mutable record, distinguish a duplicate from a conflicting revision, and recover from a failed index update without skipping the next retry.

## Define the unit of change

A search document is a projection of authoritative state. Its identity answers which entity changed. Its source revision answers which state supersedes which. A stream offset describes a position in a delivery channel. A search engine’s own concurrency token identifies a write to the indexed copy. Those values can progress independently.

In this catalog the source assigns a positive, strictly increasing integer revision per tenant and item. Every published revision contains the complete searchable title or an explicit withdrawal. The source commits the revision and the publication obligation together. A retry preserves that revision. The consumer must never assign a fresh revision simply because it received an old message today.

The contract assumes one ordering authority per entity. Independent upstream writers with local counters can both produce revision 8. A wall clock can also tie or move backwards. Serialize changes at the owner, or define an explicit merge rule and publish its resolved state. If a retired identifier can be reused, preserve the counter across reuse or introduce a new incarnation into the identity.

## Decide before writing

| Incoming revision | Payload comparison | Action |
|---|---|---|
| First known or higher | Complete document or withdrawal | Replace the current state and retain the new revision |
| Lower | Any | Classify as stale and retain the current state |
| Equal | Same canonical payload | Acknowledge a duplicate |
| Equal | Different payload or operation | Preserve the existing version and investigate the conflict |

The comparison and mutation must be atomic. Two workers can independently read revision 4, approve revisions 5 and 6, then finish in reverse order. A conditional write at the destination prevents the slower worker from overwriting revision 6. The lab uses a guarded SQLite upsert inside a write transaction.

A full image can jump from revision 1 to 3 because revision 3 carries every field required by the projection. If revision 2 changed the title and revision 3 contains only a price adjustment, skipping revision 2 leaves a stale title. For patches, require the stated predecessor or retrieve a fresh complete image from the source. For additive events such as stock movements, every distinct movement matters. Use an event ledger and deduplication instead of discarding lower-numbered movements.

## Work through a delayed withdrawal

The source identity is tenant A, item 7. Each row is one delivery in arrival order.

| Arrival | Revision | Payload | Decision | Searchable title |
|---:|---:|---|---|---|
| 1 | 1 | pump | Apply | pump |
| 2 | 3 | valve | Apply full image | valve |
| 3 | 2 | motor | Stale | valve |
| 4 | 3 | valve | Duplicate | valve |
| 5 | 4 | Withdraw | Remove searchable content and keep revision 4 | None |
| 6 | 3 | valve | Stale | None |
| 7 | 5 | pump | Apply authorized relisting | pump |

A **tombstone** is the retained record of withdrawal. Here it contains the scoped identity and revision with a null title. The search index no longer has a title to match. If the consumer also forgot revision 4, the delayed valve message would look like the first event for this key.

Size the retention policy from every permitted replay path. Suppose queue retries can arrive for 48 hours, an offline importer can replay 14 days and an operator can restore a 30-day-old snapshot. A two-day marker leaves two paths exposed. If restoration can replay arbitrarily old messages, a finite time limit alone cannot ensure safety. Fence older generations or reconcile with authoritative state before accepting replay. Preserve only the minimum permitted withdrawal metadata and apply the owner’s retention policy.

## Implement the boundary

The [lab](../labs/chapter-067/lab.py) keeps a state table and an FTS5 index in one SQLite database. This is the conditional part of the write.

```sql
INSERT INTO state(tenant, item, revision, title) VALUES (?, ?, ?, ?)
ON CONFLICT(tenant, item) DO UPDATE
SET revision = excluded.revision, title = excluded.title
WHERE excluded.revision > state.revision
RETURNING id;
```

A returned row identifies the stable local document ID. The worker removes the previous text for that ID and inserts the new title if present. An empty result sends the worker to the existing revision and title to classify the delivery. The write transaction covers both tables. If the index operation fails, the revision change rolls back too.

With a remote search engine, committing a local checkpoint and then issuing a network write creates a failure window. A crash between those steps can make the retry skip an unapplied document. Persist pending work durably, apply it with a destination-side version guard and mark it complete after confirmation. If confirmation is lost, retry the same version and reconcile the destination. Track contiguous completion separately from the largest version seen for any item.

## Elasticsearch 8.19 choices

For a projection driven by source revisions, external versioning accepts a strictly higher version or a write to an absent document. A version conflict can indicate a duplicate, stale delivery or broken producer contract. Retrieve the relevant scoped state before classifying a conflict that needs investigation. The external_gte option permits equality, which can hide competing payloads at the same revision.

For an editor changing a document it just read, the pair if_seq_no and if_primary_term guards against intervening writes. After a conflict, re-read the current document and reconsider the edit. These tokens describe the destination’s history. A rebuild into a new index still needs the source revision for replay.

Elasticsearch retains deleted-document version information for a limited interval controlled by index.gc_deletes, documented as 60 seconds by default in 8.19. A retry three minutes later can outlive that protection. One design keeps a minimal withdrawn document under the same ID with the source version and excludes it from every read path. Another uses a durable source-side ledger with coordinated, ordered publication and reconciliation. Account for direct ID reads, suggestions, caches and exports when checking withdrawal visibility.

## Hands-on lab — fail between the two writes

From the repository root run `python labs/chapter-067/lab.py`. The tested environment uses Python 3.13.15, SQLite 3.50.4 with FTS5 and a writable temporary directory. Each test creates a disposable database. Cleanup closes connections and releases the temporary directory. Expect six passing tests.

1. Trace the replacement test. Searching for pump or motor returns nothing after revision 3. Searching for valve returns item 7 at revision 3.
2. Inspect the equal-version test. An identical title returns duplicate. A withdrawal at that same revision raises an error and leaves the valve visible.
3. Follow the reopen test. A withdrawal survives a connection restart. A delayed revision cannot restore the title, while revision 5 can relist it.
4. Examine all six permutations of three revisions ending in a withdrawal. Each ordering uses a different item. The final database has six withdrawal markers and zero searchable rows. A separate test reuses item 7 across tenants.
5. In the rollback test a connection-local authorizer denies the index removal after the state upsert. The original pump remains at revision 1. Restoring normal access permits revision 2 to succeed on retry. If the state write had committed early, the retry would have appeared redundant.

## Operations and troubleshooting

The source owner defines revision semantics and resolves contradictory payloads. The indexing team owns delivery lag and replay. Restrict publisher access, derive tenant scope from trusted records and keep sensitive payloads out of diagnostic logs. Record the key reference, source revision, decision and destination generation. Compare a sample of source records against visible search results, including recently withdrawn items.

| Symptom | Investigation and recovery |
|---|---|
| Withdrawn item returns after a rebuild | Check whether the new generation received withdrawal markers and late changes. Hold the switch until scoped identities reconcile. |
| Equal-version conflicts increase | Compare producer versions and canonical fields. Quarantine contradictory deliveries and request an authoritative correction. |
| Latest revision stored but old title visible | Compare destination state, search visibility and cache generation. Repair incomplete indexing before advancing the checkpoint. |
| Replay overwhelms the cluster | Bound retry concurrency, inspect per-item bulk results and coalesce only complete images whose intermediate states may safely be skipped. |

## Exercises and worked answers

1. **Revision 9 arrives before revision 8. Can the worker apply it immediately?** Yes for a complete replacement under this contract. A patch requiring revision 8 needs its predecessor or a fresh source image.
2. **An item is withdrawn at revision 12. A producer sends a title at revision 12. What wins?** Keep the withdrawal and flag the conflict. Relisting requires an authorized higher revision.
3. **Does the permutation test establish correctness for concurrent remote writers?** It covers six sequential delivery orders. A remote test must also coordinate overlapping writes and inject uncertain acknowledgements.

## Sources and validation

Consulted 2026-12-21 UTC. SQLite documents [conditional upserts](https://www.sqlite.org/lang_upsert.html). Elasticsearch 8.19 documents [external versioning](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/docs-index_.html), [optimistic concurrency control](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/optimistic-concurrency-control.html) and [deleted-version retention](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/docs-delete.html).

The [validation record](../labs/chapter-067/VALIDATION.txt) covers the local SQLite projection. Live Elasticsearch, distributed concurrency and production access controls remain untested. Independent technical review and publication approval are pending.
