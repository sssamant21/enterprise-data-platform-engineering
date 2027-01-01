# Chapter 127 — Data retention, erasure and legal holds

**Draft · 50 minutes including the lab**  
[Chapter 126](126-auditability-and-lineage.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier's weekly report reaches its scheduled disposition date. Two investigations require preservation of the same version. One investigation closes this morning. The reporting team also receives an approved request to remove a separate search entry. Which records can the team put forward for action?

This chapter turns those decisions into a read-only inventory review. The lab produces a candidate list and has no deletion capability.

## Learning objectives

Distinguish scheduled retention from an erasure request and a preservation instruction, follow a record across derived copies, handle overlapping holds and reconcile outcomes without treating a planned action as completed work.

You need the scoped release identifiers from Chapter 126, basic Python and an understanding of backups. All records, decision dates and rules in the lab are fictional.

## Separate the obligations

A **retention schedule** identifies a record class, the event that starts its clock, the applicable period and the expected disposition. A **legal hold** directs preservation of specified information for a matter. An **erasure request** initiates a review of what information is covered and what action is required. Each has its own owner and evidence.

For example, the clock for a closed shipment might start when its dispute period ends. A newly rebuilt search index may still contain information about that shipment. Copying the information into a new system should not silently restart the business clock. Record the applicable trigger for each copy and have the records owner resolve ambiguities.

The legal context matters. Under the EU [General Data Protection Regulation, Articles 5, 17 and 19](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679), storage limitation, grounds and exceptions for erasure, and communication to recipients are distinct considerations. In US federal civil proceedings, [Federal Rule of Civil Procedure 37(e)](https://www.law.cornell.edu/rules/frcp/rule_37) addresses loss of electronically stored information that should have been preserved in anticipation or conduct of litigation. These examples come from different legal systems. Have qualified legal and privacy owners determine applicability, scope, timing and exceptions for the actual matter.

Engineering translates approved decisions into enforceable states. An unresolved conflict goes back to the responsible owners. Keep the original request open with a reason, an owner and a review date. Preservation does not grant general permission to continue using the record for analytics.

## Build a versioned inventory

Start from the authoritative record and follow the lineage graph into snapshots, search documents, caches, exports, recipient copies and backup generations. A table name alone rarely identifies the unit that can be preserved or removed. A useful inventory entry includes the following.

| Field | Decision it supports |
|---|---|
| Tenant, system and immutable version | Distinguish similarly named records and isolate the approved scope. |
| Record class, policy revision and trigger | Reconstruct the due date and resolve policy changes. |
| Active matter references | Preserve every applicable hold independently. |
| Approved request reference and scope | Identify the exact action authorized for this copy. |
| Storage protection and next review | Explain why a particular version cannot currently change. |
| Responsible owner and completion evidence | Reconcile work across systems and recipients. |

Keep sensitive case details in a restricted matter system. The inventory needs an opaque reference and the effective preservation decision. Monitor the inventory's own age. An empty set of holds means the authoritative lookup completed and found none. A failed lookup leaves that question unanswered.

### Choose where to enforce the decision

A central policy service can resolve overlapping instructions consistently. A local storage control can protect an object even while the central service is unavailable. Combine them when loss of a protected record would be difficult to remedy. The trade-off is synchronizing decisions and reconciling drift.

For example, [Amazon S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html) supports both retention periods and legal holds on object versions. A version can have both protections. The business system may track several matters against a single storage hold. Keep those matter references separately so releasing one matter cannot inadvertently lift protection still required by another. Verify the effective state of the specific version.

A shared backup can contain information governed by several rules. Document the backup's protection, access restrictions, expiry and restoration procedure. Have the responsible owner decide whether the available treatment satisfies the obligation. Keep unresolved physical copies visible in the case record.

## Worked example — one tenant, five decisions

The review occurs on synthetic day 100. Due dates have already been calculated upstream. The local policy treats the due day as inclusive. An early approval means a scoped decision has already been reviewed by the relevant owners. A candidate still requires authorization for any subsequent operation.

| Tenant A version | Due day | Current evidence | Preview |
|---|---:|---|---|
| report@1 | 90 | No active holds or storage restriction | candidate |
| report@2 | 100 | Two active matters | preserve |
| report@3 | 130 | No early approval | retain |
| index@1 | 130 | Approved early action for this entry | candidate |
| backup@1 | 80 | Storage protection remains active | restricted |

Tenant B also has a report@1. It is outside the authorized scope. The five in-scope versions reconcile to two candidates, one preserved version, one retained version and one restricted backup. **Zero versions have been erased.**

The local review checks active holds first. A held copy remains preserved even when its scheduled date has passed. If case1 closes, case2 keeps report@2 protected. When the last matter is released, rerun the full review against current records. A stored restriction or updated schedule may still prevent action.

The preview shows one primary reason per version. Preserve the complete underlying evidence. A held and locked version can still be locked after the final hold ends.

## Hands-on lab — reject a stale plan

Run the [standard-library lab](../labs/chapter-127/lab.py) with the tested Python 3.13.15 interpreter from the repository root.

```console
python -B labs/chapter-127/lab.py
```

Expect the version line, this preview and eight passing tests.

```text
preview only {'backup@1': 'restricted', 'index@1': 'candidate', 'report@1': 'candidate', 'report@2': 'preserve', 'report@3': 'retain'}
```

1. **Check the boundary.** The preview function requires explicit review access. The demo supplies a synthetic authorized tenant. test_scope checks the entire expected mapping and excludes tenant B.
2. **Trace the last hold.** test_overlap leaves one active matter and then supplies a separate fixture with no holds. Only the latter qualifies on day 100.
3. **Introduce new evidence.** test_refresh compares snapshot generation 7 with current generation 8. The old preview is rejected. The refreshed generation includes a new hold on report@1, changing its outcome to preserve.
4. **Check the batch limit.** test_limit rejects a four-record limit when five copies qualify for review. A limit of five returns the whole scope. No partial result is presented as complete.
5. **Read the matrix.** Three due dates, three hold combinations, two storage states and two approval states produce 36 decisions. Each case checks both candidate eligibility and preservation.

The synthetic generation represents a consistent view of inventory, policy and holds. Real systems need a reliable way to detect changes across all three. The lab only compares supplied values. It holds metadata in memory, issues no storage commands and leaves no persistent fixtures.

## Production safeguards and recovery

**Plan and authorize.** Freeze a version-specific manifest with the tenant, policy revision, approved action, counts, byte estimates and exclusions. Default to a dry run. Require separately scoped authorization for execution. Before each bounded batch, recheck current holds, storage protection and object versions. Stop on drift, unavailable evidence or unexpected scope. Where possible, make the final eligibility check and state change conditional on the same revision. A preflight read alone leaves a race.

**Prepare for interruption.** Record each unit's disposition and operation reference so a retry can distinguish completed, pending and uncertain outcomes. Test recovery from an interrupted batch using synthetic data. Establish which actions are reversible before approving them. Where erasure is irreversible, recovery concerns the workflow and unaffected records. Avoid creating an extra unmanaged copy for rollback.

**Control restoration.** Restore backups into a restricted environment. Reapply the current approved disposition and preservation decisions before reopening access. Reconcile regenerated indexes and caches against the permitted source population. Verify that previously removed content cannot silently return through a replay. Escalate conflicting instructions before releasing the restored system.

**Verify and close.** Collect version-specific acknowledgments from each system. Distinguish requests accepted for processing from completed actions. Record blocked copies, pending recipient responses and the next follow-up date. Keep verification metadata minimal so the evidence store does not recreate the content being removed.

**Budget for preservation.** If 40 GiB per day of otherwise expiring versions remain under hold for 30 additional days, the incremental logical footprint reaches 1,200 GiB. Two full copies would occupy 2,400 GiB before compression and overhead. Count a version only once when several matters cover it. Monitor storage runway and the age of unresolved decisions.

| Observation | Check | Response |
|---|---|---|
| A released matter still shows protected records | Other active matters and storage restrictions | Reconcile the full set before changing protection. |
| A report disappears from the application but remains in an export | Version lineage and recipient status | Keep the request open for the remaining scope. |
| A review returns fewer records than expected | Tenant selection, coverage and inventory age | Stop and reconcile against the authoritative manifest. |
| A restore reintroduces a retired search entry | Restore cutoff and replayed decisions | Keep the affected view restricted and rebuild from approved inputs. |

## Exercises and worked answers

1. **A version is due today, has an approved early action and has one active hold. What is its lab outcome?** Preserve. The approved request remains visible for review.
2. **Two matters cover 80 GiB and 50 GiB respectively, with 20 GiB in common. What logical volume is preserved?** The union is 110 GiB. Replication and backup costs are separate.
3. **The hold registry becomes unavailable after a preview. Can the earlier result be reused?** Pause the affected work. Obtain a current decision and reconcile the manifest before resuming.

**Knowledge check.** Why can a due date alone never prove erasure? It describes when a review or action becomes due. Only evidence from the systems holding the relevant copies can establish what actually happened.

## Validation and references

[Execution evidence](../labs/chapter-127/VALIDATION.txt) records the local run. The linked EU regulation, US federal rule and Amazon S3 documentation were consulted on 2026-12-31 UTC. The exercise verifies a fictional decision policy. It does not establish legal compliance, execute erasure, enforce live holds or validate backup restoration. Independent technical review and publication approval remain pending.

Next — Chapter 128, Regulatory requirements and control mapping.
