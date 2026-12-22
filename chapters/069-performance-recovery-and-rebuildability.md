# Chapter 069 — Performance, recovery and rebuildability

A warehouse search team can rebuild its catalog in 40 minutes during a quiet maintenance window. During a sale, the same copy finishes in 40 minutes, yet the replacement index is still behind after two hours. The copy rate was only half the capacity question. How fast can the new index absorb changes while fresh orders keep arriving?

## Learning objectives

Allow 45 minutes. Review [shard sizing](063-index-design-and-shard-sizing.md), [alias changes](066-routing-aliases-and-multi-tenancy.md) and [versioned indexing](067-mutable-records-and-versioned-indexing.md). You will estimate time to catch up, choose a recovery path, and prove that an incomplete or stale candidate cannot replace a working search projection in a local drill.

## Define readiness from a reader’s perspective

A search projection is rebuildable when the team can reproduce its required behavior from retained inputs within an agreed time. Those inputs include the authoritative records, identity and routing rules, analyzer versions, synonyms, access labels, transformations and an ordered source of changes since the baseline. An export of titles alone cannot reproduce tenant visibility or phrase matching.

Set separate objectives for three conditions.

| Condition | Measurement | Example acceptance rule |
|---|---|---|
| Normal service | End-to-end latency at a stated arrival rate | p95 below 200 ms at 300 queries/s |
| Rebuild in progress | Foreground latency, errors and source-to-search delay | p95 below 300 ms and no incomplete responses in the drill |
| Candidate ready | Reconciled source position, query behavior and elapsed time | Complete within 90 minutes with all critical queries passing |

These are synthetic engineering targets. Start the recovery clock at the agreed incident boundary. Include detection, provisioning, copying, replay, verification and client routing. Track time to restore redundancy separately. Users may regain service before a replacement replica finishes copying.

## Choose a recovery path

A healthy replica can restore availability after a node failure. It can also reproduce a bad write. A known-good snapshot provides a starting point after corruption. A rebuild from the authoritative catalog lets the team repair an incorrect mapping or transformation. Reindexing an existing projection works only when it still contains the information needed for the new representation.

Elasticsearch 8.19 snapshots capture each shard at a point between the snapshot start and end. Treating the end timestamp as a universal source checkpoint can skip changes. Start replay from a conservative, demonstrably covered position and make repeated delivery safe. Preserve a position per source partition when the input has multiple independent streams.

For Elasticsearch reindexing, prepare destination mappings, settings and shard counts before copying. The Reindex API relies on available source documents and does not transfer the original index settings automatically. If a field was never retained upstream or in the stored source, a new analyzer cannot reconstruct it. Verify a sample of source payloads before committing capacity to a full copy.

## Worked example — calculate the catch-up budget

Assume a snapshot of 24 million documents and a sustained copy rate of 10,000 documents/s. Changes accumulate from the snapshot boundary while the baseline loads. Replay begins after the copy. Each change requires one application operation, and the measured replay rate includes retries and ordinary ingestion work on the candidate.

- Baseline time is 24,000,000 ÷ 10,000 = 2,400 seconds, or 40 minutes.
- At 2,000 changes/s, the backlog reaches 4.8 million changes.
- With total replay capacity of 5,000 changes/s, the backlog drains at 3,000 changes/s after accounting for arrivals.
- Catch-up takes 4,800,000 ÷ 3,000 = 1,600 seconds, or 26 minutes 40 seconds.

Allow another ten minutes for validation and switching. The modeled total is 76 minutes 40 seconds from snapshot capture. A 90-minute incident objective leaves 13 minutes 20 seconds for earlier incident handling and any delays. If provisioning happens after snapshot capture while writes continue, add those arrivals to the backlog too.

During a sale, arrivals rise to 4,000 changes/s for both stages. The backlog doubles to 9.6 million, while surplus capacity falls to 1,000 changes/s. Catch-up now takes 160 minutes. Including copy and verification, the total reaches 210 minutes. To finish within 90 minutes from capture, only 40 minutes remain for replay. The candidate needs 9,600,000 ÷ 2,400 + 4,000 = **8,000 changes/s**. At or below the incoming rate, a positive backlog never drains under these assumptions.

Measure baseline documents/s and replay changes/s independently. An update involving analysis, routing and withdrawal checks can cost much more than inserting a clean document.

## Hands-on lab — reject a stale candidate

Run `python labs/chapter-069/lab.py` from the repository root. The [lab](../labs/chapter-069/lab.py) uses Python 3.13.15 and SQLite 3.50.4 with FTS5 as tested. It creates an in-memory source, two full-text indexes and a view called live. Closing each connection releases the fixture. All mutations are confined to these disposable databases.

