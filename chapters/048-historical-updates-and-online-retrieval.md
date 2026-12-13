# Chapter 048 — Historical updates and online retrieval

**Draft · 35 minutes including lab**  
Prerequisites — Compound indexes and the [archive catalog](047-operational-data-lifecycle-and-archive-catalog.md).

## Learning objectives

Express a historical lookup with two time coordinates, apply a retroactive correction while preserving an approved report, and choose an online retrieval path for frequently requested history. Verify the boundary at which a later price takes effect.

## Why the same date has two prices

A distributor billed a pump at 800 cents on day 7. On day 14, the pricing team discovers that the tariff effective on day 1 should have been 850 cents. A separate tariff of 950 cents already took effect on day 10. Finance asks what appeared on the original statement. Support asks which price should have applied on day 7. Both requests name the same tenant, product and business date.

**Effective time** describes when a fact applies to the business. **Record time** describes when the system accepted that fact. A bitemporal lookup fixes both. The lab represents effective time as an integer day and record time as an ordered publication sequence. Each publication is immutable, and each tariff remains effective until the next effective start visible at the requested cutoff. [Martin Fowler on bitemporal history](https://martinfowler.com/articles/bitemporal-history.html)

| Publication | Effective day | West price, cents | Business meaning |
|---|---:|---:|---|
| 1 | 1 | 800 | Initial tariff |
| 2 | 10 | 950 | New tariff from day 10 |
| 3 | 1 | 850 | Correction to the initial tariff |

At publication 2, day 7 resolves to 800. At publication 3, the same day resolves to 850. Day 10 still resolves to 950. Sorting all eligible rows by publication first would return 850 for day 10 and silently extend the correction beyond its intended interval.

## Store the fact and expose the lookup

Use a composite identity of tenant, product, effective start and publication sequence. Store money in integer minor units and fix the currency per tariff schedule. An online request supplies an authorized tenant, product, effective instant and record cutoff. Among rows visible at that cutoff, select the latest eligible effective start. Break ties at that start with the highest visible publication sequence. An empty result means the service lacks a published tariff for those coordinates. Zero cents is a distinct, valid price.

In a document store, one document per revision keeps each write bounded. An array of every revision inside the product makes a single read convenient for tiny schedules, but grows with correction frequency and couples historical edits to current product traffic. A materialized current-price document makes “today, as known now” inexpensive. Keep its source revision and the time of the next scheduled transition. A future-effective tariff can become current without another edit.

A compound index beginning with tenant and product narrows the search. Ordering the remaining keys by effective start and publication supports traversal from recent eligible starts. Two independent range bounds can still force the engine to examine many entries, especially for an old record cutoff. Measure examined entries for current reads and historical reprints separately. [SQLite query planner](https://sqlite.org/queryplanner.html)

## Publish a correction

1. Authenticate the editor, resolve tenant scope and require the expected schedule revision. Record the reason, source evidence and immutable correction identity.
2. Allocate a publication sequence with consistent commit visibility. Freeze the old cutoff used by signed statements. Backfilling a new row below a previously published cutoff would change the meaning of an old link.
3. In one transaction, append the corrected fact and publish its release metadata. For an edit limited to days 4 through 6, add a start on day 4 and restore the prior applicable price on day 7. Inspect existing starts inside the interval and preserve or supersede each according to the approved correction.
4. Invalidate current and historical caches that resolve through the latest publication. Include tenant, product, effective day, currency schedule and resolved record cutoff in cache keys. A request pinned to publication 2 remains reproducible.
5. Reconcile the affected interval and its immediate boundaries before notifying downstream billing. A corrected tariff can inform a credit or adjustment. The signed invoice and its adjustment history have separate business identities.

## Lab — reproduce the old statement

Run the fixture and trace the two WHERE predicates and the ORDER BY clause. Before reading the assertions, predict west's price on days 9 and 10 at publication 3. Then inspect the east lookup for the same SKU. The duplicate-position test attempts a second value at the same composite identity and checks that the first still resolves. [Runbook](../labs/chapter-048/README.md) · [Executable fixture](../labs/chapter-048/history.py)

The teaching schema assumes one SKU per query, consecutive calendar days with a single time zone, and valid open-ended price schedules. A production schedule with withdrawals needs an explicit withdrawal revision and a distinct response for unavailable periods. If an old record was assigned the wrong effective date, publishing only its replacement at a new date leaves the former start eligible. Supersede the mistaken start under the same release and test both sides of each affected boundary.

## Online serving and recovery

Assume five million tenant/product pairs, six revisions per year and three years of online history. That is 90 million revision rows. At 180 bytes per row including an estimated index allowance, storage is about 16.2 GB in decimal units before replicas, backups and allocator overhead. Use observed revision counts for high-churn products. A few repeatedly corrected schedules can dominate tail latency.

Route requests inside the online retention window to the serving index. For older cutoffs, resolve an immutable release through the catalog and return an authorized retrieval job with an estimated completion time. Expose the earliest available cutoff and distinguish pending restoration from a lookup that genuinely has no applicable price. Never substitute the latest price when an archive retrieval is pending.

| Symptom | Inspect | Recovery |
|---|---|---|
| Reprint changes after correction | Stored report cutoff, cache key and release immutability | Read at the original release and compare signed totals |
| Day 10 picks the day 1 correction | Effective-start ordering and boundary convention | Fix the resolver and reconcile adjacent dates |
| A restore returns fewer revisions | Source watermark, archive version and indexes | Rebuild from a pinned release and verify sampled historical answers |
| Support sees another tenant's price | Authenticated scope on lookup and cache entry | Deny the affected route until isolation is verified |

Pricing owns effective dates and approvals. Platform operators own durable release ordering, access controls and restore drills. Billing owns statement cutoffs. Audit edits through scoped identifiers and keep price evidence out of shared diagnostic logs. Rehearse a restore against known tuples of tenant, product, effective date, cutoff and expected amount.

## Exercises and worked answers

1. **What is day 10's price at publication 1?** 800 cents. The day 10 tariff first appears at publication 2.
2. **What happens before day 1?** No eligible start exists. The lab returns None.
3. **Which cache entry can serve a signed day 7 statement?** The entry for its authorized tenant and product, day 7 and the statement's pinned release.
4. **How would you prove that a historical correction stayed bounded?** Compare old and new answers throughout the intended interval, at adjacent effective starts and at a prior pinned record cutoff.

## Validation

Primary references were consulted on 2026-12-13. Six local SQLite tests passed. Concurrent publication, archive retrieval latency, deployment authorization and independent technical review remain pending. [Test record](../labs/chapter-048/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 049, Performance, HA and monitoring
