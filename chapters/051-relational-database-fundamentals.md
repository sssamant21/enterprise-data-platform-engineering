# Chapter 051 — Relational database fundamentals

A merchant accepts three orders. A dashboard reports four. Both services read the same database and every record is valid. To explain the discrepancy, start with the question each row answers.

## Learning objectives

By the end of this chapter you can declare the grain of a table, choose a key for a one-to-many relationship, predict how a join changes row counts and prove that an order write rolls back as a unit. Allow 35 minutes. You need basic SQL and a local Python installation with SQLite for the lab.

## From a business fact to a row

The order header records acceptance of one order, including its account. A line records one priced position within that order. The header can exist while the buyer is still adding lines. These statements define the **grain**, the meaning of one row in each table. They also explain why order count and line count answer different questions.

In the relational model, a relation is a set of tuples with named attributes. In SQL, a query can return duplicate rows, and row order requires an explicit ordering clause. A primary key makes identity explicit in the stored table. In our ledger, order ID identifies a header. Line number belongs to an order, so the pair of order ID and line number identifies a line. The same product could legitimately appear on two lines with different negotiated prices. Product identity alone would discard that distinction.

A foreign key requires each supplied parent identifier to match an existing order. It allows an order with zero lines. If checkout requires at least one line, enforce that rule at the transition from open to submitted, with a transaction and a concurrency policy shared by every writer. A foreign key alone cannot establish that business state.

## Design the write and read paths

The order service owns both tables. For an atomic checkout write it opens a transaction, inserts the header and lines, then commits before acknowledging success. A statement failure needs a defined response. The lab propagates the exception through Python's connection context manager so earlier inserts in the transaction roll back too. A lost acknowledgement after commit introduces a different problem. Give every checkout request a stable, unique request ID and reconcile that ID before retrying.

Finance reads totals at order grain. Starting from headers preserves the population of accepted orders. A left join keeps an empty order by supplying nulls for the missing line. The aggregate groups back to order grain. Unit prices are snapshots in integer USD cents. Reading today's catalog price during reconciliation would silently reprice historical sales.

| Order | Stored lines | Total in USD cents |
|---|---|---:|
| 10 | Two units at 350 and one at 500 | 1200 |
| 20 | Empty | 0 |
| 30 | Empty | 0 |

The left join produces four rows, two for order 10 and one each for orders 20 and 30. Counting a non-null line key returns two. Counting distinct order IDs returns three. For order totals, summing the line extensions yields a null sum for each empty order. Here zero is a valid display value because an empty order has no charges. An unknown price would require a different representation and policy.

An embedded order document offers a convenient single-order read when the line collection is bounded. Separate relations suit this workload because accounting also groups lines across orders, and keys can enforce identity across writers. A materialized order summary can reduce repeated aggregation at high read volume. Its owner must define freshness, replay and reconciliation before finance relies on it.

## Hands-on lab

From the repository root run `python labs/chapter-051/lab.py`. The [lab](../labs/chapter-051/lab.py) uses Python 3.13.15 and SQLite 3.50.4 as tested. It creates a fresh in-memory database per test, enables foreign keys on its connection and uses strict tables. No service or package installation is required with this Python build. Closing the connection releases the database.

Read the totals query and predict its three output tuples before running it. The suite checks the totals above, the three distinct count measures, rejection of an orphan and rollback of a batch containing a repeated line key. Expect four passing tests and a final OK. Change the totals query to an inner join in a disposable copy and predict which two orders disappear. Restore the left join to recover the full population.

## Production operation and troubleshooting

- **Finance reports more orders than the order service.** Compare counts before and after each join. Joining two one-to-many child tables can multiply both money and units. Aggregate each child to order grain before combining their measures.
- **Orphans appear after an import.** Check the foreign-key setting on the import connection. In SQLite, enable it before opening the transaction. Run `PRAGMA foreign_key_check` to locate violations, then reconcile with the service owner before correcting source records.
- **Writes stall during checkout.** SQLite permits one active writer at a time. Keep write transactions short, measure time spent waiting and bound retries. A slow network call inside a transaction extends contention. A client/server database may better fit many concurrent writers. Measure under representative load.
- **Totals change after recovery.** Restore a consistent database backup into isolation, verify keys, and compare order counts and daily amounts with a known cutoff. The in-memory lab tests rollback only. Disk durability, backup recovery time and failover require separate deployment tests.
- **Reporting competes with checkout.** Inspect plans for scans and measure latency at peak. The composite line key starts with order ID, supporting lookups by order. Additional indexes add write and storage costs. Restrict ledger writes to the order service and expose only the columns finance needs through its reporting interface.

## Exercises and worked answers

1. Order 20 gains one line worth 90 cents. Predict all three counts in the lab. **Answer:** Four joined rows, three non-null line keys and three distinct orders. The previous placeholder row for order 20 becomes one matched row.
2. Order 10 has two payments. What happens if a report joins both payments to both lines before summing? **Answer:** It sees four combinations for order 10 and reports 2400 cents of merchandise. Sum lines and payments independently per order, then join those results.
3. Can a valid foreign key prove a checkout completed? **Answer:** It proves a parent exists for a line. Completion requires an explicit state and a successful transaction implementing the checkout rules.

## Sources and validation

SQLite documents per-connection enforcement and the timing of foreign-key configuration in [Foreign Key Support](https://sqlite.org/foreignkeys.html). Writer concurrency and transaction boundaries are described in [Transaction](https://sqlite.org/lang_transaction.html). Consulted 2026-12-15 for the SQLite 3.50.4 lab.

The [validation record](../labs/chapter-051/VALIDATION.txt) covers local execution and its limits. Independent technical review and publication approval are pending.
