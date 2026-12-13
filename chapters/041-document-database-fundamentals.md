# Chapter 041 — Document database fundamentals

**Draft · 35 minutes including lab**  
Prerequisites — Basic SQL, JSON objects and the distinction between source records and derived views.

## Learning objectives

Choose the boundary of an order document, distinguish an embedded historical value from a reference to current data, and implement an update that detects a stale reader. Verify how nested arrays, missing fields and explicit nulls affect queries.

## Which price belongs on the order?

Dispatch opens order 17. It contains two pumps at 350 cents each and one fitting at 200 cents. The order totals 900 cents in a single currency. Tomorrow the catalog price of the pump rises to 400 cents. Looking up today's catalog prices to reprint yesterday's order would produce 1,000 cents. The order needs both a reference to the product and the price agreed at purchase.

A document groups named fields, nested objects and arrays under one identity. A collection holds documents with a shared purpose. The choice of which facts live together determines how many records a reader fetches and which changes can be committed together. MongoDB stores BSON documents, with types beyond JSON and a 16 MiB maximum document size. Check the product's limits when deciding how much history or detail to embed. [MongoDB document model](https://www.mongodb.com/docs/manual/core/document/)

## Draw the document boundary

| Fact | Representation | Reason |
|---|---|---|
| Order identity | Tenant plus order number | Two distributors can both issue order 17 |
| Order status and revision | Scalar fields on the order | Ship the order only if the expected state still holds |
| Quantity, SKU and agreed price | Bounded array of order lines | A packing slip and historical total use the same lines |
| Current product specifications | Separate catalog document keyed by SKU and catalog scope | One catalog edit can serve many orders |
| Scan history | Separate records keyed by order and event identity | Repeated scans can grow for years |

Assume a business limit of 100 lines per order. At an estimated 200 bytes per encoded line, the lines occupy about 20 KB before the rest of the document. Measure actual encoded sizes at the upper tail. If a bulk purchase can contain 50,000 lines, the original assumption no longer holds. Paging child records by order and line number reduces read amplification for a clerk viewing one page. It adds a consistency requirement when a signed total spans pages. Record a release revision or use a transaction for the complete purchase.

Embedding a value also fixes its meaning in time. Label the purchase price as integer minor units and store an explicit currency in a multi-currency catalog. Define missing dock as “assignment pending” only if that is the agreed business rule. An explicit null may instead mean “assignment cleared.” A reader that collapses both to an empty string loses that distinction.

## Read and update by identity

For a single order, route by authenticated tenant and order number. For a work queue, filter by tenant and status and add a stable sort key for pagination. A compound index helps when its keys match the predicate and requested order. Indexing every optional field consumes space and adds work on each update. Measure documents examined per returned order under realistic tenant skew.

Suppose two operators open revision 1. The first ships the order. The write predicate includes tenant, ID, revision 1 and status open. One atomic update changes status to shipped and revision to 2. A delayed update using revision 1 matches zero records. The application should read the authorized current state before deciding whether a retry makes sense. A zero-match result also occurs for an absent or inaccessible order, so avoid exposing another tenant's record while diagnosing it. MongoDB supports this expected-value predicate in single-document writes. [MongoDB atomicity and transactions](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/)

Changing an order and decrementing a shared stock balance touches two aggregates. A single-document guarantee covers only the order update. Use a transaction spanning both records when the deployment supports it, or reserve inventory first and persist an explicit pending state with an idempotent settlement process. A relational model may be simpler when the dominant operations repeatedly enforce constraints across orders, stock and payments.

## Lab — read an embedded order and ship it once

The fixture stores two tenant-scoped JSON orders in SQLite and creates an index on tenant and the status expression. Its array expansion returns one row per embedded line. Predict the sum before running the tests. Then follow the state of west/17 and east/17 after shipping only the west order. [Lab instructions](../labs/chapter-041/README.md) · [Executable fixture](../labs/chapter-041/documents.py)

| Observation | Expected result |
|---|---|
| Sum quantity times agreed price for west/17 | 900 cents |
| First conditional shipment at revision 1 | One row matched |
| Repeat the same write at revision 1 | Zero rows matched, stored revision 2 |
| Read east/17 after the west update | Still eligible for the open queue |
| Compare missing dock with explicit null | SQL NULL for missing, text “null” for the JSON null type |

The JSON validity constraint rejects malformed text. Valid JSON alone can still encode a negative quantity or a price spelled as text. A production schema should validate required fields, units, types and line limits on every supported write path. The lab's state tests use sequential stale revisions on one connection. SQLite JSON functions provide the nested operations used here. [SQLite JSON functions](https://sqlite.org/json1.html)

## Production checks and troubleshooting

Order engineering owns the price snapshot and revision contract. Platform operators own index capacity, replication settings and restore drills. Apply tenant scope on reads and writes using a trusted identity. Keep billing and delivery details out of diagnostic payloads. If shipping returns an uncertain outcome after a timeout, reconcile an operation receipt before triggering fulfillment again. A revision guard can suppress a repeated database edit while a downstream notification still needs its own deduplication key.

| Symptom | Evidence | Response |
|---|---|---|
| Reprinted total changes with catalog updates | Compare stored price and query inputs | Read the agreed order-line price and reconcile affected invoices |
| Queue latency rises in one tenant | Inspect query plan, selectivity and result size | Trial a tenant/status/sort-key index and measure write overhead |
| Frequent revision mismatches | Examine which independent operations touch the same order | Shorten edits or move independently owned history into child records |
| Restored orders lose referenced data | Compare order and catalog recovery points | Restore consistent dependencies and verify historical totals and current lookups |

## Exercises and worked answers

1. **Should tomorrow's product description change an old invoice?** If the invoice must reproduce the original description, embed the approved text or reference an immutable catalog revision.
2. **What does a failed revision predicate prove?** The complete predicate failed to match. Check the authorized record and its state before retrying.
3. **What if every customer event is appended to one document?** Size and contention grow with customer lifetime. Store events separately and embed a bounded summary if the read path needs one.
4. **Can an order-status index authorize tenant access?** An index locates candidates. Authorization still requires a trusted tenant claim and an enforced policy.

## Validation

Sources above were consulted on 2026-12-12 US Eastern time. Five local tests passed on CPython 3.13.15 and SQLite 3.50.4 after qualifying the order ID in the array query. Live document-database behavior, distributed recovery and independent review await validation. [Test record](../labs/chapter-041/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 042, Workload-driven schema design
