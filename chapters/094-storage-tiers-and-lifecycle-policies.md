# Chapter 094 — Storage tiers and lifecycle policies

Finance needs four months of invoice history for occasional investigations. Support needs the retrieval index within seconds. Both datasets were created on the same day. Moving everything older than a month into storage that requires a restore would leave support unable to locate even the reports that are still online.

## Learning objectives

- Choose a storage class from the required time to usable data, expected reads and failure tolerance.
- Estimate when transition requests, minimum storage durations and retrievals consume the projected savings.
- Design a narrowly scoped transition and verify it with an inventory and restore drill.
- Distinguish a transition from expiration and handle current and noncurrent versions separately.

Allow 45 minutes. Review the manifest and index design in [Chapter 093](093-object-layout-and-retrieval-indexes.md). The exercise uses Python 3.13.15 and the standard library. It creates no cloud resources.

## Start with the reader’s deadline

A **storage class** defines how an object is stored, accessed and charged. A **lifecycle policy** selects objects and specifies actions as they age. A **transition** changes the storage class. **Expiration** concerns the lifetime of an object or version. Approval for a cheaper storage class carries no permission to remove data.

Ask the consumer when a verified result must be available. The full path includes locating the object, requesting a restore if required, waiting, reading the bytes, checking integrity and delivering the report. A retrieval estimate from a provider covers only part of this path.

For a dependency chain, add the durations of sequential steps. If the index takes two hours to restore and the team needs it before submitting a four-hour payload restore, the six-hour budget is gone before validation begins. Keeping the index online can change the feasibility of the entire design.

| Amazon S3 option | Read path | Planning consideration |
|---|---|---|
| Standard | Direct reads | Useful for active manifests and frequent lookups |
| Standard-IA | Direct reads with retrieval charges | 30-day minimum storage duration and 128 KB minimum billable size |
| Glacier Instant Retrieval | Direct reads with retrieval charges | 90-day minimum duration and 128 KB minimum billable size |
| Glacier Flexible Retrieval | Restore before reading | 90-day minimum duration and an asynchronous recovery path |
| Glacier Deep Archive | Restore before reading | 180-day minimum duration and a longer recovery budget |
| Intelligent-Tiering | Depends on the active access tier | Evaluate monitoring costs and whether optional asynchronous archive tiers fit the deadline |

These distinctions apply to the documented S3 classes. A minimum storage duration is a billing condition. An application may need an object sooner. For data with unpredictable access, evaluate automatic tiering against measured access patterns. For a workload requiring immediate reads, rule out asynchronous retrieval paths unless another verified online copy serves that workload.

## Build a policy from an inventory

A **cohort** is a group of objects with a common access requirement, owner and expected remaining lifetime. Start with a version-aware inventory containing the key, version identifier where applicable, storage class, size, creation time, tags and release dependencies. Join it to access measurements and the owner’s approval record.

```text
Version inventory + release references + measured demand
                         |
                proposed eligible set
                         |
            dependency and deadline checks
                         |
                cost and scope review
                         |
             small pilot → restore drill → expand
```

Separate active indexes and manifests from archival payloads. A useful layout places indexes under `indexes/` and payloads under `payloads/`. Grant the publisher permission to write its assigned objects and restrict policy changes to the platform team. Protect the ability to set approval tags too, since a tag change can alter which objects a rule selects.

For an illustrative pilot, require the prefix `payloads/pilot/`, the tag `tier-review=approved`, size greater than 1 MiB and current-version age of at least 60 days. Propose a transition from Standard to Glacier Flexible Retrieval only for releases that pass the recovery and economic checks. This example contains no expiration action. The pilot’s size threshold is a design choice.

Before rollout, compute the matching set offline. Compare counts and bytes by owner, class and version state. Inspect the oldest matches because an age rule can immediately include existing objects. Review overlapping rules, verify the supported transition path and check the configuration’s small-object behavior. Since September 2024, new S3 Lifecycle configurations generally exclude objects smaller than 128 KB from transitions by default. Older unchanged configurations can behave differently. Explicit size filters also matter.

S3 calculates age-based eligibility using UTC day boundaries. An object created at 10:30 UTC on January 15 with a three-day age rule becomes eligible at midnight UTC on January 19. Actual movement can occur later. Use observed storage class and restore status when serving requests. A predicted transition date alone is insufficient evidence.

### Versioning changes the inventory

In a versioning-enabled bucket, ordinary current-version expiration can leave a delete marker while the previous data remains as a noncurrent version. Noncurrent age is measured from when a newer version superseded it. Count those bytes separately. Check references from historical releases and review retention restrictions with the responsible owner. A key absent from a current listing may still have historical versions.

Keep permission to expire versions separate from permission to transition them. Before considering any removal, require an authorized scope, a dry-run inventory, hold checks, evidence of recoverability, bounded execution and reconciliation. The lab evaluates transition candidates only.

## Worked example — price the remaining lifetime

Use hypothetical cost units and 30-day months. The following rates are teaching assumptions, independent of any regional price list.

