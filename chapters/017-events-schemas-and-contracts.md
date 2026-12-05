# Chapter 017 — Events, schemas and contracts

A parcel scale reports 1,250 grams. Its replacement reports 1,250,500 milligrams. Both values are positive integers. If the producer silently changes the unit of its existing mass field, an old billing service can accept every event and invoice roughly a thousand times the intended weight. A green parser dashboard would give the operator little reason to investigate.

**Preparation.** Read [Chapter 016](016-document-modeling-and-denormalization.md). Allow 35 minutes including the Python lab. You will define what one event asserts, distinguish structural compatibility from semantic compatibility, and plan a producer change that works for both live consumers and historical replay.

## Write the fact before the schema

A command asks a service to do something, such as weigh parcel P7. An event records an occurrence the producer is entitled to assert, such as a scale accepting a particular measurement. A current-state view answers a different question: what measurement is presently considered valid for P7? Reweighing a parcel can create two valid occurrences and a new current-state answer. Deduplicating on parcel ID would erase the second occurrence.

| Contract element | Agreement for this example | Why a consumer needs it |
|---|---|---|
| Identity | A stable source and event ID identify one accepted measurement; parcel ID identifies the object measured. | Distinguishes redelivery from a genuine reweigh. |
| Time and order | Capture the observation time with an offset, retain receipt time separately, and declare any per-parcel order guarantee. | A late arrival can belong to an earlier billing period. |
| Measurement | Gross parcel mass including packaging; positive whole grams in v1 or positive whole milligrams in v2. | An integer alone says nothing about unit, precision or whether packaging is included. |
| Correction | Publish a distinct correction referencing the original measurement and stating its replacement or withdrawal. | Consumers can reproduce the original decision and apply the correction once. |
| Ownership | Scale operations owns measurement meaning and calibration; the event platform owns transport; billing owns its rounding rule. | Assigns responsibility for a disagreement between two valid representations. |

A schema describes admissible structure, types and field presence. A contract adds meaning, scope, ownership, change policy, delivery behavior and expectations for failures. An envelope can standardize routing attributes across many payload types. CloudEvents specifies attributes including source, id, type and specversion. Its specversion identifies the envelope specification. Give application payloads their own evolution policy. [CloudEvents specification 1.0.2](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md)

## Test compatibility in both directions

Take three writer fixtures: the original gram event, the same event with an optional scale ID, and a new milligram event with a distinct type and field. Record actual consumer behavior. The table describes the readers in this chapter, including their output units.

| Writer fixture | Existing gram reader | Upgraded milligram reader |
|---|---|---|
| v1: 1,250 g | 1,250 g | 1,250,000 mg |
| v1 plus optional scale ID | 1,250 g; extra field ignored | 1,250,000 mg |
| v2: 1,250,500 mg | Rejects unfamiliar type | 1,250,500 mg |

Backward compatibility asks whether a new reader can process old data. Forward compatibility asks whether an old reader can process new data. The additive example works because these readers ignore unknown fields. A consumer configured to reject extra properties could fail. For the new unit, the upgraded reader preserves the original gram precision on replay. Multiplying 1,250 by 1,000 changes the representation; it gives no evidence the old scale measured to the nearest milligram.

Reader and writer rules also depend on the serialization format. In Avro record resolution, for example, a reader field absent from the writer requires an applicable reader default or resolution fails. That default must still mean something sensible for historical events. Giving every older reading a fictional scale identity would damage provenance. For the detailed rules see [Apache Avro 1.12.0 schema resolution](https://avro.apache.org/docs/1.12.0/specification/#schema-resolution).

## Roll out the change

1. Inventory live consumers, batch readers, recovery tools and the oldest retained writer schema. Capture representative fixtures, including missing fields and values near rounding boundaries. Publish the unit, envelope and payload contracts with a named owner.
2. Deploy the reader that understands both versions. Compare results on equivalent observations: 1,250 g and 1,250,000 mg must normalize identically. Ask billing to test its actual rate bands with a reading such as 1,250,500 mg, equal to 1,250.5 g. A decision to round up, round down or retain the fraction belongs in the billing contract.
3. Introduce the new writer to a bounded consumer group. Compare accepted events, normalized values, rejects and backlog against source receipts. If both formats must coexist for the same occurrence, route each consumer to one representation or supply a shared logical measurement identity and deduplicate before side effects.
4. Retire the old writer when the remaining live consumers support the new type. Retain the old reader path or a verified migration for as long as historical replay and restore can surface v1. Rollback must account for v2 records already durable in the stream.

For a single synchronous application with one producer and reader deployed together, a version-controlled schema plus fixture tests can be sufficient. A shared registry becomes valuable as independent teams and retained schema versions multiply. Register immutable schema versions, scope publication rights, and cache previously approved definitions so a registry outage has a bounded effect. A registry compatibility check cannot determine whether a field still measures gross mass or has quietly switched to net mass.

## Operate and troubleshoot the contract

Authorize the publishing identity for its source and type. Restrict rejected payloads to a controlled diagnostic queue with a defined retention window. Emit error counts by reader, source and schema version; retain event IDs for reconciliation. Estimate replay storage from event rate, retention and encoded size, including duplicate representations during migration. Keep business processing isolated from diagnostic retries so one unsupported payload cannot repeatedly trigger the same charge.

| Symptom | Check first | Response |
|---|---|---|
| Parser succeeds but a mass distribution jumps by three orders of magnitude | Units, writer release and known physical fixtures | Pause affected billing decisions, compare with source evidence and replay the verified conversion. |
| Only restored consumers fail | Old writer schemas, reader defaults and availability of historical decoders | Restore the matching definitions and run the oldest supported fixture through the recovery path. |
| Invoice count doubles during migration | Compare logical measurement identities across streams and side-effect receipts | Stop overlapping delivery to the affected reader and reconcile before resuming. |

## Lab and worked questions

Run the [reader compatibility lab](../labs/chapter-017/README.md). Predict which fixture an old reader must reject and which valid pair should normalize identically. The lab starts after deserialization. Its tests establish the behavior of these two consumers and do not exercise a broker or a registry.

1. **Can a producer keep the v1 type, keep the field name mass_g and start sending milligrams?** A positive integer could pass validation while violating the unit contract. A known-mass integration fixture and production distribution checks can reveal this semantic change.
2. **Can a reader treat missing mass as zero?** The contract requires a positive measurement. Zero would turn incomplete evidence into a physical assertion. Reject or quarantine the record with its identity so it can be repaired.
3. **A replay contains two events for P7. Which one is a duplicate?** Parcel identity alone cannot answer. Compare occurrence identities, source scope and correction relationships before applying any billing effect.

Both primary specifications were consulted December 5, 2026. See the [execution record](../labs/chapter-017/VALIDATION.txt) for the tested runtime and open review gates.
