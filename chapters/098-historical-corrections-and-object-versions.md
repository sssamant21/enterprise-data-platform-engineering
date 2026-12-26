# Chapter 098 — Historical corrections and object versions

On day 6, finance publishes a balance of $45.00 for activity through day 5. On day 10, the source owner confirms that a day-4 line was understated by $3.00. The reporting team now needs two answers. What did the original report say? What is the corrected balance for the same period?

Both answers must remain reproducible. Saving another file is only the first step.

## Learning objectives

- Distinguish the date a fact takes effect from the date its correction becomes visible.
- Bind an approved release to exact object versions and integrity evidence.
- Handle an interrupted publication, a repeated correction and a stale writer.
- Reconstruct earlier results and verify a subsequent reversal.

Allow 45 minutes. Review the coverage checks in [Chapter 097](097-elasticsearch-historical-search-lifecycle.md). The offline exercise uses Python 3.13.15 and its standard library.

## Two clocks and three identifiers

**Effective time** determines which business period contains a fact. **Publication time** determines which approved account of that fact was available to a reader. A query over both dimensions is a simple form of bitemporal reporting. In this chapter the publication clock records approval and visibility. An internal team may have learned of the error earlier.

The lab uses integer UTC days, inclusive cutoffs and at most one publication per day. Production systems should store precise commit times and an unambiguous ordering for simultaneous releases. Keep the original ingestion and approval timestamps if an investigation needs to reconstruct the delay between discovery and publication.

| Identifier | Example | Purpose |
|---|---|---|
| Correction ticket | c1 | Recognize the same authorized business request on retry |
| Release | r2 | Identify an approved, consistent collection of facts |
| Storage version | v3 | Retrieve a particular byte representation of one object |

A ticket can require several upload attempts. A release may reference many objects, including unchanged versions from older releases. A stored candidate may never be approved. Never infer publication order by sorting storage version identifiers.

## Resolve the original and restated balances

The first snapshot contains line A for 2,000 cents effective on day 4 and line B for 2,500 cents effective on day 5. Ticket c1 proposes replacing A with 2,300 cents. Its preconditions are release r1, effective day 4 and the original amount of 2,000. The independently approved replacement total is 4,800 cents.

| Known through day | Effective through day | Release selected | Result in cents |
|---:|---:|---|---:|
| 5 | 5 | None yet | Unavailable |
| 6 | 5 | r1 | 4,500 |
| 9 | 5 | r1 | 4,500 |
| 10 | 5 | r2 | 4,800 |
| 10 | 4 | r2 | 2,300 |
| 10 | 3 | r2 | 0 |

First select the latest approved release at or before the knowledge cutoff. Then filter that release by effective day. The first and last rows illustrate an important difference. An unavailable publication cannot support a claim of zero activity. A verified release with no qualifying lines can.

This example uses replacement semantics. The day-4 line contributes 2,300 cents once in r2. A ledger that requires additive adjustments could instead preserve the 2,000-cent posting and append a 300-cent correction. Applying both the replacement and the adjustment would overstate the corrected balance by 300 cents. Decide which representation the downstream reader consumes before publishing.

## Connect the catalog to versioned storage

```text
Approved ticket + expected base
             |
      build candidate → write object versions → read back and reconcile
                                                        |
                                    commit release, head and ticket receipt
                                                        |
                         reader selects release → pins versions → verifies bytes
```

For a versioning-enabled Amazon S3 general purpose bucket, a successful new write to an existing key receives a version ID. Existing objects from before versioning was enabled can have a null version ID. Inventory those legacy objects explicitly. The service treats version IDs as opaque. A GET without a version ID normally targets the current version, which might be an unapproved candidate.

For every part, store the bucket, key, returned version ID, byte length and digest in the manifest. Record the schema version, source cutoff, transformation version, parent release, ticket and business controls with the release. Pin the manifest itself by immutable identity. When reading a historical release, request each recorded version explicitly and verify the bytes. Do not silently substitute a current version if a historical read fails.

An S3 write is atomic for an individual key. Several independent writes do not make a single atomic report. Use one publication authority. A transactional catalog can record the release, advance its current pointer conditionally and store the ticket receipt together. Alternatively, a small object-only design can publish an immutable manifest and conditionally update one pointer using If-Match with the prior ETag. Include a unique generation in the pointer and design separate receipt reconciliation because that conditional update covers only one object.

### Publish a correction safely

1. **Authorize the request.** Bind the tenant, dataset, ticket, base release, line identity, effective period, expected old value, proposed value and approval evidence. Preserve an immutable request fingerprint.
2. **Check for prior completion.** If the ticket already has a matching receipt, return its recorded release. Reject reuse with different contents. Perform this lookup before rejecting an old base, since a successful first attempt will already have advanced the head.
3. **Stage and reconcile.** Read the approved base by version, verify its digest and compare the old value. Write candidate parts, read them back and check key membership, expected amount changes and independent totals.
4. **Commit conditionally.** On the production catalog, check the expected head again at commit time. Require unique ticket identity and atomic recording of the new release and receipt. If a competing correction won, re-evaluate the intended change against the new state. A blind retry can undo someone else’s work.
5. **Propagate the decision.** Include the new release identifier in downstream refresh requests. Rebuild affected search indexes, aggregates and caches. Track acknowledgements per consumer so an interrupted refresh can resume without applying the business correction twice.

