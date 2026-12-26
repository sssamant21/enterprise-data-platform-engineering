# Chapter 099 — Archive verification, legal holds and deletion

A storage inventory shows two versions of the same report. The older version has passed its scheduled retention date. The newer one supports a published release. An operator proposes removing the report by key. Which version would that affect, and how would the team prove that the approved release still works?

## Learning objectives

- Verify archive integrity, logical completeness and practical recoverability separately.
- Distinguish a records-management decision from an object store’s enforcement state.
- Produce a version-specific dry run that blocks uncertain or protected records.
- Reconcile the observed inventory against a bounded, approved change.

Allow 50 minutes. Review the release catalog in [Chapter 098](098-historical-corrections-and-object-versions.md). The exercise uses Python 3.13.15 and synthetic in-memory objects. It contains no storage client or deletion command.

## Establish the evidence first

An archive can preserve every stored byte and still omit an invoice. It can contain every invoice and still be unusable because the reader no longer supports the original encoding. A verification plan therefore needs several independent checks.

| Question | Evidence | Failure response |
|---|---|---|
| Did every required record arrive? | Source key inventory, cutoff, counts and control totals | Reconcile missing and unexpected identities |
| Are the stored bytes intact? | Version-specific length and digest from a trusted manifest | Isolate the suspect version and investigate transfer or storage errors |
| Can a reader reconstruct the data? | Restore into an isolated target, decode and compare known records | Repair access, format support or dependencies |
| Can the service meet its recovery objective? | Timed drill through verified delivery | Review placement, restore queue and staffing |
| May this exact version be retired? | Approved scope, current policy, hold status and dependency review | Preserve it until the decision is resolved |

Record the checksum algorithm and whether it covers the full object or a multipart composite. Compare equivalent representations. Amazon S3 Batch Operations can calculate checksums for stored objects and produce a report. An independently retained baseline gives that report meaning. A new checksum alone cannot establish whether the original upload was correct.

For a large estate, combine full inventory reconciliation with risk-based restore drills. Sample across formats, ages, encryption dependencies and storage classes. Record the population and sampling method. Restoring ten examples proves those ten were recoverable under the tested conditions. Before a bounded retirement, obtain recovery evidence for the specific affected release and its surviving dependencies.

## Separate policy from enforcement

The records owner supplies the applicable schedule and its starting event. The authorized legal or records team defines which matters require preservation and which versions fall within scope. Engineering translates that direction into controls and evidence. A storage timestamp alone cannot establish the governing retention date.

In a versioned S3 bucket with Object Lock, a retention period protects an individual object version through a specified time. A legal hold is independent of that time and has no automatic expiry. Both can apply to the same version. Passing a retention date does not clear an active hold. A hold on an earlier version also does not automatically cover every later version. Map the business scope to all affected copies and future arrivals under the agreed procedure.

Keep the organizational hold register and the storage provider’s state distinct. An absent register entry is meaningful only after confirming the lookup succeeded against a current, complete register. A permission error, unavailable service or stale export leaves the decision unknown. Preserve the affected scope and escalate discrepancies. Where multiple matters apply, one matter ending cannot establish that the others have ended.

For S3, a simple delete against a key in a versioning-enabled bucket can add a delete marker while underlying versions remain. A normal read can then report the key as absent. That outcome does not prove permanent removal of any particular version. Inventory versions and markers explicitly, following every page of the version listing. Keep marker handling outside a version retirement batch unless separately reviewed, since visibility of earlier content can change.

## Build a controlled disposition workflow

**Disposition** is the authorized decision about what happens to a record at the end of its retention period. In this example, the only possible change is retiring one explicitly approved, unreferenced version. All other versions must remain unchanged.

```text
Version inventory + trusted manifest + release references
                             |
                  retention and hold review
                             |
                    read-only candidate list
                             |
                 exact approval + fresh checks
                             |
                 bounded operation, if authorized
                             |
               independent inventory reconciliation
```

1. **Freeze scope.** Record the account, bucket, exact key and version ID for each item, along with the inventory cutoff and policy revision. Include related replicas, derived datasets and downstream copies in the dependency review. A prefix is useful for discovery but too broad as an execution instruction.
2. **Run a dry review.** Default to reporting only. Check inventory completeness, byte integrity, active references, all applicable holds, retention and recovery evidence. Retain every blocking reason in production. A candidate still requires approval.
3. **Bind authorization to the evidence.** Have the designated reviewer approve the exact version list, maximum count and bytes, validity window, recovery evidence and a digest of the plan. Separate the reviewing identity from the execution identity. Protect the audit trail independently.
4. **Recheck immediately before action.** Read fresh hold and retention state, validate approval expiry and compare the current inventory with the reviewed scope. Abort on drift. A preflight check cannot eliminate races by itself. Coordinate with the hold service and use storage-enforced protection. If a required protection cannot be enforced reliably, suspend the operation.
5. **Limit the impact.** Begin with the smallest approved batch. Record per-version outcomes and stop on unexpected responses. Never broaden permissions or substitute another version to make a failed request succeed.
6. **Prove the outcome.** Obtain a fresh, complete inventory. Compare the approved identities with observed removals. Verify the retained versions and rerun critical reads. Record any unresolved downstream copies separately.

