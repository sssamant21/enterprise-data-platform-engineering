# Chapter 093 — Object layout and retrieval indexes

An archive receives one million records each day. Finance reads an entire day at close. Support usually asks for one record by tenant and code. A single daily object makes the first request simple. Without a way to locate individual records, the second request can require reading the entire day.

## Learning objectives

- Choose object boundaries using the workload’s lookup and scan patterns.
- Map a logical identifier to a release, object key and byte range.
- Verify a retrieved record even when the index points to valid but incorrect bytes.
- Rebuild an index after compaction while preserving reads against an older release.

Allow 45 minutes. Review the encoding examples in [Chapter 092](092-json-bson-parquet-and-table-formats.md). The exercise uses Python 3.13.15 and the standard library. It runs entirely in memory.

## Start with the request

The **layout** determines which records occupy the same object and their order within it. A **retrieval index** maps the identity supplied by the caller to the physical location of a record or a smaller region to search. The **release manifest** identifies the approved set of objects and the matching index version. Each answers a different question.

Suppose support knows the tenant and account code but cannot supply a posting date. A key beginning with the date helps finance enumerate a day. It leaves support searching across dates unless another structure maps the account to its location. If the account appears in several snapshots, decide whether the request means the latest approved state, an earlier release or every occurrence. An index that silently chooses one occurrence can return an accurate record for the wrong question.

| Workload | Candidate layout | Retrieval method | Main trade-off |
|---|---|---|---|
| Fetch one immutable document by known ID | One object per document | Derive the key directly | Many writes and requests during bulk scans |
| Read a full day of postings | Day partitions with bounded parts | Read the approved manifest | A single record can require a large transfer |
| Frequent point reads and occasional scans | Sorted records packed into immutable objects | Exact index with offsets and lengths | Index storage and rebuilds |
| Filter and aggregate selected columns | Partitioned Parquet files | File statistics and row groups | A point lookup can require decoding a group |

For known keys, a direct GET avoids enumeration. For inventory work, S3 ListObjectsV2 supports prefix filtering and pagination. Follow the returned continuation token while the result is truncated. A listing cannot search arbitrary fields inside a document or identify the approved release by itself.

### Estimate the difference before building an index

Assume one million records of exactly 1 KiB each. Pack 10,000 records per object. A daily scan reads 100 objects totaling 1,000,000 KiB. A single lookup that knows the object but lacks an offset reads 10,000 KiB for 1 KiB of useful content. Its **read amplification**, transferred bytes divided by useful bytes, is 10,000.

A successful range read of exactly one record reduces payload amplification to one. That calculation excludes index traffic, headers and retries. At an assumed 80 bytes per index entry, the index occupies 80 million bytes before storage overhead. Downloading that entire index for every lookup would transfer more than reading one packed object. Keep the index in a keyed service, cache bounded partitions or use a sparse directory.

A sparse directory might store the first code and offset of every 100 records in sorted order. Find the greatest indexed code less than or equal to the requested code, then search that block. A million records require 10,000 such entries. At equal entry size that is 800,000 bytes. The reader may inspect up to 100 records per lookup. Preserve the final block boundary and check the returned identifier even when the directory offers a plausible match.

## Build the address from encoded bytes

Our fixture contains one record per release, tenant and code. We serialize a compact JSON array per line using UTF-8 and one LF terminator. The index records the byte position before appending the encoded line, its length including the terminator and its SHA-256 digest. A production locator should also bind the exact object version whenever the key can be overwritten.

```text
Trusted release and authorized tenant + requested code
                        |
                 retrieval index
                        |
             object key, offset, length, digest
                        |
                 bounded range read
                        |
          verify bytes → decode → verify identity
```

The first line in tenant A’s object contains the word café. Its accented character takes two bytes in UTF-8. The line has 18 characters including LF and occupies 19 bytes. Counting characters would put the next read one byte too early.

| Release | Tenant | Code | Key | Start | Length | HTTP Range |
|---|---|---|---|---:|---:|---|
| r1 | A | 01 | r1/A/part-000.jsonl | 0 | 19 | bytes=0-18 |
| r1 | A | 02 | r1/A/part-000.jsonl | 19 | 18 | bytes=19-36 |
| r1 | B | 02 | r1/B/part-000.jsonl | 0 | 18 | bytes=0-17 |

HTTP byte positions start at zero and include the final position. For start 19 and length 18, request through 19 + 18 − 1 = 36. Python slicing excludes the end, so use `body[19:37]`. On a live range path check the partial response status, Content-Range, returned length and object version before decoding. Reject unexpected full responses or truncated payloads.

S3 GetObject accepts a single range per request. For several nearby records in the same authorized object version, compare the cost of multiple requests with a combined range. Two 1 KiB records separated by 2 KiB require 4 KiB if fetched together. Coalescing trades 2 KiB of extra transfer for one fewer request. Keep intervening bytes inside the trusted reader and return only authorized records.

