# Chapter 042 — Workload-driven schema design

**Draft · 35 minutes including lab**  
Prerequisites — SQL, nested records and [document database fundamentals](041-document-database-fundamentals.md).

## Learning objectives

Describe a workload precisely enough to reproduce it, derive a document boundary from a write invariant, and decide whether maintaining a second representation pays for itself. Test two read paths against the same dispatch outcome.

## One order, two screens

A picker opens a single order and needs every line. A dispatcher refreshes the next twenty open orders for one tenant and needs only the order ID, due time and total pieces. Both screens use the same source of truth. Fetching whole orders for the dispatch screen makes its response size depend on the longest orders in the queue.

Start with a trace of operations. Record filters, ordering, projected fields, peak arrival rates, result sizes, freshness requirements and failure consequences. Include the busiest tenant and the largest supported order. A daily average can hide the five minutes when several warehouses release work together. MongoDB's schema design process starts from workload identification and relationships between the data. [MongoDB schema design guide](https://www.mongodb.com/docs/manual/data-modeling/schema-design-process/)

| Operation | Synthetic peak | Required result | Consistency requirement |
|---|---:|---|---|
| Open pick list | 60 reads/s | One tenant-scoped order with up to 100 lines | Show the accepted revision |
| Refresh dispatch | 200 reads/s | First 20 open orders by due time then ID | Closed orders disappear on the next authoritative read |
| Edit order | 40 writes/s | Replace validated lines, state and due time | Total pieces agrees with the accepted lines |

The secondary ID sort resolves ties at a fixed snapshot. A user paging through a changing queue can still miss an order whose due time changes between requests. For dispatch, refresh the short first page. For a certified export, pin the source revision or snapshot for all pages.

## Choose the write boundary before the read path

Store the bounded lines with the order when they share its lifecycle and must be consistent with its status. For an edit, compute the card's total from the accepted lines. Give the order and card the same tenant-scoped identity. Independent writers updating the total separately would have to agree on which revision they used.

| Candidate | Read and write consequences |
|---|---|
| One order document with indexed queue fields | Store the computed total on the order. An engine supporting field projection can return a small result. Check whether fetching the document still dominates storage I/O. |
| Transactionally maintained dispatch card | Keep a compact row or document optimized for queue scans. Each order edit now maintains two representations and an additional access path. |
| Asynchronous dispatch projection | Scale the projection separately. Carry a source revision and measure lag. A strict immediate-visibility requirement may rule out this design. |

Test the single-document candidate first if a projected query can meet the target. A covering index may satisfy the read directly, at the cost of more index storage and maintenance. For a separate card, an index beginning with tenant and state followed by due time and ID supports the filter and sort. Verify the actual plan with representative data. SQLite describes how multicolumn indexes serve searching and sorting together. [SQLite query planner](https://www.sqlite.org/queryplanner.html)

## Estimate the opportunity

Assume each full order averages 12 KiB, each card 200 bytes and all pages contain twenty orders. A client retrieving complete orders at 200 refreshes/s receives about 46.9 MiB/s of payload. Projected cards need roughly 0.76 MiB/s. These figures exclude protocol overhead, caching and compression. Both a server-side field projection and a separate card can deliver the smaller response. The network estimate alone cannot justify the second store.

At two million orders, 200-byte cards add about 400 MB before indexes and replicas. At 40 edits/s, updating each card once adds 144,000 card writes per hour of peak traffic. Compare the three candidates at equal page contents and freshness. Measure p95 dispatch latency, p99 edit latency, storage bytes read, index growth and cost per thousand successful operations. Include a test where one tenant owns half the open orders.

## Lab — compare a queue with its source

Run the fixture, then predict the first page when two west orders share due slot 8. A sorts before B. The east order due in slot 7 belongs to a different queue. Closing west/A moves west/C onto the page. Changing B to due slot 7 with line quantities three and two moves it to the front with five pieces. [Runbook](../labs/chapter-042/README.md) · [Executable fixture](../labs/chapter-042/workload.py)

The reference path reads the tenant's order documents, computes their totals and sorts the open orders. The second path reads a materialized card maintained in the same SQLite transaction. The tests compare exact ordered results and assert independently specified expected values. Interrupting an edit between the order write and the card write rolls both back. The fixture uses one writer. In a multi-editor service, use an expected revision in the write predicate and update the card only after that predicate succeeds.

## Deploy and operate the design

Build candidate cards against a consistent snapshot, then replay later revisions before switching readers. Compare per-tenant queue membership, order, due times and totals. Track discrepancies by source revision. Keep the source query available during the rollout and verify that it can handle fallback traffic. A source query that overloads the order writer during peak dispatch needs admission limits.

The fulfillment team owns line and status semantics. Platform operators own index capacity, restore drills and transaction latency. Enforce authenticated tenant scope on both paths. Restrict cards to fields needed for dispatch. A restore drill should rebuild the cards from orders and verify samples spanning closed orders, large orders, ties and empty queues.

| Symptom | Inspect | Response |
|---|---|---|
| Items flicker between refreshes | Tied due times, secondary sort and changing state | Add deterministic ordering and identify genuine queue changes |
| Queue stays fast but edits slow | Index maintenance, card size and lock waits | Measure write amplification and simplify redundant access paths |
| One tenant gets poor latency | Selectivity, skew and number of candidates examined | Trial a scoped index and repeat the hot-tenant trace |
| Restored card disagrees with order | Source revision and transformation version | Rebuild and reconcile before serving the affected queue |

## Exercises and worked answers

1. **What if the queue needs only ten entries?** Under the same assumptions, client payload for either representation halves. Storage I/O depends on the chosen read path.
2. **A new field holds the last 500 scan events. Should the card include it?** Dispatch uses none of those events. Keep history independently addressable and project only the fields the screen needs.
3. **When could an asynchronous card work?** When users accept a defined visibility delay and the system measures it, handles replay and revalidates binding actions at the authority.
4. **Knowledge check — does agreement between the two paths prove correctness?** They share the total calculation. Independent expected examples and reconciliation against fulfillment controls test errors both paths could share.

## Validation

References above were consulted on 2026-12-13. Four local tests passed on CPython 3.13.15 and SQLite 3.50.4. Production load measurements, document-engine execution and independent review remain pending. [Validation record](../labs/chapter-042/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 043, Indexing and query plans
