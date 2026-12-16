# Chapter 058 — Historical transactions and archival

At period close the shipping team reported 13 units. Five days later an analyst reran the report for the same dates and got 10. Operations needs the corrected figure. An auditor wants to reproduce the 13. A historical service must be able to explain both answers down to the individual shipments.

## Learning objectives

Allow 45 minutes. Review the archive boundary in [Chapter 055](055-partitioning-and-data-lifecycle.md) and the replay model in [Chapter 056](056-wal-replication-and-cdc.md). You will separate business time from recording time, reconstruct a report across storage tiers, and detect an archive overlap that could make a result ambiguous.

## Define what a correction means

A shipment has a stable identity. Each revision in this example supplies its complete quantity and effective day. When a clerk corrects eight units to six, the new revision replaces the earlier description for subsequent reports. Summing both would invent fourteen units. A ledger that posts a compensating movement of minus two has different semantics. There, summing the original eight and the adjustment gives the correct six. Document the convention before writing the query.

Two time coordinates answer different questions.

- **Effective time** determines when a shipment counts toward operations.
- **Recorded time** determines when the reporting system accepted that version as known.

For a report, record both the effective interval and the exclusive knowledge cutoff. The original close uses only revisions known before the cutoff. A restatement advances that cutoff while keeping the effective interval fixed. A database transaction snapshot can keep one execution internally consistent. To rerun the report months later, preserve the versions, the cutoff and the query rules.

## Worked example — one shipment moves across a boundary

Use integer days from a synthetic origin. Period one is [1, 31), so day 30 belongs to the first period and day 31 to the second. The archive contains the first two rows. The active store contains the last three. Every row describes a single tenant’s shipment in whole units.

| Shipment | Recorded day | Effective day | Units | Reason |
|---|---:|---:|---:|---|
| A | 10 | 9 | 8 | Initial quantity |
| B | 29 | 28 | 5 | Initial date |
| A | 33 | 9 | 6 | Quantity corrected |
| B | 34 | 31 | 5 | Date moved to next period |
| C | 35 | 30 | 4 | Late receipt |

With cutoff 31, A and B contribute 8 + 5 = **13 units**. With cutoff 36, A and C contribute 6 + 4 = **10 units**. B contributes five to period two. The bridge from the original figure is 13 − 2 − 5 + 4 = 10. Keep that bridge alongside the restatement so reviewers can distinguish a quantity correction from a timing change.

## Resolve versions before filtering the business period

Combine revisions across tiers, restrict them to the knowledge cutoff, and choose the latest surviving revision for each identity. Only then apply the effective window.

```sql
WITH ranked AS (
    SELECT shipment, effective, units,
           ROW_NUMBER() OVER (
               PARTITION BY shipment ORDER BY recorded DESC
           ) AS priority
    FROM history WHERE recorded < ?
)
SELECT shipment, units FROM ranked
WHERE priority = 1 AND effective >= ? AND effective < ?
ORDER BY shipment;
```

Bind 36, 1 and 31 in that order. If the effective filter moves inside the common table expression, the correction to B disappears before ranking. B’s obsolete day-28 row wins and the report returns 15. The same error arises if an archive router skips all active revisions because the requested business period is old.

The fixture permits one revision per shipment per recording day. Production feeds often have multiple changes at the same timestamp. Use a stable source sequence to break ties, store the precise high-water mark used for close and include tenant identity in every key and ranking partition. If a cancellation supersedes a shipment, rank its cancellation record too. Filter cancelled winners afterward to avoid resurrecting an older shipment.

## Design the archive read path

The ledger owner publishes an immutable archive generation and a manifest describing its recorded-time coverage, schema, object versions, counts and digests. The reporting service pins a generation and a compatible active-store snapshot for the request. In the lab, a read-only SQLite file holds the baseline and a temporary view combines it with the active table using UNION ALL. This retains both copies of an overlapping key so the guard can reject the report.

A production migration can briefly leave copies in both tiers. Publish a single authoritative routing manifest only after comparing revision keys and payloads against a consistent source snapshot. Readers already using the old generation need access until they finish. If verification fails, keep the prior mapping and reconcile subsequent writes before trying again. A missing interval also needs an explicit check against the source manifest. Duplicate detection alone cannot reveal an absent shipment.