A reader pins the chosen release for the entire request. If a downstream index has not caught up, report its actual release or defer the answer. Mixing an r2 object with an r1 retrieval index can select the wrong record even when both objects pass their own integrity checks.

## Hands-on lab — interrupt and reverse a correction

Run the [local release catalog](../labs/chapter-098/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-098/lab.py
```

The first two numbers on each line are the knowledge day and effective day. Expect nine passing tests after these results.

```text
6 5 ('r1', 4500)
10 5 ('r2', 4800)
10 4 ('r2', 2300)
```

The model uses a single in-memory object key with synthetic sequential version labels. Effective dates are fixed for the two fixture lines. Only A can be corrected. These restrictions keep the decision logic visible. The model has no authentication, durable transaction or concurrent writer protection.

- **Interruption.** The first attempt writes v2 and stops before publication. The report remains on r1. A retry on day 11 writes v3 and publishes r2. A query for day 10 still returns r1.
- **Lost acknowledgement.** Repeating the completed ticket returns r2 without another upload. Reusing its ID for a changed amount raises a conflict.
- **Failed control.** A candidate that misses the required total remains outside the catalog. An older release stays readable.
- **Damaged history.** The test changes the original bytes in memory. A historical request fails its digest check while the independent r2 snapshot remains readable.

Now suppose the owner approves a second ticket on day 12 restoring the previous amount. Run this experiment from the lab directory.

```sh
cd labs/chapter-098
python -B -c "from lab import Archive,FIX,replace; a=Archive(); a.publish(FIX,10); a.publish(replace(FIX,ticket='c2',base='r2',old=2300,new=2000,control=4500),12); print([a.report(d,5) for d in (6,10,12)])"
```

Expect `[('r1', 4500), ('r2', 4800), ('r3', 4500)]`. The new publication preserves the intervening history. Even though r1 and r3 have equal totals, they represent separate decisions. Return with `cd ../..`. All state disappears when the process exits.

## Production design and troubleshooting

Full replacement snapshots are straightforward to restore. They can be expensive when corrections are sparse. S3 stores each version as a complete object. Rewriting one 8 GiB object for twelve corrections while retaining the original and all twelve replacements accounts for 104 GiB of payload. With eight independent 1 GiB parts, rewriting just one part per correction and reusing the others would retain 20 GiB under the same assumptions. Include requests, manifests, retrieval costs and any additional indexes in a real comparison.

An append-only correction log reduces rewrite volume but adds replay work. Bound recovery time with tested checkpoints. Preserve the exact order and rules required for replay. Where many writers update overlapping partitions, evaluate a transactional table format with a compatible catalog.

| Symptom | First check | Response |
|---|---|---|
| Original report now shows revised numbers | Version identifiers used by the reader | Pin the original manifest and verify each referenced version |
| Correction appears twice | Ticket receipts and downstream application keys | Reconcile the intended release and repair affected projections |
| Historical GET fails | Recorded key, version permission, storage class and retention | Hold the result and recover the exact approved representation |
| A new candidate exists with no release | Publisher outcome and current catalog head | Reconcile the ticket before retrying or classifying the upload |
| Totals agree but line values differ | Expected old values and record-level changes | Stop publication and compare with independent source evidence |

Restrict historical reads as carefully as current reads. On S3, an explicit version read requires the relevant GetObjectVersion permission. Verify current authorization before serving old data. Keep correction details in a restricted audit trail and use opaque references in ordinary monitoring. A published correction does not automatically withdraw earlier copies from downstream recipients.

Track unresolved tickets, stale-base conflicts, candidate age, historical read failures and the time until every required consumer acknowledges a release. Check all retained manifests before changing noncurrent-version lifecycle rules. A noncurrent object can still be the only copy referenced by an approved historical report.

## Exercises and worked answers

1. **Which amount should a report issued on day 8 show for activity through day 4?** Release r1 contributes 2,000 cents. The correction becomes visible on day 10.
2. **Why can r2 legitimately refer to v3?** An earlier attempt stored v2 without publishing it. Storage writes and approved releases have different lifecycles.
3. **A second editor prepared a correction against r1 while c1 was pending. Can it be published after r2?** Recheck the base, expected value and affected controls. Obtain a revised decision if the original assumptions changed.

## Sources and validation

Amazon S3 documentation consulted 2026-12-26. See [version storage and cost](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html), [version ID semantics](https://docs.aws.amazon.com/AmazonS3/latest/userguide/versioning-workflows.html), [conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html), [single-key consistency](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html), [noncurrent versions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html) and [GetObject permissions](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html).

The [validation record](../labs/chapter-098/VALIDATION.txt) covers synthetic history, retry and reversal. Live S3 behavior, durable catalog transactions, concurrency, production permissions and independent review remain unverified. Publication approval is pending. Chapter 099 examines archive verification, legal holds and deletion.
