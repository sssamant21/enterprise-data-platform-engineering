# Chapter 047 — Operational data lifecycle and archive catalog

**Draft · 35 minutes including lab**  
Prerequisites — Object versions, checksums and [snapshot publication](046-bulk-ingestion-and-change-streams.md).

## Learning objectives

Define when an operational record becomes eligible for archiving, design a catalog that can locate and interpret a specific historical version, and verify a restore against independent controls. Estimate retrieval time before promising a deadline.

## Find the shipment that finance actually signed

Finance asks for the dispatch record used at last quarter's close. The operational database contains a correction. A search by shipment ID returns the corrected quantity, while a lookup by archive filename returns two versions. Finance needs a third fact to resolve the request: the release that its report used. Record that dependency at close, while the relationship between report and source is known.

Distinguish the business date, last amendment time, close time and archive verification time. Each answers a different operational question. A policy that selects records solely by creation date can sweep up a year-old order that reopened yesterday. Choose the retention anchor with the data owner, record it explicitly and give the rule a version. In this chapter all durations and holds are synthetic organizational policy.

## Design a recoverable catalog entry

| Catalog field | Question answered during recovery |
|---|---|
| Tenant, dataset, release ID, source watermark | Which authorized population did the report include? |
| Locator, immutable version, format and schema ID | Which bytes and reader reproduce that population? |
| Digest algorithm, digest, row count and source controls | Were the bytes intact and the business records complete? |
| Encryption key reference and access role | Which dependencies must work for retrieval? |
| Retention anchor, policy version, earliest disposition date and holds | Which controls apply to this exact version? |
| Restore evidence, timestamp and responsible owner | When did an authorized reader last reconstruct the release? |

Use one catalog row per immutable artifact version and a release manifest to group artifacts. Index tenant, dataset and release before exposing a catalog search endpoint. Store a reference to the encryption key and keep key material within the key-management system. Schema definitions, code lists and currency conventions need retention compatible with the archived bytes. Protect the catalog and its backups separately so loss of the operational database does not erase the route to recovery.

## Move from operational to archived state

1. **Select a closed population.** Capture the source watermark, eligible keys and revision numbers. If an order reopens during export, compare its revision before changing the operational routing decision.
2. **Copy under a new immutable identity.** Write a bounded release and capture the exact object version. A retry can reuse a verified identical artifact or create a new candidate. Readers continue to use the previous approved release until the new one is verified.
3. **Verify through the restore path.** Read the pinned version with the intended reader role, check its digest, decode it using the recorded schema and compare scoped IDs and business totals with the source checkpoint. A matching digest alone can certify an incomplete export if the writer omitted a row before hashing.
4. **Publish the catalog entry.** Commit the verified status and its evidence together. Route historical requests by release. Preserve an earlier signed release when a correction produces a successor.
5. **Review disposition separately.** Generate a read-only candidate list for a named tenant, dataset and cutoff. Recheck active holds, policy version and retained references at approval time. Record explicit authorization, bounded object versions, recovery evidence and expected counts before any operational disposition. Reconcile actual outcomes against that approved list.

The archive team owns object availability and retrieval capacity. The data owner controls release meaning and corrections. The records owner controls retention policy and holds. Separating those responsibilities limits the effect of a stale catalog flag. For example, S3 Object Lock supports retention and legal holds on individual versions. A hold can remain effective after a retention period ends. Verify storage-side protection before treating a catalog decision as actionable. [S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html)

## Worked restore budget

Suppose a close spans 96 objects of 256 MiB each, totaling 24 GiB. The recovery objective is four hours from authorized request to reconciled report. Assume the chosen archive tier takes three hours to make the objects readable and reserve 20 minutes for verification. That leaves 40 minutes to transfer 24,576 MiB. The required sustained throughput is **10.24 MiB/s** before retries and decoding overhead. If retrieval instead takes four hours, extra download workers alone cannot meet the objective.

Compare keeping frequently requested releases in a directly readable tier with retrieving colder versions on demand. Measure retrieval frequency, request charges, temporary storage and staff time per successful restore. For S3 Glacier Flexible Retrieval and Deep Archive, a restore creates a temporary readable copy. Record its availability and expiry so an expired copy triggers a new restore request against the original version. [Restoring an archived S3 object](https://docs.aws.amazon.com/AmazonS3/latest/userguide/restoring-objects.html)

## Lab — restore the pinned version

The fixture stores two synthetic versions of window-7. Version v1 contains shipment A with three units. Version v2 is empty. A west-tenant catalog entry points to v1, records its SHA-256 digest and expects one row. Predict the result when the newer version exists, when the pinned bytes change and when the expected count is two. Run the five tests and inspect the separate failure reasons. [Runbook](../labs/chapter-047/README.md) · [Executable fixture](../labs/chapter-047/archive.py)

The eligibility preview assumes an integer day cutoff and inclusive eligibility on day 90. An unverified archive or active hold keeps the version out of the candidate set. The fixture checks tenant scope before object lookup and uses only an in-memory object map. Authentication, authority to release a hold and enforcement by storage belong in a deployment trial.

## Troubleshooting and recovery

| Symptom | Inspect | Response |
|---|---|---|
| Historical report shows corrected quantities | Report release and resolved object version | Reopen the recorded release and reconcile by shipment ID |
| Catalog says verified but access fails | Version, restore state, key availability and reader grant | Repair the missing dependency and rerun end-to-end verification |
| Byte checks pass but one tenant has missing shipments | Source watermark, export filter and per-tenant manifest | Quarantine the release and rebuild from verified source history |
| Candidate list grows after a policy update | Policy versions, anchor semantics and hold feed freshness | Recalculate in preview and review the differences with the records owner |

Exercise recovery using a catalog backup, a clean reader environment and representative old schemas. Measure time through successful reconciliation. Restrict temporary restored files to authorized readers, audit access and apply an expiry to the temporary workspace under the approved policy.

## Exercises and worked answers

1. **What if two tenants both use window-7?** Scope the catalog lookup and object identity by authenticated tenant and verify that the version belongs to that scope.
2. **Why keep a source control independent of the digest?** The digest validates the archived bytes. Independent controls detect records lost before those bytes were formed.
3. **Can the preview select an object on day 100 with an active hold?** The fixture returns false. In deployment, check every applicable hold at approval time.
4. **Which route would support a ten-minute retrieval promise?** Use a tier and reader path whose measured retrieval, transfer and validation times jointly meet ten minutes. A tier with a multi-hour retrieval delay misses that budget.

## Validation

Managed-service references above were consulted on 2026-12-13. Five local tests passed on CPython 3.13.15. Live storage protection, catalog disaster recovery, access enforcement and independent technical review await validation. [Test record](../labs/chapter-047/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 048, Historical updates and online retrieval
