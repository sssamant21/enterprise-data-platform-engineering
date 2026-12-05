# Chapter 012 — Structured, semi-structured and unstructured data

A refrigerated shipment arrives with one inspection, two temperature readings and a driver's note: “Door opened briefly during loading.” The supervisor wants the number of inspections completed, the mean sensor temperature and the reason someone opened the door. The same submission supports three questions, each requiring a different interpretation.

**Preparation.** Read [Chapter 011](011-business-domains-and-dataset-ownership.md). Allow 35 minutes including the lab. By the end you can identify where structure resides, choose the grain of a projection and preserve evidence for a later interpretation.

## Classify the content at the point of use

| Representation | What the reader can rely on | What still needs agreement |
|---|---|---|
| Structured reading table | One row per inspection and sensor, with typed attributes and an explicit key | Temperature unit, measurement instant, permitted precision and handling of missing observations |
| Semi-structured inspection envelope | Named fields and nested arrays; optional attributes may vary between producers | Required fields, allowable changes, array semantics and schema version |
| Free-text note | A particular sequence of bytes in a declared encoding, linked to its authoring context | Whether the text asserts a cause, reports an observation or repeats someone else's claim |

“Unstructured” describes how much of the *meaning* has been formalized for a given use. A text file has an encoding, a photograph has a file format, and both can have structured metadata. A SQL text column can still hold prose that needs human interpretation. Conversely, an array of JSON objects may obey a precise business schema. A filename alone tells you little about the validation or processing required.

CSV conveys record and field boundaries, including quoting rules for embedded commas and newlines. It does not confer a unit or business type on a field named temperature. JSON distinguishes strings, numbers, arrays and objects, but a valid JSON document can still express an impossible inspection. At the ingestion boundary, document encoding, delimiters or media type and the producer's convention for missing values. Then validate meaning separately. See [RFC 4180, Common Format and MIME Type for CSV Files](https://www.rfc-editor.org/rfc/rfc4180) and [RFC 8259, The JSON Data Interchange Format](https://www.rfc-editor.org/rfc/rfc8259), consulted December 4, 2026.

## Preserve one inspection while expanding its readings

Inspection I7 has a front sensor at 4 °C and a rear sensor at 6 °C. The envelope contains both readings and a versioned reference to the note. Project it into one inspection parent, two reading rows keyed by inspection and sensor, and one reference to the original note bytes. For this exercise the producer supplies one whole-degree reading per sensor per inspection. Multiple measurements per sensor would require another key component, such as a measurement sequence.

The inspection count is one. The arithmetic mean across its two sensors is 5 °C; it is neither a time-weighted temperature nor evidence that the entire shipment stayed at 5 °C. A join from inspections to readings returns two rows. Counting those rows as inspections doubles the reported throughput. An inner join also drops inspections with zero readings. Count parents for throughput, count children for sensor coverage, and decide explicitly whether the business permits an inspection with an empty reading list. In the lab an empty array means the producer reported zero readings. A missing array fails the contract because its meaning is unknown.

The note records an observation about the door. It gives neither an opening time nor a measured causal effect on the rear sensor. A later extractor might classify it as “door event.” Store that classification with the source reference, extraction method, version and review status. Preserve the note so a reviewer can challenge the label or rerun the extraction. Reserve consequential release decisions for the approved evidence and authority defined by the quality team.

## Choose where to enforce structure

A stable fleet with a single firmware version can validate at submission and write parent and child rows in one transaction. Faults surface quickly, relational constraints protect keys, and dashboards have predictable query plans. Tight coupling can delay intake during a producer upgrade. For multiple suppliers, land a permitted original envelope with its source identity and schema version, then publish validated projections independently. This allows replay at the cost of extra storage, access controls and a period when a received record has not yet become usable.

Keep large notes or images behind versioned object references when analytics reads only metadata. Verify the referenced bytes against a digest from a trusted manifest before publishing the projection. A digest detects changed bytes relative to that manifest. Authorization and provenance still determine who can supply the manifest and retrieve the object. For small notes that must commit atomically with a parent, storing them together may simplify recovery. Compare backup size, access patterns and retention requirements before introducing a separate object service.

For an illustrative cost calculation, suppose 10,000 inspections per day each carry one 2 MiB photograph. The original photos occupy about 19.5 GiB per day before replicas, versions or backups. Expanding each inspection into six rows and copying the photo into every row would multiply logical payload volume sixfold. A shared version reference avoids that amplification. Physical savings depend on the backend's compression and deduplication.

## Operate the projection

The inspection domain owns the event contract. Quality engineering owns the meaning of readings and derived labels. The pipeline team owns publication, retries and reconciliation. Stage a complete projection before exposing it. For cross-store publication, a manifest or equivalent commit marker can distinguish completed records from pending uploads. Replay by stable inspection identity and revision so a retry cannot count an inspection twice.

| Symptom | Check | Response |
|---|---|---|
| Reading count jumps while receipts stay flat | Array expansion, duplicate sensor identities and replay keys | Reconcile receipt, parent and child counts at their own grains. |
| New supplier sends numeric strings or a new unit | Compare schema versions and the field contract | Quarantine affected inputs, agree a versioned conversion and replay the original. |
| Report links to a missing or changed note | Resolve the exact object version and check its digest | Hold publication or flag the evidence unavailable; recover the verified object and retry. |

Monitor parse failures by producer and schema, incomplete evidence age, orphaned objects and the delay from receipt to validated publication. Enforce size and cardinality limits before large arrays or attachments consume worker memory. Scope raw evidence access separately from dashboard access: free text and photos may carry information absent from curated columns. Apply retention to originals, derived features and search indexes through the inventory introduced in Chapter 006.

## Lab and worked questions

Run the [inspection projection lab](../labs/chapter-012/README.md). It starts with a decoded envelope and synthetic note bytes. Predict the parent count, child count and sensor mean, then examine what happens when the note bytes change under the same reference.

1. **Why does converting the string “4” to an integer at read time need a producer contract?** The conversion resolves representation only. It cannot establish the unit, scale or whether the value is a sentinel for a missing observation.
2. **How should an inspection with no readings affect a daily mean?** It contributes to inspection throughput and missing-coverage metrics. It contributes no measured temperature. Define separately whether the required coverage permits publication of the daily statistic.
3. **A new extractor changes yesterday’s note label. Which artifact changed?** The derived assertion changed. Retain both extraction versions and the original note identity so consumers can reproduce or restate their reports.

The [execution record](../labs/chapter-012/VALIDATION.txt) describes the local checks and outstanding deployment tests.