| Input | Assumption |
|---|---:|
| Data and object count | 1,000 GiB across 1,000 objects |
| Residence after transition | 120 days |
| Online storage | 3 units per GiB-month |
| Archive storage | 1 unit per GiB-month with a 90-day minimum |
| Transition | 0.01 unit per object |
| Retrieval | 5 units per GiB, 100 GiB cumulative |
| Restore and verification | 240 + 30 minutes |
| Delivery deadline | 360 minutes |

Compare future costs from the transition decision onward. Both choices have already incurred the same initial online storage charge.

```text
Online  = 1,000 × 3 × 120 / 30                         = 12,000
Archive = 1,000 × max(120, 90) / 30 + 1,000 × 0.01
          + 100 × 5                                    =  4,510
Savings                                                =  7,490
```

Recovery takes a modeled 270 minutes, leaving 90 minutes for variation. The cohort qualifies for a pilot. A one-hour support objective rules out this path regardless of the savings.

At 1,598 GiB of cumulative retrieval the options tie because (12,000 − 4,000 − 10) / 5 = 1,598. Cumulative reads can exceed the stored volume when the same data is restored repeatedly. At one million objects the transition charge alone reaches 10,000 units. This links the packing decision from Chapter 093 to the economics of archival storage.

For production, add region-specific per-request fees, archive metadata, minimum billable sizes, temporary restored storage, transfer, encryption operations and any early transition charges from the source class. Calculate costs per version and use the provider’s billing units. The lab assumes equal eligibility across the modeled cohort and excludes these additional charges.

## Hands-on lab — test the decision boundary

Run the [offline planner](../labs/chapter-094/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-094/lab.py
```

Each output line gives the case, decision, online cost and archive cost. Expect eight passing tests after the following results.

```text
baseline candidate 12000 4510
urgent deadline 12000 4510
short cost 3000 3510
many cost 12000 14500
index protected 12000 4510
```

1. Compare the baseline with the urgent case. The costs match, but only the first meets its delivery requirement.
2. Inspect the short case. Leaving the archive after 30 days still incurs the modeled 90-day minimum. The online option costs 510 units less.
3. Examine the protected case. A dependency that must remain online prevents selection. The same guard rejects missing approval.
4. Increase cumulative retrieval just beyond the break-even point.

```sh
cd labs/chapter-094
python -B -c "from lab import BASE, replace, plan; print(*plan(replace(BASE,restore_gib=1600)))"
```

Expect `cost 12000 12010`. The model also keeps a cohort online at an exact cost tie. The deadline check accepts equality, so an operator who needs a safety margin must include it in the estimate. Return with `cd ../..`. All calculations use in-memory values. No policies, objects or local datasets require cleanup.

## Run a restore drill

Select an approved synthetic pilot object with a known version, digest and control total. Record the time the request begins. Verify the requester’s scope, confirm the observed storage class and initiate the appropriate retrieval path. For S3 Glacier Flexible Retrieval and Deep Archive, restoring creates temporary access to a copy for a selected duration. The original remains archived.

Monitor completion with bounded polling or approved notifications. After availability is confirmed, retrieve the pinned version, compare the digest, decode the records and reconcile the business total. Record elapsed time through verified delivery. Check that the temporary access duration covers downstream processing and retries. Repeat with a realistic batch size and concurrent demand before relying on the estimate.

The data owner approves the recovery target. The platform team monitors actual transitions, restore queue age and charges. The application owner controls the user-facing status during recovery. If the pilot misses its deadline, pause expansion, inspect pending work and arrange a validated online serving copy where needed. Disabling a rule does not reverse transitions that already occurred.

| Symptom | Check | Response |
|---|---|---|
| Old objects remain online | Prefix, tag, size threshold, configuration age and supported path | Recalculate the exact candidate set before changing scope |
| Archive bill rises unexpectedly | Object count, noncurrent versions, repeated restores and minimum duration | Attribute charges by cohort and rerun the comparison |
| Index lookup succeeds but the report cannot open | Payload class, version and restore status | Show a pending state and verify availability before reading |
| Restore finishes but delivery misses the target | Queue, transfer, key access and verification times | Budget the slowest measured phases and revise placement |

## Exercises and worked answers

1. **What if restore time rises to 350 minutes?** Verification brings the total to 380 minutes. The six-hour deadline is missed by 20 minutes.
2. **Would fewer objects always improve the design?** No. Packing unrelated records together can increase the amount restored for one request. Compare transition savings with retrieval amplification.
3. **Does a 60-day transition rule guarantee that every invoice is 60 days old?** No. Object age follows storage events. The records inside a recently compacted object can be much older.

## Sources and validation

Amazon S3 documentation consulted 2026-12-26. See [storage classes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html), [transition constraints and defaults](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-transition-general-considerations.html), [restoring archived objects](https://docs.aws.amazon.com/AmazonS3/latest/userguide/restoring-objects.html), [lifecycle rule timing](https://docs.aws.amazon.com/AmazonS3/latest/userguide/intro-lifecycle-rules.html) and [expiration with versioning](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html).

The [validation record](../labs/chapter-094/VALIDATION.txt) covers the cost and eligibility model. Live S3 transitions, restoration times, permissions, actual charges and independent technical review remain unverified. Publication approval is pending. Chapter 095 applies the archival design to MongoDB and S3.