### Match the locator to the encoding

These offsets refer to the exact bytes stored. Reformatting JSON, changing line endings or compressing the entire stream changes the address space. A normal gzip stream cannot generally be decoded from an arbitrary compressed byte position without additional state. Use independently decodable blocks with an index or accept a full sequential read. For Parquet, point to a file and row group and use a format-aware reader for column chunks and pages. A logical row may span multiple column chunks.

## Hands-on lab — test the locator

Run the [offline exercise](../labs/chapter-093/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-093/lab.py
```

Expect the three ranges shown in the table, the notes café, blue and gold in that order, and eight passing tests. The exercise assumes trusted synthetic tenant and release values. It reads slices of in-memory byte strings and makes no network requests.

1. Follow the byte-count test. The second locator starts at the encoded length of the first record. It includes the LF terminator.
2. Follow the wrong-record test. The locator for A 02 is replaced with the complete locator for A 01. Its digest still matches the fetched bytes. The identity check rejects the result.
3. Examine the damage test. Replacing blue with plum preserves length. The digest changes. A new release built from the original trusted rows restores the expected value.
4. Add a record that sorts before the existing tenant A rows. From the lab directory run the following command.

```sh
cd labs/chapter-093
python -B -c "import lab as m; o,i=m.pack('r2',m.ROWS+[('A','00','new')]); print(i['r2','A','02'].start)"
```

The new start for A 02 is 36. The inserted record occupies 17 bytes. The original record still says blue, yet its old offset of 19 is unusable in r2. This is why compaction must produce a matching index generation. Return with `cd ../..`. All objects and indexes disappear when the process exits.

## Publish and recover as one release

The archive owner supplies an independent inventory of expected logical keys and counts. The indexing job builds immutable objects and locators under a fresh release identifier. Reconcile the key sets in both directions and reject duplicates. Verify that each locator lies within its object, that ranges do not overlap unexpectedly and that test reads reproduce known source records. For high-assurance releases, read back every record and budget for that traffic.

Publish one manifest referencing the validated data and index. Readers resolve the release once and keep it for the entire request. Keep prior generations available for in-flight work and approved historical reads. If validation fails, leave the current release unchanged. After a faulty cutover, redirect new reads to a previously verified generation only if its freshness and access rules still permit use.

A missing index entry has several possible causes. The record may genuinely be absent, the wrong generation may be cached or the index may be incomplete. Distinguish a healthy negative lookup from an unavailable index. Avoid launching a full archive scan for each failed request. Rate-limit a separately authorized recovery path and rebuild from the pinned manifest.

## Production controls and troubleshooting

Derive tenant scope from authenticated authorization context. Keep object keys and offsets internal. Validate that the selected key belongs to the permitted release and tenant before issuing a read. A range request is a transfer optimization. A caller with unrestricted object access could read the entire object. Separate sensitive populations at the storage boundary and restrict access to the index itself. Record reason codes, latency and byte counts without logging client identifiers or retrieved values.

| Symptom | Check | Response |
|---|---|---|
| First records work, later records drift | Encoding, terminators and offsets after non-ASCII text | Rebuild from final encoded bytes |
| Correct digest, wrong client | Composite key and decoded identity | Hold the generation and reconcile locator assignments |
| Reads fail just after compaction | Object version and cached index generation | Pin both from one manifest and refresh stale caches |
| Tail latency rises for one tenant | Request distribution and hot index partitions | Split oversized partitions and test representative traffic |

Track index hit rate, useful and transferred bytes, p95 lookup latency, stale-generation failures and rebuild duration. Include index storage and requests in the cost of each successful lookup. If most traffic reads entire days, a manifest and parallel scans may be cheaper to operate.

## Exercises and worked answers

1. **What is the last HTTP byte for a 512-byte record starting at 4,096?** 4,607. The exclusive Python end is 4,608.
2. **Can a digest alone detect an index pointing to another valid record?** Only if the expected digest remains independently bound to the requested identity. The lab checks the decoded identity as well.
3. **Can an old index serve a rewritten object if its record count is unchanged?** Equal counts say nothing about offsets. Validate a new generation against the exact stored representation.

## Sources and validation

Consulted 2026-12-25. See Amazon S3 [GetObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html) and [ListObjectsV2](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html), [RFC 9110 byte ranges](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.1.2), [Parquet file layout](https://parquet.apache.org/docs/file-format/) and [S3 access controls](https://docs.aws.amazon.com/AmazonS3/latest/userguide/security-best-practices.html).

The [validation record](../labs/chapter-093/VALIDATION.txt) covers local byte addressing and recovery. Live range requests, access enforcement, concurrent publication, compressed-file retrieval and independent review remain unverified. Publication approval is pending. Chapter 094 examines storage tiers and lifecycle policies.
