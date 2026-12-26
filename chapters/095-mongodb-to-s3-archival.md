# Chapter 095 — MongoDB to S3 archival

An archive worker stops after writing the first two invoices for a tenant. The last invoice in that file was posted on day 29. Another invoice has the same posting day. Restarting at day 30 silently loses it. Restarting at day 29 can duplicate it. How can the operator resume and prove that the restored archive contains the right documents?

## Learning objectives

- Define an archival population using both a business cutoff and a consistent MongoDB read point.
- Resume extraction across tied timestamps without mixing source versions.
- Publish immutable parts to Amazon S3 and verify a restore against independent controls.
- Distinguish a completed archival copy from permission to retire source data.

Allow 55 minutes. Review the recovery constraints in [Chapter 094](094-storage-tiers-and-lifecycle-policies.md). The local lab uses Python 3.13.15 and temporary files. It requires no network connection, database or cloud account.

## Choose the recovery contract

The reporting team needs a historical copy of posted invoice lines for a particular tenant and time interval. A successful restore must reproduce the selected identifiers, posting days and signed USD cents. This is a **logical archive**. A database disaster-recovery plan has a broader scope, including collections outside the selection, indexes, configuration and a tested recovery point. Keep the two procedures separate.

Use an immutable archive release for each approved extraction. Preserve the source namespace, tenant scope, business interval, source read point, filter version, serialization rules and controls. The source owner defines which records belong. The archive operator owns transfer and verification. A separate reviewer accepts the restore evidence.

```text
MongoDB snapshot ──> ordered pages ──> immutable S3 parts
        |                                      |
        └── independent source controls ──> read back and compare
                                                |
                                      publish release manifest
                                                |
                                    isolated restore and approval
```

If the goal is recurring analytics, a typed Parquet derivative can reduce scan volume. Keep a recoverable document representation when applications need BSON-specific types or nested structures. A single analytical projection can discard distinctions needed to rebuild the source document.

## Freeze two different clocks

The **business interval** selects invoices by posting time. The **read point** determines which committed versions the extractor sees. A line posted on day 28 may be corrected on day 31. The two dates answer different questions. Record both so a later rerun can distinguish an original release from a restatement.

On supported MongoDB deployments, snapshot read concern outside transactions is available for supported operations starting in MongoDB 5.0. A compatible reader can pin supported reads to the same `atClusterTime` while the required snapshot history remains available. Use the server’s BSON timestamp and a driver or command interface that supports the chosen method. Check session restrictions, including the restriction on specifying this timestamp in causally consistent sessions.

A fresh snapshot per page may mix versions. If the original history becomes unavailable, stop that attempt. Resume from a separately frozen copy or create a new release with a new read point and controls. For a long export, rehearse on a restored backup or another consistent source that can outlive the export. Budget the extra storage and verify its cutoff.

### Resume by a unique tuple

In the exercise, tenant A owns records with integer UTC day numbers. The interval is [28, 30). All identifiers are strings with a consistent ordering. Sort by day and then by the unique identifier. Evaluate a compound index beginning with tenant, day and identifier against the actual query plan. In a sharded deployment verify uniqueness over the full selected scope.

The following MongoDB filter illustrates the next page after day 29 and identifier 02. Apply the same ascending sort and snapshot on every page.

```json
{
  "tenant": "A",
  "day": {"$gte": 28, "$lt": 30},
  "$or": [
    {"day": {"$gt": 29}},
    {"day": 29, "_id": {"$gt": "02"}}
  ]
}
```

The upper bound removes day 30, while the second branch admits identifier 03 on day 29. Preserve the actual BSON types when storing the continuation tuple. A string comparison against a source ObjectId would change the query. Range pagination avoids progressively larger skip counts. A cursor batch is a transport choice, and an archive part is a retry unit. They need not have the same size.

## Make interruption recoverable

Keep an attempt journal with a release ID, read point, last verified tuple, part number, object key, byte count and digest. Assign one writer to each disjoint range. A coordinator checks that the ranges cover the requested population without overlaps or gaps.

1. Encode a bounded page in a deterministic order. Use a maintained BSON codec or MongoDB Extended JSON v2 in Canonical mode when type fidelity matters. Record the codec version, compression settings and newline convention. Hash the exact bytes sent to storage.
2. Write a release-specific part with a conditional create. For S3 use `If-None-Match: *` on the supported write operation. If the response is lost, verify the existing object against the intended bytes before recording success. Treat conflicting content as an incident.
3. Record the new checkpoint only after verifying the stored part. A failure between upload and checkpoint can repeat work. A checkpoint written before upload can skip data.
4. Compare the decoded parts against trusted controls taken at the same source read point. Verify tenant, unique identity, type, interval membership and signed totals. For high assurance compare the complete key set and per-record content against independent evidence.
5. Publish the manifest after the comparisons pass. Include the exact ordered part inventory and version IDs where available. Publish a separate acceptance record after an isolated restore. Consumers should use the approved release and avoid discovering parts by listing a prefix.

