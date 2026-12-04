# Chapter 004 — Operational, transactional and analytical workloads

At a warehouse packing station, three people ask about the same box. A picker asks how many units remain. A packer confirms a shipment. A planner asks how many units shipped this week. They share a vocabulary and a dataset, but a good answer to each question has a different deadline and a different correctness test.

**Preparation and time.** Read [Chapter 003](003-data-information-metadata-and-semantics.md) and allow 35 minutes with basic SQL. By the end you should be able to classify a request by its purpose and access pattern, identify the state change that must commit atomically, and choose when reporting should move off the fulfillment database.

## Classify the work before selecting the store

A workload is a collection of operations together with their frequency, concurrency, data volume and service requirements. **Operational** describes the purpose of supporting a live business process. Looking up a SKU and confirming a shipment are both operational. **Transactional** highlights a correctness boundary. Multiple changes may need to succeed as one unit while concurrent callers compete for the same stock. **Analytical** describes work that combines observations to explain a pattern or guide a decision. An analytical result can itself serve an operational decision, such as which packing line to staff tomorrow.

| Request | Rows touched and correctness test | Measurement to collect |
|---|---|---|
| Show available units for one SKU | Locate one current balance by key. State which instant the balance represents. | Peak request rate, tail latency and age of the displayed value |
| Confirm shipment | Conditionally decrement one balance and insert one shipment. Both effects commit together. | Commit latency, conflict rate, retry outcomes and stock reconciliation |
| Rank SKUs by units shipped this week | Read shipments in a defined business-time window and group by SKU. Count committed shipments once. | Input rows, report duration, source cut-off and cost per refresh |

A screen may show six units and another packer may claim four before the next click. Recheck the available balance inside the shipping transaction. A faster lookup shortens that interval but cannot reserve stock.

## One ledger, three operations

Assume a single warehouse with ten units of A and eight of B, no receipts or returns, and globally unique shipment IDs. Three commits ship three A, two B, then one A. The lookup now shows six A. The shipment report shows four A and two B. Reconcile each SKU separately: opening units minus committed shipments equals closing units. A count of shipment *rows* would report two for A, even though four *units* left the warehouse.

In the lab, a conditional update claims stock only when enough units remain. The same transaction inserts the shipment record under a unique identifier. A duplicate identifier can fail **after** the stock update succeeded. The exception leaves the transaction block and both statements roll back. This is observable: after trying to ship three A twice with the same ID, seven remain and the ledger contains one shipment. For a production API, also persist the request identity and outcome so a client recovering from a lost acknowledgement can retrieve the original result and detect a changed payload.

## Choose a reporting path

Begin with a keyed balance table and a shipment ledger in the same transactional store. This gives fulfillment one write owner and lets a modest report read committed data directly. An index on the balance key serves the picker. A report over a week of shipments has a different access pattern. A time index can narrow a selective interval, but aggregating most of a table can still make a scan economical. Inspect the actual plan and benchmark with representative distributions. An additional index also costs space and work per shipment.

Suppose a site commits 20 shipments per second continuously. Seven days then contain 12,096,000 shipments. A full weekly scan every minute rereads much of the same history. Before changing the design, run the peak shipping workload both with and without the report. Compare tail commit latency, I/O, lock waits and report duration. Row count alone cannot tell you which resource runs out first.

If the planner accepts a five-minute delay, a separate reporting store or incremental summary can absorb that repeated work. Copy committed changes with stable identifiers, deduplicate on replay and record the source position included in each refresh. Publish the new summary and its cut-off together. For returns, define whether a period reports gross shipments, returns, or net movement and record the business date used. A midnight correction can require recomputing yesterday’s totals. A read replica offers another option for moving scans away from the primary, with its own capacity, lag and operating cost. Keep final stock claims on the authority that enforces the invariant.

## Operate the boundary

The fulfillment team owns the stock constraint and retry behavior. The reporting team owns aggregation definitions and refresh completeness. Give planners read access to the fields their report needs, and reserve shipment writes for the fulfillment service. Isolate bulk reporting connections and bound report concurrency. A planner’s refresh should have a defined timeout and a visible last-complete cut-off.

| Symptom | Diagnostic step | Recovery |
|---|---|---|
| Report trails the packing station | Compare source and report at the same committed cut-off. Measure backlog and oldest unapplied change. | Resume from a durable checkpoint, deduplicate, then reconcile by SKU. |
| Shipping slows near each refresh | Compare commit latency and I/O during matched windows with reporting enabled and suspended. | Bound the scan or shift it to an independently sized reporting path. |
| Stock falls twice after a retry | Trace one request ID through both balance and shipment records. | Stop duplicate application, reconcile affected keys and correct through an auditable adjustment. |

## Hands-on lab and exercises

Run the [in-memory warehouse lab](../labs/chapter-004/README.md). Predict both outputs before execution. Inspect the duplicate-shipment test and identify which statement succeeded before the exception. The lab uses SQLite to demonstrate the transaction boundary. Concurrency behavior and isolation must be checked on the database chosen for deployment.

1. **Why can a correct weekly report disagree with the current stock screen?** The report counts movement during a window. The screen shows a balance at an instant and also depends on opening stock, receipts and adjustments.
2. **Would an extra replica solve overselling?** It can serve an advisory read. The authority must still evaluate the quantity condition when committing each claim.
3. **A reporting consumer crashes after writing a summary but before recording its position. What should replay do?** Recompute and replace the affected summary from identified source records, or apply each change once using a durable deduplication key. Couple progress and publication so a restart cannot silently double a shipment.

## Sources and validation

SQLite documents its implicit and explicit transactions and the limits on concurrent writers in [Transaction control](https://www.sqlite.org/lang_transaction.html). Its [Query Planning](https://www.sqlite.org/queryplanner.html) guide explains the cost trade-offs between scans and indexed retrieval. Both references were consulted December 4, 2026. The [validation record](../labs/chapter-004/VALIDATION.txt) identifies the tested runtime and the limits of the experiment.
