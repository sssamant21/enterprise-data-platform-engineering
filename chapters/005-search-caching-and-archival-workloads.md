# Chapter 005 — Search, caching and archival workloads

A technician searches for “blue valve,” opens the current pump manual, then asks which manual accompanied last year's shipment. The equipment identifier is the same in all three requests. Each request needs a different answer: a list of matching documents, the contents of one approved revision, or the exact bytes of an earlier revision.

**Preparation.** Read [Chapter 004](004-operational-transactional-and-analytical-workloads.md). Allow 35 minutes including the Python lab. By the end you should be able to choose a read path from the question being asked, explain what happens after a correction, and design a recovery check for each representation.

## Decide what each copy promises

| Workload | Input and output | Acceptance check |
|---|---|---|
| Search | Terms and filters → ranked candidates | Known relevant manuals appear within the agreed result depth and publication delay. |
| Cache | Exact authorized key → reusable response | A repeated read returns the correct revision within the latency target. |
| Archive | Retained identity and revision → historical artifact | An authorized restore finishes by its deadline and matches the manifest for that revision. |

A search index maps terms to documents. Tokenization determines whether a term such as “P-7” is one identifier or two tokens. Start with a small set of real query shapes and expected results, including exact part numbers. A cache benefits repeated requests whose answers can safely be reused. Count hits by request class and measure the latency of misses. An archive preserves artifacts and enough context to interpret them later. Retaining bytes alone leaves a technician unable to identify the revision that shipped.

A small catalog may need only the database’s built-in search and ordinary keyed reads. Introduce a separate search service when relevance or query load justifies indexing and operating another copy. Introduce a cache when measured reuse saves enough origin work to justify memory and invalidation costs. Choose an archive tier using retrieval frequency, restore deadline and total retrieval cost alongside storage price.

## Follow a correction through all three paths

Suppose the approved text for manual pump-7 changes from “amber valve” in revision 1 to “blue valve” in revision 2. Publish revision 2 as immutable content and advance the authoritative current-revision pointer. Record the publication event durably with the state change so a failed delivery can be retried.

1. **Find the manual.** The indexer reads committed changes and replaces the searchable representation. Before refresh, a search for “blue” can legitimately return no match. A timeout from search is a distinct outcome and should be visible to callers. Measure the elapsed time from source publication to a successful probe for the new term. Track upstream delivery lag as well as the search engine’s refresh delay.
2. **Open the approved revision.** Check access and resolve the current pointer at the authority when currentness matters. Cache immutable bytes by tenant, manual, revision and representation. A hit for revision 1 can still serve an authorized historical request. Resolving the current pointer to revision 2 naturally selects a different key. If the pointer is also cached, its staleness becomes a separate contract. A time-to-live on the content key cannot repair a stale pointer.
3. **Recover what shipped.** The shipment record names revision 1 explicitly. Its archive manifest binds the manual and revision to an object version, byte count, digest and encoding. Fetch that version, verify its digest against the trusted manifest, and confirm that it opens in an appropriate reader. Prevent changes to both content and manifest through separately controlled permissions. Matching a digest detects changed bytes relative to the manifest. Establishing who approved the original document requires provenance as well.

For a safety-critical instruction, a search result can lead the technician to a manual while the document service checks the currently approved revision and its access policy before display. A superseded snippet can itself mislead readers. Limit snippets or label their revision where publication delays matter.

## Budget for misses and restores

Suppose the document service receives 200 authorized reads per second and serves 95% from cache. The origin normally receives 10 content reads per second, excluding pointer lookups. After a cold restart it could receive all 200, twenty times its usual load. Measure spare origin capacity, coalesce concurrent misses for the same revision, and bound concurrent fills. With a 50-read/s origin limit, a sustained cold interval needs queue limits and an explicit overload response.

Suppose 600 archived manuals averaging 2 MiB are requested for an audit. The payload totals 1,200 MiB. At a sustained 10 MiB/s, transfer alone takes 120 seconds. Add retrieval queue time, verification and delivery to the deadline. Some archive classes require an asynchronous restore before the first byte can be read. A quarterly drill using a representative batch gives the records owner evidence about the whole path.

## Troubleshoot by ownership

| Symptom | First observation | Owner and response |
|---|---|---|
| New revision opens by ID but cannot be found by term | Compare committed revision, index checkpoint, indexed revision and analyzer output. | Search team replays missing events or corrects analysis and rebuilds. Validate known queries before switching indexes. |
| Search finds the new revision but the viewer shows the old one | Inspect returned revision, pointer age and cache key dimensions. | Document service repairs pointer invalidation or key construction. Verify the next authorized read. |
| Archive lookup succeeds but restored bytes differ | Compare object version, byte count and digest with the independently retained manifest. | Records owner quarantines the result, retrieves a verified alternate copy and investigates the discrepancy. |

Keep authorization at both discovery and delivery. Apply tenant constraints to search and check document access before serving cached or restored bytes. A cached payload can outlive a user's grant. Limit access to restore staging and give temporary restored copies an expiry consistent with the retrieval workflow. The records owner separately defines retention and holds on the authoritative archive.

## Lab and worked questions

Run the [three-read-path lab](../labs/chapter-005/README.md). Predict the result of searching for the new color before the index is rebuilt, then compare the first and second content reads. The final operation restores the earlier revision against its expected digest.

1. **Would a 100% cache hit rate prove correctness?** A key missing the revision can serve obsolete bytes very efficiently. Sample responses against the requested identity and revision, including after publication.
2. **A search outage lasts two minutes. How should a technician with a known manual ID proceed?** If permitted, offer direct lookup through the document service with current-revision and access checks. Record search availability separately from successful direct reads.
3. **Can you rebuild a lost archive from the current index?** The index may omit formatting, previous revisions and approval metadata. Recovery requires a preserved historical source and manifest. A rebuildable index and a verified historical copy have different recovery dependencies.

## Sources and validation

Elastic documents how refresh affects [search visibility](https://www.elastic.co/docs/manage-data/data-store/near-real-time-search). Redis defines key expiry in the [EXPIRE command reference](https://redis.io/docs/latest/commands/expire/). Amazon S3 describes class-specific restore behavior in [Restoring an archived object](https://docs.aws.amazon.com/AmazonS3/latest/userguide/restoring-objects.html). These product references were consulted December 4, 2026. The local experiment uses Python dictionaries and SHA-256. See the [execution record](../labs/chapter-005/VALIDATION.txt) for tested behavior.