The timed drill first seeds 20,000 synthetic records. It reports baseline copy time separately from verification and switching. One local run took 0.0610 seconds to copy and 0.0492 seconds to verify and switch. Seeding is outside the timer. The five subsequent tests use 100 records each. Expect five passes and a final OK. Timings vary by host.

1. **Interrupt the copy.** A deliberate exception occurs after inserting into green and before commit. Rollback leaves green empty and all 100 blue records readable. A fresh attempt succeeds.
2. **Change a source record.** After copying, the source and blue replace pump model 1 with valve kit. Green still has 100 records. The promotion check rejects it and live continues to return valve kit.
3. **Replay and verify.** Refresh the affected green row from the source. The promoted index must match valve once and pump 99 times. This checks indexed terms as well as stored titles.
4. **Check both directions.** Separate tests introduce an extra document and a missing one. Comparing source minus candidate catches omissions. Comparing candidate minus source catches unexpected records.
5. **Prove the switch.** Change a title on retired blue after promotion. The live view continues to read green.

The lab takes a SQLite write transaction around verification and the view switch. It compares all ID and title pairs, runs the FTS5 integrity check and changes the view in that transaction. A structural check alone would accept the earlier stale title. The view models read routing. The full-text probes address green directly.

## Production cutover and performance

A production source and search cluster rarely share a transaction. Record a snapshot boundary, buffer changes durably and build a new generation under a restricted publisher identity. Apply revisions and withdrawal markers through a recorded barrier. Reconcile at that same boundary, then coordinate publication so writes during the switch reach the correct generation. Keep the previous generation recoverable and reconcile intervening writes before reversing the switch.

For a large corpus, compare bounded key ranges using stable ordering and canonical field representations. Record counts, versions and digests per range and investigate mismatches by identity. Include tenant scope, withdrawn records, sort behavior and reviewed relevance queries. A successful sample provides evidence for those cases. Full coverage requires accounting for every range.

Benchmark with representative query classes, including rare broad searches and large tenants. Record offered load, completed work, errors, queue delay and p95/p99 latency. Run cold and warm trials and include sustained indexing long enough to observe merge pressure. A driver that waits for each response before issuing another request can silently reduce load as the service slows.

Increase bulk size and concurrency in measured steps. Inspect individual bulk outcomes. Elasticsearch 429 responses signal rejected work. Reduce pressure and use bounded randomized backoff for retryable items. Preserve stable request identities. When the foreground latency budget is exhausted, throttle the rebuild and recalculate whether the recovery objective remains achievable.

Reserve space for both generations, replicas, temporary merges and queued changes. At 300 GiB of primary data per generation with one replica, two full generations consume 1,200 GiB before transient work. Monitor free space per eligible node and limit access to snapshots, replay buffers and diagnostic output.

## Troubleshooting

| Symptom | Investigation and recovery |
|---|---|
| Copy completes but lag grows | Compare sustained replay capacity with arrivals by partition. Locate a hot partition or blocked revision before adding workers. |
| Equal counts but different results | Compare identities, source versions, analyzer configuration and visible terms at one cutoff. Rebuild only after identifying the discrepancy. |
| Search slows during rebuild | Correlate queue time with merge I/O, bulk size and shard fan-out. Reduce background concurrency and repeat the foreground test. |
| Rebuild exceeds retained history | Stop promotion. Capture a fresh coordinated baseline and retain enough change history for the next attempt. |

## Exercises and worked answers

1. **What if replay runs at 2,000 changes/s during ordinary traffic?** It keeps pace with arrivals and leaves the existing 4.8 million changes outstanding.
2. **A candidate has every source ID plus one obsolete item. Which check catches it?** Candidate minus source returns the extra item. Verify its withdrawal history before promotion.
3. **Why might faster copying harm recovery?** Saturating a shared disk can slow foreground queries and increase retries. Compare total time to verified service under the agreed load.

## Sources and validation

Consulted 2026-12-21 UTC. Elasticsearch 8.19 documents [snapshot consistency](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/snapshot-restore.html), [reindex prerequisites](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/docs-reindex.html) and [indexing performance](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/tune-for-indexing-speed.html). SQLite documents [FTS5 integrity checking](https://www.sqlite.org/fts5.html#the_integrity_check_command).

The [validation record](../labs/chapter-069/VALIDATION.txt) covers the local drill. Distributed replay, Elasticsearch recovery, production load and access controls remain untested. Independent technical review and publication approval are pending.
