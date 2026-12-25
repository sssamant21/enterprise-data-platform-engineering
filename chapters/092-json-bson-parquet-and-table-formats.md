# Chapter 092 — JSON, BSON, Parquet and table formats

An export preserves every byte of a delivery, yet two client identifiers become indistinguishable after import. A conversion step treated each identifier as a floating-point number. The manifest from [Chapter 091](091-object-storage-fundamentals.md) can verify the delivered bytes. To catch this error, we also need a contract for what those bytes mean.

## Learning objectives

- Choose a representation for document exchange, typed storage, analytical scans and table publication.
- Preserve identifier spelling, integer amounts and the distinction between missing, null and empty fields.
- Explain how a Parquet reader selects columns and how an Iceberg reader selects files.
- Test a conversion and recover from a competing table commit.

Allow 50 minutes. Review JSON objects and immutable releases. The core lab needs Python 3.13.15 and its standard library. An optional Parquet exercise targets PyArrow 20.0.0.

## Separate the decisions

A **logical schema** defines values and their meaning. An **encoding** represents those values as bytes. A **file layout** determines how a reader finds related values. A **table format** records which files and schema constitute a consistent table state. One pipeline can use all four layers.

| Technology | Question it answers | Useful fit | Cost to consider |
|---|---|---|---|
| JSON | How can independent clients exchange a document? | Service messages and inspectable exports | Numeric interpretation and validation across parsers |
| BSON | Which binary type does each document element carry? | MongoDB documents and type-preserving transfers | Driver dependencies and repeated field names |
| Parquet | Which file regions contain the columns I need? | Large analytical scans | Encoding work, metadata reads and file sizing |
| Apache Iceberg | Which data and delete files apply to this snapshot? | Shared analytical tables with evolving schemas and writers | Catalog availability, maintenance and reader compatibility |

For a small configuration document, JSON alone may be enough. A daily immutable extract with a single publisher may need only Parquet and a release manifest. Introduce a table format when its snapshot, evolution or coordination features justify operating the additional metadata layer.

## Follow one invoice through the pipeline

The producer sends three synthetic invoice lines. Each line has a unique textual identifier and signed USD cents. A note can be omitted, explicitly null or a string.

```json
[
  {"id":"001","cents":2000,"note":null},
  {"id":"002","cents":-200},
  {"id":"9007199254740993","cents":300,"note":""}
]
```

The business control is three lines totaling 2,100 cents. A second control checks the exact identifiers and note states. The amount alone cannot detect an identity change.

### JSON and numeric boundaries

JSON has a number syntax. Parsers can represent a number using different internal types. RFC 8259 identifies the integer interval from −(2⁵³ − 1) through 2⁵³ − 1 as interoperable across common binary64 implementations. The third identifier exceeds that interval. Represent all identifiers as strings so even a small value such as `001` retains its spelling.

The Python lab accepts signed 64-bit integer cents and rejects fractions and booleans. That choice assumes every participating amount parser can retain the agreed range. If one consumer always uses binary64, restrict the numeric range or agree on canonical decimal strings with explicit validation. Test boundary values through the actual consumer.

Duplicate JSON field names are another portability risk. A parser that retains only the last value can hide a conflicting amount. The lab examines the key-value pairs before constructing a dictionary and rejects repeated fields.

### BSON and type fidelity

BSON carries element type tags. A 32-bit integer, a 64-bit integer, a double and a Decimal128 value can express similar-looking numbers while carrying different storage and conversion semantics. MongoDB Extended JSON v2 in Canonical mode can convey type information through text. For example, the value `{"$numberLong":"-200"}` describes a signed 64-bit integer to an Extended JSON reader. An ordinary JSON reader sees an object.

The lab constructs one fixed BSON document containing only the field `cents` with value −200. Its 20 bytes comprise four bytes for document length, one byte for the int64 tag, six bytes for the null-terminated field name, eight little-endian value bytes and one final terminator. Use a maintained driver for general document handling. This fixture only checks the layout of that one field.

### Parquet and field presence

A Parquet file divides rows into row groups. Each group stores column chunks, which contain pages. A reader can consult file metadata to find the chunks for a projection. A query summing cents can avoid reading note payloads. Available statistics may also let a reader skip groups whose bounds exclude a filter. The savings depend on ordering, statistics, reader support and the requested columns.

Mapping both an omitted note and an explicit null into a single nullable column would lose information. The reporting contract therefore adds a required Boolean.

| Identifier | cents, int64 | note_present, Boolean | note, nullable string |
|---|---:|---|---|
| 001 | 2,000 | true | null |
| 002 | −200 | false | null |
| 9007199254740993 | 300 | true | empty string |

When reconstructing a document, omit the note if the flag is false. Otherwise include its value, even null. Reject a row with a false flag and a non-null value. If consumers never distinguish omission from null, documenting a single nullable column avoids carrying an unnecessary flag.

## Publish a collection of files

Imagine an Iceberg table whose current snapshot references file A. Two writers independently prepare files B and C. A directory listing can now contain all three, including work that has never committed.