Recovery evidence should show that required surviving data can still be served. Avoid creating an extra ungoverned copy of material approved for removal. A permanent version deletion may be irreversible. A rollback plan for application routing cannot recreate those bytes.

## Worked example — six versions, one candidate

Use synthetic day 40. The local rule treats day 30 as the first eligible day for most records. The fixture assumes the owner has already mapped the relevant scope to five exact tenant A identities. Tenant B supplies an unchanged control.

| Key | Version | Decisive evidence | Dry-run result |
|---|---|---|---|
| A/report | v1 | Retention satisfied, no hold or references, restore evidence present | Candidate |
| A/report | v2 | A published release depends on it | Referenced |
| A/case | v3 | Active preservation hold | Hold |
| A/other | v4 | Hold lookup unresolved | Unknown |
| A/new | v5 | Protected until day 60 | Retention |
| B/report | v6 | Outside the approved inventory subset | Excluded |

The exercise treats hold decisions as independent per version. If the missing information on v4 indicated a failure of the entire hold register, the whole batch would have to stop. Establish the failure scope before relying on any other decision.

With one hypothetical approved retirement, six versions become five. Count alone is insufficient. Losing v2 instead of v1 would also leave five versions. The expected identity set is the original set minus exactly the approved set. The lab additionally compares the complete surviving synthetic records.

## Hands-on lab — rehearse without deleting data

From the repository root run the [offline planner](../labs/chapter-099/lab.py).

```sh
python --version
python -B labs/chapter-099/lab.py
```

The planner prints only in-scope decisions. Expect nine passing tests after the following output.

```text
A/case v3 hold
A/new v5 retention
A/other v4 unknown
A/report v1 candidate
A/report v2 referenced
```

1. Inspect the late-hold test. A hold becomes active after the original candidate was identified. The refreshed decisions no longer match the proposed set and the rehearsal stops.
2. Inspect the boundary test. Day 29 blocks v1. Day 30 permits review. On day 60 a second version becomes eligible. Even an approval set containing both exceeds the fixture’s one-version cap.
3. Follow the integrity and inventory tests. Altered bytes, duplicate identities and missing inventory entries stop the review.
4. Construct a hypothetical post-state and reconcile it against the original.

```sh
cd labs/chapter-099
python -B -c "import lab as m; a=frozenset({('A/report','v1')}); r=m.rehearse(m.ROWS,a); print(len(m.ROWS),len(r),m.reconcile(m.ROWS,r,a))"
```

Expect `6 5 True`. The original tuple still contains six records. A separate tuple contains five. The final test also demonstrates that an unchanged inventory and an inventory missing an extra protected record both fail reconciliation.

Return with `cd ../..`. All state disappears when Python exits. The fixture’s approval set and restore flag are simulated inputs. The program cannot authenticate a reviewer, evaluate legal obligations, enforce provider locks or remove a remote object.

## Operate and troubleshoot the process

Time-box verification work and monitor bytes read, checksum jobs, archive retrieval fees, temporary restore storage and review backlog. Keep the hold service available independently of the archive job. Alert on unknown states, plan drift and unresolved outcomes. Never convert a verification timeout into eligibility to meet a cost target.

| Symptom | First check | Response |
|---|---|---|
| Key appears absent but storage remains | Version listing, delete markers and pagination | Reconcile exact identities and update the evidence |
| Batch request returned success but some versions remain | Individual result entries and current protections | Stop and classify each unresolved version |
| Hold register and storage state disagree | Last synchronized update and affected scope | Preserve the affected versions and involve the records owner |
| A retained report fails after the rehearsal | Manifest references, index versions and access permissions | Block the change and restore the verified dependency path |
| Digest matches but totals differ | Source cutoff, schema and record membership | Reconcile logical data before accepting the archive |

For a real incident, distinguish confirmed removal, confirmed preservation and unknown outcome. After a lost acknowledgement, inspect provider evidence and current inventory before considering any retry. A fresh authorization may be necessary if conditions changed. Keep identifiers and case details in restricted records. Ordinary alerts should carry a run reference and aggregate counts.

## Exercises and worked answers

1. **A version is past its retention date but its hold status is unavailable. What happens?** Keep it protected and resolve the missing evidence. Determine whether the lookup failure affects other candidates.
2. **Can a successful restore of v2 prove that v1 is disposable?** No. An older release might still depend on v1. Resolve the entire retained release inventory and preservation scope.
3. **A batch was approved for v1, but the observed inventory is missing v1 and v6. Is the job complete?** No. The extra loss is outside scope. Stop subsequent work, preserve evidence and initiate incident review.

## Sources and validation

Amazon S3 documentation consulted 2026-12-26 for versioned general purpose buckets. See [Object Lock retention and legal holds](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html), [managing protected objects](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock-managing.html), [per-object batch outcomes](https://docs.aws.amazon.com/AmazonS3/latest/API/API_DeleteObjects.html), [version listing and pagination](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectVersions.html) and [integrity checks at rest](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-at-rest.html). The day thresholds and approval rules are synthetic engineering examples.

The [validation record](../labs/chapter-099/VALIDATION.txt) covers the dry run and hypothetical reconciliation. No live hold, storage permission, deletion, restore or independent review was performed. Publication approval is pending. Chapter 100 brings these controls together in an end-to-end lifecycle lab.
