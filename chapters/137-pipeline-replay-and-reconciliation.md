# Chapter 137 — Pipeline replay and reconciliation

**Draft · 55 minutes including the lab**  
[Chapter 136](136-consistency-and-split-brain-protection.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier reports that a credit appeared on the wrong dock's statement. The daily net amount matches the billing system exactly. Rerunning the pipeline could reproduce the error, double the credit or repair the statement. What evidence would distinguish those outcomes before a customer sees the result?

## Learning objectives and prerequisites

By the end you can specify a bounded replay, couple output with restart progress, detect a misallocated credit even when totals match and decide when a rebuilt result can replace the current one.

Review recovery validation and writer fencing in Chapters 134 and 136. The lab assumes basic SQL transactions and Python dictionaries.

## Three different questions

**Replay** reads a specified input history again to reconstruct an output. A **projection** is the derived view being rebuilt, such as a ledger of dock charges. A **checkpoint** records where processing should resume. **Reconciliation** compares the result with independent expectations and accounts for differences.

Ask three questions separately.

1. Did we read the intended records? Compare the observed partition positions against a trusted input manifest captured for that run.
2. Did each business event have the intended effect? Compare stable event identities and values with authoritative receipts.
3. Did that effect reach an external recipient? Check delivery acknowledgements. A correct local ledger cannot establish what an invoicing service already sent.

Suppose a worker writes a charge and crashes before recording progress. Retrying may repeat the charge. Recording progress first creates the opposite risk, where a restart skips work that never committed. Storing the projection and its checkpoint in one transaction removes this particular failure window. External calls have their own commit boundary.

## Design the replay contract

Record the source identity, partition ranges, input snapshot, schema version, transformation build, reference data version, time zone, destination and run owner. Use a start-inclusive, end-exclusive interval per partition. A single maximum offset cannot describe progress across several partitions.

The [Kafka 4.0.2 consumer API](https://kafka.apache.org/40/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html) distinguishes consumer position from committed position. The restart position identifies the next record to consume. Visible offsets can have gaps. Capture actual positions or an equivalent trusted coverage record. Subtracting two offsets does not reliably tell you how many records to expect. If the necessary history has expired, obtain a verified archive or narrow the recovery claim explicitly.

Choose whether the goal is to reproduce a historical statement or calculate a corrected one. For reproduction, pin historical rates, rounding rules and reference mappings. For correction, preserve the prior result, identify the approved rule change and explain every expected difference. Reading today's dock mapping during a historical replay can silently move charges between accounts.

### Architecture and trade-offs

| Approach | Appropriate use | Main risk and control |
|---|---|---|
| Retry against the existing projection | A small interrupted batch of immutable events | Repeated effects. Enforce event identity and compare payloads |
| Rebuild a separate projection | Rule changes or uncertain existing state | Extra storage and catch-up work. Validate before switching readers |
| Append compensating entries | Settled financial records that must remain traceable | Duplicate corrections. Give each adjustment an approved identity and original reference |

For a separate rebuild, use a dedicated reader with its own progress, a restricted staging destination and external delivery disabled. Preserve the live consumer's position. After reaching the frozen boundary, process the intervening tail up to a second agreed boundary. Fence competing writers and verify that both views refer to the same cutoff before switching readers. Keep the previous view available for a controlled return, accounting for any writes accepted since the switch.

For stateful transformations, supply an initial snapshot or enough prior history to rebuild state. Replaying Tuesday's purchases alone cannot reconstruct a rolling seven-day balance. Late events may also change already published windows. Record which windows must be recomputed and when comparisons become final.

## Worked example — the missing distinction in a daily total

One synthetic partition contains four visible deliveries in [40, 48). An independent receipt book lists three business events. Each amount is an integer number of US cents. Event IDs are unique within this source, immutable and stable across retries.

| Position | Event | Dock | Cents | Treatment |
|---:|---|---|---:|---|
| 40 | a | D1 | 900 | Record charge |
| 42 | b | D2 | 500 | Record charge |
| 43 | a | D1 | 900 | Recognize identical retry |
| 47 | c | D1 | −100 | Record credit |

Adding every delivery yields 2,200 cents. Applying each distinct event once yields **1,300 cents**, with 800 assigned to D1 and 500 to D2. Moving the credit to D2 leaves 1,300 overall but produces 900 and 400 respectively. The changed event is c. The correct next position for this bounded exercise is 48.

Use the following decision rule. A repeated ID with identical business fields has no additional effect. A repeated ID with different fields stops the batch for investigation. A genuine correction has its own identity and references the event it adjusts. If a producer supports mutable records, include an explicit version and define the valid ordering before applying this rule.

## Hands-on lab — replay into SQLite

Use Python 3.13.15 with SQLite 3.50.4 as tested. The [lab](../labs/chapter-137/lab.py) uses the standard library and private in-memory databases. Run from the repository root.

```text
python -B labs/chapter-137/lab.py
```

Expect a version line, these results, eight test dots and a final OK.

```text
next 48 events 3 cents 1300
missing, extra, changed ([], [], [])
```

1. Compare POSITIONS with EVENTS. The explicit position list represents a frozen manifest. Removing the duplicate delivery at 43 still fails coverage, even though the final business total could be right.
2. Follow replay through the event loop. The ledger primary key enforces a single row per ID. The code compares the existing dock and amount before treating a repeated event as harmless.
3. Inspect reconcile. Missing IDs are expected keys absent from the ledger. Extra IDs are the reverse difference. Changed IDs appear in both sets with unequal values. The separately specified CONTROL fixture represents receipts for the entire isolated window.
4. Follow **test_rollback**. The lab raises an exception after each of four deliveries and once after updating progress but before commit. Every interrupted attempt must leave an empty ledger and position 40. A subsequent clean replay must produce all three entries and position 48.
5. Compare **test_equal_total** with **test_retry**. A misplaced credit fails reconciliation. Three successful executions of the original window leave the same three entries.

The [Python 3.13 connection context manager](https://docs.python.org/3.13/library/sqlite3.html#how-to-use-the-connection-context-manager) commits or rolls back an open transaction. The script sets autocommit to False and closes connections separately. [SQLite transactions](https://www.sqlite.org/lang_transaction.html) cover both local tables. All fixtures disappear on exit. There are no cleanup commands.

This exercise uses one fixed window and one writer. Its constant checkpoint would be unsafe for a moving production stream. For multiple batches, condition progress updates on the expected starting position and current ownership generation. Abort if the update affects anything other than the expected partition row.

## Production runbook

- **Scope and access.** The data owner approves affected partitions, consumer visibility, reference snapshots and permitted changes. Give the replay identity read access to the approved history and write access only to staging. Keep sensitive payloads out of logs.
- **Availability and cost.** Cap concurrency, reserve throughput for live consumers and monitor source retention headroom. At 5,000 records per second with 2,000 new arrivals per second, a backlog of nine million needs 3,000 seconds to drain at constant rates. Allow additional time for validation and contention.
- **Failure handling.** Preserve the last committed position and the reason for rejection. Quarantine conflicting records in restricted storage. Do not mark a skipped range complete. Keep deduplication evidence for the longest permitted replay horizon.
- **Release.** Compare per-partition coverage, counts, signed amounts by currency and account, and record-level differences. Require approval for every intentional difference. Record old and new projection versions, comparison results and the switch time.
- **External effects.** For an authorized new delivery, commit the delivery intent with the business change. Use a stable key at the receiver. If a response is lost, check the receiver's receipt before reissuing an invoice. A rebuild alone should never trigger customer communications.

## Troubleshooting

| Symptom | Investigation |
|---|---|
| Counts match but dock totals differ | Compare credits by ID and inspect the mapping version |
| Totals match but coverage fails | Check omitted retries, visibility settings and the manifest cutoff |
| Identical input produces different outputs | Check current-time functions, unordered ties and mutable lookups |
| Progress stalls at the same record | Inspect conflicting IDs and schema changes before authorizing a new run |

## Exercises and worked answers

1. A projection contains a, c and x. The expected keys are a, b and c. Event c has a different amount. What should the report show? Missing b, extra x and changed c. Equal row counts conceal all three problems.
2. A producer retries under a new transport offset. Which identity prevents double charging? Use the stable business event ID scoped to its source. The new offset identifies a separate delivery.
3. Replay capacity falls to 2,000 records per second while arrivals stay at 2,000. How long to catch up? There is no spare capacity. Increase sustained throughput or arrange a bounded intake pause with durable buffering.

**Knowledge check.** Can two matching projections prove that the billing rule was correct? Both may share the same erroneous transformation. Compare against independently produced receipts or approved examples with known outcomes.

## References and validation

The linked Kafka 4.0.2 Java API, Python 3.13 library manual and SQLite transaction reference were consulted on 2027-01-02 UTC. [Execution evidence](../labs/chapter-137/VALIDATION.txt) covers local replay and exception rollback. Broker integration, process crashes, concurrent writers, durable restart and downstream delivery remain untested. Independent review is pending.

Next — Chapter 138, Application degraded-mode behavior.
