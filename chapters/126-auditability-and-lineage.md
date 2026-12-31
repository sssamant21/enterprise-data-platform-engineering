# Chapter 126 — Auditability and lineage

**Draft · 50 minutes including the lab**  
[Chapter 125](125-sensitive-data-classification-and-minimization.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier corrects a parcel snapshot after the weekly staffing report goes live. Operations asks which reports need recalculation. The service desk asks which planners received the earlier release. A list of pipeline runs can answer the first question. The second requires evidence from the service that delivered the reports.

## Learning objectives

Build a versioned record of data dependencies, reconcile it with access decisions, distinguish evidence of delivery from evidence of intent and identify when incomplete records prevent a reliable conclusion.

You need basic Python, the release concept from Chapter 125 and familiarity with tenant-scoped access. The lab uses synthetic identifiers and runs entirely in memory.

## Decide what the evidence can establish

**Lineage** describes how a particular output depends on its inputs. **Provenance** includes the activities and responsible parties involved in producing it. **Auditability** is the ability to reconstruct and evaluate an action from retained evidence. The [W3C PROV Data Model](https://www.w3.org/TR/prov-dm/) gives a vocabulary for entities, activities and agents.

For the staffing report, treat a frozen snapshot as an entity, a completed transformation as an activity and the executing workload as an agent. The person who requested a report and the service that returned it have different responsibilities. Preserve both identities in the appropriate restricted records.

| Question | Evidence needed | Limit of the conclusion |
|---|---|---|
| Which input produced this report? | Committed run, input versions and output version | A dependency alone cannot tell us which values changed. |
| Which reports depend on a corrected input? | Forward traversal through committed outputs | The result covers captured dependencies only. |
| Was a particular request allowed? | Policy decision, requester, action and policy revision | An authorization decision precedes delivery. |
| Did the service return the report? | Completion event bound to the exact release | Service completion cannot establish that a human read it. |

Agree on event semantics before an incident. In this exercise, **served** means the service recorded successful completion, **denied** means it refused the request, and **unknown** means it recorded an attempt without a conclusive delivery result. A completely missing event requires a separate completeness check.

## Architecture — connect records through stable identifiers

Use a release identifier that remains stable across retries and cannot silently acquire different content. Store the resolved release on every delivery event. If a user asks for the latest report, resolve that alias once and use the same version for the actual read and the audit record.

```text
Input manifests → transformation attempt → committed output manifest
                            |                         |
                      run evidence              release reference
                            |                         |
                       lineage index         delivery service → audit ledger
                            |                         |
                            └──── scoped reconciliation ────┘
```

A job describes recurring work. A run identifies one execution. A retry can start a new attempt even when the business request is unchanged. The [OpenLineage object model](https://openlineage.io/docs/spec/object-model/) distinguishes jobs, runs and datasets and describes runtime events. The lab uses a smaller local representation. Its run list contains only the accepted producers of committed outputs.

Record unsuccessful attempts separately for diagnosis. If two successful attempts claim the same output version, resolve the discrepancy against the authoritative publication record. Selecting whichever event arrived last would make the answer depend on transport timing.

### Capture without losing the link

When the publication catalog and pending event table share a database, commit the release and its pending event in one transaction. A relay forwards that event and retries with the same event ID. The consumer accepts identical repeats once and flags conflicting records for review. If storage and the catalog use separate systems, stage the artifact first and make the approved catalog entry the visibility boundary. Reconcile staged objects against publication records after interruptions.

Delivery has an additional uncertainty. A remote recipient may receive a report just before the sender loses contact. Retain a request reference, record the uncertain outcome and reconcile against a receipt where available. A second dispatch could duplicate the delivery. A committed publication event alone cannot settle that question.

## Worked example — two versions and a shared dependency

Tenant A publishes two staffing reports. Each count transformation takes a parcel snapshot and a depot roster. Each staffing transformation applies the same banding rule to the corresponding counts.

| Attempt | Inputs | Rule | Output |
|---|---|---|---|
| r1 | parcels@7, roster@2 | count-v1 | counts@1 |
| r2 | counts@1 | band-v1 | staffing@1 |
| r3 | parcels@8, roster@2 | count-v1 | counts@2 |
| r4 | counts@2 | band-v1 | staffing@2 |

The service records four events. The two carriers use tenant-local event IDs.

| Tenant | Event | Actor | Release | Outcome |
|---|---|---|---|---|
| A | e1 | planner-1 | staffing@1 | served |
| A | e2 | planner-2 | staffing@1 | denied |
| A | e3 | planner-1 | staffing@2 | served |
| B | e1 | planner-3 | staffing@1 | served |

**If parcels@7 needs correction**, the affected derived assets are counts@1 and staffing@1. Tenant A has one confirmed service completion, e1, and one denial, e2. The second report used parcels@8. Tenant B's e1 belongs to a different scope.

**If roster@2 needs correction**, both calculation branches are candidates for review. Four derived assets depend on that roster. Tenant A has two completed deliveries, e1 and e3, to one distinct planner. An incident report should label whether it counts affected artifacts, completed requests or distinct recipients.

Before notifying a consumer, compare the revised staffing bands against the original release. A source correction can leave the recommendation unchanged. Keep the original audit history and publish any correction under a new version with an explicit supersession relationship.

## Hands-on lab — reconcile a release

Use the tested Python 3.13.15 interpreter. The [standard-library lab](../labs/chapter-126/lab.py) needs no external services. From the repository root run

```console
python -B labs/chapter-126/lab.py
```

Expect the version line, these two reports and eight passing tests.

```text
parcels@7 ['counts@1', 'staffing@1'] {'served': ['e1'], 'denied': ['e2'], 'unknown': []}
roster@2 ['counts@1', 'counts@2', 'staffing@1', 'staffing@2'] {'served': ['e1', 'e3'], 'denied': ['e2'], 'unknown': []}
```

1. **Start with verified roots.** ROOTS lists the source versions for the selected tenant. The algorithm assigns each root a set containing itself. An absent transformation must never turn its output into an assumed source.
2. **Resolve dependencies.** A transformation becomes ready once every input has lineage. Its output inherits the union of the input root sets. If pending runs remain and none can progress, the graph contains an unresolved input or a cycle. The lab stops the report.
3. **Join the evidence.** The function selects derived assets containing the requested root, scopes events by tenant and groups matching event IDs by outcome. Direct reads of the root are outside this particular report.
4. **Check delayed and repeated records.** test_missing_then_recovered restores the missing producer before recomputing. test_replay accepts exact duplicates and rejects conflicting records sharing an event ID.
5. **Check arrival order.** Four runs have 24 permutations. Four events also have 24. The test compares all 576 pairings with the baseline. A separate test checks the baseline against hand-written expected results.

The fixture trusts the caller's scope and root inventory. It keeps all state in memory and requires no cleanup. The algorithm retains root sets for each derived release. To answer questions about arbitrary intermediate versions at scale, maintain indexed forward and reverse edges and traverse the relevant subgraph with a visited set.

## Operate the evidence pipeline

**Completeness.** Compare committed releases with recorded producers. Compare the request ledger with terminal outcomes and unresolved attempts using tenant and request references. A collector that has received zero events cannot establish that nobody accessed a report. Publish the evidence cutoff, ingestion delay and unresolved counts alongside each reconciliation.

**Privacy and integrity.** Keep report contents and authentication material out of audit events. Restrict identity resolution to approved reviewers. Separate event submission from administrative modification, protect stored records against unauthorized changes and audit access to the evidence itself. [OWASP's logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) covers event content and exclusions. [NIST SP 800-92](https://csrc.nist.gov/pubs/sp/800/92/final) describes operational log management.

**Reliability and cost.** At 200 events per second and 600 bytes per event, a day produces 17,280,000 events and 10.368 decimal GB before indexing, replication or compression. A 15-minute collector interruption adds 180,000 pending events. At 500 events per second of recovery throughput with 200 new arrivals per second, the backlog drains in ten minutes. Verify buffer capacity, alert before exhaustion and define which sensitive exports must pause if durable evidence cannot be recorded.

**Ownership.** Data producers own input versions and rule identifiers. The publication service owns committed release records. Delivery operators own outcome semantics and receipt reconciliation. The governance team sets access, retention and review requirements. Include clock synchronization, event time and ingestion time in the production design.

| Observation | First check | Response |
|---|---|---|
| Published report has no producer | Publication manifest and relay backlog | Mark coverage incomplete and recover the missing evidence. |
| An event ID carries two different outcomes | Producer identity and retry semantics | Preserve both records for investigation and withhold the disputed result. |
| A report appears linked to every release | Mutable dataset names in recorded inputs | Reconstruct exact versions from verified manifests. |
| A delivery is still uncertain | Request reference, receipt and evidence cutoff | Reconcile before authorizing another dispatch. |

## Exercises and worked answers

1. **A new dashboard uses counts@1 directly. Does a correction to parcels@7 affect it?** Yes. Add the dashboard's versioned dependency to the forward graph. Its access history requires separate evidence.
2. **The collector receives e1 three times with identical content. How many deliveries does that establish?** One recorded completion under the fixture's event identity contract. Multiple deliveries using different event IDs would require a business request reference to reconcile.
3. **A run starts but never publishes an output. Where should it appear?** Keep its execution evidence for diagnosis. Leave it out of the committed producer graph until publication is confirmed.

**Knowledge check.** Why does the shared roster yield two completed requests but one distinct planner? Both affected releases were served to planner-1. Grouping by release and grouping by actor answer different operational questions.

## Validation and references

[Execution evidence](../labs/chapter-126/VALIDATION.txt) records the local run. The linked W3C PROV-DM Recommendation, OpenLineage documentation, OWASP guidance and NIST SP 800-92 were consulted on 2026-12-31 UTC. The tests validate synthetic reconciliation logic. Durable capture, production access controls, cross-system completeness, live recovery and independent technical review remain unverified.

Next — Chapter 127, Data retention, erasure and legal holds.
