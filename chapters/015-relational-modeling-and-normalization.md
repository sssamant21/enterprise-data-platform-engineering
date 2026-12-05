# Chapter 015 — Relational modeling and normalization

A buyer orders two cartons at $4.50 each and adds a third carton of the same product at a negotiated $4.00. The catalog lists the carton at $5.00. Tomorrow the list price becomes $6.00. Which number on yesterday's order should change?

**Preparation.** Read [Chapter 014](014-entities-identifiers-and-master-data.md). Allow 35 minutes with basic SQL. You will identify a row's grain and candidate keys, use functional dependencies to separate facts, and check that a join reconstructs the order without rewriting its commercial history.

## Start with the facts that can change independently

Imagine one flat table with order ID, line number, buyer ID, current buyer name, SKU, current list price, quantity and agreed unit price. The grain is one accepted order line. Assume a single currency, a single current list price per SKU, one buyer per order and a line number unique within its order. A SKU may occur twice on one order. These rules come from the business. Finding no duplicates in today's sample cannot establish a key.

A **functional dependency** X → Y means that in every valid state, rows agreeing on X must agree on Y. A **candidate key** minimally determines an entire row. Choose one candidate as the primary key and enforce other candidate keys when the business supplies them. In this example the pair (order ID, line number) identifies a line. The pair (order ID, SKU) fails as soon as the buyer negotiates a different price for the extra carton.

| Determinant | Facts determined | Relation that maintains them |
|---|---|---|
| Buyer ID | Current buyer name | Buyer |
| SKU | Current list price in cents | Product |
| Order ID | Buyer ID for this order | Orders |
| Order ID and line number | SKU, quantity and agreed price in cents | Line |

Putting the current buyer name on each line creates an update anomaly. A rename requires changing every occurrence and a partial update leaves conflicting names. A flat order-line table also gives no natural place to register a new product until someone orders it. Removing the only line for a product could erase the only record of its price. Each anomaly follows from storing a fact at a finer grain than the decision that owns it.

## Derive the decomposition

**First normal form** gives each attribute a single value from its declared domain. Here a line carries one SKU and one quantity. A comma-separated list of products would hide line identity and make it difficult to associate each price with its quantity.

**Second normal form** additionally requires every non-prime attribute to depend on each whole candidate key. A prime attribute belongs to at least one candidate key. In the flat table, buyer ID depends on order ID alone, a proper subset of the composite line key. Move the order header to its own relation. Adding a surrogate line ID by itself leaves the business dependency and its anomaly in place.

**Third normal form** requires that for every nontrivial functional dependency X → A, X is a superkey or A is prime. A superkey contains enough attributes to identify a row. In the header, order ID determines buyer ID and buyer ID determines current buyer name. Repeating the name in each header leaves buyer ID determining a non-prime attribute without identifying a header. Store the name with Buyer. Apply the same reasoning to the product's current list price. **Boyce–Codd normal form** requires every determinant of a nontrivial dependency to be a superkey. Under the stated dependencies the four resulting relations satisfy that stronger condition.

The split is useful only if you can reconstruct the intended facts. Each line references one existing order and one existing product, and each order references one existing buyer. Required foreign keys and unique parent keys make those joins many-to-one. Joining a valid line to its parents therefore yields exactly one row. The listed dependencies are also enforceable within individual relations. A business rule involving several rows, such as a limit on total open order value, still needs its own concurrency and enforcement design.

## Separate current facts from transaction history

In the fixture, order O1 contains line 1 with two cartons at 450 cents each and line 2 with one carton at 400 cents. The accepted total is 2 × 450 + 1 × 400 = **1,300 cents**. Pricing those quantities from today's catalog yields 1,500 cents and tomorrow's catalog yields 1,800 cents. Both are valid catalog valuations. Neither recovers what the buyer agreed to pay.

Store the agreed price on the line because the agreement occurred at that grain. Conversely, the lab intentionally displays the buyer’s *current* name through a join. An invoice that must preserve the name as issued needs a separate issued-name fact or a reference to an immutable buyer revision. Decide the temporal meaning of each field before removing apparent duplication.

## Choose a write model and a read path

Let the catalog owner update the Product row, the buyer steward maintain Buyer, and the order service commit the header and lines together. Give reporting readers a view with an explicit grain and only the fields they need. In SQLite the lab enables foreign-key enforcement on its connection before starting a transaction. Check the behavior on every production connection and for bulk-loading tools. See [SQLite foreign-key documentation](https://www.sqlite.org/foreignkeys.html), consulted December 5, 2026.

Normalization reduces inconsistent updates. Its performance trade-off depends on the workload. Measure a representative detail query and inspect its plan, indexes, cardinality and peak concurrency. Primary keys support lookups into the parents. An index on a child reference can help queries that start at a parent or check affected children, at the cost of storage and maintenance on writes. For repeated large reports, a materialized projection may pay for its refresh. Document its cut-off and rebuild procedure; keep write authority with the source relations.

| Symptom | Diagnostic check | Production response |
|---|---|---|
| Joined revenue doubles | Compare line keys and row counts before and after each join. | Fix a nonunique join or missing key component. Distinct monetary amounts can belong to separate legitimate lines. |
| Historical totals move with catalog edits | Trace the aggregation to agreed versus current price. | Read the accepted transaction fact and reconcile affected publications. |
| Imported lines disappear from detail | Inspect rejected parents and unmatched references at the load boundary. | Stage and reconcile parent identities, then publish the batch atomically. |

During migration from a flat source, group by each proposed determinant and inspect groups with conflicting dependent values. Ask the responsible owner which differences reflect errors and which reveal a missing dimension such as currency or effective date. Load an isolated candidate schema and reconcile keys, per-order totals and orphan counts before switching readers. Compare distributions as well as grand totals. Offset errors in two orders can preserve the overall amount.

## Lab and worked questions

Run the [normalized orders lab](../labs/chapter-015/README.md). Predict which columns in the detail view change after a catalog update. The [execution record](../labs/chapter-015/VALIDATION.txt) documents the six checks and their scope. For another overview of the normal forms, see [IBM’s database normalization guide](https://www.ibm.com/think/topics/database-normalization), consulted December 5, 2026.

1. **Could SKU determine agreed price if every line in a sample has the catalog price?** No such rule was agreed. Two lines for the same SKU in the fixture have different prices. Validate the dependency with its owner.
2. **What changes if each SKU has separate list prices per currency?** SKU alone no longer determines the price. Model the pricing key with currency, and include the currency of the agreed amount in the transaction contract.
3. **An analyst joins orders to both lines and payments. An order has two lines and three payments. How many rows result?** Six when both children join only through order ID. Aggregate each child to order grain before combining order-level measures.
