# Chapter 091 — Object storage fundamentals

Finance has approved the regional totals from [Chapter 090](090-snowflake-analytical-integration-lab.md). A publisher exports two CSV files. East arrives first. A downstream reader lists the available files, finds East and reports half the balance. The storage service returned an accurate listing. The reader had no way to tell whether the delivery was complete.

## Learning objectives

- Explain how a bucket, key and optional version identifier locate an object.
- Distinguish successful storage of one object from publication of a complete dataset.
- Design a retryable handoff using immutable keys, a manifest and independent controls.
- Estimate request volume and diagnose partial releases.

Allow 45 minutes. Review the snapshot and reconciliation concepts in Chapter 090. The hands-on exercise needs Python 3.13.15 and the standard library. No cloud account is required.

## What the storage service knows

An **object** consists of a byte sequence and associated metadata. A **bucket** contains objects. A **key** is the exact name of an object within its bucket. In an Amazon S3 general purpose bucket, the slashes in `finance/r1/east.csv` belong to the key. A client can display a folder tree by grouping keys with common prefixes. The service has no folder transaction that commits every object under that prefix together.

With versioning enabled, a write to an existing key can create another version. To reproduce the exact bytes of an earlier report, retain the bucket, key and version identifier or use immutable release keys with enforced write restrictions. Versioning supports recovery from certain mistakes. It does not establish which version finance approved.

| Operation | What the caller learns or changes | What remains unknown |
|---|---|---|
| PUT | Stores one object at a key | Whether all other parts arrived |
| HEAD | Retrieves metadata such as content length without the body | Whether the records reconcile |
| GET | Retrieves an object or requested byte range | Whether its source was complete |
| LIST | Enumerates matching keys, potentially across pages | Which keys the producer intended to publish |

S3 provides strong consistency for successful object writes and subsequent reads and listings. A reader of a single key sees an atomic update. Two independent writes still have an interval between them. Waiting an extra minute before listing can make the incident less frequent while leaving the failure possible.

Object storage fits immutable exports, large analytical files and independently retrievable artifacts. A relational database is often a better home for frequent small updates requiring transactions across records. A shared filesystem may be appropriate when software depends on filesystem operations such as directory traversal and locking. Choose according to the operations clients require.

## Give readers a publication rule

A **manifest** is a small object describing one release. In this exercise the reader already knows the release identifier. It fetches the manifest first, then retrieves exactly the objects named by the contract.

```text
Approved snapshot
    ├── r1/east.csv ──┐
    └── r1/west.csv ──┴── verify writes → create r1/manifest.json
                                                   |
Reader ← reconcile totals ← verify both parts ← read manifest
```

1. Reserve a unique release identifier and freeze the source cutoff. Assign one publisher to that release.
2. Write each part under its release key. Compute the byte count and a SHA-256 digest over the exact stored representation. For compressed exports, agree whether validation applies before or after decompression.
3. Confirm every write. If an acknowledgement is lost, inspect the existing object before retrying. Accept a byte-identical retry. Stop on conflicting contents.
4. Create the manifest last. A production release should also identify the schema, source cutoff, responsible producer and independent control totals. Grant readers access only through the approved delivery path.
5. The reader checks the manifest structure, validates every required part and reconciles the records before exposing results. If a required object is unavailable, retain the previous approved release within its freshness allowance.

For S3, a conditional write with `If-None-Match: *` checks whether a current object already exists. This closes the race between a separate existence check and an unconditional write. In a versioned bucket this condition concerns the current version. Restrict overwrites and removals separately. If two publishers race and leave incompatible parts, abandon that release identifier and rebuild under a fresh one after investigation.

A digest detects disagreement with a trusted manifest. A writer able to replace both the files and the manifest could publish a consistent but unauthorized release. Separate permissions for staging, approval and consumption. Treat the S3 ETag as an opaque validator for conditional requests. Multipart uploads in particular can produce ETags that differ from a whole-object MD5 digest.

### Decide how readers discover a release

A workflow can pass the immutable manifest key directly to each downstream job. This makes reruns reproducible. An interactive dashboard might instead fetch a small current-release pointer. Update that pointer only after approval, using a conditional write against its previous ETag to detect conflicting publishers. Readers should resolve the pointer once per report and keep the selected release throughout the read.

For large analytical datasets with concurrent writers, evolving schemas or long snapshot histories, evaluate a table format with a catalog and defined commit protocol. A hand-built two-file manifest is manageable here because the inventory and reader contract are small.

## Worked example — four invoice lines

Each record contains an identifier and signed USD cents. Each file uses ASCII characters, a comma separator, LF line endings and no header. The trailing newline is part of each object.