Choose the representation around the questions users ask.

| Representation | Best use | Cost |
|---|---|---|
| Full revision history | Arbitrary cutoffs and detailed investigations | Ranking across many versions can scan substantial history |
| Frozen close report with its inputs | Frequent reproduction of an issued number | Each restatement needs a separately identified release |
| Periodic baseline plus later revisions | Long histories with sparse corrections | Restore requires a compatible baseline and complete revision sequence |

For 12 million shipments with 200 bytes per baseline row, a full baseline is about 2.4 GB before compression and indexes. If 1% receive one correction each month, that month adds about 24 MB of revisions. Six months of corrections add 144 MB. A baseline can substantially reduce repeated reads, but a baseline created after the requested cutoff may already contain information the original report excluded.

## Hands-on lab

Run `python labs/chapter-058/lab.py` from the repository root. The [lab](../labs/chapter-058/lab.py) uses Python 3.13.15 and SQLite 3.50.4 as tested. It needs a writable temporary directory and the Python standard library. Each test builds a closed archive file, checks its SHA-256 digest and attaches it read-only. Cleanup closes the connections before removing the temporary directory.

Expect six passing tests. Trace the cutoff from 33 to 34. The first excludes A’s day-33 correction and the second includes it. Then inspect the adjacent-period test to see B move exactly once. The overlap test introduces an identical revision in both tiers and expects the report to stop. A separate test checks that SQLite rejects an attempted archive write.

The recovery test appends bytes to a disposable copy. The digest check rejects it before attachment. Reopening the intact archive reproduces the original two rows. To demonstrate the distinction between recovery targets, change that last report’s cutoff to 36 in a disposable copy. With the archive alone, you still get A and B at their original quantities. Reconstructing the restatement also requires the active corrections.

## Operating and troubleshooting the service

- **An old report changes after a rerun.** Compare the recorded cutoff, archive generation, query version and reference data. A current product hierarchy can regroup old shipments even when every transaction is intact. Pin the historical mapping used at close.
- **The archive is unavailable.** Return an explicit incomplete-history error for affected requests. A partial total can look entirely plausible. Record the affected intervals and restore a verified generation before retrying.
- **The digest matches but the result differs.** Compare shipment identities and revision counts at the same source position. A valid digest confirms the chosen bytes against a trusted value. It cannot prove that the export included every expected row.
- **History reads interfere with checkout.** Isolate reporting capacity, limit concurrent restores and measure queue time, bytes retrieved and time to first verified result. Test the largest supported interval before promising a retrieval deadline.

Restrict archive access by tenant and purpose, protect the manifest separately from the data, and log report parameters and generation IDs without copying shipment payloads into logs. The lab hashes a small local file before opening it. In production, pin an immutable object version through verification and reading to avoid a replacement between those steps. Rehearse retrieval with the recovery role and retained decryption keys. The records owner must resolve holds and retention requirements before any disposal decision.

## Exercises and worked answers

1. **What does period one show with cutoff 35?** Six units. A has been corrected, B has moved, and C is still excluded by the strict cutoff.
2. **Can the sum alone prove the reconstruction is correct?** No. Losing one five-unit shipment and duplicating another leaves the same total. Compare identities, winning revisions and quantities.
3. **Why keep a report release ID when the dates are already stored?** The release binds the result to a query version, reference data and archive generation. Two releases can share dates and reflect different approved rules.

## Sources and validation

Consulted 2026-12-16 for SQLite 3.50.4. See SQLite’s [window functions](https://www.sqlite.org/windowfunctions.html), [compound SELECT behavior](https://www.sqlite.org/lang_select.html), [ATTACH DATABASE](https://www.sqlite.org/lang_attach.html) and [read-only URI options](https://www.sqlite.org/uri.html).

The [validation record](../labs/chapter-058/VALIDATION.txt) covers local report reconstruction and file checks. Distributed snapshot consistency, object-store controls and production restore times remain untested. Independent review and publication approval are pending.
