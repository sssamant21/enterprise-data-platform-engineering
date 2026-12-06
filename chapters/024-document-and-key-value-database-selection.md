# Chapter 024 — Document and key-value database selection

**Draft · 40 minutes including lab**  
Prerequisites — [Chapter 023](023-relational-database-selection.md), basic Python and familiarity with unique keys.

## Learning objectives

Choose a storage model from a list of reads and writes, define the boundary of an atomic change, estimate the cost of an extra access path and recover a stale catalog listing.

## What does the caller know?

A warehouse scanner supplies a tenant and a SKU. A buyer supplies a category and a maximum mass. Both want product information. Only the scanner already knows the record's identity.

A key-value interface maps an exact key to a value. If the value is opaque to the store, finding every lightweight tool requires another access path or a scan. A document interface exposes named fields inside a record, including nested objects, to queries and updates. An index can make a supported predicate selective. Merely storing JSON gives no assurance that a field query is efficient.

These capabilities overlap. Evaluate the actual operations available on each candidate. Separate three questions: how to locate a record, which changes must commit together, and how soon each reader must observe a commit. An atomic write can still leave an asynchronous listing behind.

## Worked decision — a synthetic parts distributor

Assume two million products averaging 4 KiB each, 9,500 exact reads per second, 500 category requests per second and 100 edits per second. Each category page returns up to 40 cards of 512 bytes. The scanner needs the current description after an acknowledged edit. Buyers tolerate five seconds of listing lag.

| Operation | Access path | Acceptance test |
|---|---|---|
| Scan a label | Exact key (tenant, SKU) | Read the acknowledged revision through the configured authoritative read path |
| Browse a category | Ordered index (tenant, category, mass_g, SKU) | Return the first 40 matching cards in stable order for a fixed snapshot |
| Edit specifications | Conditional replacement by key and revision | Two editors starting at revision 7 produce at most one revision 8 |

Raw product payload is about 7.63 GiB. One materialized card per product adds roughly 0.95 GiB before keys, replicas and storage overhead. Full pages deliver 500 × 40 × 512 = 10,240,000 bytes/s. Fetching every product separately after listing IDs could add 20,000 point reads/s, more than twice the scanner load. Measure that cost before optimizing only the most frequent request.

**Decision.** Start with a document database and a compound index for the buyer query. Keep bounded specifications with the product. Store unbounded edit history separately. Require a numeric mass in grams for mass-filtered products and define how older documents with missing mass are excluded. Test the query plan with the largest tenant. An index that locates matching records may still require document reads to assemble cards.

Choose a key-value store alone for a scanner-only deployment with stable keys. Add a materialized listing when fixed browse patterns justify operating a second representation. If the service must commit stock transfers across warehouses with accounting entries, revisit relational transactions before extending the product document.

## Designing for competing edits

The catalog API derives the tenant from authenticated scope and checks edit permission. It reads revision 7, validates the proposed document and asks the store to replace the record only if its revision is still 7. The replacement carries revision 8. A failed condition requires a fresh read and a merge decision. A client-side check followed by an unconditional write leaves a race.

MongoDB documents single-document atomicity and the use of an expected field value in the update filter. DynamoDB supports conditional writes, including an absence check for creation. For a versioned update, compare the stored revision and advance it in the same operation. Neither example establishes the read consistency of every replica or index.

When a response is lost, a revision mismatch on retry does not identify the winning writer. Persist an operation identifier and result for the agreed retry window if callers need definitive replay. A last-operation field alone loses evidence after the next edit.

## When a product moves categories

Suppose A7 moves from tools to parts. The scanner sees revision 8 while the tools page still shows revision 7. In a derived listing design, capture committed changes through a durable change stream or transactional outbox. A worker reads the current product and updates the listing. Track the revision applied per product so a delayed worker cannot replace a newer card.

A listing keyed by category needs both the old and new membership. Carry the previous key in the change record or maintain a reverse lookup. If the two changes cannot commit together, expect a temporary duplicate or omission. Reconcile both memberships against the source, and recheck product details before any binding order. A cursor containing mass and SKU resolves ties, but changing mass between pages can still move a product past the cursor. Use snapshot semantics for an exact export.

## Lab — reproduce a stale listing

Run the [lab](../labs/chapter-024/README.md) and inspect [catalog.py](../labs/chapter-024/catalog.py). Predict the tools result after the source changes but before projection. It still contains A7. Refresh twice and observe one parts entry and no tools entry.

The model uses a dictionary keyed by product for the projection. This makes replacement easy and forces browse to scan the dictionary. It illustrates visibility and replay, while deliberately omitting physical index performance. The sequential revision check would require a server-side conditional operation in a concurrent service.

## Production trial and troubleshooting

Replay the stated rates for 15 minutes against the same seeded data on each candidate. Repeat with half the scanner traffic directed at one SKU. Record engine build, region, replication, read mode, index definitions, p99 latency by operation, examined records per page and total cost per million requests. Include backup storage, index writes and worker capacity. Proposed gates are scanner p99 below 50 ms, listing lag within five seconds for 99.9% of changes and zero accepted stale edits. These are trial targets.

| Symptom | Evidence to inspect | Response |
|---|---|---|
| One tenant has slow pages | Examined versus returned records, field types and sort order | Correct the query or index and retest with skew |
| Fast reads but old cards | Oldest unapplied change and per-product revision gap | Mark browsing degraded, recover the consumer and reconcile |
| Many conditional failures | Conflicts by SKU and operation ID | Separate retries from genuine editor contention before increasing capacity |
| One key dominates latency | Per-key traffic and throttling | Coalesce compatible reads only where freshness permits. Adding partitions cannot split a single unchanged key |

The catalog team owns schema compatibility and reconciliation. The platform team owns encryption, least-privilege worker access and recovery drills. Keep document bodies out of logs. During a restore drill, recover the authoritative snapshot, replay retained changes from its checkpoint and compare revisions and category membership before enabling browse. Rebuilding two million cards at 2,000 cards/s takes at least 1,000 seconds, already longer than a 15-minute recovery objective. Test a faster rebuild or restore a checkpointed listing. Keep exact reads available if their freshness guarantee still holds.

## Exercises and worked answers

1. **Knowledge check — can an opaque value contain JSON?** Yes. The deciding capability is whether the store can query and index the required fields.
2. **What if only one quarter of page requests return 40 cards and the rest return eight?** Mean page size is 16 cards. At 500 pages/s, separate fetches add 8,000 reads/s without caching.
3. **Revision 9 arrives before revision 8. What must the worker do?** Apply the current state with a conditional revision guard. Reject a later attempt to install revision 8 and verify that obsolete category membership is gone.
4. **Can the lab prove tenant authorization?** No. It tests filtering with supplied tenant names. Test authenticated identity binding and denial of cross-tenant access separately.

## Sources and validation

Accessed 2026-12-06. [MongoDB Manual, Atomicity and Transactions](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/) covers single-document operations. [DynamoDB Developer Guide, Condition expressions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html) covers conditional creation and updates. Both are rolling documentation. Confirm behavior against the chosen deployment before adoption.

[Validation evidence](../labs/chapter-024/VALIDATION.txt) records five local tests. No database service or production workload was exercised. Independent review remains pending.

[Master outline](../MASTER-TOC.md) · Next — Chapter 025, Search engine selection