| Key | Records | Bytes | Net cents |
|---|---|---:|---:|
| r1/east.csv | A,2000 and C,300 | 13 | 2,300 |
| r1/west.csv | B,2500 and D,-200 | 14 | 2,300 |
| Combined payload | Four records | 27 | 4,600 |

The manifest contains an entry for each region with its length and digest. Replacing 300 with 301 leaves the byte count unchanged. Digest validation catches this change if the manifest remains unchanged. If the source omits line C before the writer calculates its digest, the object will pass byte verification. An independent control of 2,300 cents for East catches the missing record.

## Hands-on lab — interrupt publication

Run the [offline exercise](../labs/chapter-091/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-091/lab.py
```

Expect the following output and eight passing tests.

```text
['r1/east.csv', 'r1/manifest.json', 'r1/west.csv']
{'east': 2300, 'west': 2300}
```

The displayed keys are sorted alphabetically. Inspect the publisher to confirm that the manifest is written last. The store uses a Python dictionary and byte comparisons. It models a single process without network or service behavior.

- The interruption test stops after uploading both parts of r2. The reader cannot consume r2 until a retry creates its manifest. Release r1 remains readable.
- The reordered retry test serializes manifest entries in a deterministic order. The same delivery still occupies three keys.
- The missing-part and equal-length-change tests deliberately alter the in-memory fixture. Neither read returns a partial report.
- The unlisted-object test adds a notes file. The reader ignores it because the manifest defines the inventory.

Now demonstrate the limit of byte verification. Run this command from the lab directory to publish a new fixture with a missing invoice line.

```sh
cd labs/chapter-091
python -B -c "import lab as m; s=m.Store(); m.publish(s,'r2',m.PARTS | {'east':b'A,2000\n'}); print(m.totals(m.read(s,'r2')))"
```

The result is East 2,000 and West 2,300. Both byte checks succeed. The model deliberately leaves financial approval to the caller. A production reader must hold this release because it falls 300 cents short of the source control.

Return with `cd ../..`. The fixture disappears when Python exits. No bucket, local dataset or credentials are created.

## Operate the handoff

The export owner supplies the expected inventory and controls. The platform team manages private bucket access, encryption, logging and retention. The consuming service owns the decision to display or withhold a report. Use least-privilege roles and keep personal information out of keys, metadata and logs. A prefix becomes an authorization boundary only when the access policy enforces it.

Measure release age, incomplete releases, transfer failures, integrity mismatches and requests per accepted release. For 1,000 releases a day with two parts and one manifest, a single successful write and read of each object requires 3,000 PUTs and 3,000 GETs. With 100 parts per release those counts grow to 101,000 each. This excludes retries, multipart operations, pointer reads and metadata checks. Smaller objects increase request volume. Larger objects may increase unnecessary transfer and retry work. Use measured access patterns and the applicable storage, retrieval and transfer rates.

| Symptom | First check | Recovery |
|---|---|---|
| Parts exist but no manifest appears | Publisher progress and source cutoff | Retry identical parts and finish only after all checks pass |
| Manifest exists but a part is unavailable | Exact key, version, permissions and retention | Hold the release and recover the verified version or rebuild |
| Length matches but digest differs | Encoding, newline conversion and compression boundary | Compare stored bytes against the producer’s original representation |
| A retry encounters different bytes | Release ownership and source changes | Preserve evidence and issue a new release identifier |
| A reader sees stale results | Pointer version, application cache and selected release | Verify approval and refresh the pointer lookup under controlled conditions |

Retain incomplete releases long enough for diagnosis. Inventory unreferenced objects and check active readers, holds and recovery requirements before applying an approved lifecycle policy. A missing current pointer alone is insufficient evidence that historical objects are disposable.

## Exercises and worked answers

1. **Would strong consistency prevent a reader from seeing only East?** No. A listing between the two writes can correctly contain just East. Require the manifest.
2. **Can two equal-sized files be assumed identical?** No. One changed digit preserves length. Verify the digest against trusted metadata.
3. **How many GETs does a reader need for an uncached release with six parts and a separate current pointer?** Eight, comprising one pointer, one manifest and six parts, assuming one request per object and no retries.

## Sources and validation

Amazon S3 documentation consulted 2026-12-25 for general purpose buckets. See [consistency and atomicity](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html), [object keys](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-keys.html), [conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html), [upload integrity](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html), [versioning](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html) and [security practices](https://docs.aws.amazon.com/AmazonS3/latest/userguide/security-best-practices.html).

The [validation record](../labs/chapter-091/VALIDATION.txt) covers the local publication model. Live S3 requests, concurrent writers, access policies, billing and independent technical review remain unverified. Publication approval is pending. Chapter 092 examines JSON, BSON, Parquet and table formats.