MongoDB and S3 have no shared transaction in this design. Recovery depends on deterministic retries and a visible publication boundary. If a mutable source produces new bytes under a previously used part name, investigate the changed read point or encoder before retrying.

## Worked example — the last record on day 29

The synthetic source contains five records. The archive selects three.

| Tenant | Day | ID | Cents | Disposition |
|---|---:|---|---:|---|
| A | 28 | 01 | 2,000 | Part 0 |
| A | 29 | 02 | −200 | Part 0 |
| A | 29 | 03 | 300 | Part 1 |
| A | 30 | 05 | 800 | Outside interval |
| B | 28 | 04 | 900 | Outside tenant |

Part 0 contains 1,800 cents and part 1 contains 300. The expected total is 2,100 cents. Restarting with only `day > 29` yields no second part. The total would be short by 300 cents. An equal-value substitution could conceal a missing record, so the exercise compares the exact ordered tuples as well.

## Hands-on lab — interrupt, retry and restore

Run the [local exercise](../labs/chapter-095/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-095/lab.py
```

Expect these lines followed by eight passing tests.

```text
['manifest.json', 'part-0.jsonl', 'part-1.jsonl']
[('01', 28, 2000), ('02', 29, -200), ('03', 29, 300)] 2100
temporary workspace removed True
```

The fixture sorts the complete source in memory. It writes two records per part using a restricted Extended JSON representation with explicit integer wrappers. The temporary directory represents one release. Exclusive file creation models a single writer. The test harness replays the small input from the beginning and verifies matching files. It does not implement a MongoDB cursor checkpoint or S3 atomic object semantics.

- **Interruption.** The worker stops after the first part. The restore cannot start because the manifest is absent. Replaying the input verifies the first part and finishes the release.
- **Conflicting retry.** A changed amount produces different bytes at the first key. The attempt fails and the existing verified release remains readable.
- **Bad input.** The changed amount in an empty workspace produces internally consistent files. Independent controls prevent publication.
- **Damaged payload.** The test changes a disposable part after publication. The restore rejects the digest mismatch.

The remaining checks cover tied days, reordered input, duplicate identity and a mismatched snapshot label. The harness closes its temporary directories automatically. If a real local process terminates mid-write, a partial file can remain. Treat it as a failed attempt and inspect it before starting a fresh release.

## Operate the archive

Use a read-only source identity limited to the approved namespace. Keep S3 access private and restrict the writer to designated release keys. Separate approval privileges from data transfer. Verify encryption and future restore access to the required keys. Avoid sensitive identifiers in object names, progress logs and alert payloads. In a shared system, bind tenant scope to trusted authorization context.

Measure source read load, snapshot age, documents per second, compressed bytes, retries, checksum failures and time to verified restore. For example, extracting 12 million documents at 2,000 documents per second takes 6,000 seconds, or 100 minutes, before additional verification. A source with only 60 minutes of usable history is a poor fit for that plan. Measure sustained throughput under normal application traffic before increasing parallelism.

| Symptom | Check | Recovery |
|---|---|---|
| Records disappear at a page boundary | Sort fields, BSON types and tie-breaker | Rebuild the affected range at the original read point if still available |
| Snapshot history expires | Age of the oldest required read and time remaining | Start a new consistent attempt from a verified source |
| Retry finds different bytes | Read point, document order, serialization and compression | Preserve evidence and isolate the conflicting attempt |
| Restore totals match but IDs differ | Independent identity inventory and tenant boundaries | Block acceptance and reconcile individual documents |
| Historical restore misses its deadline | Storage class, key access and retrieval queue | Rehearse retrieval and revise placement for critical releases |

The exercise leaves every source record intact. Source retirement requires a separate decision with an authorized scope, dry-run inventory, hold review, successful restore evidence, bounded execution and reconciliation. Keep accepted manifests and their retrieval indexes available throughout the required recovery period.

## Exercises and worked answers

1. **Would sorting only by posting day suffice if every page contained 1,000 records?** No. Any number of equal-day records can span a page boundary. Use a unique tuple.
2. **A worker uploaded a part but lost its acknowledgement. What should change in the journal?** Nothing until the intended object and bytes are verified. Then record the exact completed range once.
3. **A late correction changes day 28 after acceptance. Should the original object be rewritten?** Preserve the accepted release. Issue a revised release or an explicitly linked correction under the reporting owner’s restatement policy.

## Sources and validation

Consulted 2026-12-26. See MongoDB [snapshot read concern](https://www.mongodb.com/docs/manual/reference/read-concern-snapshot/), [Extended JSON v2](https://www.mongodb.com/docs/manual/reference/mongodb-extended-json/) and [range pagination](https://www.mongodb.com/docs/manual/reference/method/cursor.skip/), plus Amazon S3 [conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html), [upload integrity](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html) and [security practices](https://docs.aws.amazon.com/AmazonS3/latest/userguide/security-best-practices.html).

The [validation record](../labs/chapter-095/VALIDATION.txt) covers local file publication and restore. Live MongoDB snapshot reads, driver interoperability, S3 operations, production permissions and independent review remain unverified. Publication approval is pending. Chapter 096 examines PostgreSQL transactional archival.
