# Chapter 043 — Indexing and query plans

**Draft · 35 minutes including lab**  
Prerequisites — SQL predicates, nested documents and the dispatch workload in [Chapter 042](042-workload-driven-schema-design.md).

## Learning objectives

Derive a compound index from a query's filter, sort and projection. Identify which work survives an index change. Verify result equivalence before interpreting a plan or timing a rollout.

## Five rows on screen, 2,000 candidates on disk

A dispatcher asks for the first five open orders in the west tenant, sorted by due slot and then order ID. The screen needs only ID, due slot and units. In the synthetic dataset, 1,500 of the 2,000 orders belong to west and 1,200 of those are open. An index on tenant and state can find the matching range. It still leaves the engine with 1,200 candidates from which to select the earliest five.

An ordered index stores keys in a sequence the engine can navigate. A compound key compares its first component, then breaks ties with subsequent components. Fixing tenant and state by equality leaves entries within that range ordered by due slot and ID. The engine can walk the range until five qualifying entries have been found. A residual predicate on a field outside the index could require more work.

| Access path | How matching starts | How the first page is produced |
|---|---|---|
| Table scan | Inspect the table and test predicates | Keep or sort qualifying candidates by due slot and ID |
| Index on tenant, state | Seek to the matching key range | Read candidate fields and perform ordering |
| Index on tenant, state, due, ID, units | Seek to the same range | Read in requested order and return all projected fields from the index |

ID resolves ties between orders due in the same slot. Units follows ID because it supplies output data. Moving units ahead of due would group orders by quantity, breaking the required ordering across quantities. A covering index contains everything this particular query needs. Adding a description to the projection can introduce a document or table fetch again.

## Lab — observe three actual plans

Run the fixture and compare the three plan lines. It executes the identical parameterized query after each schema change. An independent Python filter and sort supplies the expected rows. Two additional tests exercise an empty tenant queue and the effect of closing the first order. [Runbook](../labs/chapter-043/README.md) · [Executable fixture](../labs/chapter-043/plans.py)

On SQLite 3.50.4, the baseline scans orders and reports a temporary B-tree for ORDER BY. The filter-only index changes the scan to a search and retains the temporary sort. With the five-column index, the planner reports a covering search and the separate sort disappears. In all three cases the exact ordered result matches the reference.

EXPLAIN QUERY PLAN describes the chosen strategy. It supplies neither observed row counts nor a production latency distribution. SQLite can change the wording between releases, so the lab prints the plan and asserts business results. Record the version alongside the plan. [SQLite EXPLAIN QUERY PLAN](https://sqlite.org/eqp.html)

## Transfer the experiment to a document database

For a collection with fields tenant, state, due, orderId and units, keep the filter, sort direction and projection identical. In MongoDB explicitly exclude the default _id projection when testing coverage by an index that omits _id. Run explain with executionStats on synthetic representative data. Record nReturned, totalKeysExamined, totalDocsExamined, sort stages and the winning index. Inspect the plan tree for the engine and server version under test. [MongoDB explain results](https://www.mongodb.com/docs/manual/reference/explain-results/)

If a trial returns five documents after examining 1,200 keys, the ratio is 240 keys per returned document. Compare that with the ordered candidate and check whether expensive fetches also fell. Report raw counts for queries returning zero rows. Repeat with a broad tenant, a small tenant and tied due times. Keep cache state, read consistency, collation and parameters comparable. An index that serves one tenant well can still consume more memory than the shared deployment can spare.

## The cost of a cheaper read

At 200 dispatch requests per second, avoiding a sort can remove substantial repeated work. At 40 order edits per second, a wider index adds up to 144,000 maintenance opportunities per peak hour when indexed fields change. Updating units can now require index maintenance even though queue membership and position stay the same. Measure write latency, bytes per index and cache pressure before deciding whether to include units. A narrower ordered index can retain the sort benefit at the price of fetching five records.

Before rollout, replay a fixed workload on a representative copy, measure read and write percentiles and compare ordered outputs. Estimate disk headroom for the build and monitor replica lag while building. Platform operators own the build and recovery window. Dispatch engineering owns query correctness and latency. Apply tenant authorization in the query path and restrict captured plan samples to approved parameters. Preserve a tested fallback query and record the signs that warrant reverting the rollout.

| Symptom | Check first | Response |
|---|---|---|
| Index search plus expensive sorting | Sort directions, equality prefix and tie-break field | Trial an index whose remaining keys supply the requested order |
| Fast results on a quiet tenant only | Candidate counts and hot-tenant traffic | Test skew before changing instance size |
| Plan changes after adding one field to the response | Coverage and document fetches | Measure fetching five documents against maintaining a wider index |
| Writes slow during rollout | Build I/O, index size and replica lag | Throttle the deployment and recheck write objectives before expanding |

## Exercises and worked answers

1. **What happens if the filter omits state?** Within one tenant the compound index groups by state before due. Reading across states may require merging ranges or sorting. Test the actual plan.
2. **Why might a scan be reasonable for an offline export?** If the export reads every field of almost every row, sequential access can avoid many separate row lookups. Benchmark with the export's projection.
3. **What proves that the new index preserves the dispatch result?** Compare exact IDs, due slots, quantities and ordering at the same snapshot, including ties, closed orders and empty queues.
4. **Does the fixture establish a p99 improvement?** It establishes result equivalence and records three local plans. A mixed-workload benchmark under representative concurrency supplies latency evidence.

## Validation

Primary references above were consulted on 2026-12-13. Three tests passed with CPython 3.13.15 and SQLite 3.50.4. MongoDB execution statistics, load testing and independent review await validation. [Test output and plans](../labs/chapter-043/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 044, Replication and read/write guarantees
