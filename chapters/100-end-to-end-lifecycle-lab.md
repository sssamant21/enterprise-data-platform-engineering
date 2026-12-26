# Chapter 100 — End-to-end lifecycle lab

A reporting job writes a corrected archive file and then stops before recording the release. An analyst needs the original balance, support needs the corrected amount for one invoice, and the records owner has placed the original release on hold. Which readers can you serve now? What has to happen before the correction becomes visible?

This lab follows one dataset from extraction through publication, retrieval, correction, restoration and a read-only disposition review. It combines the release history from [Chapter 098](098-historical-corrections-and-object-versions.md) with the preservation rules from [Chapter 099](099-archive-verification-legal-holds-and-deletion.md).

## Learning objectives

- Build a tenant-scoped archive with deterministic bytes, a retrieval index and a release receipt.
- Locate the commit boundary between a staged file and an approved report.
- Recover after an interrupted publication and verify both original and corrected results.
- Detect a balanced but incorrect export and a misdirected lookup.
- Rehearse disposition without removing any archived record.

Allow 60 minutes. You need Python 3.13.15 with SQLite 3.50.4, basic SQL and a writable temporary directory. The exercise uses only the standard library and synthetic data. Run it from a checkout of the manuscript. No cloud account or database server is required.

## Define the acceptance contract

A release is a complete snapshot of tenant A’s invoice lines. Each line has a textual code and a signed amount in USD cents. Codes are unique within the tenant and release. Tenant B also has a line called 01. Its presence lets us check whether extraction accidentally crosses the tenant boundary.

| Source record | Release 1 | Release 2 | Required treatment |
|---|---:|---:|---|
| A, 01 | 2,000 | 2,300 | Apply the approved correction |
| A, 02 | 2,500 | 2,500 | Preserve the unchanged line |
| B, 01 | 900 | 900 | Exclude from tenant A’s archive |
| Tenant A total | 4,500 | 4,800 | Preserve both results |

Before starting, predict three outcomes. After an interrupted correction the current report should still return 4,500. After a successful retry, code 01 should return 2,300. At either point the historical reader should be able to recover 4,500 from release 1.

A total alone cannot establish correctness. A replacement containing 2,400 cents on each line would also sum to 4,800. The fixture supplies expected line pairs separately from the rows passed to the publisher. In production, independently controlled evidence must come from the same approved source cutoff.

## Follow the publication boundary

```text
Synthetic source → tenant filter → sorted JSON lines → candidate file
                                           |                 |
                                     byte offsets       readback
                                           |                 |
                                           |       isolated SQLite restore
                                           |                 |
                                           └── compare with controls
                                                       |
                               one catalog transaction |
                               ┌───────────────────────┴──────┐
                               │ locator rows + release receipt │
                               └──────────────────────────────┘
                                                       |
                                 pinned read → integrity check → answer
```

The file holds the payload. The catalog holds one locator per line and a release receipt containing the file digest. The receipt is the publication decision. A directory listing might reveal a candidate that failed its checks or belongs to an interrupted attempt.

The writer sorts the selected rows, encodes compact JSON and appends one LF byte per row. It records each line’s byte offset and size as it builds the file. An exclusive create prevents an ordinary retry from silently replacing the file. If a candidate already exists, the writer compares the complete bytes. Identical input can continue. A conflict stops the attempt.

Next, the writer reads the candidate back and inserts its decoded rows into an isolated SQLite table. The table enforces tenant membership and a composite primary key. The verification query sorts by code and compares every line with its expected value. Only then does the writer open the catalog publication step.

The locator inserts and the receipt insert share a SQLite transaction. An exception between them rolls back the locator inserts. The file lies outside that transaction and remains available for inspection. A reader first chooses one published revision and uses it for every subsequent lookup. The model assumes a single publisher and immutable accepted files.

## Run the complete rehearsal