```text
Catalog → table metadata → selected snapshot → manifest list
                                             → manifests → data and delete files
```

The reader follows committed metadata for one snapshot. A writer prepares new metadata and attempts to replace the current metadata reference atomically using the catalog’s commit mechanism. Once the first writer publishes A and B, the second writer’s assumption that only A is current is stale.

For an independent append, refresh the metadata, validate the operation and retry against the new base if permitted. A rewrite of overlapping data needs conflict checks and may require recomputation. Blindly replacing the table with A and C would lose B. The lab’s list of snapshots illustrates stale-base rejection only. It implements neither an Iceberg catalog nor a concurrent commit protocol.

Use stable field identities when evolving a table. Iceberg field IDs let a rename preserve identity. Dropping a column and creating another with the same name can assign a different identity. Verify that every writer and reader supports the chosen table format version and applicable delete semantics before enabling a new feature.

## Hands-on lab — verify a conversion

From the repository root run the [format exercise](../labs/chapter-092/lab.py).

```sh
python --version
python -B labs/chapter-092/lab.py
python -B -c "print(int(float(9007199254740993)))"
```

Expect the script to print the following values and pass eight tests.

```text
3 rows 2100 cents
BSON 140000001263656e74730038ffffffffffffff00
```

The separate floating-point experiment prints `9007199254740992`. This demonstrates a specific lossy conversion. Python’s default JSON integer parser preserves this particular integer when parsed directly.

1. Inspect the three presence pairs. Explicit null and omission have different flags, while an empty string retains its value.
2. Follow the duplicate-line test. The first batch repeats an identifier and fails. A fresh valid batch passes and reconciles to 2,100 cents.
3. Inspect the stale-writer test. The second publication attempt uses base zero after base one has become current. It fails without changing the published file list.
4. Compare the BSON fixture with the expected hexadecimal sequence. The first four bytes encode the length including the terminator.

### Optional Parquet round trip

In a disposable Python environment with the pinned package available, run the following commands. The installation is needed only for this extension.

```sh
python -m pip install pyarrow==20.0.0
python -B labs/chapter-092/lab.py --parquet
```

The extension writes a Parquet 2.6 file into a memory buffer. A two-row group size deliberately splits three rows into two groups. It reads the full records back, compares them with the normalized input and then projects only cents. Expect the projected values in order to be 2,000, −200 and 300. The expected success message includes the installed PyArrow version. This extension was not executed in the recorded run.

The tiny groups make the layout easy to examine. They provide no production sizing recommendation. The scripts leave no data files or remote objects. Close the disposable environment after the exercise.

## Production operation and troubleshooting

The producer owns units, identifier rules and changes to field meaning. The ingestion team validates the input contract and segregates failed batches. The table owner approves compatible schema changes and records the committed snapshot. Restrict access to raw documents and metadata, including statistics that can reveal sensitive ranges. Log batch identifiers, rule names and counts without copying document contents into alerts.

| Symptom | First check | Recovery |
|---|---|---|
| Two identifiers collapse into one | First conversion to numeric form | Replay original strings and compare exact key sets |
| Missing notes return as explicit nulls | Presence flag and reader mapping | Rebuild from retained documents if the distinction was lost |
| Totals differ by a factor of 100 | Currency, scale and cents-to-dollars conversion | Hold the candidate and rerun with the approved scale |
| Projection remains slow | File count, selected columns, row-group statistics and bytes read | Test representative file sizes and sort orders |
| A writer reports a commit conflict | Current snapshot and overlap with the proposed change | Refresh and revalidate before retrying |

Keep the last verified snapshot available while investigating a conversion failure. Do not infer that a file is disposable because it is absent from the latest snapshot. Retained history and active readers can still reference it. Measure total storage, request volume, bytes scanned, conversion compute and catalog maintenance per successful release. Columnar conversion is easier to justify for repeated selective scans than for a one-time transfer of complete documents.

## Exercises and worked answers

1. **Can a digest prove that the identifier survived conversion?** It verifies a particular byte representation. Compare logical keys across the two encodings to establish identity preservation.
2. **Why retain an integer amount when the JSON source has no width tag?** The schema establishes signed 64-bit bounds and the parser validates the range before writing the typed column.
3. **Which files should a reader use after the first writer commits and the second fails?** For the new snapshot, A and B. A reader pinned to the original snapshot continues to use A while that snapshot is available.

## Sources and validation

Consulted 2026-12-25. See [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), the [BSON specification](https://bsonspec.org/spec.html), [MongoDB Extended JSON v2](https://www.mongodb.com/docs/manual/reference/mongodb-extended-json/), [Parquet file layout](https://parquet.apache.org/docs/file-format/), the [Iceberg table specification](https://iceberg.apache.org/spec/) and [PyArrow 20.0 Parquet documentation](https://arrow.apache.org/docs/20.0/python/parquet.html).

The [validation record](../labs/chapter-092/VALIDATION.txt) covers the standard-library tests. PyArrow was unavailable. Driver interoperability, the Parquet round trip, live table commits and independent review remain unverified. Publication approval is pending. Chapter 093 examines object layout and retrieval indexes.
