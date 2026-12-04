# Chapter 006 — Data lifecycle from generation to destruction

Service ticket T17 disappears from the support console. An overnight search rebuild brings its title back. Both jobs did exactly what their owners asked: the first removed the live row, and the second restored an index from yesterday’s export. What evidence would let the ticket owner say that T17 had reached the end of its life?

**Preparation.** Read [Chapter 005](005-search-caching-and-archival-workloads.md). Allow 35 minutes including the lab. You will trace one record across copies, calculate when a closed record becomes eligible for review, and reconcile independent evidence before closing a disposition request.

## Follow one ticket

A lifecycle starts with the decision to collect a field. The support team needs a fault category to route work. It also needs a ticket identifier to link actions across systems. It can answer its monthly volume question by retaining counts by category. Keeping every free-text description for that report would create a second, longer-lived obligation with little analytical benefit.

| Stage | What happens to T17 | Evidence and owner |
|---|---|---|
| Generate and ingest | Intake assigns a stable identity, creation instant, tenant and purpose. A retry reuses the identity. | Intake owner records acceptance or rejection and schema version. |
| Use and correct | The ticket store owns status and closure. Search and reporting consume identified revisions. | Service owner can trace a visible result back to a source revision. |
| Close and retain | Closure starts the example retention clock. A reopening invalidates the previous closure decision. | Records owner specifies the trigger, applicable policy version and hold authority. |
| Archive or expire | An approved archive keeps selected historical content retrievable for a defined purpose. A backup provides recovery for a defined window. | Storage owners inventory versions, readers, copies, restore deadlines and expiry rules. |
| Dispose and reconcile | Each in-scope system returns evidence for the requested version. Outstanding copies remain visible to the owner. | Disposition coordinator records the decision, exceptions and completion time. |

One logical ticket can have a primary row, index document, cache entry, exported file and several backup generations. Track which paths actually carry the fields subject to the policy. A table of aggregate counts may have a separate purpose and lifecycle. Check its grain and identifiers before deciding whether ticket-level disposition applies.

## Name the clock and the boundary

For this synthetic exercise, a ticket becomes eligible for review at the start of the UTC calendar date **90 days after closure**, provided its hold status is known and clear. This is a policy assumption for the lab. Intake time, most recent read, archive upload time and closure time can be months apart. Choosing a convenient storage timestamp silently changes the policy.

T17 closed on September 5, 2026. On December 3 it has accrued 89 calendar days. On December 4 it reaches 90. A hold arriving after the candidate list was generated changes the decision to *held*. Reopening the ticket clears the closure trigger. An unknown hold status, a future closure date or an unavailable decision service requires investigation. If a production policy uses elapsed hours or a local jurisdiction’s calendar, specify its boundary independently and test midnight and daylight-saving transitions.

## Design the control path

Keep the policy version, record version, closure event and current hold decision in the review manifest. A read-only planner computes candidates for an explicit tenant and dataset. The records owner reviews a bounded batch, counts by reason, exceptions, and recovery evidence for accidental selection. The execution service rechecks scope and eligibility at the point of action. A coordinating lock or version-conditional transition must cover changes to holds as well as record updates. Two independent “read then act” calls leave a race even if they occur milliseconds apart.

Give each destination an idempotent request identity tied to the approved scope and revision. Persist acknowledgements by destination so a worker can resume after partial failure. Treat an accepted request and independently verified disposition as different states. For a backlogged destination, expose the oldest pending request, owner and expected completion date. Retain minimal audit evidence under its own access and retention policy. Copying the original ticket body into a long-lived audit log would recreate the very data being retired.

A central coordinator makes cross-system status easier to inspect, at the cost of maintaining a dependable inventory and decision service. Storage-native lifecycle rules scale well for homogeneous objects with simple age-based rules. Check whether their age clock, version semantics and hold behavior express the business policy. Amazon S3, for example, can place a delete marker above a current version in a versioned bucket, leaving earlier bytes retrievable by version ID. Object Lock can protect specific versions through retention periods and legal holds. See [S3 expiration behavior](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html) and [S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html), consulted December 4, 2026.

## Reconcile what remains

Assume one ticket version has three registered locations: primary, index and backup. A verified absence receipt for the primary leaves two outstanding. A receipt for index revision 2 cannot close a request covering revision 3. If a receipt appears for an unregistered export, pause reconciliation and establish the inventory scope. An empty list of outstanding locations is meaningful only to the extent that the inventory and evidence are trustworthy.

A recovery snapshot may need to age out on an approved schedule. Record the remaining window and restrict restore access. On recovery, bring the system up in isolation, replay applicable disposition decisions and holds, and reconcile before reconnecting search, serving traffic or emitting change events. Exercise this sequence with synthetic tickets. If the decision log expires before the oldest restorable snapshot, the team can lose the evidence needed to prevent resurrection.

| Symptom | What to inspect | Operational response |
|---|---|---|
| Candidate count spikes after a migration | Distribution of closure dates, null defaults and policy versions | Pause the batch and compare a bounded sample to source events. |
| Search returns a retired title | Index input revision, checkpoint and export generation | Suppress the stale result, repair replay ordering, then verify the next rebuild. |
| Costs stay flat after live rows expire | Retained versions, backups, replicas and minimum storage durations | Attribute bytes and costs to each copy and align changes with retention and recovery owners. |

## Lab and worked questions

Run the [read-only lifecycle lab](../labs/chapter-006/README.md). Predict the review decision for December 3 and December 4, then introduce a hold. The final calculation models an independent reconciliation example using synthetic receipts. It performs no storage operations.

1. **A ticket opened 150 days ago and closed yesterday. When is it eligible?** Under the example policy it has accrued one day. The trigger is closure, so 89 more calendar days must elapse, with current eligibility checked again.
2. **All 100 requests in a batch were accepted, but only 96 destination verifications returned. Can the operator close the batch?** Track the four outstanding verifications individually. A timeout can also occur after a successful action. Reconcile the destination state before retrying.
3. **A month-old backup passes its integrity check. What additional test addresses resurrection?** Restore it in isolation, replay later disposition decisions, rebuild the index and verify previously retired synthetic IDs stay absent before exposing the restored service.

The [validation record](../labs/chapter-006/VALIDATION.txt) distinguishes the tested policy model from storage, restore and authorization controls that require deployment evidence.