From the repository root run the [lab program](../labs/chapter-100/lab.py).

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-100/lab.py
```

The first command identifies the interpreter and database library. The second creates a temporary catalog, publishes the two releases, reads both and evaluates a held version. Expect these lines followed by nine passing tests.

```text
published (1, 4500)
published (2, 4800)
original (1, 4500) current line (2, 2300)
held preserve
workspace removed True
```

Each pair contains a release number and an amount in cents. The third line includes two different questions. The historical query asks for the full original balance. The current lookup asks for just one corrected line. A reporting service should keep the selected release in the response so a user can reproduce it.

### Inspect three failure paths

Run the targeted checks from the lab directory.

```sh
cd labs/chapter-100
python -B -m unittest -v lab.Lifecycle.test_interrupt lab.Lifecycle.test_equal_total lab.Lifecycle.test_disposition
```

Expect three passing checks. These repeat cases from the full suite.

1. **Interrupted publication.** The writer finishes r2.jsonl and inserts its locators, then raises an exception before the release receipt. The test confirms the file exists, the current view still selects release 1 and an explicit request for release 2 fails. The retry reuses the verified file. Successful insertion of the same locator keys also demonstrates that the interrupted inserts rolled back.
2. **Balanced substitution.** Two 2,400-cent lines pass an aggregate comparison. The restored line pairs disagree with the control and the candidate stays unpublished. An operator must resolve the discrepancy before preparing a replacement. The harness discards its temporary attempt at test teardown.
3. **Disposition.** An active or unknown hold, a retained reference, an early review date or a current release produces `preserve`. A superseded, unreferenced release with a clear hold state at day 60 produces `review only`. The final assertion reads the original 4,500 cents again.

Return with `cd ../..`. Each test owns a disposable directory. The example closes its database connections and checks that the demonstration directory disappeared. The program never accepts a production archive path from the command line. Temporary fixture cleanup is separate from the simulated disposition decision.

### Diagnose a wrong lookup

The corruption test changes a file after publication. Its digest no longer agrees with the receipt, so the reader refuses the file. The locator test leaves the entire payload intact and redirects code 02 to the start of code 01. Both lines have the same encoded length. The file digest still passes. Checking the decoded tenant and code catches the error.

The lab reads the whole file before serving a point lookup. That simplifies verification for two lines. For a 1 GiB object and a 1 KiB record, a full read transfers 1,048,576 times the requested payload. At scale, consider authenticated manifest metadata with per-block integrity evidence and bounded range reads. Verify object identity, range boundaries and the returned business key. Measure the cost of index lookups as well as bytes transferred.

## Move the design into an enterprise platform

| Local component | Production responsibility | Additional evidence |
|---|---|---|
| Fixed source lists | Extract from a consistent source snapshot | Cutoff, source version and independent control inventory |
| Temporary JSON files | Write immutable objects under unique attempt keys | Bucket, key, version, encoding, size and verified digest |
| SQLite catalog | Serialize publication or conditionally advance a durable release pointer | Expected predecessor, unique request ID and committed receipt |
| In-memory restore | Rebuild a restricted candidate in an isolated environment | Timed restore, key reconciliation and business queries |
| Supplied hold and reference flags | Consult authoritative registers and dependency inventories | Fresh decisions, applicable scope and reviewer identity |

For Amazon S3, a conditional create can prevent overwriting an existing current object. A separate catalog transaction still needs to establish publication. Keep an interrupted object outside consumer discovery until verification succeeds. A failed candidate with incorrect bytes needs a new attempt key and an investigated source correction. The simple lab binds the path to the revision, so it deliberately stops on conflicting content.

A single-writer service is easier to reason about when publication volume is low. Multiple workers can prepare disjoint files in parallel, but one coordinator should verify complete coverage before advancing the visible release. With competing publishers, enforce the expected predecessor during commit and reconcile ambiguous acknowledgements against a durable request receipt. The local check of the highest revision alone cannot establish concurrency safety.

Restrict source reads, candidate writes, release approval and records decisions to their designated roles. Derive tenant scope from trusted authorization context. The hard-coded tenant in this fixture supplies no authentication. Protect retained historical versions and keep the release catalog recoverable independently of the worker. If a hold lookup fails, preserve the affected scope until the records owner can verify it.

## Operational handoff and troubleshooting

Record the last approved release, candidate age, rejected row counts, unresolved retries, restore duration and time since the last successful historical read. Monitor temporary capacity during a rebuild. A process that holds all rows and encoded bytes in memory needs bounded streaming and backpressure before large-volume use.

| Symptom | Evidence to inspect | Recovery |
|---|---|---|
| File exists but report is unavailable | Receipt, object identity and control results | Reconcile the interrupted attempt and retry only identical inputs |
| Current amount is correct but an earlier report fails | Pinned revision, historical payload and digest | Isolate the damaged version and recover a verified copy |
| Point lookup returns a different key | Locator generation, encoding and offsets | Rebuild the index from the accepted bytes and recheck identities |
| Repeated source revision has different contents | Upstream cutoff and correction authorization | Stop publication and issue a separately reviewed correction |
| Disposition review remains blocked | Hold state, references, current release and review date | Preserve the record and route uncertainty to the responsible owner |

An actual retirement requires separate authorization, an exact version inventory, a dry run, recovery evidence for surviving dependencies, bounded execution and independent reconciliation. The lab offers no retirement action. Its final product is an inspectable decision.

## Exercises and worked answers

1. **Why can the reader reopen the catalog after the interrupted attempt and still find a usable report?** Release 1 committed earlier. The new locator rows rolled back and no release 2 receipt exists.
2. **What would break if code 01 were converted to integer 1?** The locator identity and source comparison would lose the original spelling. Preserve textual identifiers through extraction, encoding and restore.
3. **Can a clean restore authorize removal of release 1?** No. It establishes recoverability for the tested scope. The records owner must separately resolve holds, dependencies and approval.
4. **What should an API return for an explicitly requested but unpublished revision?** Return a documented unavailable outcome. Silently substituting the latest revision would change the caller’s question.

## Sources and validation

Consulted 2026-12-26. See Python 3.13 [SQLite connection transactions](https://docs.python.org/3.13/library/sqlite3.html) and [temporary directories](https://docs.python.org/3.13/library/tempfile.html), [SQLite transaction semantics](https://www.sqlite.org/lang_transaction.html), and Amazon S3 [conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) and [Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html).

The [validation record](../labs/chapter-100/VALIDATION.txt) covers the file and database rehearsal. Live source extraction, cloud storage, concurrent publishers, provider hold enforcement and independent technical review remain unverified. Publication approval is pending. Chapter 101 turns these retrieval and failure contracts into API and data access service design.
