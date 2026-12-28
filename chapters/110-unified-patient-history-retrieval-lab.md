# Chapter 110 — Unified patient history retrieval lab

**Draft · 60 minutes including the lab**  
[Chapter 109](109-semantic-layers-and-data-products.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

An archive and a recent store both contain a registration event. A correction in the recent store moves its time from minute 9 to minute 10. A reader asks for the history ending just before minute 10. Should the old registration appear?

The answer depends on what the reader requested. A log of changes would include the original version. This lab serves a timeline of the latest accepted events in a frozen release. The registration must disappear from the earlier interval. That distinction determines where the service can safely apply its time filter.

## Learning objectives

Build a two-source timeline, distinguish person identifiers from event identifiers, reconcile corrections before filtering, and test stable pagination under authorization changes and source outages.

You need Python dataclasses, composite keys and the retrieval patterns from Chapters 104–109. All examples use invented administrative events and an artificial clock. This exercise covers data retrieval only. It provides no clinical interpretation or production patient identity matching.

## Define what the service promises

The service returns one row per visible event for one authorized person, tenant, release and half-open interval. A row contains the event minute, canonical event ID, selected revision, administrative label and sources holding that revision. A completed traversal must return every qualifying event exactly once. Completeness is relative to the two required sources in the release.

There are three separate identity questions.

| Question | Fixture rule | Why it matters |
|---|---|---|
| Whose history is requested? | Tenant A and synthetic-1 | A tenant boundary applies before assembling the timeline. |
| Where is that person recorded? | Archive ID 7 and recent ID 42 | Recent ID 7 belongs outside the approved link set. |
| Which rows describe the same event? | Shared event ID within the resolved person, with a comparable integer revision | Equal labels and times alone establish no identity. |

The [HL7 FHIR R4 Identifier definition](https://hl7.org/fhir/R4/datatypes.html#Identifier) describes the system that supplies an identifier's namespace. In a real integration, model the assigning authority explicitly. An approved identity service must resolve links, handle corrections and withhold ambiguous matches for review. The lab starts with a fixed approved mapping. It never infers a link from names, dates or resemblance.

The shared event ID and increasing revision are local contract assumptions. Independent systems may use incompatible version strings. Require a source-owned mapping or an authoritative change sequence before applying this algorithm. For withdrawals, a production model also needs a rule for suppressed or retracted versions so an older copy cannot reappear.

## Worked example — a correction at the boundary

Use release r1 and the interval [10, 20), measured in whole minutes from a synthetic UTC origin. Here are all eight input observations.

| Source | Tenant / local ID | Event | Revision | Minute | Disposition |
|---|---|---|---:|---:|---|
| archive | A / 7 | e1 | 1 | 9 | Superseded |
| archive | A / 7 | e2 | 1 | 10 | Keep |
| archive | B / 7 | other | 1 | 10 | Different tenant |
| recent | A / 42 | e1 | 1 | 9 | Replica of the old registration |
| recent | A / 42 | e1 | 2 | 10 | Keep corrected registration |
| recent | A / 42 | e3 | 1 | 19 | Keep |
| recent | A / 42 | end | 1 | 20 | Exclusive endpoint |
| recent | A / 7 | unlinked | 1 | 19 | Outside the approved mapping |

After scope selection, six observations remain. Collapsing replicas yields five distinct event revisions. Choosing the highest revision yields four events. Applying the interval leaves **three events in order e1, e2, e3**. Only recent holds the selected revision of e1. Crediting archive with the correction would misstate its origin.

Now move revision 2 to minute 21 and query [9, 20). Filtering raw rows first would discard the correction and expose revision 1. Selecting the winning revision first excludes e1 as required. Both the original and corrected time matter when deciding which historical partitions to rebuild.

## Architecture and trade-offs

1. **Authorize and resolve.** Obtain a current permit for the requested scope on every page. Resolve source-local identifiers from a governed mapping. A continuation cannot extend a revoked grant. See [OWASP's authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).
2. **Pin the release.** Bind the data snapshots and mapping revision to a manifest. Check each source's coverage using Chapter 108's freshness contract. If a required read fails, return an unavailable outcome. An empty list is reserved for a successful search with no matches.
3. **Reconcile.** Scope each source by tenant and approved local ID. Index copies by event and revision. Require agreement on the time and label for equal revisions and collect their origins. The lab rejects conflicting copies even when a newer revision exists. This conservative choice favors investigation over availability.
4. **Select and page.** Pick the greatest accepted revision per event, apply the interval, then order by minute and event ID. Resume strictly after the last delivered pair. The second component keeps e2 visible when page one ends at e1.
5. **Return a constrained projection.** Give the caller only permitted fields. Separate evidence about event origin from records of who accessed the service. [FHIR R4 Provenance](https://hl7.org/fhir/R4/provenance.html) and [AuditEvent](https://hl7.org/fhir/R4/auditevent.html) illustrate those different responsibilities.

For a small history, merging on demand keeps corrections easy to inspect. For repeated reads of long histories, maintain a canonical timeline indexed by tenant, resolved person, release, minute and event ID. Resolve changes before publishing the index. Indexed time filtering is then safe because it operates on selected revisions. Materialization adds storage, publication delay and rebuild work after mapping changes.

An integration may expose [FHIR R4 Patient $everything](https://hl7.org/fhir/R4/patient-operation-everything.html) as a source operation. Check the actual server's authorized coverage, supported parameters and page traversal. The custom tuples and cursors in this exercise do not implement a FHIR endpoint.

## Hands-on lab — traverse a split timestamp

Use Python 3.13.15, the tested interpreter. The [lab](../labs/chapter-110/lab.py) needs only the standard library. From the repository root run

```console
python --version
python -B labs/chapter-110/lab.py
```

The demonstration requests one event and then resumes with a page size of two. Expect these lines and eleven passing tests.

```text
[(10, 'e1', 2, 'registration', ('recent',))]
[(10, 'e2', 1, 'document', ('archive',)), (19, 'e3', 1, 'appointment', ('recent',))] None
```

**Step 1 — inspect the boundary.** Find the Cursor construction in page. It saves (10, e1) on the first call. The second call accepts (10, e2) because the event ID breaks the tie. None marks the end. The page-size test compares complete traversals for sizes 1 through 50 against a handwritten sequence.

**Step 2 — vary input order.** Read test_order_independence. The recent source contains five observations. All 120 permutations must yield the same sequence. This catches implementations that let the last row encountered win.

**Step 3 — check corrections and provenance.** In test_moved_out, only e2 survives the modified fixture and interval. In test_replica_origins, removing the newer registration makes both stores valid origins for revision 1. In test_conflict, two copies of revision 1 disagree. The service stops instead of selecting a source arbitrarily.

**Step 4 — distinguish failure from absence.** Compare test_empty with test_outage_recovery. The interval [11, 19) is successfully empty. In test_empty_source a successful empty recent read leaves only e2. An unavailable source raises an exception. Restoring both fixtures produces the full result. The remaining tests check scope changes, cursor reuse and page bounds.

The process holds the entire fixture in memory. It opens no external connections and leaves no database behind. The -B option avoids writing bytecode caches.

## Production operations

**Access and ownership.** The identity team owns link approvals, merges and splits. The source teams own revision semantics and completeness. The retrieval team owns policy enforcement, delivery and incident response. Apply current restrictions to individual events as required. Invalidate affected continuations after a link change. Use opaque server-managed handles bound to caller, scope, policy, mapping, release and expiry. Keep identifiers, event contents and handles out of ordinary telemetry. Restrict access to the dedicated audit trail.

**Reliability.** Set a request deadline and cancel outstanding reads when a required source fails. Resume only while the same approved snapshot remains available. A new release requires an explicit restart. If a less restrictive product allows partial timelines, expose missing coverage on every page and prevent downstream users from treating absence as a complete search.

**Performance and cost.** The lab scans all input rows every call and sorts qualifying events. With N observations and K qualifying events, work per page is roughly O(N + K log K), assuming average constant-time dictionary operations and two sources. At 100 pages the repeated scans alone visit 100N observations. Measure rows examined per delivered event, memory per active request, response bytes and tail latency before choosing between repeated reads and a materialized index.

| Symptom | Check | Recovery |
|---|---|---|
| Old registration reappears | Look for time filtering before correction selection | Rebuild impacted intervals from accepted revisions. |
| Two sources disagree on one revision | Compare source evidence with the authoritative change log | Quarantine the conflict and publish a verified release. |
| Second event at the same minute disappears | Inspect the cursor's full sort key | Resume with the composite boundary. |
| Unexpected person's event appears | Review tenant and assigning-authority scope | Suspend affected delivery, invalidate cached results and initiate incident review. |

## Exercises and worked answers

1. **What belongs in [9, 10) for r1?** Nothing. The selected registration is at minute 10, outside the interval. Revision 1 has been superseded.
2. **Can two independent events with the same label and time be merged?** Keep both unless an authoritative link identifies them as copies. The event ID distinguishes them in the sort order.
3. **A link changes after page one. Can the service silently apply the new mapping to page two?** Restart after authorization and resolution. The prefix already delivered may refer to a different population.

**Knowledge check.** Why test both an empty source and an unavailable source? A successful empty read contributes evidence about coverage. A failed read leaves coverage unknown.

## Validation and references

[Local execution evidence](../labs/chapter-110/VALIDATION.txt) records results and limitations. The linked HL7 FHIR R4 4.0.1 and OWASP materials were consulted on 2026-12-28. The lab trusts its permit, directory and frozen release objects. Live identity resolution, durable audits, FHIR interoperability, concurrent changes, clinical suitability and independent technical review remain unverified.

Next — Chapter 111, Tenant models and isolation requirements.
