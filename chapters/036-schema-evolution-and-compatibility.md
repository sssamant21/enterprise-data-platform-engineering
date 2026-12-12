# Chapter 036 — Schema evolution and compatibility

**Draft · 35 minutes including lab**  
Prerequisites — Familiarity with JSON objects, event replay and the publication boundary in [Chapter 035](035-snowflake-change-publication-patterns.md).

## Learning objectives

Predict which writer and reader versions can coexist, test the promises of a rolling upgrade, and identify changes that preserve syntax while changing a business result.

## Two releases can disagree about twelve pumps

A distributor's shipment event contains SKU A7 and a quantity of 12 individual pumps. A new warehouse starts counting cases of 24. It sends the same integer 12. Every field passes validation, yet purchasing sees twelve pumps where the warehouse shipped 288. The missing contract is the unit of measure.

A schema describes the values a reader accepts. A production contract also specifies identity, units, null handling and the effect of applying a record. For this shipment, define units as a nonnegative count of individual pieces. Introduce case count and pieces per case as distinct fields when the producer needs them. During migration, compare the reported piece count with their product and quarantine disagreements before updating inventory.

## Read compatibility in the direction of travel

Let W1 be the set of records the old writer can produce and R2 the set the new reader accepts. Backward compatibility requires every record in W1 to belong to R2. Forward compatibility swaps the roles and tests the new writer against the old reader. Full compatibility requires both directions. A fixture that fails disproves compatibility. Passing fixtures cover only the cases exercised.

| Deployment moment | Pair to test | Failure to look for |
|---|---|---|
| Reader deploys first | Old writer, new reader | New required field absent from an old record |
| Writer deploys during mixed fleet | New writer, old reader | Old reader rejects an unfamiliar field or enum value |
| Consumer restores from archive | Every retained writer, proposed reader | A removed field or historical encoding prevents replay |
| Consumer rolls back | New records already committed, restored reader | Previous binary cannot consume the backlog |

Checking a proposed schema against its immediate predecessor covers only that pair. A transitive registry policy extends the check across prior versions in the subject. Select the direction and history that match the actual deployment and replay obligations. Inventory caches, batch exports and independent consumers alongside the primary service. [Confluent schema evolution](https://docs.confluent.io/platform/current/schema-registry/fundamentals/schema-evolution.html)

## The format determines the rule

In JSON Schema Draft 2020-12, properties constrains a field when present. The required list controls presence. A string field can be optional while still rejecting an explicit null. A closed object schema with additionalProperties set to false rejects unfamiliar fields. The default annotation describes an intended default. Supplying missing values during ingestion requires application logic. [JSON Schema object reference](https://json-schema.org/understanding-json-schema/reference/object) · [Annotation reference](https://json-schema.org/understanding-json-schema/reference/annotations)

Avro resolves a record using both writer and reader schemas. A reader field missing from the writer can take a reader-schema default. A writer-only field can be skipped during record resolution. Preserve access to historical writer schemas when retaining encoded messages. A JSON Schema validation test answers a different question from an Avro encode/decode test. Bind the release gate to the actual serializer, client version and subject configuration. [Apache Avro 1.12.0 specification](https://avro.apache.org/docs/1.12.0/specification/)

## Worked migration — add the loading dock

Version 1 emits sku and units. Version 2 adds an optional string dock. The old dispatch service accepts extra properties, so a new record naming west passes its validator. The new service accepts an old record without dock and displays “unknown.” Defaulting that record to west would assign a physical location without evidence.

Suppose 8% of 50,000 daily records come from old scanners. Requiring dock immediately would reject about 4,000 records per day. Track absence by writer version and source. If old scanners stop today but consumers replay 90 days of history, historical records still require a handling policy. Keep the tolerant reader, or convert old data in a versioned projection that preserves unknown values and provenance.

1. **Expand readers.** Deploy optional dock handling. Run old, new, null and malformed records through decoding, validation and the real inventory transformation. Check that unknown properties cannot leak into downstream exports through unrestricted field copying.
2. **Enable writers.** Canary the new writer on one synthetic feed. Measure validation errors, missing values, inventory totals and consumer lag by schema identifier. Include a strict legacy client in the trial if one exists.
3. **Observe rollback.** Replay canary output through the previous application binary. If rollback would strand committed records, keep the tolerant decoder deployable independently or introduce a versioned feed with a translation boundary.
4. **Tighten only with evidence.** The producer owner signs off the meaning and completeness of dock. Consumer owners confirm replay and rollback. Retain schema definitions and test fixtures as long as the payloads can be recovered.

An in-place addition minimizes routing and duplicate storage when every reader tolerates it. A versioned feed gives incompatible consumers time to migrate but doubles some traffic and introduces a reconciliation obligation. Where both versions describe the same shipment, retain its event identity through translation so a dual subscriber can deduplicate it.

## Lab — find the first rejected record

Run the included matrix using the JSON Schema Draft 2020-12 validator. Start with test_rolling_upgrade, which evaluates four reader/payload combinations. Predict what happens when the old reader closes its object schema, then inspect test_closed_reader. The same new record fails solely because the consumer's acceptance rule changed. [Runbook](../labs/chapter-036/README.md) · [Executable fixtures](../labs/chapter-036/compatibility.py)

In test_archive, a historical record contains only sku. The intermediate reader accepts it. The proposed reader requires units and rejects it. Treat a missing historical quantity as unknown until a trusted source supplies it. Filling it with zero would change an inventory total even though the resulting record is valid.

## Production diagnosis and recovery

| Symptom | Inspect | Recovery |
|---|---|---|
| Registry accepts a version but one consumer stalls | Actual reader schema, generated client and unknown-field policy | Pause the affected rollout and replay a sanitized failing fixture |
| Counts agree while quantities jump | Unit definitions, conversion factor and producer version | Fence the faulty writer and rebuild affected totals from verified events |
| Only older partitions fail replay | Writer schema availability and oldest required fields | Restore definitions or use a version-specific converter in staging |
| Quarantine grows after rollback | Writer versions already present in the backlog | Restore the compatible reader and drain from the last durable checkpoint |

Bound quarantine access and retention, record error paths and schema IDs, and avoid logging whole events. Budget extra storage and processing for dual publication. During recovery compare distinct shipment IDs, rejected counts and totals by unit and reporting interval before promoting the rebuilt projection.

## Exercises and worked answers

1. **Does optional dock accept null?** Only when its allowed types include null. Absence and explicit null exercise separate branches.
2. **Can a field rename break both directions?** Yes. If both readers require their respective names, each can reject the other writer's payload. Stage an alias or dual-field transition supported by the actual clients and check equality during overlap.
3. **What detects the case-to-piece error?** A domain invariant and an independently labeled fixture. Twelve cases of 24 must produce 288 pieces.
4. **When can stricter readers return to service after a rollback?** Once they can handle every writer version they may encounter, including retained records after their checkpoint.

## Validation

Primary references above were accessed 2026-12-12. Six local tests passed with jsonschema 4.26.0 and CPython 3.13.15. Registry enforcement, deployed client binaries and independent technical review await validation. [Test record](../labs/chapter-036/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 037, Ordering, idempotency and duplicate delivery
